//! Phần làm thay của trợ lý. Trợ lý chỉ làm những việc người dùng tự bấm được, nên việc nào cũng hoàn tác, huỷ như bình thường. Xuất, xoá, Reset luôn
//! phải bấm nút xác nhận.
use super::brain::{has, plain, regex, Said};
use crate::{acts, crew, desk::{export, fuse::{self, Fuse}, go, local, show, tether, tools}, flick, folder, model::*, preset, refine, sift, take, team, tones};
use ces_core::{local::Kind, moment::KINDS, more::{by_name, Dial}, photo::Edit};
use dioxus::{core::spawn_forever, prelude::*};
use std::{collections::BTreeSet, rc::Rc};

pub type Run = Rc<dyn Fn() -> Reply>;

/// Trả lời của một việc.
pub enum Reply {
    /// wait: đang chạy nền, xong thì nói tiếp note. undo: hoàn tác được bằng một nút. more: nút thêm.
    Done { text: String, wait: bool, undo: bool, note: Option<Rc<dyn Fn() -> String>>, more: Vec<(String, Run)> },
    /// Cần người dùng bấm nút mới làm.
    Ask { text: String, button: String, run: Run },
    Sorry(String),
}

pub fn done(text: impl Into<String>) -> Reply {
    Reply::Done { text: text.into(), wait: false, undo: false, note: None, more: vec![] }
}
fn undoable(text: String) -> Reply {
    Reply::Done { text, wait: false, undo: true, note: None, more: vec![] }
}
pub fn later(text: String, undo: bool) -> Reply {
    Reply::Done { text, wait: true, undo, note: None, more: vec![] }
}
fn sorry(text: &str) -> Reply {
    Reply::Sorry(text.into())
}

/// Đang có việc chạy nền mà bước kế tiếp phải chờ.
pub fn busy() -> bool {
    BUSY.peek().is_some() || *sift::LOOKING.peek()
}

/// Các ảnh lệnh nhắm tới: "tất cả", "ảnh đã tag", không thì ảnh đang chọn.
pub fn items(s: &Said) -> Result<Vec<u32>, Reply> {
    if PHOTOS.peek().is_empty() { return Err(sorry("Chưa có ảnh nào đang mở. Bạn mở thư mục ảnh trước nhé (<b>Ctrl+O</b>).")) }
    let (v, none): (Vec<u32>, _) = if s.tagged { (PHOTOS.peek().iter().filter(|p| p.flag == Flag::Tag).map(|p| p.id).collect(), "Chưa có ảnh nào được Tag. Chọn ảnh rồi bấm <b>T</b> để gắn cờ.") }
        else if s.all { (shown().into_iter().filter(|i| photo(*i).is_some_and(|p| !p.out())).collect(), "Lưới đang không hiện ảnh nào.") }
        else { let p: Vec<u32> = PICKED.peek().iter().copied().collect(); (if p.is_empty() { NOW.peek().iter().copied().collect() } else { p }, "Bạn chọn ảnh trước nhé, hoặc nói \"tất cả ảnh\".") };
    if v.is_empty() { Err(sorry(none)) } else { Ok(v) }
}

pub fn count(ids: &[u32]) -> String {
    match ids { [one] => format!("ảnh <b>{}</b>", super::safe(&photo(*one).map(|p| p.name).unwrap_or_default())), v => format!("{} ảnh", v.len()) }
}

/// Chọn các ảnh này trên lưới.
pub fn choose(ids: &[u32]) {
    *PICKED.write() = ids.iter().copied().collect::<BTreeSet<_>>();
    if NOW.peek().is_none_or(|n| !ids.contains(&n)) { *NOW.write() = ids.first().copied() }
}

/// Mở hộp thoại sau khi câu trả lời đã hiện.
fn sheet(s: Sheet, text: &str) -> Reply {
    *SHEET.write() = Some(s);
    done(text)
}

fn put(ids: Vec<u32>, name: &str, f: impl Fn(&Edit) -> Edit) {
    acts::pull(ids, name, f)
}

