//! Smart Denoise, dựng lại vùng cháy, phục hồi nét sau crop. AI chạy một lần cho mỗi ảnh ở nền rồi cất kết quả vào kho; kéo thanh không phải chạy
//! lại. Ảnh gốc trên đĩa không bị sửa. Cách tính nằm ở ces_core::smart.
use crate::{crew, model::*, pics::{self, Pic, Res}, shelf, stage};
use ces_ai::{Burn, Cutter, SKIN};
use ces_core::{cast, mixer, local::{fitted, Kind, Map, Part}, measure, shape::{self, Body, Field, Shape}, more::Dial, photo::Edit, plane::{Bytes, Plane}, smart::{self, Crisp, Ctl, Net}, whole};
use dioxus::{core::spawn_forever, prelude::*};
use std::{collections::HashMap, fs, path::PathBuf, sync::{atomic::{AtomicU32, Ordering::Relaxed}, Arc, Mutex, OnceLock}, time::Duration};

// đổi cách xử lý thì đổi số trong tên: các bản đã cất được làm lại
const CLEAN: &str = "_k1.jpg";
const CALM: &str = "_k1.0"; // đã đo, ảnh sạch nên để nguyên
const BURN: &str = "_c1.jpg";
const COLD: &str = "_c1.0"; // không có chỗ cháy

fn nets() -> &'static (Net, Net) {
    static K: OnceLock<(Net, Net)> = OnceLock::new();
    K.get_or_init(|| (Net::read(include_bytes!("../../ai/models/denoise_x2.bin")).expect("mô hình"), Net::read(include_bytes!("../../ai/models/crop_x2.bin")).expect("mô hình")))
}

fn burner() -> Res<&'static Burn> {
    static K: OnceLock<Res<Burn>> = OnceLock::new();
    K.get_or_init(|| Burn::new(include_bytes!("../../autoedit/models/highlight.onnx").to_vec())).as_ref().map_err(String::clone)
}

/// Mô hình tách người chiếm khoảng 200 MB bộ nhớ: hết việc thì bỏ ra.
static CUTTER: Mutex<Option<Arc<Cutter>>> = Mutex::new(None);

fn cutter() -> Res<Arc<Cutter>> {
    let mut c = CUTTER.lock().unwrap_or_else(|e| e.into_inner());
    if c.is_none() {
        *c = Some(Arc::new(Cutter::new(include_bytes!("../../ai/models/person.onnx").to_vec(), include_bytes!("../../autoedit/models/yolox_nano.onnx").to_vec())?));
    }
    Ok(c.clone().unwrap())
}

pub fn rest() {
    *CUTTER.lock().unwrap_or_else(|e| e.into_inner()) = None;
}

// ------------------------------------------------------------ vùng AI của Masking
/// Tên file của một vùng. Đổi cách tìm thì đổi số trong tên.
fn map_file(k: Kind) -> &'static str {
    match k { Kind::Skin => "_a.bin", Kind::Teeth => "_v1r.bin", Kind::Sky => "_v1t.bin", _ => "_v1n.bin" }
}

fn make_map(p: &Photo, k: Kind) -> Res<()> {
    if k == Kind::Skin {
        return crew::find_skin(p);
    }
    let s = crew::open(p, SKIN)?.small(SKIN);
    let m = match k { Kind::Teeth => crew::finder()?.teeth(&s)?, Kind::Sky => ces_ai::sky(&s), _ => cutter()?.subject(&s)? };
    shelf::put_map(p.id, map_file(k), &m).map_err(|e| e.to_string())
}

fn map(id: u32, k: Kind) -> Option<Arc<Map>> {
    type Kept = ((u32, Kind), Arc<Map>);
    static LAST: Mutex<Vec<Kept>> = Mutex::new(Vec::new());
    let k = k.source();
    if let Some(m) = LAST.lock().unwrap().iter().find(|m| m.0 == (id, k)) {
        return Some(m.1.clone());
    }
    let m = Arc::new(if k == Kind::Skin { let a = shelf::area(id)?; Map { w: a.w, h: a.h, v: a.skin } } else { shelf::map(id, map_file(k))? });
    let mut all = LAST.lock().unwrap();
    if all.len() >= 8 { all.remove(0); }
    all.push(((id, k), m.clone()));
    Some(m)
}

