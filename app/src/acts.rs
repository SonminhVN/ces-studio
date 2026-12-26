//! Các lệnh của app. Giao diện chỉ gọi vào đây.
use crate::{crew, host, model::*, shelf, taste};
use ces_core::{habit::{pulls, Pull}, more::PARTS, photo::Edit, settle::{self, Seen, Shot}};
use dioxus::{core::spawn_forever, prelude::*};
use std::{cell::{Cell, RefCell}, collections::BTreeSet, fs, io::Write};

use ces_core::more::OWN;

// ------------------------------------------------------------ nhận ảnh
/// Một file đang được gửi vào kho từng phần.
#[derive(Default)]
pub struct Coming {
    id: u32,
    name: String,
    file: Option<fs::File>,
}

impl Coming {
    /// Bắt đầu một file. -> false: ảnh này có rồi, khỏi gửi
    pub fn begin(&mut self, name: String, size: u64) -> bool {
        if PHOTOS.peek().iter().any(|p| p.name == name && p.bytes == size) {
            return false;
        }
        let id = NEXT_ID();
        *self = Coming { id, name, file: fs::File::create(shelf::file(id, "_vao")).ok() };
        self.file.is_some()
    }

    pub fn part(&mut self, d: &[u8]) -> bool {
        self.file.as_mut().is_some_and(|f| f.write_all(d).is_ok())
    }

    pub fn end(&mut self) {
        self.file = None;
        let (id, name) = (self.id, std::mem::take(&mut self.name));
        INCOMING.write().1 += 1;
        progress();
        spawn_forever(async move {
            // vài ảnh cùng lúc, ảnh sau chờ tới lượt
            static ROOM: tokio::sync::Semaphore = tokio::sync::Semaphore::const_new(2);
            let _room = ROOM.acquire().await;
            match crew::run(move || crew::take_in(id, name)).await {
                Some(Ok(p)) => PHOTOS.write().push(p),
                _ => {
                    shelf::drop_files(&[id]);
                    INCOMING.write().2 += 1;
                }
            }
            INCOMING.write().0 += 1;
            progress();
        });
    }
}

#[allow(non_snake_case)]
fn NEXT_ID() -> u32 {
    let id = *shelf::NEXT.peek();
    *shelf::NEXT.write() = id + 1;
    id
}

/// Đợt nhận ảnh: đã xong, tổng, hỏng, còn đang gửi hay không.
pub static INCOMING: GlobalSignal<(usize, usize, usize, bool)> = Signal::global(|| (0, 0, 0, false));

/// total: số file người dùng vừa chọn; None: đã gửi hết.
pub fn incoming(total: Option<usize>) {
    INCOMING.write().3 = total.is_some();
    if let Some(n) = total {
        *COUNT.write() = n;
    }
    progress();
}

static COUNT: GlobalSignal<usize> = Signal::global(|| 0);

fn progress() {
    let (done, sent, bad, open) = *INCOMING.peek();
    if open || done < sent {
        *BUSY.write() = Some(("Đang mở ảnh".into(), done, sent.max(*COUNT.peek())));
        return;
    }
    *BUSY.write() = None;
    if sent == 0 {
        *NOTE.write() = "Các ảnh này đã có trong app".into();
    } else {
        *NOTE.write() = if bad > 0 { format!("Đã mở {} ảnh, {bad} file không đọc được", done - bad) } else { format!("Đã mở {done} ảnh") };
    }
    *INCOMING.write() = (0, 0, 0, false);
    crate::sift::judge();
}

/// Bỏ ảnh khỏi app. Ảnh trong thư viện của máy còn nguyên.
pub fn forget(ids: Vec<u32>) {
    PHOTOS.write().retain(|p| !ids.contains(&p.id));
    PICKED.write().clear();
    *CHOOSING.write() = false;
    *NOTE.write() = format!("Đã bỏ {} ảnh khỏi app", ids.len());
    std::thread::spawn(move || shelf::drop_files(&ids));
}