/// (khoá trong bảng tên thanh, mẫu chữ, mức mỗi lần "tăng" không kèm số). Xếp theo thứ tự xét: "vùng sáng" trước "sáng".
const SLIDERS: [(&str, &str, &str, f32); 15] = [
    ("highlights", "Highlights", r"\b(highlights?|vung sang)\b", 15.0), ("shadows", "Shadows", r"\b(shadows?|vung toi|bong toi)\b", 15.0), ("vig_amount", "Vignette", r"\b(vignette|toi goc)\b", 15.0),
    ("contrast", "Contrast", r"\b(contrast|tuong phan)\b", 10.0), ("whites", "Whites", r"\b(whites?|diem trang)\b", 10.0), ("blacks", "Blacks", r"\b(blacks?|diem den)\b", 10.0), ("vibrance", "Vibrance", r"\b(vibrance)\b", 10.0),
    ("saturation", "Saturation", r"\b(saturation|bao hoa|dam mau|do dam|ruc|nhat)\b", 10.0), ("clarity", "Clarity", r"\b(clarity)\b", 10.0), ("texture", "Texture", r"\b(texture|van)\b", 10.0), ("dehaze", "Dehaze", r"\b(dehaze|suong|mu|trong)\b", 10.0),
    ("sharp_amount", "Sharpening", r"\b(sharpening|sharpen|do net|net)\b", 15.0), ("tint", "Tint", r"\b(tint|hong)\b", 6.0), ("temp", "Temp", r"\b(temp|do am|nhiet do mau|am|lanh|vang|xanh)\b", 8.0), ("exposure", "Exposure", r"\b(exposure|phoi sang|do sang|sang|toi)\b", 0.33),
];

fn slider(s: &Said) -> Reply {
    let t = &s.flat;
    let Some(&(key, name, _, step)) = SLIDERS.iter().find(|k| has(k.2, t)) else { return sorry("Bạn muốn kéo thanh nào? Ví dụ: \"tăng sáng 0.5\", \"giảm tương phản 10\", \"highlights -30\".") };
    let less = match key { "exposure" => has(r"\btoi\b", t), "temp" => has(r"\b(lanh|xanh)\b", t), "saturation" => has(r"\bnhat\b", t), _ => false };
    let too = has(r"\bqua\b", t);
    // "tối hơn" là giảm sáng, "giảm tối" là tăng sáng, "tối quá" cũng là tăng; "sáng quá", "vàng quá" là giảm
    let sign = if less { if too || s.up < 0 && !has("toi (hon|di)|lanh hon", t) { 1.0 } else { -1.0 } } else if too && s.up == 0 { -1.0 } else if s.up == 0 { 1.0 } else { s.up as f32 };
    let (lo, hi) = match key { "exposure" => (-5.0, 5.0), "sharp_amount" => (0.0, 150.0), _ => (-100.0, 100.0) };
    let n = s.num.map(|n| if key == "exposure" && n.abs() > 5.0 { n / 100.0 * 2.0 } else { n }); // "tăng sáng 20" (%): 100 % là 2 EV
    let i = by_name(key).unwrap();
    let ids = match items(s) { Ok(v) => v, Err(e) => return e };
    let (to, signed, much) = (s.to, s.signed, s.much);
    let new = move |old: f32| { let v = match n { Some(n) if to => n, Some(n) => old + if signed { n } else { sign * n.abs() }, None => old + sign * step * much }; let v = v.clamp(lo, hi); if key == "exposure" { (v * 100.0).round() / 100.0 } else { v.round() } };
    let before = photo(ids[0]).map_or(0.0, |p| p.edit.get(i));
    let after = new(before);
    let say = |v: f32| if key == "exposure" { format!("{v:+.2}") } else { format!("{v:+.0}") };
    if after == before { return done(format!("<b>{name}</b> đang ở mức tới hạn rồi ({}).", say(before))) }
    let text = format!("<b>{name}</b> {} → <b>{}</b> cho {}.", say(before), say(after), count(&ids));
    put(ids, &format!("{name} (trợ lý)"), move |old| { let mut e = old.clone(); e.set(i, new(old.get(i))); e });
    undoable(text)
}

fn cull(s: &Said, what: &str) -> Reply {
    if let Err(e) = items(&Said { all: true, ..s.clone() }) { return e }
    crate::settings::set_open("sift", true);
    let off = s.off && !what.is_empty();
    let least = s.num.filter(|n| (5.0..=95.0).contains(n)).unwrap_or(30.0);
    let name = match what { "blur" => "Chủ thể mờ", "whole" => "Cắt đầu, cắt chân", "eyes" => "Nhắm mắt", "dup" => "Trùng, giữ tấm đẹp", "face" => "Không có mặt người", _ => "" };
    sift::rule(|r| match what { "blur" => r.subject = (!off).then_some(least), "whole" => r.whole = !off, "eyes" => { r.eyes = (!off).then_some(15.0); r.blink |= !off } "dup" => r.best = !off, "face" => r.need_face = !off, _ => {} });
    if what == "whole" { team::regroup() }
    if off { return done(format!("Đã tắt <b>{name}</b>.")) }
    go_grid();
    // đã lọc hết rồi mà còn bảo lọc: là muốn lọc lại từ đầu
    if what.is_empty() && sift::left() == 0 { sift::again(false) } else { sift::run() }
    later(format!("Đang lọc{}. Ảnh không đạt chỉ bị đánh dấu, không bị xoá.", if name.is_empty() { String::new() } else { format!(" theo <b>{name}</b>") }), false)
}

