//! Dựng ảnh đang chỉnh. Một luồng riêng luôn nhận yêu cầu mới nhất: đang kéo thanh thì dựng bản nhỏ cho kịp tay, dừng tay thì dựng bản nét.
use crate::{crew, model::*, pics::Pic, shelf};
use ces_core::{photo::Edit, plane::Plane, white::{self, Cover}};
use std::{collections::VecDeque, sync::{atomic::{AtomicU32, Ordering::Relaxed}, Arc, Condvar, Mutex, OnceLock}, time::{Duration, Instant}};
use tokio::sync::mpsc::{unbounded_channel, UnboundedReceiver, UnboundedSender};

/// (bản nét, bản nhanh khi đang kéo thanh)
fn sides() -> (usize, usize) {
    if desk() { (2048, 1024) } else { (1600, 640) }
}
const LEAST: usize = 384; // máy yếu: bản nhanh nhỏ dần tới cỡ này
const SMOOTH: Duration = Duration::from_millis(40); // dựng lâu hơn mức này thì kéo thanh thấy giật

#[derive(Clone)]
struct Want {
    p: Photo,
    edit: Edit,
    before: bool,
    moving: bool,
}

struct Base {
    id: u32,
    sizes: [Plane; 2], // nét, nhanh
    cover: Option<[Cover; 2]>,
}

/// Khung nhanh gần nhất dựng mất bao nhiêu mili giây.
pub static SPENT: AtomicU32 = AtomicU32::new(0);
/// Khung hình mới nhất: số thứ tự, và 8 byte cỡ (rộng, cao) rồi tới RGBA.
static FRAME: Mutex<(u32, Vec<u8>)> = Mutex::new((0, Vec::new()));
static WANT: Mutex<Option<Want>> = Mutex::new(None);
static CALL: Condvar = Condvar::new();
static TELL: OnceLock<UnboundedSender<(u32, Vec<u32>)>> = OnceLock::new();

/// Bật luồng dựng ảnh. -> nơi nhận tin "khung số n đã xong", kèm biểu đồ sáng 3 x 64 cột.
pub fn start() -> UnboundedReceiver<(u32, Vec<u32>)> {
    let (tell, hear) = unbounded_channel();
    if TELL.set(tell).is_ok() {
        std::thread::Builder::new().name("dung-anh".into()).spawn(work).expect("mở luồng");
    }
    hear
}

pub fn ask(p: Photo, edit: Edit, before: bool, moving: bool) {
    *WANT.lock().unwrap() = Some(Want { p, edit, before, moving });
    CALL.notify_one();
}

pub fn frame() -> Vec<u8> {
    FRAME.lock().unwrap().1.clone()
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
        if base.as_ref().is_none_or(|b| b.id != id) {
            base = None; // trả bộ nhớ của ảnh cũ trước khi mở ảnh mới
            let Ok(pic) = crew::proxy(&w.p) else { continue };
            let (large, fast) = sides();
            side = if side == 0 { fast } else { side };
            let full = pic.plane().fit(large);
            let fast = full.fit(side);
            base = Some(Base { id, sizes: [full, fast], cover: None });
        }
        let b = base.as_mut().unwrap();
        if w.edit.skin.amt > 0.0 && b.cover.is_none() {
            b.cover = shelf::area(id).map(|a| [a.at(b.sizes[0].w, b.sizes[0].h), a.at(b.sizes[1].w, b.sizes[1].h)]);
        }
        if w.moving {
            let t = Instant::now();
            show(b, &w, 1);
            let took = t.elapsed();
            SPENT.store(took.as_millis() as u32, Relaxed);
            if took > SMOOTH && side > LEAST {
                side = (side * 4 / 5).max(LEAST);
                b.sizes[1] = b.sizes[0].fit(side);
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

fn show(b: &Base, w: &Want, size: usize) {
    let p = &b.sizes[size];
    let done = if w.before { None } else { Some(Plane::new(p.w, p.h, 3, white::develop(&p.v, p.w, p.h, &w.edit, b.cover.as_ref().map(|c| &c[size])))) };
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
    let made = if whole { crew::finish(p, 0, 92).map(|t| t.0) } else { crew::proxy(p).and_then(|m| crate::pics::encode(&if p.edit.is_plain() { m } else { Pic::from(&crew::develop(&m.plane(), p.id, &p.edit)) }, 90, None)) };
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
