//! Cột trái của Develop và Retouch, như bản 1.x: Navigator, Presets, Snapshots, History, dưới cùng là Copy, Paste.
use super::{js, library, keys::{sides, unfold}, Panel};
use crate::{acts, crew, model::*, pics, serve::url};
use base64::Engine;
use ces_core::photo::Edit;
use dioxus::{core::spawn_forever, prelude::*};

/// Ảnh nhỏ đang xem thử một preset ở Navigator: (ảnh, địa chỉ hình).
static TRY: GlobalSignal<Option<(u32, String)>> = Signal::global(|| None);
/// Đang gõ tên cho snapshot mới.
static NAMING: GlobalSignal<bool> = Signal::global(|| false);
/// Đang đổi tên snapshot thứ mấy.
static RENAME: GlobalSignal<Option<usize>> = Signal::global(|| None);

/// Rê chuột lên một bản chỉnh: dựng ảnh nhỏ với bản đó cho Navigator, chưa đụng gì tới ảnh.
pub fn peek(e: Option<Edit>) {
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
                *NAMING.write() = false;
                *RENAME.write() = None;
                if !*off.peek() && !t.is_empty() { done.call(t) }
            },
        }
    }
}

#[component]
pub fn Left() -> Element {
    let Some(p) = current() else { return rsx! { aside { class: "rail" } } };
    let (id, at) = (p.id, p.at);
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
                        library::Bring {}
                        button { class: "tiny", title: "Lưu thiết lập đang có thành preset (Ctrl+Shift+N)", "aria-label": "Tạo preset", onclick: |_| library::new(), "+" }
                    },
                    library::Tree {}
                }
                Panel { id: "snaps", title: "Snapshots",
                    extra: rsx! { button { class: "tiny", title: "Giữ lại bản chỉnh hiện tại (Ctrl+N)", "aria-label": "Tạo snapshot", onclick: |_| snapshot(), "+" } },
                    if *NAMING.read() {
                        Name { first: "Bản {p.snaps.len() + 1}", done: move |n: String| change(&[id], |p| { let e = p.edit.clone(); p.snaps.push((n.clone(), e)) }) }
                    }
                    for (i, (n, e)) in p.snaps.iter().enumerate() {
                        if *RENAME.read() == Some(i) {
                            Name { first: n.clone(), done: move |t: String| change(&[id], |p| if let Some(s) = p.snaps.get_mut(i) { s.0 = t.clone() }) }
                        }
                        div { class: "leaf", oncontextmenu: move |e| { e.prevent_default(); snap_menu(id, i) },
                            button { class: if *e == p.edit { "line on" } else { "line" },
                                onclick: { let (n, e) = (n.clone(), e.clone()); move |_| { let e = e.clone(); acts::apply(vec![id], &format!("Snapshot: {n}"), move |_| e.clone()) } },
                                onmouseenter: { let e = e.clone(); move |_| if !crate::settings::SETTINGS.peek().prefs.no_hover { peek(Some(e.clone())) } }, onmouseleave: |_| peek(None), span { "{n}" } }
                            button { class: "x", "aria-label": "Xoá snapshot {n}", onclick: move |_| change(&[id], |p| { p.snaps.remove(i); }), "×" }
                        }
                    }
                    if p.snaps.is_empty() && !*NAMING.read() { p { class: "hint", "Bấm + để giữ lại bản đang có, rồi thử hướng khác." } }
                }
                Panel { id: "history", title: "History",
                    extra: rsx! { button { class: "tiny", title: "Xoá lịch sử, giữ trạng thái hiện tại", "aria-label": "Xoá lịch sử", onclick: |_| forget(), "×" } },
                    for (i, (n, e)) in p.past.iter().enumerate().rev().take(80) {
                        button { key: "{i}", class: if i == at { "line on" } else if i > at { "line later" } else { "line" }, onclick: move |_| acts::undo(i as isize - at as isize),
                            onmouseenter: { let e = e.clone(); move |_| if !crate::settings::SETTINGS.peek().prefs.no_hover { peek(Some(e.clone())) } }, onmouseleave: |_| peek(None), span { "{n}" } }
                    }
                    if p.past.is_empty() { p { class: "hint", "Mỗi lần chỉnh là một bước ở đây, bấm để quay lại." } }
                }
            }
            footer {
                button { title: "Chọn mục rồi chép thiết lập của ảnh này (Ctrl+Shift+C)", onclick: |_| *SHEET.write() = Some(Sheet::Sync(false)), "Copy..." }
                button { disabled: CLIP.read().is_none(), title: "Dán thiết lập cho các ảnh đang chọn (Ctrl+Shift+V)", onclick: |_| acts::paste(), "Paste" }
            }
        }
    }
}

/// Bấm chuột phải lên một snapshot.
fn snap_menu(id: u32, i: usize) {
    use super::menubar::{act, open_at};
    open_at(vec![
        act("Cập nhật bằng thiết lập hiện tại", "", true, move || change(&[id], |p| { let e = p.edit.clone(); if let Some(s) = p.snaps.get_mut(i) { s.1 = e } })),
        act("Đổi tên...", "", true, move || *RENAME.write() = Some(i)),
        act("Xoá", "", true, move || change(&[id], |p| if i < p.snaps.len() { p.snaps.remove(i); })),
    ]);
}

/// Xoá History của ảnh đang xem, giữ trạng thái hiện tại.
pub fn forget() {
    if let Some(id) = *NOW.peek() { change(&[id], |p| { p.past = vec![("Hiện tại".into(), p.edit.clone())]; p.at = 0 }) }
}

/// Ctrl+N. Mục đang gập thì mở ra, không thì ô gõ tên nằm khuất.
pub fn snapshot() {
    sides();
    unfold("snaps");
    *NAMING.write() = true;
}