pub fn go_grid() {
    if *PAGE.peek() != Page::Grid { *PAGE.write() = Page::Grid }
}

fn moment(s: &Said) -> Reply {
    if let Err(e) = items(&Said { all: true, ..s.clone() }) { return e }
    crate::settings::set_open("sift", true);
    if s.off { sift::want(|w| w.on = false); return done("Đã tắt lọc theo khoảnh khắc.") }
    const WORDS: [(&str, &str); 7] = [("tranh", "tranh bong|tranh chap|va cham|xoac bong"), ("thủ môn", "thu mon|bat bong|can pha"), ("ăn mừng", "an mung|cam xuc|vui mung"), ("nghi thức", "doi hinh|nghi thuc|bat tay|chao san"), ("khán giả", "khan gia|toan canh|co dong vien"), ("bên lề", "ben le|huan luyen vien|hlv|trong tai"), ("bóng", "co bong|dan bong|sut bong|chuyen bong|di bong")];
    let kind = WORDS.iter().find(|w| has(w.1, &s.flat)).and_then(|w| KINDS.iter().position(|k| k.0.to_lowercase().contains(w.0)));
    let n = s.num.unwrap_or(0.0).max(0.0) as usize;
    sift::want(|w| { w.on = true; w.most = if kind.is_some() { 0 } else { n } });
    go_grid();
    sift::run();
    let text = format!("Đang xem từng ảnh là khoảnh khắc gì{}. Tiến độ ở thanh trên cùng.", if n > 0 && kind.is_none() { format!(", rồi chọn <b>{n} ảnh</b> đủ cảnh nhất") } else { String::new() });
    let note: Option<Rc<dyn Fn() -> String>> = kind.map(|k| Rc::new(move || {
        let n = PHOTOS.peek().iter().filter(|p| p.moment.is_some_and(|m| m.kind as usize == k)).count();
        if n > 0 { *SHOW.write() = Show::Kind(k as u8) }
        format!("Có <b>{n} ảnh</b> {}{}", KINDS[k].0.to_lowercase(), if n > 0 { ", lưới đang chỉ hiện các ảnh này." } else { "." })
    }) as Rc<dyn Fn() -> String>);
    Reply::Done { text, wait: true, undo: false, note, more: vec![] }
}

fn skin(s: &Said) -> Reply {
    let ids = match items(s) { Ok(v) => v, Err(e) => return e };
    if s.off { put(ids.clone(), "Tắt trắng da", |old| { let mut e = old.clone(); e.skin.amt = 0.0; e }); return undoable(format!("Đã tắt trắng da cho {}.", count(&ids))) }
    let (level, much) = (s.num.map(|n| n.abs().min(100.0)), s.much);
    let look = if s.flat.contains("beauty") { Some(1) } else if s.flat.contains("trang sang") { Some(2) } else { None };
    let to = move |now: f32| level.unwrap_or(if now > 0.0 { (now + 25.0 * much).min(100.0) } else { 30.0 * if much > 1.0 { 2.0 } else { 1.0 } });
    let after = to(photo(ids[0]).map_or(0.0, |p| p.edit.skin.amt));
    put(ids.clone(), "Trắng da", move |old| { let mut e = old.clone(); e.skin.amt = to(e.skin.amt); if let Some(l) = look { e.skin.look = l } e });
    acts::find_skin();
    undoable(format!("Đã làm trắng da cho {}, mức <b>{after:.0}</b>. Các thanh Mức, Sáng, Hồng, Đậm nằm ở khối Da người.", count(&ids)))
}