// ------------------------------------------------------------ đánh dấu
pub fn flag(f: Flag) {
    let ids = targets();
    let all = PHOTOS.read().iter().filter(|p| ids.contains(&p.id)).all(|p| if f == Flag::Reject { p.out() } else { p.flag == f });
    change(&ids, |p| {
        p.flag = if all { Flag::None } else { f };
        if all && f == Flag::Reject {
            (p.auto, p.spare) = (None, true); // lấy lại ảnh mà lọc tự động đã loại
        }
    });
    onward(&ids);
}

/// Máy tính: đang xem từng ảnh thì đánh dấu xong sang ảnh kế.
fn onward(ids: &[u32]) {
    if desk() && *PAGE.peek() == Page::View && ids.len() == 1 && !stays() {
        walk(1);
    }
}

#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn stays() -> bool {
    crate::settings::SETTINGS.peek().no_next
}
#[cfg(any(target_os = "android", target_os = "ios"))]
fn stays() -> bool {
    false
}

/// Phím 0 tới 5: đúng số sao đó, bấm lại không đổi.
pub fn stars_to(n: u8) {
    let ids = targets();
    change(&ids, |p| p.stars = n);
    onward(&ids);
}

pub fn label(n: u8) {
    change(&targets(), |p| p.label = if p.label == n { 0 } else { n });
}

/// Phím 6 tới 9, và ` để xoá: đúng nhãn đó, bấm lại không đổi.
pub fn label_to(n: u8) {
    let ids = targets();
    change(&ids, |p| p.label = n);
    onward(&ids);
}

/// Phím P, U ở Develop: chọn hẳn hoặc bỏ đánh dấu, không lật qua lật lại như T, X. Ảnh đang bị loại thì được lấy lại.
pub fn flag_to(f: Flag) {
    change(&targets(), |p| { let back = p.spare || p.out(); (p.flag, p.auto, p.spare) = (f, None, back) }); // ảnh chưa bị loại thì lần lọc sau vẫn xét như thường
}

pub fn stars(n: u8) {
    let ids = targets();
    let same = PHOTOS.read().iter().filter(|p| ids.contains(&p.id)).all(|p| p.stars == n);
    change(&ids, |p| p.stars = if same { 0 } else { n });
}

// ------------------------------------------------------------ chỉnh ảnh
/// Ghi thiết lập cho các ảnh rồi dựng lại ảnh nhỏ.
/// Người dùng tự kéo một thanh: như apply, và để AI học theo.
pub fn pull(ids: Vec<u32>, name: &str, f: impl Fn(&Edit) -> Edit) {
    let who = ids.clone();
    taste::hand(&who, || apply(ids, name, f));
}

pub fn apply(ids: Vec<u32>, name: &str, f: impl Fn(&Edit) -> Edit) {
    if ids.is_empty() {
        return;
    }
    let draft = *SESSION.peek();
    if let (Some(r), Some(p)) = (draft, current()) {
        *SESSION.write() = Some(f(&Edit { retouch: r, ..p.edit }).retouch);
        return;
    }
    change(&ids, |p| {
        let e = f(&p.edit);
        p.step(name, e);
    });
    batch(&ids);
    remember(&ids);
    if ids.len() > 1 {
        *NOTE.write() = format!("{name}: {} ảnh", ids.len());
    }
    spawn_forever(crew::refresh(ids));
}

/// Các lần chỉnh gần nhất ở lưới, mỗi lần gồm nhiều ảnh: (ảnh, bước trong History sau lần đó).
pub static BATCHES: GlobalSignal<Vec<Vec<(u32, usize)>>> = Signal::global(Vec::new);

fn batch(ids: &[u32]) {
    if !desk() || *PAGE.peek() != Page::Grid {
        return;
    }
    let made: Vec<(u32, usize)> = PHOTOS.peek().iter().filter(|p| ids.contains(&p.id) && p.at > 0).map(|p| (p.id, p.at)).collect();
    if !made.is_empty() {
        let mut b = BATCHES.write();
        b.push(made);
        let extra = b.len().saturating_sub(20);
        b.drain(..extra);
    }
}

