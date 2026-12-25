//! Giao diện điện thoại, máy tính bảng. Ba màn hình: lưới ảnh, xem từng ảnh, chỉnh ảnh; các tấm trượt lên cho việc lọc và xuất.
mod develop;
mod grid;
mod sheets;
mod view;

use crate::{acts, dials::{FOUND, HIST}, look, model::*, serve, shelf, stage};
use base64::prelude::*;
use dioxus::{core::spawn_forever, document, prelude::*};
use std::time::Duration;

/// Các ảnh đang lướt xem. Chụp lại lúc mở, để đánh dấu xong ảnh không biến khỏi dãy ngay dưới ngón tay.
static REEL: GlobalSignal<Vec<u32>> = Signal::global(Vec::new);

#[derive(serde::Deserialize, Default)]
#[serde(default)]
struct Word {
    t: String,
    n: u64,
    name: String,
    data: String,
}

/// Nghe tin từ phone.js.
async fn listen() {
    let mut hub = document::eval("tell = m => dioxus.send(m); while (true) { const r = await dioxus.recv(); answered?.(r); }");
    let mut coming = acts::Coming::default();
    while let Ok(w) = hub.recv::<Word>().await {
        let reply = match w.t.as_str() {
            "come" => { acts::incoming(Some(w.n as usize)); None }
            "sent" => { acts::incoming(None); None }
            "file" => Some(coming.begin(w.name, w.n)),
            "part" => Some(BASE64_STANDARD.decode(w.data).is_ok_and(|d| coming.part(&d))),
            "end" => { coming.end(); Some(true) }
            "slide" => { view::slid(w.n as usize); None }
            "zoom" => { look::whole(w.n as u32); None }
            "before" => { *BEFORE.write() = w.n > 0; None }
            "back" => { back(); None }
            _ => None,
        };
        if let Some(r) = reply {
            let _ = hub.send(r);
        }
    }
}

/// Lùi một lớp.
pub fn back() {
    if SHEET.peek().is_some() {
        *SHEET.write() = None;
    } else if *PAGE.peek() == Page::Develop {
        let now = *NOW.peek(); // lấy ra trước: open() ghi lại chính biến này
        view::open(now);
    } else if *PAGE.peek() == Page::View {
        *PAGE.write() = Page::Grid;
    } else if *CHOOSING.peek() {
        choosing(false);
    }
}

pub fn choosing(on: bool) {
    *CHOOSING.write() = on;
    PICKED.write().clear();
}

pub fn js(code: String) {
    let _ = document::eval(&code);
}

pub async fn pause(ms: u64) {
    tokio::time::sleep(Duration::from_millis(ms)).await;
}

#[component]
pub fn App() -> Element {
    use_hook(|| {
        crate::host::settle_window();
        shelf::open();
        crate::taste::flush(); // lần trước app bị đóng khi vừa chỉnh xong
        spawn_forever(listen());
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
            pause(600).await;
            if *turn.peek() == me {
                shelf::save();
                acts::find_skin();
            }
        });
    });
    use_effect(|| {
        let deep = match *PAGE.read() { Page::Grid => *CHOOSING.read() as u8, Page::View => 1, Page::Develop | Page::Retouch | Page::Export => 2 } + SHEET.read().is_some() as u8;
        js(format!("cesDepth({deep})"));
    });
    use_effect(|| crate::taste::moved(NOW.read().filter(|_| *PAGE.read() != Page::Grid)));
    // câu báo tự mất sau vài giây
    use_effect(|| {
        let now = NOTE.read().clone();
        spawn(async move {
            pause(4200).await;
            if *NOTE.peek() == now && !now.is_empty() {
                NOTE.write().clear();
            }
        });
    });
    let empty = use_memo(|| PHOTOS.read().is_empty());
    rsx! {
        div { class: "app",
            match *PAGE.read() {
                Page::Grid if empty() => rsx! { Welcome {} },
                Page::Grid => rsx! { grid::Grid {} },
                Page::View => rsx! { view::View {} },
                Page::Develop | Page::Retouch | Page::Export => rsx! { develop::Develop {} },
            }
            Job {}
            sheets::Sheets {}
        }
    }
}

/// Việc đang chạy, hoặc câu báo vừa xong.
#[component]
fn Job() -> Element {
    let note = NOTE.read().clone();
    rsx! {
        if let Some((what, done, all)) = BUSY.read().clone() {
            div { class: "job", role: "status",
                span { "{what}" }
                b { "{done} / {all}" }
                i { style: "--p:{done as f32 / all.max(1) as f32}" }
            }
        } else if !note.is_empty() {
            div { class: "job note", role: "status", span { "{note}" } }
        } else if let Some((done, all)) = *HUNT.read() {
            div { class: "job soft", role: "status", "Đang tìm da {done} / {all}" }
        }
    }
}

#[component]
fn Welcome() -> Element {
    rsx! {
        main { class: "hello",
            div { class: "brand", small { "Ban điều hành Thể thao Nhân văn CES" } b { "CES Studio" } }
            img { src: "/ces/o/soi.png", alt: "Linh vật sói mặc áo CES, cầm máy ảnh" }
            h1 { "Chọn ảnh để bắt đầu" }
            p { "Lọc, chỉnh và xuất ảnh ngay trên máy này. JPG và RAW đều được. Ảnh không gửi đi đâu, bản gốc trong thư viện giữ nguyên." }
            button { class: "main big", "data-choose": "", "Chọn ảnh" }
            button { class: "big", onclick: |_| sample(), "Dùng ảnh mẫu" }
        }
    }
}

/// Năm ảnh hoạt động đi kèm app, để thử khi chưa có ảnh trong tay.
pub fn sample() {
    macro_rules! own {
        ($n:literal) => { ($n, include_bytes!(concat!("../../../autoedit/assets/khoi_dong/", $n)).as_slice()) };
    }
    let all = [own!("1_cup.jpg"), own!("2_bong.jpg"), own!("3_lau_san.jpg"), own!("4_tap_the.jpg"), own!("5_may_quay.jpg")];
    acts::incoming(Some(all.len()));
    let mut c = acts::Coming::default();
    for (name, d) in all {
        if c.begin(name.into(), d.len() as u64) {
            c.part(d);
            c.end();
        }
    }
    acts::incoming(None);
}

/// Hình nét đơn 24 x 24.
#[component]
pub fn Icon(d: &'static str) -> Element {
    rsx! { svg { view_box: "0 0 24 24", fill: "none", stroke: "currentColor", stroke_width: "1.8", stroke_linecap: "round", stroke_linejoin: "round", "aria-hidden": "true", path { d } } }
}

pub mod icons {
    pub const BACK: &str = "M15 5l-7 7 7 7";
    pub const FILTER: &str = "M4 6h16M7 12h10M10 18h4";
    pub const SPARK: &str = "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16v4M17 18h4";
    pub const OUT: &str = "M12 15V4M8 8l4-4 4 4M5 14v5h14v-5";
    pub const MORE: &str = "M6 12h.01M12 12h.01M18 12h.01";
    pub const PLUS: &str = "M12 5v14M5 12h14";
    pub const TAG: &str = "M5 12.5l4.5 4.5L19 7";
    pub const NO: &str = "M6 6l12 12M18 6L6 18";
    pub const DIALS: &str = "M4 8h9M17 8h3M4 16h3M11 16h9M15 5.8v4.4M9 13.8v4.4";
    pub const UNDO: &str = "M8 5L4 9l4 4M4 9h10a5 5 0 0 1 0 10h-3";
    pub const REDO: &str = "M16 5l4 4-4 4M20 9H10a5 5 0 0 0 0 10h3";
}
