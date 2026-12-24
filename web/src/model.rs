//! Ảnh trong phiên làm việc và mọi trạng thái dùng chung của giao diện.
use ces_core::{cull::{Report, Why}, photo::Edit};
use dioxus::prelude::*;
use std::{collections::BTreeSet, rc::Rc};
use web_sys::Blob;

#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub enum Flag {
    #[default]
    None,
    Tag,
    Reject,
}

/// Thông số chụp, để hiện ở cột phải.
#[derive(Clone, PartialEq, Debug, Default)]
pub struct Info {
    pub taken: String,
    pub camera: String,
    pub lens: String,
    pub shutter: String,
    pub aperture: String,
    pub iso: String,
    pub focal: String,
}

#[derive(Clone)]
pub struct Photo {
    pub id: u32,
    pub name: String,
    pub file: Blob,   // ảnh xem được: chính file JPG, hoặc JPG nhúng trong RAW
    pub raw: bool,
    pub turn: u16,    // mã xoay EXIF phải tự áp (chỉ JPG nhúng của RAW)
    pub full: String, // địa chỉ của file, để xem 100 %
    pub thumb: String,
    pub small: Option<Blob>, // ảnh nhỏ chưa chỉnh, để dựng lại ảnh nhỏ sau khi chỉnh
    pub edited: Option<String>,
    pub w: u32,
    pub h: u32,
    pub bytes: f64,
    pub flag: Flag,
    pub stars: u8,
    pub label: u8,
    pub edit: Edit,
    pub skin: Option<Blob>, // vùng da AI tìm được, cho trắng da
    pub no_skin: bool,      // đã thử tìm mà không được
    pub past: Vec<(String, Edit)>, // History: mỗi bước là (tên, thiết lập sau bước đó)
    pub at: usize,
    pub info: Info,
    pub when: f64,                  // giờ chụp, giây; 0: không rõ
    pub report: Option<Rc<Report>>, // AI chấm, None: chưa xem
    pub unread: bool,               // AI không mở được ảnh này
    pub auto: Option<(Why, String)>, // lọc tự động loại vì sao
    pub spare: bool,                // người dùng lấy lại: lọc tự động không đụng tới nữa
}

impl Photo {
    /// Tên để nhớ ảnh này giữa các lần mở trang.
    pub fn key(&self) -> String {
        format!("{}/{}", self.name, self.bytes)
    }

    /// Thiết lập có trắng da mà vùng da chưa tìm.
    pub fn lacks_skin(&self) -> bool {
        self.edit.skin.amt > 0.0 && !self.edit.bw && self.skin.is_none() && !self.no_skin
    }

    /// Đang bị loại, do người dùng hay do lọc tự động.
    pub fn out(&self) -> bool {
        self.flag == Flag::Reject || self.flag == Flag::None && self.auto.is_some()
    }

    /// Ghi một bước vào History; đang ở giữa thì các bước phía sau bị bỏ.
    pub fn step(&mut self, name: &str, e: Edit) {
        if self.past.is_empty() {
            self.past.push(("Mở ảnh".into(), self.edit.clone()));
        }
        self.past.truncate(self.at + 1);
        if self.past.last().is_some_and(|p| p.1 == e) {
            self.edit = e;
            return;
        }
        self.edit = e.clone();
        self.past.push((name.into(), e));
        self.at = self.past.len() - 1;
    }
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Page {
    Cull,
    Loupe,
    Develop,
}

/// Bộ lọc của cột trái.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Show {
    All,
    Tagged,
    Fresh,
    Rejected,
    Why(Why),
    Edited,
    Stars(u8),
    Label(u8),
}