/// Lùi lần chỉnh gần nhất cho mọi ảnh của lần đó. Ảnh đã chỉnh thêm từ lúc ấy thì để yên.
pub fn unbatch() {
    let Some(last) = BATCHES.write().pop() else { return };
    let mut back = vec![];
    for (id, at) in last {
        change(&[id], |p| {
            if p.at == at && at > 0 {
                p.at -= 1;
                p.edit = p.past[p.at].1.clone();
            }
        });
        back.push(id);
    }
    *NOTE.write() = format!("Đã hoàn tác {} ảnh", back.len());
    spawn_forever(crew::refresh(back));
}

/// how: 1 AI Auto Tone, 2 Auto màu, 3 FULL AUTO. Mỗi ảnh được đo riêng.
pub fn auto(how: u8) {
    auto_for(targets(), how);
}

pub fn auto_for(ids: Vec<u32>, how: u8) {
    let name = ["", "AI Auto Tone", "Auto màu", "FULL AUTO"][how as usize];
    if ids.is_empty() || BUSY.peek().is_some() {
        return;
    }
    if how != 2 {
        taste::flush(); // học phần người dùng đã chỉnh trước khi AI đặt số mới
    }
    let (known, asked) = (taste::known(), ids.len() == 1);
    spawn_forever(async move {
        #[cfg(not(any(target_os = "android", target_os = "ios")))]
        if how == 3 {
            crate::flick::remove(&ids, ids.len() > 1).await;
        }
        let (bad, shots) = (Cell::new(0), RefCell::new(vec![]));
        let done = crew::each(&ids, name, || true, |id| {
            let (bad, shots, known) = (&bad, &shots, known.clone());
            async move {
                let Some(p) = photo(id) else { return };
                match crew::run(move || crew::tune(&p, how, &known)).await {
                    Some(Ok((e, rest))) => {
                        change(&[id], |p| p.step(name, e.clone()));
                        if let Some((seen, own, look, say)) = rest {
                            *SAID.write() = (id, say);
                            taste::put(id, own, Some(look), asked);
                            shots.borrow_mut().push((id, seen, own));
                        }
                        crew::refresh(vec![id]).await;
                    }
                    _ => bad.set(bad.get() + 1),
                }
            }
        })
        .await;
        settle(shots.into_inner()).await;
        batch(&ids);
        remember(&ids);
        find_skin();
        *NOTE.write() = if bad.get() > 0 { format!("{name}: {} ảnh, {} ảnh không làm được", done - bad.get(), bad.get()) } else { format!("{name}: {done} ảnh") };
    });
}

/// Cả nhóm đã tính xong: các tấm chụp liền nhau mà ảnh gốc sáng như nhau thì dùng chung một bộ thanh.
async fn settle(shots: Vec<(u32, Seen, Pull)>) {
    let list: Vec<(Photo, Seen, Pull)> = shots.into_iter().filter_map(|(id, s, own)| Some((photo(id)?, s, own))).collect();
    let shots: Vec<Shot> = list.iter().map(|(p, s, _)| Shot { when: p.when, camera: &p.info.camera, seen: s.clone(), base: settle::own(&p.edit), edit: p.edit.clone() }).collect();
    let new: Vec<(u32, Edit)> = settle::even(&shots).into_iter().map(|(i, e)| (list[i].0.id, e)).collect();
    for (id, e) in &new {
        change(&[*id], |p| {
            p.edit = e.clone();
            p.past[p.at].1 = e.clone(); // vẫn là một bước trong History
        });
        // các thanh lấy của tấm nào thì phần thói quen nằm trong đó cũng là của tấm ấy
        let from = list.iter().find(|(p, ..)| pulls(&p.edit) == pulls(e));
        taste::put(*id, from.map_or([0.0; 7], |f| f.2), None, false);
    }
    crew::refresh(new.iter().map(|n| n.0).collect()).await;
}

