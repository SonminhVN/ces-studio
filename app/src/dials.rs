//! Các thanh chỉnh, preset, biểu đồ sáng: phần chung của tab Develop trên máy tính và màn hình chỉnh trên điện thoại.
use crate::{model::*, stage};
use ces_core::{more::{at, Dial::{self, *}, BW, CROP, LENS, MORE, SKIN, TRANSFORM}, photo::Edit, retouch::Retouch};
use dioxus::prelude::*;

/// Thiết lập đang kéo dở của ảnh đang xem, chưa vào History.
pub static DRAFT: GlobalSignal<Option<Edit>> = Signal::global(|| None);
/// Biểu đồ sáng của ảnh đang chỉnh: 3 x 64 cột.
pub static HIST: GlobalSignal<Vec<u32>> = Signal::global(Vec::new);
/// Đang mở phần Retouch: khung hình kèm số khuôn mặt, "ảnh gốc" nghĩa là ảnh đã chỉnh màu nhưng chưa retouch.
pub static FACING: GlobalSignal<bool> = Signal::global(|| false);
/// Phủ đỏ lên vùng da mà Retouch đang làm.
pub static VEIL: GlobalSignal<bool> = Signal::global(|| false);
/// Retouch thấy gì trong một ảnh: (ảnh, số khuôn mặt, số đốm đã xoá, số người thấy răng khi đang làm trắng răng).
pub static FOUND: GlobalSignal<Option<(u32, usize, usize, Option<usize>)>> = Signal::global(|| None);

pub fn seen() -> Edit {
    DRAFT.read().clone().or_else(|| current().map(|p| p.edit)).unwrap_or_default()
}

/// (nhỏ nhất, lớn nhất, bước) của một thanh. Số thứ tự thanh: xem more.rs trong lõi.
pub fn span(i: usize) -> (f32, f32, f32) {
    const ANGLE: [Dial; 4] = [ShadowHue, MidHue, HighHue, AllHue];
    const FULL: [Dial; 27] = [Even, Clean, CleanSharp, CleanTex, CropAmt, CropFrom, Burn, ShadowSat, MidSat, HighSat, AllSat, Blending, NrLight, NrLightDetail, NrLightContrast, NrColour, NrColourDetail, NrColourSmooth, LensVigMid, SharpDetail, SharpMask, VigMid, VigFeather, VigKeep, Grain, GrainSize, GrainRough];
    let is = |d: Dial| i == at(d);
    match i {
        2 => (-5.0, 5.0, 0.01),
        SKIN | 40..MORE => (0.0, 100.0, 1.0),
        _ if ANGLE.map(at).contains(&i) => (0.0, 360.0, 1.0),
        _ if FULL.map(at).contains(&i) => (0.0, 100.0, 1.0),
        _ if is(ProfileAmount) || is(Flick) => (0.0, 200.0, 1.0),
        _ if is(Sharp) => (0.0, 150.0, 1.0),
        _ if is(SharpRadius) => (0.5, 3.0, 0.1),
        _ if is(FringePurple) || is(FringeGreen) => (0.0, 20.0, 1.0),
        _ if is(Rotate) => (-45.0, 45.0, 0.1),
        _ if is(Scale) => (50.0, 150.0, 1.0),
        _ if is(Split1) => (5.0, 45.0, 1.0),
        _ if is(Split2) => (20.0, 80.0, 1.0),
        _ if is(Split3) => (55.0, 95.0, 1.0),
        _ => (-100.0, 100.0, 1.0),
    }
}

