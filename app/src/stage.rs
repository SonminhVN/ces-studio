//! Dựng ảnh đang chỉnh. Một luồng riêng luôn nhận yêu cầu mới nhất: đang kéo thanh thì dựng bản nhỏ cho kịp tay, dừng tay thì dựng bản nét.
use crate::{crew, model::*, pics::Pic, shelf};
use ces_core::{photo::Edit, plane::Plane, retouch::{Canvas, Face, Retouch}, white::{self, Cover}};
use std::{collections::VecDeque, sync::{atomic::{AtomicU32, Ordering::Relaxed}, Arc, Condvar, Mutex, OnceLock}, time::{Duration, Instant}};
use tokio::sync::mpsc::{unbounded_channel, UnboundedReceiver, UnboundedSender};

/// (bản nét, bản nhanh khi đang kéo thanh)
fn sides() -> (usize, usize) {
    if desk() { (VIEW.load(Relaxed) as usize, 1024) } else { (1600, 640) }
}
/// Máy tính: cạnh dài của bản nét, theo khung ảnh trên màn hình.
static VIEW: AtomicU32 = AtomicU32::new(1408);

/// Khung ảnh trên màn hình dài `px` điểm. Khung lớn lên thì dựng lại ảnh đang xem cho đủ nét.
pub fn view(px: u32) {
    let new = px.next_multiple_of(64).clamp(1280, 2560); // làm tròn thô thì màn hình 1080p vượt mức 1/4 của ảnh 24 MP, phải giải mã gấp đôi cỡ
    if VIEW.swap(new, Relaxed) < new {
        let last = LAST.lock().unwrap().clone();
        let mut w = WANT.lock().unwrap();
        if w.is_none() {
            *w = last;
        }
        CALL.notify_one();
    }
}
const LEAST: usize = 384; // máy yếu: bản nhanh nhỏ dần tới cỡ này
const SMOOTH: Duration = Duration::from_millis(40); // dựng lâu hơn mức này thì kéo thanh thấy giật

#[derive(Clone)]
struct Want {
    p: Photo,
    edit: Edit,
    before: bool,
    moving: bool,
    face: Option<bool>, // Some: đang mở phần Retouch; true: phủ đỏ lên vùng da
}

struct Base {
    id: u32,
    large: usize, // bản nét được mở để đủ cạnh dài này
    sizes: [Plane; 2], // nét, nhanh
    cover: Option<[Cover; 2]>,
    faces: Option<Vec<Face>>,
    canvas: [Option<Canvas>; 2],
    smooth: [Option<(Retouch, Plane)>; 2], // ảnh đã retouch: chỉnh màu thì không phải làm lại
}

/// Khung nhanh gần nhất dựng mất bao nhiêu mili giây.
pub static SPENT: AtomicU32 = AtomicU32::new(0);
/// Ảnh nào, bao nhiêu khuôn mặt, bao nhiêu đốm đã xoá, ở khung hình mới nhất.
pub static FOUND: Mutex<Option<(u32, usize, usize, Option<usize>)>> = Mutex::new(None);
/// Khung hình mới nhất: số thứ tự, và 8 byte cỡ (rộng, cao) rồi tới RGBA.
static FRAME: Mutex<(u32, Vec<u8>)> = Mutex::new((0, Vec::new()));
static WANT: Mutex<Option<Want>> = Mutex::new(None);
static CALL: Condvar = Condvar::new();
static LAST: Mutex<Option<Want>> = Mutex::new(None); // yêu cầu gần nhất
static TELL: OnceLock<UnboundedSender<(u32, Vec<u32>)>> = OnceLock::new();

/// Bật luồng dựng ảnh. -> nơi nhận tin "khung số n đã xong", kèm biểu đồ sáng 3 x 64 cột.
pub fn start() -> UnboundedReceiver<(u32, Vec<u32>)> {
    let (tell, hear) = unbounded_channel();
    if TELL.set(tell).is_ok() {
        std::thread::Builder::new().name("dung-anh".into()).spawn(work).expect("mở luồng");
        std::thread::Builder::new().name("mo-san".into()).spawn(scout).expect("mở luồng");
    }
    hear
}

pub fn ask(p: Photo, edit: Edit, before: bool, moving: bool, face: Option<bool>) {
    let w = Want { p, edit, before, moving, face };
    *LAST.lock().unwrap() = Some(Want { moving: false, ..w.clone() });
    *WANT.lock().unwrap() = Some(w);
    CALL.notify_one();
}

