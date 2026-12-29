//! Menu chứa mọi việc nhập, xuất, kể cả những việc ít dùng. Bấm ngôi sao thì việc đó hiện ra ở Thao tác nhanh.
use super::{export, fuse::{self, Fuse}, go, home, second, show, tether, tour, wire, Ico, CARD, FLAG, FOLDER, OUT};
use crate::{acts, files, folder, model::*, settings::{tweak, SETTINGS}, sift, take, tones};
use dioxus::prelude::*;

const LIVE: &str = "M12 14.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5M6.3 17.7a8 8 0 0 1 0-11.4M17.7 6.3a8 8 0 0 1 0 11.4";
const WIFI: &str = "M4 9.5a12 12 0 0 1 16 0M7 13a7.5 7.5 0 0 1 10 0M10 16.5a3 3 0 0 1 4 0";
const CLOUD: &str = "M7 18.5a4 4 0 0 1-.5-8 6 6 0 0 1 11.4 1.4 3.4 3.4 0 0 1-.4 6.6zM12 10.5v5M9.8 13.5l2.2 2.2 2.2-2.2";
const MIND: &str = "M12 4.5v15M5.5 8h13M5.5 16h13M8 4.5h8M8 19.5h8";

const CAMERA: &str = "M4 8h3.2l1.6-2.5h6.4L16.8 8H20a1 1 0 0 1 1 1v9.5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1zM12 16.5a3.3 3.3 0 1 0 0-6.6 3.3 3.3 0 0 0 0 6.6";
const KEYS: &str = "M3.5 7h17v10.5h-17zM7 10.5h.01M10.3 10.5h.01M13.7 10.5h.01M17 10.5h.01M8 14h8";

struct Act {
    key: &'static str,
    name: &'static str,
    icon: &'static str,
    hint: &'static str,
    tip: &'static str,
}

const fn act(key: &'static str, name: &'static str, icon: &'static str, hint: &'static str, tip: &'static str) -> Act {
    Act { key, name, icon, hint, tip }
}