fn teeth(s: &Said) -> Reply {
    let ids = match items(s) { Ok(v) => v, Err(e) => return e };
    if s.off { put(ids.clone(), "Tắt làm trắng răng", |old| { let mut e = old.clone(); e.retouch.teeth = 0.0; e }); return undoable(format!("Đã tắt làm trắng răng cho {}.", count(&ids))) }
    let (level, much) = (s.num.map(|n| n.abs().min(100.0)), s.much);
    let to = move |now: f32| level.unwrap_or(if now > 0.0 { (now + 25.0 * much).min(100.0) } else { 40.0 });
    let after = to(photo(ids[0]).map_or(0.0, |p| p.edit.retouch.teeth));
    put(ids.clone(), "Làm trắng răng", move |old| { let mut e = old.clone(); e.retouch.teeth = to(e.retouch.teeth); e });
    undoable(format!("Đã làm trắng răng cho {}, mức <b>{after:.0}</b>. Người ngậm miệng thì không đổi gì. Chỉnh thêm ở tab Retouch.", count(&ids)))
}

fn denoise(s: &Said) -> Reply {
    let ids = match items(s) { Ok(v) => v, Err(e) => return e };
    if s.off { put(ids.clone(), "Tắt Smart Denoise", |old| { let mut e = old.clone(); e[Dial::Clean] = 0.0; e }); return undoable(format!("Đã tắt Smart Denoise cho {}.", count(&ids))) }
    spawn_forever(clean(ids.clone()));
    let note: Rc<dyn Fn() -> String> = Rc::new(|| NOTE.peek().clone());
    Reply::Done { text: format!("Đang đo xem ảnh nào bị nhiễu trong {}.", count(&ids)), wait: true, undo: true, note: Some(note), more: vec![] }
}

/// Bật Smart Denoise cho những ảnh có nhiễu.
pub async fn clean(ids: Vec<u32>) {
    let noisy = std::cell::RefCell::new(vec![]);
    crew::each(&ids, "Đang đo nhiễu", || true, |id| { let noisy = &noisy; async move {
        let Some(p) = photo(id) else { return };
        let v = crew::run(move || refine::advise(&p)).await.unwrap_or(0.0);
        if v > 0.0 { noisy.borrow_mut().push((id, v)) }
    } }).await;
    let noisy = noisy.into_inner();
    let n = noisy.len();
    for (id, v) in &noisy { change(&[*id], |p| { let mut e = p.edit.clone(); e[Dial::Clean] = *v; p.step("Smart Denoise", e) }) }
    crew::refresh(noisy.into_iter().map(|n| n.0).collect()).await;
    refine::start();
    *NOTE.write() = if n == 0 { "Ảnh sạch, không cần khử nhiễu.".into() } else { format!("Smart Denoise: {n} ảnh có nhiễu, đang khử ở nền.") };
}

fn white(s: &Said) -> Reply {
    let ids = match items(s) { Ok(v) => v, Err(e) => return e };
    if has("nhu luc chup|goc|bo", &s.flat) { put(ids.clone(), "White Balance: như lúc chụp", |old| Edit { temp: 0.0, tint: 0.0, ..old.clone() }); return undoable(format!("Đã trả cân bằng trắng về như lúc chụp cho {}.", count(&ids))) }
    let list = ids.clone();
    spawn_forever(async move {
        crew::each(&list, "Auto White Balance", || true, |id| async move {
            let Some(p) = photo(id) else { return };
            if let Some(Ok((t, n))) = crew::run(move || crew::small(&p).map(|s| ces_core::measure::auto_wb(&s.plane()))).await { change(&[id], |p| p.step("Auto White Balance", Edit { temp: t, tint: n, ..p.edit.clone() })) }
        }).await;
        crew::refresh(list).await;
    });
    later(format!("Đang cân bằng trắng cho {}.", count(&ids)), true)
}

fn preset_by_name(s: &Said) -> Reply {
    let ask = format!(" {} ", regex(r"\b(ap|dung|chon|doi|preset|mau|cho|anh|nay|tat ca|cac|cai|giup|toi|minh|voi|di)\b").replace_all(&s.flat, " ").split_whitespace().collect::<Vec<_>>().join(" "));
    let mine = preset::MINE.peek().clone();
    let score = |n: &str| { let p = plain(n); let w: BTreeSet<&str> = p.split_whitespace().collect(); w.iter().filter(|w| ask.contains(&format!(" {w} "))).map(|w| w.len()).sum::<usize>() as f32 / p.replace(' ', "").len().max(4) as f32 };
    let mut all: Vec<(f32, &preset::Preset)> = preset::builtin().iter().chain(&mine).map(|p| (score(&p.name), p)).collect();
    all.sort_by(|a, b| b.0.total_cmp(&a.0));
    if all.first().is_none_or(|a| a.0 < 0.55) { return Reply::Sorry(format!("Bạn muốn preset nào? Ví dụ: {}.", all.iter().take(4).map(|p| format!("\"áp preset {}\"", super::safe(&p.1.name))).collect::<Vec<_>>().join(", "))) }
    let ids = match items(s) { Ok(v) => v, Err(e) => return e };
    preset::apply(ids.clone(), all[0].1);
    undoable(format!("Đã áp preset <b>{}</b> cho {}.", super::safe(&all[0].1.name), count(&ids)))
}

