//! Trả ảnh cho giao diện, địa chỉ /ces/... Chỉ đưa thứ đã làm xong: trên Android mọi yêu cầu xếp một hàng, không việc nào được bắt cả hàng chờ.
//!   t/<id>/<bản>  ảnh nhỏ     v/<id>/<bản>  ảnh lớn     f/<id>/<bản>  ảnh đủ cỡ     s/<n>  khung đang chỉnh     o/<tên>  hình của app
use crate::{model::*, shelf, stage};
use crate::shell::{wry::http::Response, AssetRequest, RequestAsyncResponder};
use std::fs;

pub fn answer(q: AssetRequest, r: RequestAsyncResponder, plain: Option<Photo>) {
    let path = q.uri().path().to_string();
    let go = move || {
        let part: Vec<&str> = path.trim_matches('/').split('/').skip(1).collect();
        let num = |i: usize| part.get(i).and_then(|s| s.parse::<u32>().ok()).unwrap_or(0);
        let (id, ver) = (num(1), num(2));
        let (kind, body) = match part.first().copied().unwrap_or("") {
            "t" => ("image/jpeg", fs::read(shelf::file(id, "_e.jpg")).or_else(|_| fs::read(shelf::file(id, "_s.jpg"))).ok()),
            "v" => ("image/jpeg", stage::large((id, ver, false)).map(|b| b.to_vec()).or_else(|| fs::read(shelf::file(id, "_m.jpg")).ok())),
            "f" => ("image/jpeg", stage::large((id, ver, true)).map(|b| b.to_vec()).or_else(|| fs::read(shelf::original(&plain?)).ok())),
            #[cfg(feature = "tu_thu")]
            "ms" => ("text/plain", Some(stage::SPENT.load(std::sync::atomic::Ordering::Relaxed).to_string().into_bytes())),
            "s" => ("application/octet-stream", Some(stage::frame())),
            "o" => match part.get(1).copied() {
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
