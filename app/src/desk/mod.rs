//! Giao diện máy tính: bốn tab Culling, Develop, Retouch, Export, làm bằng chuột và phím tắt như bản 1.x.
mod boxes;
pub mod brand;
mod cull;
mod develop;
mod film;
mod menubar;
mod room;
pub mod export;
pub mod form;
pub mod fuse;
pub mod home;
mod ingest;
mod keys;
pub mod local;
pub mod rub;
mod left;
mod library;
mod login;
mod menu;
mod panels;
pub mod prefs;
mod retouch;
mod second;
pub mod splash;
pub mod show;
pub mod tether;
pub mod tools;
pub mod tour;
pub mod wire;

use crate::{acts, both::js, folder, look, model::*, refine, settings::{is_open, SETTINGS}, sift, stage, take};
use dioxus::{core::spawn_forever, document, html::HasFileData, prelude::*};

/// Phần lưới đang nhìn thấy: cuộn tới đâu, cao, rộng (điểm ảnh).
static PORT: GlobalSignal<(f32, f32, f32)> = Signal::global(|| (0.0, 800.0, 1000.0));

#[derive(serde::Deserialize, Default)]
#[serde(default)]
struct Word {
    t: String,
    n: u64,
    k: String,
    s: String,
    h: String,
    a: f32,
    b: f32,
    c: f32,
}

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
            "film" => if *film::SEEN.peek() != (w.a, w.c) { *film::SEEN.write() = (w.a, w.c) },
            "size" => film::resize(w.k.parse().unwrap_or(9), w.a, w.n > 0),
            "out" => export::closer(),
            "zoom" => look::whole(w.n as u32),
            "stage" => stage::view(w.n as u32),
            "key" => keys::press(&w.k),
            "print" => show::go(),
            "hand" => match w.s.as_str() {
                "curve" => panels::curve_hand(&w.k, w.a, w.b),
                "split" => panels::split_hand(&w.k, &w.h, w.a),
                "zones" => panels::zones_hand(&w.k, w.a, w.b),
                "hist" => room::hist_hand(&w.k, w.a),
                "mark" => brand::hand(&w.k, &w.h, w.a, w.b),
                "wheel" | "wheel0" | "wheel1" | "wheel2" | "wheel3" => panels::wheel_hand(&w.s, &w.k, w.a, w.b),
                "tag" => if w.k == "down" { form::choose(w.h.parse().ok()) },
                "tint" => local::tint_hand(&w.k, w.a, w.b),
                _ => tools::hand(&w.k, &w.h, w.a, w.b, w.c, w.n as u8),
            },
            _ => {}
        }
    }
}

/// Tên mục (viết trong bài học, trợ lý) -> tên dùng trong app. Rỗng: không có mục này.
pub fn panel_id(id: &str) -> &'static str {
    const ALL: [&str; 20] = ["sift", "qd", "basic", "curve", "mixer", "grading", "detail", "lens", "transform", "effects", "calibration", "nav", "presets", "snaps", "history", "x-place", "x-file", "x-size", "x-mark", "x-name"];
    ALL.iter().find(|a| **a == id).copied().unwrap_or("")
}