fn select(s: &Said) -> Reply {
    if PHOTOS.peek().is_empty() { return sorry("Chưa mở thư mục ảnh nào.") }
    if has(r"\bdao\b", &s.flat) { let had = PICKED.peek().clone(); acts::select(|p| !had.contains(&p.id)) }
    else if s.off || has(r"\bbo chon\b", &s.flat) { PICKED.write().clear(); return done("Đã bỏ chọn.") }
    else {
        let v: Vec<u32> = shown().into_iter().filter_map(photo).filter(|p| match s.stars { Some(n) => p.stars == n, None if s.tagged || s.flat.contains("tag") => p.flag == Flag::Tag, None => true }).map(|p| p.id).collect();
        if v.is_empty() { return sorry("Không có ảnh nào như vậy đang hiện trên lưới.") }
        choose(&v);
    }
    done(format!("Đang chọn {} ảnh.", PICKED.peek().len()))
}

fn filter(s: &Said) -> Reply {
    go_grid();
    let t = &s.flat;
    if let Some(n) = s.stars { *LEAST.write() = n; return done(format!("Lưới đang hiện ảnh từ {n} sao ({} ảnh).", shown().len())) }
    let (show, name) = if has("bi loai|anh loai", t) { (Show::Rejected, "Bị loại") } else if has(r"\btag\b|co co", t) { (Show::Tagged, "Đã Tag") } else if has("chua xem", t) { (Show::Fresh, "Chưa xem") } else if has("da chinh", t) { (Show::Edited, "Đã chỉnh") } else { (Show::All, "Tất cả") };
    if show == Show::All { (*LEAST.write(), *HUE.write()) = (0, 0); FIND.write().clear() }
    *SHOW.write() = show;
    done(format!("Lưới đang hiện: <b>{name}</b> ({} ảnh).", shown().len()))
}

/// Xuất luôn phải bấm nút.
pub fn send(ids: Vec<u32>) -> Reply {
    let v: Vec<u32> = ids.into_iter().filter(|i| photo(*i).is_some_and(|p| !p.out())).collect();
    if v.is_empty() { return sorry("Các ảnh này đều đang bị loại nên không xuất.") }
    let o = crate::settings::SETTINGS.peek().out.clone();
    let n = v.len();
    Reply::Ask { text: format!("Xuất {} theo thiết lập đang có ở tab Export ({})?", count(&v), o.brief()), button: format!("Xuất {n} ảnh"), run: Rc::new(move || { export::to(v.clone(), crate::settings::SETTINGS.peek().out.clone()); done(format!("Đang xuất {n} ảnh. Tiến độ ở thanh trên cùng.")) }) }
}

macro_rules! ids { ($s:expr) => { match items($s) { Ok(v) => v, Err(e) => return e } } }

