//! Màn hình chào, đúng như autoedit/ui/splash.py của bản 1.x: một tấm bo góc giữa màn hình máy, hai ảnh hoạt động của CES nối nhau, khoảng 5 giây.
//! Cửa sổ chính được dựng sẵn ở phía sau nhưng ẩn, tới lúc vào app mới hiện. Nhấp chuột hay phím nào cũng vào ngay khi app dựng xong.
use crate::{both::pause, model::{BUSY, NOTE}, serve, settings::{self, tweak, SETTINGS}, shell};
use dioxus::{core::spawn_forever, prelude::*};
use std::{sync::{atomic::{AtomicBool, Ordering::Relaxed}, Mutex}, time::Instant};

const W: f64 = 940.0;
const H: f64 = 470.0;
const SECONDS: f32 = 5.0;
const LATE: f32 = 40.0; // cửa sổ chính mãi không dựng xong: thôi không chờ
/// (mép trái tan dài, xoá góc trên trái) của từng ảnh. Ảnh đông người thì mép tan ngắn để ai cũng rõ mặt; ảnh 4 có logo đóng sẵn ở góc.
const PHOTOS: [(bool, bool); 5] = [(true, false), (false, false), (true, false), (false, true), (true, false)];

static USED: AtomicBool = AtomicBool::new(false); // lần mở này có màn hình chào
static READY: AtomicBool = AtomicBool::new(false); // cửa sổ chính đã dựng xong, còn ẩn
static OVER: AtomicBool = AtomicBool::new(false); // chào xong, cửa sổ chính hiện ra được
static SEEN: AtomicBool = AtomicBool::new(false); // cửa sổ chính đã hiện
static SAID: Mutex<String> = Mutex::new(String::new()); // app đang làm gì

