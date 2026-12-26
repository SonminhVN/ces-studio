//! Trợ lý trong app (F2): trả lời cách dùng, chỉ tận nơi, làm thay. Chạy hoàn toàn trên máy, không gửi câu hỏi hay ảnh đi đâu.
pub mod acts;
pub mod brain;
mod plan;
mod wish;

use crate::{both::pause, desk::tour, model::*, settings::{tweak, SETTINGS}};
use acts::{Reply, Run};
use brain::{brain, has, plain, words, Said, Skill, HINT, MAYBE, SURE};
use dioxus::{core::spawn_forever, prelude::*};
use std::{collections::VecDeque, rc::Rc};
use wish::Wish;

type Press = Rc<dyn Fn()>;

/// Một lời thoại, kèm các nút.
#[derive(Clone)]
struct Bubble {
    id: u32,
    mine: bool,
    html: String,
    buttons: Vec<(String, bool, Press)>, // chữ, nút chính, việc làm
    used: bool, // mỗi câu chỉ bấm một lần
}

pub static OPEN: GlobalSignal<bool> = Signal::global(|| false);
static TALK: GlobalSignal<Vec<Bubble>> = Signal::global(Vec::new);
/// Việc vừa nói tới, cho câu "ở đâu", "làm đi": (mã việc, câu đã nói).
static LAST: GlobalSignal<Option<(String, String)>> = Signal::global(|| None);
static TODO: GlobalSignal<VecDeque<Run>> = Signal::global(VecDeque::new);
static PLAN: GlobalSignal<Option<Wish>> = Signal::global(|| None);
static WAITING: GlobalSignal<bool> = Signal::global(|| false);

const SAME: &str = r"^(o dau|cho nao|o cho nao|chi (toi|minh|di|cho toi)|dan toi toi do|nam o dau|no o dau|mo no( ra)?)$";
const GO: &str = r"^(ok |uh |u |vay |the )?(ok|uh|co|dung vay|duoc|lam (di|luon|luon di|giup toi|cho toi|ho toi)|dung roi|dong y|ok lam di|bat no( len)?( di)?|chay di|tien hanh)$";
const NO: &str = r"^(thoi|thoi (khoi|di|dung|bo di)|khoi|huy|huy di|bo di|khong|khong can|dung)$";
const ADD: &str = r"^(them|va|nho|doi|chi|con|uu tien|khong|dung|a|ma|nhung|cho)\b";
const VERBS: &str = " mo bat tat chay lam ap tang giam xuat chon loc loai gan xoa crop cat khu nang ha keo copy chep dan sync dong bo huy hoan tac chuyen doi cham danh tag them dat nhap cho giup hay export upload gui in chieu sua cuu tach tao reset don gom gop lay tim nhan ve qua vao xep dao can khop xoay phuc undo hien chi thu phong de cai dua ";
const KNOWN: usize = 200; // nhớ nhiều nhất bấy nhiêu câu người dùng đã chỉ đúng ý

fn tries() -> &'static [&'static str] {
    match *PAGE.peek() {
        Page::Develop => &["tăng sáng 0.3", "làm mờ nền", "khử nhiễu", "xem ảnh gốc"],
        Page::Retouch => &["làm mịn da thế nào", "xoá mụn ở đâu"],
        Page::Export => &["xuất ảnh cho facebook", "gắn logo ở đâu", "ảnh xuất ra nằm đâu"],
        _ => &["lọc 100 tấm đẹp nhất, mỗi người 2-3 tấm, chỉnh màu, da trắng, không cháy sáng", "full auto tất cả ảnh", "loại ảnh mờ", "xuất ảnh đã tag"],
    }
}

/// Chữ của người dùng, tên file: không để thành thẻ HTML.
pub fn safe(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;")
}

