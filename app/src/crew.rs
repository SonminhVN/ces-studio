//! Việc nặng chạy ở luồng phụ: AI, dựng ảnh nhỏ, nhận ảnh mới, xuất. Giao diện không phải chờ việc nào.
use crate::{model::*, pics::{self, Pic, Res}, shelf};
use ces_ai::{colour, Eyes, Finder, Judge, Moment, Tuner, BIG, SIDE, SKIN, TUNE, FACES};
use ces_core::{cull::Report, habit::{Pull, Sample}, retouch::Face, photo::{self, Edit}, plane::{Big, Bytes, Plane}, settle::Seen, whole::{self, With}};
use dioxus::prelude::*;
use futures_util::future::join_all;
use std::{cell::Cell, fs, future::Future, sync::{atomic::{AtomicU64, AtomicUsize, Ordering::Relaxed}, OnceLock}};

pub const THUMB: usize = 480;

/// Cạnh dài của bản vừa: đủ nét cho màn hình, dựng nhanh.
pub fn view_side() -> usize {
    if desk() { 2560 } else { 2048 }
}

/// Số ảnh làm cùng lúc; mỗi ảnh lại chia cho mọi nhân.
pub fn hands() -> usize {
    if desk() { cap((cores() / 2).clamp(2, 6)) } else { 2 }
}

pub fn cores() -> usize {
    std::thread::available_parallelism().map_or(4, |n| n.get())
}

static HANDS: AtomicUsize = AtomicUsize::new(0);
static RAM: AtomicU64 = AtomicU64::new(0);
/// Số ảnh làm cùng lúc và số byte RAM người dùng đặt trong Cài đặt; 0: tự động.
pub fn limit(hands: usize, ram: u64) {
    HANDS.store(hands, Relaxed);
    RAM.store(ram, Relaxed);
}

/// Số ảnh làm cùng lúc sau khi xét ý người dùng; mỗi ảnh cần khoảng 1,2 GB lúc cao nhất.
pub fn cap(n: usize) -> usize {
    let (h, r) = (HANDS.load(Relaxed), RAM.load(Relaxed));
    let n = if h > 0 { h } else { n };
    if r > 0 { n.min((r / 1_200_000_000).max(1) as usize) } else { n }
}

macro_rules! model {
    ($f:literal) => { include_bytes!(concat!(env!("CARGO_MANIFEST_DIR"), "/../", $f)).to_vec() };
}

type Kit<T> = OnceLock<Res<T>>;

/// AI đang chạy bằng gì, cho bài tự thử.
#[cfg(feature = "tu_thu")]
pub fn engine() -> &'static str {
    ces_ai::engine()
}

pub fn eyes() -> Res<&'static Eyes> {
    static K: Kit<Eyes> = OnceLock::new();
    K.get_or_init(|| Eyes::new(model!("autoedit/models/yolox_nano.onnx"), model!("autoedit/models/face_detection_yunet.onnx"), model!("autoedit/models/pose_mediapipe.onnx"))).as_ref().map_err(String::clone)
}

pub fn judge() -> Res<&'static Judge> {
    static K: Kit<Judge> = OnceLock::new();
    K.get_or_init(|| Judge::new(model!("ai/models/scene_lite0.onnx"), &model!("ai/models/moment.bin"))).as_ref().map_err(String::clone)
}

fn tuner() -> Res<&'static Tuner> {
    static K: Kit<Tuner> = OnceLock::new();
    K.get_or_init(|| Tuner::new(model!("autoedit/models/face_detection_yunet.onnx"), model!("ai/models/scene_lite0.onnx"), &model!("ai/models/tone.bin"))).as_ref().map_err(String::clone)
}

pub fn finder() -> Res<&'static Finder> {
    static K: Kit<Finder> = OnceLock::new();
    K.get_or_init(|| Finder::new(model!("autoedit/models/yolox_nano.onnx"), model!("autoedit/models/face_detection_yunet.onnx"), model!("autoedit/models/skin_multiclass.onnx"), model!("ai/models/face_landmarks.onnx"), model!("autoedit/models/teeth.onnx"))).as_ref().map_err(String::clone)
}

/// Số việc người dùng đang chờ.
static FRONT: AtomicUsize = AtomicUsize::new(0);

/// Có việc người dùng đang chờ: việc nền (làm ảnh nhỏ cho cả thư mục) nên nghỉ tay, không thì hai bên giành nhau, cả hai cùng chậm.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn wanted() -> bool {
    FRONT.load(Relaxed) > 0
}

