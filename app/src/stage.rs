//! Dựng ảnh đang chỉnh. Một luồng riêng luôn nhận yêu cầu mới nhất: đang kéo thanh thì dựng bản nhỏ cho kịp tay, dừng tay thì dựng bản nét.
use crate::{crew, model::*, pics::Pic, shelf};
use ces_core::{lens, local::{self, Eye, Spot}, photo::Edit, plane::Plane, retouch::{Canvas, Face, Retouch}, shape::{self, Field}, white::{self, Cover}, whole};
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

/// Khung hình đang cần: ảnh nào, thấy thế nào.
#[derive(Clone, PartialEq, Default)]
pub struct Ask {
    pub edit: Edit,
    pub before: bool,
    pub moving: bool,
    pub face: Option<bool>, // Some: đang mở phần Retouch; true: phủ đỏ lên vùng da
    pub uncut: bool,        // đang mở công cụ Crop: thấy cả ảnh
    pub clip: u8,           // báo mất vùng tối (1), cháy sáng (2)
    pub dust: bool,          // Spot Removal: chỉ còn đường nét, để thấy vết bụi
    pub mask: Option<usize>, // tô đỏ vùng của mask thứ mấy
    pub split: u8,          // trước và sau cùng lúc: 1 trái phải, 2 trên dưới, 3 chia đôi trái phải, 4 chia đôi trên dưới
}

#[derive(Clone)]
struct Want {
    p: Photo, // p.edit là thiết lập đang kéo dở
    how: Ask,
}

/// Thiết lập quyết định các bước trước chỉnh màu: giống nhau thì dùng lại bản cũ.
type Early = (Retouch, [f32; 17], Vec<Spot>, Vec<Eye>);

/// Các vùng AI đã uốn hình, đổi cỡ: (loại, co nở, mềm mép, cỡ), theo hình học.
type Maps = std::collections::HashMap<[u32; 4], ([f32; 17], Arc<Plane>)>;

struct Base {
    id: u32,
    large: usize, // bản nét được mở để đủ cạnh dài này
    sizes: [Arc<Plane>; 2], // nét, nhanh
    cover: [Option<([f32; 17], Cover)>; 2], // vùng da, theo hình học
    faces: Option<Vec<Face>>,
    canvas: [Option<Canvas>; 2],
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    ground: [Option<(crate::refine::Mark, Arc<Plane>)>; 2], // ảnh gốc đã khử nhiễu, dựng lại vùng cháy
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    clean: [Option<Arc<Plane>>; 2],
    maps: [Maps; 2],
    bent: Option<Arc<Field>>, // Nắn dáng
    early: [Option<(Early, Arc<Plane>)>; 2], // ảnh đã retouch, uốn hình: chỉnh màu thì không phải làm lại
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

pub fn ask(p: Photo, how: Ask) {
    let w = Want { p: Photo { edit: how.edit.clone(), ..p }, how };
    *LAST.lock().unwrap() = Some(Want { how: Ask { moving: false, ..w.how.clone() }, ..w.clone() });
    *WANT.lock().unwrap() = Some(w);
    CALL.notify_one();
}

/// Người dùng đang chỉnh: có khung hình đang dựng hoặc đang chờ dựng.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn busy() -> bool {
    BUILDING.load(Relaxed) > 0 || WANT.lock().unwrap().is_some()
}

/// Dựng lại khung đang hiện: AI vừa làm xong một phần của ảnh.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn again() {
    if let Some(w) = LAST.lock().unwrap().clone() {
        WANT.lock().unwrap().get_or_insert(w);
        CALL.notify_one();
    }
}

pub fn frame() -> Vec<u8> {
    FRAME.lock().unwrap().1.clone()
}