/// Vùng AI của một thành phần, ở cỡ đang dựng.
pub fn region(id: u32, part: &Part, e: &Edit, field: Option<&Field>, w: usize, h: usize) -> Option<Arc<Plane>> {
    map(id, part.kind).map(|m| Arc::new(fitted(&m, part, e, field, w, h)))
}

// ------------------------------------------------------------ Nắn dáng
const BODY: &str = "_v1d.bin";
/// Ảnh đang mở ở trang Nắn dáng: đo dáng ngay để kéo là thấy.
static ASKED: AtomicU32 = AtomicU32::new(0);

pub fn measure_body(id: u32) {
    ASKED.store(id, Relaxed);
    start();
}

/// Số đo dáng người của một ảnh. None: chưa đo.
pub fn body(id: u32) -> Option<Arc<Body>> {
    static LAST: Mutex<Vec<(u32, Arc<Body>)>> = Mutex::new(Vec::new());
    if let Some(b) = LAST.lock().unwrap().iter().find(|b| b.0 == id) {
        return Some(b.1.clone());
    }
    let b = Arc::new(Body::read(&fs::read(shelf::file(id, BODY)).ok()?)?);
    let mut all = LAST.lock().unwrap();
    if all.len() >= 6 { all.remove(0); }
    all.push((id, b.clone()));
    Some(b)
}

/// Trường nắn của một ảnh. None: không nắn gì, hoặc chưa đo xong mà cũng không có nét nắn tay.
pub fn field(p: &Photo, s: &Shape) -> Option<Arc<Field>> {
    type Kept = (u32, Shape, bool, Arc<Field>);
    static LAST: Mutex<Vec<Kept>> = Mutex::new(Vec::new());
    if !s.on() {
        return None;
    }
    let b = if s.needs() { body(p.id) } else { None };
    if let Some(k) = LAST.lock().unwrap().iter().find(|k| k.0 == p.id && k.2 == b.is_some() && k.1 == *s) {
        return Some(k.3.clone());
    }
    let long = p.w.max(p.h).max(1) as f32;
    let f = Arc::new(shape::field(b.as_ref(), [p.w.max(1) as f32 / long, p.h.max(1) as f32 / long], s)?);
    let mut all = LAST.lock().unwrap();
    if all.len() >= 3 { all.remove(0); }
    all.push((p.id, s.clone(), b.is_some(), f.clone()));
    Some(f)
}

fn lacks_body(p: &Photo, e: &Edit) -> bool {
    (e.local.shape.needs() || ASKED.load(Relaxed) == p.id) && !shelf::file(p.id, BODY).exists()
}

fn lost_maps(p: &Photo, e: &Edit) -> Vec<Kind> {
    e.local.needs().into_iter().filter(|k| !shelf::file(p.id, map_file(*k)).exists()).collect()
}

fn has(id: u32, a: &str, b: &str) -> bool {
    shelf::file(id, a).exists() || shelf::file(id, b).exists()
}

/// Bản đã khử nhiễu, None: chưa chạy, hoặc ảnh sạch.
fn clean_file(id: u32) -> Option<PathBuf> {
    Some(shelf::file(id, CLEAN)).filter(|f| f.exists())
}

/// Tên lớp nét: một tên cho mỗi khung crop, cách uốn hình và mức khử nhiễu.
fn layer(p: &Photo, e: &Edit) -> String {
    let early = Edit { retouch: e.retouch, more: e.more.clone(), ..Default::default() };
    let local = (&e.local.spots, &e.local.eyes, &e.local.shape, e.local.shape.needs() && shelf::file(p.id, BODY).exists());
    let mut plain = early;
    for d in [Dial::CropAmt, Dial::CropFrom, Dial::Off, Dial::Burn] { plain[d] = Edit::default()[d] }
    // chỉ kể những gì đứng trước chỉnh màu
    let what = (ces_core::lens::stamp(&plain), plain.retouch.pack(), [Dial::CropX, Dial::CropY, Dial::CropW, Dial::CropH, Dial::Clean, Dial::CleanSharp, Dial::CleanTex].map(|d| plain[d]), clean_file(p.id).is_some());
    let own = if e.local.spots.is_empty() && e.local.eyes.is_empty() && !e.local.shape.on() { String::new() } else { format!("{local:?}") };
    let own = if e.local.rubs.is_empty() { own } else { format!("{own}{:?}", e.local.rubs) };
    let h = format!("{what:?}{own}").bytes().fold(0xcbf2_9ce4_8422_2325u64, |h, b| (h ^ b as u64).wrapping_mul(0x100_0000_01b3));
    format!("_n{h:016x}.jpg")
}

