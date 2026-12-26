//! Yêu cầu trọn gói (wish.rs) -> kế hoạch cho người dùng xem, rồi các bước để trợ lý chạy lần lượt. Bước nào cũng dùng đúng việc có sẵn: Lọc, FULL AUTO,
//! khối Da người... nên hoàn tác như khi người dùng tự làm, và các ô trong app hiện đúng những gì đã đặt. Xuất vẫn phải bấm nút xác nhận.
use super::{acts::{self, choose, done, go_grid, items, later, Reply, Run}, brain::Said, wish::Wish};
use crate::{acts::{auto_for, flag_to}, crew, model::*, settings, sift, team};
use ces_core::cull::Rules;
use dioxus::{core::spawn_forever, prelude::*};
use std::rc::Rc;

fn pool() -> usize {
    PHOTOS.peek().iter().filter(|p| p.flag != Flag::Reject).count()
}

/// Số ảnh muốn lấy, 0 là không giới hạn.
fn number(w: &Wish) -> usize {
    w.count.unwrap_or_else(|| w.share.map_or(0, |s| ((pool() as f32 * s).round() as usize).max(1)))
}

fn join(v: &[&str]) -> String {
    match v { [a] => a.to_string(), v => format!("{} và {}", v[..v.len() - 1].join(", "), v[v.len() - 1]) }
}

/// Kế hoạch, dạng các dòng đánh số.
pub fn show(w: &Wish) -> Result<String, Reply> {
    items(&Said { all: true, ..Said::new("") })?;
    let (n, mut out) = (number(w), vec![]);
    if w.picks() {
        let mut bad = vec!["mờ", "quá sáng hoặc quá tối", "người bị cắt đầu, cắt chân"];
        if w.need.contains("eyes") { bad.push("nhắm mắt") }
        if w.need.contains("face") { bad.push("không thấy mặt") }
        out.push(format!("Lọc <b>{} ảnh</b>: bỏ ảnh {}{}.", pool(), join(&bad), if w.need.contains("dup") || n > 0 && w.per.is_none() { "; ảnh trùng chỉ giữ tấm đẹp nhất" } else { "" }));
        if n > 0 || w.per.is_some() {
            out.push(format!("{}{}{}.", if n > 0 { format!("Chọn <b>{n} ảnh</b> đẹp nhất") } else { "Chọn ảnh đẹp nhất của từng người".into() }, w.per.map_or(", chia đều cho mọi người".into(), |p| format!(", mỗi người tối đa <b>{p} tấm</b>")), if w.moment { ", ưu tiên khoảnh khắc đẹp (tranh bóng, ăn mừng, biểu cảm)" } else { "" }));
        }
    }
    if w.edit == Some(true) {
        out.push(format!("FULL AUTO riêng từng ảnh: sáng theo da, cân màu{}{}{}{}.", match w.skin { Some(0) => String::new(), s => format!(", trắng da mức {}", s.unwrap_or(30)) }, if w.smooth { ", mịn da" } else { "" }, if w.teeth { ", làm trắng răng" } else { "" }, if w.clean { ", khử nhiễu ảnh nào bị nhiễu" } else { "" }));
        if w.unburnt { out.push("Soi lại từng ảnh: tấm nào cháy sáng thì hạ vùng sáng xuống tới khi hết.".into()) }
    }
    if w.tag { out.push("Gắn Tag các ảnh đã chọn.".into()) }
    out.push(if w.out == Some(true) { "Xong thì hỏi bạn rồi xuất." } else { "Để ảnh đã chọn trên lưới cho bạn xem lại, không tự xuất." }.into());
    Ok(format!("Tôi hiểu thế này:<br>{}<br><i>Muốn đổi thì nói thêm, ví dụ \"50 tấm thôi\", \"mỗi người 2 tấm\", \"không cần trắng da\".</i>", out.iter().enumerate().map(|(i, t)| format!("<b>{}.</b> {t}", i + 1)).collect::<Vec<_>>().join("<br>")))
}

/// Các bước chạy lần lượt.
pub fn steps(w: &Wish) -> Vec<Run> {
    let mut out: Vec<Run> = vec![];
    let mut add = |f: fn(&Wish) -> Reply| { let w = w.clone(); out.push(Rc::new(move || f(&w))) };
    if w.picks() { add(cull) }
    if w.edit == Some(true) {
        add(edit);
        add(finish);
        if w.unburnt { add(ease) }
    }
    add(end);
    out
}

/// Ảnh mà các bước sau làm: vừa chọn xong, hoặc ảnh người dùng nhắm tới nếu không có bước chọn.
fn kept(w: &Wish) -> Result<Vec<u32>, Reply> {
    if !w.picks() { return items(&Said::new(&w.text)) }
    let v: Vec<u32> = PHOTOS.peek().iter().filter(|p| p.report.is_some() && !p.out()).map(|p| p.id).collect();
    if v.is_empty() { Err(Reply::Sorry("Không ảnh nào qua được bước lọc, nên tôi dừng ở đây. Bạn nới tiêu chí ở mục <b>Lọc tự động</b> rồi thử lại nhé.".into())) } else { Ok(v) }
}

