//! Photo Merge: ghép các ảnh đang chọn thành HDR, Panorama, HDR Panorama. Xem trước ở cỡ nhỏ, bấm Ghép thì dựng từ ảnh gốc, lưu cạnh ảnh đầu tiên và
//! hiện luôn trong lưới. Cách ghép nằm ở ces_core::merge.
use super::{boxes::Frame, export::{Check, Field, Pick}};
use crate::{crew, folder, host, model::*, pics, ship};
use ces_core::{merge, plane::Plane};
use dioxus::{core::spawn_forever, prelude::*};
use crate::pics::Pic;
use std::{path::Path, sync::Mutex};

const SIDE: usize = 900; // cạnh dài lúc xem trước
/// Hình xem trước, trả ở /ces/o/ghep/<số>.
pub static SHOW: Mutex<Vec<u8>> = Mutex::new(Vec::new());

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Fuse {
    Hdr,
    Pano,
    HdrPano,
}

#[derive(Clone, PartialEq)]
struct How {
    align: bool,
    ghost: u8,
    flat: bool,
    crop: bool,
    each: usize, // số tấm mỗi bộ HDR, 0: tự đoán
}

/// Ảnh đang chọn, theo thứ tự chụp.
fn picked() -> Vec<Photo> {
    let mut v: Vec<Photo> = PHOTOS.peek().iter().filter(|p| PICKED.peek().contains(&p.id)).cloned().collect();
    v.sort_by(|a, b| a.when.total_cmp(&b.when).then_with(|| a.name.cmp(&b.name)));
    v
}

pub fn ask(kind: Fuse) {
    if PICKED.peek().len() < 2 {
        *NOTE.write() = "Photo Merge: chọn ít nhất 2 ảnh để ghép (Ctrl hoặc Shift và bấm)".into();
    } else if BUSY.peek().is_none() {
        *SHEET.write() = Some(Sheet::Fuse(kind));
    }
}

/// side 0: cỡ lớn nhất mà bộ nhớ còn trống cho phép.
fn make(kind: Fuse, list: &[Photo], how: &How, side: usize) -> Result<Plane, String> {
    let free = host::free_memory() as f64 * 0.7;
    let all: f64 = list.iter().map(|p| p.w.max(1) as f64 * p.h.max(1) as f64).sum();
    // mỗi điểm ảnh cần chừng 44 byte lúc cao nhất
    let k = (free / (all * 44.0)).sqrt();
    let open = |p: &Photo| crew::base(p, if side > 0 { side } else if k < 1.0 { (p.w.max(p.h) as f64 * k) as usize } else { 0 });
    let all_open = |l: &[Photo]| l.iter().map(open).collect::<Result<Vec<_>, _>>();
    let most = ((free / 48.0) as usize).clamp(4_000_000, 120_000_000);
    match kind {
        Fuse::Hdr => merge::hdr(all_open(list)?, how.align, how.ghost),
        Fuse::Pano => merge::panorama(&all_open(list)?, how.flat, how.crop, most),
        Fuse::HdrPano => {
            let bias: Vec<Option<f32>> = list.iter().map(|p| crew::exif(p).and_then(|d| pics::bias(&d))).collect();
            let sets: Vec<Plane> = list.chunks(merge::sets(&bias, how.each)?).map(|l| merge::hdr(all_open(l)?, how.align, how.ghost)).collect::<Result<_, _>>()?;
            merge::panorama(&sets, how.flat, how.crop, most)
        }
    }
}

fn run(kind: Fuse, how: How) {
    let (list, name, end) = (picked(), NAMES[kind as usize], ["-HDR", "-Pano", "-HDR-Pano"][kind as usize]);
    *SHEET.write() = None;
    *BUSY.write() = Some((format!("Đang ghép {name}: {} ảnh", list.len()), 0, 0));
    spawn_forever(async move {
        let got = crew::run(move || {
            let p = make(kind, &list, &how, 0)?;
            let (w, h) = (p.w, p.h);
            let first = Path::new(&list[0].path);
            let to = ship::fresh(first.with_file_name(format!("{}{end}.jpg", first.file_stem().unwrap_or_default().to_string_lossy())), |_| false);
            let jpg = pics::encode(&Pic::from(&p), 96, crew::exif(&list[list.len() / 2]).as_deref())?;
            std::fs::write(&to, jpg).map_err(|e| format!("không ghi được {}: {e}", to.display()))?;
            Ok::<_, String>((to, w, h))
        }).await.unwrap_or_else(|| Err("máy không đủ bộ nhớ".into()));
        *BUSY.write() = None;
        match got {
            Ok((to, w, h)) => {
                let file = to.file_name().unwrap_or_default().to_string_lossy().to_string();
                if let Some(id) = folder::bring_in(vec![to]).await.first() { pick(*id) }
                *NOTE.write() = format!("Đã ghép {name}: {file}, {w} x {h}");
            }
            Err(e) => *NOTE.write() = format!("Ghép {name} không thành công: {e}"),
        }
    });
}

