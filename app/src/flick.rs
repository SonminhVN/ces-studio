//! Smart Deflicker trong app: gom ảnh thành loạt chụp, dò ở nền, nhớ kết quả của từng ảnh trong kho. Thiết lập của ảnh chỉ giữ mức khử và mức
//! đều sáng, nên chép sang ảnh khác thì ảnh đó dùng số đo của chính nó. Cách tính nằm ở ces_core::flicker.
use crate::{acts, crew, model::*, settings::SETTINGS, shelf, stage};
use ces_core::{flicker::{self, Found, Sense, MOST, SIDE}, more::Dial, photo::Edit, plane::Plane};
use dioxus::{core::spawn_forever, prelude::*};
use std::{collections::{BTreeSet, HashMap, HashSet}, fs, sync::{Arc, Mutex}};

pub const NAME: &str = "Smart Deflicker";
pub const EVEN: f32 = 60.0; // mức Đều sáng khi bật bằng một nút
const FILE: &str = "_v1f.bin";
const GAP: f64 = 1.5; // hai ảnh cách nhau không quá chừng này giây thì cùng loạt

/// near: loạt có mấy ảnh lúc dò; ảnh mới về thêm thì dò lại.
pub struct Rec {
    near: u32,
    pub got: Found,
}

/// Các ảnh đang được dò.
static AT: GlobalSignal<HashSet<u32>> = Signal::global(HashSet::new);
static KEPT: Mutex<Vec<(u32, Arc<Rec>)>> = Mutex::new(Vec::new());
/// Các ảnh dò thường đã thấy nháy.
static BAD: Mutex<BTreeSet<u32>> = Mutex::new(BTreeSet::new());

pub fn record(id: u32) -> Option<Arc<Rec>> {
    if let Some(r) = KEPT.lock().unwrap().iter().find(|r| r.0 == id) {
        return Some(r.1.clone());
    }
    let d = fs::read(shelf::file(id, FILE)).ok()?;
    let r = Arc::new(Rec { near: u32::from_le_bytes(d.get(..4)?.try_into().ok()?), got: Found::read(&d[4..])? });
    keep(id, r.clone());
    Some(r)
}

fn keep(id: u32, r: Arc<Rec>) {
    { let mut bad = BAD.lock().unwrap(); if r.got.fix.is_some() && !r.got.deep { bad.insert(id); } else { bad.remove(&id); } }
    let mut all = KEPT.lock().unwrap();
    all.retain(|r| r.0 != id);
    if all.len() >= 400 { all.remove(0); }
    all.push((id, r));
}

// ------------------------------------------------------------ dùng khi dựng ảnh
fn acts_on(id: u32, e: &Edit) -> Option<Option<Arc<Rec>>> {
    let r = if e[Dial::Flick] > 0.0 { record(id).filter(|r| r.got.fix.is_some()) } else { None };
    (r.is_some() || e[Dial::Even] > 0.0).then_some(r)
}

/// Những con số làm đổi kết quả; None: không phải làm gì.
pub fn mark(id: u32, e: &Edit) -> Option<[f32; 3]> {
    acts_on(id, e).map(|r| [e[Dial::Flick], e[Dial::Even], r.map_or(0.0, |r| r.near as f32 + r.got.ev + r.got.band + if r.got.deep { 0.5 } else { 0.0 })])
}

pub fn apply(p: &mut Plane, id: u32, e: &Edit) {
    if let Some(r) = acts_on(id, e) {
        flicker::apply(p, r.as_ref().and_then(|r| r.got.fix.as_ref()), e[Dial::Flick], e[Dial::Even]);
    }
}

