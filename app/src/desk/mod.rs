//! Giao diện máy tính: bốn tab Culling, Develop, Retouch, Export, làm bằng chuột và phím tắt như bản 1.x.
mod cull;
mod develop;
pub mod export;
mod home;
mod ingest;
mod left;
mod menu;
mod retouch;

use crate::{acts, dials::{FOUND, HIST, VEIL}, folder, look, model::*, serve, settings::{tweak, SETTINGS}, sift, stage, take};
use dioxus::{core::spawn_forever, document, html::HasFileData, prelude::*};
use std::time::Duration;

/// Phần lưới đang nhìn thấy: cuộn tới đâu, cao, rộng (điểm ảnh).
static PORT: GlobalSignal<(f32, f32, f32)> = Signal::global(|| (0.0, 800.0, 1000.0));

#[derive(serde::Deserialize, Default)]
#[serde(default)]
struct Word {
    t: String,
    n: u64,
    k: String,
    a: f32,
    b: f32,
    c: f32,
}

const CTRL: u64 = 1;
const SHIFT: u64 = 2;

/// Nghe tin từ desk.js.
async fn listen() {
    let mut hub = document::eval("tell = m => dioxus.send(m); await new Promise(() => {});");
    while let Ok(w) = hub.recv::<Word>().await {
        match w.t.as_str() {
            "port" => {
                let new = (w.a, w.b, w.c);
                if *PORT.peek() != new {
                    *PORT.write() = new;
                }
            }
            "zoom" => look::whole(w.n as u32),
            "key" => key(&w.k, w.n),
            "tab" if !PHOTOS.peek().is_empty() && SHEET.peek().is_none() => match w.n {
                1 => *PAGE.write() = Page::Grid,
                2 => go(Page::Develop),
                3 => go(Page::Retouch),
                _ => go(Page::Export),
            },
            _ => {}
        }
    }
}

/// Một mục gập mở được. Nhớ trạng thái giữa các lần mở app.
#[component]
pub fn Panel(id: &'static str, title: &'static str, #[props(default = rsx! {})] extra: Element, children: Element) -> Element {
    let open = !SETTINGS.read().closed.iter().any(|c| c == id);
    rsx! {
        section { class: if open { "panel open" } else { "panel" }, "data-id": id,
            div { class: "ph",
                button { class: "pt", "aria-expanded": open, onclick: move |_| tweak(|s| if open { s.closed.push(id.into()) } else { s.closed.retain(|c| c != id) }), "{title}" }
                div { class: "px", {extra} }
            }
            if open { div { class: "pb", {children} } }
        }
    }
}

pub const FOLDER: &str = "M3 7.5V18a1.5 1.5 0 0 0 1.5 1.5h15A1.5 1.5 0 0 0 21 18V9a1.5 1.5 0 0 0-1.5-1.5H12l-2-2.5H4.5A1.5 1.5 0 0 0 3 6.5z";
pub const CARD: &str = "M7 3.5h8l4 4V19a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 6 19V4.5a1 1 0 0 1 1-1zM9.5 4v4M12.5 4v4";
pub const OUT: &str = "M12 15V4M7.5 8.5 12 4l4.5 4.5M5 14v5h14v-5";
pub const FLAG: &str = "M6 21V4M6 4.5h11l-2.5 4 2.5 4H6";

#[component]
pub fn Ico(d: &'static str) -> Element {
    rsx! { svg { class: "ico", view_box: "0 0 24 24", "aria-hidden": "true", path { d } } }
}

pub fn js(code: String) {
    let _ = document::eval(&code);
}

async fn pause(ms: u64) {
    tokio::time::sleep(Duration::from_millis(ms)).await;
}

