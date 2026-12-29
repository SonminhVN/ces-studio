//! Phím tắt của bản máy tính, cùng phím với bản 1.x. Bảng KEYS vừa là nơi tra phím, vừa là nội dung hộp "Phím tắt" (Ctrl+/).
//! Phím của 1.x mà việc của nó chưa có ở đây (crop, masking, stack, caption, gửi FTP...) thì để trống, không gán cho việc khác.
//! desk.js đọc phím ra tên như "Ctrl+Shift+E" rồi gửi sang.
use super::{cull, export, form, fuse::{self, Fuse}, go, home, js, left, library, local, rub, second, show, tether, tools, tour, wire};
use ces_core::{local::Kind, more::{at, Dial}};
use crate::{acts, tones, dials::{apply_level, seen, VEIL}, files, folder, host, model::*, settings::{is_open, set_open, tweak, SETTINGS}, take};
use dioxus::prelude::*;
use std::path::Path;

// phím có tác dụng ở đâu
const G: u8 = 1; // lưới Culling
const V: u8 = 2; // Culling, xem lớn
const D: u8 = 4;
const R: u8 = 8;
const X: u8 = 16; // Export
const FREE: u8 = 32; // cả khi chưa mở ảnh nào
const CULL: u8 = G | V;
const WORK: u8 = G | V | D | R;
const ALL: u8 = WORK | X;

struct Key {
    on: &'static str,   // các phím cùng làm việc này, cách nhau bằng dấu cách
    show: &'static str, // cách ghi trong hộp Phím tắt; rỗng: ghi như on
    at: u8,
    name: &'static str, // rỗng: không ghi vào hộp Phím tắt
    run: fn(&str),
}

const fn key(on: &'static str, at: u8, name: &'static str, run: fn(&str)) -> Key {
    Key { on, show: "", at, name, run }
}

const fn many(on: &'static str, show: &'static str, at: u8, name: &'static str, run: fn(&str)) -> Key {
    Key { on, show, at, name, run }
}