/// Chạy f ở luồng phụ. None: f hỏng giữa chừng.
pub async fn run<T: Send + 'static>(f: impl FnOnce() -> T + Send + 'static) -> Option<T> {
    FRONT.fetch_add(1, Relaxed);
    let got = tokio::task::spawn_blocking(f).await.ok();
    FRONT.fetch_sub(1, Relaxed);
    got
}

// ------------------------------------------------------------ các việc, gọi trong run()
/// Ảnh gốc, cạnh dài ít nhất `side` (0: đủ cỡ). Ảnh RAW: JPG nhúng lớn nhất.
pub fn open(p: &Photo, side: usize) -> Res<Pic> {
    let f = shelf::original(p);
    if p.raw {
        return pics::decode_for(&pics::raw_jpg(&f)?, p.turn, side);
    }
    let d = fs::read(f).map_err(|e| e.to_string())?;
    if d.starts_with(&[0xFF, 0xD8]) { pics::decode_for(&d, p.turn, side) } else { crate::host::other(&d) }
}

/// Ảnh nền để chỉnh, cạnh dài đúng `side` nếu ảnh lớn hơn (0: đủ cỡ). Ảnh RAW thì giải mã từ cảm biến, không đọc được mới dùng JPG nhúng.
pub fn base(p: &Photo, side: usize) -> Res<Plane> {
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    if p.raw && !p.path.is_empty() {
        if let Ok(a) = crate::raw::develop(std::path::Path::new(&p.path), p.turn, side) {
            return Ok(a);
        }
    }
    let pic = open(p, side)?;
    Ok(if side > 0 && side < pic.w.max(pic.h) { pic.small(side) } else { pic.plane() })
}

/// Bản vừa chưa chỉnh. Điện thoại có sẵn trong kho; máy tính thì mở file gốc, đủ nhanh nên không cất.
pub fn proxy(p: &Photo) -> Res<Pic> {
    if p.path.is_empty() {
        return copy(p.id, "_m.jpg");
    }
    let side = view_side();
    let pic = open(p, side)?;
    if pic.w.max(pic.h) <= side { Ok(pic) } else { Ok(Pic::from(&pic.small(side))) }
}

/// Ảnh chưa chỉnh để dựng trên màn hình, mỗi cỡ một bản.
pub fn sizes(p: &Photo, large: usize, fast: usize) -> Res<[Plane; 2]> {
    let a = if p.path.is_empty() { copy(p.id, "_m.jpg")?.small(large) } else { base(p, large)? };
    let b = a.fit(fast);
    Ok([a, b])
}

/// Bản nhỏ chưa chỉnh, chưa có thì làm. Ảnh xem trước mà máy ảnh nhúng sẵn đủ lớn thì dùng nó, khỏi giải mã cả ảnh.
pub fn small(p: &Photo) -> Res<Pic> {
    if let Ok(s) = copy(p.id, "_s.jpg") {
        return Ok(s);
    }
    let near = if p.raw || p.path.is_empty() { None } else { ces_core::head::preview(&p.path).and_then(|d| pics::decode_for(&d, p.turn, THUMB).ok()).filter(|q| q.w.max(q.h) >= THUMB) };
    let pic = match near { Some(q) => q, None => open(p, THUMB)? };
    let s = if pic.w.max(pic.h) > THUMB { Pic::from(&pic.small(THUMB)) } else { pic };
    let _ = pics::encode(&s, 86, None).map(|b| shelf::put(p.id, "_s.jpg", &b));
    Ok(s)
}

/// Bản vừa hoặc bản nhỏ chưa chỉnh.
pub fn copy(id: u32, part: &str) -> Res<Pic> {
    pics::decode(&fs::read(shelf::file(id, part)).map_err(|e| e.to_string())?, 1)
}

/// Khuôn mặt của một ảnh, cho Retouch. Tìm một lần rồi cất.
pub fn faces(p: &Photo) -> Res<Vec<Face>> {
    if let Some(f) = shelf::faces(p.id) {
        return Ok(f);
    }
    let f = finder()?.faces(&proxy(p)?.plane().fit(FACES))?;
    let _ = shelf::put_faces(p.id, &f);
    Ok(f)
}

/// Tả từng cầu thủ trong ảnh. boxes: khung người lúc chấm ảnh.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn players(p: &Photo, boxes: &[[f32; 4]]) -> Res<Vec<ces_core::squad::Seen>> {
    use ces_ai::squad::{look, Marker, SIDE};
    static K: Kit<Marker> = OnceLock::new();
    let marker = K.get_or_init(|| Marker::new(model!("ai/models/face_mark.onnx"))).as_ref().map_err(String::clone)?;
    look(judge()?, finder()?, marker, &open(p, SIDE)?.small(SIDE), boxes)
}

