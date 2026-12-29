//! Lọc tự động: AI chấm từng ảnh, rồi áp các tiêu chí. Đổi tiêu chí thì áp lại ngay, không phải chấm lại.
use crate::{crew, model::*};
use ces_core::{cull::{blinks, groups, Rules, Why}, moment::{self, bonus, foreign, KINDS, OTHER}};
use dioxus::{core::spawn_forever, prelude::*};
use std::sync::{atomic::{AtomicBool, Ordering::Relaxed}, Arc};

pub static RULES: GlobalSignal<Rules> = Signal::global(Rules::default);
/// Đang chấm: dùng để đổi nút thành Dừng.
pub static LOOKING: GlobalSignal<bool> = Signal::global(|| false);
static STOP: AtomicBool = AtomicBool::new(false);

const TIE: f32 = 0.85; // nét từ bấy nhiêu lần tấm nét nhất trở lên là nét ngang nhau, khi đó mới xét khoảnh khắc
const WINDOW: f64 = 5.0; // hai ảnh trùng chụp cách nhau tối đa bấy nhiêu giây

/// Tên ngắn của lý do, hiện trên ô ảnh.
pub fn short((why, text): &(Why, String)) -> &'static str {
    match why {
        Why::NoFace => "không mặt",
        Why::Cut => "bị cắt",
        Why::Face => "mặt mờ",
        Why::Subject => "mờ",
        Why::Eyes => "nhắm mắt",
        Why::Light if text.starts_with("cháy") => "cháy sáng",
        Why::Light => "quá tối",
        Why::Twin => "trùng",
        Why::Kind => "loại cảnh",
        Why::Extra => "ngoài số lấy",
    }
}

/// Tên tiêu chí, cho nút lọc trên lưới.
pub fn label(why: Why) -> &'static str {
    match why { Why::Light => "sáng, tối", w => short(&(w, String::new())) }
}

pub fn stop() {
    STOP.store(true, Relaxed);
}

fn waits(p: &Photo, moments: bool) -> bool {
    !p.unread && (p.report.is_none() || moments && p.moment.is_none())
}

/// Còn mấy ảnh AI chưa xem đủ những gì các tiêu chí đang bật cần.
pub fn left() -> usize {
    let moments = WANT.read().on;
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    let eyes = { let r = RULES.read(); r.blink && r.eyes.is_some() };
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    let team = crate::team::TEAM.read().on;
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    return PHOTOS.read().iter().filter(|p| waits(p, moments) || team && crate::team::waits(p) || eyes && p.report.is_some() && p.gaze.is_none()).count();
    #[cfg(any(target_os = "android", target_os = "ios"))]
    PHOTOS.read().iter().filter(|p| waits(p, moments)).count()
}

/// Chấm các ảnh chưa chấm rồi áp tiêu chí.
pub fn run() {
    let moments = WANT.peek().on;
    let ids: Vec<u32> = PHOTOS.read().iter().filter(|p| waits(p, moments)).map(|p| p.id).collect();
    if *LOOKING.peek() {
        return;
    }
    STOP.store(false, Relaxed);
    *LOOKING.write() = true;
    let soon = Arc::new(eyes_soon());
    spawn_forever(async move {
        // có ONNX Runtime thì mỗi nhân ôm một ảnh, nhanh hơn chia một ảnh cho mọi nhân
        let n = if desk() && ces_ai::crowd(true) { crew::cap(crew::cores().clamp(2, 8)) } else { crew::hands() };
        crew::each_by(n, &ids, "AI đang xem ảnh", || !STOP.load(Relaxed), |id| { let soon = soon.clone(); async move {
            let Some(p) = photo(id) else { return };
            let gaze = p.gaze.is_none() && soon.contains(&id);
            let (new, wants) = (p.report.is_none(), moments && p.moment.is_none());
            let got = crew::run(move || crew::look(&p, (new, wants, gaze))).await.and_then(Result::ok).unwrap_or_default();
            let (r, m) = (got.report.map(Arc::new), got.moment);
            let why = r.as_ref().and_then(|r| r.fails(&RULES.peek()));
            change(&[id], |p| {
                p.gaze = p.gaze.or(got.gaze);
                if new {
                    (p.report, p.unread, p.auto) = (r.clone(), r.is_none(), why.clone());
                }
                if wants {
                    p.moment = m.or(Some(moment::Moment { kind: OTHER, sure: 0.0, worth: KINDS[OTHER as usize].1 })); // không nhận được: coi như không rõ loại
                }
            });
        } })
        .await;
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        if crate::team::TEAM.peek().on {
            crate::team::run(|| !STOP.load(Relaxed)).await;
        }
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        see_eyes(n).await;
        ces_ai::crowd(false);
        judge();
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        crate::team::stack();
        *LOOKING.write() = false;
        let all = PHOTOS.read();
        let (seen, out) = (all.iter().filter(|p| p.report.is_some()).count(), all.iter().filter(|p| p.flag == Flag::None && p.auto.is_some()).count());
        drop(all);
        *NOTE.write() = format!("Đã lọc {seen} ảnh, loại {out}");
    });
}

