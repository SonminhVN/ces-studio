//! Tethered Capture: ảnh vừa chụp hiện thẳng trong Develop. App nhận file, không điều khiển máy ảnh: phần mềm của hãng (qua cáp USB) hoặc chính máy ảnh
//! (qua FTP) ghi ảnh vào thư mục, app đưa ảnh vào lưới (folder::live), chỉnh màu theo lựa chọn rồi hiện ảnh mới nhất.
use super::{boxes::Frame, export::{Check, Field}, go, wire};
use crate::{acts, folder, model::*, preset, settings::{tweak, SETTINGS}};
use ces_core::more::OWN;
use dioxus::{core::spawn_forever, prelude::*};
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

const PREV: &str = "@prev";
const SOFT: &str = "Cắm máy vào máy tính, mở phần mềm chụp của hãng (EOS Utility, NX Tether, Imaging Edge, X Acquire, LUMIX Tether...) rồi đặt nơi lưu ảnh đúng vào thư mục này. Bấm máy trên thân máy hoặc trong phần mềm của hãng.";
const CAM: &str = "App tự làm máy chủ FTP, máy ảnh cùng mạng Wi-Fi hoặc mạng dây gửi ảnh thẳng vào. Cửa sổ kế tiếp hiện địa chỉ, tên đăng nhập và mật khẩu để nhập vào máy ảnh.";
const FTP: &str = "Máy ảnh gửi ảnh lên một máy chủ FTP khác, app tải về ngay. Máy chủ và thư mục chọn ở cửa sổ kế tiếp.";

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct How {
    pub source: String, // dir | cam | ftp
    pub dir: String,
    pub look: String, // chỉnh màu cho ảnh mới: rỗng, PREV, hay khoá preset
    pub follow: bool,
}
impl Default for How {
    fn default() -> Self {
        How { source: "dir".into(), dir: String::new(), look: String::new(), follow: true }
    }
}

/// Buổi chụp đang chạy.
#[derive(Clone, PartialEq)]
struct Shoot {
    name: String,
    n: usize,
    last: Option<u32>, // tấm chụp ngay trước; lúc mới bắt đầu là ảnh đang xem
    was: (bool, bool, bool), // Live Ingest, máy chủ FTP, máy ảnh đã chạy từ trước buổi chụp
    bar: bool,
}

static NOW_ON: GlobalSignal<Option<Shoot>> = Signal::global(|| None);
/// Ảnh mới đang chờ hiện: người dùng còn đang kéo dở.
static WANT: GlobalSignal<Option<u32>> = Signal::global(|| None);

pub fn on() -> bool {
    NOW_ON.peek().is_some()
}

/// Ctrl+T: chưa chụp thì mở hộp, đang chụp thì ẩn, hiện thanh dưới ảnh.
pub fn ask() {
    if let Some(s) = NOW_ON.write().as_mut() { return s.bar = !s.bar }
    *SHEET.write() = Some(Sheet::Tether);
}

fn start(name: String) {
    let h = SETTINGS.peek().tether.clone();
    let was = (*folder::LIVE.peek(), wire::pulling(), wire::listening());
    if h.source == "dir" {
        if let Err(e) = folder::pour_into(Path::new(&h.dir)) { return *NOTE.write() = e }
    }
    *NOW_ON.write() = Some(Shoot { name: name.clone(), n: 0, last: *NOW.peek(), was, bar: true });
    *SHEET.write() = match h.source.as_str() { "cam" => Some(Sheet::FtpCam), "ftp" if !was.1 => Some(Sheet::FtpGet), _ => None };
    *NOTE.write() = format!("Tethered Capture: bắt đầu {name}");
    if !PHOTOS.peek().is_empty() { go(Page::Develop) }
}

