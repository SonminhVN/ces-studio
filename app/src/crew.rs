//! Việc nặng chạy ở luồng phụ: AI, dựng ảnh nhỏ, nhận ảnh mới, xuất. Giao diện không phải chờ việc nào.
use crate::{model::*, pics::{self, Pic, Res}, shelf};
use ces_ai::{colour, Eyes, Finder, Tuner, BIG, SIDE, SKIN, TUNE, FACES};
use ces_core::{cull::Report, habit::{Pull, Sample}, retouch::{Canvas, Face}, photo::{self, Edit}, plane::{Plane, Shrink}, settle::Seen, white};
use futures_util::future::join_all;
use std::{cell::Cell, fs, future::Future, sync::{atomic::{AtomicUsize, Ordering::Relaxed}, OnceLock}};

pub const THUMB: usize = 480;

/// Cạnh dài của bản vừa: đủ nét cho màn hình, dựng nhanh.
pub fn view_side() -> usize {
    if desk() { 2560 } else { 2048 }
}

/// Số ảnh làm cùng lúc; mỗi ảnh lại chia cho mọi nhân.
pub fn hands() -> usize {
    if desk() { (std::thread::available_parallelism().map_or(4, |n| n.get()) / 2).clamp(2, 6) } else { 2 }
}

macro_rules! model {
    ($f:literal) => { include_bytes!(concat!(env!("CARGO_MANIFEST_DIR"), "/../", $f)).to_vec() };
}

type Kit<T> = OnceLock<Res<T>>;

fn eyes() -> Res<&'static Eyes> {
    static K: Kit<Eyes> = OnceLock::new();
    K.get_or_init(|| Eyes::new(model!("autoedit/models/yolox_nano.onnx"), model!("autoedit/models/face_detection_yunet.onnx"), model!("autoedit/models/pose_mediapipe.onnx"))).as_ref().map_err(String::clone)
}

fn tuner() -> Res<&'static Tuner> {
    static K: Kit<Tuner> = OnceLock::new();
    K.get_or_init(|| Tuner::new(model!("autoedit/models/face_detection_yunet.onnx"), model!("ai/models/scene_lite0.onnx"), &model!("ai/models/tone.bin"))).as_ref().map_err(String::clone)
}

fn finder() -> Res<&'static Finder> {
    static K: Kit<Finder> = OnceLock::new();
    K.get_or_init(|| Finder::new(model!("autoedit/models/yolox_nano.onnx"), model!("autoedit/models/face_detection_yunet.onnx"), model!("autoedit/models/skin_multiclass.onnx"), model!("ai/models/face_landmarks.onnx"))).as_ref().map_err(String::clone)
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
/// Ảnh gốc đủ cỡ. Ảnh RAW: JPG nhúng lớn nhất.
fn whole(p: &Photo) -> Res<Pic> {
    let f = shelf::original(p);
    if p.raw {
        return pics::decode(&pics::raw_jpg(&f)?, p.turn);
    }
    let d = fs::read(f).map_err(|e| e.to_string())?;
    if d.starts_with(&[0xFF, 0xD8]) { pics::decode(&d, p.turn) } else { crate::host::other(&d) }
}

/// Bản vừa chưa chỉnh. Điện thoại có sẵn trong kho; máy tính thì mở file gốc, đủ nhanh nên không cất.
pub fn proxy(p: &Photo) -> Res<Pic> {
    if p.path.is_empty() {
        return copy(p.id, "_m.jpg");
    }
    let pic = whole(p)?;
    let side = view_side();
    if pic.w.max(pic.h) <= side { Ok(pic) } else { Ok(Pic::from(&pic.small(&[side]).pop().unwrap().plane())) }
}