/// Tìm vùng da ở nền cho các ảnh có trắng da mà chưa có vùng da (vừa FULL AUTO, vừa kéo thanh Trắng da, vừa dán thiết lập). Ảnh đang xem đi
/// trước. Không khoá nút nào; ảnh nào xong thì hiện ngay.
pub fn find_skin() {
    let next = |taken: &BTreeSet<u32>| {
        let all = PHOTOS.peek();
        let mut left = all.iter().filter(|p| p.lacks_skin() && !taken.contains(&p.id));
        let now = *NOW.peek();
        left.clone().find(|p| Some(p.id) == now).or_else(|| left.next()).cloned()
    };
    if HUNT.peek().is_some() || next(&BTreeSet::new()).is_none() {
        return;
    }
    *HUNT.write() = Some((0, 0));
    spawn_forever(async move {
        let (taken, done) = (RefCell::new(BTreeSet::new()), Cell::new(0));
        let tell = || {
            let left = PHOTOS.peek().iter().filter(|p| p.lacks_skin()).count();
            *HUNT.write() = Some((done.get(), done.get() + left));
        };
        tell();
        futures_util::future::join_all((0..crew::hands()).map(|_| async {
            loop {
                let Some(p) = next(&taken.borrow()) else { break };
                let id = p.id;
                taken.borrow_mut().insert(id);
                let ok = crew::run(move || crew::find_skin(&p)).await.is_some_and(|r| r.is_ok());
                change(&[id], |p| p.skin = if ok { Skin::Found } else { Skin::Failed });
                done.set(done.get() + 1);
                tell();
                crew::refresh(vec![id]).await;
            }
        }))
        .await;
        *HUNT.write() = None;
    });
}

pub fn reset() {
    apply(targets(), "Bỏ chỉnh sửa", |_| Edit::default());
}

/// Các mục đã bỏ tick trong hộp Copy (sync: hộp Sync). Điện thoại không có hộp này: chỉ bỏ những mục gắn với riêng từng tấm.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn skipped(sync: bool) -> Vec<String> {
    let s = crate::settings::SETTINGS.peek();
    if sync { s.skip_sync.clone() } else { s.skip_copy.clone() }
}
#[cfg(any(target_os = "android", target_os = "ios"))]
fn skipped(_: bool) -> Vec<String> {
    OWN.iter().map(|s| s.to_string()).collect()
}

/// Lấy từ `from` các mục được tick, phần còn lại giữ của `old`.
pub fn mixed(old: &Edit, from: &Edit, skip: &[String]) -> Edit {
    let mut e = old.clone();
    PARTS.iter().filter(|p| !skip.iter().any(|s| s == p.0)).for_each(|p| e.take_part(from, p));
    e
}

pub fn copy() {
    let Some(p) = NOW.peek().and_then(photo).or_else(|| targets().first().copied().and_then(photo)) else { return };
    *CLIP.write() = Some((p.edit, skipped(false)));
    *NOTE.write() = format!("Đã chép thiết lập của {}", p.name);
}

pub fn paste() {
    let Some((e, skip)) = CLIP.read().clone() else { return };
    apply(targets(), "Dán thiết lập", move |old| mixed(old, &e, &skip));
}

/// Đồng bộ các ảnh đang chọn theo ảnh `from`.
pub fn sync(from: u32) {
    let Some(p) = photo(from) else { return };
    let ids: Vec<u32> = PICKED.peek().iter().copied().filter(|i| *i != p.id).collect();
    if ids.is_empty() {
        *NOTE.write() = "Chọn thêm ảnh ở dải ảnh (Ctrl hoặc Shift + bấm) trước khi Sync".into();
        return;
    }
    let skip = skipped(true);
    apply(ids, &format!("Sync từ {}", p.name), move |old| mixed(old, &p.edit, &skip));
}

/// Ảnh mẫu của Quick Sync: ảnh được chọn trước nhất; đang chọn một ảnh thì là ảnh xem ngay trước đó.
pub fn first_picked() -> Option<u32> {
    if PICKED.read().len() > 1 { return ORDER.read().first().copied() }
    BEFORE_THIS.read().filter(|b| Some(*b) != *NOW.read())
}

/// Ảnh vừa xem trước ảnh này.
pub static BEFORE_THIS: GlobalSignal<Option<u32>> = Signal::global(|| None);
/// Các ảnh vừa chỉnh, mới nhất trước: nguồn của Sync gần nhất, Sync trước đó.
static EDITED: GlobalSignal<Vec<u32>> = Signal::global(Vec::new);

fn remember(ids: &[u32]) {
    let now = NOW.peek().filter(|n| ids.contains(n)).or(ids.last().copied());
    let mut v = EDITED.write();
    v.retain(|i| Some(*i) != now);
    v.splice(0..0, now);
    v.truncate(12);
}