pub fn stop() {
    let Some(s) = NOW_ON.write().take() else { return };
    let h = SETTINGS.peek().tether.clone();
    if h.source == "ftp" && !s.was.1 { wire::stop_pull() }
    if h.source == "cam" && !s.was.2 { wire::stop_cam() }
    if !s.was.0 { *folder::LIVE.write() = false }
    *NOTE.write() = format!("Tethered Capture: đã dừng {}, nhận {} ảnh", s.name, s.n);
}

/// Ảnh mới đã vào lưới: chỉnh màu, gom vào bộ sưu tập của buổi chụp, hiện tấm mới nhất.
pub fn arrived(mut ids: Vec<u32>) {
    let Some(s) = NOW_ON.peek().clone() else { return };
    let h = SETTINGS.peek().tether.clone();
    let at = |i: &u32| photo(*i).map_or((0.0, String::new()), |p| (p.when, p.name));
    ids.sort_by(|a, b| { let (a, b) = (at(a), at(b)); a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)) });
    if h.look == PREV {
        if let Some(p) = s.last.and_then(photo).filter(|p| !p.edit.is_plain()) {
            acts::apply(ids.clone(), &format!("Giống ảnh trước ({})", p.name), |old| acts::mixed(old, &p.edit, &OWN.map(String::from)));
        }
    } else if let Some(p) = preset::find(&h.look).filter(|_| !h.look.is_empty()) {
        preset::apply(ids.clone(), &p);
    }
    change(&ids, |p| if !p.cols.contains(&s.name) { p.cols.push(s.name.clone()) });
    let Some(&new) = ids.last() else { return };
    if let Some(s) = NOW_ON.write().as_mut() { (s.n, s.last) = (s.n + ids.len(), Some(new)) }
    if *PAGE.peek() == Page::Grid && s.n == 0 { go(Page::Develop) }
    if h.follow {
        let idle = WANT.peek().is_none();
        *WANT.write() = Some(new);
        if idle { spawn_forever(show()); }
    }
}

/// Hiện tấm mới nhất. Đang kéo thanh, đang mở hộp hay đang dùng công cụ trên ảnh thì chờ xong đã.
async fn show() {
    while crate::dials::DRAFT.peek().is_some() || SHEET.peek().is_some() || *TOOL.peek() != Tool::None { crate::both::pause(150).await }
    if let Some(id) = WANT.write().take() { pick(id) }
}

#[component]
fn Looks() -> Element {
    let look = SETTINGS.read().tether.look.clone();
    rsx! {
        select { "aria-label": "Chỉnh màu ảnh mới", title: "Chỉnh màu tự áp cho ảnh mới. Giống ảnh chụp trước: chép mọi chỉnh sửa của tấm chụp ngay trước, không chép crop", onchange: |e| tweak(|s| s.tether.look = e.value()),
            option { value: "", selected: look.is_empty(), "Không chỉnh" }
            option { value: PREV, selected: look == PREV, "Giống ảnh chụp trước" }
            preset::Options { now: if look == PREV { String::new() } else { look.clone() } }
        }
    }
}

