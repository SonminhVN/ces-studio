//! Cột trái của Develop và Retouch, như bản 1.x: Navigator, Presets, Snapshots, History, dưới cùng là Copy, Paste.
use super::{js, keys::{sides, unfold}, Panel};
use crate::{acts, crew, dials::*, model::*, pics, serve::url, settings::{tweak, SETTINGS}};
use base64::Engine;
use ces_core::photo::Edit;
use dioxus::{core::spawn_forever, prelude::*};

/// Ảnh nhỏ đang xem thử một preset ở Navigator: (ảnh, địa chỉ hình).
static TRY: GlobalSignal<Option<(u32, String)>> = Signal::global(|| None);
/// Đang gõ tên cho preset mới (true) hay snapshot mới (false).
static NAMING: GlobalSignal<Option<bool>> = Signal::global(|| None);

/// Rê chuột lên một bản chỉnh: dựng ảnh nhỏ với bản đó cho Navigator, chưa đụng gì tới ảnh.
fn peek(e: Option<Edit>) {
    static TURN: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
    use std::sync::atomic::Ordering::Relaxed;
    let me = TURN.fetch_add(1, Relaxed) + 1;
    let (Some(e), Some(p)) = (e, current()) else {
        *TRY.write() = None;
        return;
    };
    spawn_forever(async move {
        let id = p.id;
        let made = crew::run(move || crew::small(&p).and_then(|s| pics::encode(&pics::Pic::from(&crew::develop(s.plane(), &p, &e)), 84, None))).await;
        if let (Some(Ok(b)), true) = (made, TURN.load(Relaxed) == me) {
            *TRY.write() = Some((id, format!("data:image/jpeg;base64,{}", base64::engine::general_purpose::STANDARD.encode(b))));
        }
    });
}

/// Ô gõ tên: Enter hoặc bấm ra ngoài là nhận, Esc là thôi.
#[component]
fn Name(first: String, done: EventHandler<String>) -> Element {
    let mut text = use_signal(|| first.clone());
    let mut off = use_signal(|| false);
    rsx! {
        input {
            class: "name", r#type: "text", value: "{text}", "aria-label": "Đặt tên",
            onmounted: move |e| async move { let _ = e.set_focus(true).await; js("document.activeElement?.select?.()".into()); },
            oninput: move |e| text.set(e.value()),
            onkeydown: move |e| if e.key() == Key::Escape { off.set(true) },
            onblur: move |_| {
                let t = text.peek().trim().to_string();
                *NAMING.write() = None;
                if !*off.peek() && !t.is_empty() { done.call(t) }
            },
        }
    }
}

fn keep_preset(name: String) {
    let Some(p) = current() else { return };
    let e = Edit { skin: Default::default(), retouch: Default::default(), auto_mix: vec![], auto_lum: vec![], ..p.edit };
    tweak(|s| {
        s.presets.retain(|x| x.0 != name);
        s.presets.push((name.clone(), e.pack()));
        s.presets.sort_by(|a, b| a.0.cmp(&b.0));
    });
    *NOTE.write() = format!("Đã lưu preset {name}");
}

/// Đọc preset Lightroom (.xmp): các thanh Basic, Color Mixer, đen trắng. Phần khác của preset thì app chưa có nên bỏ qua.
fn lightroom(t: &str) -> Option<Edit> {
    let num = |k: &str| -> Option<f32> {
        let at = t.find(&format!("crs:{k}=\"")).map(|i| i + k.len() + 6).or_else(|| t.find(&format!("<crs:{k}>")).map(|i| i + k.len() + 6))?;
        t[at..].split(['"', '<']).next()?.trim().parse().ok()
    };
    let mut e = Edit::default();
    let mut any = false;
    for (i, k) in ["IncrementalTemperature", "IncrementalTint", "Exposure2012", "Contrast2012", "Highlights2012", "Shadows2012", "Whites2012", "Blacks2012", "Texture", "Clarity2012", "Vibrance", "Saturation"].iter().enumerate() {
        if let Some(v) = num(k) { e.set(i, v); any = true }
    }
    for (part, k) in ["Hue", "Saturation", "Luminance"].iter().enumerate() {
        for (c, name) in ["Red", "Orange", "Yellow", "Green", "Aqua", "Blue", "Purple", "Magenta"].iter().enumerate() {
            if let Some(v) = num(&format!("{k}Adjustment{name}")) { e.set(12 + part * 8 + c, v); any = true }
        }
    }
    e.bw = t.contains("crs:ConvertToGrayscale=\"True\"") || t.contains("<crs:ConvertToGrayscale>True<");
    (any || e.bw).then_some(e)
}