/// Các ảnh khác ảnh đang xem đã được chỉnh gần đây, mới nhất trước.
pub fn recent() -> Vec<Photo> {
    let now = *NOW.read();
    EDITED.read().iter().filter(|i| Some(**i) != now).filter_map(|i| photo(*i)).filter(|p| !p.edit.is_plain()).take(2).collect()
}

/// Ctrl+Alt+V: dán thiết lập vừa chỉnh gần nhất (n = 0) hoặc trước đó nữa (n = 1), trừ các mục gắn với riêng từng tấm (crop, vết bụi...).
pub fn paste_recent(n: usize) {
    let Some(p) = recent().into_iter().nth(n) else {
        *NOTE.write() = format!("Sync: chưa có {} (hãy chỉnh một ảnh khác trước)", if n == 0 { "thiết lập gần nhất" } else { "thiết lập trước đó" });
        return;
    };
    let skip: Vec<String> = OWN.iter().map(|s| s.to_string()).collect();
    apply(targets(), &format!("Sync {} ({})", if n == 0 { "gần nhất" } else { "trước đó" }, p.name), move |old| mixed(old, &p.edit, &skip));
}

/// Match Total Exposures: bù Exposure cho các ảnh đang chọn sáng bằng ảnh đang xem, tính từ tốc độ, khẩu độ, ISO.
pub fn match_light() {
    let Some(p) = current() else { return };
    let Some(base) = exposure(&p.info) else {
        *NOTE.write() = "Ảnh đang xem không có thông số chụp trong file".into();
        return;
    };
    let want = base + p.edit.exposure;
    let ids: Vec<u32> = PICKED.peek().iter().copied().filter(|i| *i != p.id).collect();
    let own: std::collections::HashMap<u32, f32> = ids.iter().filter_map(|i| Some((*i, exposure(&photo(*i)?.info)?))).collect();
    if own.is_empty() {
        *NOTE.write() = "Chọn thêm ảnh có thông số chụp để cân sáng theo ảnh đang xem".into();
        return;
    }
    let ids: Vec<u32> = own.keys().copied().collect();
    change(&ids, |q| {
        let e = Edit { exposure: ((want - own[&q.id]).clamp(-5.0, 5.0) * 100.0).round() / 100.0, ..q.edit.clone() };
        q.step("Match Total Exposures", e);
    });
    batch(&ids);
    *NOTE.write() = format!("Đã cân sáng {} ảnh theo {}", ids.len(), p.name);
    spawn_forever(crew::refresh(ids));
}

/// Mức phơi sáng lúc chụp, tính bằng stop.
fn exposure(i: &Info) -> Option<f32> {
    let num = |s: &str| s.trim_start_matches("ISO ").trim_start_matches("f/").trim_end_matches(" s").parse::<f32>().ok();
    let t = match i.shutter.trim_end_matches(" s").split_once('/') { Some((a, b)) => num(a)? / num(b)?, None => num(&i.shutter)? };
    let v = (t * num(&i.iso)? / num(&i.aperture)?.powi(2)).log2();
    v.is_finite().then_some(v)
}

// ------------------------------------------------------------ stack, bộ sưu tập
/// Gộp các ảnh đang chọn thành một stack, ảnh đang xem đứng đầu.
pub fn pile() {
    let ids = targets();
    if ids.len() < 2 {
        *NOTE.write() = "Chọn từ hai ảnh trở lên để gộp thành stack".into();
        return;
    }
    let n = PHOTOS.peek().iter().map(|p| p.pile).filter(|n| *n < TEAMS).max().unwrap_or(0) + 1;
    let top = NOW.peek().filter(|n| ids.contains(n)).unwrap_or(ids[0]);
    change(&ids, |p| (p.pile, p.head) = (n, p.id == top));
    lead();
    pick(top);
    *NOTE.write() = format!("Đã gộp {} ảnh thành một stack. S để mở ra", ids.len());
}