/// Màu trung bình quanh một điểm của khung đang hiện, (x, y) theo tỉ lệ khung.
pub fn colour(x: f32, y: f32) -> Option<[f32; 3]> {
    let f = FRAME.lock().unwrap();
    let d = &f.1;
    let side = |i: usize| d.get(i..i + 4).map(|b| u32::from_le_bytes(b.try_into().unwrap()) as usize);
    let (w, h) = (side(0)?, side(4)?);
    let (cx, cy, r) = (((x * w as f32) as usize).min(w - 1), ((y * h as f32) as usize).min(h - 1), (w / 400).max(2));
    let (mut sum, mut n) = ([0f32; 3], 0f32);
    for y in cy.saturating_sub(r)..(cy + r + 1).min(h) {
        for q in d[8 + (y * w + cx.saturating_sub(r)) * 4..8 + (y * w + (cx + r + 1).min(w)) * 4].chunks_exact(4) {
            (0..3).for_each(|c| sum[c] += q[c] as f32 / 255.0);
            n += 1.0;
        }
    }
    Some(sum.map(|v| v / n))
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

/// Cạnh dài của bản nét, bản nhanh trước khi cắt khung.
fn needed(p: &Photo, side: usize) -> [usize; 2] {
    [sides().0, side].map(|s| crew::before_crop(p, s).min(p.w.max(p.h).max(1) as usize).max(s))
}

fn open(p: &Photo, side: usize) -> Option<Base> {
    let [large, fast] = needed(p, if side == 0 { sides().1 } else { side });
    crew::sizes(p, large, fast).ok().map(|s| Base { id: p.id, large, sizes: s.map(Arc::new), cover: [None, None], faces: None, canvas: [None, None], early: [None, None], maps: Default::default(), bent: None, #[cfg(not(any(target_os = "android", target_os = "ios")))] ground: [None, None], #[cfg(not(any(target_os = "android", target_os = "ios")))] clean: [None, None] })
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
        // một ảnh dựng hỏng không được làm luồng này chết theo: Develop sẽ đen tới khi mở lại app
        if std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| turn(&mut base, &mut side, w))).is_err() {
            base = None;
        }
    }
}

/// Dựng một yêu cầu.
fn turn(base: &mut Option<Base>, side: &mut usize, w: Want) {
    let id = w.p.id;
    BUILDING.store(1, Relaxed);
    let _done = Done;
    let most = needed(&w.p, 1)[0];
    if base.as_ref().is_none_or(|b| b.id != id || b.large < most) {
        if let Some(old) = base.take() {
            let mut old = old;
            (0..2).for_each(|i| old.forget(i));
            keep(old);
        }
        let mut all = READY.lock().unwrap();
        let had = all.iter().position(|b| b.id == id && b.large >= most).and_then(|i| all.remove(i));
        drop(all);
        let Some(b) = had.or_else(|| open(&w.p, *side)) else { return };
        if *side == 0 {
            *side = sides().1;
        }
        *base = Some(b);
    }
    let b = base.as_mut().unwrap();
    if b.large > most * 5 / 4 {
        // vừa bỏ crop: khung to thừa, dựng chậm
        (b.sizes[0], b.large) = (Arc::new(b.sizes[0].fit(most)), most);
        b.forget(0);
    }
    let fast = needed(&w.p, *side)[1];
    if b.sizes[1].long() > fast {
        b.quick(fast);
    }
    if b.faces.is_none() && (w.p.edit.retouch.on() || w.how.face.is_some()) {
        show(b, &w, 1); // hiện ảnh ngay, tìm khuôn mặt mất nửa giây
        b.faces = Some(crew::faces(&w.p).unwrap_or_default());
    }
    if w.how.moving {
        let t = Instant::now();
        show(b, &w, 1);
        let took = t.elapsed();
        SPENT.store(took.as_millis() as u32, Relaxed);
        if took > SMOOTH && *side > LEAST {
            *side = (*side * 4 / 5).max(LEAST);
            b.quick(needed(&w.p, *side)[1]);
        }
        let g = WANT.lock().unwrap();
        let (g, _) = CALL.wait_timeout_while(g, Duration::from_millis(160), |w| w.is_none()).unwrap();
        if g.is_some() {
            return; // tay vẫn đang kéo
        }
    }
    show(b, &w, 0);
}

impl Base {
    /// Đổi cỡ bản nhanh; những gì tính theo cỡ cũ thì bỏ.
    fn quick(&mut self, side: usize) {
        self.sizes[1] = Arc::new(self.sizes[0].fit(side));
        self.forget(1);
    }

    /// Bỏ những gì tính từ ảnh cỡ này.
    fn forget(&mut self, i: usize) {
        (self.canvas[i], self.early[i], self.cover[i]) = (None, None, None);
        self.maps[i].clear();
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        {
            (self.ground[i], self.clean[i]) = (None, None);
        }
    }