#[component]
pub fn TetherBox() -> Element {
    let h = SETTINGS.read().tether.clone();
    let mut name = use_signal(|| { let d = folder::stamp(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs())); let v: Vec<&str> = d.split([':', ' ', '-']).collect(); if v.len() > 2 { format!("Buổi chụp {}-{}-{}", v[2], v[1], v[0]) } else { "Buổi chụp".into() } });
    use_hook(|| if SETTINGS.peek().tether.dir.is_empty() { if let Some(d) = folder::FOLDER.peek().clone() { tweak(|s| s.tether.dir = d.to_string_lossy().into()) } });
    let ready = h.source != "dir" || Path::new(&h.dir).is_dir();
    rsx! {
        Frame { title: "Tethered Capture", class: "wide",
            Field { name: "Tên buổi chụp", input { r#type: "text", value: "{name}", "aria-label": "Tên buổi chụp", title: "Ảnh chụp trong buổi được gom vào bộ sưu tập mang tên này", oninput: move |e| name.set(e.value()) } }
            fieldset { legend { "Nhận ảnh từ" }
                for (k, t) in [("dir", "Dây USB, qua phần mềm của hãng"), ("cam", "Máy ảnh gửi thẳng vào app qua Wi-Fi"), ("ftp", "Máy chủ FTP có sẵn")] {
                    label { key: "{k}", input { r#type: "radio", name: "tether", checked: h.source == k, onchange: move |_| tweak(|s| s.tether.source = k.into()) } "{t}" }
                }
            }
            if h.source == "dir" {
                Field { name: "Thư mục", input { r#type: "text", value: "{h.dir}", "aria-label": "Thư mục phần mềm của hãng lưu ảnh vào", onchange: |e| tweak(|s| s.tether.dir = e.value().trim().into()) }
                    button { onclick: |_| { spawn(async { if let Some(d) = rfd::AsyncFileDialog::new().set_title("Thư mục phần mềm của hãng lưu ảnh vào").pick_folder().await { let d = PathBuf::from(d.path()); tweak(|s| s.tether.dir = d.to_string_lossy().into()) } }); }, "Chọn..." } }
            }
            p { class: "hint", {match h.source.as_str() { "cam" => CAM, "ftp" => FTP, _ => SOFT }} }
            Field { name: "Ảnh mới", Looks {} }
            Field { name: "", Check { on: h.follow, text: "Tự chuyển sang ảnh vừa chụp", set: |v| tweak(|s| s.tether.follow = v) } }
            p { class: "hint", "App nhận và hiện ảnh. App không bấm máy, không đổi thông số máy và không có live view." }
            footer {
                button { onclick: |_| *SHEET.write() = None, "Huỷ" }
                button { class: "main", disabled: !ready || name.read().trim().is_empty(), onclick: move |_| start(name.peek().trim().to_string()), "Bắt đầu" }
            }
        }
    }
}

/// Thanh dưới ảnh ở Develop: tên buổi, số ảnh, thông số ảnh vừa chụp, chỉnh màu, dừng.
#[component]
pub fn TetherBar() -> Element {
    let Some(s) = NOW_ON.read().clone().filter(|s| s.bar) else { return rsx! {} };
    let h = SETTINGS.read().tether.clone();
    let last = s.last.filter(|_| s.n > 0).and_then(photo);
    let shot = last.as_ref().map_or("Chờ ảnh đầu tiên".to_string(), |p| { let v: Vec<&str> = [&p.info.shutter, &p.info.aperture, &p.info.iso].into_iter().map(String::as_str).filter(|v| !v.is_empty()).collect(); if v.is_empty() { "Ảnh không có thông số chụp".into() } else { v.join("    ") } });
    let from = last.map_or_else(|| match h.source.as_str() { "ftp" => "Nhận từ máy chủ FTP".into(), "cam" => "Máy ảnh gửi qua Wi-Fi".into(), _ => h.dir.clone() }, |p| p.name);
    rsx! {
        div { class: "tether", role: "status",
            div { b { "{s.name}, {s.n} ảnh" } small { "{from}" } }
            strong { "{shot}" }
            label { "Ảnh mới" Looks {} }
            label { title: "Ảnh vừa chụp hiện lên ngay. Đang kéo thanh hoặc crop dở thì app chờ bạn xong", input { r#type: "checkbox", checked: h.follow, onchange: |e| tweak(|s| s.tether.follow = e.checked()) } "Tự xem" }
            button { title: "Kết thúc buổi chụp. Ảnh đã nhận giữ nguyên trong thư mục", onclick: |_| stop(), "Dừng" }
            button { class: "x", title: "Ẩn thanh này (Ctrl+T). Vẫn nhận ảnh", "aria-label": "Ẩn thanh Tethered Capture", onclick: |_| ask(), "×" }
        }
    }
}