const KEYS: [(&str, &[Key]); 9] = [
    ("Mở, nhập, xuất", &[
        key("Ctrl+O", ALL | FREE, "Mở thư mục", |_| home::ask()),
        key("Ctrl+G", ALL | FREE, "Ingest: nhập ảnh từ thẻ nhớ", |_| if BUSY.peek().is_none() { take::ask() }),
        key("Ctrl+Alt+G", ALL | FREE, "Bật / tắt Live Ingest", |_| live()),
        key("Ctrl+W", ALL, "Đóng thư mục", |_| folder::close()),
        key("Ctrl+R", ALL, "Mở thư mục chứa ảnh", |_| if let Some(d) = current().and_then(|p| Path::new(&p.path).parent().map(Path::to_path_buf)) { host::reveal(&d) }),
        many("Ctrl+Alt+X Ctrl+Alt+Shift+E", "Ctrl+Alt+X", ALL, "Mở tab Export cho các ảnh đang chọn", |_| go(Page::Export)),
        key("Ctrl+Shift+E", ALL, "Xuất ngay theo thiết lập lần trước", |_| export::shortcut()),
        key("Ctrl+Alt+Shift+X", ALL, "Xuất mọi ảnh đã Tag", |_| export::tagged()),
        key("Ctrl+U", CULL, "Gửi ảnh đang chọn lên máy chủ FTP", |_| wire::send_now()),
        key("Ctrl+S", WORK, "Lưu ảnh đang chọn thành file mới", |_| show::save_as()),
        many("Ctrl+P Ctrl+Shift+P", "Ctrl+P", WORK, "In ảnh, lưu thành PDF", |_| if !targets().is_empty() { *SHEET.write() = Some(Sheet::Print) }),
        key("Ctrl+Q", ALL | FREE, "Thoát", |_| quit()),
    ]),
    ("Chuyển tab", &[
        key("G", ALL, "Culling", |_| *PAGE.write() = Page::Grid),
        key("D", ALL, "Develop", |_| go(Page::Develop)),
        many("Ctrl+Alt+1 Ctrl+Alt+2 Ctrl+Alt+3 Ctrl+Alt+4", "Ctrl+Alt+1 … 4", ALL, "Culling, Develop, Retouch, Export", |k| match k.as_bytes()[k.len() - 1] {
            b'1' => *PAGE.write() = Page::Grid,
            b'2' => go(Page::Develop),
            b'3' => go(Page::Retouch),
            _ => go(Page::Export),
        }),
    ]),
    ("Phân loại", &[
        key("T", WORK, "Tag / bỏ Tag", |_| acts::flag(Flag::Tag)),
        key("X", WORK, "Loại / bỏ loại", |_| acts::flag(Flag::Reject)),
        many("0 1 2 3 4 5", "0 … 5", WORK, "Số sao, 0 là xoá sao", |k| acts::stars_to(k.parse().unwrap_or(0))),
        many("6 7 8 9", "6 7 8 9", WORK, "Nhãn đỏ, vàng, xanh lá, xanh dương", |k| acts::label_to(k.parse::<u8>().map_or(0, |n| n - 5))),
        key("`", WORK, "Xoá nhãn màu", |_| acts::label_to(0)),
        key("P", D | R, "Chọn (Tag) ở Develop", |_| acts::flag_to(Flag::Tag)),
        key("U", D | R, "Bỏ đánh dấu ở Develop", |_| acts::flag_to(Flag::None)),
        key("Ctrl+A", ALL, "Chọn tất cả", |_| *PICKED.write() = shown().into_iter().collect()),
        key("Ctrl+Shift+A", ALL, "Bỏ chọn", |_| {
            let now = NOW.peek().filter(|_| *PAGE.peek() != Page::Grid);
            *PICKED.write() = now.into_iter().collect(); // ở Develop thì còn lại ảnh đang xem
        }),
        key("Ctrl+L", WORK, "Tắt / bật bộ lọc ảnh đang đặt", |_| cull::pause_filters()),
        key("Ctrl+Alt+C", ALL, "Tới mục Lọc tự động", |_| {
            *PAGE.write() = Page::Grid;
            unfold("sift");
            js("setTimeout(() => $('[data-id=sift]')?.scrollIntoView({ block: 'start' }), 60)".into());
        }),
    ]),
    ("Xem ảnh", &[
        key("Left", ALL, "", |_| walk(-1)),
        many("Up Down", "", V | D | R, "", |k| walk(if k == "Up" { -1 } else { 1 })),
        many("Shift+Left Shift+Right Shift+Home Shift+End", "Shift + ← →", ALL, "Chọn thêm, bớt ảnh kề bên (Shift + Home / End: tới đầu, cuối). Ctrl + bấm: từng ảnh; Shift + bấm: cả dãy", |k| stretch(match k { "Shift+Left" => -1, "Shift+Right" => 1, "Shift+Home" => -1_000_000, _ => 1_000_000 })),
        key("Right", ALL, "", |_| walk(1)),
        many("Up Down", "← → ↑ ↓", G, "Chuyển ảnh", |k| walk(cull::columns() as isize * if k == "Up" { -1 } else { 1 })),
        many("Home End", "Home / End", ALL, "Ảnh đầu, ảnh cuối", |k| walk(if k == "Home" { -1_000_000 } else { 1_000_000 })),
        many("Space Enter", "Space", CULL, "Culling: mở / đóng ảnh lớn", |_| go(if *PAGE.peek() == Page::Grid { Page::View } else { Page::Grid })),
        key("Z", G, "", |_| {
            go(Page::View);
            js("cesOne(true)".into());
        }),
        many("Z", "Z", V, "", |_| js("cesOne()".into())),
        many("Z Space", "Z / Space", D | R, "Vừa khung ↔ 100 % (Culling: Z)", |_| js("cesOne()".into())),
        many("Ctrl+= Ctrl+Shift+= Ctrl+-", "Ctrl+= / Ctrl+-", V | D | R, "Phóng to, thu nhỏ một nấc", |k| js(format!("cesStep({})", if k.ends_with('=') { 1 } else { -1 }))),
        many("Ctrl+= Ctrl+Shift+= Ctrl+-", "Ctrl+= / Ctrl+-", G, "Ở lưới: cỡ ô", |k| tweak(|s| s.cell = if k.ends_with('=') { s.cell + 20 } else { s.cell.saturating_sub(20) }.clamp(110, 420))),
        key("E", CULL, "Culling: xem ảnh gốc / bản đã chỉnh", |_| {
            let now = !*ORIGIN.peek();
            *ORIGIN.write() = now;
            *NOTE.write() = if now { "Đang xem ảnh gốc, E để về bản đã chỉnh" } else { "Đang xem bản đã chỉnh" }.into();
        }),
        key("\\", D | R, "Trước / sau", |_| {
            let now = *BEFORE.peek();
            *BEFORE.write() = !now;
        }),
        key("J", D | R, "Báo cháy sáng (đỏ), mất vùng tối (xanh)", |_| {
            let on = *BURNT.peek() != 3;
            *BURNT.write() = if on { 3 } else { 0 };
        }),
        many("Y Alt+Y Shift+Y", "Y / Alt+Y / Shift+Y", D | R, "Trước và sau: trái phải, trên dưới, chia đôi", |k| {
            let how = match k { "Y" => 1, "Alt+Y" => 2, _ => 3 };
            super::room::compare(if *SPLIT.peek() == how { 0 } else { how });
        }),
        key("P", CULL, "Culling: ẩn / hiện cột ảnh bên phải", |_| tweak(|s| s.no_side = !s.no_side)),
        key("Tab", D | R, "Ẩn / hiện hai cột bên", |_| bare(SIDES)),
        key("Shift+Tab", D | R, "Ẩn / hiện mọi thứ quanh ảnh", |_| bare(ROUND)),
        key("F", D | R, "Chỉ còn ảnh, toàn màn hình; Esc để thoát", |_| bare(FULL)),
        key("L", D | R, "Làm tối quanh ảnh, tắt hẳn, bình thường", |_| {
            let now = *LIGHTS.peek();
            *LIGHTS.write() = (now + 1) % 3;
        }),
        key("Ctrl+Alt+L", ALL, "Trình chiếu toàn màn hình, ảnh mới vào hiện ngay", |_| show::start()),
        key("Ctrl+F11", ALL, "Cửa sổ xem ảnh riêng, cho màn hình thứ hai", |_| second::flip()),
        key("F11", ALL | FREE, "Toàn màn hình", |_| {
            let on = !*WIDE.peek();
            *WIDE.write() = on;
            fullscreen(on || *BARE.peek() & FULL > 0);
        }),
    ]),
    ("Chỉnh ảnh", &[
        key("Ctrl+Alt+U", WORK, "FULL AUTO", |_| acts::auto(3)),
        key("Ctrl+U", D, "AI Auto Tone (Develop)", |_| acts::auto(1)),
        many(", .", ", / .", D, "Chọn thanh Basic trước, sau", |k| aim(if k == "," { -1 } else { 1 })),
        many("= - Shift+= Shift+-", "+ / -", D, "Tăng, giảm thanh đang chọn; Shift: bước lớn", bump),
        many("", "← →", 0, "Đã bấm vào một thanh: từng nấc nhỏ; Shift: gấp 10", |_| {}),
        key("V", D, "Đen trắng", |_| {
            let on = !seen().bw;
            acts::apply(hand(), if on { "Đen trắng" } else { "Bỏ đen trắng" }, move |old| ces_core::photo::Edit { bw: on, ..old.clone() });
        }),
        many("Ctrl+Shift+C Ctrl+Shift+V", "Ctrl+Shift+C / V", WORK, "Chép, dán thiết lập", |k| if k.ends_with('V') { acts::paste() } else if !targets().is_empty() { *SHEET.write() = Some(Sheet::Sync(false)) }),
        key("Ctrl+Shift+S", WORK, "Sync: chọn mục rồi đồng bộ các ảnh đang chọn", |_| *SHEET.write() = Some(Sheet::Sync(true))),
        key("Ctrl+Alt+S", WORK, "Quick Sync: ảnh chọn trước sang các ảnh chọn sau", |_| *SHEET.write() = Some(Sheet::QuickSync)),
        key("Ctrl+Alt+V", WORK, "Sync thiết lập gần nhất: dán của ảnh vừa chỉnh trước đó", |_| acts::paste_recent(0)),
        key("Ctrl+Alt+M", WORK, "Đồng bộ màu theo ảnh đang xem, bù từng góc máy", |_| tones::together()),
        key("Ctrl+Alt+Shift+M", WORK, "Cân sáng các ảnh đang chọn theo ảnh đang xem", |_| acts::match_light()),
        key("Ctrl+Shift+R", CULL | D, "Reset (ở Retouch: chỉ bỏ retouch)", |_| acts::reset()),
        key("Ctrl+Shift+R", R, "", |_| apply_level("Bỏ retouch", Default::default())),
        key("Ctrl+Z", G, "", |_| acts::unbatch()),
        many("Ctrl+Z", "Ctrl+Z", V | D | R, "Hoàn tác", |_| acts::undo(-1)),
        key("Ctrl+Shift+Z", V | D | R, "Làm lại", |_| acts::undo(1)),
        key("Ctrl+Y", R, "", |_| acts::undo(1)),
        key("Ctrl+Shift+U", D, "Auto White Balance", |_| tools::auto_wb()),
        key("W", D, "Ống hút cân bằng trắng", |_| tools::toggle(Tool::Pipette)),
        key("R", D, "Crop và xoay; Enter để xong, Esc để bỏ", |_| tools::toggle(Tool::Crop)),
        key("C", CULL, "Culling: sang Crop", |_| { go(Page::Develop); tools::hold(Tool::Crop) }),
        key("Ctrl+Alt+R", D, "Bỏ crop", |_| tools::uncrop()),
        many("Ctrl+Alt+Shift+H Ctrl+Alt+Shift+S Ctrl+Alt+Shift+L Ctrl+Alt+Shift+N", "Ctrl+Alt+Shift+H / S / L", D, "Kéo trên ảnh để đổi Hue, Saturation, Luminance; N để thôi", |k| match k.as_bytes()[k.len() - 1] {
            b'H' => tools::hold(Tool::Pull(0)),
            b'S' => tools::hold(Tool::Pull(1)),
            b'L' => tools::hold(Tool::Pull(2)),
            _ => tools::hold(Tool::None),
        }),
        key("Enter", D, "", |_| if !local::cancel() && !form::cancel() && *TOOL.peek() != Tool::Mask { tools::hold(Tool::None) }),
        key("Q", D, "Spot Removal: xoá vết bụi, mụn", |_| tools::toggle(Tool::Spot)),
        many("Q Shift+Q", "Q / Shift+Q", R, "Retouch: cọ tẩy vết, cọ trả về gốc", |k| if crate::model::SESSION.peek().is_none() { rub::take(k != "Q") }),
        key("Enter", R, "", |_| tools::hold(Tool::None)),
        key("Shift+W", D, "Masking: chỉnh riêng từng vùng", |_| tools::toggle(Tool::Mask)),
        many("K M Shift+M", "K / M / Shift+M", D, "Mask bằng cọ, Linear, Radial", |k| local::begin(match k { "K" => Kind::Brush, "M" => Kind::Linear, _ => Kind::Radial }, None)),
        many("[ ]", "[ / ]", D | R, "Cỡ cọ, cỡ chấm", |k| { let up = k == "]"; match *TOOL.peek() { Tool::Shape => form::size(up), Tool::Rub => rub::size(up), _ => local::size(up) } }),
        key("O", D, "Masking: ẩn, hiện lớp phủ đỏ", |_| local::flip_red()),
        key("H", D, "Ẩn, hiện hình vẽ của mask, của chấm", |_| local::flip_pins()),
        many("Delete Backspace", "Delete", D, "Bỏ mask, chấm đang chọn", |_| local::delete()),
        key("O", R, "Retouch: hiện vùng da được chỉnh", |_| {
            let now = *VEIL.peek();
            *VEIL.write() = !now;
        }),
    ]),
    ("Snapshot, preset", &[
        key("Ctrl+N", D | R, "Tạo Snapshot", |_| left::snapshot()),
        key("Ctrl+Shift+N", D | R, "Tạo preset mới", |_| library::new()),
    ]),
    ("Mở, đóng các mục ở Develop", &[
        many("Ctrl+1 Ctrl+2 Ctrl+3 Ctrl+4 Ctrl+5 Ctrl+6 Ctrl+7 Ctrl+8 Ctrl+9", "Ctrl+1 … 9", D, "Basic, Tone Curve, Color Mixer, Color Grading, Detail, Lens, Transform, Effects, Calibration", |k| {
            sides();
            flip(RIGHT[(k.as_bytes()[k.len() - 1] - b'1') as usize]);
        }),
        key("Ctrl+0", D, "Đóng hết các mục bên phải", |_| RIGHT.iter().for_each(|id| set_open(id, false))),
        many("Ctrl+Shift+0 Ctrl+Shift+1 Ctrl+Shift+2 Ctrl+Shift+3", "Ctrl+Shift+0 … 3", D, "Navigator, Presets, Snapshots, History", |k| {
            sides();
            flip(["nav", "presets", "snaps", "history"][(k.as_bytes()[k.len() - 1] - b'0') as usize]);
        }),
    ]),
    ("File, stack, bộ sưu tập", &[
        key("Ctrl+T", ALL | FREE, "Tethered Capture: bắt đầu, hoặc ẩn hiện thanh buổi chụp", |_| tether::ask()),
        key("Ctrl+H", WORK, "Photo Merge: HDR", |_| fuse::ask(Fuse::Hdr)),
        key("Ctrl+M", D, "Photo Merge: Panorama", |_| fuse::ask(Fuse::Pano)),
        key("Ctrl+M", CULL, "Đổi tên ảnh", |_| if BUSY.peek().is_none() { *SHEET.write() = Some(Sheet::Rename) }),
        key("Ctrl+Y", CULL | D, "Chép ảnh sang thư mục khác", |_| *SHEET.write() = Some(Sheet::Send(false))),
        many("Ctrl+Delete", "Ctrl+Delete", WORK, "Bỏ ảnh đang chọn vào Thùng rác", |_| if !targets().is_empty() { *SHEET.write() = Some(Sheet::Trash(false)) }),
        many("Delete Ctrl+Backspace", "Delete", CULL, "Bỏ các ảnh bị loại vào Thùng rác", |_| *SHEET.write() = Some(Sheet::Trash(true))),
        key("Ctrl+E", WORK, "Mở ảnh bằng app khác (Photoshop...)", |_| files::outside(targets(), false)),
        key("Ctrl+Alt+E", WORK, "Dựng bản đã chỉnh rồi mở bằng app khác", |_| files::edited(targets())),
        key("I", CULL, "Caption và thông tin ảnh", |_| if !targets().is_empty() { *SHEET.write() = Some(Sheet::Caption) }),
        key("Ctrl+I", CULL, "Sửa nhanh caption ở cột phải", |_| js("$('.capt')?.focus()".into())),
        key("S", WORK, "Mở / gộp stack", |_| acts::flip_pile()),
        many("Ctrl+K Ctrl+Shift+K", "Ctrl+K / Ctrl+Shift+K", CULL, "Gộp ảnh đang chọn thành stack, tách stack", |k| if k == "Ctrl+K" { acts::pile() } else { acts::unpile() }),
        key("B", WORK, "Đưa vào / bỏ khỏi Quick Collection", |_| acts::quick()),
        many("Ctrl+B Ctrl+Alt+B Ctrl+Shift+B", "Ctrl+B", WORK, "Chỉ hiện Quick Collection (Alt: lưu lại, Shift: bỏ hết ảnh)", |k| match k { "Ctrl+B" => acts::show_quick(), "Ctrl+Alt+B" => *SHEET.write() = Some(Sheet::Gather), _ => acts::clear_quick() }),
    ]),
    ("Trợ giúp", &[
        many("Alt+F Alt+E Alt+D Alt+I Alt+P Alt+S Alt+T Alt+V Alt+W Alt+H", "Alt + chữ gạch chân", D | R | X, "Mở thanh menu bằng phím: Alt+F là File, Alt+E là Edit...", |k| super::menubar::open(k)),
        key("F1", ALL | FREE, "Sách hướng dẫn", |_| tour::help("")),
        key("F2", ALL | FREE, "Trợ lý: hỏi, hoặc bảo làm luôn", |_| crate::helper::toggle()),
        key("Ctrl+,", ALL | FREE, "Cài đặt", |_| *SHEET.write() = Some(Sheet::Prefs)),
        key("Ctrl+/", ALL | FREE, "Bảng phím tắt này", |_| *SHEET.write() = Some(Sheet::Keys))
    ]),
];