    /// Ảnh nền cho mọi bước: ảnh gốc, hoặc bản đã khử nhiễu và dựng lại vùng cháy.
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    fn ground(&mut self, i: usize, p: &Photo, e: &Edit) -> Arc<Plane> {
        use crate::refine;
        let mark = refine::mark(self.id, e);
        if self.ground[i].as_ref().map(|g| g.0) != mark {
            (self.canvas[i], self.early[i], self.ground[i]) = (None, None, None);
        }
        let Some(m) = mark else { return self.sizes[i].clone() };
        if let Some((_, g)) = &self.ground[i] {
            return g.clone();
        }
        let raw = self.sizes[i].clone();
        if m[4] > 0.0 && self.clean[i].is_none() {
            self.clean[i] = refine::clean_at(self.id, raw.w, raw.h).map(Arc::new);
        }
        let g = Arc::new(refine::lay(&raw, self.clean[i].as_deref(), p, e));
        self.ground[i] = Some((m, g.clone()));
        g
    }
    #[cfg(any(target_os = "android", target_os = "ios"))]
    fn ground(&mut self, i: usize, _: &Photo, _: &Edit) -> Arc<Plane> {
        self.sizes[i].clone()
    }

    /// Trường nắn dáng. Vừa đổi thì các vùng đã uốn theo nó phải làm lại.
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    fn bend(&mut self, p: &Photo, e: &Edit) {
        let new = crate::refine::field(p, &e.local.shape);
        if new.as_ref().map(Arc::as_ptr) != self.bent.as_ref().map(Arc::as_ptr) {
            self.bent = new;
            (0..2).for_each(|i| { (self.cover[i], self.early[i]) = (None, None); self.maps[i].clear() });
        }
    }
    #[cfg(any(target_os = "android", target_os = "ios"))]
    fn bend(&mut self, _: &Photo, _: &Edit) {}

