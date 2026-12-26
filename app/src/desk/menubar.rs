//! Thanh menu của Develop (xếp như Lightroom Classic) và của Retouch, Export, cùng các mục và phím với bản 1.x. Menu bấm chuột phải cũng dùng khung ở đây.
//! Mỗi menu được dựng lại lúc mở nên dấu tích, mục mờ luôn đúng. Mục có phím thì chạy đúng việc của phím đó (keys.rs).
use super::{cull, export, fuse::{self, Fuse}, go as page, home, js, keys, library, local, menu, room, second, tether, tools, tour};
use crate::{acts, dials::seen, folder, model::*, preset, settings::{is_open, set_open, tweak, SETTINGS}, ship};
use ces_core::{local::Kind, more::Dial};
use dioxus::prelude::*;
use std::rc::Rc;

#[derive(Clone)]
pub struct Item {
    text: String,
    key: &'static str,
    tick: Option<bool>,
    able: bool,
    run: Rc<dyn Fn()>,
}

#[derive(Clone)]
pub enum Entry {
    Line,
    Do(Item),
    Sub(String, Vec<Entry>),
}

impl PartialEq for Entry {
    fn eq(&self, _: &Self) -> bool {
        false
    }
}

pub fn line() -> Entry {
    Entry::Line
}

/// Một việc riêng của menu. key: phím ghi ở cuối dòng.
pub fn act(text: impl Into<String>, key: &'static str, able: bool, run: impl Fn() + 'static) -> Entry {
    Entry::Do(Item { text: text.into(), key, tick: None, able, run: Rc::new(run) })
}

pub fn tick(text: impl Into<String>, key: &'static str, on: bool, run: impl Fn() + 'static) -> Entry {
    Entry::Do(Item { text: text.into(), key, tick: Some(on), able: true, run: Rc::new(run) })
}

/// Việc của một phím tắt.
pub fn go(text: impl Into<String>, key: &'static str) -> Entry {
    debug_assert!(keys::does(key), "{key} không có việc");
    act(text, key, true, move || keys::press(key))
}

fn on(text: &str, key: &'static str, on: bool) -> Entry {
    debug_assert!(keys::does(key), "{key} không có việc");
    tick(text, key, on, move || keys::press(key))
}

fn sub(text: impl Into<String>, list: Vec<Entry>) -> Entry {
    Entry::Sub(text.into(), list)
}

/// Việc trong menu của app (menu.rs).
fn old(text: &'static str, id: &'static str) -> Entry {
    act(text, menu::hint(id), menu::able(id), move || menu::run(id))
}

fn sheet(text: &'static str, key: &'static str, s: Sheet) -> Entry {
    act(text, key, true, move || *SHEET.write() = Some(s))
}

/// Đang mở: menu thứ mấy của thanh menu (None: menu chuột phải), và nội dung.
static OPEN: GlobalSignal<Option<(Option<usize>, Vec<Entry>)>> = Signal::global(|| None);

/// Mở một menu ngay chỗ con trỏ.
pub fn open_at(list: Vec<Entry>) {
    *OPEN.write() = Some((None, list));
}

pub fn close() -> bool {
    OPEN.write().take().is_some()
}

fn stars(n: u8) -> String {
    if n == 0 { "Không sao".into() } else { "★".repeat(n as usize) }
}

const RIGHT: [(&str, &str, &str); 9] = [("Basic", "basic", "Ctrl+1"), ("Tone Curve", "curve", "Ctrl+2"), ("Color Mixer", "mixer", "Ctrl+3"), ("Color Grading", "grading", "Ctrl+4"), ("Detail", "detail", "Ctrl+5"),
    ("Lens Corrections", "lens", "Ctrl+6"), ("Transform", "transform", "Ctrl+7"), ("Effects", "effects", "Ctrl+8"), ("Calibration", "calibration", "Ctrl+9")];
const LEFT: [(&str, &str, &str); 4] = [("Navigator", "nav", "Ctrl+Shift+0"), ("Presets", "presets", "Ctrl+Shift+1"), ("Snapshots", "snaps", "Ctrl+Shift+2"), ("History", "history", "Ctrl+Shift+3")];