/// Dựng ảnh theo thiết lập, đủ mọi bước. Retouch, trắng da chỉ có khi đã tìm khuôn mặt, vùng da (xem faces, find_skin).
pub fn develop(plane: Plane, p: &Photo, e: &Edit) -> Plane {
    let faces = e.retouch.on().then(|| shelf::faces(p.id)).flatten();
    let area = (e.skin.amt > 0.0).then(|| shelf::area(p.id)).flatten();
    let scale = plane.long() as f32 / p.w.max(p.h).max(1) as f32;
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    let plane = crate::refine::ground(plane, p, &e.live());
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    let (live, field) = (e.live(), crate::refine::field(p, &e.local.shape));
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    let find: Option<ces_core::local::Find> = Some(&|q, w, h| crate::refine::region(p.id, q, &live, field.as_deref(), w, h));
    #[cfg(any(target_os = "android", target_os = "ios"))]
    let (find, field) = (None, None::<std::sync::Arc<ces_core::shape::Field>>);
    whole::build(plane, e, With { faces: faces.as_deref(), area: area.as_ref(), find, field: field.as_deref(), scale, seed: p.id })
}

/// Như develop, thêm lớp nét sau crop nếu ảnh có dùng. to: cỡ muốn có, lớn hơn thì phóng to cùng lúc.
pub fn develop_all(plane: Plane, p: &Photo, _to: Option<(usize, usize)>) -> Plane {
    #[allow(unused_mut)]
    let mut out = develop(plane, p, &p.edit);
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    crate::refine::crisp(&mut out, p, &p.edit.live(), _to);
    out
}

/// Kết quả xem một ảnh để lọc. Việc nào không được bảo làm thì để trống.
#[derive(Default)]
pub struct Look {
    pub report: Option<Report>, // đo nét, mặt, khung
    pub moment: Option<Moment>,
    pub gaze: Option<ces_core::cull::Gaze>, // mắt mở hay nhắm
}

/// want: (đo nét mặt khung, nhận khoảnh khắc, xem mắt). Làm chung một lượt thì chỉ phải mở file một lần.
pub fn look(p: &Photo, want: (bool, bool, bool)) -> Res<Look> {
    let pic = open(p, if want.0 || want.2 { BIG } else { SIDE })?;
    let rgb = pic.small(SIDE);
    let img = Bytes { w: pic.w, h: pic.h, v: pic.rgb };
    let large = img.w.max(img.h) > SIDE;
    let mut out = Look::default();
    #[allow(unused_mut, unused_variables)]
    let mut faces = None;
    if want.0 {
        let (r, f) = eyes()?.look_faces(&rgb, large.then(|| Big::new(&img.v, img.w, img.h, BIG)).as_ref())?;
        (out.report, faces) = (Some(r), Some(f));
    }
    if want.1 {
        out.moment = eyes()?.moment(judge()?, &rgb).ok();
    }
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    if want.2 {
        use ces_ai::blink::{read, Moods};
        static K: Kit<Moods> = OnceLock::new();
        let moods = K.get_or_init(|| Moods::new(model!("ai/models/face_moods.onnx"))).as_ref().map_err(String::clone)?;
        out.gaze = read(finder()?, moods, &rgb, large.then_some(&img), faces).ok();
    }
    Ok(out)
}

/// Đặc trưng cảnh của một ảnh, để học thói quen.
pub fn scene(p: &Photo) -> Res<Vec<i8>> {
    tuner()?.scene(&open(p, TUNE)?.small(TUNE), &p.edit)
}

/// Phần kết quả Auto cần cho cả loạt chụp và cho việc học thói quen. Auto màu không có.
pub type Rest = Option<(Seen, Pull, Vec<i8>)>;

/// how: 1 Auto Tone, 2 Auto màu, 3 FULL AUTO (cả hai, và trắng da nhẹ; vùng da tìm sau, ở nền). known: thói quen đã học
pub fn tune(p: &Photo, how: u8, known: &[Sample]) -> Res<(Edit, Rest)> {
    #[allow(unused_mut)]
    let mut rgb = open(p, TUNE)?.small(TUNE);
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    {
        crate::flick::apply(&mut rgb, p.id, &p.edit.live()); // đo trên ảnh đã khử nháy đèn, đã qua Auto màu
        crate::refine::cast(&mut rgb, p, &p.edit.live());
    }
    let (mut new, seen) = if how == 2 { (colour(&rgb, &p.edit), None) } else { tuner()?.tune(&rgb, &p.edit, how == 3, known).map(|t| (t.edit, Some((t.seen, t.own, t.look))))? };
    if how == 3 {
        new.skin = photo::Skin { amt: 30.0, ..Default::default() };
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        {
            new[ces_core::more::Dial::Clean] = crate::refine::advise(p);
        }
    }
    Ok((new, seen))
}