fn add(html: String, mine: bool, buttons: Vec<(String, bool, Press)>) {
    let mut t = TALK.write();
    let id = t.last().map_or(0, |b| b.id + 1);
    t.push(Bubble { id, mine, html, buttons, used: false });
    let extra = t.len().saturating_sub(80);
    t.drain(..extra);
    drop(t);
    crate::both::js("setTimeout(() => { const t = $('.helper .talk'); if (t) t.scrollTop = t.scrollHeight }, 30)".into());
}
fn say(html: impl Into<String>, buttons: Vec<(String, bool, Press)>) {
    add(html.into(), false, buttons)
}
fn button(t: &str, main: bool, f: impl Fn() + 'static) -> (String, bool, Press) {
    (t.into(), main, Rc::new(f))
}
fn asks(list: &[&'static str]) -> Vec<(String, bool, Press)> {
    list.iter().map(|t| { let t: &'static str = t; button(t, false, move || ask(t.into())) }).collect()
}

pub fn toggle() {
    let on = *OPEN.peek();
    *OPEN.write() = !on;
    if !on && TALK.peek().is_empty() { say("Chào bạn. Hỏi tôi cách dùng app, tôi chỉ tận nơi. Hoặc bảo tôi làm luôn, ví dụ:", asks(tries())) }
}

/// [(mã việc, độ chắc)]: câu người dùng từng chỉ đúng ý thì theo đó.
fn guess(text: &str) -> Vec<(String, f32)> {
    let mut got = brain().rank(text);
    if let Some(k) = SETTINGS.peek().helper_known.iter().find(|k| k.0 == words(text).join(" ")).map(|k| k.1.clone()).filter(|k| brain().skill(k).is_some()) {
        got.retain(|g| g.0 != k);
        got.insert(0, (k, 1.0));
    }
    got
}

/// Một câu của người dùng.
pub fn ask(text: String) {
    add(safe(&text), true, vec![]);
    let flat = words(&text).iter().map(|w| plain(w)).collect::<Vec<_>>().join(" ");
    if wished(&text, &flat) { return }
    let last = LAST.peek().clone();
    if let Some((k, t)) = last {
        let s = brain().skill(&k).unwrap();
        if has(SAME, &flat) { return guide(s) }
        if has(GO, &flat) && s.act { return run(act(s, Said::new(&t))) }
    }
    let parts = brain::steps(&text);
    let ways: Vec<(Vec<(String, f32)>, String)> = parts.into_iter().map(|p| (guess(&p), p)).collect();
    if ways.len() > 1 && ways.iter().all(|(r, _)| r[0].1 >= MAYBE && brain().skill(&r[0].0).is_some_and(|s| s.act)) {
        *TODO.write() = ways.into_iter().map(|(r, p)| { let s = brain().skill(&r[0].0).unwrap(); Rc::new(move || act(s, Said::new(&p))) as Run }).collect();
        return next();
    }
    TODO.write().clear();
    answer(&text, guess(&text));
}

/// Câu có nhiều ý -> kế hoạch, chờ gật đầu. Đang có kế hoạch thì câu ngắn kế tiếp là sửa kế hoạch. -> true: đã trả lời.
fn wished(text: &str, flat: &str) -> bool {
    let (w, n) = (wish::read(text), flat.split_whitespace().count());
    let old = PLAN.peek().clone();
    if let Some(p) = old {
        if has(GO, flat) { start(p); return true }
        if has(NO, flat) { halt(); return true }
        let top = brain().rank(text).remove(0);
        let tweak = w.count.is_some() || w.per.is_some() || w.share.is_some() || w.edit == Some(false) || w.out == Some(false) || w.skin == Some(0) || has(ADD, flat);
        if w.ideas() > 0 && n <= 14 && (tweak || top.1 < SURE || !brain().skill(&top.0).is_some_and(|s| s.order)) { return propose(p.over(w)) }
        *PLAN.write() = None; // chuyển sang việc khác
    }
    w.whole(n) && propose(w)
}

fn propose(w: Wish) -> bool {
    match plan::show(&w) {
        Err(e) => { *PLAN.write() = None; run(e) }
        Ok(text) => { *PLAN.write() = Some(w.clone()); say(text, vec![button("Làm luôn", true, move || start(w.clone())), button("Thôi", false, halt)]) }
    }
    true
}

fn start(w: Wish) {
    if *WAITING.peek() || !TODO.peek().is_empty() { return say("Tôi đang làm dở việc trước, xong tôi làm tiếp nhé.", vec![]) }
    *PLAN.write() = None;
    *TODO.write() = plan::steps(&w).into();
    next();
}

fn halt() {
    TODO.write().clear();
    *PLAN.write() = None;
    say("Vậy thôi nhé.", vec![]);
}

fn answer(text: &str, rank: Vec<(String, f32)>) {
    let said = Said::new(text);
    let (k, p) = (brain().skill(&rank[0].0).unwrap(), rank[0].1);
    let find = |n: usize, least: f32, skip: &[&str]| -> Vec<&'static Skill> { rank.iter().take(n).filter(|r| r.1 > least && !skip.contains(&r.0.as_str())).filter_map(|r| brain().skill(&r.0)).collect() };
    if k.key == "other" || p < MAYBE {
        let near = find(3, HINT, &[]);
        // chưa đủ chắc, nhưng ý đúng thường nằm trong mấy việc đầu
        if near.first() == Some(&k) && !near.iter().any(|s| matches!(s.key.as_str(), "other" | "hello" | "thanks" | "who")) { return offer(text, find(3, -1.0, &["dumb"])) }
        return search(text, &rank);
    }
    if k.at.is_none() && !k.act && matches!(k.key.as_str(), "hello" | "who" | "thanks" | "dumb") {
        return say(k.text.clone(), if k.key == "thanks" { vec![] } else { asks(&tries()[..tries().len().min(3)]) });
    }
    *LAST.write() = Some((k.key.clone(), text.into()));
    if p < SURE { return offer(text, find(4, 0.04, &["other"]).into_iter().take(3).collect()) }
    if said.place && k.at.is_some() { say(k.text.clone(), vec![]); return guide(k) }
    let order = k.act && !said.ask && !said.place && (k.order || said.flat.split_whitespace().take(5).any(|w| VERBS.contains(&format!(" {w} "))) || k.key == "slider" && (said.num.is_some() || said.up != 0 || said.flat.contains(" qua")));
    if order { return run(act(k, said)) }
    explain(k, text);
}

fn explain(k: &'static Skill, text: &str) {
    let mut b = vec![];
    if k.at.is_some() { b.push(button("Chỉ cho tôi", true, move || guide(k))) }
    if k.act { let t = text.to_string(); b.push(button(if k.at.is_some() { "Làm luôn" } else { "Mở giúp tôi" }, k.at.is_none(), move || run(act(k, Said::new(&t))))) }
    say(k.text.clone(), b);
}

fn offer(text: &str, near: Vec<&'static Skill>) {
    let mut b: Vec<_> = near.into_iter().map(|s| { let t = text.to_string(); button(&s.name, false, move || chosen(&t, s)) }).collect();
    let t = text.to_string();
    b.push(button("Không phải các việc này", false, move || search(&t, &[])));
    say("Ý bạn là việc nào?", b);
}

/// Người dùng chỉ đúng ý: nhớ câu này.
fn chosen(text: &str, k: &'static Skill) {
    let t = words(text).join(" ");
    tweak(|s| { s.helper_known.retain(|k| k.0 != t); s.helper_known.push((t, k.key.clone())); let extra = s.helper_known.len().saturating_sub(KNOWN); s.helper_known.drain(..extra); });
    answer(text, vec![(k.key.clone(), 1.0)]);
}

/// Không có việc nào khớp: tìm trong sách hướng dẫn.
fn search(text: &str, rank: &[(String, f32)]) {
    if !rank.is_empty() && text.split_whitespace().count() > 7 {
        let mut near: Vec<&'static Skill> = vec![];
        for part in brain::regex(r"[,.;\n]| và | với | để | nhưng | mà | rồi ").replace_all(text, "\u{1}").split('\u{1}').filter(|p| p.split_whitespace().count() > 1) {
            let (k, p) = brain().rank(part).remove(0);
            if p >= 0.4 && !matches!(k.as_str(), "other" | "hello" | "who" | "thanks" | "dumb") { if let Some(s) = brain().skill(&k).filter(|s| !near.contains(s)) { near.push(s) } }
        }
        if near.len() > 1 { return say("Câu này nhiều ý, tôi bắt được mấy việc sau. Bạn cần việc nào?", near.into_iter().take(4).map(|s| { let t = text.to_string(); button(&s.name, false, move || explain(s, &t)) }).collect()) }
    }
    let sure = rank.first().is_none_or(|r| r.0 != "other" || r.1 < 0.8);
    let got: Vec<_> = if sure { brain::book().find(text).into_iter().filter(|g| g.2 > 7.0 && !g.1.is_empty()).collect() } else { vec![] };
    let Some((i, quote, _)) = got.first() else {
        let near: Vec<_> = rank.iter().take(4).filter(|r| r.0 != "other" && r.1 > 0.05).filter_map(|r| brain().skill(&r.0)).take(3).map(|s| { let t = text.to_string(); button(&s.name, false, move || chosen(&t, s)) }).collect();
        return say(format!("Tôi chưa hiểu câu này. Bạn nói cách khác thử nhé{}", if near.is_empty() { ". Tôi chỉ rành những việc trong app." } else { ", hoặc ý bạn là:" }), near);
    };
    let head = brain::book().parts[*i].1.clone();
    let open = |i: usize, main: bool, t: String| button(&t, main, move || tour::help(&brain::book().parts[i].1));
    say(format!("Trong sách hướng dẫn, mục <b>{}</b>:<br>{}", safe(&head), tour::inline(quote)), std::iter::once(open(*i, true, "Đọc cả mục".into())).chain(got[1..].iter().map(|g| open(g.0, false, brain::book().parts[g.0].1.clone()))).collect());
}

/// Mở đúng tab, đúng mục rồi làm sáng chỗ cần bấm.
fn guide(k: &'static Skill) {
    let Some(at) = &k.at else { return say(format!("Việc này không có nút riêng.<br>{}", k.text), vec![]) };
    if matches!(at.page.as_str(), "develop" | "retouch") && PHOTOS.peek().is_empty() { return say("Mở một thư mục ảnh trước đã, rồi tôi chỉ.", vec![]) }
    *OPEN.write() = false;
    tour::point(vec![tour::Step { title: k.name.clone(), text: k.text.clone(), at: Some(at.clone()) }], true);
}

// ------------------------------------------------------------ làm
fn act(k: &Skill, said: Said) -> Reply {
    *LAST.write() = Some((k.key.clone(), said.text.clone()));
    acts::act(&k.key, &said)
}

fn undo_button() -> (String, bool, Press) {
    button("Hoàn tác", false, || { acts::undo(); say("Đã hoàn tác.", vec![]) })
}

fn run(r: Reply) {
    match r {
        Reply::Sorry(t) => { TODO.write().clear(); say(t, vec![]) }
        Reply::Ask { text, button: b, run: f } => say(text, vec![button(&b, true, move || run(f())), button("Thôi", false, halt)]),
        Reply::Done { text, wait, undo, note, more } => {
            if !text.is_empty() {
                let mut b = if undo && !wait { vec![undo_button()] } else { vec![] };
                b.extend(more.into_iter().map(|(t, f)| button(&t, false, move || run(f()))));
                say(text, b);
            }
            if wait {
                *WAITING.write() = true;
                spawn_forever(async move {
                    pause(400).await;
                    // hai lần nhìn liền nhau đều rảnh mới là xong: giữa hai chặng của một việc có lúc trống
                    let mut calm = 0;
                    while calm < 2 { calm = if acts::busy() { 0 } else { calm + 1 }; pause(200).await }
                    *WAITING.write() = false;
                    let t = note.map_or_else(|| format!("Xong. {}", NOTE.peek()), |n| n());
                    if !t.trim().is_empty() { say(t, if undo && TODO.peek().is_empty() { vec![undo_button()] } else { vec![] }) }
                    next();
                });
            } else if !TODO.peek().is_empty() {
                spawn_forever(async { pause(150).await; next() });
            }
        }
    }
}

/// Bước kế tiếp của lệnh nhiều việc.
fn next() {
    let f = TODO.write().pop_front();
    if let Some(f) = f { run(f()) }
}

#[component]
pub fn Helper() -> Element {
    let mut text = use_signal(String::new);
    if !*OPEN.read() { return rsx! {} }
    let talk = TALK.read().clone();
    rsx! {
        section { class: "helper", role: "dialog", "aria-label": "Trợ lý",
            header { img { src: "/ces/o/soi_dau.png", alt: "" } b { "Trợ lý" } button { class: "x", title: "Đóng (Esc)", "aria-label": "Đóng trợ lý", onclick: |_| *OPEN.write() = false, "×" } }
            div { class: "talk", role: "log",
                img { class: "wolf", src: "/ces/o/soi.png", alt: "Linh vật sói mặc áo CES" }
                for b in talk {
                    div { key: "{b.id}", class: if b.mine { "said mine" } else { "said" },
                        div { dangerous_inner_html: "{b.html}" }
                        for (i, (t, main, f)) in b.buttons.iter().cloned().enumerate() {
                            button { key: "{i}", class: if main { "main" }, disabled: b.used, onclick: { let id = b.id; move |_| { if let Some(b) = TALK.write().iter_mut().find(|b| b.id == id) { b.used = true } f() } }, "{t}" }
                        }
                    }
                }
                if *WAITING.read() { div { class: "said dots", role: "status", "aria-label": "Đang làm", i {} i {} i {} } }
            }
            input { r#type: "text", maxlength: 600, placeholder: "Hỏi, hoặc bảo tôi làm...", "aria-label": "Hỏi trợ lý", value: "{text}",
                onmounted: |e| async move { let _ = e.set_focus(true).await; },
                oninput: move |e| text.set(e.value()),
                onkeydown: move |e| match e.key() { Key::Enter => { let t = text.peek().trim().to_string(); text.set(String::new()); if !t.is_empty() { ask(t) } } Key::Escape => *OPEN.write() = false, _ => {} } }
        }
    }
}