/// Các mục ở cột phải, theo phím Ctrl+1 … 9.
const RIGHT: [&str; 9] = ["basic", "curve", "mixer", "grading", "detail", "lens", "transform", "effects", "calibration"];

/// Một phím vừa nhấn. Đang mở hộp nào đó thì desk.js chỉ gửi Esc.
pub fn press(k: &str) {
    if show::on() {
        return show::press(k);
    }
    if tour::on() {
        return tour::press(k);
    }
    if k == "Esc" {
        return escape();
    }
    if let Some(d) = k.strip_prefix("Menu") {
        return super::menubar::aside(if d == "Right" { 1 } else { -1 });
    }
    if SHEET.peek().is_some() {
        return;
    }
    let at = if PHOTOS.peek().is_empty() { FREE } else { match *PAGE.peek() { Page::Grid => G, Page::View => V, Page::Develop => D, Page::Retouch => R, Page::Export => X } };
    if let Some(key) = find(k, at) {
        (key.run)(k);
    }
}

/// Phím này làm gì ở Develop: để thanh menu ghi phím và chạy đúng việc đó.
pub fn does(k: &str) -> bool {
    find(k, D | R | X).is_some()
}

fn find(k: &str, at: u8) -> Option<&'static Key> {
    KEYS.iter().flat_map(|g| g.1).find(|key| key.at & at > 0 && key.on.split(' ').any(|o| o == k))
}

