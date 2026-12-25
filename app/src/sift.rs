//! Lọc tự động: AI chấm từng ảnh, rồi áp các tiêu chí. Đổi tiêu chí thì áp lại ngay, không phải chấm lại.
use crate::{crew, model::*};
use ces_core::cull::{groups, Report, Rules, Why};
use dioxus::{core::spawn_forever, prelude::*};
use std::sync::{atomic::{AtomicBool, Ordering::Relaxed}, Arc};

pub static RULES: GlobalSignal<Rules> = Signal::global(Rules::default);
/// Đang chấm: dùng để đổi nút thành Dừng.
pub static LOOKING: GlobalSignal<bool> = Signal::global(|| false);
static STOP: AtomicBool = AtomicBool::new(false);

const WINDOW: f64 = 5.0; // hai ảnh trùng chụp cách nhau tối đa bấy nhiêu giây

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

/// Tên tiêu chí, cho nút lọc trên lưới.
pub fn label(why: Why) -> &'static str {
    match why { Why::Light => "sáng, tối", w => short(&(w, String::new())) }
}

pub fn stop() {
    STOP.store(true, Relaxed);
}

/// Chấm các ảnh chưa chấm rồi áp tiêu chí.
pub fn run() {
    let ids: Vec<u32> = PHOTOS.read().iter().filter(|p| p.report.is_none() && !p.unread).map(|p| p.id).collect();
    if *LOOKING.peek() {
        return;
    }
    STOP.store(false, Relaxed);
    *LOOKING.write() = true;
    spawn_forever(async move {
        crew::each(&ids, "AI đang xem ảnh", || !STOP.load(Relaxed), |id| async move {
            let Some(p) = photo(id) else { return };
            let r = crew::run(move || crew::look(&p)).await.and_then(Result::ok).map(Arc::new);
            let why = r.as_ref().and_then(|r| r.fails(&RULES.peek()));
            change(&[id], |p| (p.report, p.unread, p.auto) = (r.clone(), r.is_none(), why.clone()));
        })
        .await;
        judge();
        *LOOKING.write() = false;
        let all = PHOTOS.read();
        let (seen, out) = (all.iter().filter(|p| p.report.is_some()).count(), all.iter().filter(|p| p.flag == Flag::None && p.auto.is_some()).count());
        drop(all);
        *NOTE.write() = format!("Đã lọc {seen} ảnh, loại {out}");
    });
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
    let reports: Vec<Arc<Report>> = live.iter().map(|i| all[*i].report.clone().unwrap()).collect();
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