/// Các nhóm trong menu. Việc có hint "đang làm" thì hiện mờ: bản 1.x có, bản này chưa.
const GROUPS: [(&str, &[Act]); 6] = [
    ("Nhập ảnh", &[
        act("open", "Mở thư mục...", FOLDER, "Ctrl+O", "Mở thư mục ảnh có sẵn trong máy"),
        act("take", "Nhập ảnh từ thẻ nhớ (Ingest)...", CARD, "Ctrl+G", "Chép ảnh từ thẻ nhớ hoặc thư mục khác vào máy"),
        act("live", "Live Ingest...", LIVE, "Ctrl+Alt+G", "Theo dõi một thư mục: ảnh mới nằm vào đó thì tự vào app. Ctrl+Alt+G: bật, tắt ngay theo thiết lập lần trước"),
        act("ftp_get", "Nhận ảnh từ máy chủ FTP...", CLOUD, "", "Ảnh mới gửi lên máy chủ thì tự về máy và hiện trong lưới"),
        act("tether", "Tethered Capture...", CAMERA, "Ctrl+T", "Chụp nối máy tính: ảnh vừa chụp hiện ngay trong Develop, tự chỉnh màu như tấm trước hoặc theo preset"),
        act("ftp_cam", "Máy ảnh gửi ảnh qua Wi-Fi (FTP)...", WIFI, "", "Máy ảnh cùng Wi-Fi gửi ảnh thẳng vào app, không cần máy chủ ngoài"),
        act("old", "Lấy lại cờ, sao, chỉnh màu từ bản 1.x", FOLDER, "", "Lần đầu mở thư mục, app đã tự lấy. Bấm khi vừa làm thêm ở bản 1.x: cờ, sao, chỉnh màu của bản đó đè lên phần đang có, bản chỉnh trước còn trong History"),
    ]),
    ("Xuất ảnh", &[
        act("export", "Xuất... (tab Export)", OUT, "Ctrl+Alt+X", "Mở tab Export"),
        act("now", "Xuất ngay ảnh đang chọn", OUT, "Ctrl+Shift+E", "Xuất theo thiết lập đang có ở tab Export"),
        act("export_tag", "Xuất tất cả ảnh đã Tag", FLAG, "", "Xuất theo thiết lập đang có ở tab Export (Ctrl+Alt+Shift+X)"),
        act("save_as", "Lưu ảnh thành...", OUT, "Ctrl+S", "Một ảnh: đặt tên và định dạng; nhiều ảnh: chọn thư mục"),
        act("print", "In ảnh, lưu PDF...", OUT, "Ctrl+P", "1 tới 30 ảnh mỗi trang, chữ dưới ảnh"),
        act("slides", "Trình chiếu", OUT, "Ctrl+Alt+L", "Toàn màn hình; ảnh mới vào hiện ngay. Chọn vài ảnh thì chỉ chiếu các ảnh đó"),
        act("last", "Mở thư mục vừa xuất", FOLDER, "", "Mở thư mục của lần xuất gần nhất"),
        act("ftp_up", "Gửi ảnh lên máy chủ FTP...", CLOUD, "Ctrl+U", "Dựng ảnh đang chọn theo tab Export rồi gửi lên. Bấm ở đây để đổi máy chủ; Ctrl+U ở Culling thì gửi luôn"),
    ]),
    ("File ảnh", &[
        act("rename", "Đổi tên ảnh...", FOLDER, "Ctrl+M", "Đặt tên theo mẫu: ngày chụp, số thứ tự... RAW, JPG, .xmp đổi theo nhau"),
        act("copy", "Chép ảnh sang thư mục khác...", FOLDER, "Ctrl+Y", "Chép file gốc của ảnh đang chọn, ảnh đạt, ảnh đã Tag..."),
        act("move", "Chuyển ảnh sang thư mục khác...", FOLDER, "", "Sao, cờ, chỉnh sửa đi theo ảnh"),
        act("undo_file", "Hoàn tác đổi tên / chuyển ảnh", FOLDER, "", "Đưa mọi file của lần gần nhất về tên và chỗ cũ"),
        act("outside", "Mở bằng app khác...", OUT, "Ctrl+E", "Mở file gốc bằng Photoshop hay app bạn chọn. Bấm ở đây để chọn lại app"),
        act("edited", "Mở bản đã chỉnh bằng app khác", OUT, "Ctrl+Alt+E", "Dựng ảnh đang chọn thành file TIFF hoặc JPEG cạnh ảnh gốc rồi mở file đó. App kia lưu đè thì lưới tự cập nhật"),
        act("trash", "Xoá ảnh đang chọn...", FOLDER, "Ctrl+Delete", "Bỏ vào Thùng rác của máy, hỏi trước khi làm"),
        act("trash_out", "Xoá các ảnh bị loại...", FOLDER, "Delete", "Bỏ vào Thùng rác của máy, hỏi trước khi làm"),
    ]),
    ("Ghép ảnh (Photo Merge)", &[
        act("hdr", "HDR: gộp các tấm khác phơi sáng...", MIND, "Ctrl+H", "Chọn 2 tấm trở lên của cùng một khung hình: ảnh ra giữ được cả vùng sáng và vùng tối"),
        act("pano", "Panorama: ghép toàn cảnh...", MIND, "Ctrl+M ở Develop", "Chọn các tấm chụp xoay máy, chồng lên nhau khoảng 30 %"),
        act("hdr_pano", "HDR Panorama...", MIND, "", "Mỗi góc chụp nhiều tấm khác phơi sáng: gộp HDR từng góc rồi ghép toàn cảnh"),
    ]),
    ("Sắp xếp, đồng bộ", &[
        act("caption", "Caption và thông tin ảnh...", KEYS, "I", "Caption, từ khoá, người chụp, bản quyền; ghi vào file để app khác đọc được"),
        act("sync", "Sync thiết lập...", MIND, "Ctrl+Shift+S", "Các ảnh đang chọn theo ảnh đang xem, chọn được từng mục"),
        act("together", "Auto Sync: chỉnh một ảnh, cả nhóm đang chọn đổi theo", MIND, "", "Bật thì mọi thanh kéo ở Develop áp cho tất cả ảnh đang chọn"),
        act("even", "Đồng bộ màu theo ảnh đang xem", MIND, "Ctrl+Alt+M", "Các ảnh đang chọn nhận màu và ánh sáng của ảnh đang xem, rồi từng ảnh được bù riêng để cùng một chiếc áo, cùng mặt sân ra cùng một màu"),
        act("light", "Cân sáng theo ảnh đang xem", MIND, "", "Match Total Exposures: tính từ tốc độ, khẩu độ, ISO của từng ảnh (Ctrl+Alt+Shift+M)"),
        act("pile", "Gộp ảnh đang chọn thành stack", FOLDER, "Ctrl+K", "S để mở, gộp; Ctrl+Shift+K để tách"),
        act("again", "Lọc lại từ đầu", MIND, "", "Lọc tự động lại theo tiêu chí đang đặt, sau khi lỡ bỏ Tag, lỡ lấy lại ảnh hay đổi tiêu chí. Ảnh đang Tag, đang loại bằng tay giữ nguyên"),
        act("twins", "Gom ảnh trùng thành stack", FOLDER, "", "Các ảnh gần giống nhau, chụp liền nhau vào một stack, tấm đẹp nhất đứng đầu. Cần Chạy lọc trước để AI xem ảnh"),
        act("piles", "Mở tất cả stack", FOLDER, "", "Bấm lần nữa để gộp lại"),
        act("quick", "Quick Collection", FLAG, "Ctrl+B", "B: đưa ảnh vào, bỏ ra. Ctrl+Alt+B: lưu thành bộ sưu tập"),
        act("invert", "Đảo vùng chọn", FLAG, "", "Chọn những ảnh chưa chọn, bỏ những ảnh đang chọn"),
        act("tagged", "Chọn các ảnh đã Tag", FLAG, "", ""),
        act("second", "Cửa sổ xem ảnh riêng (màn hình thứ hai)", OUT, "Ctrl+F11", "Luôn hiện ảnh đang chọn; kéo sang màn hình thứ hai, nhấp đúp để phủ kín"),
        act("next", "Tự sang ảnh kế sau khi đánh dấu", FLAG, "", "Khi đang xem lớn: Tag, loại, chấm sao xong thì sang ảnh kế"),
    ]),
    ("Trợ giúp, cài đặt", &[
        act("helper", "Trợ lý...", MIND, "F2", "Hỏi cách dùng, hoặc bảo làm luôn. Chạy ngay trên máy, không gửi gì đi đâu"),
        act("learn", "Learn: học từng công cụ...", KEYS, "", "Bài học đi qua từng công cụ"),
        act("tour", "Hướng dẫn nhanh tab này", KEYS, "", "Chỉ từng chỗ trên màn hình đang mở"),
        act("book", "Sách hướng dẫn...", KEYS, "F1", "Mọi tính năng, tìm theo từ khoá"),
        act("prefs", "Cài đặt...", KEYS, "Ctrl+,", "Hiệu năng, kho ảnh xem trước, cách làm việc"),
        act("habits", "Thói quen AI đã học...", MIND, "", "Khi bạn xuất ảnh, AI học từ cách bạn đã kéo lại các thanh sau khi chạy Auto"), act("keys", "Phím tắt...", KEYS, "Ctrl+/", "Bảng phím tắt"), act("account", "Tài khoản...", KEYS, "", "Mã thành viên, đăng xuất khỏi máy này"),
        act("about", "Về CES Studio...", KEYS, "", "Số phiên bản, giấy phép của các phần mềm mở"),
    ]),
];

