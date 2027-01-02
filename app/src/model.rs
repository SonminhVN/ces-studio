//! Ảnh trong phiên làm việc và mọi trạng thái dùng chung của giao diện.
use ces_core::{cull::{Gaze, Report, Why}, moment::{bonus, Moment}, photo::Edit, whole::frame};
use dioxus::prelude::*;
use std::{collections::BTreeSet, sync::{atomic::{AtomicBool, Ordering::Relaxed}, Arc}};

#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub enum Flag {
    #[default]
    None,
    Tag,
    Reject,
}

/// Thông số chụp.
#[derive(Clone, PartialEq, Debug, Default, serde::Serialize, serde::Deserialize)]
#[serde(default)]
pub struct Info {
    pub taken: String,
    pub camera: String,
    pub lens: String,
    pub shutter: String,
    pub aperture: String,
    pub iso: String,
    pub focal: String,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub flash: bool,
}

/// Vùng da của ảnh, cho trắng da.
#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub enum Skin {
    #[default]
    Unknown,
    Found, // nằm trong kho, shelf::area
    Failed,
}

/// Một ảnh. Các file của nó nằm trong kho của app (shelf.rs), gọi theo id.
#[derive(Clone, Debug, Default)]
pub struct Photo {
    pub id: u32,
    pub path: String, // bản máy tính: ảnh nằm nguyên ở đây; điện thoại: rỗng, bản sao nằm trong kho
    pub name: String,
    pub ext: String,
    pub raw: bool,
    pub turn: u16, // mã xoay EXIF
    pub w: u32,    // cỡ khi đã đứng thẳng
    pub h: u32,
    pub bytes: u64,
    pub info: Info,
    pub when: f64,
    pub saved: String, // giờ ghi file, để xếp chỗ cho ảnh không có giờ chụp
    pub flag: Flag,
    pub stars: u8,
    pub label: u8, // nhãn màu, 0: không
    pub edit: Edit,
    pub skin: Skin,
    pub past: Vec<(String, Edit)>, // History: mỗi bước là (tên, thiết lập sau bước đó)
    pub at: usize,
    pub snaps: Vec<(String, Edit)>, // Snapshots: các bản chỉnh đã đặt tên
    pub sent: u64,                  // dấu của thiết lập lúc xuất gần nhất, 0: chưa xuất
    pub ver: u32,                    // tăng mỗi khi ảnh nhỏ được dựng lại
    pub report: Option<Arc<Report>>, // AI chấm, None: chưa xem
    pub gaze: Option<Gaze>,          // mắt mở hay nhắm, None: chưa xem
    pub moment: Option<Moment>,      // khoảnh khắc gì, None: chưa xem
    pub unread: bool,                // AI không mở được ảnh này
    pub auto: Option<(Why, String)>, // lọc tự động loại vì sao
    pub ai: Option<crate::taste::Put>, // Auto đã đặt số nào, để học khi người dùng kéo lại
    pub spare: bool,                 // người dùng lấy lại: lọc tự động không đụng tới nữa
    pub pile: u32,                   // stack số mấy, 0: không nằm trong stack nào
    pub head: bool,                  // tấm đứng đầu stack, hiện ra khi stack đang gộp
    pub quick: bool,                 // nằm trong Quick Collection
    pub cols: Vec<String>,           // các bộ sưu tập có ảnh này
}

impl Photo {
    /// Thiết lập có trắng da mà vùng da chưa tìm.
    pub fn lacks_skin(&self) -> bool {
        self.edit.skin.amt > 0.0 && !self.edit.bw && self.skin == Skin::Unknown
    }

    /// Đang bị loại, do người dùng hay do lọc tự động.
    pub fn out(&self) -> bool {
        self.flag == Flag::Reject || self.flag == Flag::None && self.auto.is_some()
    }