/// Còn việc gì AI chưa làm cho ảnh này.
pub fn lacks(p: &Photo) -> bool {
    let e = &p.edit.live();
    e[Dial::Clean] > 0.0 && !has(p.id, CLEAN, CALM) || e[Dial::Burn] > 0.0 && !p.raw && !has(p.id, BURN, COLD) || smart::crisps(e) && !shelf::file(p.id, &layer(p, e)).exists() || !lost_maps(p, e).is_empty() || lacks_body(p, e)
}

/// Làm mọi việc còn thiếu của một ảnh. -> false nếu bị dừng
pub fn make(p: &Photo, ctl: &Ctl, step: &(dyn Fn(f32) + Sync)) -> Res<bool> {
    static ONE: Mutex<()> = Mutex::new(()); // nền và lúc xuất không cùng làm một ảnh; mỗi ảnh cũng đã dùng hết các nhân
    NEED.fetch_add(1, Relaxed);
    let _one = ONE.lock().unwrap_or_else(|e| e.into_inner());
    NEED.fetch_sub(1, Relaxed);
    let e = &p.edit.live();
    let put = |part: &str, d: &[u8]| shelf::put(p.id, part, d).map_err(|e| e.to_string());
    for k in lost_maps(p, e) {
        make_map(p, k)?;
    }
    if lacks_body(p, e) {
        put(BODY, &ces_ai::measure(crew::eyes()?, crew::finder()?, &crew::open(p, SKIN)?.small(SKIN))?.bytes())?;
    }
    if e[Dial::Burn] > 0.0 && !p.raw && !has(p.id, BURN, COLD) {
        match burner()?.map(&crew::proxy(p)?.plane())? {
            Some(m) => put(BURN, &pics::encode(&Pic::from(&m), 96, None)?)?,
            None => put(COLD, &[])?,
        }
    }
    if e[Dial::Clean] > 0.0 && !has(p.id, CLEAN, CALM) {
        let pic = if p.raw { Pic::from(&crew::base(p, 0)?) } else { crew::open(p, 0)? };
        let noise = measured(&pic);
        if noise.0 < smart::CLEAN {
            put(CALM, &[])?;
        } else {
            let out = if noise.0 < smart::AI_FROM {
                Pic::from(&smart::light_clean(pic.plane(), noise))
            } else {
                let img = Bytes { w: pic.w, h: pic.h, v: pic.rgb };
                let Some(o) = smart::clean(&img, noise.0, &nets().0, ctl, step) else { return Ok(false) };
                Pic { w: o.w, h: o.h, rgb: o.v }
            };
            put(CLEAN, &pics::encode(&out, 95, None)?)?;
        }
    }
    let name = layer(p, e);
    if smart::crisps(e) && !shelf::file(p.id, &name).exists() {
        let faces = if e.retouch.on() { crew::faces(p).ok() } else { None };
        let img = whole::cut(&whole::before(ground(crew::base(p, 0)?, p, &Edit { more: { let mut m = e.clone(); m[Dial::Burn] = 0.0; m.more }, ..Default::default() }), e, faces.as_deref(), field(p, &e.local.shape).as_deref()), e, true);
        let Some(c) = smart::detail(&img, &nets().1, ctl, step) else { return Ok(false) };
        put(&name, &pics::encode(&Pic { w: c.w, h: c.h, rgb: c.v.iter().flat_map(|v| [*v; 3]).collect() }, 94, None)?)?;
    }
    Ok(true)
}

fn measured(pic: &Pic) -> (f32, f32) {
    // chỉ đo vùng giữa: khỏi đổi cả ảnh sang số thực
    let (w, h) = (pic.w.min(1600), pic.h.min(1600));
    let (x, y) = ((pic.w - w) / 2, (pic.h - h) / 2);
    let v = (y..y + h).flat_map(|r| pic.rgb[(r * pic.w + x) * 3..(r * pic.w + x + w) * 3].iter().map(|b| *b as f32 / 255.0)).collect();
    measure::noise(&Plane::new(w, h, 3, v))
}