/// Esc: đóng hộp đang mở, rồi trả lại các phần đang ẩn quanh ảnh, rồi về lưới.
fn escape() {
    if super::menubar::close() {
    } else if SHEET.peek().is_some() {
        *SHEET.write() = None;
    } else if *crate::helper::OPEN.peek() {
        *crate::helper::OPEN.write() = false;
    } else if *TOOL.peek() != Tool::None {
        tools::drop_tool();
    } else if *BARE.peek() > 0 || *LIGHTS.peek() > 0 {
        if *BARE.peek() & FULL > 0 {
            fullscreen(*WIDE.peek());
        }
        (*BARE.write(), *LIGHTS.write()) = (0, 0);
        js("cesFit()".into());
    } else if *PAGE.peek() == Page::View {
        *PAGE.write() = Page::Grid; // ở Develop, Retouch, Export thì Esc không đổi tab, như bản 1.x
    }
}

// ------------------------------------------------------------ các phần quanh ảnh ở Develop và Retouch
const SIDES: u8 = 1; // ẩn hai cột
const ROUND: u8 = 2; // ẩn mọi thứ quanh ảnh
const FULL: u8 = 4; // như trên, và phủ kín màn hình
static BARE: GlobalSignal<u8> = Signal::global(|| 0);
/// Quanh ảnh: 0 bình thường, 1 tối bớt, 2 tắt hẳn.
static LIGHTS: GlobalSignal<u8> = Signal::global(|| 0);
/// Cửa sổ đang phủ kín màn hình vì phím F11.
pub static WIDE: GlobalSignal<bool> = Signal::global(|| false);