/// Phím ghi cạnh một việc, và việc đó đang làm được không: cho thanh menu của Develop, Retouch, Export.
pub fn hint(id: &str) -> &'static str {
    GROUPS.iter().flat_map(|g| g.1).find(|a| a.key == id).map_or("", |a| a.hint.split(' ').next().unwrap_or(""))
}
pub fn able(id: &str) -> bool {
    GROUPS.iter().flat_map(|g| g.1).find(|a| a.key == id).is_some_and(|a| state(a).0)
}

pub fn run(key: &str) {
    *SHEET.write() = None;
    match key {
        "open" => home::ask(),
        "old" => folder::bring_old(),
        "take" => take::ask(),
        "live" => *SHEET.write() = Some(Sheet::Live),
        "export" => go(Page::Export),
        "now" => export::run(),
        "export_tag" => export::tagged(),
        "save_as" => show::save_as(),
        "print" => *SHEET.write() = Some(Sheet::Print),
        "slides" => show::start(),
        "last" => export::open_last(),
        "tether" => tether::ask(),
        "ftp_get" => *SHEET.write() = Some(Sheet::FtpGet),
        "ftp_cam" => *SHEET.write() = Some(Sheet::FtpCam),
        "ftp_up" => *SHEET.write() = Some(Sheet::FtpPut),
        "helper" => crate::helper::toggle(),
        "learn" => *SHEET.write() = Some(Sheet::Learn),
        "tour" => tour::here(),
        "book" => tour::help(""),
        "prefs" => *SHEET.write() = Some(Sheet::Prefs),
        "about" => *SHEET.write() = Some(Sheet::About),
        "keys" => *SHEET.write() = Some(Sheet::Keys),
        "account" => *SHEET.write() = Some(Sheet::Account),
        "habits" => *SHEET.write() = Some(Sheet::Habits),
        "rename" => *SHEET.write() = Some(Sheet::Rename),
        "copy" => *SHEET.write() = Some(Sheet::Send(false)),
        "move" => *SHEET.write() = Some(Sheet::Send(true)),
        "undo_file" => files::undo(),
        "outside" => files::outside(targets(), true),
        "edited" => files::edited(targets()),
        "second" => second::flip(),
        "trash" => *SHEET.write() = Some(Sheet::Trash(false)),
        "trash_out" => *SHEET.write() = Some(Sheet::Trash(true)),
        "caption" => *SHEET.write() = Some(Sheet::Caption),
        "sync" => *SHEET.write() = Some(Sheet::Sync(true)),
        "together" => { let on = *TOGETHER.peek(); *TOGETHER.write() = !on; *NOTE.write() = if on { "Đã tắt Auto Sync" } else { "Auto Sync đang bật: chỉnh ở Develop áp cho mọi ảnh đang chọn" }.into() }
        "hdr" => fuse::ask(Fuse::Hdr),
        "pano" => fuse::ask(Fuse::Pano),
        "hdr_pano" => fuse::ask(Fuse::HdrPano),
        "even" => tones::together(),
        "light" => acts::match_light(),
        "pile" => acts::pile(),
        "again" => sift::again(false),
        "twins" => { let n = sift::pile_twins(); *NOTE.write() = if n > 0 { format!("Đã gom thành {n} stack, tấm đẹp nhất đứng đầu. S để mở ra") } else { "Không có nhóm ảnh trùng nào mới".into() } }
        "piles" => { let on = *ALL_PILES.peek(); *ALL_PILES.write() = !on; PILES.write().clear() }
        "quick" => acts::show_quick(),
        "invert" => { let had = PICKED.peek().clone(); acts::select(|p| !had.contains(&p.id)) }
        "tagged" => acts::select(|p| p.flag == Flag::Tag),
        "next" => tweak(|s| s.no_next = !s.no_next),
        _ => {}
    }
}

