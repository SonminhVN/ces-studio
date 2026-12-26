//! Cửa sổ Cài đặt (Ctrl+,). Mục nào cũng có tác dụng ngay.
use super::{boxes::Frame, export::{Check, Count, Field, Pick}, ingest::choose};
use crate::{crew, folder, model::*, settings::{tweak, SETTINGS}, shelf, shell};
use dioxus::prelude::*;
use serde::{Deserialize, Serialize};

#[derive(Clone, PartialEq, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Prefs {
    pub last: bool,    // mở app thì mở luôn thư mục lần trước
    pub splash: bool,
    pub splash_at: u8,
    pub wide: bool,    // mở app là phủ kín màn hình
    pub scale: u32,    // cỡ giao diện, %
    pub no_hover: bool, // không xem thử preset khi rê chuột
    pub ground: String, // màu nền quanh ảnh, rỗng: như giao diện
    pub hands: u32,    // số ảnh làm cùng lúc, 0: tự động
    pub ram: f32,      // GB, 0: tự động
    pub cache: u32,    // GB trên ổ đĩa
    pub ext: String,   // gửi sang app khác: tif | tif16 | jpg
    pub ext_name: String,
    pub ascii: bool,   // tên file: bỏ dấu tiếng Việt
    pub space: String, // thay khoảng trắng
    pub chime: bool,   // kêu bíp khi lọc, FULL AUTO, chép ảnh xong
}
impl Default for Prefs {
    fn default() -> Self {
        Prefs { last: true, splash: true, splash_at: 0, wide: false, scale: 100, no_hover: false, ground: String::new(), hands: 0, ram: 0.0, cache: 10, ext: "tif".into(), ext_name: "{ten}-Edit".into(), ascii: false, space: " ".into(), chime: false }
    }
}

/// Đưa các mục vào chỗ dùng: lúc mở app và mỗi khi đổi.
pub fn use_prefs() {
    use_hook(|| if SETTINGS.peek().prefs.wide { *super::keys::WIDE.write() = true; super::keys::fullscreen(true) });
    let p = use_memo(|| SETTINGS.read().prefs.clone());
    use_effect(move || {
        let p = p.read();
        crew::limit(p.hands as usize, (p.ram as f64 * (1u64 << 30) as f64) as u64);
        crate::ship::naming(p.ascii, &p.space);
        shell::window().set_zoom_level(p.scale as f64 / 100.0);
        super::js(format!("document.documentElement.style.setProperty('--ground', '{}')", if p.ground.is_empty() { "var(--pit)" } else { &p.ground }));
        shelf::MOST.store((p.cache.max(1) as u64) << 30, std::sync::atomic::Ordering::Relaxed);
    });
    // việc dài vừa xong thì kêu
    let mut was = use_signal(|| false);
    use_effect(move || {
        let on = BUSY.read().is_some();
        if *was.peek() != on { was.set(on); if !on && SETTINGS.peek().prefs.chime && !SETTINGS.peek().out.beep { super::js("cesBeep()".into()) } }
    });
}

fn put(f: impl FnOnce(&mut Prefs)) {
    tweak(|s| f(&mut s.prefs));
}

const TABS: [&str; 5] = ["Chung", "Hiệu năng", "Xem ảnh", "AI", "File"];