pub fn fullscreen(on: bool) {
    crate::shell::window().set_fullscreen(on);
}

fn bare(what: u8) {
    let was = *BARE.peek();
    // đang ẩn hết mà bấm Tab, hoặc bấm lại cùng phím: hiện lại
    let new = if what == FULL { was ^ FULL } else if was & (ROUND | what) > 0 { was & FULL } else { was | what };
    if (new ^ was) & FULL > 0 {
        fullscreen(new & FULL > 0 || *WIDE.peek());
    }
    *BARE.write() = new;
    js("cesFit()".into());
}

/// Hiện lại hai cột nếu đang ẩn: việc sắp làm nằm ở đó.
pub fn sides() {
    if *BARE.peek() & (SIDES | ROUND) > 0 {
        *BARE.write() &= FULL;
        js("cesFit()".into());
    }
}

/// Lớp CSS của cả app cho các phím Tab, Shift+Tab, F, L. Rời Develop, Retouch thì mọi thứ hiện lại.
pub fn use_look() -> &'static str {
    use_effect(|| {
        if !matches!(*PAGE.read(), Page::Develop | Page::Retouch) && (*BARE.peek() & !SIDES > 0 || *LIGHTS.peek() > 0) {
            if *BARE.peek() & FULL > 0 {
                fullscreen(*WIDE.peek());
            }
            *BARE.write() &= SIDES;
            *LIGHTS.write() = 0;
        }
    });
    if !matches!(*PAGE.read(), Page::Develop | Page::Retouch) {
        return "app";
    }
    match (*BARE.read(), *LIGHTS.read()) {
        (0, 0) => "app",
        (0, 1) => "app dim",
        (0, _) => "app dark",
        (SIDES, 0) => "app nosides",
        (SIDES, 1) => "app nosides dim",
        (SIDES, _) => "app nosides dark",
        _ => "app solo",
    }
}