/// Một mục gập mở được. Nhớ trạng thái giữa các lần mở app.
#[component]
pub fn Panel(id: &'static str, title: &'static str, #[props(default = rsx! {})] extra: Element, children: Element) -> Element {
    let open = is_open(id);
    rsx! {
        section { class: if open { "panel open" } else { "panel" }, "data-id": id,
            div { class: "ph", oncontextmenu: move |e| { e.prevent_default(); menubar::panel_menu(id) },
                button { class: "pt", "aria-expanded": open, onclick: move |_| menubar::turn(id), "{title}" }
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

/// Sang màn hình khác, chưa chọn ảnh nào thì lấy ảnh đầu.
pub fn go(p: Page) {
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
        let _ = *ORIGIN.read();
        if *PAGE.read() == Page::View {
            look::prepare([0isize, 1, 2, -1].into_iter().filter_map(|d| at.checked_add_signed(d).and_then(|i| v.get(i)).copied()).collect());
        }
    });
}

/// Chưa có quyền thì chỉ thấy màn hình đăng nhập.
#[component]
pub fn App() -> Element {
    #[cfg(feature = "tu_thu")]
    use_hook(|| spawn_forever(crate::trial::run()));
    crate::both::use_both(|| { folder::save(); }, 8000);
    splash::use_splash();
    rsx! { if *login::IN.read() { Studio {} } else { login::Login {} } }
}

#[component]
fn Studio() -> Element {
    use_hook(|| {
        *crate::sift::RULES.write() = SETTINGS.peek().rules.clone();
        spawn_forever(login::renew());
        spawn_forever(wire::watch());
        spawn_forever(listen());
        spawn_forever(take::watch());
        spawn_forever(folder::live());
        std::thread::spawn(|| crate::shelf::trim(crate::shelf::MOST.load(std::sync::atomic::Ordering::Relaxed)));
        // mở thẳng một thư mục: kéo thư mục thả vào biểu tượng app, hoặc gõ ở dòng lệnh
        if let Some(d) = std::env::args_os().nth(1).map(std::path::PathBuf::from).filter(|d| d.is_dir()) {
            folder::open(d);
        } else if let Some(d) = SETTINGS.peek().recent.first().map(std::path::PathBuf::from).filter(|d| SETTINGS.peek().prefs.last && !cfg!(feature = "tu_thu") && d.is_dir()) {
            folder::open(d);
        }
    });
    use_neighbours();
    use_order();
    prefs::use_prefs();
    second::use_second();
    brand::use_brand();
    tools::use_tools();
    // nhớ ảnh vừa xem trước ảnh này, cho lệnh dán thiết lập của ảnh trước
    let mut last = use_signal(|| None::<u32>);
    use_effect(move || {
        let now = *NOW.read();
        if now.is_some() && *last.peek() != now {
            *acts::BEFORE_THIS.write() = *last.peek();
            last.set(now);
        }
    });
    // đóng cửa sổ ngay sau khi đánh dấu: ghi sổ xong mới thoát
    crate::shell::use_wry_event_handler(|e, _| {
        use crate::shell::tao::event::{Event, WindowEvent};
        if matches!(e, Event::WindowEvent { event: WindowEvent::CloseRequested, .. }) {
            wire::stop_all();
            folder::keep();
            second::close(); // còn cửa sổ nào thì app chưa thoát
        }
    });
    let look = keys::use_look();
    let lrc = matches!(*PAGE.read(), Page::Develop | Page::Retouch | Page::Export) && !PHOTOS.read().is_empty();
    let empty = use_memo(|| PHOTOS.read().is_empty());
    rsx! {
        div {
            class: "{look}",
            ondragover: |e| e.prevent_default(),
            ondrop: |e| {
                e.prevent_default();
                if let Some(p) = e.files().first().map(|f| f.path()) {
                    folder::open(if p.is_dir() { p } else { p.parent().map(|d| d.to_path_buf()).unwrap_or(p) });
                }
            },
            if lrc { menubar::MenuBar {} }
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
            if lrc { room::Status {} }
            menubar::Open {}
            crate::helper::Helper {}
            tour::Tour {}
            if show::on() { show::Slides {} }
            match *SHEET.read() {
                None => rsx! {},
                Some(Sheet::Keys) => rsx! { keys::Help {} },
                Some(Sheet::Live) => rsx! { ingest::Live {} },
                Some(Sheet::Menu) => rsx! { menu::Menu {} },
                Some(Sheet::Take) => rsx! { ingest::Ingest {} },
                Some(Sheet::Clash) => rsx! { export::Clash {} },
                Some(Sheet::Mark) => rsx! { brand::MarkBox {} },
                Some(Sheet::Sync(all)) => rsx! { boxes::SyncBox { key: "{all}", all } },
                Some(Sheet::QuickSync) => rsx! { boxes::SyncBox { key: "{'q'}", all: true, quick: true } },
                Some(Sheet::Rename) => rsx! { boxes::RenameBox {} },
                Some(Sheet::Send(away)) => rsx! { boxes::SendBox { away } },
                Some(Sheet::Trash(out)) => rsx! { boxes::TrashBox { out } },
                Some(Sheet::Caption) => rsx! { boxes::CaptionBox {} },
                Some(Sheet::FtpGet) => rsx! { wire::GetBox {} },
                Some(Sheet::FtpCam) => rsx! { wire::CamBox {} },
                Some(Sheet::FtpPut) => rsx! { wire::PutBox {} },
                Some(Sheet::Print) => rsx! { show::PrintBox {} },
                Some(Sheet::Account) => rsx! { login::Account {} },
                Some(Sheet::Fuse(kind)) => rsx! { fuse::FuseBox { key: "{kind:?}", kind } },
                Some(Sheet::Preset) => rsx! { library::PresetBox {} },
                Some(Sheet::GetMore) => rsx! { library::GetMore {} },
                Some(Sheet::Tether) => rsx! { tether::TetherBox {} },
                Some(Sheet::Report) => rsx! { library::ReportBox {} },
                Some(Sheet::Learn) => rsx! { tour::LearnBox {} },
                Some(Sheet::Prefs) => rsx! { prefs::PrefsBox {} },
                Some(Sheet::About) => rsx! { prefs::About {} },
                Some(Sheet::Book) => rsx! { tour::HelpBox {} },
                Some(Sheet::Gather) => rsx! { boxes::GatherBox {} },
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
            button { class: "wolf", title: "Trợ lý (F2): hỏi cách dùng, hoặc bảo làm luôn", "aria-label": "Trợ lý", onclick: |_| crate::helper::toggle(), img { src: "/ces/o/soi_dau.png", alt: "" } }
            nav {
                button { class: if matches!(page, Page::Grid | Page::View) { "on" }, disabled: !has, title: "Culling (G)", onclick: |_| *PAGE.write() = Page::Grid, "Culling" }
                button { class: if page == Page::Develop { "on" }, disabled: !has, title: "Develop (D)", onclick: |_| go(Page::Develop), "Develop" }
                button { class: if page == Page::Retouch { "on" }, disabled: !has, title: "Retouch: da mặt (Ctrl+Alt+3)", onclick: |_| go(Page::Retouch), "Retouch" }
                button { class: if page == Page::Export { "on" }, disabled: !has, title: "Export (Ctrl+Alt+X)", onclick: |_| go(Page::Export), "Export" }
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
        _ if refine::AT.read().is_some() => { let (_, x, n) = refine::AT.read().unwrap_or_default(); Some(format!("AI đang làm {:.0} %{}", x * 100.0, if n > 1 { format!(", còn {n} ảnh") } else { String::new() })) }
        _ if wire::pulling() => { let s = wire::PULLED.read(); Some(if s.done < s.all { format!("FTP {} / {}", s.done, s.all) } else { "FTP: chờ ảnh mới".into() }) }
        _ if wire::listening() => { let s = wire::CAMS.read(); Some(if s.cams > 0 { format!("{} máy ảnh đang nối, {} ảnh", s.cams, s.n) } else { "Chờ máy ảnh nối vào".into() }) }
        _ => None,
    };
    rsx! {
        div { class: "job", role: "status",
            if let Some((what, done, all)) = BUSY.read().clone() {
                span { if all > 0 { "{what}  {done} / {all}" } else { "{what}" } }
                i { style: "--p:{done as f32 / all.max(1) as f32}" }
                if *sift::LOOKING.read() {
                    button { onclick: |_| sift::stop(), "Dừng" }
                } else if what.starts_with("Đang xuất") {
                    button { onclick: |_| export::stop(), "Dừng" }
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
                if refine::AT.read().is_some() { button { title: "Dừng ảnh đang chạy và bỏ các ảnh đang chờ", onclick: |_| refine::stop(), "Dừng" } }
            }
        }
    }
}

/// Cỡ ô trên lưới.
fn cell() -> f32 {
    SETTINGS.read().cell as f32
}