    /// Ảnh đã retouch, uốn hình.
    fn early(&mut self, size: usize, photo: &Photo, e: &Edit) -> Arc<Plane> {
        let p = &self.ground(size, photo, e);
        let key = (if self.faces.is_some() { e.retouch } else { Retouch::default() }, lens::stamp(e), e.local.spots.clone(), e.local.eyes.clone());
        if let Some((_, p)) = self.early[size].as_ref().filter(|s| s.0 == key) {
            return p.clone();
        }
        let soft = if e.retouch.on() { self.canvas[size].as_mut().map(|c| c.apply(p, &e.retouch)) } else { None };
        let soft = match &self.bent { Some(f) => Some(shape::warp(soft.as_ref().unwrap_or(p), f)), None => soft };
        let out = match (lens::before(soft.as_ref().unwrap_or(p), e), soft) {
            (Some(p), _) | (None, Some(p)) => p,
            (None, None) if e.local.spots.is_empty() && e.local.eyes.is_empty() => return p.clone(),
            _ => (**p).clone(),
        };
        let out = Arc::new(whole::mended(out, e));
        self.early[size] = Some((key, out.clone()));
        out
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
    let (e, how, id) = (&w.p.edit.live(), &w.how, b.id);
    let r = &e.retouch;
    b.bend(&w.p, e);
    if let Some(faces) = &b.faces {
        let faces = faces.clone();
        let g = b.ground(size, &w.p, e);
        b.canvas[size].get_or_insert_with(|| Canvas::new(&g, &faces));
        if r.on() && !how.before {
            b.early(size, &w.p, e);
        }
        let c = b.canvas[size].as_ref().unwrap();
        *FOUND.lock().unwrap() = Some((id, c.faces(), if r.live().heal > 0.0 { c.healed() } else { 0 }, (r.live().teeth > 0.0).then(|| c.smiles())));
    }
    let scale = b.sizes[size].long() as f32 / w.p.w.max(w.p.h).max(1) as f32;
    let old = |b: &mut Base| {
        // ảnh gốc vẫn giữ khung cắt và phần uốn hình
        let raw = &b.sizes[size];
        whole::cut(lens::before(raw, e).as_ref().unwrap_or(raw), e, !how.uncut)
    };
    let new = |b: &mut Base, e: &Edit| {
        let p = b.early(size, &w.p, e);
        if e.skin.amt > 0.0 && b.cover[size].as_ref().is_none_or(|c| c.0 != lens::stamp(e)) {
            b.cover[size] = shelf::area(id).map(|a| (lens::stamp(e), whole::cover(&a, p.w, p.h, e, b.bent.as_deref())));
        }
        let mut out = Plane::new(p.w, p.h, 3, white::develop_in(p.v.clone(), p.w, p.h, e, b.cover[size].as_ref().map(|c| &c.1), scale));
        let mut veil = None;
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        {
            let (maps, stamp, bent) = (Mutex::new(&mut b.maps[size]), lens::stamp(e), b.bent.as_deref());
            let find = |q: &local::Part, w: usize, h: usize| {
                let key = [q.kind as u32, q.q[0].to_bits(), q.q[1].to_bits(), w as u32];
                if let Some(m) = maps.lock().unwrap().get(&key).filter(|m| m.0 == stamp) {
                    return Some(m.1.clone());
                }
                let m = crate::refine::region(id, q, e, bent, w, h)?;
                let mut all = maps.lock().unwrap();
                if all.len() > 7 { all.clear() }
                all.insert(key, (stamp, m.clone()));
                Some(m)
            };
            if let Some(m) = how.mask.and_then(|i| e.local.masks.get(i)) {
                veil = local::raster(m, &out, &find);
            }
            local::masks(&mut out, &e.local.masks, scale, &find);
        }
        if let (Some(true), Some(c)) = (how.face, &mut b.canvas[size]) {
            let m = Plane::new(p.w, p.h, 1, c.area(p.w, p.h, r));
            let m = match &b.bent { Some(f) => shape::warp(&m, f), None => m };
            veil = Some(if lens::bends(e) { lens::bend(&m, e, 0.0) } else { m });
        }
        if let Some(m) = veil {
            for (q, m) in out.v.chunks_exact_mut(3).zip(&m.v) {
                q.iter_mut().zip([1.0, 0.16, 0.16]).for_each(|(v, red)| *v += (red - *v) * m * 0.47);
            }
        }
        #[allow(unused_mut)]
        let mut out = whole::after(out, e, !how.uncut, scale, id);
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        if !how.uncut {
            crate::refine::crisp(&mut out, &w.p, e, None);
        }
        out
    };
    let mut p = if how.before && how.split == 0 { old(b) } else { new(b, e) };
    let hist = histogram(&Pic::from(&p), if size == 0 { 7 } else { 2 });
    if how.clip > 0 && !how.before {
        for q in p.v.chunks_exact_mut(3) {
            let top = q[0].max(q[1]).max(q[2]);
            if how.clip & 1 > 0 && top <= 0.004 {
                q.copy_from_slice(&[0.16, 0.47, 1.0]);
            } else if how.clip & 2 > 0 && top >= 0.995 {
                q.copy_from_slice(&[1.0, 0.16, 0.16]);
            }
        }
    }
    if how.dust {
        let g = p.gray().blur(1.0);
        let at = |x: usize, y: usize| g.v[y.min(g.h - 1) * g.w + x.min(g.w - 1)];
        for (i, q) in p.v.chunks_exact_mut(3).enumerate() {
            let (x, y) = (i % g.w, i / g.w);
            let (l, r, u, d) = (x.saturating_sub(1), x + 1, y.saturating_sub(1), y + 1);
            let k = 2.0 * (at(l, u) + at(r, u) + at(l, d) + at(r, d)) - 8.0 * at(x, y);
            q.fill(1.0 - (k.abs() * 12.0).min(1.0));
        }
    }
    if how.split > 0 {
        // ở Retouch thì "trước" là ảnh đã chỉnh màu mà chưa retouch
        let was = if how.face.is_some() { new(b, &Edit { retouch: Retouch::default(), ..e.clone() }) } else { old(b) };
        p = beside(&was, &p, how.split);
    }
    let pic = Pic::from(&p);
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

/// Đặt ảnh trước và ảnh sau cạnh nhau: 1 trái phải, 2 trên dưới, 3 mỗi nửa một bên.
fn beside(a: &Plane, b: &Plane, how: u8) -> Plane {
    let row = a.w * 3;
    match how {
        1 => Plane::new(a.w * 2, a.h, 3, a.v.chunks_exact(row).zip(b.v.chunks_exact(row)).flat_map(|(a, b)| a.iter().chain(b)).copied().collect()),
        2 => Plane::new(a.w, a.h * 2, 3, a.v.iter().chain(&b.v).copied().collect()),
        4 => {
            let half = a.h / 2 * row;
            Plane::new(a.w, a.h, 3, a.v[..half].iter().copied().chain(std::iter::repeat_n(1.0, row)).chain(b.v[(half + row).min(b.v.len())..].iter().copied()).take(b.v.len()).collect())
        }
        _ => {
            let half = a.w / 2 * 3;
            Plane::new(a.w, a.h, 3, a.v.chunks_exact(row).zip(b.v.chunks_exact(row)).flat_map(|(a, b)| a[..half].iter().chain(&[1.0; 3]).chain(&b[(half + 3).min(row)..])).copied().collect())
        }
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
    let made = if whole { crew::finish(p, 0, 92).map(|t| t.0) } else { crew::shown(p).and_then(|m| crate::pics::encode(&m, 90, None)) };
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
