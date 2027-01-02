//! Cài đặt của bản máy tính, nhớ giữa các lần mở app: home()/cai_dat.json.
use crate::{host, ship::Out, take::Plan};
use ces_core::cull::Rules;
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
    pub presets: Vec<(String, Vec<f32>)>, // preset của tôi ở các bản thử cũ, xem preset.rs
    pub tether: crate::desk::tether::How,
    pub vector: Scope, // Vectorscope
    pub sizes: [f32; 3], // chiều cao ảnh ở dải ảnh, bề rộng cột trái, cột phải của Develop
    pub split: u8, // kiểu so trước sau dùng khi bấm nút: 1 trái phải, 2 trên dưới, 3 chia đôi trái phải, 4 chia đôi trên dưới
    pub solo: bool, // mở một mục thì đóng các mục khác cùng cột
    pub ask_out: bool, // Ctrl+Shift+E chỉ mở tab Export, không xuất ngay
    pub prefs: crate::desk::prefs::Prefs,
    pub helper_known: Vec<(String, String)>, // trợ lý: câu người dùng đã chỉ đúng ý, mã việc
    pub learned: Vec<String>, // bài học đã xem hết
    pub sync_even: bool, // Sync kèm bù màu theo góc máy
    pub tone: crate::tones::Choice, // Khớp màu theo ảnh mẫu
    pub pledged: std::collections::BTreeMap<String, String>, // bộ preset chỉ dùng cá nhân đã cam kết: mã bộ, ngày giờ
    pub skip_copy: Vec<String>, // các mục bỏ tick trong hộp Copy
    pub skip_sync: Vec<String>, // và trong hộp Sync
    pub no_flick: bool, // không tự dò nháy đèn khi mở ảnh
    pub clean_level: f32,     // mức Smart Denoise dùng khi bấm nút
    pub skin_look: u8,        // kiểu trắng da dùng khi bấm Auto trắng da
    pub no_next: bool,        // đánh dấu xong không tự sang ảnh kế
    #[serde(with = "RulesDef")]
    pub rules: Rules,         // các ô tích ở mục Lọc tự động dùng gần nhất, cho thư mục chưa lọc lần nào
    pub editor: String,       // ứng dụng để mở ảnh (Ctrl+E)
    pub copy_to: Vec<String>, // các nơi vừa chép, chuyển ảnh tới
    pub copy_how: String,     // trùng tên: both | skip | over
    pub name_as: String,      // mẫu tên của lần đổi tên trước
    pub ftp_get: crate::ftp::Get, // nhận ảnh từ máy chủ
    pub ftp_put: crate::ftp::Host, // gửi ảnh lên máy chủ
    pub ftp_put_dir: String,
    pub cam: crate::camera::Cam, // máy ảnh gửi thẳng vào app
    pub save_dir: String,     // nơi vừa Save as
    pub slide: crate::desk::show::Slide,
    pub paper: crate::desk::show::Paper,
    pub captions: Vec<(String, crate::caption::Words)>, // mẫu caption
    // tab Export
    pub out: Out,
    pub marks: Vec<(String, crate::mark::Mark)>, // các bộ watermark đã lưu
    pub out_mine: Vec<(String, Out)>,
    pub out_ticked: Vec<String>,
    pub out_each: bool,       // mỗi preset một thư mục con
    pub scope: String,        // sel | tag | shown | good | todo
    pub skip_out: bool,
    // nhập ảnh
    pub take: Plan,
    pub take_sets: Vec<(String, Plan)>,
}

/// Để ghi được Rules ra file: cùng các mục với bản trong lõi, thêm bớt mà quên ở đây thì không dựng được app.
#[derive(Serialize, Deserialize, Default)]
#[serde(remote = "Rules", default)]
pub struct RulesDef {
    whole: bool,
    subject: Option<f32>,
    face: Option<f32>,
    need_face: bool,
    light: bool,
    best: bool,
    blink: bool,
    emotion: bool,
    eyes: Option<f32>,
}

/// Vectorscope dưới Histogram.
#[derive(Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Scope {
    pub show: bool,
    pub shut: bool, // thu gọn, chỉ còn dòng tên
    pub face: bool, // hiện ở tab Retouch
    pub big: bool,
    pub near: bool, // phóng gấp đôi phần giữa
}
impl Default for Scope {
    fn default() -> Self {
        Scope { show: true, shut: false, face: false, big: false, near: false }
    }
}

impl Default for Settings {
    fn default() -> Self {
        Settings {
            sizes: [67.0, 240.0, 410.0], split: 1, solo: false, ask_out: false, no_flick: false, prefs: Default::default(), helper_known: vec![], learned: vec![], pledged: Default::default(), tone: Default::default(), sync_even: false, tether: Default::default(), vector: Default::default(),
            recent: vec![], cell: 200, closed: vec![], pinned: vec!["export".into(), "export_tag".into()], live_dir: String::new(), live_copy: false, live_old: false, live_then: String::new(), no_side: false, all_steps: false, presets: vec![], skip_copy: ces_core::more::OWN.map(String::from).to_vec(), skip_sync: ces_core::more::OWN.map(String::from).to_vec(), clean_level: 80.0, skin_look: 0, no_next: false, rules: Rules::default(), editor: String::new(), copy_to: vec![], copy_how: "both".into(), name_as: "{ngay}_{so}".into(), ftp_get: Default::default(), ftp_put: Default::default(), ftp_put_dir: "/".into(), cam: Default::default(), save_dir: String::new(), slide: Default::default(), paper: Default::default(), captions: vec![], out: Out::default(), out_mine: vec![], marks: vec![], out_ticked: vec![], out_each: true, scope: "sel".into(), skip_out: true,
            take: Plan::default(), take_sets: vec![],
        }
    }
}

fn file() -> PathBuf {
    host::home().join("cai_dat.json")
}

/// Đọc thẳng từ đĩa: dùng được cả khi chưa có cửa sổ nào.
pub fn read() -> Settings {
    fs::read(file()).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default()
}

pub static SETTINGS: GlobalSignal<Settings> = Signal::global(read);

/// Các mục ban đầu gập sẵn. Trong sổ thì mở ra được ghi là "+tên".
const SHUT: [&str; 10] = ["curve", "grading", "detail", "lens", "transform", "effects", "calibration", "x-sharp", "x-what", "x-after"];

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