impl Show {
    pub fn takes(self, p: &Photo) -> bool {
        match self {
            Show::All => true,
            Show::Tagged => p.flag == Flag::Tag,
            Show::Fresh => p.flag == Flag::None && !p.out(),
            Show::Rejected => p.out(),
            Show::Why(w) => p.flag == Flag::None && p.auto.as_ref().is_some_and(|a| a.0 == w),
            Show::Edited => !p.edit.is_plain(),
            Show::Stars(n) => p.stars >= n,
            Show::Label(n) => p.label == n,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Sort {
    Taken,
    Name,
    Newest,
    Best,
}

pub static PHOTOS: GlobalSignal<Vec<Photo>> = Signal::global(Vec::new);
pub static PAGE: GlobalSignal<Page> = Signal::global(|| Page::Cull);
pub static SHOW: GlobalSignal<Show> = Signal::global(|| Show::All);
pub static SORT: GlobalSignal<Sort> = Signal::global(|| Sort::Taken);
pub static FIND: GlobalSignal<String> = Signal::global(String::new);
pub static CELL: GlobalSignal<u32> = Signal::global(|| 188);
pub static PICKED: GlobalSignal<BTreeSet<u32>> = Signal::global(BTreeSet::new);
pub static NOW: GlobalSignal<Option<u32>> = Signal::global(|| None); // ảnh đang xem
pub static BUSY: GlobalSignal<Option<(String, usize, usize)>> = Signal::global(|| None); // việc nền: tên, xong, tổng
pub static NOTE: GlobalSignal<String> = Signal::global(String::new);
pub static CLIP: GlobalSignal<Option<Edit>> = Signal::global(|| None);
pub static BEFORE: GlobalSignal<bool> = Signal::global(|| false);

/// Các ảnh đang hiện, đúng thứ tự trên lưới.
pub fn shown() -> Vec<u32> {
    let (all, show, find) = (PHOTOS.read(), *SHOW.read(), FIND.read().to_lowercase());
    let mut v: Vec<&Photo> = all.iter().filter(|p| show.takes(p) && (find.is_empty() || p.name.to_lowercase().contains(&find))).collect();
    match *SORT.read() {
        Sort::Name => v.sort_by(|a, b| a.name.cmp(&b.name)),
        Sort::Taken => v.sort_by(|a, b| (&a.info.taken, &a.name).cmp(&(&b.info.taken, &b.name))),
        Sort::Best => v.sort_by(|a, b| b.report.as_ref().map(|r| r.score()).unwrap_or(-1e9).total_cmp(&a.report.as_ref().map(|r| r.score()).unwrap_or(-1e9))),
        Sort::Newest => v.sort_by(|a, b| (&b.info.taken, &b.name).cmp(&(&a.info.taken, &a.name))),
    }
    v.iter().map(|p| p.id).collect()
}

pub fn photo(id: u32) -> Option<Photo> {
    PHOTOS.read().iter().find(|p| p.id == id).cloned()
}

pub fn current() -> Option<Photo> {
    NOW.read().and_then(photo)
}

/// Các ảnh mà một lệnh áp vào: ảnh đang chọn, không chọn gì thì ảnh đang xem.
pub fn targets() -> Vec<u32> {
    let p = PICKED.read();
    if *PAGE.read() == Page::Cull && !p.is_empty() {
        p.iter().copied().collect()
    } else {
        NOW.read().iter().copied().collect()
    }
}

pub fn change(ids: &[u32], f: impl Fn(&mut Photo)) {
    PHOTOS.write().iter_mut().filter(|p| ids.contains(&p.id)).for_each(f);
}

pub fn pick(id: u32) {
    *PICKED.write() = BTreeSet::from([id]);
    *NOW.write() = Some(id);
}

/// Sang ảnh trước / sau trong danh sách đang hiện.
pub fn walk(step: isize) {
    let v = shown();
    if v.is_empty() {
        return;
    }
    let at = NOW.read().and_then(|n| v.iter().position(|i| *i == n));
    let next = at.map_or(0, |a| (a as isize + step).clamp(0, v.len() as isize - 1) as usize);
    pick(v[next]);
}

pub const LABELS: [(&str, &str); 6] = [("Không nhãn", ""), ("Đỏ", "#e5484d"), ("Vàng", "#f0b429"), ("Xanh lá", "#46a758"), ("Xanh dương", "#3e8ee6"), ("Tím", "#9a6ce0")];