/// Mức Smart Denoise nên đặt cho ảnh này, 0 nếu ảnh sạch.
pub fn advise(p: &Photo) -> f32 {
    // shortcut: ảnh ISO dưới 800 coi như sạch, khỏi giải mã đủ cỡ; máy cảm biến nhỏ mà bị nhiễu ở ISO thấp thì đo cả những ảnh này
    if p.info.iso.trim_start_matches("ISO").trim().parse::<u32>().is_ok_and(|v| v < 800) {
        return 0.0;
    }
    if p.raw { crew::base(p, 0).map(|a| Pic::from(&a)) } else { crew::open(p, 0) }.map_or(0.0, |pic| smart::advise(measured(&pic).0))
}

// ------------------------------------------------------------ Auto màu
/// Các đích của Auto màu, cùng bộ số với bản 1.x. Dial::Cast là số thứ tự ở đây cộng 1.
const GOALS: [(&str, &str); 2] = [("Mặc định", include_str!("../../autoedit/assets/mau_mac_dinh.json")), ("Sân cỏ đêm", include_str!("../../autoedit/assets/auto_mau/san_co_dem.json"))];

pub fn goals() -> [&'static str; 2] {
    GOALS.map(|g| g.0)
}

fn goal(i: usize) -> Option<&'static cast::Goal> {
    #[derive(serde::Deserialize)]
    #[allow(non_snake_case)]
    struct Bin { h: f64, C: f64, L: f64, frac: f64 }
    #[derive(serde::Deserialize)]
    #[allow(non_snake_case)]
    struct File { #[serde(default)] keep_tone: bool, wb_strength: Option<f64>, L_percentiles: Vec<f64>, neutral_ab: [f64; 2], chroma_median: f64, face_L: f64, face_ab: Option<[f64; 2]>, hue_bins: Vec<Bin> }
    static ALL: OnceLock<Vec<cast::Goal>> = OnceLock::new();
    ALL.get_or_init(|| GOALS.iter().map(|(_, j)| {
        let f: File = serde_json::from_str(j).expect("đích màu");
        cast::Goal { keep_tone: f.keep_tone, wb_strength: f.wb_strength.unwrap_or(1.0), light: f.L_percentiles, neutral_ab: f.neutral_ab, chroma_median: f.chroma_median, face: f.face_L, face_ab: f.face_ab, hue_bins: f.hue_bins.into_iter().map(|b| cast::Bin { h: b.h, c: b.C, l: b.L, frac: b.frac }).collect() }
    }).collect()).get(i)
}

/// Áp Auto màu nếu ảnh đang bật. Ảnh được đo một lần, mọi cỡ dùng chung kết quả đó.
pub fn cast(out: &mut Plane, p: &Photo, e: &Edit) {
    type Known = ((u32, [u32; 4]), Arc<cast::Fix>);
    static ALL: Mutex<Vec<Known>> = Mutex::new(Vec::new());
    if e[Dial::Cast] <= 0.0 { return }
    let f = crate::flick::mark(p.id, e).unwrap_or_default();
    let key = (p.id, [e[Dial::Cast], f[0], f[1], f[2]].map(f32::to_bits));
    let had = ALL.lock().unwrap().iter().find(|k| k.0 == key).map(|k| k.1.clone());
    let fix = had.or_else(|| {
        let mut m = crew::base(p, cast::SIDE).ok()?;
        m = if m.long() > cast::SIDE { m.fit(cast::SIDE) } else { m };
        crate::flick::apply(&mut m, p.id, e);
        let (_, faces) = crew::finder().ok()?.places(&m).ok()?;
        // đích mặc định đo từ ảnh ban ngày: sân cỏ buổi tối thì dùng đích riêng, không thì nền đen thành xám
        let tiny = m.fit(420);
        let i = if e[Dial::Cast] == 1.0 && mixer::night(&tiny, &mixer::bands(&tiny)) >= 0.5 { 1 } else { e[Dial::Cast] as usize - 1 };
        let fix = Arc::new(cast::learn(&m, &faces, goal(i)?));
        let mut all = ALL.lock().unwrap();
        all.push((key, fix.clone()));
        if all.len() > 40 { all.remove(0); }
        Some(fix)
    });
    if let Some(f) = fix { cast::apply(out, &f) }
}