/// Cờ của các ảnh trước lần Lọc lại gần nhất: (ảnh, cờ, đã lấy lại, cờ sau khi lọc lại), để trả lại được.
pub static BACK: GlobalSignal<Vec<(u32, Flag, bool, Flag)>> = Signal::global(Vec::new);

/// Lọc lại từ đầu theo tiêu chí đang đặt: ảnh lỡ lấy lại, lỡ bỏ Tag được xét lại như chưa ai đụng tới. Điểm AI đã chấm được dùng lại nên có
/// kết quả ngay. marks: xét lại cả ảnh đang Tag, đang bị loại bằng tay; không thì các ảnh đó giữ nguyên.
pub fn again(marks: bool) {
    if *LOOKING.peek() || BUSY.peek().is_some() {
        return;
    }
    let mut back = vec![];
    for p in PHOTOS.write().iter_mut() {
        let (flag, spare) = (p.flag, p.spare);
        if marks { p.flag = Flag::None }
        (p.spare, p.unread) = (false, false);
        if (flag, spare) != (p.flag, p.spare) { back.push((p.id, flag, spare, p.flag)) }
    }
    *BACK.write() = back;
    run();
}

/// Trả cờ về như trước khi Lọc lại. Ảnh đã được đánh dấu thêm từ lúc đó thì để yên.
pub fn put_back() {
    let back = std::mem::take(&mut *BACK.write());
    let n = back.len();
    for (id, flag, spare, now) in back {
        change(&[id], |p| if p.flag == now && !p.spare { (p.flag, p.spare) = (flag, spare) });
    }
    judge();
    *NOTE.write() = format!("Đã trả lại đánh dấu của {n} ảnh");
}

/// Các ảnh nên xem mắt ngay trong lượt chấm, khi file đang mở sẵn: mọi ảnh nếu loại theo ngưỡng mắt; nếu chỉ gom ảnh trùng thì những tấm bấm liền nhau,
/// vì chúng gần như chắc chắn vào chung một nhóm. Tấm nào đoán sót thì see_eyes xem sau.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn eyes_soon() -> std::collections::BTreeSet<u32> {
    let (r, all) = (RULES.peek(), PHOTOS.peek());
    if !r.blink { return Default::default() }
    if r.eyes.is_some() { return all.iter().map(|p| p.id).collect() }
    if !r.best { return Default::default() }
    let mut v: Vec<&Photo> = all.iter().filter(|p| p.when > 0.0 && p.flag != Flag::Reject).collect();
    v.sort_by(|a, b| a.info.camera.cmp(&b.info.camera).then(a.when.total_cmp(&b.when)));
    v.windows(2).filter(|w| w[0].info.camera == w[1].info.camera && w[1].when - w[0].when <= WINDOW).flat_map(|w| [w[0].id, w[1].id]).collect()
}
#[cfg(any(target_os = "android", target_os = "ios"))]
fn eyes_soon() -> std::collections::BTreeSet<u32> {
    Default::default()
}