pub fn find_skin(p: &Photo) -> Res<()> {
    let s = open(p, SKIN)?.small(SKIN);
    shelf::put_area(p.id, &finder()?.find(&s)?).map_err(|e| e.to_string())
}

/// Nhận một file vừa chép vào kho (<id>_vao): đọc thông số, làm bản vừa và bản nhỏ. -> ảnh, hoặc vì sao không mở được
pub fn take_in(id: u32, name: String) -> Res<Photo> {
    let came = shelf::file(id, "_vao");
    let mut d = fs::read(&came).map_err(|e| e.to_string())?;
    let mut ext = name.rsplit_once('.').map(|t| t.1.to_lowercase()).unwrap_or_default();
    let (info, mut turn, when) = pics::shot(&d);
    let bytes = d.len() as u64;
    let raw = pics::is_raw(&ext);
    let jpg = d.starts_with(&[0xFF, 0xD8]);
    if !raw && !jpg {
        // PNG, WebP, HEIC: nhờ máy đổi sang JPG; máy đã dựng thẳng ảnh khi đổi
        crate::host::to_jpg(&came)?;
        d = fs::read(&came).map_err(|e| e.to_string())?;
        turn = 1;
    }
    if !raw {
        ext = "jpg".into();
    }
    let at = if raw { pics::embedded(&d).ok_or("không thấy JPG trong file RAW")? } else { 0 };
    let pic = pics::decode(&d[at..], turn)?;
    drop(d);
    let view = pic.small(view_side());
    let put = |part: &str, p: &Plane, q: u8| pics::encode(&Pic::from(p), q, None).and_then(|b| fs::write(shelf::file(id, part), b).map_err(|e| e.to_string()));
    put("_m.jpg", &view, 94)?;
    put("_s.jpg", &view.fit(THUMB), 86)?;
    let p = Photo { id, name, ext, raw, turn, w: pic.w as u32, h: pic.h as u32, bytes, info, when, ver: 1, ..Default::default() };
    fs::rename(&came, shelf::original(&p)).map_err(|e| e.to_string())?;
    Ok(p)
}

/// Cạnh dài lớn nhất dựng được với bộ nhớ đang trống, tối đa `want`. Chỉ cho điện thoại: hết bộ nhớ là app bị đóng. Máy tính có bộ nhớ ảo, và file xuất phải đúng
/// cỡ đã chọn; ít RAM thì `exporters` làm ít ảnh cùng lúc hơn.
fn fits(retouch: bool, w: usize, h: usize, want: usize) -> usize {
    let each = if retouch { 80.0 } else { 62.0 }; // số byte mỗi điểm ảnh lúc dựng; đo thật: 55 tới 67 (test nang), retouch thêm một bản ảnh
    let long = w.max(h);
    if !cfg!(any(target_os = "android", target_os = "ios")) { return want.min(long) }
    let most = (crate::host::free_memory() as f64 * 0.6 / each / (w * h) as f64).sqrt() * long as f64;
    want.min(long).min((most as usize).max(2048))
}

/// Cạnh dài phải mở để phần còn lại sau khi cắt khung dài `side` điểm.
pub fn before_crop(p: &Photo, side: usize) -> usize {
    let (w, h) = p.size();
    if side == 0 || p.w == 0 { side } else { (side as f64 * p.w.max(p.h) as f64 / w.max(h) as f64).ceil() as usize }
}

/// Ảnh chưa chỉnh, đủ cỡ.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn real_size(p: &Photo) -> Res<Plane> {
    base(p, 0)
}

/// Dựng một ảnh cho màn hình xem lớn.
pub fn shown(p: &Photo) -> Res<Pic> {
    let side = before_crop(p, view_side());
    let m = if p.path.is_empty() { copy(p.id, "_m.jpg")?.small(side) } else if p.edit.is_plain() { open(p, side)?.small(side) } else { base(p, side)? };
    Ok(Pic::from(&if p.edit.is_plain() { m } else { develop_all(m, p, None) }))
}

