//! Lọc tự động: AI chấm từng ảnh ở luồng phụ, rồi áp các tiêu chí ở cột trái. Đổi tiêu chí thì áp lại ngay, không phải chấm lại.
use crate::model::*;
use ces_core::cull::{groups, Report, Rules, Why};
use dioxus::{core::spawn_forever, prelude::*};
use futures_util::future::join_all;
use std::{cell::Cell, rc::Rc};
use wasm_bindgen::prelude::*;
use web_sys::Blob;

pub static RULES: GlobalSignal<Rules> = Signal::global(Rules::default);
/// Đang chấm: dùng để đổi nút thành Dừng.
pub static LOOKING: GlobalSignal<bool> = Signal::global(|| false);
thread_local!(static STOP: Cell<bool> = const { Cell::new(false) });

const WINDOW: f64 = 5.0; // hai ảnh trùng chụp cách nhau tối đa bấy nhiêu giây

#[wasm_bindgen(module = "/src/pool.js")]
extern "C" {
    #[wasm_bindgen(catch)]
    async fn hire(tell: &Closure<dyn Fn(f64)>) -> Result<JsValue, JsValue>;
    #[wasm_bindgen(catch)]
    async fn look(blob: &Blob, turn: u16) -> Result<JsValue, JsValue>;
}

/// Tên ngắn của lý do, hiện trên ô ảnh.
pub fn short((why, text): &(Why, String)) -> &'static str {
    match why {
        Why::NoFace => "không mặt",
        Why::Cut => "bị cắt",
        Why::Face => "mặt mờ",
        Why::Subject => "mờ",
        Why::Light if text.starts_with("cháy") => "cháy sáng",
        Why::Light => "quá tối",
        Why::Twin => "trùng",
    }
}

pub fn waiting() -> Vec<u32> {
    PHOTOS.read().iter().filter(|p| p.report.is_none() && !p.unread).map(|p| p.id).collect()
}

pub fn stop() {
    STOP.with(|s| s.set(true));
}

/// Chấm các ảnh chưa chấm rồi áp tiêu chí.
pub fn run() {
    let ids = waiting();
    if *LOOKING.peek() || ids.is_empty() {
        return judge();
    }
    STOP.with(|s| s.set(false));
    *LOOKING.write() = true;
    spawn_forever(async move {
        let rt = dioxus::core::Runtime::current();
        let scope = dioxus::core::current_scope_id();
        let tell = Closure::<dyn Fn(f64)>::new(move |part: f64| rt.in_scope(scope, || *BUSY.write() = Some(("Đang tải AI, chỉ lần đầu (%)".into(), (part * 100.0) as usize, 100))));
        let note = match hire(&tell).await {
            Err(e) => format!("Không chạy được AI trên trình duyệt này: {}", words(&e)),
            Ok(n) => {
                let crew = n.as_f64().unwrap_or(1.0) as usize;
                let (at, all, bad) = (Cell::new(0), ids.len(), Cell::new(0));
                *BUSY.write() = Some(("AI đang xem ảnh".into(), 0, all));
                let done = Cell::new(0);
                join_all((0..crew + 1).map(|_| async {
                    while at.get() < all && !STOP.with(|s| s.get()) {
                        let id = ids[at.replace(at.get() + 1)];
                        let Some(p) = photo(id) else { continue };
                        let got = look(&p.file, p.turn).await.ok().and_then(|v| Report::unpack(&js_sys::Float32Array::from(v).to_vec()));
                        bad.set(bad.get() + got.is_none() as usize);
                        done.set(done.get() + 1);
                        *BUSY.write() = Some(("AI đang xem ảnh".into(), done.get(), all));
                        let r = got.map(Rc::new);
                        let why = r.as_ref().and_then(|r| r.fails(&RULES.peek()));
                        change(&[id], |p| (p.report, p.unread, p.auto) = (r.clone(), r.is_none(), why.clone()));
                    }
                }))
                .await;
                judge();
                let out = PHOTOS.read().iter().filter(|p| p.flag == Flag::None && p.auto.is_some()).count();
                format!("Đã lọc {} ảnh, loại {out}{}", done.get() - bad.get(), if bad.get() > 0 { format!(", {} ảnh không xem được", bad.get()) } else { String::new() })
            }
        };
        *BUSY.write() = None;
        *LOOKING.write() = false;
        *NOTE.write() = note;
    });
}

fn words(e: &JsValue) -> String {
    e.dyn_ref::<js_sys::Error>().map(|e| String::from(e.message())).unwrap_or_else(|| "không rõ lý do".into())
}

/// Áp tiêu chí hiện tại cho mọi ảnh đã chấm. Ảnh người dùng đã Tag, đã loại hoặc đã lấy lại thì giữ nguyên ý họ.
pub fn judge() {
    let rules = RULES.peek().clone();
    let mut all = PHOTOS.write();
    for p in all.iter_mut() {
        p.auto = p.report.as_ref().filter(|_| !p.spare).and_then(|r| r.fails(&rules));
    }
    if !rules.best {
        return;
    }
    let live: Vec<usize> = (0..all.len()).filter(|i| all[*i].report.is_some() && all[*i].when > 0.0 && all[*i].flag != Flag::Reject).collect();
    let reports: Vec<Rc<Report>> = live.iter().map(|i| all[*i].report.clone().unwrap()).collect();
    let teams = groups(&live.iter().zip(&reports).map(|(i, r)| (all[*i].when, all[*i].info.camera.as_str(), &r.sign)).collect::<Vec<_>>(), WINDOW);
    for team in teams.into_iter().filter(|t| t.len() > 1) {
        let fit: Vec<usize> = team.into_iter().filter(|k| all[live[*k]].auto.is_none()).collect();
        // người dùng đã Tag tấm nào thì tấm đó được giữ
        let Some(best) = fit.iter().copied().max_by(|a, b| (all[live[*a]].flag == Flag::Tag, reports[*a].score()).partial_cmp(&(all[live[*b]].flag == Flag::Tag, reports[*b].score())).unwrap()) else { continue };
        let name = all[live[best]].name.clone();
        for k in fit.into_iter().filter(|k| *k != best) {
            let p = &mut all[live[k]];
            if p.flag == Flag::None && !p.spare {
                p.auto = Some((Why::Twin, format!("trùng với {name}, tấm đó đẹp hơn")));
            }
        }
    }
}

/// Đổi một tiêu chí.
pub fn rule(f: impl FnOnce(&mut Rules)) {
    f(&mut RULES.write());
    judge();
}
