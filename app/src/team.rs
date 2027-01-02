//! Nhận dạng cầu thủ ở Culling: AI tả từng người trong ảnh (mỗi ảnh một lần, kết quả cất trong kho), gom ảnh của mỗi người thành một stack, và chọn
//! ra số ảnh muốn lấy, chia đều cho mọi người. Chạy trên máy, không gắn tên ai. Cách gom nằm ở ces_core::squad.
use crate::{crew, model::{TEAMS as BASE, *}, shelf, sift};
use ces_core::{cull::{blinks, Why}, squad::{self, Shot, TIGHT}};
use dioxus::{core::spawn_forever, prelude::*};
use std::{collections::{BTreeMap, HashMap}, fs};

const FILE: &str = "_v1p.bin";
const APART: f64 = 4.0; // đặt Mỗi người vài tấm thì các tấm đó nên khác nhau: chụp cách nhau dưới bấy nhiêu giây coi như một pha
const TIE: f32 = 0.85;

#[derive(Clone, PartialEq, serde::Serialize, serde::Deserialize)]
#[serde(default)]
pub struct Team {
    pub on: bool,
    pub most: usize, // chỉ lấy mấy ảnh, 0: lấy hết
    pub each: usize, // mỗi người nhiều nhất mấy ảnh, 0: không giới hạn
    pub tight: usize,
}

impl Default for Team {
    fn default() -> Self {
        Team { on: false, most: 0, each: 0, tight: 1 }
    }
}

pub static TEAM: GlobalSignal<Team> = Signal::global(Team::default);
/// Cầu thủ thứ mấy của từng ảnh, ở lần gom gần nhất. None: ảnh không có ai đủ lớn hay trọn trong khung.
pub static WHO: GlobalSignal<HashMap<u32, Option<usize>>> = Signal::global(HashMap::new);

/// Ảnh còn chờ quét.
pub fn waits(p: &Photo) -> bool {
    p.report.is_some() && p.flag == Flag::None && !WHO.read().contains_key(&p.id)
}

/// Quét các ảnh chưa quét rồi gom. go: trả false thì dừng. Gọi sau khi AI đã chấm ảnh.
pub async fn run(go: impl Fn() -> bool) {
    let todo: Vec<u32> = PHOTOS.peek().iter().filter(|p| p.report.is_some() && p.flag == Flag::None && !shelf::file(p.id, FILE).exists()).map(|p| p.id).collect();
    if !todo.is_empty() {
        crew::each_by(crew::hands(), &todo, "Nhận dạng cầu thủ", &go, |id| async move {
            let Some(p) = photo(id) else { return };
            crew::run(move || {
                let boxes: Vec<_> = p.report.as_ref().map_or(vec![], |r| r.people.iter().filter(|q| q.sure >= 0.4).map(|q| q.at).collect());
                let got = if boxes.is_empty() { Ok(vec![]) } else { crew::players(&p, &boxes) };
                if let Ok(v) = got { let _ = shelf::put(p.id, FILE, &squad::pack(&v)); }
            }).await;
        }).await;
    }
    if go() { group().await }
}

/// Gom lại từ những gì đã quét: nhanh, dùng cả khi đổi mức tách.
async fn group() {
    let list: Vec<(u32, f64, String, bool)> = PHOTOS.peek().iter().filter(|p| p.report.is_some() && p.flag == Flag::None).map(|p| (p.id, p.when, p.info.camera.clone(), p.report.as_ref().is_some_and(|r| r.whole == Some(true)))).collect();
    let (join, whole) = (TIGHT[TEAM.peek().tight.min(2)].1, sift::RULES.peek().whole);
    let got = crew::run(move || {
        let (list, seen): (Vec<_>, Vec<_>) = list.into_iter().filter_map(|l| { let v = squad::unpack(&fs::read(shelf::file(l.0, FILE)).ok()?)?; Some((l, v)) }).unzip();
        let shots: Vec<Shot> = list.iter().zip(&seen).map(|((_, when, camera, fine), people)| Shot { when: *when, camera, fine: *fine, people }).collect();
        let usual = squad::Usual::read(include_bytes!("../../ai/models/players.bin")).expect("số đo sẵn");
        list.iter().map(|l| l.0).zip(squad::gather(&shots, join, whole, &usual)).collect::<HashMap<_, _>>()
    }).await;
    // gom chưa xong mà người dùng đã mở thư mục khác: bỏ
    if let Some(got) = got.filter(|g| PHOTOS.peek().iter().any(|p| g.contains_key(&p.id))) { *WHO.write() = got }
}

/// Đổi thiết lập của phần này. Đổi mức tách thì gom lại.
pub fn set(f: impl FnOnce(&mut Team)) {
    let was = TEAM.peek().clone();
    f(&mut TEAM.write());
    let now = TEAM.peek().clone();
    if now.on && now.tight != was.tight && !WHO.peek().is_empty() { return regroup() }
    sift::judge();
    stack();
}

/// Gom lại: vừa đổi mức tách, hay ô Cắt đầu, cắt chân.
pub fn regroup() {
    if !TEAM.peek().on || WHO.peek().is_empty() { return }
    spawn_forever(again());
}