// ------------------------------------------------------------ các mục gập mở được (Panel)
pub fn unfold(id: &str) {
    set_open(id, true);
}

fn flip(id: &str) {
    set_open(id, !is_open(id));
}

// ------------------------------------------------------------ chỉnh thanh Basic bằng , . + -
/// Thanh đang được chọn bằng phím.
pub static AIM: GlobalSignal<Option<usize>> = Signal::global(|| None);
/// Các thanh Basic theo thứ tự trên màn hình.
const BASIC: [usize; 13] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, at(Dial::Dehaze), 10, 11];

fn aim(step: isize) {
    let n = BASIC.len();
    let i = BASIC[AIM.peek().and_then(|a| BASIC.iter().position(|b| *b == a)).map_or(if step > 0 { 0 } else { n - 1 }, |i| (i + n).wrapping_add_signed(step) % n)];
    *AIM.write() = Some(i);
    unfold("basic");
    js(format!("setTimeout(() => $('.side .row[data-i=\"{i}\"]')?.scrollIntoView({{ block: 'nearest' }}), 40)"));
}

fn bump(k: &str) {
    if AIM.peek().is_none() {
        aim(1);
    }
    let Some(i) = *AIM.peek() else { return };
    let (small, large) = match i { 0 | 1 => (2.0, 10.0), 2 => (0.1, 0.33), _ => (5.0, 20.0) };
    let d = if k.starts_with("Shift") { large } else { small } * if k.ends_with('=') { 1.0 } else { -1.0 };
    unfold("basic");
    js(format!("cesNudge({i},{d},{})", NOW.peek().unwrap_or(0)));
}