const NAMES: [&str; 3] = ["HDR", "Panorama", "HDR Panorama"];

#[component]
pub fn FuseBox(kind: Fuse) -> Element {
    let mut how = use_signal(|| How { align: true, ghost: 0, flat: false, crop: true, each: 0 });
    // (số hình, đang tính, lỗi)
    let mut state = use_signal(|| (0u32, true, None::<String>));
    let mut turn = use_signal(|| 0u32);
    use_effect(move || {
        let h = how.read().clone();
        let me = *turn.peek() + 1;
        turn.set(me);
        state.write().1 = true;
        spawn(async move {
            let list = picked();
            let got = crew::run(move || make(kind, &list, &h, SIDE).and_then(|p| Ok((pics::encode(&Pic::from(&if p.long() > SIDE { p.fit(SIDE) } else { p }), 88, None)?,)))).await.unwrap_or_else(|| Err("máy không đủ bộ nhớ".into()));
            if *turn.peek() != me { return }
            match got {
                Ok((jpg,)) => { *SHOW.lock().unwrap() = jpg; state.set((me, false, None)) }
                Err(e) => state.set((0, false, Some(e))),
            }
        });
    });
    let (h, (n, busy, bad)) = (how.read().clone(), state.read().clone());
    let (hdr, pano) = (kind != Fuse::Pano, kind != Fuse::Hdr);
    let count = PICKED.read().len();
    rsx! {
        Frame { title: format!("Photo Merge: {}", NAMES[kind as usize]), class: "fuse",
            div { class: if busy { "scene busy" } else { "scene" },
                if let Some(e) = &bad { p { role: "alert", "Không ghép được: {e}" } } else if n > 0 { img { src: "/ces/o/ghep/{n}", alt: "Bản xem trước" } }
                if busy { p { role: "status", "Đang tạo bản xem trước…" } }
            }
            if hdr {
                Field { name: "HDR", Check { on: h.align, text: "Canh các tấm cho khớp nhau", set: move |v| how.write().align = v } }
                Field { name: "Khử bóng ma", Pick { value: h.ghost.to_string(), options: vec![("0", "Tắt"), ("1", "Nhẹ"), ("2", "Vừa"), ("3", "Mạnh")], set: move |v: String| how.write().ghost = v.parse().unwrap_or(0), label: "Khử bóng ma" } span { class: "hint", "Người, vật di chuyển giữa các tấm" } }
            }
            if pano {
                Field { name: "Kiểu chiếu", Pick { value: (h.flat as u8).to_string(), options: vec![("0", "Spherical: toàn cảnh, góc rộng"), ("1", "Flat: ảnh tài liệu, bảng, tường")], set: move |v: String| how.write().flat = v == "1", label: "Kiểu chiếu" } }
                Field { name: "", Check { on: h.crop, text: "Cắt bỏ viền trống", set: move |v| how.write().crop = v } }
            }
            if kind == Fuse::HdrPano {
                Field { name: "Mỗi bộ HDR", Pick { value: h.each.to_string(), options: vec![("0", "Tự đoán theo bù sáng"), ("2", "2 tấm"), ("3", "3 tấm"), ("4", "4 tấm"), ("5", "5 tấm"), ("7", "7 tấm"), ("9", "9 tấm")], set: move |v: String| how.write().each = v.parse().unwrap_or(0), label: "Số tấm mỗi bộ HDR" } }
            }
            p { class: "hint", "{count} ảnh, theo thứ tự chụp. Bản ghép thật dựng từ ảnh gốc, chưa tính phần đã chỉnh, và lưu cạnh ảnh đầu tiên." }
            footer {
                button { onclick: |_| *SHEET.write() = None, "Huỷ" }
                button { class: "primary", disabled: busy || bad.is_some(), onclick: move |_| run(kind, how.peek().clone()), "Ghép" }
            }
        }
    }
}