/// Phím tắt, cùng phím với bản 1.x. Danh sách phím được chặn nằm ở desk.js.
fn key(k: &str, mods: u64) {
    if k == "Escape" {
        if SHEET.peek().is_some() {
            *SHEET.write() = None;
        } else if *PAGE.peek() != Page::Grid {
            *PAGE.write() = Page::Grid;
        }
        return;
    }
    if (mods, k) == (CTRL, "o") {
        return home::ask();
    }
    if (mods, k) == (CTRL, "i") && BUSY.peek().is_none() {
        return take::ask();
    }
    if PHOTOS.peek().is_empty() || SHEET.peek().is_some() {
        return;
    }
    let page = *PAGE.peek();
    match (mods & CTRL > 0, k) {
        (true, "a") => *PICKED.write() = shown().into_iter().collect(),
        (true, "z") if page == Page::Grid && mods & SHIFT == 0 => acts::unbatch(),
        (true, "z") => acts::undo(if mods & SHIFT > 0 { 1 } else { -1 }),
        (true, "n") if matches!(page, Page::Develop | Page::Retouch) => left::snapshot(),
        (true, "y") => acts::undo(1),
        (true, "c") => acts::copy(),
        (true, "v") => acts::paste(),
        (true, "r") => acts::reset(),
        (true, "u") => acts::auto(if mods & SHIFT > 0 { 3 } else { 1 }),
        (true, "e") if mods & SHIFT > 0 => export::run(),
        (true, "e") => go(Page::Export),
        (true, _) => {}
        (_, "ArrowRight") => walk(1),
        (_, "ArrowLeft") => walk(-1),
        (_, "ArrowDown") if page == Page::Grid => walk(cull::columns() as isize),
        (_, "ArrowUp") if page == Page::Grid => walk(-(cull::columns() as isize)),
        (_, "Home") => walk(-1_000_000),
        (_, "End") => walk(1_000_000),
        (_, "t" | "x" | "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9") if page == Page::Export => {}
        (_, "t") => acts::flag(Flag::Tag),
        (_, "x") => acts::flag(Flag::Reject),
        (_, "0" | "1" | "2" | "3" | "4" | "5") => acts::stars_to(k.parse().unwrap()),
        (_, "6" | "7" | "8" | "9") => acts::label(k.parse::<u8>().unwrap() - 5),
        (_, "g") => *PAGE.write() = Page::Grid,
        (_, "d") => go(Page::Develop),
        (_, "o") if page == Page::Retouch => {
            let now = *VEIL.peek();
            *VEIL.write() = !now;
        }
        (_, " " | "Enter") => go(if page == Page::Grid { Page::View } else { Page::Grid }),
        (_, "\\") => {
            let now = *BEFORE.peek();
            *BEFORE.write() = !now;
        }
        _ => {}
    }
}

/// Sang màn hình khác, chưa chọn ảnh nào thì lấy ảnh đầu.
fn go(p: Page) {
    if NOW.peek().is_none() {
        walk(0);
    }
    if NOW.peek().is_some() {
        *PAGE.write() = p;
    }
}

/// Đưa ảnh đang xem và hai ảnh hai bên ra sẵn khi đang xem lớn.
fn use_neighbours() {
    use_effect(|| {
        let v = shown();
        let Some(at) = NOW.read().and_then(|n| v.iter().position(|i| *i == n)) else { return };
        if *PAGE.read() == Page::View {
            look::prepare([0isize, 1, 2, -1].into_iter().filter_map(|d| at.checked_add_signed(d).and_then(|i| v.get(i)).copied()).collect());
        }
    });
}

#[component]
pub fn App() -> Element {
    use_hook(|| {
        spawn_forever(listen());
        spawn_forever(take::watch());
        spawn_forever(folder::live());
        let mut frames = stage::start();
        spawn_forever(async move {
            while let Some(mut f) = frames.recv().await {
                while let Ok(newer) = frames.try_recv() {
                    f = newer;
                }
                *HIST.write() = f.1;
                let found = *stage::FOUND.lock().unwrap();
                if *FOUND.peek() != found {
                    *FOUND.write() = found;
                }
                js(format!("cesPaint({})", f.0));
            }
        });
        std::thread::spawn(|| crate::shelf::trim(3 << 30));
        // mở thẳng một thư mục: kéo thư mục thả vào biểu tượng app, hoặc gõ ở dòng lệnh
        if let Some(d) = std::env::args_os().nth(1).map(std::path::PathBuf::from).filter(|d| d.is_dir()) {
            folder::open(d);
        }
        #[cfg(feature = "tu_thu")]
        spawn_forever(crate::trial::run());
    });
    crate::shell::use_asset_handler("ces", |q, r| {
        let id = q.uri().path().split('/').nth(3).and_then(|s| s.parse().ok()).unwrap_or(0);
        let p = PHOTOS.peek().iter().find(|p| p.id == id).cloned();
        serve::answer(q, r, p);
    });
    // gom các thay đổi liền nhau rồi mới ghi sổ
    let mut turn = use_signal(|| 0u32);
    use_effect(move || {
        let _ = PHOTOS.read().len();
        let me = turn.with_peek(|t| t + 1);
        turn.set(me);
        spawn(async move {
            pause(700).await;
            if *turn.peek() == me {
                folder::save();
                acts::find_skin();
            }
        });
    });
    use_effect(|| {
        let now = NOTE.read().clone();
        spawn(async move {
            pause(8000).await;
            if *NOTE.peek() == now && !now.is_empty() {
                NOTE.write().clear();
            }
        });
    });
    use_effect(|| crate::taste::moved(NOW.read().filter(|_| *PAGE.read() != Page::Grid)));
    use_neighbours();
    let empty = use_memo(|| PHOTOS.read().is_empty());
    rsx! {
        div {
            class: "app",
            ondragover: |e| e.prevent_default(),
            ondrop: |e| {
                e.prevent_default();
                if let Some(p) = e.files().first().map(|f| f.path()) {
                    folder::open(if p.is_dir() { p } else { p.parent().map(|d| d.to_path_buf()).unwrap_or(p) });
                }
            },
            Head {}
            if empty() {
                cull::Culling {} // lưới trống, có nút nhập ảnh ở giữa
            } else if *PAGE.read() == Page::Develop {
                develop::Develop {}
            } else if *PAGE.read() == Page::Retouch {
                retouch::Retouch {}
            } else if *PAGE.read() == Page::Export {
                export::Export {}
            } else {
                cull::Culling {}
            }
            match *SHEET.read() {
                None => rsx! {},
                Some(Sheet::Live) => rsx! { ingest::Live {} },
                Some(Sheet::Menu) => rsx! { menu::Menu {} },
                Some(Sheet::Take) => rsx! { ingest::Ingest {} },
                Some(Sheet::Clash) => rsx! { export::Clash {} },
                Some(Sheet::Mark) => rsx! { export::MarkBox {} },
                Some(_) => rsx! { export::Habits {} },
            }
        }
    }
}