// ------------------------------------------------------------ việc riêng của vài phím
fn live() {
    if *folder::LIVE.peek() {
        folder::live_on(false);
    } else if folder::FOLDER.peek().is_none() && SETTINGS.peek().live_dir.is_empty() {
        *SHEET.write() = Some(Sheet::Live); // chưa biết theo dõi thư mục nào
    } else {
        folder::live_on(true);
    }
}

fn quit() {
    let busy = BUSY.peek().clone();
    if let Some((what, ..)) = busy {
        *NOTE.write() = format!("{what}: xong rồi hãy thoát"); // câu này hiện khi việc xong
        return;
    }
    wire::stop_all();
    folder::keep();
    crate::shell::window().close();
}

/// Hộp Phím tắt, lấy từ chính bảng KEYS.
#[component]
pub fn Help() -> Element {
    rsx! {
        div { class: "veil", onclick: |_| *SHEET.write() = None }
        section { class: "dialog keys", role: "dialog", "aria-label": "Phím tắt",
            h1 { "Phím tắt" }
            div { class: "groups",
                for (name, list) in KEYS {
                    div { key: "{name}", class: "group",
                        h2 { "{name}" }
                        for k in list.iter().filter(|k| !k.name.is_empty()) {
                            p { key: "{k.on}{k.name}", kbd { if k.show.is_empty() { "{k.on}" } else { "{k.show}" } } span { "{k.name}" } }
                        }
                    }
                }
            }
            footer { button { onclick: |_| *SHEET.write() = None, "Đóng" } }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn one_key_does_one_thing_at_a_time() {
        for at in [G, V, D, R, X, FREE] {
            let mut seen = std::collections::HashSet::new();
            for key in KEYS.iter().flat_map(|g| g.1).filter(|k| k.at & at > 0) {
                for on in key.on.split(' ') {
                    assert!(seen.insert(on), "{on} có hai việc ở {at}");
                }
            }
        }
    }

    /// Các phím này của 1.x làm việc mà bản này chưa có: phải để trống.
    #[test]
    fn keys_of_missing_tools_stay_empty() {
        for k in ["F5", "Ctrl+C", "Ctrl+V"] {
            assert!([G, V, D, R, X, FREE].iter().all(|at| find(k, *at).is_none()), "{k}");
        }
        assert!(find("Ctrl+U", G).is_some_and(|k| k.name.contains("FTP")) && find("Ctrl+U", D).is_some_and(|k| k.name.contains("Auto Tone")));
        assert!(find("Ctrl+R", D).is_some_and(|k| k.name == "Mở thư mục chứa ảnh"));
    }
}