// ------------------------------------------------------------ loạt chụp
/// Loạt của từng ảnh, theo giờ chụp của từng máy.
fn clusters(all: &[Photo]) -> HashMap<u32, Arc<Vec<Photo>>> {
    let mut order: Vec<&Photo> = all.iter().filter(|p| p.when > 0.0).collect();
    order.sort_by(|a, b| a.info.camera.cmp(&b.info.camera).then(a.when.total_cmp(&b.when)));
    let mut groups: Vec<Vec<Photo>> = vec![];
    for p in order {
        match groups.last_mut() {
            Some(g) if g[0].info.camera == p.info.camera && p.when - g[g.len() - 1].when <= GAP => g.push(p.clone()),
            _ => groups.push(vec![p.clone()]),
        }
    }
    groups.extend(all.iter().filter(|p| p.when <= 0.0).map(|p| vec![p.clone()]));
    groups.into_iter().map(Arc::new).flat_map(|g| g.iter().map(|p| (p.id, g.clone())).collect::<Vec<_>>()).collect()
}

/// (khẩu độ, tốc độ, ISO) của một ảnh.
fn exposure(p: &Photo) -> Option<(f64, f64, f64)> {
    let num = |s: &str| s.chars().filter(|c| c.is_ascii_digit() || *c == '.' || *c == '/').collect::<String>();
    let t = num(&p.info.shutter);
    let t = match t.split_once('/') { Some((a, b)) => a.parse::<f64>().ok()? / b.parse::<f64>().ok()?, None => t.parse().ok()? };
    let (f, iso) = (num(&p.info.aperture).trim_start_matches('/').parse().ok()?, num(&p.info.iso).parse().ok()?);
    (f > 0.0 && t > 0.0 && iso > 0.0).then_some((f, t, iso))
}

/// Hai ảnh liền nhau cùng thiết lập phơi sáng: không phải bracket, không phải một tấm có flash một tấm không.
fn alike(a: &Photo, b: &Photo) -> bool {
    let ev = |p: &Photo| exposure(p).map(|(f, t, iso)| (t * iso / (f * f)).log2());
    a.info.flash == b.info.flash && match (ev(a), ev(b)) { (Some(a), Some(b)) => (a - b).abs() < 0.5, _ => true }
}

/// Chia một loạt thành các lượt dò.
fn turns(g: &[Photo]) -> Vec<Vec<Photo>> {
    let mut out: Vec<Vec<Photo>> = vec![];
    for p in g {
        match out.last_mut() { Some(o) if o.len() < MOST && alike(&o[o.len() - 1], p) => o.push(p.clone()), _ => out.push(vec![p.clone()]) }
    }
    out
}

fn enough(id: u32, near: usize, deep: bool) -> bool {
    record(id).is_some_and(|r| r.near == near as u32 && (r.got.fix.is_some() || r.got.deep || !deep))
}

