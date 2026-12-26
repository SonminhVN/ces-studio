//! Màn hình chào: hai ảnh hoạt động của CES tan vào nền, khoảng 5 giây, nhấp chuột hay phím nào cũng vào ngay. App vẫn mở thư mục ở phía sau.
use crate::{both::pause, model::NOTE, settings::{tweak, SETTINGS}};
use dioxus::prelude::*;

/// Mỗi lần mở app hiện hai ảnh kế tiếp. (số ảnh, mép trái tan dài)
const ALL: u8 = 5;
const SECONDS: u64 = 5000;

pub fn picture(n: u32) -> Option<Vec<u8>> {
    macro_rules! own { ($($n:literal),*) => { [$(include_bytes!(concat!("../../../autoedit/assets/khoi_dong/", $n)).as_slice()),*] } }
    own!("1_cup.jpg", "2_bong.jpg", "3_lau_san.jpg", "4_tap_the.jpg", "5_may_quay.jpg").get(n as usize).map(|b| b.to_vec())
}

#[component]
pub fn Splash() -> Element {
    let mut on = use_signal(|| SETTINGS.peek().prefs.splash && (!cfg!(feature = "tu_thu") || std::env::var("CES_BAI").is_ok_and(|b| b == "them")));
    let at = use_hook(|| { let n = SETTINGS.peek().prefs.splash_at % ALL; if *on.peek() { tweak(|s| s.prefs.splash_at = (n + 2) % ALL) } n });
    use_future(move || async move { if *on.peek() { pause(SECONDS).await; on.set(false) } });
    if !on() { return rsx! {} }
    rsx! {
        div { class: "splash", role: "img", "aria-label": "CES Studio đang mở", tabindex: 0, onclick: move |_| on.set(false), onkeydown: move |_| on.set(false),
            onmounted: |e| async move { let _ = e.set_focus(true).await; },
            div { class: "card",
                img { class: "a", src: "/ces/o/chao/{at}", alt: "" }
                img { class: "b", src: "/ces/o/chao/{(at + 1) % ALL}", alt: "" }
                div { class: "words",
                    img { src: "/ces/o/hieu", alt: "" }
                    b { "CES Studio" }
                    span { "Ban điều hành Thể thao Nhân văn CES" }
                    small { "Sản phẩm được phát triển bởi" br {} "Thanh Sơn và Trung Hiếu" }
                }
                em { "{NOTE}" }
                i { "Phiên bản " {env!("CARGO_PKG_VERSION")} }
                hr {}
            }
        }
    }
}