/// (bấm được, đang bật, chữ ở cuối dòng)
fn state(a: &Act) -> (bool, bool, String) {
    let (none, busy) = (PHOTOS.read().is_empty(), BUSY.read().is_some());
    match a.key {
        "live" => { let on = *folder::LIVE.read(); (true, on, if on { format!("đang chạy · {} ảnh", folder::LIVED.read()) } else { a.hint.into() }) }
        "export_tag" => { let n = PHOTOS.read().iter().filter(|p| p.flag == Flag::Tag).count(); (n > 0 && !busy, false, n.to_string()) }
        "export" => (!none, false, a.hint.into()),
        "now" => (!targets().is_empty() && !busy, false, a.hint.into()),
        "last" => (!acts::LAST.read().is_empty(), false, String::new()),
        "take" => (!busy, false, a.hint.into()),
        "old" => (!none && !busy, false, String::new()),
        "ftp_get" => { let on = wire::pulling(); (true, on, if on { format!("đang chạy · {} ảnh", wire::PULLED.read().done) } else { String::new() }) }
        "ftp_cam" => { let on = wire::listening(); (true, on, if on { format!("đang bật · {} ảnh", wire::CAMS.read().n) } else { String::new() }) }
        "slides" => (!none, false, a.hint.into()),
        "rename" | "copy" | "move" | "invert" => (!none && !busy, false, a.hint.into()),
        "undo_file" => (files::can_undo() && !busy, false, String::new()),
        "outside" | "edited" | "trash" | "caption" | "save_as" | "print" => (!targets().is_empty(), false, a.hint.into()),
        "trash_out" => { let n = PHOTOS.read().iter().filter(|p| p.out()).count(); (n > 0 && !busy, false, n.to_string()) }
        "hdr" | "pano" | "hdr_pano" => (PICKED.read().len() > 1 && !busy, false, a.hint.into()),
        "sync" | "even" | "light" | "pile" => (PICKED.read().len() > 1, false, a.hint.into()),
        "together" => { let on = *TOGETHER.read(); (true, on, if on { "đang bật".into() } else { String::new() }) }
        "piles" => (PHOTOS.read().iter().any(|p| p.pile > 0), *ALL_PILES.read(), String::new()),
        "quick" => { let n = PHOTOS.read().iter().filter(|p| p.quick).count(); (n > 0, *SHOW.read() == Show::Quick, if n > 0 { n.to_string() } else { a.hint.into() }) }
        "twins" => (PHOTOS.read().iter().any(|p| p.report.is_some()), false, if PHOTOS.read().iter().any(|p| p.report.is_some()) { String::new() } else { "chạy lọc trước".into() }),
        "second" => { let on = *second::OPEN.read(); (!none, on, if on { "đang mở".into() } else { a.hint.into() }) }
        "tagged" => (!none, false, String::new()),
        "next" => { let on = !SETTINGS.read().no_next; (true, on, if on { "đang bật".into() } else { String::new() }) }
        _ => (a.hint != "đang làm", false, a.hint.into()),
    }
}