/// Đo mắt tốn hơn cả phần còn lại nên chỉ đo khi dùng tới: mọi ảnh nếu loại theo ngưỡng mắt, không thì chỉ ảnh nằm trong một nhóm (trùng, cùng cầu thủ).
#[cfg(not(any(target_os = "android", target_os = "ios")))]
async fn see_eyes(n: usize) {
    let r = RULES.peek().clone();
    if !r.blink { return }
    let ids: Vec<u32> = {
        let all = PHOTOS.peek();
        let mut some = vec![r.eyes.is_some(); all.len()];
        if r.best { alike(&all).into_iter().flatten().for_each(|i| some[i] = true) }
        if crate::team::TEAM.peek().on { let who = crate::team::WHO.peek(); all.iter().zip(&mut some).for_each(|(p, s)| *s |= who.get(&p.id).is_some_and(|w| w.is_some())) }
        all.iter().zip(some).filter(|(p, s)| *s && p.gaze.is_none() && p.report.is_some()).map(|(p, _)| p.id).collect()
    };
    if ids.is_empty() { return }
    crew::each_by(n, &ids, "AI đang xem mắt", || !STOP.load(Relaxed), |id| async move {
        let Some(p) = photo(id) else { return };
        let g = crew::run(move || crew::look(&p, (false, false, true))).await.and_then(Result::ok).and_then(|l| l.gaze).unwrap_or_default();
        change(&[id], |p| p.gaze = Some(g));
    }).await;
}

/// Áp tiêu chí hiện tại cho mọi ảnh đã chấm. Ảnh người dùng đã Tag, đã loại hoặc đã lấy lại thì giữ nguyên ý họ.
pub fn judge() {
    let rules = RULES.peek().clone();
    let mut all = PHOTOS.write();
    for p in all.iter_mut() {
        p.auto = p.report.as_ref().filter(|_| !p.spare).and_then(|r| r.fails(&rules).or_else(|| p.gaze?.fails(&rules)));
    }
    let want = WANT.peek().clone();
    let plain = want.on && foreign(all.iter().filter_map(|p| p.moment));
    if *PLAIN.peek() != plain {
        *PLAIN.write() = plain;
    }
    if want.on && !plain {
        for p in all.iter_mut().filter(|p| p.auto.is_none() && !p.spare && p.report.is_some()) {
            p.auto = p.moment.filter(|m| want.skip.get(m.kind as usize) == Some(&true)).map(|m| (Why::Kind, format!("không lấy loại “{}”", m.name().to_lowercase())));
        }
    }
    let plus = |p: &Photo| if want.on { bonus(p.moment.filter(|_| !plain)) } else { 0.0 };
    if rules.best {
        twins(&mut all, &plus, want.on);
    }
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    if crate::team::TEAM.peek().on && !crate::team::WHO.peek().is_empty() {
        return crate::team::share(&mut all, &plus, rules.whole);
    }
    if want.on && want.most > 0 {
        few(&mut all, &plus, want.most);
    }
}

/// Chỉ giữ `most` ảnh, đủ các loại khoảnh khắc. Ảnh người dùng đã Tag hoặc đã lấy lại luôn được giữ, tính vào số đó.
fn few(all: &mut [Photo], plus: &dyn Fn(&Photo) -> f32, most: usize) {
    let kind = |p: &Photo| p.moment.map_or(OTHER, |m| m.kind);
    let mut have = [0; 9];
    let held = |p: &Photo| p.flag == Flag::Tag || p.flag == Flag::None && p.spare;
    all.iter().filter(|p| held(p)).for_each(|p| have[kind(p) as usize] += 1);
    let open: Vec<usize> = (0..all.len()).filter(|i| all[*i].flag == Flag::None && !all[*i].spare && all[*i].auto.is_none() && all[*i].report.is_some()).collect();
    let shots: Vec<_> = open.iter().map(|i| moment::Pick { kind: kind(&all[*i]), score: all[*i].report.as_ref().unwrap().score() + plus(&all[*i]), when: all[*i].when }).collect();
    let mut out = vec![true; open.len()];
    moment::pick(&shots, most.saturating_sub(have.iter().sum()), have).into_iter().for_each(|k| out[k] = false);
    for (i, _) in open.iter().zip(out).filter(|t| t.1) {
        all[*i].auto = Some((Why::Extra, format!("ngoài {most} ảnh muốn lấy")));
    }
}

