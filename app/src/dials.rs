//! Các thanh chỉnh, preset, biểu đồ sáng: phần chung của tab Develop trên máy tính và màn hình chỉnh trên điện thoại.
use crate::{model::*, stage};
use ces_core::photo::Edit;
use dioxus::prelude::*;

/// Thiết lập đang kéo dở của ảnh đang xem, chưa vào History.
pub static DRAFT: GlobalSignal<Option<Edit>> = Signal::global(|| None);
/// Biểu đồ sáng của ảnh đang chỉnh: 3 x 64 cột.
pub static HIST: GlobalSignal<Vec<u32>> = Signal::global(Vec::new);

pub fn seen() -> Edit {
    DRAFT.read().clone().or_else(|| current().map(|p| p.edit)).unwrap_or_default()
}

/// Các thanh ngoài 36 thanh của Edit::dials: trắng da (Mức, Sáng, Hồng, Đậm).
pub const SKIN: usize = 36;

pub fn get(e: &Edit, i: usize) -> f32 {
    match i {
        36 => e.skin.amt,
        37 => e.skin.light,
        38 => e.skin.pink,
        39 => e.skin.sat,
        _ => e.get(i),
    }
}

pub fn set(e: &mut Edit, i: usize, v: f32) {
    match i {
        36 => e.skin.amt = v,
        37 => e.skin.light = v,
        38 => e.skin.pink = v,
        39 => e.skin.sat = v,
        _ => e.set(i, v),
    }
}

/// (nhỏ nhất, lớn nhất, bước) của một thanh.
pub fn span(i: usize) -> (f32, f32, f32) {
    match i { 2 => (-5.0, 5.0, 0.05), SKIN => (0.0, 100.0, 1.0), _ => (-100.0, 100.0, 1.0) }
}

/// Số hiện cạnh thanh.
pub fn text(i: usize, v: f32) -> String {
    let (min, _, step) = span(i);
    match v {
        0.0 => "0".into(),
        v if step < 1.0 => format!("{v:+.2}"),
        v if min < 0.0 => format!("{v:+.0}"),
        v => format!("{v:.0}"),
    }
}

pub const TEMP: &str = "linear-gradient(90deg,#3f6fc4,#8a8a8a,#d9a93a)";
pub const TINT: &str = "linear-gradient(90deg,#4d9a4d,#8a8a8a,#b956a8)";
pub const COLOURS: [(&str, f32); 8] = [("Đỏ", 0.0), ("Cam", 30.0), ("Vàng", 58.0), ("Xanh lá", 115.0), ("Xanh ngọc", 180.0), ("Xanh dương", 220.0), ("Tím", 272.0), ("Hồng tím", 312.0)];

/// Nền thanh của Color Mixer. part: 0 Hue, 1 Saturation, 2 Luminance; i: màu thứ mấy.
pub fn groove(part: usize, i: usize) -> String {
    let h = COLOURS[i].1;
    match part {
        0 => format!("linear-gradient(90deg,hsl({} 70% 50%),hsl({h} 70% 50%),hsl({} 70% 50%))", h - 30.0, h + 30.0),
        1 => format!("linear-gradient(90deg,#777,hsl({h} 80% 50%))"),
        _ => format!("linear-gradient(90deg,#000,hsl({h} 70% 50%),#fff)"),
    }
}

/// Preset có sẵn của bản 1.x dùng được với các thanh đã có ở đây.
pub fn presets() -> [(&'static str, Edit); 8] {
    let z = Edit::default;
    [
        ("Tươi sáng", Edit { vibrance: 25.0, clarity: 10.0, contrast: 10.0, ..z() }),
        ("Ấm áp", Edit { temp: 15.0, vibrance: 10.0, ..z() }),
        ("Mát", Edit { temp: -12.0, tint: 3.0, ..z() }),
        ("Tương phản cao", Edit { contrast: 35.0, clarity: 15.0, blacks: -10.0, whites: 10.0, ..z() }),
        ("Da mịn", Edit { texture: -20.0, clarity: -10.0, vibrance: 10.0, ..z() }),
        ("Sáng da", Edit { exposure: 0.2, shadows: 20.0, lum: [0.0, 15.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], sat: [0.0, -8.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], ..z() }),
        ("Sân cỏ đêm", Edit {
            hue: [0.0, -6.0, 14.0, -32.0, 4.0, 10.0, 0.0, 0.0], sat: [0.0, 0.0, 8.0, 28.0, 0.0, 6.0, 0.0, 0.0], lum: [0.0, 0.0, 0.0, 4.0, -4.0, -4.0, 0.0, 0.0], ..z()
        }),
        ("Đen trắng", Edit { bw: true, contrast: 14.0, ..z() }),
    ]
}

/// Áp một preset; trắng da đang có được giữ.
pub fn apply_preset(name: &'static str, e: Edit) {
    crate::acts::apply(targets(), name, move |old| Edit { skin: old.skin, ..e.clone() });
}

/// Theo ảnh đang xem mà yêu cầu dựng lại khung hình. Chỉ khi thứ nhìn thấy được thật sự đổi.
pub fn use_stage() {
    use_hook(|| *DRAFT.write() = None);
    let want = use_memo(|| {
        let p = current()?;
        Some((p.id, seen(), p.skin, *BEFORE.read(), DRAFT.read().is_some()))
    });
    use_effect(move || {
        if let Some((id, e, _, before, moving)) = want() {
            if let Some(p) = PHOTOS.peek().iter().find(|p| p.id == id).cloned() {
                stage::ask(p, e, before, moving);
            }
        }
    });
}

#[component]
pub fn Histogram() -> Element {
    let h = HIST.read();
    if h.len() < 192 {
        return rsx! { svg { class: "hist" } };
    }
    let mut all: Vec<u32> = h.iter().copied().collect();
    all.sort_unstable();
    let top = all[all.len() * 98 / 100].max(1) as f32;
    let line = |k: usize| (0..64).map(|i| format!("L{} {:.1}", i as f32 * 100.0 / 63.0, 36.0 - 34.0 * (h[k * 64 + i] as f32 / top).min(1.0).sqrt())).collect::<String>();
    rsx! {
        svg { class: "hist", view_box: "0 0 100 36", preserve_aspect_ratio: "none", "aria-hidden": "true",
            for (k, c) in ["#b04545", "#3f9b52", "#4a72d6"].into_iter().enumerate() {
                path { key: "{k}", d: "M0 36{line(k)}L100 36Z", fill: c }
            }
        }
    }
}