// ------------------------------------------------------------ dùng khi dựng ảnh
/// Những con số làm đổi ảnh nền, để biết khi nào phải làm lại.
pub type Mark = [f32; 10];

pub fn mark(id: u32, e: &Edit) -> Option<Mark> {
    let clean = e[Dial::Clean] > 0.0 && clean_file(id).is_some();
    let burn = e[Dial::Burn] > 0.0 && shelf::file(id, BURN).exists();
    let flick = crate::flick::mark(id, e);
    (clean || burn || flick.is_some() || e[Dial::Cast] > 0.0).then(|| { let f = flick.unwrap_or_default(); [if clean { e[Dial::Clean] } else { 0.0 }, e[Dial::CleanSharp], e[Dial::CleanTex], if burn { e[Dial::Burn] } else { 0.0 }, clean as u8 as f32, burn as u8 as f32, f[0], f[1], f[2], e[Dial::Cast]] })
}

/// Bản đã khử nhiễu ở đúng cỡ w x h.
pub fn clean_at(id: u32, w: usize, h: usize) -> Option<Plane> {
    let pic = pics::decode_for(&fs::read(clean_file(id)?).ok()?, 1, w.max(h)).ok()?;
    let p = pic.small(w.max(h));
    Some(if (p.w, p.h) == (w, h) { p } else { p.stretch(w, h) })
}

/// Ảnh nền cho mọi bước sau: khử nhiễu, rồi dựng lại vùng cháy. clean: bản đã khử cùng cỡ, đã mở sẵn.
pub fn lay(raw: &Plane, clean: Option<&Plane>, p: &Photo, e: &Edit) -> Plane {
    let f = raw.long() as f32 / p.w.max(p.h).max(1) as f32;
    let mut out = match clean {
        Some(c) => smart::mix(raw, c, e[Dial::Clean] / 100.0, e[Dial::CleanSharp] / 100.0, e[Dial::CleanTex] / 100.0, f),
        None => raw.clone(),
    };
    crate::flick::apply(&mut out, p.id, e);
    cast(&mut out, p, e);
    if e[Dial::Burn] > 0.0 {
        if let Some(m) = fs::read(shelf::file(p.id, BURN)).ok().and_then(|d| pics::decode(&d, 1).ok()) {
            smart::unburn(&mut out, &m.plane(), e[Dial::Burn]);
        }
    }
    out
}

pub fn ground(raw: Plane, p: &Photo, e: &Edit) -> Plane {
    let Some(m) = mark(p.id, e) else { return raw };
    let clean = if m[4] > 0.0 { clean_at(p.id, raw.w, raw.h) } else { None };
    lay(&raw, clean.as_ref(), p, e)
}

/// Nhân lớp nét vào ảnh đã crop, chỉnh xong. to: cỡ muốn có, lớn hơn thì phóng to cùng lúc.
pub fn crisp(out: &mut Plane, p: &Photo, e: &Edit, to: Option<(usize, usize)>) {
    static LAST: Mutex<Option<(PathBuf, Arc<Crisp>)>> = Mutex::new(None);
    if !smart::crisps(e) {
        return;
    }
    let f = shelf::file(p.id, &layer(p, e));
    let had = LAST.lock().unwrap().as_ref().filter(|l| l.0 == f).map(|l| l.1.clone());
    let Some(c) = had.or_else(|| {
        let pic = pics::decode(&fs::read(&f).ok()?, 1).ok()?;
        let c = Arc::new(Crisp { w: pic.w, h: pic.h, v: pic.rgb.iter().step_by(3).copied().collect() });
        *LAST.lock().unwrap() = Some((f, c.clone()));
        Some(c)
    }) else { return };
    if let Some((w, h)) = to.filter(|t| t.0 > out.w) {
        *out = crate::ship::grow(out, w, h);
    }
    smart::blend(out, &c, e[Dial::CropAmt]);
}

// ------------------------------------------------------------ hàng đợi ở nền
/// Đang làm ảnh nào, xong bao nhiêu phần, còn mấy ảnh nữa.
pub static AT: GlobalSignal<Option<(u32, f32, usize)>> = Signal::global(|| None);
/// Ảnh đã huỷ hoặc bị lỗi: không tự chạy lại. Kèm lý do, rỗng là do người dùng dừng.
pub static SKIP: GlobalSignal<HashMap<u32, String>> = Signal::global(HashMap::new);
static CTL: Ctl = Ctl::new(0);
/// Số việc đang đợi tới lượt trong make(). Lúc đó việc nền phải làm nốt ảnh dở cho xong lượt: nằm nghỉ để nhường thì chính việc được nhường lại đợi nó mãi.
static NEED: AtomicU32 = AtomicU32::new(0);

