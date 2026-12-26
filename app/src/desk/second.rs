//! Cửa sổ xem ảnh riêng, kéo sang màn hình thứ hai (Ctrl+F11): luôn hiện ảnh đang chọn. Cửa sổ này có bộ nhớ tín hiệu riêng, nên app chỉ đẩy địa chỉ
//! ảnh sang cho nó, còn ảnh thì cả hai lấy chung một chỗ (serve.rs).
use crate::{look, model::*, serve, shell::{self, DesktopContext}};
use dioxus::{core::spawn_forever, prelude::*};
use std::sync::Mutex;

thread_local! { static WINDOW: std::cell::RefCell<Option<DesktopContext>> = const { std::cell::RefCell::new(None) } }
/// Ảnh đang hiện bên đó.
static SHOWN: Mutex<Option<Photo>> = Mutex::new(None);
static CLOSED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
pub static OPEN: GlobalSignal<bool> = Signal::global(|| false);

const PAGE_: &str = r#"<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><title>CES Studio</title><style>
html,body{height:100%;margin:0;background:#000;overflow:hidden} img{position:fixed;inset:0;width:100%;height:100%;object-fit:contain} #name{position:fixed;left:14px;bottom:10px;font:13px "Segoe UI",sans-serif;color:#bbb}
</style><script>
let turn = 0;
async function show(urls, name) {
  const me = ++turn, last = document.querySelector("img");
  document.getElementById("name").textContent = name;
  for (const u of urls) {
    const i = new Image(); i.src = u;
    try { await i.decode(); } catch { continue; }
    if (me !== turn) return;
    document.querySelectorAll("img").forEach(o => o.remove()); document.body.prepend(i);
  }
}
addEventListener("dblclick", () => window.ipc && full());
addEventListener("keydown", e => { if (e.key === "Escape" || e.key === "F11") full(); });
let full = () => {};
</script></head><body><span id="name"></span><div id="main"></div></body></html>"#;

/// Nội dung của cửa sổ thứ hai: chỉ nghe phím và đưa ảnh.
#[component]
fn Second() -> Element {
    shell::use_asset_handler("ces", |q, r| serve::answer(q, r, SHOWN.lock().unwrap().clone()));
    shell::use_wry_event_handler(|e, _| {
        use shell::tao::event::{Event, WindowEvent};
        if matches!(e, Event::WindowEvent { event: WindowEvent::CloseRequested | WindowEvent::Destroyed, .. }) { CLOSED.store(true, std::sync::atomic::Ordering::Relaxed) }
    });
    use_hook(|| spawn_forever(async {
        shell::window().window.set_visible(true); // có màn hình chào thì Dioxus để mọi cửa sổ mới ở dạng ẩn
        let mut hub = document::eval("full = () => dioxus.send(1); await new Promise(() => {});");
        while hub.recv::<u8>().await.is_ok() { let w = shell::window(); let on = w.window.fullscreen().is_some(); w.set_fullscreen(!on) }
    }));
    rsx! {}
}

pub fn flip() {
    if close() { return }
    spawn_forever(async {
        let own = shell::window();
        // có màn hình thứ hai thì mở luôn ở đó, phủ kín
        let here = own.window.current_monitor();
        let other = own.window.available_monitors().find(|m| here.as_ref().is_none_or(|h| h.position() != m.position()));
        let mut w = shell::WindowBuilder::new().with_title("CES Studio: xem ảnh").with_inner_size(shell::LogicalSize::<f64>::new(960.0, 640.0));
        if let Some(m) = &other { w = w.with_position(m.position()).with_maximized(true) }
        let c = shell::Config::new().with_menu(None).with_background_color((0, 0, 0, 255)).with_disable_context_menu(true).with_custom_index(PAGE_.into()).with_data_directory(crate::host::home().join("web")).with_window(w);
        CLOSED.store(false, std::sync::atomic::Ordering::Relaxed);
        let Ok(w) = own.new_window(VirtualDom::new(Second), c).try_resolve().await else { return };
        WINDOW.with(|s| *s.borrow_mut() = Some(w));
        *OPEN.write() = true;
        *NOTE.write() = if other.is_some() { "Ảnh đang chọn hiện ở màn hình thứ hai. Ctrl+F11 để tắt" } else { "Kéo cửa sổ xem ảnh sang màn hình thứ hai, nhấp đúp để phủ kín. Ctrl+F11 để tắt" }.into();
        crate::both::pause(400).await; // trang bên đó vừa nạp xong
        push();
        while !CLOSED.load(std::sync::atomic::Ordering::Relaxed) { crate::both::pause(400).await }
        WINDOW.with(|s| *s.borrow_mut() = None);
        *OPEN.write() = false;
    });
}

/// -> đang mở thì đóng, và trả true.
pub fn close() -> bool {
    let w = WINDOW.with(|s| s.borrow_mut().take());
    if let Some(w) = &w { CLOSED.store(true, std::sync::atomic::Ordering::Relaxed); w.close() }
    w.is_some()
}

fn push() {
    let Some(p) = current().map(Photo::as_seen) else { return };
    let mut urls = vec![serve::url("t", p.id, p.ver)];
    if look::large_ready(&p) { urls.push(serve::url("v", p.id, p.ver)) }
    let what = format!("show({}, {})", serde_json::to_string(&urls).unwrap(), serde_json::to_string(&p.name).unwrap());
    *SHOWN.lock().unwrap() = Some(p);
    WINDOW.with(|s| if let Some(w) = s.borrow().as_ref() { let _ = w.webview.evaluate_script(&what); });
}

/// Đẩy ảnh sang mỗi khi đổi ảnh hoặc bản lớn vừa dựng xong.
pub fn use_second() {
    use_effect(|| {
        if !*OPEN.read() { return }
        let _ = (current(), look::LARGE.read().len());
        if let Some(id) = *NOW.read() { if photo(id).is_some_and(|p| !look::large_ready(&p.as_seen())) { look::prepare(vec![id]) } }
        push();
    });
}