/// Các nhóm ảnh trùng nhau, trong những ảnh AI đã xem.
fn alike(all: &[Photo]) -> Vec<Vec<usize>> {
    let live: Vec<usize> = (0..all.len()).filter(|i| all[*i].report.is_some() && all[*i].when > 0.0 && all[*i].flag != Flag::Reject).collect();
    let teams = groups(&live.iter().map(|i| (all[*i].when, all[*i].info.camera.as_str(), &all[*i].report.as_ref().unwrap().sign)).collect::<Vec<_>>(), WINDOW);
    teams.into_iter().filter(|t| t.len() > 1).map(|t| t.into_iter().map(|k| live[k]).collect()).collect()
}

/// Tấm đẹp nhất trong một nhóm ảnh AI đã xem.
fn finest(all: &[Photo], team: &[usize], plus: &dyn Fn(&Photo) -> f32, tie: bool) -> Option<usize> {
    let sharp = |i: usize| all[i].report.as_ref().map_or(0.0, |r| r.sharp());
    let top = team.iter().map(|i| sharp(*i)).fold(0.0, f32::max);
    let shut = blinks(&{ let r = RULES.peek(); team.iter().map(|i| all[*i].gaze.and_then(|g| g.value(&r))).collect::<Vec<_>>() });
    let tie = tie || shut.contains(&true);
    // người dùng đã Tag tấm nào thì tấm đó được giữ; nét ngang nhau thì tấm chớp mắt xếp sau
    let rank = |i: usize| (all[i].flag == Flag::Tag, !tie || sharp(i) >= TIE * top || top - sharp(i) <= 4.0, !team.iter().zip(&shut).any(|(t, s)| *t == i && *s), all[i].report.as_ref().map_or(0.0, |r| r.score()) + plus(&all[i]));
    team.iter().copied().max_by(|a, b| rank(*a).partial_cmp(&rank(*b)).unwrap())
}

/// Gom các ảnh trùng thành stack, tấm đẹp nhất đứng đầu. Ảnh đang nằm trong một stack thì để yên. -> số stack mới.
pub fn pile_twins() -> usize {
    let mut all = PHOTOS.write();
    let mut n = all.iter().map(|p| p.pile).filter(|n| *n < TEAMS).max().unwrap_or(0);
    let first = n;
    for team in alike(&all) {
        let team: Vec<usize> = team.into_iter().filter(|i| all[*i].pile == 0).collect();
        let Some(best) = finest(&all, &team, &|p| bonus(p.moment), true).filter(|_| team.len() > 1) else { continue };
        n += 1;
        team.iter().for_each(|i| (all[*i].pile, all[*i].head) = (n, *i == best));
    }
    (n - first) as usize
}

/// Ảnh trùng: mỗi nhóm giữ tấm đẹp nhất. Đang ưu tiên khoảnh khắc thì trong các tấm nét ngang nhau, tấm có khoảnh khắc đẹp hơn được giữ.
fn twins(all: &mut [Photo], plus: &dyn Fn(&Photo) -> f32, tie: bool) {
    for team in alike(all) {
        let fit: Vec<usize> = team.into_iter().filter(|i| all[*i].auto.is_none()).collect();
        let Some(best) = finest(all, &fit, plus, tie) else { continue };
        let name = all[best].name.clone();
        for i in fit.into_iter().filter(|i| *i != best) {
            let p = &mut all[i];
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

/// Đổi cách lọc theo khoảnh khắc.
pub fn want(f: impl FnOnce(&mut Want)) {
    f(&mut WANT.write());
    judge();
}
