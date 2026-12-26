//! Trả ảnh cho giao diện, địa chỉ /ces/... Chỉ đưa thứ đã làm xong: trên Android mọi yêu cầu xếp một hàng, không việc nào được bắt cả hàng chờ.
//!   t/<id>/<bản>  ảnh nhỏ     v/<id>/<bản>  ảnh lớn     f/<id>/<bản>  ảnh đủ cỡ     s/<n>  khung đang chỉnh     o/<tên>  hình của app
use crate::{model::*, shelf, stage};
use crate::shell::{wry::http::Response, AssetRequest, RequestAsyncResponder};
use std::fs;

/// Địa chỉ một ảnh. Có thêm số của lần mở app: trên máy tính, số thứ tự ảnh dùng lại từ đầu mỗi lần mở, khung web không được lấy hình cũ đã nhớ.
pub fn url(kind: &str, id: u32, ver: u32) -> String {
    static RUN: std::sync::OnceLock<u64> = std::sync::OnceLock::new();
    let run = RUN.get_or_init(|| std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs()));
    format!("/ces/{kind}/{id}/{ver}/{run}")
}

/// Ảnh nhỏ tạm khi bản nét chưa làm xong.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn quick(id: u32) -> Option<Vec<u8>> {
    crate::folder::quick(id)
}
#[cfg(any(target_os = "android", target_os = "ios"))]
fn quick(_: u32) -> Option<Vec<u8>> {
    None
}

/// Ảnh đã dựng để in.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn ink(id: u32) -> Option<Vec<u8>> {
    crate::desk::show::ink(id)
}
#[cfg(any(target_os = "android", target_os = "ios"))]
fn ink(_: u32) -> Option<Vec<u8>> {
    None
}

/// Bản xem trước của Photo Merge.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn fused() -> Option<Vec<u8>> {
    Some(crate::desk::fuse::SHOW.lock().unwrap().clone())
}
#[cfg(any(target_os = "android", target_os = "ios"))]
fn fused() -> Option<Vec<u8>> {
    None
}

/// Ảnh xem thử đã gắn logo, cho tab Export và Watermark Editor.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn branded() -> Vec<u8> {
    crate::desk::brand::JPG.lock().unwrap().clone()
}
#[cfg(any(target_os = "android", target_os = "ios"))]
fn branded() -> Vec<u8> {
    vec![]
}

pub fn answer(q: AssetRequest, r: RequestAsyncResponder, plain: Option<Photo>) {
    let path = q.uri().path().to_string();
    let go = move || {
        let part: Vec<&str> = path.trim_matches('/').split('/').skip(1).collect();
        let num = |i: usize| part.get(i).and_then(|s| s.parse::<u32>().ok()).unwrap_or(0);
        let (id, ver) = (num(1), num(2));
        let (kind, body) = match part.first().copied().unwrap_or("") {
            "t" if ver & ORIGIN_VER > 0 => ("image/jpeg", fs::read(shelf::file(id, "_s.jpg")).ok().or_else(|| quick(id))),
            "t" => ("image/jpeg", fs::read(shelf::file(id, "_e.jpg")).or_else(|_| fs::read(shelf::file(id, "_s.jpg"))).ok().or_else(|| quick(id))),
            "v" => ("image/jpeg", stage::large((id, ver, false)).map(|b| b.to_vec()).or_else(|| fs::read(shelf::file(id, "_m.jpg")).ok())),
            "f" => ("image/jpeg", stage::large((id, ver, true)).map(|b| b.to_vec()).or_else(|| fs::read(shelf::original(&plain?)).ok())),
            #[cfg(feature = "tu_thu")]
            "ms" => ("text/plain", Some(stage::SPENT.load(std::sync::atomic::Ordering::Relaxed).to_string().into_bytes())),
            "s" => ("application/octet-stream", Some(stage::frame())),
            "o" => match part.get(1).copied() {
                Some("in") => ("image/jpeg", ink(num(2))),
                Some("ghep") => ("image/jpeg", fused()),
                Some("dau") => ("image/jpeg", Some(branded())),
                #[cfg(not(any(target_os = "android", target_os = "ios")))]
                Some("ra") => ("image/jpeg", Some(crate::desk::export::picture())),
                #[cfg(not(any(target_os = "android", target_os = "ios")))]
                Some("chao") => ("image/jpeg", crate::desk::splash::picture(num(2))),
                #[cfg(not(any(target_os = "android", target_os = "ios")))]
                Some("hieu") => ("image/png", Some(include_bytes!("../../autoedit/assets/club_logo.png").to_vec())),
                Some("soi_dau.png") => ("image/png", Some(include_bytes!("../../web/assets/soi_dau.png").to_vec())),
                Some("soi.png") => ("image/png", Some(include_bytes!("../../web/assets/soi.png").to_vec())),
                _ => ("text/plain", None),
            },
            _ => ("text/plain", None),
        };
        let keep = if kind == "image/jpeg" { "max-age=86400" } else { "no-store" };
        let ok = body.is_some();
        if let Ok(a) = Response::builder().status(if ok { 200 } else { 404 }).header("Content-Type", kind).header("Cache-Control", keep).body(body.unwrap_or_default()) {
            r.respond(a);
        }
    };
    std::thread::spawn(go);
}
