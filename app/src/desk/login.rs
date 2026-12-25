//! Màn hình đăng nhập bằng mã thành viên (hiện thay cho app khi máy chưa có quyền), hộp Tài khoản và việc gia hạn âm thầm. Cùng câu chữ, cùng cách
//! làm với bản 1.x (autoedit/ui/login.py).
use crate::{access::{self, No}, both::pause, crew, model::*};
use dioxus::prelude::*;

/// Được vào app chưa. Bản tự thử thì khỏi hỏi, trừ khi bài thử chính là màn hình này.
pub static IN: GlobalSignal<bool> = Signal::global(|| if cfg!(feature = "tu_thu") { std::env::var("CES_BAI").is_ok_and(|b| b != "vao") || std::env::var("CES_BAI").is_err() } else { access::ok() });

#[component]
pub fn Login() -> Element {
    let old = use_hook(|| access::info().map(|i| i.code).unwrap_or_default());
    let mut code = use_signal(|| old.clone());
    let mut busy = use_signal(|| false);
    let mut say = use_signal(|| (if old.is_empty() { format!("Máy này: {}", access::name_of()) } else { "Đã lâu app chưa nối được máy chủ cấp quyền. Bật mạng rồi bấm Đăng nhập.".into() }, ""));
    let mut turn = use_signal(|| 0u32); // đổi mã thì thôi tự hỏi lại
    let mut go = move || {
        let what = code.peek().trim().to_string();
        if *busy.peek() || what.is_empty() {
            return;
        }
        let me = *turn.peek() + 1;
        turn.set(me);
        spawn(async move {
            loop {
                busy.set(true);
                say.set(("Đang hỏi máy chủ cấp quyền...".into(), ""));
                let c = what.clone();
                let got = crew::run(move || access::login(&c)).await;
                busy.set(false);
                match got {
                    Some(Ok(())) => return *IN.write() = true,
                    Some(Err(e)) if e.waiting() => {
                        say.set((format!("{} App tự hỏi lại, bạn cứ để cửa sổ này mở.", e.text()), "wait"));
                        pause(20_000).await;
                        if *turn.peek() != me { return }
                    }
                    e => return say.set((e.and_then(Result::err).map_or("Có lỗi, thử lại.".into(), |e| e.text().to_string()), "bad")),
                }
            }
        });
    };
    rsx! {
        div { class: "login",
            form { onsubmit: move |e| { e.prevent_default(); go() },
                img { src: "/ces/o/soi.png", alt: "" }
                h1 { "CES Studio" }
                p { class: "org", "Ban điều hành Thể thao Nhân văn CES" }
                label { r#for: "code", "Mã thành viên" }
                input { id: "code", r#type: "text", maxlength: 24, placeholder: "Ví dụ: KTRW-2946", autocomplete: "off", spellcheck: "false", readonly: busy(), value: "{code}",
                    onmounted: move |e| async move { let _ = e.set_focus(true).await; },
                    onkeydown: move |e| if e.key() == Key::Enter { go() },
                    oninput: move |e| { code.set(e.value()); turn += 1; } }
                p { class: "say {say.read().1}", role: "status", "{say.read().0}" }
                button { class: "main big", r#type: "submit", disabled: busy() || code.read().trim().is_empty(), "Đăng nhập" }
                small { "App gửi cho người quản lý: mã thành viên, tên máy, số phiên bản. Không gửi ảnh." }
            }
        }
    }
}

/// Gia hạn sau khi app mở xong, rồi mỗi sáu giờ.
pub async fn renew() {
    pause(8000).await;
    loop {
        if access::info().is_some() {
            match crew::run(access::renew).await {
                Some(Err(No::Refused(_, t))) => *NOTE.write() = format!("{t} Bạn cứ làm và lưu nốt việc đang dở, lần mở app sau phải đăng nhập lại."),
                Some(Err(_)) if access::days_left() < 3 => *NOTE.write() = format!("Chưa nối được máy chủ cấp quyền. Còn {} ngày dùng không cần mạng.", access::days_left()),
                _ => {}
            }
        }
        pause(6 * 3600 * 1000).await;
    }
}

/// Hộp Tài khoản.
#[component]
pub fn Account() -> Element {
    let i = use_hook(|| access::info().unwrap_or_default());
    let mut say = use_signal(String::new);
    let mut sure = use_signal(|| false);
    let until = crate::folder::stamp((i.until as i64 + zone()).max(0) as u64);
    let rows = [("Thành viên", if i.name.is_empty() { "Chưa đăng nhập".to_string() } else { i.name.clone() }), ("Mã", i.code.clone()), ("Máy này", access::name_of()), ("Dùng không cần mạng tới", if i.until > 0.0 { format!("{} ngày {}/{}/{}", &until[11..16], &until[8..10], &until[5..7], &until[..4]) } else { String::new() })];
    let close = |_| *SHEET.write() = None;
    let out = move |_| {
        if !sure() {
            sure.set(true);
            return say.set("Trả lại chỗ của máy này để dùng mã trên máy khác? App vẫn mở cho tới khi bạn thoát, lần mở sau phải nhập lại mã.".into());
        }
        spawn(async move {
            match crew::run(access::logout).await {
                Some(Err(e)) => say.set(e.text().into()),
                _ => { *SHEET.write() = None; *NOTE.write() = "Đã đăng xuất khỏi máy này".into() }
            }
        });
    };
    rsx! {
        div { class: "veil", onclick: close }
        section { class: "dialog", role: "dialog", "aria-label": "Tài khoản",
            h1 { "Tài khoản" }
            dl { class: "who", for (k, v) in rows.iter().filter(|r| !r.1.is_empty()) { dt { "{k}" } dd { "{v}" } } }
            if !say.read().is_empty() { p { role: "status", "{say}" } }
            footer {
                button { disabled: i.code.is_empty(), onclick: out, if sure() { "Đúng, đăng xuất" } else { "Đăng xuất khỏi máy này" } }
                button { class: "main", onclick: close, "Đóng" }
            }
        }
    }
}

/// Giờ Việt Nam so với giờ quốc tế, giây. App dùng trong nước nên khỏi cần hỏi múi giờ của máy.
fn zone() -> i64 {
    7 * 3600
}