/// Bấm chuột phải lên tên một mục gập mở: Solo Mode, mở hết, đóng hết của cột đó.
pub fn panel_menu(id: &str) {
    let of = |v: &[(&str, &'static str, &str)]| -> Vec<&'static str> { v.iter().map(|p| p.1).collect() };
    let list = if LEFT.iter().any(|p| p.1 == id) { of(&LEFT) } else if RIGHT.iter().any(|p| p.1 == id) { of(&RIGHT) } else { vec!["heal", "burn", "volume", "teeth", "skin"] };
    let (a, b) = (list.clone(), list);
    open_at(vec![
        tick("Solo Mode (mở mục này thì đóng các mục khác)", "", SETTINGS.peek().solo, || tweak(|s| s.solo = !s.solo)),
        line(),
        act("Mở tất cả", "", true, move || a.iter().for_each(|i| set_open(i, true))),
        act("Đóng tất cả", "", true, move || b.iter().for_each(|i| set_open(i, false))),
    ]);
}

/// Mở, đóng một mục; Solo Mode thì đóng các mục khác cùng cột.
pub fn turn(id: &'static str) {
    let open = !is_open(id);
    if open && SETTINGS.peek().solo {
        let col: &[(&str, &str, &str)] = if LEFT.iter().any(|p| p.1 == id) { &LEFT } else if RIGHT.iter().any(|p| p.1 == id) { &RIGHT } else { &[] };
        col.iter().filter(|p| p.1 != id).for_each(|p| set_open(p.1, false));
    }
    set_open(id, open);
}

// ------------------------------------------------------------ các danh sách đổi theo lúc
fn by_preset() -> Vec<Entry> {
    let s = SETTINGS.peek();
    let list: Vec<(String, ship::Out)> = ship::builtin(&s.out).into_iter().map(|(n, o)| (n.to_string(), o)).chain(s.out_mine.iter().cloned()).collect();
    let mut v: Vec<Entry> = list.into_iter().map(|(n, o)| act(n, "", true, move || export::to(targets(), o.clone()))).collect();
    if v.len() > 4 { v.insert(4, line()) }
    v
}

fn collections() -> Vec<Entry> {
    let all = acts::collections();
    if all.is_empty() { return vec![act("(chưa có)", "", false, || ())] }
    let now = *SHOW.peek();
    let mut v: Vec<Entry> = all.iter().map(|(n, c)| { let id = mark_of(n); tick(format!("{n}  ({c})"), "", now == Show::Col(id), move || *SHOW.write() = if *SHOW.peek() == Show::Col(id) { Show::All } else { Show::Col(id) }) }).collect();
    v.extend([line(), sub("Xoá một bộ sưu tập", all.into_keys().map(|n| act(n.clone(), "", true, move || acts::scatter(&n))).collect())]);
    v
}

fn filters() -> Vec<Entry> {
    let (show, least, hue) = (*SHOW.peek(), *LEAST.peek(), *HUE.peek());
    let one = |n: &str, s: Show| tick(n, "", show == s, move || { let now = *SHOW.peek(); *SHOW.write() = if now == s { Show::All } else { s } });
    vec![
        on("Dùng bộ lọc", "Ctrl+L", cull::filtering()), line(),
        sub("Theo cờ", vec![one("Đã Tag", Show::Tagged), one("Không cờ", Show::Fresh), one("Bị loại", Show::Rejected)]),
        sub("Theo sao", (0..=5).map(|i| tick(if i == 0 { "Mọi ảnh".into() } else { format!("Từ {} trở lên", stars(i)) }, "", least == i, move || *LEAST.write() = i)).collect()),
        sub("Theo nhãn màu", (0..=5u8).map(|i| tick(if i == 0 { "Mọi ảnh" } else { LABELS[i as usize].0 }, "", hue == i, move || *HUE.write() = i)).collect()),
        sub("Theo tình trạng", vec![one("Tất cả", Show::All), one("Đã chỉnh", Show::Edited), one("Quick Collection", Show::Quick)]), line(),
        act("Xoá mọi bộ lọc", "", true, cull::clear_filters),
    ]
}

fn recent_dirs() -> Vec<Entry> {
    let v = SETTINGS.peek().recent.clone();
    if v.is_empty() { return vec![act("(chưa có)", "", false, || ())] }
    v.into_iter().take(12).map(|d| { let p = std::path::PathBuf::from(&d); act(d, "", p.is_dir(), move || folder::open(p.clone())) }).collect()
}

fn select_by() -> [Entry; 2] {
    [sub("Chọn theo số sao", (0..=5).map(|i| act(stars(i), "", true, move || acts::select(|p| p.stars == i))).collect()),
     sub("Chọn theo nhãn màu", (0..=5u8).map(|i| act(if i == 0 { "Không" } else { LABELS[i as usize].0 }, "", true, move || acts::select(|p| p.label == i))).collect())]
}

fn rating() -> [Entry; 2] {
    const N: [&str; 6] = ["0", "1", "2", "3", "4", "5"];
    [sub("Đánh sao", (0..=5u8).map(|i| go(stars(i), N[i as usize])).collect()),
     sub("Nhãn màu", vec![go("Không", "`"), go("Đỏ", "6"), go("Vàng", "7"), go("Xanh lá", "8"), go("Xanh dương", "9"), act("Tím", "", true, || acts::label_to(5))])]
}

fn all_piles(open: bool) {
    *ALL_PILES.write() = open;
    PILES.write().clear();
}

fn merge(many: bool) -> Entry {
    sub("Ghép ảnh (Photo Merge)", vec![act("HDR...", "Ctrl+H", many, || fuse::ask(Fuse::Hdr)), act("Panorama...", if *PAGE.peek() == Page::Develop { "Ctrl+M" } else { "" }, many, || fuse::ask(Fuse::Pano)), act("HDR Panorama...", "", many, || fuse::ask(Fuse::HdrPano))])
}

fn tabs() -> Vec<Entry> {
    let now = *PAGE.peek();
    vec![on("Culling", "G", matches!(now, Page::Grid | Page::View)), on("Develop", "D", now == Page::Develop), on("Retouch", "Ctrl+Alt+3", now == Page::Retouch), on("Export", "Ctrl+Alt+4", now == Page::Export)]
}

fn help() -> Vec<Entry> {
    vec![go("Trợ lý: hỏi, chỉ chỗ, làm giúp", "F2"), go("Phím tắt", "Ctrl+/"), sheet("Learn: học từng công cụ...", "", Sheet::Learn), act("Hướng dẫn nhanh cho tab này", "", true, tour::here), line(),
        go("Sách hướng dẫn đầy đủ", "F1"), sheet("Tài khoản...", "", Sheet::Account), sheet("Giới thiệu CES Studio...", "", Sheet::About)]
}

// ------------------------------------------------------------ Develop
const DEVELOP: [&str; 9] = ["File", "Edit", "Develop", "Photo", "Settings", "Tools", "View", "Window", "Help"];
const OTHER: [&str; 6] = ["File", "Edit", "Image", "View", "Tools", "Help"];

fn develop(i: usize) -> Vec<Entry> {
    let (n, tool, e) = (PICKED.peek().len(), *TOOL.peek(), seen());
    let (many, quick, shoot) = (n > 1, PHOTOS.peek().iter().any(|p| p.quick), tether::on());
    let hold = |t: Tool, name: &str, key: &'static str| if key.is_empty() { tick(name, "", tool == t, move || tools::toggle(t)) } else { on(name, key, tool == t) };
    match i {
        0 => vec![
            sub("Tethered Capture (nhận ảnh thẳng từ máy)", vec![act("Bắt đầu...", "", !shoot, tether::ask), act("Dừng", "", shoot, tether::stop), act("Hiện / ẩn thanh tether", "Ctrl+T", shoot, tether::ask)]), line(),
            act("Nhập profile và preset (Lightroom, LUT)...", "", true, || library::choose(false)), sheet("Thêm preset từ mạng (Get more)...", "", Sheet::GetMore), line(),
            go("Xuất...", "Ctrl+Alt+X"), go("Xuất theo thiết lập lần trước", "Ctrl+Shift+E"), sub("Xuất theo preset", by_preset()), go("Lưu ảnh thành...", "Ctrl+S"), line(),
            on("Hiện Quick Collection", "Ctrl+B", *SHOW.peek() == Show::Quick), act("Lưu Quick Collection thành bộ sưu tập...", "Ctrl+Alt+B", quick, || keys::press("Ctrl+Alt+B")), act("Bỏ hết ảnh khỏi Quick Collection", "Ctrl+Shift+B", quick, acts::clear_quick),
            sub("Bộ sưu tập đã lưu", collections()), line(),
            sub("Lọc ảnh (Library Filters)", filters()), line(),
            go("In ảnh, thiết lập trang in...", "Ctrl+P"), line(), go("Thoát", "Ctrl+Q"),
        ],
        1 => {
            let mut v = vec![go("Undo", "Ctrl+Z"), go("Redo", "Ctrl+Shift+Z"), line(), go("Chọn tất cả", "Ctrl+A"), go("Bỏ chọn, chỉ giữ ảnh đang xem", "Ctrl+Shift+A"), old("Đảo vùng chọn", "invert"), old("Chọn ảnh đã Tag", "tagged")];
            v.extend(select_by());
            v.extend([line(), go("Cài đặt...", "Ctrl+,")]);
            v
        }
        2 => vec![go("Preset mới...", "Ctrl+Shift+N"), go("Snapshot mới...", "Ctrl+N"), line(),
            act("Lưu thiết lập hiện tại làm preset tự áp khi nhập...", "", true, || { library::FOR_NEW.write().replace(preset::MINE.peek().iter().map(|p| p.key()).collect()); library::new() }), line(),
            act("Xoá History của ảnh này", "", true, super::left::forget)],
        3 => {
            let mut v = vec![go("Đưa vào / bỏ khỏi Quick Collection", "B"), line(), go("Mở bằng app khác...", "Ctrl+E"), go("Mở bản đã chỉnh bằng app khác...", "Ctrl+Alt+E"), merge(many),
                sub("Stack (ảnh trùng)", vec![go("Mở / gộp stack", "S"), act("Mở tất cả stack", "", true, || all_piles(true)), act("Gộp tất cả stack", "", true, || all_piles(false))]), line(),
                sub("Cờ", vec![go("Chọn (Pick / Tag)", "P"), go("Bỏ cờ", "U"), go("Loại (Reject)", "X")])];
            v.extend(rating());
            v.extend([line(), old("Caption và thông tin ảnh...", "caption"), go("Mở thư mục chứa ảnh", "Ctrl+R"), go("Chép / chuyển ảnh sang thư mục...", "Ctrl+Y"), line(), go("Xoá ảnh đang chọn...", "Ctrl+Delete"), old("Xoá ảnh bị loại...", "trash_out")]);
            v
        }
        4 => vec![
            go("Copy Settings...", "Ctrl+Shift+C"), act("Paste Settings", "Ctrl+Shift+V", CLIP.peek().is_some(), acts::paste), go("Paste thiết lập của ảnh trước", "Ctrl+Alt+V"), line(),
            act("Sync Settings...", "Ctrl+Shift+S", many, || keys::press("Ctrl+Shift+S")), act("Quick Sync: ảnh chọn trước sang ảnh chọn sau...", "Ctrl+Alt+S", many, || keys::press("Ctrl+Alt+S")), act("Đồng bộ màu theo ảnh đang xem (bù từng góc máy)", "Ctrl+Alt+M", many, || keys::press("Ctrl+Alt+M")),
            tick("Auto Sync", "", *TOGETHER.peek(), || { let now = *TOGETHER.peek(); *TOGETHER.write() = !now }), line(),
            go("FULL AUTO (nháy, tone, màu, da, nhiễu)", "Ctrl+Alt+U"), tick("Auto trắng da", "", e.skin.amt > 0.0, super::develop::auto_skin), go("Auto Tone", "Ctrl+U"), go("Auto White Balance", "Ctrl+Shift+U"),
            act("Cân sáng các ảnh theo ảnh đang xem (Match Total Exposures)", "Ctrl+Alt+Shift+M", many, acts::match_light), on("Đổi sang đen trắng / màu", "V", e.bw), line(),
            sub("Bỏ riêng", vec![
                go("Crop và góc xoay", "Ctrl+Alt+R"),
                act("Vết sửa (Spot Removal)", "", !e.local.spots.is_empty(), || room::drop_part("Bỏ vết sửa", |e| e.local.spots.clear())),
                act("Mắt đỏ", "", !e.local.eyes.is_empty(), || room::drop_part("Bỏ sửa mắt đỏ", |e| e.local.eyes.clear())),
                act("Mask", "", !e.local.masks.is_empty(), || room::drop_part("Bỏ mask", |e| e.local.masks.clear())),
                act("Nắn dáng", "", e.local.shape.on(), || room::drop_part("Bỏ nắn dáng", |e| e.local.shape = Default::default())),
                act("Transform", "", true, || room::drop_part("Bỏ Transform", |e| { let turn = e[Dial::Rotate]; super::panels::blank(e, "transform"); e[Dial::Rotate] = turn })),
            ]),
            go("Reset mọi thiết lập", "Ctrl+Shift+R"),
        ],
        5 => vec![
            hold(Tool::Crop, "Crop", "R"), hold(Tool::Spot, "Spot Removal", "Q"), hold(Tool::Eye, "Red Eye", ""), hold(Tool::Mask, "Masking", "Shift+W"), hold(Tool::Shape, "Nắn dáng (bóp mặt, chỉnh form)", ""),
            sub("Mask mới", vec![act("Chủ thể", "", true, || local::region(Kind::Subject)), act("Nền", "", true, || local::region(Kind::Back)), act("Da", "", true, || local::region(Kind::Skin)), act("Răng", "", true, || local::region(Kind::Teeth)), line(),
                go("Linear Gradient", "M"), go("Radial Gradient", "Shift+M"), go("Brush", "K")]), line(),
            sub("Kéo trên ảnh (Targeted Adjustment)", vec![on("Hue", "Ctrl+Alt+Shift+H", tool == Tool::Pull(0)), on("Saturation", "Ctrl+Alt+Shift+S", tool == Tool::Pull(1)), on("Luminance", "Ctrl+Alt+Shift+L", tool == Tool::Pull(2)), go("Tắt", "Ctrl+Alt+Shift+N")]),
            on("Hút màu cân bằng trắng", "W", tool == Tool::Pipette), line(), go("Hiện vùng mask", "O"), on("Hiện điểm sửa trên ảnh", "H", *local::PINS.peek() != 2),
        ],
        6 => {
            let mut v = tabs();
            v.extend([line(), sub("Trước / Sau", room::views()), line(), go("Phóng to", "Ctrl+="), go("Thu nhỏ", "Ctrl+-"), go("Vừa khung / 1:1", "Z"), line(), on("Báo cháy sáng, mất vùng tối", "J", *BURNT.peek() == 3),
                tick("Vectorscope", "", SETTINGS.peek().vector.show, || tweak(|s| s.vector.show = !s.vector.show)), go("Tối đèn (Lights Out)", "L"), line(), on("Dùng bộ lọc ảnh", "Ctrl+L", cull::filtering())]);
            v
        }
        7 => {
            let side = |v: &[(&'static str, &'static str, &'static str)]| -> Vec<Entry> { v.iter().map(|(n, id, k)| on(n, k, is_open(id))).collect() };
            let mut right = side(&RIGHT);
            right.extend([line(), go("Thu gọn tất cả", "Ctrl+0")]);
            vec![sub("Panel bên phải", right), sub("Panel bên trái", side(&LEFT)), go("Ẩn / hiện hai cột bên", "Tab"), go("Ẩn / hiện mọi panel", "Shift+Tab"), line(), go("Chỉ xem ảnh, toàn màn hình", "F"), go("Toàn màn hình (ẩn thanh hệ thống)", "F11"),
                on("Cửa sổ xem ảnh riêng (màn hình thứ hai)", "Ctrl+F11", *second::OPEN.peek())]
        }
        _ => help(),
    }
}

// ------------------------------------------------------------ Retouch, Export
fn other(i: usize) -> Vec<Entry> {
    let many = PICKED.peek().len() > 1;
    match i {
        0 => vec![
            act("Mở thư mục làm việc...", "Ctrl+O", true, home::ask), sub("Mở gần đây", recent_dirs()), go("Đóng thư mục", "Ctrl+W"), line(),
            go("Ingest (chép từ thẻ nhớ)...", "Ctrl+G"), old("Live Ingest...", "live"), old("Máy ảnh gửi ảnh qua Wi-Fi (FTP)...", "ftp_cam"), old("Nhận ảnh từ máy chủ FTP...", "ftp_get"), go("Trình chiếu ảnh (Live Slide Show)...", "Ctrl+Alt+L"), line(),
            old("Đổi tên ảnh...", "rename"), old("Chép ảnh sang thư mục...", "copy"), old("Chuyển ảnh sang thư mục...", "move"), old("Hoàn tác đổi tên / chuyển ảnh", "undo_file"), old("Xoá ảnh đang chọn...", "trash"), old("Xoá ảnh bị loại...", "trash_out"),
            old("Lưu ảnh thành...", "save_as"), old("Mở bằng app khác...", "outside"), line(),
            old("Gửi ảnh lên máy chủ FTP...", "ftp_up"), go("Xuất... (tab Export)", "Ctrl+Alt+X"), go("Xuất theo thiết lập lần trước", "Ctrl+Shift+E"), go("Xuất tất cả ảnh đã Tag", "Ctrl+Alt+Shift+X"), line(),
            act("Nhập preset Lightroom...", "", true, || library::choose(false)), act("Đọc thiết lập Lightroom kèm ảnh", "", true, library::from_photos), line(),
            old("In ảnh, thiết lập trang in...", "print"), line(), go("Thoát", "Ctrl+Q"),
        ],
        1 => {
            let mut v = vec![go("Chọn tất cả", "Ctrl+A"), go("Bỏ chọn", "Ctrl+Shift+A"), old("Chọn các ảnh đã Tag", "tagged"), old("Đảo vùng chọn", "invert")];
            v.extend(select_by());
            v.extend([line(), sheet("Copy thiết lập chỉnh màu...", "Ctrl+Shift+C", Sheet::Sync(false)), act("Paste thiết lập", "Ctrl+Shift+V", CLIP.peek().is_some(), acts::paste), act("Quick Sync: ảnh chọn trước sang ảnh chọn sau...", "Ctrl+Alt+S", many, || *SHEET.write() = Some(Sheet::QuickSync)),
                act("Đồng bộ màu theo ảnh đang xem (bù từng góc máy)", "Ctrl+Alt+M", many, crate::tones::together), line(), go("Cài đặt...", "Ctrl+,")]);
            v
        }
        2 => {
            let mut v = vec![merge(many), sub("Stack (ảnh trùng)", vec![act("Mở / gộp stack", "S", true, acts::flip_pile), act("Stack các ảnh đang chọn", "", many, acts::pile), act("Unstack (tách stack)", "", true, acts::unpile), line(), act("Mở tất cả stack", "", true, || all_piles(true)), act("Gộp tất cả stack", "", true, || all_piles(false))]), line(),
                act("Tag / bỏ Tag", "T", true, || acts::flag(Flag::Tag)), act("Loại / bỏ loại", "X", true, || acts::flag(Flag::Reject))];
            v.extend([sub("Đánh sao", (0..=5u8).map(|i| act(stars(i), "", true, move || acts::stars_to(i))).collect()), sub("Nhãn màu", (0..=5u8).map(|i| act(if i == 0 { "Không" } else { LABELS[i as usize].0 }, "", true, move || acts::label_to(i))).collect()), line(),
                old("Caption và thông tin ảnh...", "caption"), line(), act("Crop thủ công", "", true, || { page(Page::Develop); tools::hold(Tool::Crop) }), act("Xoá crop", "", true, tools::uncrop), line(), old("Tự sang ảnh kế sau khi Tag / Loại / chấm sao", "next")]);
            v
        }
        3 => {
            let mut v = tabs();
            v.extend([line(), act("Xem ảnh lớn", "", true, || page(Page::View)), on("Cửa sổ xem ảnh riêng (màn hình thứ hai)", "Ctrl+F11", *second::OPEN.peek()), line(),
                tick("Vectorscope", "", SETTINGS.peek().vector.face, || tweak(|s| s.vector.face = !s.vector.face)), go("Toàn màn hình (ẩn thanh hệ thống)", "F11")]);
            v
        }
        4 => vec![act("Smart Deflicker: dò nháy đèn mọi ảnh trong thư mục", "", BUSY.peek().is_none(), crate::flick::scan), go("Lọc hỗ trợ (mặt, độ nét, mắt, ảnh lặp)", "Ctrl+Alt+C"), sheet("Sửa watermark...", "", Sheet::Mark), sheet("Hồ sơ AI đã học...", "", Sheet::Habits), line(),
            old("Cài đặt FTP...", "ftp_up"), go("Cài đặt...", "Ctrl+,")],
        _ => help(),
    }
}

fn names() -> &'static [&'static str] {
    if *PAGE.read() == Page::Develop { &DEVELOP } else { &OTHER }
}

fn show(i: usize) {
    let list = if *PAGE.peek() == Page::Develop { develop(i) } else { other(i) };
    *OPEN.write() = Some((Some(i), list));
}

/// Alt + chữ đầu của tên menu.
pub fn open(k: &str) {
    if let Some(i) = names().iter().position(|n| n.starts_with(&k[4..])) { show(i) }
}

/// Mũi tên trái, phải khi đang mở: sang menu bên cạnh.
pub fn aside(d: isize) {
    let at = OPEN.peek().as_ref().and_then(|o| o.0);
    if let Some(i) = at { let n = names().len(); show((i + n).wrapping_add_signed(d) % n) }
}

#[component]
pub fn MenuBar() -> Element {
    let at = OPEN.read().as_ref().and_then(|o| o.0);
    rsx! {
        div { class: "menubar", role: "menubar",
            for (i, n) in names().iter().enumerate() {
                button { key: "{n}", class: if at == Some(i) { "on" }, role: "menuitem", "aria-haspopup": "true", "aria-expanded": at == Some(i), "data-bar": "{i}",
                    onclick: move |_| if at == Some(i) { close(); } else { show(i) },
                    onmouseenter: move |_| if OPEN.peek().as_ref().is_some_and(|o| o.0.is_some_and(|k| k != i)) { show(i) },
                    u { {&n[..1]} } {&n[1..]} }
            }
        }
    }
}

/// Menu đang mở, nằm trên mọi thứ.
#[component]
pub fn Open() -> Element {
    use_effect(|| if OPEN.read().is_some() { js("requestAnimationFrame(cesDrop)".into()) });
    let Some((at, list)) = OPEN.read().clone() else { return rsx! {} };
    rsx! {
        div { class: "veil clear", onmousedown: |_| { close(); }, oncontextmenu: |e| e.prevent_default() }
        div { class: "drop", id: "drop", role: "menu", "data-bar": at.map(|i| i.to_string()), List { list } }
    }
}

#[component]
fn List(list: Vec<Entry>) -> Element {
    rsx! {
        for (i, e) in list.into_iter().enumerate() {
            match e {
                Entry::Line => rsx! { hr { key: "{i}" } },
                Entry::Do(a) => { let run = a.run.clone(); rsx! {
                    button { key: "{i}", role: if a.tick.is_some() { "menuitemcheckbox" } else { "menuitem" }, "aria-checked": a.tick.map(|t| t.to_string()), disabled: !a.able, onclick: move |_| { close(); run() },
                        i { if a.tick == Some(true) { "✓" } } span { "{a.text}" } kbd { "{a.key}" } }
                } },
                Entry::Sub(name, list) => rsx! {
                    div { key: "{i}", class: "sub2", button { role: "menuitem", "aria-haspopup": "true", i {} span { "{name}" } kbd { "▸" } } div { class: "drop", role: "menu", List { list } } }
                },
            }
        }
    }
}
