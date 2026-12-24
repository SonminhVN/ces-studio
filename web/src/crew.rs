//! Gọi đội thợ AI ở luồng phụ (pool.js) từ Rust.
use crate::model::{Photo, BUSY};
use ces_core::{cull::Report, photo::Edit};
use dioxus::prelude::*;
use futures_util::future::join_all;
use js_sys::Float32Array;
use std::{cell::Cell, future::Future};
use wasm_bindgen::prelude::*;
use web_sys::Blob;

mod js {
    use super::*;
    #[wasm_bindgen(module = "/src/pool.js")]
    extern "C" {
        #[wasm_bindgen(catch)]
        pub async fn hire(kit: &str, tell: &Closure<dyn Fn(f64)>) -> Result<JsValue, JsValue>;
        #[wasm_bindgen(catch)]
        pub async fn look(blob: &Blob, turn: u16) -> Result<JsValue, JsValue>;
        #[wasm_bindgen(catch)]
        pub async fn tune(blob: &Blob, turn: u16, edit: Float32Array, how: u8) -> Result<JsValue, JsValue>;
        #[wasm_bindgen(catch)]
        pub async fn skin(key: &str, blob: &Blob, turn: u16) -> Result<JsValue, JsValue>;
        #[wasm_bindgen(catch)]
        pub async fn full(key: &str, blob: &Blob, turn: u16, edit: Float32Array) -> Result<JsValue, JsValue>;
    }
}

/// Chuẩn bị cho các việc: "look" chấm ảnh, "tone" chỉnh sáng, "skin" tìm da (nhiều việc thì cách nhau bằng dấu cách), "" không cần mô hình. -> số thợ, hoặc câu nói vì sao không chạy được.
pub async fn ready(kit: &str) -> Result<usize, String> {
    let (rt, scope) = (dioxus::core::Runtime::current(), dioxus::core::current_scope_id());
    let tell = Closure::<dyn Fn(f64)>::new(move |part: f64| rt.in_scope(scope, || *BUSY.write() = Some(("Đang tải AI, chỉ lần đầu (%)".into(), (part * 100.0) as usize, 100))));
    js::hire(kit, &tell).await.map(|n| n.as_f64().unwrap_or(1.0) as usize).map_err(|e| {
        let why = e.dyn_ref::<js_sys::Error>().map_or("không rõ lý do".to_string(), |e| e.message().into());
        format!("Không chạy được AI trên trình duyệt này: {why}")
    })
}

fn numbers(v: Result<JsValue, JsValue>) -> Option<Vec<f32>> {
    v.ok().map(|v| Float32Array::from(v).to_vec())
}

pub async fn look(blob: &Blob, turn: u16) -> Option<Report> {
    Report::unpack(&numbers(js::look(blob, turn).await)?)
}

/// how: 1 Auto Tone, 2 Auto màu.
pub async fn tune(blob: &Blob, turn: u16, e: &Edit, how: u8) -> Option<Edit> {
    Edit::unpack(&numbers(js::tune(blob, turn, Float32Array::from(&e.pack()[..]), how).await)?)
}

/// Tìm vùng da -> ảnh PNG.
pub async fn skin(p: &Photo) -> Option<Blob> {
    js::skin(&p.key(), &p.file, p.turn).await.ok()?.dyn_into().ok()
}

/// FULL AUTO -> thiết lập mới, vùng da.
pub async fn full(p: &Photo) -> Option<(Edit, Blob)> {
    let r = js::full(&p.key(), &p.file, p.turn, Float32Array::from(&p.edit.pack()[..])).await.ok()?;
    let get = |k: &str| js_sys::Reflect::get(&r, &k.into()).ok();
    Some((Edit::unpack(&Float32Array::from(get("edit")?).to_vec())?, get("skin")?.dyn_into().ok()?))
}

/// Làm f cho từng ảnh, nhiều ảnh cùng lúc, thanh tiến trình tên `what`. go: trả false thì dừng, không nhận ảnh mới. -> số ảnh đã làm.
pub async fn each<F: Future<Output = ()>>(crew: usize, ids: &[u32], what: &str, go: impl Fn() -> bool, f: impl Fn(u32) -> F) -> usize {
    let (at, done) = (Cell::new(0), Cell::new(0));
    *BUSY.write() = Some((what.into(), 0, ids.len()));
    join_all((0..crew + 1).map(|_| async {
        while at.get() < ids.len() && go() {
            f(ids[at.replace(at.get() + 1)]).await;
            done.set(done.get() + 1);
            *BUSY.write() = Some((what.into(), done.get(), ids.len()));
        }
    }))
    .await;
    done.get()
}