/// Nhóm luồng riêng cho việc nền. Lúc tạm nhường, các luồng của nó ngủ ngay giữa chừng; nếu mượn nhóm chung thì FULL AUTO, khung ảnh Develop, xuất ảnh
/// không còn luồng nào để chạy, mà việc nền lại đợi chính những việc đó xong: hai bên chờ nhau mãi.
fn aside() -> &'static rayon::ThreadPool {
    static ONE: OnceLock<rayon::ThreadPool> = OnceLock::new();
    ONE.get_or_init(|| rayon::ThreadPoolBuilder::new().thread_name(|i| format!("nen-{i}")).build().expect("nhóm luồng"))
}
static DONE: AtomicU32 = AtomicU32::new(0);

/// Dừng ảnh đang chạy và bỏ các ảnh đang chờ.
pub fn stop() {
    let left: Vec<u32> = PHOTOS.peek().iter().filter(|p| lacks(p)).map(|p| p.id).collect();
    SKIP.write().extend(left.into_iter().map(|i| (i, String::new())));
    CTL.store(1, Relaxed);
}

/// Có ảnh cần làm thì làm lần lượt, ảnh đang xem trước. Người dùng đang thao tác hoặc đang xuất thì tạm nhường.
pub fn start() {
    let next = || {
        let (all, skip, now) = (PHOTOS.peek(), SKIP.peek(), *NOW.peek());
        let left: Vec<&Photo> = all.iter().filter(|p| !skip.contains_key(&p.id) && lacks(p)).collect();
        left.iter().find(|p| Some(p.id) == now).or(left.first()).map(|p| ((*p).clone(), left.len()))
    };
    if AT.peek().is_some() || next().is_none() {
        return;
    }
    spawn_forever(async move {
        while let Some((p, left)) = next() {
            let id = p.id;
            CTL.store(0, Relaxed);
            DONE.store(0, Relaxed);
            *AT.write() = Some((id, 0.0, left));
            let job = tokio::task::spawn_blocking(move || aside().install(|| make(&p, &CTL, &|x| DONE.store((x * 1000.0) as u32, Relaxed))));
            while !job.is_finished() {
                tokio::time::sleep(Duration::from_millis(60)).await;
                if CTL.load(Relaxed) != 1 {
                    CTL.store(if NEED.load(Relaxed) == 0 && (stage::busy() || BUSY.peek().is_some()) { 2 } else { 0 }, Relaxed);
                }
                let x = DONE.load(Relaxed) as f32 / 1000.0;
                if AT.peek().is_some_and(|a| (a.1 - x).abs() > 0.02) {
                    *AT.write() = Some((id, x, left));
                }
            }
            match job.await {
                Ok(Ok(true)) => {}
                Ok(Ok(false)) => { SKIP.write().entry(id).or_default(); }
                Ok(Err(e)) => { SKIP.write().insert(id, e); }
                Err(_) => { SKIP.write().insert(id, "hết bộ nhớ".into()); }
            }
            change(&[id], |p| if p.skin == Skin::Unknown && shelf::file(id, "_a.bin").exists() { p.skin = Skin::Found });
            crew::refresh(vec![id]).await;
            stage::again();
        }
        *AT.write() = None;
        rest();
    });
}

/// Bấm nút, kéo thanh: chạy lại cả ảnh đã huỷ hay bị lỗi.
pub fn retry(ids: &[u32]) {
    if ids.iter().any(|i| SKIP.peek().contains_key(i)) {
        SKIP.write().retain(|i, _| !ids.contains(i));
    }
    start();
}

/// Câu báo dưới nút Smart Denoise.
pub fn describe(p: &Photo) -> String {
    let e = p.edit.live();
    if e[Dial::Clean] <= 0.0 {
        return String::new();
    }
    if shelf::file(p.id, CALM).exists() {
        return "Ảnh này sạch nhiễu nên để nguyên.".into();
    }
    if clean_file(p.id).is_some() {
        return "✓ Đã khử nhiễu.".into();
    }
    waiting(p.id)
}