#[component]
fn Head() -> Element {
    let page = *PAGE.read();
    let has = !PHOTOS.read().is_empty();
    let dir = folder::FOLDER.read().as_ref().map(|d| (d.file_name().map_or_else(|| d.to_string_lossy(), |n| n.to_string_lossy()).to_string(), d.to_string_lossy().to_string()));
    rsx! {
        header {
            button { class: "burger", title: "Menu: nhập, xuất, Live Ingest...", "aria-label": "Menu", onclick: |_| { let open = *SHEET.peek() == Some(Sheet::Menu); *SHEET.write() = (!open).then_some(Sheet::Menu) }, Ico { d: "M4 7h16M4 12h16M4 17h16" } }
            div { class: "brand",
                small { "Ban điều hành Thể thao Nhân văn CES" }
                b { "CES Studio" }
            }
            button { class: "folder", title: if let Some((_, full)) = &dir { "{full}\nBấm để mở thư mục khác (Ctrl+O)" } else { "Mở thư mục ảnh (Ctrl+O)" }, onclick: |_| home::ask(),
                Ico { d: FOLDER }
                if let Some((name, _)) = &dir { "{name}" } else { "Mở thư mục" }
            }
            Job {}
            nav {
                button { class: if matches!(page, Page::Grid | Page::View) { "on" }, disabled: !has, title: "Culling (G)", onclick: |_| *PAGE.write() = Page::Grid, "Culling" }
                button { class: if page == Page::Develop { "on" }, disabled: !has, title: "Develop (D)", onclick: |_| go(Page::Develop), "Develop" }
                button { class: if page == Page::Retouch { "on" }, disabled: !has, title: "Retouch: da mặt (Ctrl+Alt+3)", onclick: |_| go(Page::Retouch), "Retouch" }
                button { class: if page == Page::Export { "on" }, disabled: !has, title: "Export (Ctrl+E)", onclick: |_| go(Page::Export), "Export" }
            }
        }
    }
}

/// Việc đang chạy, câu báo vừa xong, và việc nền.
#[component]
fn Job() -> Element {
    let note = NOTE.read().clone();
    let quiet = match (*folder::THUMBS.read(), *HUNT.read()) {
        (_, Some((a, b))) => Some(format!("Đang tìm da {a} / {b}")),
        (Some((a, b)), _) => Some(format!("Ảnh nhỏ {a} / {b}")),
        _ => None,
    };
    rsx! {
        div { class: "job", role: "status",
            if let Some((what, done, all)) = BUSY.read().clone() {
                span { if all > 0 { "{what}  {done} / {all}" } else { "{what}" } }
                i { style: "--p:{done as f32 / all.max(1) as f32}" }
                if *sift::LOOKING.read() {
                    button { onclick: |_| sift::stop(), "Dừng" }
                } else if *take::COPYING.read() {
                    button { onclick: |_| take::stop(), "Dừng" }
                }
            } else if !note.is_empty() {
                span { "{note}" }
                if !acts::LAST.read().is_empty() && note.starts_with("Đã xuất") {
                    button { onclick: |_| export::open_last(), "Mở thư mục" }
                }
            }
            if let Some(q) = quiet {
                em { "{q}" }
            }
        }
    }
}

/// Cỡ ô trên lưới.
fn cell() -> f32 {
    SETTINGS.read().cell as f32
}