/// Dựng một ảnh để xuất, cạnh dài không quá `side` (0: cỡ gốc). want: cỡ muốn có, chỉ dùng khi ảnh được phục hồi nét sau crop. -> ảnh số thực, chưa ghi thành file
pub fn built(p: &Photo, side: usize, #[cfg_attr(any(target_os = "android", target_os = "ios"), allow(unused_variables))] want: Option<(usize, usize)>) -> Res<Plane> {
    if p.lacks_skin() && shelf::area(p.id).is_none() {
        let _ = find_skin(p); // xuất khi phần tìm da ở nền chưa tới ảnh này: tìm luôn, ảnh ra phải đủ
    }
    if p.edit.retouch.on() {
        faces(p)?;
    }
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    if crate::refine::lacks(p) {
        crate::refine::make(p, &Default::default(), &|_| ())?;
    }
    let need = before_crop(p, side);
    let to = fits(p.edit.retouch.on() || !p.edit.local.rubs.is_empty(), p.w.max(1) as usize, p.h.max(1) as usize, if need == 0 { usize::MAX } else { need });
    let plane = base(p, if p.w > 0 && to < p.w.max(p.h) as usize { to } else { 0 })?;
    let out = develop_all(plane, p, want);
    Ok(if side > 0 && out.long() > side { out.fit(side) } else { out })
}

/// Khối EXIF của file gốc.
pub fn exif(p: &Photo) -> Option<Vec<u8>> {
    let f = shelf::original(p);
    if p.raw { pics::raw_jpg(&f).ok() } else { fs::read(f).ok() }.and_then(|d| pics::carry(&d))
}

/// Dựng một ảnh thành file JPG. side 0: cỡ gốc. -> file, cạnh dài
pub fn finish(p: &Photo, side: usize, quality: u8) -> Res<(Vec<u8>, usize)> {
    let done = Pic::from(&built(p, side, None)?);
    Ok((pics::encode(&done, quality, exif(p).as_deref())?, done.w.max(done.h)))
}

// ------------------------------------------------------------ điều phối, gọi từ giao diện
/// Làm f cho từng ảnh, vài ảnh cùng lúc, thanh tiến trình tên `what`. go: trả false thì dừng, không nhận ảnh mới. -> số ảnh đã làm
pub async fn each<F: Future<Output = ()>>(ids: &[u32], what: &str, go: impl Fn() -> bool, f: impl Fn(u32) -> F) -> usize {
    each_by(hands(), ids, what, go, f).await
}

/// Số ảnh xuất cùng lúc: nén, giải mã JPG chỉ chạy một nhân nên thêm ảnh thì các nhân mới bận đều; mỗi ảnh 24 MP cần khoảng 1,6 GB lúc cao nhất.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn exporters(ids: &[u32]) -> usize {
    let big = PHOTOS.peek().iter().filter(|p| ids.contains(&p.id)).map(|p| p.w as f64 * p.h as f64).fold(1e6, f64::max);
    let ram = match RAM.load(Relaxed) { 0 => u64::MAX, r => r };
    let room = (crate::host::free_memory().min(ram) as f64 * 0.7 / (big * 68.0)) as usize;
    room.clamp(1, match HANDS.load(Relaxed) { 0 => cores().clamp(2, 8), n => n })
}

/// Như each, làm `n` ảnh cùng lúc.
pub async fn each_by<F: Future<Output = ()>>(n: usize, ids: &[u32], what: &str, go: impl Fn() -> bool, f: impl Fn(u32) -> F) -> usize {
    let (at, done) = (Cell::new(0), Cell::new(0));
    *BUSY.write() = Some((what.into(), 0, ids.len()));
    join_all((0..n).map(|_| async {
        while at.get() < ids.len() && go() {
            f(ids[at.replace(at.get() + 1)]).await;
            done.set(done.get() + 1);
            *BUSY.write() = Some((what.into(), done.get(), ids.len()));
        }
    }))
    .await;
    *BUSY.write() = None;
    done.get()
}