pub fn act(key: &str, s: &Said) -> Reply {
    let t = s.flat.clone();
    match key {
        "open" => { crate::desk::home::ask(); done("Đã mở.") }
        "ingest" => { take::ask(); done("Đã mở cửa sổ Ingest.") }
        "live" => {
            let on = !s.off;
            if on && PHOTOS.peek().is_empty() && folder::FOLDER.peek().is_none() { return sorry("Mở thư mục mà máy ảnh đang gửi ảnh vào trước, rồi tôi bật Live Ingest.") }
            folder::live_on(on);
            done(if on { "Đã bật <b>Live Ingest</b>: ảnh mới vào thư mục là hiện lên lưới." } else { "Đã tắt Live Ingest." })
        }
        "cam_ftp" => sheet(Sheet::FtpCam, "Đã mở."),
        "ftp_get" => sheet(Sheet::FtpGet, "Đã mở."),
        "tether" => { tether::ask(); done("Đã mở Tethered Capture.") }
        "cull" => cull(s, ""), "cull_blur" => cull(s, "blur"), "cull_cut" => cull(s, "whole"), "cull_eyes" => cull(s, "eyes"), "cull_dup" => cull(s, "dup"), "cull_face" => cull(s, "face"),
        "players" => {
            if let Err(e) = items(&Said { all: true, ..s.clone() }) { return e }
            crate::settings::set_open("sift", true);
            let n = s.num.unwrap_or(0.0).max(0.0) as usize;
            team::set(|t| (t.on, t.most) = (true, n));
            go_grid();
            sift::run();
            later(format!("Đang nhận dạng cầu thủ{}. Tiến độ ở thanh trên cùng.", if n > 0 { format!(" và chọn <b>{n} ảnh</b> đẹp nhất, chia đều cho mọi người") } else { String::new() }), false)
        }
        "moments" => moment(s),
        "cull_clear" => { sift::rule(|r| *r = ces_core::cull::Rules { whole: false, subject: None, face: None, need_face: false, light: false, best: false, eyes: None, ..r.clone() }); sift::want(|w| w.on = false); team::set(|t| t.on = false); done("Đã tắt mọi tiêu chí, các dấu loại tự động đã được bỏ.") }
        "tag" => { let v = ids!(s); choose(&v); acts::flag_to(if s.off { Flag::None } else { Flag::Tag }); done(format!("Đã {} {}.", if s.off { "bỏ Tag" } else { "Tag" }, count(&v))) }
        "reject" => { let v = ids!(s); choose(&v); acts::flag_to(if s.off { Flag::None } else { Flag::Reject }); done(format!("Đã đánh dấu loại {}. Bấm <b>X</b> để lấy lại.", count(&v))) }
        "stars" => {
            let Some(n) = s.stars.or(s.num.filter(|n| (0.0..=5.0).contains(n)).map(|n| n as u8)) else { return sorry("Mấy sao ạ? Ví dụ: \"chấm 4 sao\".") };
            let v = ids!(s); choose(&v); acts::stars_to(n); done(format!("Đã chấm {n} sao cho {}.", count(&v)))
        }
        "label" => {
            let Some(k) = [(0u8, r"\b(xoa|bo)\b"), (1, r"\bdo\b"), (2, r"\bvang\b"), (4, r"\bxanh (duong|lam|bien|nuoc|da troi)\b"), (3, r"\bxanh\b"), (5, r"\btim\b")].iter().find(|k| has(k.1, &t)).map(|k| k.0) else { return sorry("Nhãn màu gì ạ: đỏ, vàng, xanh lá, xanh dương hay tím?") };
            let v = ids!(s); choose(&v); acts::label_to(k);
            done(if k > 0 { format!("Đã gắn nhãn <b>{}</b> cho {}.", LABELS[k as usize].0, count(&v)) } else { format!("Đã xoá nhãn của {}.", count(&v)) })
        }
        "select" => select(s),
        "filter" => filter(s),
        "sort" => { let (k, n) = if has("dao|moi nhat|nguoc", &t) { (Sort::Newest, "mới nhất trước") } else if t.contains("ten") { (Sort::Name, "tên file") } else if has("diem|dep|chat luong", &t) { (Sort::Best, "điểm đẹp nhất") } else { (Sort::Taken, "giờ chụp") }; *SORT.write() = k; done(format!("Đã xếp theo <b>{n}</b>.")) }
        "thumbs" => { let d = if s.up < 0 || has("thu nho|to qua", &t) { -40i32 } else { 40 }; crate::settings::tweak(|s| s.cell = (s.cell as i32 + d).clamp(120, 420) as u32); done("Đã đổi cỡ ô ảnh.") }
        "delete" => { let n = PHOTOS.peek().iter().filter(|p| p.out()).count(); if n == 0 { return sorry("Không có ảnh nào đang bị loại.") } sheet(Sheet::Trash(true), &format!("Có {n} ảnh bị loại. App đang hỏi bạn xác nhận, xoá xong ảnh nằm trong Thùng rác.")) }
        "copyto" => { ids!(s); sheet(Sheet::Send(false), "Đã mở.") }
        "rename" => { ids!(s); sheet(Sheet::Rename, "Đã mở.") }
        "caption" => { let v = ids!(s); choose(&v); sheet(Sheet::Caption, "Đã mở.") }
        "print" => { let v = ids!(s); choose(&v); sheet(Sheet::Print, "Đã mở.") }
        "outside" => { let v = ids!(s); crate::files::outside(v, false); done("Đã mở.") }
        "slides" => { ids!(s); show::start(); done("Đang trình chiếu, <b>Esc</b> để dừng.") }
        "big" => { ids!(s); go(Page::View); done("Đang xem ảnh lớn. <b>Z</b> để xem 100 %, <b>Esc</b> về lưới.") }
        "full" | "tone" | "mix" => { let v = ids!(s); if busy() { return sorry("App đang bận việc khác, xong rồi bạn bảo lại nhé.") } let (k, n) = match key { "full" => (3, "FULL AUTO"), "tone" => (1, "AI Auto Tone"), _ => (2, "Auto của Color Mixer") }; acts::auto_for(v.clone(), k); later(format!("Đang chạy <b>{n}</b> cho {}. Không tự xuất.", count(&v)), true) }
        "skin" => skin(s),
        "teeth" => teeth(s),
        "denoise" => denoise(s),
        "flicker" => { ids!(s); flick::scan(); later("Đang dò nháy đèn. Ảnh bị nháy được đánh dấu trên lưới.".into(), false) }
        "slider" => slider(s),
        "wb" => white(s),
        "bw" => { let v = ids!(s); let on = !(s.off || has(r"\b(sang|ve|lai) mau\b|co mau", &t)); put(v.clone(), if on { "Đen trắng" } else { "Ảnh màu" }, move |old| Edit { bw: on, ..old.clone() }); undoable(format!("Đã chuyển {} sang {}.", count(&v), if on { "đen trắng" } else { "ảnh màu" })) }
        "preset" => preset_by_name(s),
        "undo" => { undo(); done("Đã hoàn tác một bước.") }
        "reset" => { let v = ids!(s); Reply::Ask { text: format!("Xoá hết chỉnh sửa của {}? Ảnh gốc không đổi, và vẫn hoàn tác được.", count(&v)), button: "Xoá chỉnh sửa".into(), run: Rc::new(move || { acts::apply(v.clone(), "Reset", |_| Edit::default()); undoable(format!("Đã xoá hết chỉnh sửa của {}.", count(&v))) }) } }
        "sync" => { if PICKED.peek().len() < 2 { return sorry("Mở ảnh mẫu trước, giữ <b>Ctrl</b> bấm chọn thêm các ảnh kia, rồi bảo tôi lại nhé.") } if has("goc|dong bo mau", &t) { tones::together(); return later("Đang đồng bộ màu theo ảnh đang xem.".into(), true) } sheet(Sheet::Sync(true), "Đã mở Sync: chọn những mục muốn chép rồi bấm Synchronize.") }
        "before" => if *PAGE.peek() == Page::Develop { let on = *BEFORE.peek(); *BEFORE.write() = !on; done("Đã bật tắt xem ảnh gốc (phím <b>\\</b>).") } else { let on = *ORIGIN.peek(); *ORIGIN.write() = !on; done(if on { "Đang hiện bản đã chỉnh." } else { "Đang hiện ảnh gốc." }) },
        "crop" | "spot" | "shape" => {
            let v = ids!(s);
            if key == "crop" && has(r"\b(xoa|bo) crop\b", &t) { acts::apply(v.clone(), "Bỏ crop", |old| { let mut e = old.clone(); e.set_crop(None); e }); return undoable(format!("Đã bỏ crop của {}.", count(&v))) }
            go(Page::Develop);
            tools::hold(match key { "crop" => Tool::Crop, "spot" => Tool::Spot, _ => Tool::Shape });
            done(match key { "crop" => "Đã mở khung crop. Kéo góc để đổi cỡ, kéo ngoài khung để xoay, <b>Enter</b> là xong.", "spot" => "Đã bật Spot Removal: nhấp vào vết cần xoá.", _ => "Đã mở Nắn dáng: chọn người rồi kéo các thanh." })
        }
        "mask" => {
            ids!(s);
            let kind = [(Kind::Back, r"\bnen\b|hau canh|phong nen", "nền"), (Kind::Sky, r"\btroi\b", "bầu trời"), (Kind::Skin, r"\bda\b", "da"), (Kind::Teeth, r"\brang\b", "răng"), (Kind::Subject, r"\bnguoi\b|chu the", "chủ thể")].into_iter().find(|k| has(k.1, &t));
            go(Page::Develop);
            tools::hold(Tool::Mask);
            match kind { Some((k, _, n)) => { local::begin(k, None); done(format!("Đang tạo mask <b>{n}</b>. AI tìm vùng xong thì kéo các thanh trong ngăn Masking.")) } None => done("Đã mở Masking. Chọn Chủ thể, Nền, Da, Răng, Bầu trời hoặc tự tô.") }
        }
        "merge" => { if PICKED.peek().len() < 2 { return sorry("Chọn ít nhất 2 ảnh để ghép nhé.") } fuse::ask(if has("pano|toan canh", &t) { Fuse::Pano } else { Fuse::Hdr }); done("Đã mở cửa sổ ghép ảnh.") }
        "retouch" => { ids!(s); go(Page::Retouch); done("Đã mở.") }
        "export" => { let v = ids!(s); send(v) }
        "export_tag" => { let v = ids!(&Said { tagged: true, all: false, ..s.clone() }); send(v) }
        "logo" => {
            if s.off || has(r"\b(gan|bat|them|chen)\b", &t) { let on = !s.off; crate::settings::tweak(|x| x.out.mark_on = on); return done(if on { "Đã bật logo: ảnh xuất ra sẽ có logo. Đổi hình, vị trí ở tab Export → Watermarking." } else { "Đã tắt gắn logo khi xuất." }) }
            sheet(Sheet::Mark, "Đã mở phần sửa logo.")
        }
        "ftp_up" => sheet(Sheet::FtpPut, "Đã mở."),
        "tab" => {
            let Some((p, n)) = [(Page::Grid, r"cull|luoi|loc anh", "Culling"), (Page::Develop, r"develop|chinh mau|chinh anh", "Develop"), (Page::Retouch, r"retouch|da mat", "Retouch"), (Page::Export, r"export|xuat", "Export")].into_iter().find(|k| has(k.1, &t)).map(|k| (k.0, k.2)) else { return sorry("Bạn muốn mở tab nào: Culling, Develop, Retouch hay Export?") };
            if p != Page::Grid { ids!(&Said { all: true, ..s.clone() }); }
            go(p);
            done(format!("Đã sang tab <b>{n}</b>."))
        }
        "settings" | "speed" => sheet(Sheet::Prefs, "Đã mở Cài đặt."),
        "keys" => sheet(Sheet::Keys, "Đã mở bảng phím tắt."),
        "learn" => sheet(Sheet::Learn, "Đã mở Learn."),
        "tour" => { crate::desk::tour::here(); done("Bắt đầu nhé.") }
        "book" | "news" => { crate::desk::tour::help(if key == "news" { "Có gì mới" } else { "" }); done("Đã mở sách hướng dẫn.") }
        _ => sorry("Việc này tôi chỉ hướng dẫn được, chưa làm thay được."),
    }
}