pub fn frame() -> Vec<u8> {
    FRAME.lock().unwrap().1.clone()
}

// ------------------------------------------------------------ mở sẵn ảnh hai bên, để sang ảnh khác là thấy ngay
const SPARE: usize = 3; // số ảnh mở sẵn được giữ, khoảng 45 MB mỗi ảnh
static NEXT: Mutex<Vec<Photo>> = Mutex::new(Vec::new());
static KNOCK: Condvar = Condvar::new();
static READY: Mutex<VecDeque<Base>> = Mutex::new(VecDeque::new());
static BUILDING: AtomicU32 = AtomicU32::new(0);

/// Các ảnh có lẽ sắp được mở ở Develop, ảnh cần trước đứng đầu.
pub fn ahead(list: Vec<Photo>) {
    *NEXT.lock().unwrap() = list;
    KNOCK.notify_one();
}

fn open(p: &Photo, side: usize) -> Option<Base> {
    let (large, fast) = sides();
    crew::sizes(p, large, if side == 0 { fast } else { side }).ok().map(|sizes| Base { id: p.id, large, sizes, cover: None, faces: None, canvas: [None, None], smooth: [None, None] })
}

fn keep(b: Base) {
    let mut all = READY.lock().unwrap();
    all.retain(|o| o.id != b.id);
    all.push_back(b);
    let most = if crate::host::free_memory() < 1 << 30 { 1 } else { SPARE };
    while all.len() > most {
        all.pop_front();
    }
}

fn scout() {
    loop {
        let list = std::mem::take(&mut *KNOCK.wait_while(NEXT.lock().unwrap(), |n| n.is_empty()).unwrap());
        for p in list {
            // ảnh đang xem luôn đi trước
            while BUILDING.load(Relaxed) > 0 || WANT.lock().unwrap().is_some() {
                std::thread::sleep(Duration::from_millis(15));
            }
            if !NEXT.lock().unwrap().is_empty() {
                break; // người dùng đã đi chỗ khác
            }
            if !READY.lock().unwrap().iter().any(|b| b.id == p.id) {
                if let Some(b) = open(&p, 0) {
                    keep(b);
                }
            }
        }
    }
}

fn work() {
    let mut base: Option<Base> = None;
    let mut side = 0; // cỡ bản nhanh, tự chỉnh theo sức máy
    loop {
        let w = {
            let mut g = CALL.wait_while(WANT.lock().unwrap(), |w| w.is_none()).unwrap();
            g.take().unwrap()
        };
        let id = w.p.id;
        BUILDING.store(1, Relaxed);
        let _done = Done;
        let most = sides().0;
        if base.as_ref().is_none_or(|b| b.id != id || b.large < most) {
            if let Some(old) = base.take() {
                keep(Base { canvas: [None, None], smooth: [None, None], ..old });
            }
            let mut all = READY.lock().unwrap();
            let had = all.iter().position(|b| b.id == id && b.large >= most).and_then(|i| all.remove(i));
            drop(all);
            let Some(mut b) = had.or_else(|| open(&w.p, side)) else { continue };
            if side == 0 {
                side = sides().1;
            }
            if b.sizes[1].long() > side {
                (b.sizes[1], b.cover) = (b.sizes[0].fit(side), None);
            }
            base = Some(b);
        }
        let b = base.as_mut().unwrap();
        if w.edit.skin.amt > 0.0 && b.cover.is_none() {
            b.cover = shelf::area(id).map(|a| [a.at(b.sizes[0].w, b.sizes[0].h), a.at(b.sizes[1].w, b.sizes[1].h)]);
        }
        if b.faces.is_none() && (w.edit.retouch.on() || w.face.is_some()) {
            show(b, &w, 1); // hiện ảnh ngay, tìm khuôn mặt mất nửa giây
            b.faces = Some(crew::faces(&w.p).unwrap_or_default());
        }
        if w.moving {
            let t = Instant::now();
            show(b, &w, 1);
            let took = t.elapsed();
            SPENT.store(took.as_millis() as u32, Relaxed);
            if took > SMOOTH && side > LEAST {
                side = (side * 4 / 5).max(LEAST);
                b.sizes[1] = b.sizes[0].fit(side);
                (b.canvas[1], b.smooth[1]) = (None, None);
                b.cover = None; // vùng da phải theo cỡ mới, lượt sau tính lại
            }
            let g = WANT.lock().unwrap();
            let (g, _) = CALL.wait_timeout_while(g, Duration::from_millis(160), |w| w.is_none()).unwrap();
            if g.is_some() {
                continue; // tay vẫn đang kéo
            }
        }
        show(b, &w, 0);
    }
}