    /// Dấu của thiết lập hiện tại, để biết ảnh có đổi từ lần xuất trước không.
    pub fn mark(&self) -> u64 {
        self.edit.pack().iter().fold(0xcbf2_9ce4_8422_2325, |h: u64, v| (h ^ v.to_bits() as u64).wrapping_mul(0x100_0000_01b3)).max(1)
    }

    /// Giờ chụp, không có thì giờ ghi file.
    pub fn date(&self) -> &str {
        if self.info.taken.is_empty() { &self.saved } else { &self.info.taken }
    }

    /// Cỡ của ảnh ra, đã cắt khung.
    pub fn size(&self) -> (u32, u32) {
        match self.edit.crop() {
            Some(c) if self.w * self.h > 0 => { let [x0, y0, x1, y1] = frame(c, self.w as usize, self.h as usize); ((x1 - x0) as u32, (y1 - y0) as u32) }
            _ => (self.w, self.h),
        }
    }

    pub fn ratio(&self) -> f32 {
        let (w, h) = self.size();
        w.max(1) as f32 / h.max(1) as f32
    }

    /// Ghi một bước vào History; đang ở giữa thì các bước phía sau bị bỏ.
    pub fn step(&mut self, name: &str, e: Edit) {
        if self.past.is_empty() {
            self.past.push(("Mở ảnh".into(), self.edit.clone()));
        }
        self.past.truncate(self.at + 1);
        self.edit = e.clone();
        if self.past.last().is_some_and(|p| p.1 == e) {
            return;
        }
        self.past.push((name.into(), e));
        self.at = self.past.len() - 1;
    }
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Page {
    Grid,
    View,
    Develop,
    Retouch, // chỉ giao diện máy tính; trên điện thoại là một nhóm trong Develop
    Export,  // chỉ giao diện máy tính
}

/// Tấm trượt lên từ cạnh dưới.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Sheet {
    Filter,
    Export,
    More,
    About,
    Habits,
    Take,  // nhập ảnh
    Menu,
    Live,  // Live Ingest
    Keys,  // bảng phím tắt
    Clash, // xuất trùng tên file có sẵn
    Mark,  // logo, chữ bản quyền
    Sync(bool), // chọn mục để chép (false) hay đồng bộ theo ảnh đang xem (true)
    QuickSync,  // đồng bộ theo ảnh được chọn trước nhất
    Rename,
    Send(bool), // chép (false) hay chuyển (true) sang thư mục khác
    Trash(bool), // bỏ vào Thùng rác: ảnh đang chọn (false), ảnh bị loại (true)
    Caption,
    Account,
    Print,
    FtpGet,
    FtpCam,
    FtpPut,
    #[cfg(not(any(target_os = "android", target_os = "ios")))]
    Fuse(crate::desk::fuse::Fuse), // Photo Merge
    Preset, // tạo, sửa preset
    GetMore, // tải thêm bộ preset
    Tether, // chụp nối máy tính
    Report, // bảng báo kết quả
    Learn, // các bài học
    Book,  // sách hướng dẫn (F1)
    Prefs, // cài đặt
    Gather, // lưu Quick Collection thành bộ sưu tập
}

/// Bộ lọc trên cùng của lưới.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Show {
    All,
    Tagged,
    Fresh,
    Rejected,
    Edited,
    Stars(u8),
    Label(u8),
    Why(Why),
    Kind(u8), // một loại khoảnh khắc
    Quick,
    Col(u64), // một bộ sưu tập, theo dấu của tên (mark_of)
}

impl Show {
    pub fn takes(self, p: &Photo) -> bool {
        match self {
            Show::All => true,
            Show::Tagged => p.flag == Flag::Tag,
            Show::Fresh => p.flag == Flag::None && !p.out(),
            Show::Rejected => p.out(),
            Show::Edited => !p.edit.is_plain(),
            Show::Stars(n) => p.stars >= n,
            Show::Label(n) => p.label == n,
            Show::Quick => p.quick,
            Show::Col(c) => p.cols.iter().any(|n| mark_of(n) == c),
            Show::Kind(k) => p.moment.is_some_and(|m| m.kind == k),
            Show::Why(w) => p.flag == Flag::None && p.auto.as_ref().is_some_and(|a| a.0 == w),
        }
    }
}