fn bring() {
    spawn_forever(async {
        let Some(files) = rfd::AsyncFileDialog::new().set_title("Preset Lightroom (.xmp)").add_filter("Preset", &["xmp"]).pick_files().await else { return };
        let got: Vec<(String, Vec<f32>)> = files.iter().filter_map(|f| Some((f.path().file_stem()?.to_string_lossy().to_string(), lightroom(&std::fs::read_to_string(f.path()).ok()?)?.pack()))).collect();
        let (n, all) = (got.len(), files.len());
        tweak(|s| {
            s.presets.retain(|x| !got.iter().any(|g| g.0 == x.0));
            s.presets.extend(got);
            s.presets.sort_by(|a, b| a.0.cmp(&b.0));
        });
        *NOTE.write() = if n == all { format!("Đã nhập {n} preset vào Preset của tôi") } else { format!("Đã nhập {n} / {all} preset, các file còn lại không có thiết lập nào app dùng được") };
    });
}

/// Một nhóm trong cây preset. Mặc định gập, như bản 1.x.
#[component]
fn Group(name: String, items: Vec<(String, Edit)>, mine: bool) -> Element {
    let key = format!("+{name}");
    let open = SETTINGS.read().closed.contains(&key) || mine;
    rsx! {
        if !mine {
            button { class: if open { "tree open" } else { "tree" }, "aria-expanded": open, onclick: move |_| tweak(|s| if open { s.closed.retain(|c| *c != key) } else { s.closed.push(key.clone()) }), "Có sẵn · {name}" }
        } else {
            p { class: "tree", "Preset của tôi" }
        }
        if open {
            for (n, e) in items {
                div { key: "{n}", class: "leaf",
                    button { class: "line", title: "Bấm để áp, rê chuột để xem thử ở Navigator",
                        onclick: { let (n, e) = (n.clone(), e.clone()); move |_| { peek(None); apply_preset(&n, e.clone()) } },
                        onmouseenter: { let e = e.clone(); move |_| if let Some(p) = current() { peek(Some(over(&p.edit, &e))) } },
                        onmouseleave: |_| peek(None),
                        span { "{n}" }
                    }
                    if mine {
                        button { class: "x", title: "Xoá preset này", "aria-label": "Xoá preset {n}", onclick: { let n = n.clone(); move |_| tweak(|s| s.presets.retain(|x| x.0 != n)) }, "×" }
                    }
                }
            }
        }
    }
}