/// Ngôi sao: ghim ra Thao tác nhanh, hoặc bỏ ghim.
#[component]
fn Star(id: &'static str) -> Element {
    let on = SETTINGS.read().pinned.iter().any(|p| p == id);
    rsx! {
        button { class: if on { "star on" } else { "star" }, "aria-pressed": on, title: if on { "Bỏ khỏi Thao tác nhanh" } else { "Đưa ra Thao tác nhanh" }, "aria-label": if on { "Bỏ ghim" } else { "Ghim ra Thao tác nhanh" },
            onclick: move |_| tweak(|s| if on { s.pinned.retain(|p| p != id) } else { s.pinned.push(id.into()) }), if on { "★" } else { "☆" } }
    }
}

#[component]
pub fn Menu() -> Element {
    rsx! {
        div { class: "veil clear", onclick: |_| *SHEET.write() = None }
        div { class: "menu", role: "menu", "aria-label": "Menu",
            for (name, list) in GROUPS {
                h2 { key: "{name}", "{name}" }
                for a in list.iter() {
                    { let (able, on, tail) = state(a); rsx! {
                        div { key: "{a.key}", class: "item", "data-act": a.key,
                            button { class: if on { "line on" } else { "line" }, role: "menuitem", disabled: !able, title: "{a.tip}", onclick: move |_| run(a.key), Ico { d: a.icon } span { "{a.name}" } kbd { "{tail}" } }
                            if a.hint != "đang làm" && !matches!(a.key, "open" | "take") { Star { id: a.key } }
                        }
                    } }
                }
            }
            p { class: "hint", "Bấm ☆ để đưa một việc ra Thao tác nhanh." }
        }
    }
}

/// Các việc đã ghim, nằm trong Thao tác nhanh.
#[component]
pub fn Pinned() -> Element {
    let pinned = SETTINGS.read().pinned.clone();
    rsx! {
        for a in GROUPS.iter().flat_map(|g| g.1).filter(|a| pinned.iter().any(|p| p == a.key)) {
            { let (able, on, tail) = state(a); rsx! {
                button { key: "{a.key}", class: if on { "line on" } else { "line" }, disabled: !able, title: "{a.tip}", onclick: move |_| run(a.key), Ico { d: a.icon } span { "{a.name}" } kbd { "{tail}" } }
            } }
        }
    }
}
