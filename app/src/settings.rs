//! Cài đặt của bản máy tính, nhớ giữa các lần mở app: home()/cai_dat.json.
use crate::host;
use dioxus::prelude::*;
use serde::{Deserialize, Serialize};
use std::{fs, path::PathBuf};

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Settings {
    pub recent: Vec<String>, // các thư mục vừa mở, mới nhất trước
    pub cell: u32,           // cỡ ô trên lưới
    pub out_dir: String,     // rỗng: thư mục con cạnh ảnh gốc
    pub out_sub: String,
    pub out_side: usize, // cạnh dài, 0: cỡ gốc
    pub out_quality: u8,
    pub out_suffix: String,
}

impl Default for Settings {
    fn default() -> Self {
        Settings { recent: vec![], cell: 200, out_dir: String::new(), out_sub: "Xuat".into(), out_side: 2048, out_quality: 92, out_suffix: "_CES".into() }
    }
}

fn file() -> PathBuf {
    host::home().join("cai_dat.json")
}

pub static SETTINGS: GlobalSignal<Settings> = Signal::global(|| fs::read(file()).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default());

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