fn cull(w: &Wish) -> Reply {
    settings::set_open("sift", true);
    let n = number(w);
    let need = |k: &str| w.need.contains(k);
    let old = sift::RULES.peek().clone();
    *sift::RULES.write() = Rules { whole: true, subject: old.subject.or(Some(30.0)), face: old.face, need_face: need("face"), light: true, best: need("dup") || n > 0 && w.per.is_none(), blink: true, emotion: true, eyes: need("eyes").then_some(15.0) };
    if w.moment { *WANT.write() = Want { on: true, skip: [false; 8], most: 0 } }
    if n > 0 || w.per.is_some() { team::set(|t| (t.on, t.most, t.each) = (true, n, w.per.unwrap_or(0))) }
    go_grid();
    sift::run();
    let w = w.clone();
    let note: Rc<dyn Fn() -> String> = Rc::new(move || {
        let Ok(ids) = kept(&w) else { return "Không ảnh nào qua được bước lọc.".into() };
        let mut text = format!("Còn <b>{} ảnh</b>", ids.len());
        let who = team::WHO.peek();
        let mut each: std::collections::HashMap<usize, usize> = Default::default();
        ids.iter().filter_map(|i| who.get(i).copied().flatten()).for_each(|k| *each.entry(k).or_default() += 1);
        let top = each.values().copied().max().unwrap_or(0);
        if !each.is_empty() { text += &format!(", của {} người, nhiều nhất {top} tấm một người", each.len()) }
        if n > 0 && ids.len() > n { text += " (ảnh bạn đã Tag luôn được giữ)" }
        if n > 0 && ids.len() < n { text += &format!(". Chỉ bấy nhiêu ảnh đạt, ít hơn {n} tấm bạn muốn") } else if w.per.is_some_and(|p| top > p) { text += &format!(". Không đủ người để giữ mức {} tấm, nên tôi lấy thêm cho đủ {n}", w.per.unwrap()) }
        text + "."
    });
    Reply::Done { text: format!("Đang lọc {} ảnh. Ảnh chưa xem lần nào thì AI phải xem trước, tiến độ ở thanh trên cùng.", pool()), wait: true, undo: false, note: Some(note), more: vec![] }
}

macro_rules! ids { ($w:expr) => { match kept($w) { Ok(v) => v, Err(e) => return e } } }

fn edit(w: &Wish) -> Reply {
    let v = ids!(w);
    let n = v.len();
    auto_for(v, 3);
    Reply::Done { text: format!("Đang FULL AUTO {n} ảnh."), wait: true, undo: true, note: Some(Rc::new(move || format!("Đã chỉnh {n} ảnh."))), more: vec![] }
}

/// Phần FULL AUTO không làm theo ý riêng: mức trắng da, mịn da, răng, khử nhiễu.
fn finish(w: &Wish) -> Reply {
    let v = ids!(w);
    if w.skin.is_some() || w.smooth || w.teeth {
        let (skin, smooth, teeth) = (w.skin, w.smooth, w.teeth);
        change(&v, |p| {
            let mut e = p.edit.clone();
            if let Some(s) = skin { e.skin.amt = s as f32 }
            if smooth { let t = e.retouch.teeth; e.retouch = crate::dials::LEVELS[0].1; e.retouch.teeth = t }
            if teeth { e.retouch.teeth = 40.0 }
            if e != p.edit { p.step("Trợ lý: da", e) }
        });
        spawn_forever(crew::refresh(v.clone()));
        crate::acts::find_skin();
    }
    if w.clean { spawn_forever(acts::clean(v)); return later(String::new(), false) }
    done("")
}

/// Tấm nào chỉnh xong bị cháy sáng thì hạ xuống.
fn ease(w: &Wish) -> Reply {
    let v = ids!(w);
    let n = v.len();
    let fixed = Rc::new(std::cell::Cell::new(0));
    let count = fixed.clone();
    spawn_forever(async move {
        crew::each(&v, "Đang soi vùng cháy sáng", || true, |id| { let count = &count; async move {
            let Some(p) = photo(id) else { return };
            if let Some(Ok(Some(e))) = crew::run(move || acts::unburn(&p)).await { change(&[id], |p| p.step("Trợ lý: hết cháy sáng", e.clone())); count.set(count.get() + 1) }
        } }).await;
        crew::refresh(v).await;
    });
    Reply::Done { text: "Đang soi vùng cháy sáng từng ảnh.".into(), wait: true, undo: true, more: vec![], note: Some(Rc::new(move || format!("Soi xong {n} ảnh: {}", if fixed.get() > 0 { format!("{} ảnh bị cháy sáng, đã hạ xuống.", fixed.get()) } else { "không ảnh nào bị cháy thêm.".into() }))) }
}

fn tag(v: &[u32]) {
    choose(v);
    flag_to(Flag::Tag);
}

fn end(w: &Wish) -> Reply {
    let v = ids!(w);
    if w.picks() {
        go_grid();
        *ALL_PILES.write() = true; // ảnh cùng người nằm chồng một ô: trải ra cho thấy đủ
        choose(&v);
    }
    if w.tag { tag(&v) }
    let did = if w.tag { format!("{} và gắn Tag {} ảnh. ", if w.picks() { "Đã chọn" } else { "Đã chỉnh" }, v.len()) } else { String::new() };
    if w.out == Some(true) {
        return match acts::send(v) { Reply::Ask { text, button, run } => Reply::Ask { text: did + &text, button, run }, r => r };
    }
    let text = did + &if w.picks() { format!("Xong hết. <b>{} ảnh</b> đó đang được chọn sẵn trên lưới. Bạn lướt lại một lượt, tấm nào chưa ưng thì bấm <b>X</b>.", v.len()) } else { "Xong hết.".into() };
    let mut more: Vec<(String, Run)> = vec![];
    if !w.tag { let v = v.clone(); more.push(("Gắn Tag".into(), Rc::new(move || { tag(&v); done(format!("Đã gắn Tag {} ảnh.", v.len())) }))) }
    more.push(("Xuất...".into(), Rc::new(move || acts::send(v.clone()))));
    Reply::Done { text, wait: false, undo: w.edit == Some(true), note: None, more }
}