/// Xếp ảnh mới vào chung stack với một ảnh có sẵn, ảnh mới đứng đầu.
pub fn join(old: u32, new: u32) {
    let next = PHOTOS.peek().iter().map(|p| p.pile).filter(|n| *n < TEAMS).max().unwrap_or(0) + 1;
    let Some(n) = photo(old).map(|p| if p.pile > 0 && p.pile < TEAMS { p.pile } else { next }) else { return };
    PHOTOS.write().iter_mut().filter(|p| p.pile == n || p.id == old || p.id == new).for_each(|p| (p.pile, p.head) = (n, p.id == new));
}

/// Stack nào mất tấm đứng đầu thì lấy tấm khác; còn một tấm thì thôi không là stack.
fn lead() {
    let mut all = PHOTOS.write();
    let mut seen: std::collections::HashMap<u32, (usize, bool)> = Default::default();
    all.iter().filter(|p| p.pile > 0).for_each(|p| { let s = seen.entry(p.pile).or_default(); *s = (s.0 + 1, s.1 || p.head) });
    for p in all.iter_mut().filter(|p| p.pile > 0) {
        let s = seen.get_mut(&p.pile).unwrap();
        if s.0 < 2 { (p.pile, p.head) = (0, false) } else if !s.1 { (p.head, s.1) = (true, true) }
    }
}

/// Tách mọi stack có ảnh đang chọn.
pub fn unpile() {
    let ids = targets();
    let which: BTreeSet<u32> = PHOTOS.peek().iter().filter(|p| p.pile > 0 && ids.contains(&p.id)).map(|p| p.pile).collect();
    let mut n = 0;
    PHOTOS.write().iter_mut().filter(|p| which.contains(&p.pile)).for_each(|p| { (p.pile, p.head) = (0, false); n += 1 });
    *NOTE.write() = if n > 0 { format!("Đã tách {n} ảnh khỏi stack") } else { "Ảnh đang chọn không nằm trong stack nào".into() };
}

/// S: mở hoặc gộp stack của ảnh đang chọn.
pub fn flip_pile() {
    let ids = targets();
    let Some(n) = PHOTOS.peek().iter().find(|p| p.pile > 0 && ids.contains(&p.id)).map(|p| p.pile) else { return };
    let was = PILES.peek().contains(&n);
    if was {
        PILES.write().remove(&n);
        let top = PHOTOS.peek().iter().find(|p| p.pile == n && p.head).map(|p| p.id);
        if let Some(id) = top { pick(id) } // tấm đang chọn có thể vừa ẩn đi
    } else {
        PILES.write().insert(n);
    }
}

/// B: đưa ảnh vào Quick Collection; mọi ảnh đã ở trong đó thì bỏ ra.
pub fn quick() {
    let ids = targets();
    let on = !PHOTOS.peek().iter().filter(|p| ids.contains(&p.id)).all(|p| p.quick);
    change(&ids, |p| p.quick = on);
    let n = PHOTOS.peek().iter().filter(|p| p.quick).count();
    *NOTE.write() = format!("Quick Collection: {} {} ảnh, đang có {n}", if on { "thêm" } else { "bỏ" }, ids.len());
}

pub fn show_quick() {
    let (on, any) = (*SHOW.peek() == Show::Quick, PHOTOS.peek().iter().any(|p| p.quick));
    if !on && !any {
        *NOTE.write() = "Quick Collection đang trống: chọn ảnh rồi bấm B".into();
        return;
    }
    *SHOW.write() = if on { Show::All } else { Show::Quick };
}

pub fn clear_quick() {
    PHOTOS.write().iter_mut().for_each(|p| p.quick = false);
    if *SHOW.peek() == Show::Quick { *SHOW.write() = Show::All }
    *NOTE.write() = "Quick Collection đã trống, ảnh và chỉnh sửa giữ nguyên".into();
}

/// Mọi bộ sưu tập của thư mục đang mở, kèm số ảnh.
pub fn collections() -> std::collections::BTreeMap<String, usize> {
    let mut out = std::collections::BTreeMap::new();
    PHOTOS.read().iter().flat_map(|p| p.cols.clone()).for_each(|c| *out.entry(c).or_default() += 1);
    out
}