const PAGE: &str = r#"<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>CES Studio</title><style>
html,body{margin:0;background:transparent;overflow:hidden;cursor:default;-webkit-user-select:none;user-select:none}
#card{position:relative;width:940px;height:470px;border-radius:10px;overflow:hidden;outline:0;color:#ece8f0;font:12px/20px "Segoe UI",system-ui,sans-serif}
#card>*{position:absolute} .s{inset:0;background:linear-gradient(116.565deg,#0a0e26,#1c1028 55%,#6e0e12)} .a,.b{opacity:0}
.s img{position:absolute;right:0;top:0;height:100%;--side:linear-gradient(90deg,#0000,rgba(0,0,0,.11) calc(var(--m)*.18),rgba(0,0,0,.52) calc(var(--m)*.46),rgba(0,0,0,.89) calc(var(--m)*.74),#000 var(--m));
--foot:linear-gradient(#000 72%,rgba(0,0,0,.86) 80%,rgba(0,0,0,.42) 90%,rgba(0,0,0,.12));-webkit-mask-image:var(--side),var(--foot),var(--c);mask-image:var(--side),var(--foot),var(--c);-webkit-mask-composite:source-in;mask-composite:intersect}
.go .a{animation:rise .5s ease-in-out both} .go .b{animation:rise .5s ease-in-out 2.3s both} @keyframes rise{from{opacity:0}to{opacity:1}}
.logo{left:34px;top:36px;width:84px;height:92px;object-fit:contain} b{left:34px;top:146px;font-size:35px;line-height:48px;color:#fff;white-space:nowrap} .sub{left:36px;top:196px;width:180px;color:#ffc828;font-size:14px;font-weight:600;line-height:19px}
.by{left:36px;top:248px;line-height:16px} .at{left:36px;top:418px;width:460px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis} .ver{right:36px;top:418px;color:#e2d8e2}
.bar{left:36px;right:36px;top:446px;height:3px;border-radius:1.5px;overflow:hidden;background:#ffffff2e} .bar i{display:block;height:100%;background:linear-gradient(90deg,#ffc828,#e62828);clip-path:inset(0 100% 0 0)} .go .bar i{animation:fill 5s linear both}
@keyframes fill{to{clip-path:inset(0)}} .rim{inset:0;border:1px solid #ffffff1e;border-radius:10px} @media (prefers-reduced-motion:reduce){.go .a,.go .b{animation-duration:.01s}}
</style></head><body><div id="main"></div></body></html>"#;

pub fn picture(n: u32) -> Option<Vec<u8>> {
    macro_rules! own { ($($n:literal),*) => { [$(include_bytes!(concat!("../../../autoedit/assets/khoi_dong/", $n)).as_slice()),*] } }
    own!("1_cup.jpg", "2_bong.jpg", "3_lau_san.jpg", "4_tap_the.jpg", "5_may_quay.jpg").get(n as usize).map(|b| b.to_vec())
}

/// Bản tự thử thì vào thẳng app, trừ khi CES_BAI=chao.
pub fn wanted() -> bool {
    (!cfg!(feature = "tu_thu") || std::env::var("CES_BAI").is_ok_and(|b| b == "chao")) && settings::read().prefs.splash
}

pub fn launch() {
    USED.store(true, Relaxed);
    let w = shell::WindowBuilder::new().with_title("CES Studio 2").with_inner_size(shell::LogicalSize::<f64>::new(W, H)).with_decorations(false).with_resizable(false).with_transparent(true).with_always_on_top(true).with_visible(false).with_window_icon(crate::icon());
    #[cfg(windows)]
    let w = {
        use shell::tao::platform::windows::WindowBuilderExtWindows;
        w.with_skip_taskbar(true).with_undecorated_shadow(false)
    };
    dioxus::LaunchBuilder::new().with_cfg(shell::Config::new().with_menu(None).with_disable_context_menu(true).with_custom_index(PAGE.into()).with_data_directory(crate::host::home().join("web")).with_window(w)).launch(Splash);
}

/// Đặt cửa sổ vào giữa màn hình; màn hình nhỏ thì thu lại cho vừa. -> tỉ lệ thu
fn centre() -> f64 {
    let own = shell::window();
    let Some(m) = own.window.primary_monitor().or_else(|| own.window.current_monitor()) else { return 1.0 };
    let (at, dpi) = (m.position(), m.scale_factor());
    let (w, h) = (m.size().width as f64, m.size().height as f64);
    let k = (w / dpi * 0.94 / W).min(h / dpi * 0.9 / H).min(1.0);
    own.window.set_inner_size(shell::LogicalSize::new(W * k, H * k));
    own.window.set_outer_position(shell::tao::dpi::PhysicalPosition::new(at.x as f64 + (w - W * k * dpi) / 2.0, at.y as f64 + (h - H * k * dpi) / 2.0));
    k
}

#[component]
fn Splash() -> Element {
    shell::use_asset_handler("ces", |q, r| serve::answer(q, r, None));
    let (k, first) = use_hook(|| (centre(), SETTINGS.peek().prefs.splash_at as usize % PHOTOS.len()));
    let (mut go, mut skip, mut said) = (use_signal(|| false), use_signal(|| false), use_signal(|| "Đang khởi động…".to_string()));
    // Alt+F4 ở đây: vào app luôn, không để lại app chạy ngầm
    shell::use_wry_event_handler(|e, _| if matches!(e, shell::tao::event::Event::WindowEvent { event: shell::tao::event::WindowEvent::CloseRequested, .. }) { OVER.store(true, Relaxed) });
    use_hook(|| spawn(async move {
        // ảnh tải xong mới hiện, khỏi thấy tấm trống
        let _ = document::eval("await Promise.race([Promise.all([...document.images].map(i => i.complete || new Promise(r => i.onload = i.onerror = r))), new Promise(r => setTimeout(r, 1500))]); return 1").await;
        let own = shell::window();
        own.window.set_visible(true);
        own.window.set_focus();
        go.set(true);
        let t = Instant::now();
        if own.new_window(VirtualDom::new(super::App), crate::studio(true)).try_resolve().await.is_err() {
            *said.write() = "Không mở được cửa sổ chính. Hãy mở lại app.".into();
            return;
        }
        loop {
            pause(80).await;
            let (at, ready) = (t.elapsed().as_secs_f32(), READY.load(Relaxed));
            let now = if ready { SAID.lock().unwrap().clone() } else { "Đang dựng không gian làm việc…".into() };
            if now != *said.peek() { said.set(now) }
            if ready && (at >= SECONDS || *skip.peek()) || at >= LATE { break }
        }
        OVER.store(true, Relaxed);
        for _ in 0..40 { if SEEN.load(Relaxed) { break } pause(50).await }
        pause(150).await; // cửa sổ chính vẽ xong khung đầu rồi mới rút
        own.close();
    }));
    let scene = |class, n: usize| {
        let (long, corner) = PHOTOS[n];
        let (m, c) = (if long { 150 } else { 64 }, if corner { "radial-gradient(circle 112px at 14px 10px,#0000 52%,rgba(0,0,0,.53) 75%,#000)" } else { "linear-gradient(#000,#000)" });
        rsx! { div { class: "s {class}", img { style: "--m:{m}px;--c:{c}", src: "/ces/o/chao/{n}", alt: "" } } }
    };
    rsx! {
        div { id: "card", class: if go() { "go" }, style: "zoom:{k}", role: "img", "aria-label": "CES Studio đang mở", tabindex: 0, onclick: move |_| skip.set(true), onkeydown: move |_| skip.set(true),
            onmounted: |e| async move { let _ = e.set_focus(true).await; },
            div { class: "s" }
            {scene("a", first)}
            {scene("b", (first + 1) % PHOTOS.len())}
            img { class: "logo", src: "/ces/o/hieu", alt: "" }
            b { "CES Studio" }
            span { class: "sub", "Ban điều hành Thể thao Nhân văn CES" }
            span { class: "by", "Sản phẩm được phát triển bởi" br {} "Thanh Sơn và Trung Hiếu" }
            span { class: "at", "{said}" }
            span { class: "ver", "Phiên bản " {env!("CARGO_PKG_VERSION")} }
            div { class: "bar", i {} }
            div { class: "rim" }
        }
    }
}

/// Phía cửa sổ chính: báo cho màn hình chào biết app đang làm gì, và chờ nó xong mới hiện ra.
pub fn use_splash() {
    if !USED.load(Relaxed) { return }
    use_effect(|| {
        let now = BUSY.read().as_ref().map_or_else(|| NOTE.read().clone(), |b| b.0.clone());
        *SAID.lock().unwrap() = if now.is_empty() { "Sẵn sàng".into() } else { now };
    });
    use_hook(|| spawn_forever(async {
        tweak(|s| s.prefs.splash_at = (s.prefs.splash_at + 2) % PHOTOS.len() as u8);
        READY.store(true, Relaxed);
        while !OVER.load(Relaxed) { pause(40).await }
        let w = shell::window();
        if w.window.fullscreen().is_none() && std::env::var_os("CES_CO").is_none() { w.window.set_maximized(true) }
        w.window.set_visible(true);
        w.window.set_focus();
        SEEN.store(true, Relaxed);
    }));
}