/// Câu báo của Masking khi vùng AI chưa có. Rỗng: đã đủ.
pub fn describe_masks(p: &Photo) -> String {
    if lost_maps(p, &p.edit).is_empty() { String::new() } else { waiting(p.id) }
}

/// Câu báo của Nắn dáng khi chưa đo xong.
pub fn describe_body(p: &Photo) -> String {
    match SKIP.read().get(&p.id) {
        Some(e) if !e.is_empty() => "Không nhận được dáng người trong ảnh này. Vẫn dùng được các cọ Nắn tay.".into(),
        _ => format!("Đo dáng người: {}", waiting(p.id)),
    }
}

fn waiting(id: u32) -> String {
    match (*AT.read(), SKIP.read().get(&id)) {
        (Some((now, x, _)), _) if now == id => format!("AI đang chạy {:.0} %...", x * 100.0),
        (_, Some(e)) if e.is_empty() => "Đã dừng. Bấm nút để chạy lại.".into(),
        (_, Some(e)) => format!("Không chạy được: {e}"),
        (Some((.., n)), _) => format!("Đang chờ tới lượt, còn {n} ảnh."),
        _ => "Đang chờ AI...".into(),
    }
}

/// Câu báo dưới hai thanh Phục hồi nét sau crop.
/// Hai mẩu ảnh để so ở mục Crop: phóng thường, và có AI phục hồi nét (đang tắt thì cho xem mức gợi ý 70). Địa chỉ hình dạng data:.
pub fn peek_crop(p: &Photo, e: &Edit) -> Option<(String, String)> {
    use base64::Engine;
    const SIDE: (usize, usize) = (190, 128);
    let [x, y, w, h] = e.crop()?;
    let raw = crew::base(p, 0).ok()?;
    let (cw, ch) = (SIDE.0.min(raw.w), SIDE.1.min(raw.h));
    let corner = |c: f32, all: usize, one: usize| ((c * all as f32) as usize).saturating_sub(one / 2).min(all - one);
    let (cx, cy) = (corner(x + w / 2.0, raw.w, cw), corner(y + h / 2.0, raw.h, ch));
    let bit = raw.cut(cx, cy, cx + cw, cy + ch);
    let c = smart::detail(&bit, &nets().1, &Ctl::new(0), &|_| ())?;
    // chỉ lấy phần màu của ảnh: hình học, mask, retouch không đúng chỗ trên một mẩu
    let look = Edit { local: Default::default(), retouch: Default::default(), skin: Default::default(), more: { let mut m = e.clone(); m.set_crop(None); [Dial::Rotate, Dial::Clean, Dial::Burn, Dial::Flick, Dial::Even, Dial::Distort, Dial::Upright, Dial::Vig, Dial::LensVig].into_iter().for_each(|d| m[d] = 0.0); m.more }, ..e.clone() };
    let plain = crate::ship::grow(&crew::develop(bit, p, &look), c.w, c.h);
    let mut ai = plain.clone();
    smart::blend(&mut ai, &c, if e[Dial::CropAmt] > 0.0 { e[Dial::CropAmt] } else { 70.0 });
    let url = |m: &Plane| Some(format!("data:image/jpeg;base64,{}", base64::engine::general_purpose::STANDARD.encode(pics::encode(&Pic::from(m), 90, None).ok()?)));
    Some((url(&plain)?, url(&ai)?))
}

pub fn describe_crop(p: &Photo) -> String {
    let e = p.edit.live();
    if e[Dial::CropAmt] <= 0.0 {
        return "Đang tắt. Kéo Độ mạnh AI để dùng (nên thử 70).".into();
    }
    if e.crop().is_none() {
        return "Ảnh chưa crop nên AI không chạy.".into();
    }
    if !smart::crisps(&e) {
        return format!("Khung này bỏ {:.0} % ảnh, chưa tới ngưỡng {:.0} % nên AI không chạy.", smart::lost(&e), e[Dial::CropFrom]);
    }
    if !shelf::file(p.id, &layer(p, &e)).exists() {
        return waiting(p.id);
    }
    let ((w, h), k) = (p.size(), smart::enlarge(&e));
    format!("✓ Đã phục hồi nét, ảnh ra {:.0} × {:.0} px (gốc {w} × {h}).", w as f32 * k, h as f32 * k)
}
