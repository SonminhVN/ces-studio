//! Các lệnh của app. Giao diện chỉ gọi vào đây.
use crate::{crew, host, model::*, shelf, taste};
use ces_core::{habit::{pulls, Pull}, photo::Edit, settle::{self, Seen, Shot}};
use dioxus::{core::spawn_forever, prelude::*};
use std::{cell::{Cell, RefCell}, collections::BTreeSet, fs, io::Write};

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
    if desk() && *PAGE.peek() == Page::View && ids.len() == 1 {
        walk(1);
    }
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
    change(&targets(), |p| (p.flag, p.auto, p.spare) = (f, None, true));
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
    change(&ids, |p| {
        let e = f(&p.edit);
        p.step(name, e);
    });
    batch(&ids);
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
        let (bad, shots) = (Cell::new(0), RefCell::new(vec![]));
        let done = crew::each(&ids, name, || true, |id| {
            let (bad, shots, known) = (&bad, &shots, known.clone());
            async move {
                let Some(p) = photo(id) else { return };
                match crew::run(move || crew::tune(&p, how, &known)).await {
                    Some(Ok((e, rest))) => {
                        change(&[id], |p| p.step(name, e.clone()));
                        if let Some((seen, own, look)) = rest {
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

pub fn copy() {
    let Some(p) = targets().first().copied().and_then(photo) else { return };
    *CLIP.write() = Some(p.edit);
    *NOTE.write() = format!("Đã chép thiết lập của {}", p.name);
}

pub fn paste() {
    let Some(e) = CLIP.read().clone() else { return };
    apply(targets(), "Dán thiết lập", move |_| e.clone());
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