/// Số hiện cạnh thanh.
pub fn say(min: f32, step: f32, v: f32) -> String {
    match v {
        0.0 => "0".into(),
        v if step < 0.1 => format!("{v:+.2}"),
        v if step < 1.0 && min < 0.0 => format!("{v:+.1}"),
        v if step < 1.0 => format!("{v:.1}"),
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
pub fn presets() -> [(&'static str, Edit); 11] {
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
        ("Đen trắng, tương phản", Edit { bw: true, contrast: 40.0, clarity: 20.0, blacks: -15.0, ..z() }),
        ("Đen trắng, mềm", Edit { bw: true, contrast: -10.0, highlights: -20.0, shadows: 15.0, ..z() }),
        ("Sạch tự nhiên", Edit { exposure: 0.1, highlights: -20.0, shadows: 20.0, whites: 8.0, texture: 10.0, vibrance: 12.0, ..z() }),
    ]
}

/// Nhóm của các preset có sẵn, như cây Presets của bản 1.x: (tên nhóm, số thứ tự trong presets()).
pub const GROUPS: [(&str, &[usize]); 4] = [("Màu", &[0, 1, 2, 3]), ("Đen trắng", &[7, 8, 9]), ("Chân dung", &[4, 5]), ("Thể thao / sự kiện", &[6, 10])];

/// Preset có sẵn rồi tới preset của tôi.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn all_presets() -> Vec<(String, Edit)> {
    let mine = crate::settings::SETTINGS.read().presets.iter().filter_map(|(n, e)| Some((n.clone(), Edit::unpack(e)?))).collect::<Vec<_>>();
    presets().into_iter().map(|(n, e)| (n.to_string(), e)).chain(mine).collect()
}

const fn level(heal: f32, sens: f32, even: f32, tint: f32, form: f32, teeth: f32) -> Retouch {
    Retouch { heal, sens, size: 50.0, mole: true, even, patch: 50.0, tint, form, high: 50.0, low: 50.0, body: false, off: 0, teeth, shine: 50.0 }
}

/// Bốn mức gợi ý của Retouch, như bản 1.x.
pub const LEVELS: [(&str, Retouch); 4] = [
    ("Tự nhiên", level(80.0, 50.0, 30.0, 20.0, 15.0, 0.0)),
    ("Chân dung", level(100.0, 50.0, 50.0, 40.0, 35.0, 40.0)),
    ("Kỹ (beauty)", level(100.0, 70.0, 75.0, 60.0, 50.0, 60.0)),
    ("Ảnh thể thao", level(60.0, 35.0, 35.0, 30.0, 25.0, 0.0)),
];

/// Các ảnh nhận một mức Retouch: đang chọn nhiều ảnh, có ảnh đang xem trong đó, thì là tất cả.
pub fn level_targets() -> Vec<u32> {
    let p = PICKED.read();
    if desk() && p.len() > 1 && NOW.read().is_some_and(|n| p.contains(&n)) { p.iter().copied().collect() } else { targets() }
}

/// Công cụ người dùng đã bỏ tick thì vẫn tắt.
pub fn apply_level(name: &'static str, r: Retouch) {
    crate::acts::apply(level_targets(), if r.on() { "Retouch: ".to_string() + name } else { name.into() }.as_str(), move |old| {
        let on = r.on();
        Edit { retouch: Retouch { body: old.retouch.body && on, off: if on { old.retouch.off } else { 0 }, ..r }, ..old.clone() }
    });
}

/// Đổi một ô bật tắt của Retouch.
pub fn tick(name: &str, f: fn(&mut Retouch, bool), on: bool) {
    crate::acts::apply(targets(), name, move |old| {
        let mut e = old.clone();
        f(&mut e.retouch, on);
        e
    });
}

/// Retouch thấy bao nhiêu khuôn mặt trong ảnh đang xem.
#[component]
pub fn Faces() -> Element {
    let on = seen().retouch.live().heal > 0.0;
    let found = FOUND.read().filter(|f| Some(f.0) == *NOW.read());
    rsx! {
        p { class: "faces", role: "status",
            match found {
                None => rsx! { "Đang tìm khuôn mặt..." },
                Some((_, 0, _, t)) if t.unwrap_or(0) == 0 => rsx! { "Không thấy khuôn mặt đủ lớn trong ảnh này, retouch sẽ không đổi gì." },
                Some((_, n, s, t)) => rsx! { "{n} khuôn mặt" if on { ", xoá {s} đốm" } if let Some(t) = t { ", {t} người thấy răng" } },
            }
        }
    }
}

/// Áp một preset; trắng da và retouch đang có được giữ.
pub fn apply_preset(name: &str, e: Edit) {
    preset_for(targets(), name, e);
}

pub fn preset_for(ids: Vec<u32>, name: &str, e: Edit) {
    crate::acts::apply(ids, name, move |old| over(old, &e));
}

/// Preset đè lên ảnh: phần gắn với riêng tấm ảnh (trắng da, retouch, khung cắt, ống kính, dựng thẳng, khử nhiễu, vùng cháy) giữ nguyên.
pub fn over(old: &Edit, preset: &Edit) -> Edit {
    let mut e = preset.clone();
    e.take(old, &[(SKIN, BW - 1), (BW + 1, 55), LENS[0], TRANSFORM[0], CROP[0], (at(Clean), at(Even))]);
    e.local = old.local.clone();
    e
}

/// Theo ảnh đang xem mà yêu cầu dựng lại khung hình. Chỉ khi thứ nhìn thấy được thật sự đổi.
pub fn use_stage() {
    use_hook(|| *DRAFT.write() = None);
    use_effect(|| {
        let now = *NOW.read();
        let v = shown();
        if let Some(at) = now.and_then(|n| v.iter().position(|i| *i == n)) {
            stage::ahead([at + 1, at.wrapping_sub(1)].into_iter().filter_map(|i| v.get(i).copied()).filter_map(photo).collect());
        }
    });
    let want = use_memo(|| {
        let p = current()?;
        let (face, tool) = (FACING.read().then(|| *VEIL.read()), *TOOL.read());
        let mut edit = seen();
        if tool == Tool::Lines {
            [UpRotate, UpVertical, UpHorizontal].into_iter().for_each(|d| edit[d] = 0.0); // kẻ đường trên ảnh chưa dựng thẳng
        }
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        if *crate::desk::form::PEEK.read() { edit.local.shape = Default::default() }
        let mut before = *BEFORE.read();
        if before && face.is_some() {
            (edit.retouch, before) = (Default::default(), false);
        }
        let split = if face.is_some() || tool != Tool::None { 0 } else { *SPLIT.read() };
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        let (mask, dust) = (crate::desk::local::veiled(&edit), *crate::desk::local::DUST.read());
        #[cfg(any(target_os = "android", target_os = "ios"))]
        let (mask, dust) = (None, false);
        Some((p.id, p.skin, stage::Ask { edit, before, moving: DRAFT.read().is_some(), face, uncut: tool == Tool::Crop, clip: *BURNT.read() && tool == Tool::None, mask, dust, split }))
    });
    use_effect(move || {
        if let Some((id, _, how)) = want() {
            if let Some(p) = PHOTOS.peek().iter().find(|p| p.id == id).cloned() {
                stage::ask(p, how);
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