/// Bản nhỏ chưa chỉnh, chưa có thì làm. Ảnh xem trước mà máy ảnh nhúng sẵn đủ lớn thì dùng nó, khỏi giải mã cả ảnh.
pub fn small(p: &Photo) -> Res<Pic> {
    if let Ok(s) = copy(p.id, "_s.jpg") {
        return Ok(s);
    }
    let near = if p.raw || p.path.is_empty() { None } else { ces_core::head::preview(&p.path).and_then(|d| pics::decode(&d, p.turn).ok()).filter(|q| q.w.max(q.h) >= THUMB) };
    let pic = match near { Some(q) => q, None => whole(p)? };
    let s = if pic.w.max(pic.h) > THUMB { Pic::from(&pic.small(&[THUMB]).pop().unwrap().plane()) } else { pic };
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

/// Dựng ảnh theo thiết lập, kể cả trắng da và retouch (khi đã tìm khuôn mặt, xem faces).
pub fn develop(p: &Plane, id: u32, e: &Edit) -> Plane {
    let smooth = e.retouch.on().then(|| shelf::faces(id)).flatten().map(|f| Canvas::new(p, &f).apply(p, &e.retouch));
    let p = smooth.as_ref().unwrap_or(p);
    let cover = (e.skin.amt > 0.0).then(|| shelf::area(id)).flatten().map(|a| a.at(p.w, p.h));
    Plane::new(p.w, p.h, 3, white::develop(&p.v, p.w, p.h, e, cover.as_ref()))
}

pub fn look(p: &Photo) -> Res<Report> {
    let pic = whole(p)?;
    let sizes: &[usize] = if pic.w.max(pic.h) > SIDE { &[SIDE, BIG] } else { &[SIDE] };
    let mut shots = pic.small(sizes).into_iter();
    drop(pic);
    let rgb = shots.next().unwrap().plane();
    let big = shots.next().map(Shrink::bytes);
    eyes()?.look(&rgb, big.as_ref())
}

/// Đặc trưng cảnh của một ảnh, để học thói quen.
pub fn scene(p: &Photo) -> Res<Vec<i8>> {
    tuner()?.scene(&whole(p)?.small(&[TUNE]).pop().unwrap().plane(), &p.edit)
}

/// Phần kết quả Auto cần cho cả loạt chụp và cho việc học thói quen. Auto màu không có.
pub type Rest = Option<(Seen, Pull, Vec<i8>)>;

/// how: 1 Auto Tone, 2 Auto màu, 3 FULL AUTO (cả hai, và trắng da nhẹ; vùng da tìm sau, ở nền). known: thói quen đã học
pub fn tune(p: &Photo, how: u8, known: &[Sample]) -> Res<(Edit, Rest)> {
    let pic = whole(p)?;
    let rgb = pic.small(&[TUNE]).pop().unwrap().plane();
    drop(pic);
    let (mut new, seen) = if how == 2 { (colour(&rgb, &p.edit), None) } else { tuner()?.tune(&rgb, &p.edit, how == 3, known).map(|t| (t.edit, Some((t.seen, t.own, t.look))))? };
    if how == 3 {
        new.skin = photo::Skin { amt: 30.0, ..Default::default() };
    }
    Ok((new, seen))
}

pub fn find_skin(p: &Photo) -> Res<()> {
    let s = whole(p)?.small(&[SKIN]).pop().unwrap();
    shelf::put_area(p.id, &finder()?.find(&s.plane())?).map_err(|e| e.to_string())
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
    let view = pic.small(&[view_side()]).pop().unwrap().plane();
    let put = |part: &str, p: &Plane, q: u8| pics::encode(&Pic::from(p), q, None).and_then(|b| fs::write(shelf::file(id, part), b).map_err(|e| e.to_string()));
    put("_m.jpg", &view, 94)?;
    put("_s.jpg", &view.fit(THUMB), 86)?;
    let p = Photo { id, name, ext, raw, turn, w: pic.w as u32, h: pic.h as u32, bytes, info, when, ver: 1, ..Default::default() };
    fs::rename(&came, shelf::original(&p)).map_err(|e| e.to_string())?;
    Ok(p)
}

/// Cạnh dài lớn nhất dựng được với bộ nhớ đang trống, tối đa `want`.
fn fits(retouch: bool, w: usize, h: usize, want: usize) -> usize {
    let each = if retouch { 80.0 } else { 62.0 }; // số byte mỗi điểm ảnh lúc dựng; đo thật: 55 tới 67 (test nang), retouch thêm một bản ảnh
    let long = w.max(h);
    let most = (crate::host::free_memory() as f64 * 0.6 / each / (w * h) as f64).sqrt() * long as f64;
    want.min(long).min((most as usize).max(2048))
}

/// Dựng một ảnh để xuất, cạnh dài không quá `side` (0: cỡ gốc). -> ảnh số thực, chưa ghi thành file
pub fn built(p: &Photo, side: usize) -> Res<Plane> {
    if p.lacks_skin() && shelf::area(p.id).is_none() {
        let _ = find_skin(p); // xuất khi phần tìm da ở nền chưa tới ảnh này: tìm luôn, ảnh ra phải đủ
    }
    if p.edit.retouch.on() {
        faces(p)?;
    }
    let pic = whole(p)?;
    let to = fits(p.edit.retouch.on(), pic.w, pic.h, if side == 0 { usize::MAX } else { side });
    let plane = if to < pic.w.max(pic.h) { pic.small(&[to]).pop().unwrap().plane() } else { pic.plane() };
    drop(pic);
    Ok(develop(&plane, p.id, &p.edit))
}

/// Khối EXIF của file gốc.
pub fn exif(p: &Photo) -> Option<Vec<u8>> {
    let f = shelf::original(p);
    if p.raw { pics::raw_jpg(&f).ok() } else { fs::read(f).ok() }.and_then(|d| pics::carry(&d))
}

/// Dựng một ảnh thành file JPG. side 0: cỡ gốc. -> file, cạnh dài
pub fn finish(p: &Photo, side: usize, quality: u8) -> Res<(Vec<u8>, usize)> {
    let done = Pic::from(&built(p, side)?);
    Ok((pics::encode(&done, quality, exif(p).as_deref())?, done.w.max(done.h)))
}

// ------------------------------------------------------------ điều phối, gọi từ giao diện
/// Làm f cho từng ảnh, vài ảnh cùng lúc, thanh tiến trình tên `what`. go: trả false thì dừng, không nhận ảnh mới. -> số ảnh đã làm
pub async fn each<F: Future<Output = ()>>(ids: &[u32], what: &str, go: impl Fn() -> bool, f: impl Fn(u32) -> F) -> usize {
    let (at, done) = (Cell::new(0), Cell::new(0));
    *BUSY.write() = Some((what.into(), 0, ids.len()));
    join_all((0..hands()).map(|_| async {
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
            } else if let Ok(b) = small(&p).and_then(|s| pics::encode(&Pic::from(&develop(&s.plane(), id, &e)), 84, None)) {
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

    /// Cả đường đi của một ảnh trong kho: nhận, chấm, FULL AUTO, xuất.
    #[test]
    fn one_photo_all_the_way() {
        std::env::set_var("CES_KHO", std::env::temp_dir().join("ces_thu_kho"));
        let id = 900010;
        fs::copy(concat!(env!("CARGO_MANIFEST_DIR"), "/../autoedit/assets/khoi_dong/1_cup.jpg"), shelf::file(id, "_vao")).unwrap();
        let mut p = take_in(id, "1_cup.JPG".into()).unwrap();
        assert!(p.w == 1414 && p.h == 940 && p.ext == "jpg" && shelf::original(&p).exists());
        assert!(!look(&p).unwrap().pack().is_empty());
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
            let mut s = pic.small(&[TUNE, SKIN]).into_iter(); let (a, b) = (s.next().unwrap().plane(), s.next().unwrap().plane()); lap("thu nhỏ");
            tuner().unwrap().tone(&a, &Edit::default(), true).unwrap(); lap("chỉnh sáng, màu");
            finder().unwrap().find(&b).unwrap(); lap("tìm da");
        }
    }
}
