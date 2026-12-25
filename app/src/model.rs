//! Ảnh trong phiên làm việc và mọi trạng thái dùng chung của giao diện.
use ces_core::{cull::{Report, Why}, photo::Edit};
use dioxus::prelude::*;
use std::{collections::BTreeSet, sync::Arc};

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
    pub name: String,
    pub ext: String,
    pub raw: bool,
    pub turn: u16, // mã xoay EXIF
    pub w: u32,    // cỡ khi đã đứng thẳng
    pub h: u32,
    pub bytes: u64,
    pub info: Info,
    pub when: f64,
    pub flag: Flag,
    pub stars: u8,
    pub edit: Edit,
    pub skin: Skin,
    pub past: Vec<(String, Edit)>, // History: mỗi bước là (tên, thiết lập sau bước đó)
    pub at: usize,
    pub ver: u32,                    // tăng mỗi khi ảnh nhỏ được dựng lại
    pub report: Option<Arc<Report>>, // AI chấm, None: chưa xem
    pub unread: bool,                // AI không mở được ảnh này
    pub auto: Option<(Why, String)>, // lọc tự động loại vì sao
    pub spare: bool,                 // người dùng lấy lại: lọc tự động không đụng tới nữa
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

    pub fn ratio(&self) -> f32 {
        self.w.max(1) as f32 / self.h.max(1) as f32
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
}

/// Tấm trượt lên từ cạnh dưới.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Sheet {
    Filter,
    Export,
    More,
    About,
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
        }
    }
}

pub static PHOTOS: GlobalSignal<Vec<Photo>> = Signal::global(Vec::new);
pub static PAGE: GlobalSignal<Page> = Signal::global(|| Page::Grid);
pub static SHEET: GlobalSignal<Option<Sheet>> = Signal::global(|| None);
pub static SHOW: GlobalSignal<Show> = Signal::global(|| Show::All);
/// Đang ở chế độ chọn nhiều ảnh trên lưới.
pub static CHOOSING: GlobalSignal<bool> = Signal::global(|| false);
pub static PICKED: GlobalSignal<BTreeSet<u32>> = Signal::global(BTreeSet::new);
pub static NOW: GlobalSignal<Option<u32>> = Signal::global(|| None); // ảnh đang xem
pub static BUSY: GlobalSignal<Option<(String, usize, usize)>> = Signal::global(|| None); // việc nền: tên, xong, tổng
/// AI đang tìm vùng da ở nền: đã xong, tổng. Không khoá nút nào.
pub static HUNT: GlobalSignal<Option<(usize, usize)>> = Signal::global(|| None);
pub static NOTE: GlobalSignal<String> = Signal::global(String::new);
pub static CLIP: GlobalSignal<Option<Edit>> = Signal::global(|| None);
pub static BEFORE: GlobalSignal<bool> = Signal::global(|| false);

/// Các ảnh đang hiện, theo giờ chụp.
pub fn shown() -> Vec<u32> {
    let (all, show) = (PHOTOS.read(), *SHOW.read());
    let mut v: Vec<&Photo> = all.iter().filter(|p| show.takes(p)).collect();
    v.sort_by(|a, b| (&a.info.taken, &a.name, a.id).cmp(&(&b.info.taken, &b.name, b.id)));
    v.iter().map(|p| p.id).collect()
}

pub fn photo(id: u32) -> Option<Photo> {
    PHOTOS.read().iter().find(|p| p.id == id).cloned()
}

pub fn current() -> Option<Photo> {
    NOW.read().and_then(photo)
}

/// Các ảnh mà một lệnh áp vào. Ngoài lưới: các ảnh đã chọn, không chọn gì thì mọi ảnh đang hiện. Đang xem một ảnh: ảnh đó.
pub fn targets() -> Vec<u32> {
    if *PAGE.read() != Page::Grid {
        return NOW.read().iter().copied().collect();
    }
    let p = PICKED.read();
    if p.is_empty() { shown() } else { shown().into_iter().filter(|i| p.contains(i)).collect() }
}

pub fn change(ids: &[u32], f: impl Fn(&mut Photo)) {
    PHOTOS.write().iter_mut().filter(|p| ids.contains(&p.id)).for_each(f);
}