/// Dò các ảnh này, cả loạt của chúng cùng lúc. show: hiện thanh tiến trình.
async fn detect(ids: &[u32], deep: bool, show: bool) {
    let jobs: Vec<(Vec<Photo>, usize)> = {
        let all = clusters(&PHOTOS.peek());
        let (mut seen, mut jobs) = (HashSet::new(), vec![]);
        let busy = AT.peek();
        for id in ids {
            let Some(g) = all.get(id) else { continue };
            if busy.contains(id) || enough(*id, g.len(), deep) || !seen.insert(g[0].id) { continue }
            jobs.extend(turns(g).into_iter().filter(|t| t.iter().any(|p| ids.contains(&p.id) && !enough(p.id, g.len(), deep))).map(|t| (t, g.len())));
        }
        jobs
    };
    if jobs.is_empty() { return }
    AT.write().extend(jobs.iter().flat_map(|j| j.0.iter().map(|p| p.id)));
    let n: usize = jobs.iter().map(|j| j.0.len()).sum();
    if show { *BUSY.write() = Some((format!("Dò nháy đèn ({n} ảnh)"), 0, n)) }
    for (t, near) in jobs {
        let list: Vec<u32> = t.iter().map(|p| p.id).collect();
        crew::run(move || {
            let sun = !deep && t.iter().all(|p| exposure(p).is_some_and(|(f, s, iso)| flicker::daylight(f, s, iso))); // chụp ngoài nắng: khỏi dò
            let found: Vec<(u32, Found)> = if sun {
                t.iter().map(|p| (p.id, Found { n: t.len(), ..Default::default() })).collect()
            } else {
                let (ids, shots): (Vec<u32>, Vec<_>) = t.iter().filter_map(|p| Some((p.id, flicker::measure(&crew::open(p, SIDE).ok()?.small(SIDE))?))).unzip();
                ids.into_iter().zip(flicker::analyse(&shots, if deep { Sense::High } else { Sense::Medium })).collect()
            };
            for (id, got) in found {
                let d: Vec<u8> = (near as u32).to_le_bytes().into_iter().chain(got.bytes()).collect();
                let _ = shelf::put(id, FILE, &d);
                keep(id, Arc::new(Rec { near: near as u32, got }));
            }
        }).await;
        AT.write().retain(|i| !list.contains(i));
        if show { if let Some(b) = BUSY.write().as_mut() { b.1 += list.len() } }
        let live: Vec<u32> = PHOTOS.peek().iter().filter(|p| list.contains(&p.id) && p.edit.live()[Dial::Flick] > 0.0).map(|p| p.id).collect();
        crew::refresh(live).await;
        stage::again();
    }
    if show { *BUSY.write() = None }
}

/// Các ảnh đã bật khử nháy mà chưa có số đo: đo cho đủ. Gọi trước khi xuất.
pub async fn fill(ids: &[u32]) {
    let v: Vec<u32> = PHOTOS.peek().iter().filter(|p| ids.contains(&p.id) && p.edit.live()[Dial::Flick] > 0.0).map(|p| p.id).collect();
    detect(&v, false, false).await;
}

/// Chạy ở nền: ảnh vừa bật khử nháy (kéo thanh, dán, preset, ảnh mới về), và ảnh đang mở ở Develop.
pub fn start() {
    if !AT.peek().is_empty() { return }
    spawn_forever(async {
        let mut ids: Vec<u32> = PHOTOS.peek().iter().filter(|p| p.edit.live()[Dial::Flick] > 0.0).map(|p| p.id).collect();
        if *PAGE.peek() == Page::Develop && !SETTINGS.peek().no_flick { ids.extend(*NOW.peek()) }
        detect(&ids, false, false).await;
    });
}

/// Kéo thanh Khử nháy: ảnh chưa thấy nháy thì dò lại kỹ hơn.
pub fn deeper(ids: Vec<u32>) {
    spawn_forever(async move { detect(&ids, true, ids.len() > 1).await });
}

/// Ảnh thấy nháy rõ mà chưa khử.
pub fn flagged(p: &Photo) -> bool {
    p.edit[Dial::Flick] <= 0.0 && BAD.lock().unwrap().contains(&p.id)
}

/// Dò rồi chỉ bật cho những ảnh thật sự có nháy. -> (số ảnh vừa khử, đã khử từ trước)
pub async fn remove(ids: &[u32], show: bool) -> (usize, usize) {
    detect(ids, false, show).await;
    let on = |p: &Photo| p.edit[Dial::Flick] > 0.0;
    let had = PHOTOS.peek().iter().filter(|p| ids.contains(&p.id) && on(p)).count();
    let hit: Vec<u32> = PHOTOS.peek().iter().filter(|p| ids.contains(&p.id) && !on(p) && record(p.id).is_some_and(|r| r.got.fix.is_some())).map(|p| p.id).collect();
    if !hit.is_empty() {
        acts::apply(hit.clone(), NAME, |old| { let mut e = old.clone(); e[Dial::Flick] = 100.0; e });
    }
    (hit.len(), had)
}

