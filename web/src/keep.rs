//! Nhớ công việc trong trình duyệt: mở lại đúng những ảnh đó thì Tag, sao, nhãn, chỉnh sửa và điểm AI vẫn còn. Mỗi ảnh một mục trong
//! localStorage, tên mục là tên file + dung lượng. Trình duyệt không cho lưu (cửa sổ riêng tư, hết chỗ) thì thôi, app vẫn chạy.
use crate::model::*;
use ces_core::{cull::Report, photo::Edit};
use dioxus::prelude::*;
use std::{cell::RefCell, collections::HashMap, rc::Rc};
use web_sys::Storage;

const MARK: &str = "ces2/";

fn shelf() -> Option<Storage> {
    web_sys::window()?.local_storage().ok()?
}

fn name(p: &Photo) -> String {
    format!("{MARK}{}/{}", p.name, p.bytes)
}

/// Dãy số -> chữ, bỏ số 0 cho gọn.
fn write(v: impl Iterator<Item = f32>) -> String {
    v.map(|x| if x == 0.0 { String::new() } else { format!("{}", (x * 1e4).round() / 1e4) }).collect::<Vec<_>>().join(",")
}

fn text(p: &Photo) -> String {
    let marks = format!("{},{},{},{},0", match p.flag { Flag::None => 0, Flag::Tag => 1, Flag::Reject => 2 }, p.stars, p.label, p.spare as u8);
    let edit = if p.edit.is_plain() { String::new() } else { write(p.edit.pack().into_iter()) };
    let seen = p.report.as_ref().map_or(String::new(), |r| write(r.pack().into_iter()));
    if marks == "0,0,0,0,0" && edit.is_empty() && seen.is_empty() { String::new() } else { format!("{marks}|{edit}|{seen}") }
}

/// Lấy lại những gì đã nhớ cho một ảnh vừa mở.
pub fn recall(p: &mut Photo) {
    let Some(t) = shelf().and_then(|s| s.get_item(&name(p)).ok().flatten()) else { return };
    let mut part = t.split('|').map(|s| s.split(',').map(|x| x.parse::<f32>().unwrap_or(0.0)).collect::<Vec<_>>());
    let (Some(m), Some(e), Some(r)) = (part.next(), part.next(), part.next()) else { return };
    let [flag, stars, label, spare, bw] = m[..] else { return };
    p.flag = match flag as u8 { 1 => Flag::Tag, 2 => Flag::Reject, _ => Flag::None };
    (p.stars, p.label, p.spare) = ((stars as u8).min(5), (label as u8).min(5), spare > 0.0);
    let mut e = e;
    if e.len() == 36 {
        e.extend([bw, 0.0, 0.0]); // cách ghi của bản dev.2
    }
    if let Some(e) = Edit::unpack(&e).filter(|e| !e.is_plain()) {
        p.step("Lần trước", e);
    }
    p.report = (r.len() > 1).then(|| Report::unpack(&r)).flatten().map(Rc::new);
}

thread_local!(static LAST: RefCell<HashMap<u32, String>> = RefCell::new(HashMap::new()));

/// Ghi lại các ảnh vừa đổi. Gọi sau mỗi lần danh sách ảnh thay đổi.
pub fn save() {
    let Some(s) = shelf() else { return };
    LAST.with(|last| {
        let mut last = last.borrow_mut();
        for p in PHOTOS.read().iter() {
            let t = text(p);
            if last.get(&p.id).map_or(!t.is_empty(), |old| *old != t) {
                let _ = if t.is_empty() { s.remove_item(&name(p)) } else { s.set_item(&name(p), &t) };
                last.insert(p.id, t);
            }
        }
    });
}