pub fn gather(name: &str) {
    let name = name.trim().to_string();
    if name.is_empty() {
        return;
    }
    PHOTOS.write().iter_mut().filter(|p| p.quick && !p.cols.contains(&name)).for_each(|p| p.cols.push(name.clone()));
    *NOTE.write() = format!("Đã lưu bộ sưu tập {name}");
}

pub fn scatter(name: &str) {
    if *SHOW.peek() == Show::Col(mark_of(name)) { *SHOW.write() = Show::All }
    PHOTOS.write().iter_mut().for_each(|p| p.cols.retain(|c| c != name));
}

/// Chọn mọi ảnh đang hiện thoả điều kiện.
pub fn select(f: impl Fn(&Photo) -> bool) {
    let v: Vec<u32> = { let all = PHOTOS.peek(); shown().into_iter().filter(|i| all.iter().any(|p| p.id == *i && f(p))).collect() };
    if let Some(first) = v.first() {
        *NOW.write() = Some(*first);
        *NOTE.write() = format!("Đã chọn {} ảnh", v.len());
        *PICKED.write() = v.into_iter().collect();
    } else {
        *NOTE.write() = "Không có ảnh nào khớp".into();
    }
}

/// Lùi (-1) hoặc tới (+1) một bước trong History của ảnh đang xem.
pub fn undo(d: isize) {
    let Some(id) = *NOW.read() else { return };
    change(&[id], |p| {
        let to = p.at as isize + d;
        if to >= 0 && (to as usize) < p.past.len() {
            p.at = to as usize;
            p.edit = p.past[p.at].1.clone();
        }
    });
    spawn_forever(crew::refresh(vec![id]));
}

// ------------------------------------------------------------ xuất
/// Cỡ xuất: (cạnh dài, tên). 0: cỡ gốc.
pub const SIZES: [(usize, &str); 4] = [(1600, "1600"), (2048, "2048"), (4096, "4096"), (0, "Cỡ gốc")];
pub static SIZE: GlobalSignal<usize> = Signal::global(|| 2048);
pub static LAST: GlobalSignal<Vec<String>> = Signal::global(Vec::new); // các ảnh vừa xuất, để chia sẻ

/// Xuất các ảnh thành JPG vào thư viện ảnh của máy. Chỉ chạy khi người dùng bấm nút. share: xong thì mở bảng chia sẻ.
pub fn export(share: bool) {
    let (ids, side) = (targets(), *SIZE.peek());
    if ids.is_empty() || BUSY.peek().is_some() {
        return;
    }
    *SHEET.write() = None;
    taste::learn(&ids, 1.0); // ảnh đem giao là ảnh đã ưng
    spawn_forever(async move {
        let (n, mut done, mut less, mut why) = (ids.len(), vec![], 0, String::new());
        for (i, id) in ids.iter().enumerate() {
            *BUSY.write() = Some(("Đang xuất".into(), i, n));
            let Some(p) = photo(*id) else { continue };
            let (w, h) = p.size();
            let long = w.max(h) as usize;
            let made = crew::run(move || {
                let (b, got) = crew::finish(&p, side, 92)?;
                let stem = p.name.rsplit_once('.').map_or(p.name.as_str(), |t| t.0);
                host::save(&format!("{stem}_CES.jpg"), &b).map(|u| (u, got))
            })
            .await;
            match made {
                Some(Ok((u, got))) => {
                    done.push(u);
                    less += (got < if side == 0 { long } else { side.min(long) }) as usize;
                }
                Some(Err(e)) => why = e,
                None => why = "hết bộ nhớ".into(),
            }
        }
        *BUSY.write() = None;
        let mut note = format!("Đã lưu {} / {n} ảnh vào thư viện", done.len());
        if less > 0 {
            note += &format!(". {less} ảnh được thu nhỏ vì máy đang thiếu bộ nhớ");
        }
        if !why.is_empty() {
            note += &format!(". Lỗi: {why}");
        }
        *NOTE.write() = note;
        if share && !done.is_empty() {
            crate::both::pause(200).await; // để câu báo kịp hiện trước khi bảng chia sẻ phủ lên
            if let Err(e) = host::share(&done) {
                *NOTE.write() = e;
            }
        }
        *LAST.write() = done;
    });
}