#[component]
pub fn Left() -> Element {
    let Some(p) = current() else { return rsx! { aside { class: "rail" } } };
    let (id, at) = (p.id, p.at);
    let have = presets();
    let mine: Vec<(String, Edit)> = all_presets().split_off(have.len());
    let shown = TRY.read().clone().filter(|t| t.0 == id).map_or_else(|| url("t", id, p.ver), |t| t.1);
    use_effect(|| {
        let _ = (NOW.read(), PAGE.read());
        js("requestAnimationFrame(cesNav)".into());
    });
    rsx! {
        aside { class: "rail left",
            div { class: "scroll",
                Panel { id: "nav", title: "Navigator",
                    extra: rsx! { div { class: "zooms", for (k, t) in [("fit", "FIT"), ("fill", "FILL"), ("one", "1:1"), ("two", "2:1")] { button { key: "{k}", "data-z": "{k}", onclick: move |_| js(format!("cesZoom('{k}')")), "{t}" } } } },
                    div { id: "nav", style: "--r:{p.ratio()}", img { src: "{shown}", alt: "", draggable: "false" } i { id: "navframe" } }
                }
                Panel { id: "presets", title: "Presets",
                    extra: rsx! {
                        button { class: "tiny", title: "Nhập preset Lightroom (.xmp)", onclick: |_| bring(), "Nhập" }
                        button { class: "tiny", title: "Lưu thiết lập đang có thành preset (Ctrl+Shift+N)", "aria-label": "Tạo preset", onclick: |_| new_preset(), "+" }
                    },
                    for (g, items) in GROUPS {
                        Group { key: "{g}", name: g, mine: false, items: items.iter().map(|i| (have[*i].0.to_string(), have[*i].1.clone())).collect::<Vec<_>>() }
                    }
                    Group { name: "", mine: true, items: mine }
                    if *NAMING.read() == Some(true) { Name { first: "Preset mới", done: keep_preset } }
                }
                Panel { id: "snaps", title: "Snapshots",
                    extra: rsx! { button { class: "tiny", title: "Giữ lại bản chỉnh hiện tại (Ctrl+N)", "aria-label": "Tạo snapshot", onclick: |_| snapshot(), "+" } },
                    if *NAMING.read() == Some(false) {
                        Name { first: "Bản {p.snaps.len() + 1}", done: move |n: String| change(&[id], |p| { let e = p.edit.clone(); p.snaps.push((n.clone(), e)) }) }
                    }
                    for (i, (n, e)) in p.snaps.iter().enumerate() {
                        div { key: "{i}", class: "leaf",
                            button { class: if *e == p.edit { "line on" } else { "line" },
                                onclick: { let (n, e) = (n.clone(), e.clone()); move |_| { let e = e.clone(); acts::apply(vec![id], &format!("Snapshot: {n}"), move |_| e.clone()) } },
                                onmouseenter: { let e = e.clone(); move |_| peek(Some(e.clone())) }, onmouseleave: |_| peek(None), span { "{n}" } }
                            button { class: "x", "aria-label": "Xoá snapshot {n}", onclick: move |_| change(&[id], |p| { p.snaps.remove(i); }), "×" }
                        }
                    }
                    if p.snaps.is_empty() && NAMING.read().is_none() { p { class: "hint", "Bấm + để giữ lại bản đang có, rồi thử hướng khác." } }
                }
                Panel { id: "history", title: "History",
                    extra: rsx! { button { class: "tiny", title: "Xoá lịch sử, giữ trạng thái hiện tại", "aria-label": "Xoá lịch sử", onclick: move |_| change(&[id], |p| { p.past = vec![("Hiện tại".into(), p.edit.clone())]; p.at = 0 }), "×" } },
                    for (i, (n, e)) in p.past.iter().enumerate().rev().take(80) {
                        button { key: "{i}", class: if i == at { "line on" } else if i > at { "line later" } else { "line" }, onclick: move |_| acts::undo(i as isize - at as isize),
                            onmouseenter: { let e = e.clone(); move |_| peek(Some(e.clone())) }, onmouseleave: |_| peek(None), span { "{n}" } }
                    }
                    if p.past.is_empty() { p { class: "hint", "Mỗi lần chỉnh là một bước ở đây, bấm để quay lại." } }
                }
            }
            footer {
                button { title: "Chép thiết lập của ảnh này (Ctrl+Shift+C)", onclick: |_| acts::copy(), "Copy" }
                button { class: "dots3", title: "Chọn mục để chép, đồng bộ (Ctrl+Shift+S)", "aria-label": "Chọn mục để chép", onclick: |_| { let many = PICKED.peek().len() > 1; *SHEET.write() = Some(Sheet::Sync(many)) }, "..." }
                button { disabled: CLIP.read().is_none(), title: "Dán cho ảnh này (Ctrl+Shift+V)", onclick: |_| acts::paste(), "Paste" }
            }
        }
    }
}

/// Ctrl+N. Mục đang gập thì mở ra, không thì ô gõ tên nằm khuất.
pub fn snapshot() {
    sides();
    unfold("snaps");
    *NAMING.write() = Some(false);
}

/// Ctrl+Shift+N
pub fn new_preset() {
    sides();
    unfold("presets");
    *NAMING.write() = Some(true);
}

#[cfg(test)]
mod tests {
    #[test]
    fn reads_lightroom_presets() {
        let e = super::lightroom("<x crs:Exposure2012=\"+0.35\" crs:Highlights2012=\"-40\" crs:HueAdjustmentGreen=\"-20\" crs:LuminanceAdjustmentOrange=\"+12\" crs:Clarity2012=\"8\"/>").unwrap();
        assert_eq!((e.exposure, e.highlights, e.hue[3], e.lum[1], e.clarity, e.bw), (0.35, -40.0, -20.0, 12.0, 8.0, false));
        assert!(super::lightroom("<a><crs:ConvertToGrayscale>True</crs:ConvertToGrayscale><crs:Contrast2012>5</crs:Contrast2012></a>").is_some_and(|e| e.bw && e.contrast == 5.0));
        assert!(super::lightroom("<a/>").is_none());
    }
}