/// Dấu của một cái tên, để Show vẫn là kiểu chép được.
pub fn mark_of(s: &str) -> u64 {
    s.bytes().fold(0xcbf2_9ce4_8422_2325, |h: u64, b| (h ^ b as u64).wrapping_mul(0x100_0000_01b3))
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Sort {
    Taken,
    Newest,
    Name,
    Best,
}

pub const LABELS: [(&str, &str); 6] = [("Không nhãn", ""), ("Đỏ", "#e5484d"), ("Vàng", "#f0b429"), ("Xanh lá", "#46a758"), ("Xanh dương", "#3e8ee6"), ("Tím", "#9a6ce0")];

/// Đang chạy giao diện máy tính (chuột, phím, nhiều ảnh) hay điện thoại.
pub static DESK: AtomicBool = AtomicBool::new(false);

pub fn desk() -> bool {
    DESK.load(Relaxed)
}

/// Stack đang mở ra; ALL_PILES: mở tất cả.
pub static PILES: GlobalSignal<BTreeSet<u32>> = Signal::global(BTreeSet::new);
pub static ALL_PILES: GlobalSignal<bool> = Signal::global(|| false);
/// Stack của từng cầu thủ (team.rs) mang số từ đây trở lên; stack người dùng tự gom thì nhỏ hơn.
pub const TEAMS: u32 = 1_000_000;
/// Đang đặt mức Retouch cho lần xuất (nút Cài đặt ở tab Export): mọi thay đổi ở tab Retouch nằm trên bản nháp này, ảnh thật không bị đổi.
pub static SESSION: GlobalSignal<Option<ces_core::retouch::Retouch>> = Signal::global(|| None);
/// Auto Sync: chỉnh một ảnh thì mọi ảnh đang chọn cùng đổi.
pub static TOGETHER: GlobalSignal<bool> = Signal::global(|| false);

/// Lọc theo khoảnh khắc: có bật không, loại nào không lấy, chỉ lấy mấy ảnh (0: tất cả).
#[derive(Clone, Default, PartialEq, Debug, serde::Serialize, serde::Deserialize)]
#[serde(default)]
pub struct Want {
    pub on: bool,
    pub skip: [bool; 8],
    pub most: usize,
}

pub static WANT: GlobalSignal<Want> = Signal::global(Want::default);
/// Bộ ảnh đang mở không phải bóng đá.
pub static PLAIN: GlobalSignal<bool> = Signal::global(|| false);

pub static SORT: GlobalSignal<Sort> = Signal::global(|| Sort::Taken);
pub static FIND: GlobalSignal<String> = Signal::global(String::new);
pub static PHOTOS: GlobalSignal<Vec<Photo>> = Signal::global(Vec::new);
pub static PAGE: GlobalSignal<Page> = Signal::global(|| Page::Grid);
pub static SHEET: GlobalSignal<Option<Sheet>> = Signal::global(|| None);
pub static SHOW: GlobalSignal<Show> = Signal::global(|| Show::All);
/// Bản máy tính: ngoài SHOW còn lọc thêm theo số sao ít nhất và nhãn màu, 0 là không lọc.
pub static LEAST: GlobalSignal<u8> = Signal::global(|| 0);
pub static HUE: GlobalSignal<u8> = Signal::global(|| 0);
/// Đang ở chế độ chọn nhiều ảnh trên lưới.
pub static CHOOSING: GlobalSignal<bool> = Signal::global(|| false);
pub static PICKED: GlobalSignal<BTreeSet<u32>> = Signal::global(BTreeSet::new);
pub static NOW: GlobalSignal<Option<u32>> = Signal::global(|| None); // ảnh đang xem
pub static BUSY: GlobalSignal<Option<(String, usize, usize)>> = Signal::global(|| None); // việc nền: tên, xong, tổng
/// AI đang tìm vùng da ở nền: đã xong, tổng. Không khoá nút nào.
pub static HUNT: GlobalSignal<Option<(usize, usize)>> = Signal::global(|| None);
pub static NOTE: GlobalSignal<String> = Signal::global(String::new);
/// Thiết lập vừa chép, kèm các mục không lấy.
pub static CLIP: GlobalSignal<Option<(Edit, Vec<String>)>> = Signal::global(|| None);
/// Culling: đang xem ảnh gốc thay cho bản đã chỉnh (phím E).
pub static ORIGIN: GlobalSignal<bool> = Signal::global(|| false);
/// Bản số mấy của ảnh gốc: thêm bit này để không lẫn với bản đã chỉnh.
pub const ORIGIN_VER: u32 = 1 << 31;

impl Photo {
    /// Ảnh như đang được xem ở Culling: bản đã chỉnh, hoặc ảnh gốc khi phím E đang bật.
    pub fn as_seen(mut self) -> Photo {
        if *ORIGIN.read() && !self.edit.is_plain() {
            self.edit = Default::default();
            self.ver |= ORIGIN_VER;
        }
        self
    }

    /// Ảnh "trước" khi so hai ảnh: chưa chỉnh gì mà vẫn khung cắt và hình học của ảnh sau, để hai bên trùng nhau từng điểm.
    /// face: ở tab Retouch thì là ảnh đã chỉnh màu mà chưa retouch.
    pub fn as_before(mut self, face: bool) -> Photo {
        use ces_core::more::{at, Dial};
        if face {
            self.edit.retouch = Default::default();
            self.edit.local.rubs.clear();
        } else {
            let old = std::mem::take(&mut self.edit).live();
            self.edit.take(&old, &[(at(Dial::FixCa), at(Dial::CropH))]);
        }
        self.ver |= if face { FACE_VER } else { BEFORE_VER };
        self
    }
}

/// Như ORIGIN_VER, cho hai kiểu ảnh "trước" của as_before.
const BEFORE_VER: u32 = 1 << 30;
const FACE_VER: u32 = 1 << 29;

/// Hai bản này (ảnh, bản) là ảnh trước và ảnh sau của cùng một ảnh.
pub fn pair(a: (u32, u32), b: (u32, u32)) -> bool {
    let was = |v: u32| v & (BEFORE_VER | FACE_VER) > 0;
    a.0 == b.0 && was(a.1) != was(b.1)
}

pub static BEFORE: GlobalSignal<bool> = Signal::global(|| false);
/// Trước và sau cùng lúc: 0 không, 1 trái phải, 2 trên dưới, 3 chia đôi.
pub static SPLIT: GlobalSignal<u8> = Signal::global(|| 0);
/// Báo cháy sáng (đỏ) và mất vùng tối (xanh).
pub static BURNT: GlobalSignal<u8> = Signal::global(|| 0);

/// Công cụ đang cầm ở Develop (desk/tools.rs).
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Tool {
    None,
    Crop,
    Pipette, // ống hút cân bằng trắng
    Spot,
    Eye,
    Mask,
    Shape,
    Rub,     // cọ tẩy ở tab Retouch
    Lines,   // Upright Guided: kẻ các đường phải thẳng
    Pull(u8), // kéo trên ảnh: 0 Hue, 1 Saturation, 2 Luminance, 3 Tone Curve
}

pub static TOOL: GlobalSignal<Tool> = Signal::global(|| Tool::None);

/// Các ảnh đang hiện, đúng thứ tự trên lưới.
pub fn shown() -> Vec<u32> {
    listed(None)
}

/// also: ảnh luôn có mặt, dù bộ lọc đang giấu nó.
fn listed(also: Option<u32>) -> Vec<u32> {
    let (all, show, find) = (PHOTOS.read(), *SHOW.read(), FIND.read().to_lowercase());
    let (least, tint) = (*LEAST.read(), *HUE.read());
    let (open, every) = (PILES.read(), *ALL_PILES.read());
    let mut v: Vec<&Photo> = all.iter().filter(|p| also == Some(p.id) || (p.pile == 0 || p.head || every || open.contains(&p.pile)) && show.takes(p) && p.stars >= least && (tint == 0 || p.label == tint) && (find.is_empty() || p.name.to_lowercase().contains(&find))).collect();
    let (moments, plain) = (WANT.read().on, *ORIGIN.read());
    let score = |p: &Photo| p.report.as_ref().map_or(-1e9, |r| r.score() + if moments { bonus(p.moment.filter(|_| !plain)) } else { 0.0 });
    match *SORT.read() {
        Sort::Taken => v.sort_by(|a, b| (a.date(), &a.name, a.id).cmp(&(b.date(), &b.name, b.id))),
        Sort::Newest => v.sort_by(|a, b| (b.date(), &b.name, b.id).cmp(&(a.date(), &a.name, a.id))),
        Sort::Name => v.sort_by(|a, b| (&a.name, a.id).cmp(&(&b.name, b.id))),
        Sort::Best => v.sort_by(|a, b| score(b).total_cmp(&score(a))),
    }
    v.iter().map(|p| p.id).collect()
}

pub fn photo(id: u32) -> Option<Photo> {
    PHOTOS.read().iter().find(|p| p.id == id).cloned()
}

pub fn current() -> Option<Photo> {
    NOW.read().and_then(photo)
}

/// Các ảnh mà một lệnh (cờ, sao, preset, Auto, dán, Reset...) áp vào. Lưới, Develop, Retouch: mọi ảnh đang chọn, như bản 1.x. Culling xem lớn: ảnh đang xem.
/// Lưới không chọn gì thì trên điện thoại là mọi ảnh đang hiện.
pub fn targets() -> Vec<u32> {
    let (p, now, page) = (PICKED.read(), *NOW.read(), *PAGE.read());
    if page != Page::Grid {
        let many = desk() && matches!(page, Page::Develop | Page::Retouch) || *TOGETHER.read();
        return if many && p.len() > 1 && now.is_some_and(|n| p.contains(&n)) { p.iter().copied().collect() } else { now.into_iter().collect() };
    }
    if p.is_empty() { if desk() { vec![] } else { shown() } } else { shown().into_iter().filter(|i| p.contains(i)).collect() }
}

/// Các ảnh mà một thanh kéo, một ô tick áp vào: ở Develop, Retouch chỉ ảnh đang xem, bật Auto Sync thì cả nhóm đang chọn.
pub fn hand() -> Vec<u32> {
    if matches!(*PAGE.read(), Page::Develop | Page::Retouch) && !*TOGETHER.read() { NOW.read().into_iter().collect() } else { targets() }
}

pub fn change(ids: &[u32], f: impl Fn(&mut Photo)) {
    PHOTOS.write().iter_mut().filter(|p| ids.contains(&p.id)).for_each(f);
}

/// Chỉ chọn một ảnh, và xem ảnh đó.
pub fn pick(id: u32) {
    *PICKED.write() = BTreeSet::from([id]);
    *NOW.write() = Some(id);
    *ANCHOR.write() = Some(id);
}

/// Ảnh bấm lần trước: Shift + bấm, Shift + mũi tên chọn từ ảnh này.
pub static ANCHOR: GlobalSignal<Option<u32>> = Signal::global(|| None);
/// Các ảnh trong PICKED theo thứ tự được chọn. Quick Sync chép từ ảnh đứng đầu.
pub static ORDER: GlobalSignal<Vec<u32>> = Signal::global(Vec::new);

/// Chọn cả dãy từ ảnh bấm lần trước tới ảnh này.
pub fn reach(id: u32) {
    let v = shown();
    let find = |i: Option<u32>| i.and_then(|n| v.iter().position(|x| *x == n));
    let from = find(ANCHOR.peek().filter(|a| PICKED.peek().contains(a))).or_else(|| find(*NOW.peek()));
    let (Some(from), Some(to)) = (from, find(Some(id))) else { return };
    *ANCHOR.write() = Some(v[from]);
    *PICKED.write() = v[from.min(to)..=from.max(to)].iter().copied().collect();
}

/// Shift + mũi tên: nới hoặc thu dãy đang chọn, xem ảnh ở đầu đang di chuyển.
pub fn stretch(step: isize) {
    let v = shown();
    let Some(at) = NOW.peek().and_then(|n| v.iter().position(|i| *i == n)) else { return walk(step) };
    let to = v[(at as isize + step).clamp(0, v.len() as isize - 1) as usize];
    reach(to);
    *NOW.write() = Some(to);
}

/// Ctrl + bấm: thêm, bớt một ảnh. Đang xem lớn thì luôn còn ít nhất một ảnh.
pub fn also(id: u32) {
    let had = PICKED.peek().contains(&id);
    *ANCHOR.write() = Some(id);
    if !had {
        PICKED.write().insert(id);
        *NOW.write() = Some(id);
    } else if *PAGE.peek() == Page::Grid || PICKED.peek().len() > 1 {
        PICKED.write().remove(&id);
        let next = ORDER.peek().iter().rev().copied().find(|i| PICKED.peek().contains(i)).or_else(|| PICKED.peek().iter().next().copied());
        if *PAGE.peek() == Page::Grid { *NOW.write() = Some(id) } else if *NOW.peek() == Some(id) { *NOW.write() = next }
    }
}

/// Giữ ORDER khớp với PICKED.
pub fn use_order() {
    use_effect(|| {
        let p = PICKED.read();
        let mut o = ORDER.write();
        o.retain(|i| p.contains(i));
        let new: Vec<u32> = p.iter().copied().filter(|i| !o.contains(i)).collect();
        o.extend(new);
    });
}

/// Sang ảnh trước / sau trong danh sách đang hiện.
pub fn walk(step: isize) {
    let v = shown();
    if v.is_empty() {
        return;
    }
    let to = NOW.peek().filter(|_| step != 0).map_or(0, |n| match v.iter().position(|i| *i == n) {
        Some(at) => at as isize + step,
        // ảnh đang xem vừa bị bộ lọc giấu đi (đang hiện Chưa xem mà bấm Tag): đi tiếp từ chỗ của nó, không về đầu dãy
        None => listed(Some(n)).iter().position(|i| *i == n).unwrap_or(0) as isize + step - (step > 0) as isize,
    });
    pick(v[to.clamp(0, v.len() as isize - 1) as usize]);
}

#[cfg(test)]
mod tests {
    use super::*;
    use ces_core::{lens, more::{at, Dial}};

    #[test]
    fn before_lies_on_after() {
        let mut p = Photo { id: 7, ver: 5, ..Default::default() };
        (at(Dial::FixCa)..=at(Dial::CropH)).for_each(|i| p.edit.set(i, 0.25));
        (p.edit.exposure, p.edit.retouch.heal) = (1.0, 40.0);
        let (was, face) = (p.clone().as_before(false), p.clone().as_before(true));
        assert_eq!((lens::stamp(&was.edit), was.edit.crop()), (lens::stamp(&p.edit), p.edit.crop()));
        assert_eq!((was.edit.exposure, was.edit.retouch.on(), face.edit.exposure, face.edit.retouch.on()), (0.0, false, 1.0, false));
        let k = |p: &Photo| (p.id, p.ver);
        assert!(pair(k(&p), k(&was)) && pair(k(&face), k(&p)) && !pair(k(&was), k(&face)) && !pair(k(&p), k(&p)));
        // mục Transform đang tắt bằng công tắc thì ảnh trước cũng không uốn
        let i = ces_core::more::SWITCHES.iter().position(|s| s.0 == "transform").unwrap();
        p.edit[Dial::Off] = (1u32 << i) as f32;
        assert_eq!(lens::stamp(&p.clone().as_before(false).edit), lens::stamp(&p.edit.live()));
    }
}