pub fn undo() {
    if *PAGE.peek() == Page::Grid { acts::unbatch() } else { acts::undo(-1) }
}

/// Mức hạ vùng sáng, thử từ nhẹ tới mạnh: Highlights, Whites, Exposure.
const EASE: [(f32, f32, f32); 8] = [(0.0, 0.0, 0.0), (-15.0, 0.0, 0.0), (-30.0, -8.0, 0.0), (-45.0, -15.0, 0.0), (-60.0, -25.0, -0.1), (-70.0, -35.0, -0.2), (-80.0, -45.0, -0.35), (-90.0, -60.0, -0.5)];

/// Ảnh đã chỉnh mà cháy sáng thì hạ Highlights, Whites rồi mới tới Exposure, vừa đủ để hết. Chỗ ảnh gốc đã trắng xoá thì không tính.
pub fn unburn(p: &Photo) -> Result<Option<Edit>, String> {
    let s = crew::base(p, 400)?;
    let burnt = |v: &[f32]| -> Vec<bool> { v.chunks_exact(3).map(|q| { let (lo, hi) = (q[0].min(q[1]).min(q[2]), q[0].max(q[1]).max(q[2])); lo > 0.985 || hi > 0.998 && lo > 0.9 }).collect() };
    let had = burnt(&s.v);
    let e = p.edit.live();
    for (k, (h, w, x)) in EASE.iter().enumerate() {
        let new = Edit { highlights: (e.highlights + h).max(-100.0), whites: (e.whites + w).max(-100.0), exposure: ((e.exposure + x) * 100.0).round() / 100.0, ..e.clone() };
        let bad = burnt(&ces_core::photo::render(&s.v, s.w, s.h, &new)).iter().zip(&had).filter(|(b, h)| **b && !**h).count();
        if bad as f32 <= 0.004 * had.len() as f32 || k == EASE.len() - 1 {
            return Ok((k > 0).then(|| Edit { highlights: new.highlights, whites: new.whites, exposure: new.exposure, ..p.edit.clone() }));
        }
    }
    Ok(None)
}