/// Hết phạm vi thì báo là đã dựng xong, kể cả khi dừng giữa chừng.
struct Done;

impl Drop for Done {
    fn drop(&mut self) {
        BUILDING.store(0, Relaxed);
    }
}

/// Biểu đồ sáng: 3 x 64 cột, cứ `step` điểm ảnh lấy một.
pub fn histogram(pic: &Pic, step: usize) -> Vec<u32> {
    let mut n = vec![0u32; 192];
    for q in pic.rgb.chunks_exact(3).step_by(step) {
        for k in 0..3 {
            n[k * 64 + (q[k] >> 2) as usize] += 1;
        }
    }
    n
}

fn show(b: &mut Base, w: &Want, size: usize) {
    let (p, r) = (&b.sizes[size], &w.edit.retouch);
    if let Some(faces) = &b.faces {
        let c = b.canvas[size].get_or_insert_with(|| Canvas::new(p, faces));
        if r.on() && !w.before && b.smooth[size].as_ref().is_none_or(|s| s.0 != *r) {
            b.smooth[size] = Some((*r, c.apply(p, r)));
        }
        *FOUND.lock().unwrap() = Some((b.id, c.faces(), if r.live().heal > 0.0 { c.healed() } else { 0 }, (r.live().teeth > 0.0).then(|| c.smiles())));
    }
    let p = b.smooth[size].as_ref().filter(|s| r.on() && !w.before && s.0 == *r).map_or(p, |s| &s.1);
    let mut done = if w.before { None } else { Some(Plane::new(p.w, p.h, 3, white::develop(&p.v, p.w, p.h, &w.edit, b.cover.as_ref().map(|c| &c[size])))) };
    if let (Some(true), Some(c)) = (w.face, &mut b.canvas[size]) {
        let out = done.get_or_insert_with(|| p.clone());
        for (q, m) in out.v.chunks_exact_mut(3).zip(c.area(p.w, p.h, r)) {
            q.iter_mut().zip([1.0, 0.16, 0.16]).for_each(|(v, red)| *v += (red - *v) * m * 0.47);
        }
    }
    let pic = Pic::from(done.as_ref().unwrap_or(p));
    let hist = histogram(&pic, if size == 0 { 7 } else { 2 });
    let mut out = Vec::with_capacity(8 + pic.w * pic.h * 4);
    out.extend([pic.w as u32, pic.h as u32].iter().flat_map(|v| v.to_le_bytes()));
    pic.rgb.chunks_exact(3).for_each(|q| out.extend([q[0], q[1], q[2], 255]));
    let n = {
        let mut f = FRAME.lock().unwrap();
        *f = (f.0 + 1, out);
        f.0
    };
    if let Some(t) = TELL.get() {
        let _ = t.send((n, hist));
    }
}

// ------------------------------------------------------------ ảnh lớn khi lướt xem
pub const KEPT: usize = 12; // số ảnh lớn dựng sẵn được giữ
type Key = (u32, u32, bool); // ảnh, bản, đủ cỡ hay vừa màn hình
static LARGE: Mutex<VecDeque<(Key, Arc<Vec<u8>>)>> = Mutex::new(VecDeque::new());

pub fn large(k: Key) -> Option<Arc<Vec<u8>>> {
    LARGE.lock().unwrap().iter().find(|t| t.0 == k).map(|t| t.1.clone())
}

/// Dựng sẵn ảnh lớn đã chỉnh. Ảnh đủ cỡ thì chỉ giữ một tấm.
pub fn ready(p: &Photo, whole: bool) -> bool {
    let k = (p.id, p.ver, whole);
    if large(k).is_some() {
        return true;
    }
    if p.edit.retouch.on() {
        let _ = crew::faces(p);
    }
    let made = if whole { crew::finish(p, 0, 92).map(|t| t.0) } else { crew::proxy(p).and_then(|m| crate::pics::encode(&if p.edit.is_plain() { m } else { Pic::from(&crew::develop(m.plane(), p.id, &p.edit)) }, 90, None)) };
    let Ok(b) = made else { return false };
    let mut all = LARGE.lock().unwrap();
    if whole {
        all.retain(|t| !t.0 .2);
    }
    all.push_back((k, Arc::new(b)));
    while all.len() > KEPT {
        all.pop_front();
    }
    true
}