/// Dựng lại ảnh nhỏ trên lưới của các ảnh vừa đổi thiết lập.
pub async fn refresh(ids: Vec<u32>) {
    for id in ids {
        let Some(p) = photo(id) else { continue };
        let e = p.edit.clone();
        run(move || {
            let to = shelf::file(id, "_e.jpg");
            if e.is_plain() {
                let _ = fs::remove_file(to);
            } else if let Ok(b) = small(&p).and_then(|s| pics::encode(&Pic::from(&develop(s.plane(), &p, &e)), 84, None)) {
                let _ = shelf::put(id, "_e.jpg", &b);
            }
        })
        .await;
        change(&[id], |p| p.ver += 1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use rayon::prelude::*;

    #[test]
    fn computers_never_shrink_an_export() {
        assert_eq!(fits(true, 600_000, 400_000, usize::MAX), 600_000); // lớn hơn RAM của mọi máy
        assert_eq!(fits(false, 6000, 4000, 2048), 2048);
    }

    /// Cả đường đi của một ảnh trong kho: nhận, chấm, FULL AUTO, xuất.
    #[test]
    fn one_photo_all_the_way() {
        std::env::set_var("CES_KHO", std::env::temp_dir().join("ces_thu_kho"));
        let id = 900010;
        fs::copy(concat!(env!("CARGO_MANIFEST_DIR"), "/../autoedit/assets/khoi_dong/1_cup.jpg"), shelf::file(id, "_vao")).unwrap();
        let mut p = take_in(id, "1_cup.JPG".into()).unwrap();
        assert!(p.w == 1414 && p.h == 940 && p.ext == "jpg" && shelf::original(&p).exists());
        assert!(!look(&p, (true, false, false)).unwrap().report.unwrap().pack().is_empty());
        p.edit = tune(&p, 3, &[]).unwrap().0;
        assert!(p.edit.skin.amt == 30.0 && p.lacks_skin());
        let (b, long) = finish(&p, 1000, 92).unwrap();
        assert!(shelf::area(id).is_some());
        let out = pics::decode(&b, 1).unwrap();
        assert!(long == 1000 && out.w == 1000 && out.h == 665, "{long} {}x{}", out.w, out.h);
        shelf::drop_files(&[id]);
        assert!(!shelf::original(&p).exists());
    }

    /// Đối chiếu phần thống nhất loạt chụp trên ảnh thật: CES_LOAT="a.jpg b.jpg" cargo test --release loat -- --nocapture
    #[test]
    fn loat() {
        use ces_core::settle::{even, own, Shot};
        let Ok(list) = std::env::var("CES_LOAT") else { return };
        std::env::set_var("CES_KHO", std::env::temp_dir().join("ces_thu_kho"));
        let all: Vec<_> = list.split_whitespace().enumerate().map(|(i, f)| {
            let id = 900100 + i as u32;
            fs::copy(f, shelf::file(id, "_vao")).unwrap();
            let p = take_in(id, f.rsplit('/').next().unwrap().into()).unwrap();
            let (e, s) = tune(&p, 1, &[]).unwrap();
            shelf::drop_files(&[id]);
            (p, e, s.unwrap().0)
        }).collect();
        let shots: Vec<Shot> = all.iter().map(|(p, e, s)| Shot { when: p.when, camera: &p.info.camera, seen: s.clone(), base: own(&p.edit), edit: e.clone() }).collect();
        let new = even(&shots);
        for (i, (p, e, _)) in all.iter().enumerate() {
            let now = new.iter().find(|n| n.0 == i).map_or(e, |n| &n.1);
            println!("{} riêng: {:.2} {:.0} {:.0}  chung: {:.2} {:.0} {:.0}", p.name, e.exposure, e.shadows, e.get(29), now.exposure, now.shadows, now.get(29));
        }
    }

    /// AI Auto Tone trên nhiều ảnh thật: Exposure được đẩy bao nhiêu, mặt và áo cháy bao nhiêu. CES_TONE=danh_sach.txt CES_RA=thư mục [CES_HOW=3] [CES_DA=100: mức trắng da]
    /// cargo test --profile thu do_tone. Mỗi ảnh một dòng trong ra.csv; có CES_HINH thì ghi cả ảnh trước và sau đặt cạnh nhau.
    #[test]
    fn do_tone() {
        let (Ok(list), Ok(to)) = (std::env::var("CES_TONE"), std::env::var("CES_RA")) else { return };
        std::env::set_var("CES_KHO", format!("{to}/kho"));
        let how = std::env::var("CES_HOW").ok().and_then(|h| h.parse().ok()).unwrap_or(1u8);
        let (see, all) = (std::env::var("CES_HINH").is_ok(), fs::read_to_string(list).unwrap());
        let files: Vec<&str> = all.lines().collect();
        let rows: Vec<String> = files.par_iter().enumerate().filter_map(|(i, f)| {
            let id = 910000 + i as u32;
            fs::copy(f, shelf::file(id, "_vao")).ok()?;
            let mut p = take_in(id, format!("{i}.jpg")).ok()?;
            let raw = small_of(&p)?;
            let e = tune(&p, how, &[]).ok()?.0;
            p.edit = e.clone();
            if let Some(v) = std::env::var("CES_DA").ok().and_then(|v| v.parse().ok()) { p.edit.skin.amt = v }
            let out = built(&p, 700, None).ok()?;
            let (_, faces) = finder().ok()?.places(&raw).ok()?;
            let (w, h) = (raw.w as f32, raw.h as f32);
            let big = faces.iter().map(|f| f[2] * f[3]).fold(0f32, f32::max);
            // độ sáng giữa của vùng, phần điểm có kênh nào đó cháy
            let look = |q: &Plane, part: &dyn Fn([f32; 4]) -> [f32; 4]| -> (f32, f32) {
                let (mut l, mut n, mut hot) = (vec![], 0, 0);
                for f in faces.iter().filter(|f| f[2] * f[3] >= 0.3 * big) {
                    let [x0, y0, x1, y1] = part([f[0] / w, f[1] / h, f[2] / w, f[3] / h]).map(|v| v.clamp(0.0, 1.0));
                    for y in (y0 * q.h as f32) as usize..(y1 * q.h as f32) as usize {
                        for x in (x0 * q.w as f32) as usize..(x1 * q.w as f32) as usize {
                            let c = &q.v[(y * q.w + x) * 3..][..3];
                            n += 1;
                            hot += (c[0].max(c[1]).max(c[2]) > 0.98) as usize;
                            l.push(ces_core::plane::lab([c[0], c[1], c[2]].map(|v| v.clamp(0.0, 1.0)))[0]);
                        }
                    }
                }
                if n < 20 { return (f32::NAN, f32::NAN) }
                (ces_core::plane::percentile(&mut l, 50.0), hot as f32 / n as f32 * 100.0)
            };
            let face = |[x, y, w, h]: [f32; 4]| [x + 0.15 * w, y + 0.15 * h, x + 0.85 * w, y + 0.9 * h];
            let shirt = |[x, y, w, h]: [f32; 4]| [x - 0.35 * w, y + 1.35 * h, x + 1.35 * w, y + 3.4 * h];
            let whole = |q: &Plane| { let mut l: Vec<f32> = q.v.chunks_exact(3).map(|c| ces_core::plane::lab([c[0], c[1], c[2]].map(|v| v.clamp(0.0, 1.0)))[0]).collect(); let hot = q.v.chunks_exact(3).filter(|c| c[0].min(c[1]).min(c[2]) > 0.98).count() as f32 / l.len() as f32 * 100.0; (ces_core::plane::percentile(&mut l, 50.0), hot) };
            let (a, b) = (raw.fit(700), &out);
            let v = [look(&a, &face), look(b, &face), look(&a, &shirt), look(b, &shirt), whole(&a), whole(b)];
            if see {
                let row = a.w.min(b.w) * 3;
                let two: Vec<f32> = a.v.chunks_exact(a.w * 3).zip(b.v.chunks_exact(b.w * 3)).flat_map(|(a, b)| a[..row].iter().chain(&b[..row]).copied().collect::<Vec<_>>()).collect();
                let h = two.len() / (row * 2);
                let _ = fs::write(format!("{to}/{i:03}.jpg"), pics::encode(&Pic::from(&Plane::new(row / 3 * 2, h, 3, two)), 88, None).unwrap());
            }
            shelf::drop_files(&[id]);
            Some(format!("{i},{f},{},{:.2},{:.0},{:.0},{:.0},{:.0},{:.0},{}", faces.len(), e.exposure, e.contrast, e.highlights, e.shadows, e.whites, e.blacks, v.map(|t| format!("{:.1},{:.2}", t.0, t.1)).join(",")))
        }).collect();
        fs::write(format!("{to}/ra.csv"), rows.join("\n")).unwrap();
    }

    fn small_of(p: &Photo) -> Option<Plane> {
        Some(open(p, SKIN).ok()?.small(SKIN))
    }

    /// Đo bộ nhớ và thời gian xuất cỡ gốc: CES_NANG=anh_24MP.jpg cargo test --release nang -- --nocapture
    #[test]
    fn nang() {
        let Ok(f) = std::env::var("CES_NANG") else { return };
        std::env::set_var("CES_KHO", std::env::temp_dir().join("ces_thu_kho"));
        let peak = || fs::read_to_string("/proc/self/status").unwrap().lines().find(|l| l.starts_with("VmHWM")).unwrap().split_whitespace().nth(1).unwrap().parse::<f64>().unwrap() * 1024.0;
        let id = 900020;
        fs::copy(f, shelf::file(id, "_vao")).unwrap();
        let t = std::time::Instant::now();
        let mut p = take_in(id, "a.jpg".into()).unwrap();
        println!("nhận ảnh {} ms", t.elapsed().as_millis());
        p.edit = tune(&p, 3, &[]).unwrap().0;
        (p.edit.clarity, p.edit.texture) = (20.0, 10.0);
        let base = peak();
        for side in [2048, 4096, 0] {
            let t = std::time::Instant::now();
            let (b, long) = finish(&p, side, 92).unwrap();
            let k = long as f64 / p.w.max(p.h) as f64;
            println!("cạnh {long}: {} ms, {:.1} MB, đỉnh {:.0} MB (trước đó {:.0}), {:.0} byte mỗi điểm", t.elapsed().as_millis(), b.len() as f64 / 1e6, peak() / 1e6, base / 1e6, peak() / (p.w as f64 * p.h as f64 * k * k));
        }
        shelf::drop_files(&[id]);
    }

    /// Kết quả AI của các ảnh, để so hai bộ chạy mô hình với nhau: CES_HAI="a.jpg b.jpg" CES_RA=ra.txt [CES_ORT=0] cargo test hai_bo
    #[test]
    fn hai_bo() {
        let (Ok(list), Ok(to)) = (std::env::var("CES_HAI"), std::env::var("CES_RA")) else { return };
        let mut out = format!("{}\n", ces_ai::engine());
        let mut spent = [0u128; 3];
        for f in list.split_whitespace() {
            let pic = pics::decode(&fs::read(f).unwrap(), 1).unwrap();
            let (a, b, c, d) = (pic.small(SIDE), Big::new(&pic.rgb, pic.w, pic.h, BIG), pic.small(TUNE), pic.small(SKIN));
            let mut t = std::time::Instant::now();
            let mut lap = |i: usize| { spent[i] += t.elapsed().as_millis(); t = std::time::Instant::now(); };
            let r = eyes().unwrap().look(&a, Some(&b)).unwrap(); lap(0);
            let e = tuner().unwrap().tune(&c, &Edit::default(), true, &[]).unwrap().edit; lap(1);
            let s = finder().unwrap().find(&d).unwrap(); lap(2);
            out += &format!("{}\t{:?}\t{:?}\t{}\n", f.rsplit('/').next().unwrap(), r.pack(), e.pack(), s.skin.iter().step_by(37).map(|v| v.to_string()).collect::<Vec<_>>().join(","));
        }
        println!("{}: chấm ảnh {} ms, chỉnh sáng {} ms, tìm da {} ms", ces_ai::engine(), spent[0], spent[1], spent[2]);
        fs::write(to, out).unwrap();
    }

    /// Đo từng bước dựng và xuất: CES_VE=anh.jpg cargo test --profile thu do_ve -- --nocapture
    #[test]
    fn do_ve() {
        let Ok(f) = std::env::var("CES_VE") else { return };
        let mut t = std::time::Instant::now();
        let mut lap = |n: &str| { println!("{n}: {} ms", t.elapsed().as_millis()); t = std::time::Instant::now(); };
        let d = fs::read(f).unwrap();
        let pic = pics::decode(&d, 1).unwrap(); lap("giải mã");
        let e = tuner().unwrap().tune(&pic.small(TUNE), &Edit::default(), true, &[]).unwrap().edit; lap("FULL AUTO");
        let e = Edit { skin: photo::Skin { amt: 30.0, ..Default::default() }, ..e };
        let area = finder().unwrap().find(&pic.small(SKIN)).unwrap(); lap("tìm da");
        for side in [1024, 2048, 6000] {
            let p = if side == 6000 { pic.plane() } else { pic.small(side) }; lap(&format!("--- cạnh {side}: lấy ảnh"));
            let r = photo::render(&p.v, p.w, p.h, &e); lap("   chỉnh màu");
            photo::render(&p.v, p.w, p.h, &Edit { highlights: 0.0, shadows: 0.0, ..e.clone() }); lap("   chỉnh màu, không Highlights Shadows");
            let c = area.at(p.w, p.h); lap("   vùng da về đúng cỡ");
            let v = ces_core::white::develop(&p.v, p.w, p.h, &e, Some(&c)); lap("   chỉnh màu + trắng da");
            let q = Pic::from(&Plane::new(p.w, p.h, 3, v)); lap("   về 8 bit");
            pics::encode(&q, 95, None).unwrap(); lap("   nén JPG"); drop(r);
        }
    }

    /// Đo từng phần của FULL AUTO: CES_DO=anh.jpg cargo test --release do_tung_phan -- --nocapture
    #[test]
    fn do_tung_phan() {
        let Ok(f) = std::env::var("CES_DO") else { return };
        let mut t = std::time::Instant::now();
        let mut lap = |n: &str| { println!("{n}: {} ms", t.elapsed().as_millis()); t = std::time::Instant::now(); };
        tuner().unwrap(); lap("mở mô hình chỉnh sáng");
        finder().unwrap(); lap("mở mô hình tìm da");
        eyes().unwrap(); lap("mở mô hình chấm ảnh");
        for f in f.split_whitespace() {
            let pic = pics::decode(&fs::read(f).unwrap(), 1).unwrap(); lap(&format!("giải mã {} x {}", pic.w, pic.h));
            let (a, b) = (pic.small(TUNE), pic.small(SKIN)); lap("thu nhỏ");
            tuner().unwrap().tone(&a, &Edit::default(), true).unwrap(); lap("chỉnh sáng, màu");
            finder().unwrap().find(&b).unwrap(); lap("tìm da");
        }
    }
}