#[component]
pub fn PrefsBox() -> Element {
    let mut tab = use_signal(|| 0usize);
    let s = SETTINGS.read().clone();
    let p = s.prefs.clone();
    let mut used = use_signal(|| None::<u64>);
    use_hook(|| spawn(async move { used.set(crew::run(shelf::size).await) }));
    let gb = |b: u64| format!("{:.1} GB", b as f64 / 1e9).replace('.', ",");
    let example = crate::ship::plain_name(&"Trận đấu 01".to_string());
    rsx! {
        Frame { title: "Cài đặt", class: "wide prefs",
            div { class: "seg", role: "tablist", for (i, t) in TABS.iter().enumerate() { button { key: "{t}", role: "tab", "aria-selected": tab() == i, class: if tab() == i { "on" }, onclick: move |_| tab.set(i), "{t}" } } }
            match tab() {
                0 => rsx! {
                    Field { name: "Khi mở app", Pick { label: "Khi mở app", value: if p.last { "last" } else { "none" }, options: vec![("last", "Mở thư mục làm việc lần trước"), ("none", "Không mở thư mục nào")], set: |v: String| put(|p| p.last = v == "last") } }
                    Field { name: "", Check { on: p.splash, text: "Hiện màn hình chào", set: |v| put(|p| p.splash = v) } }
                    Field { name: "", Check { on: p.wide, text: "Mở app là phủ kín màn hình (F11)", set: |v| put(|p| p.wide = v) } }
                    Field { name: "Thẻ nhớ", Check { on: s.take.popup, text: "Cắm thẻ thì tự mở cửa sổ Ingest", set: |v| tweak(|s| s.take.popup = v) } }
                    Field { name: "Đánh dấu", Check { on: !s.no_next, text: "Xem ảnh lớn: Tag, loại, chấm sao xong thì sang ảnh kế", set: |v: bool| tweak(|s| s.no_next = !v) } }
                    Field { name: "Âm báo", Check { on: p.chime, text: "Kêu bíp khi lọc, chỉnh, chép ảnh xong", set: |v| put(|p| p.chime = v) } }
                },
                1 => rsx! {
                    Field { name: "Ảnh cùng lúc", Count { value: p.hands as f32, min: 0.0, max: 16.0, unit: "0 là tự động", set: |v| put(|p| p.hands = v as u32), label: "Số ảnh làm cùng lúc" } }
                    Field { name: "Giới hạn RAM", Pick { label: "Giới hạn RAM", value: "{p.ram}", options: vec![("0", "Tự động (nên dùng)"), ("2", "2 GB"), ("3", "3 GB"), ("4", "4 GB"), ("6", "6 GB"), ("8", "8 GB"), ("12", "12 GB"), ("16", "16 GB")], set: |v: String| put(|p| p.ram = v.parse().unwrap_or(0.0)) } }
                    p { class: "hint", "Đặt thấp thì app làm ít ảnh cùng lúc hơn: chậm hơn nhưng máy ít RAM không bị đứng." }
                    Field { name: "Kho xem trước", Count { value: p.cache as f32, min: 1.0, max: 500.0, unit: "GB trên ổ đĩa", set: |v| put(|p| p.cache = v as u32), label: "Dung lượng kho ảnh xem trước" }
                        button { disabled: BUSY.read().is_some(), onclick: move |_| { spawn(async move { crew::run(|| shelf::trim(0)).await; used.set(crew::run(shelf::size).await); if let Some(d) = folder::FOLDER.peek().clone() { folder::keep(); folder::open(d) } }); }, "Xoá kho" } }
                    p { class: "hint", {used.read().map_or("Đang đo...".into(), |b| format!("Đang dùng {}. Kho chỉ giữ ảnh nhỏ và bản khử nhiễu đã tính; xoá thì sao, cờ, chỉnh màu vẫn còn, app làm lại khi cần.", gb(b)))} }
                },
                2 => rsx! {
                    Field { name: "Cỡ giao diện", Pick { label: "Cỡ giao diện", value: "{p.scale}", options: vec![("80", "80 %"), ("90", "90 %"), ("100", "100 %"), ("110", "110 %"), ("125", "125 %"), ("150", "150 %")], set: |v: String| put(|p| p.scale = v.parse().unwrap_or(100)) } }
                    Field { name: "Nền quanh ảnh", Pick { label: "Nền quanh ảnh", value: p.ground.clone(), options: vec![("", "Như giao diện"), ("#000000", "Đen"), ("#262626", "Xám tối"), ("#4a4a4a", "Xám vừa"), ("#808080", "Xám trung tính"), ("#c8c8c8", "Xám sáng"), ("#ffffff", "Trắng")], set: |v| put(|p| p.ground = v) } }
                    Field { name: "Preset", Check { on: !p.no_hover, text: "Rê chuột lên preset, snapshot thì xem thử", set: |v: bool| put(|p| p.no_hover = !v) } }
                    Field { name: "Quick Develop", Check { on: s.all_steps, text: "Hiện đủ các thanh", set: |v| tweak(|s| s.all_steps = v) } }
                    Field { name: "Màn hình hai", button { onclick: |_| super::second::flip(), if *super::second::OPEN.read() { "Đóng cửa sổ xem ảnh riêng" } else { "Mở cửa sổ xem ảnh riêng (Ctrl+F11)" } } }
                },
                3 => rsx! {
                    Field { name: "Nháy đèn", Check { on: !s.no_flick, text: "Tự dò nháy đèn khi mở thư mục", set: |v: bool| tweak(|s| s.no_flick = !v) } }
                    Field { name: "Thói quen", button { onclick: |_| *SHEET.write() = Some(Sheet::Habits), "Xem, xoá thói quen AI đã học..." } }
                    Field { name: "Trợ lý", button { disabled: s.helper_known.is_empty(), onclick: |_| tweak(|s| s.helper_known.clear()), "Quên {s.helper_known.len()} câu đã dạy" } }
                    p { class: "hint", "Mọi phần AI chạy ngay trên máy này, không gửi ảnh hay câu hỏi đi đâu." }
                },
                _ => rsx! {
                    Field { name: "Mở app khác", Pick { label: "Mở app khác", value: p.ext.clone(), options: vec![("tif", "TIFF 8 bit"), ("tif16", "TIFF 16 bit"), ("jpg", "JPEG chất lượng 100")], set: |v| put(|p| p.ext = v) } input { r#type: "text", "aria-label": "Mẫu tên file", value: "{p.ext_name}", onchange: |e| put(|p| p.ext_name = e.value()) } }
                    p { class: "hint", "Ctrl+Alt+E: dựng bản đã chỉnh cạnh ảnh gốc rồi mở bằng app bạn chọn. Tên file: {{ten}} là tên gốc." }
                    Field { name: "", button { onclick: |_| crate::files::outside(targets(), true), disabled: targets().is_empty(), "Chọn lại app..." } span { class: "hint", {std::path::Path::new(&s.editor).file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default()} } }
                    Field { name: "Tên file ra", Check { on: p.ascii, text: "Bỏ dấu tiếng Việt", set: |v| put(|p| p.ascii = v) } Pick { label: "Tên file ra", value: p.space.clone(), options: vec![(" ", "Để nguyên khoảng trắng"), ("_", "Khoảng trắng thành _"), ("-", "Khoảng trắng thành -")], set: |v| put(|p| p.space = v) } }
                    p { class: "hint", "Ví dụ: Trận đấu 01 → {example}. Dùng khi xuất, đổi tên, Ingest. Nên bật khi gửi lên máy chủ cũ." }
                    Field { name: "Ảnh xuất", button { onclick: |_| choose("Nơi lưu ảnh xuất", |d| tweak(|s| (s.out.place, s.out.folder) = ("folder".into(), d))), "Chọn nơi lưu mặc định..." } }
                }
            }
            footer { button { onclick: |_| put(|p| *p = Prefs { splash_at: p.splash_at, ..Default::default() }), "Về mặc định" } button { class: "main", onclick: |_| *SHEET.write() = None, "Xong" } }
        }
    }
}

#[component]
pub fn About() -> Element {
    rsx! {
        Frame { title: "Về CES Studio", class: "wide",
            p { b { "CES Studio " {env!("CARGO_PKG_VERSION")} } " · Ban điều hành Thể thao Nhân văn CES" }
            p { class: "hint", "Sản phẩm được phát triển bởi Thanh Sơn và Trung Hiếu. Lọc, chỉnh, AI và xuất đều chạy trên máy này. App chỉ nối mạng khi kiểm tra mã thành viên, tải preset ở Get more và dùng FTP." }
            pre { class: "legal", {include_str!("../../giay_phep.txt")} }
            footer { button { class: "main", onclick: |_| *SHEET.write() = None, "Đóng" } }
        }
    }
}