/// Lệnh trong menu: khử các ảnh này, báo kết quả.
pub fn remove_all(ids: Vec<u32>) {
    if ids.is_empty() || BUSY.peek().is_some() { return }
    spawn_forever(async move {
        let (new, had) = remove(&ids, true).await;
        let rest = ids.len() - new - had;
        *NOTE.write() = format!("{NAME}: đã khử {new} ảnh{}{}", if rest > 0 { format!(", {rest} ảnh không thấy nháy") } else { String::new() }, if had > 0 { format!(", {had} ảnh đã khử từ trước") } else { String::new() });
    });
}

/// Dò mọi ảnh trong thư mục.
pub fn scan() {
    if BUSY.peek().is_some() { return }
    spawn_forever(async {
        let ids: Vec<u32> = PHOTOS.peek().iter().map(|p| p.id).collect();
        detect(&ids, false, true).await;
        let n = PHOTOS.peek().iter().filter(|p| flagged(p)).count();
        *NOTE.write() = if n > 0 { format!("{NAME}: {n} ảnh bị nháy, bấm ▾ để khử hết") } else { format!("{NAME}: không ảnh nào bị nháy") };
    });
}

/// Các ảnh cùng loạt với ảnh đang xem.
pub fn burst() -> Vec<u32> {
    let Some(p) = current() else { return vec![] };
    let mut near: Vec<(f64, u32)> = PHOTOS.read().iter().filter(|q| q.info.camera == p.info.camera && q.when > 0.0 && (q.when - p.when).abs() < 120.0).map(|q| (q.when, q.id)).collect();
    near.sort_by(|a, b| a.0.total_cmp(&b.0));
    let Some(at) = near.iter().position(|q| q.1 == p.id) else { return vec![p.id] };
    let from = (1..=at).rev().find(|i| near[*i].0 - near[i - 1].0 > GAP).unwrap_or(0);
    let to = (at + 1..near.len()).find(|i| near[*i].0 - near[i - 1].0 > GAP).unwrap_or(near.len());
    near[from..to].iter().map(|q| q.1).collect()
}

/// Câu báo dưới ô Smart Deflicker.
pub fn describe(p: &Photo) -> String {
    if AT.read().contains(&p.id) { return "Đang dò nháy đèn...".into() }
    let e = p.edit.live();
    let Some(r) = record(p.id) else { return if e[Dial::Flick] > 0.0 { "Chờ dò nháy đèn...".into() } else { String::new() } };
    let more = if r.got.fix.is_none() {
        if e[Dial::Even] > 0.0 { " Chỉ cân sáng đều.".into() } else if e[Dial::Flick] > 0.0 { " Bỏ qua ảnh này.".into() } else { String::new() }
    } else if r.got.n > 1 { format!(" So với {} ảnh cùng loạt.", r.got.n - 1) } else { String::new() };
    format!("{}{}.{more}", if r.got.fix.is_some() && e[Dial::Flick] > 0.0 { "✓ Đã khử. " } else { "" }, r.got.say())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_burst_is_cut_where_the_exposure_changes() {
        let p = |id: u32, when: f64, shutter: &str| Photo { id, when, info: Info { camera: "A7".into(), shutter: shutter.into(), aperture: "f/2.8".into(), iso: "ISO 1600".into(), ..Default::default() }, ..Default::default() };
        let mut all = vec![p(1, 10.0, "1/500 s"), p(2, 10.4, "1/500 s"), p(3, 10.8, "1/125 s"), p(4, 20.0, "1/500 s"), p(5, 0.0, "")];
        let c = clusters(&all);
        assert_eq!((c[&1].len(), c[&3].len(), c[&4].len(), c[&5].len()), (3, 3, 1, 1));
        let t = turns(&c[&1]);
        assert_eq!(t.iter().map(|t| t.len()).collect::<Vec<_>>(), [2, 1]);
        assert_eq!(exposure(&all[2]), Some((2.8, 1.0 / 125.0, 1600.0)));
        all[1].info.flash = true;
        assert!(!alike(&all[0], &all[1]) && exposure(&all[4]).is_none());
    }
}
