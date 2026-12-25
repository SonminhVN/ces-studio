//! Cài đặt của bản máy tính, nhớ giữa các lần mở app: home()/cai_dat.json.
use crate::{host, ship::Out, take::Plan};
use dioxus::prelude::*;
use serde::{Deserialize, Serialize};
use std::{fs, path::PathBuf};

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Settings {
    pub recent: Vec<String>,  // các thư mục vừa mở, mới nhất trước
    pub cell: u32,            // cỡ ô trên lưới
    pub closed: Vec<String>,  // các mục đang gập ở hai cột
    pub pinned: Vec<String>,  // việc trong menu được ghim ra Thao tác nhanh
    // Live Ingest
    pub live_dir: String,     // thư mục theo dõi, rỗng: chính thư mục đang mở
    pub live_copy: bool,      // chép ảnh mới từ đó vào thư mục đang mở; tắt: mở thẳng thư mục theo dõi
    pub live_old: bool,       // lấy cả ảnh nằm sẵn trong đó
    pub live_then: String,    // việc tự làm cho ảnh mới, rỗng: để nguyên
    pub no_side: bool,        // Culling: ẩn cột ảnh bên phải (phím P)
    pub all_steps: bool,      // Quick Develop hiện đủ các thanh
    pub presets: Vec<(String, Vec<f32>)>, // preset của tôi
    pub skip_parts: Vec<String>, // các mục bỏ tick trong hộp Copy / Sync
    pub no_next: bool,        // đánh dấu xong không tự sang ảnh kế
    pub editor: String,       // ứng dụng để mở ảnh (Ctrl+E)
    pub copy_to: Vec<String>, // các nơi vừa chép, chuyển ảnh tới
    pub copy_how: String,     // trùng tên: both | skip | over
    pub name_as: String,      // mẫu tên của lần đổi tên trước
    pub captions: Vec<(String, crate::caption::Words)>, // mẫu caption
    // tab Export
    pub out: Out,
    pub out_mine: Vec<(String, Out)>,
    pub out_ticked: Vec<String>,
    pub out_each: bool,       // mỗi preset một thư mục con
    pub scope: String,        // sel | tag | shown | good | todo
    pub skip_out: bool,
    // nhập ảnh
    pub take: Plan,
    pub take_sets: Vec<(String, Plan)>,
}

impl Default for Settings {
    fn default() -> Self {
        Settings {
            recent: vec![], cell: 200, closed: vec![], pinned: vec!["export".into(), "export_tag".into()], live_dir: String::new(), live_copy: false, live_old: false, live_then: String::new(), no_side: false, all_steps: false, presets: vec![], skip_parts: ces_core::more::OWN.iter().map(|s| s.to_string()).collect(), no_next: false, editor: String::new(), copy_to: vec![], copy_how: "both".into(), name_as: "{ngay}_{so}".into(), captions: vec![], out: Out::default(), out_mine: vec![], out_ticked: vec![], out_each: true, scope: "sel".into(), skip_out: true,
            take: Plan::default(), take_sets: vec![],
        }
    }
}

fn file() -> PathBuf {
    host::home().join("cai_dat.json")
}

pub static SETTINGS: GlobalSignal<Settings> = Signal::global(|| fs::read(file()).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default());

/// Các mục ban đầu gập sẵn. Trong sổ thì mở ra được ghi là "+tên".
const SHUT: [&str; 7] = ["curve", "grading", "detail", "lens", "transform", "effects", "calibration"];

pub fn is_open(id: &str) -> bool {
    let c = &SETTINGS.read().closed;
    if SHUT.contains(&id) { c.iter().any(|c| c.strip_prefix('+') == Some(id)) } else { !c.iter().any(|c| c == id) }
}

pub fn set_open(id: &str, on: bool) {
    let key = if SHUT.contains(&id) { format!("+{id}") } else { id.to_string() };
    tweak(|s| {
        s.closed.retain(|c| *c != key);
        if on == key.starts_with('+') { s.closed.push(key) }
    });
}

/// Đổi một mục rồi ghi lại.
pub fn tweak(f: impl FnOnce(&mut Settings)) {
    let mut s = SETTINGS.peek().clone();
    f(&mut s);
    if s != *SETTINGS.peek() {
        let _ = fs::create_dir_all(host::home());
        let _ = serde_json::to_vec_pretty(&s).map(|b| fs::write(file(), b));
        *SETTINGS.write() = s;
    }
}