/// Gom từ những gì đã quét rồi áp ngay: cả khi vừa mở lại thư mục.
pub async fn again() {
    group().await;
    sift::judge();
    stack();
}

fn rank(all: &[Photo], team: &mut [usize], plus: &dyn Fn(&Photo) -> f32) {
    let sharp = |i: usize| all[i].report.as_ref().map_or(0.0, |r| r.sharp());
    let top = team.iter().map(|i| sharp(*i)).fold(0.0, f32::max);
    let shut = blinks(&{ let r = sift::RULES.peek(); team.iter().map(|i| all[*i].gaze.and_then(|g| g.value(&r))).collect::<Vec<_>>() });
    let bad: Vec<usize> = team.iter().zip(shut).filter(|s| s.1).map(|s| *s.0).collect();
    let key = |i: usize| (sharp(i) >= TIE * top || top - sharp(i) <= 4.0, !bad.contains(&i), all[i].report.as_ref().map_or(0.0, |r| r.score()) + plus(&all[i]));
    team.sort_by(|a, b| key(*b).partial_cmp(&key(*a)).unwrap());
}

/// Chỉ giữ số ảnh muốn lấy, chia đều cho các cầu thủ. Ảnh đã Tag, đã lấy lại thì luôn được giữ và tính vào số đó.
pub fn share(all: &mut [Photo], plus: &dyn Fn(&Photo) -> f32, whole: bool) {
    let (t, who) = (TEAM.peek().clone(), WHO.peek());
    if t.most == 0 && t.each == 0 { return }
    let mine = |i: usize| who.get(&all[i].id).copied().flatten();
    let open: Vec<usize> = (0..all.len()).filter(|i| { let p = &all[*i]; p.flag == Flag::None && !p.spare && p.auto.is_none() && p.report.is_some() }).collect();
    let mut squads: BTreeMap<usize, Vec<usize>> = BTreeMap::new();
    open.iter().for_each(|i| if let Some(k) = mine(*i) { squads.entry(k).or_default().push(*i) });
    squads.values_mut().for_each(|g| rank(all, g, plus));
    let main: Vec<Vec<usize>> = squads.into_values().filter(|g| g.len() >= squad::regular(t.each)).collect();
    let mut rest: Vec<usize> = open.iter().copied().filter(|i| !main.iter().any(|g| g.contains(i)) && !(whole && mine(*i).is_none())).collect();
    rest.sort_by(|a, b| { let s = |i: usize| all[i].report.as_ref().map_or(0.0, |r| r.score()); s(*b).total_cmp(&s(*a)) });
    let held = all.iter().filter(|p| p.flag == Flag::Tag || p.flag == Flag::None && p.spare).count();
    let left = t.most.saturating_sub(held);
    let when = |i: usize| all[i].when;
    let got = if t.most > 0 && left == 0 { vec![] } else if t.each > 0 { squad::pick(&main, left, when, APART, t.each, &rest) } else { let mut g = main; g.push(rest); squad::pick(&g, left, when, 1.0, 0, &[]) };
    let out: Vec<(usize, String)> = open.iter().filter(|i| !got.contains(i)).map(|i| (*i, if whole && mine(*i).is_none() { "không có cầu thủ nào trọn trong khung".into() } else if t.most > 0 { format!("ngoài {} ảnh muốn lấy", t.most) } else { format!("ngoài {} ảnh mỗi người", t.each) })).collect();
    out.into_iter().for_each(|(i, why)| all[i].auto = Some((Why::Extra, why)));
}

/// Mỗi cầu thủ một stack, tấm đẹp nhất (và không bị loại) đứng đầu. Tắt phần này thì các stack đó tan ra.
pub fn stack() {
    let (on, who) = (TEAM.peek().on, WHO.peek());
    let mut all = PHOTOS.write();
    all.iter_mut().filter(|p| p.pile >= BASE).for_each(|p| (p.pile, p.head) = (0, false));
    if !on { return }
    let mut squads: BTreeMap<usize, Vec<usize>> = BTreeMap::new();
    for (i, p) in all.iter().enumerate().filter(|p| p.1.pile == 0) {
        if let Some(Some(k)) = who.get(&p.id) { squads.entry(*k).or_default().push(i) }
    }
    for (k, mut g) in squads.into_iter().filter(|g| g.1.len() > 1) {
        rank(&all, &mut g, &|p| ces_core::moment::bonus(p.moment));
        let head = g.iter().copied().find(|i| all[*i].auto.is_none()).unwrap_or(g[0]);
        g.iter().for_each(|i| (all[*i].pile, all[*i].head) = (BASE + k as u32, *i == head));
    }
}

/// Có mấy cầu thủ từ hai ảnh trở lên.
pub fn count() -> usize {
    let mut n: BTreeMap<usize, usize> = BTreeMap::new();
    WHO.read().values().flatten().for_each(|k| *n.entry(*k).or_default() += 1);
    n.values().filter(|n| **n > 1).count()
}

/// Đổi thư mục.
pub fn clear() {
    WHO.write().clear();
}
