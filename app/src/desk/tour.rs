//! Chỉ tận nơi: làm sáng một chỗ trên màn hình kèm lời giải thích, đi từng bước. Dùng cho trợ lý, bài học Learn, hướng dẫn nhanh. Và sách hướng dẫn (F1).
use super::{boxes::Frame, go, js};
use crate::{folder, helper::{self, brain::{book, Place}}, model::*, settings::{set_open, tweak, SETTINGS}};
use dioxus::prelude::*;
use serde::Deserialize;
use std::sync::OnceLock;

#[derive(Clone, PartialEq, Debug, Deserialize)]
pub struct Step {
    pub title: String,
    pub text: String,
    #[serde(default)]
    pub at: Option<Place>,
}

#[derive(Clone, PartialEq)]
struct Trip {
    steps: Vec<Step>,
    at: usize,
    helper: bool, // xong thì mở lại trợ lý
    lesson: Option<String>,
}

static TRIP: GlobalSignal<Option<Trip>> = Signal::global(|| None);
/// Mục đang mở trong sách hướng dẫn.
static PAGE_AT: GlobalSignal<usize> = Signal::global(|| 0);

/// Một bài học: các bước đi qua các công cụ của một phần.
#[derive(Clone, PartialEq, Deserialize)]
struct Lesson {
    id: String,
    title: String,
    text: String,
    page: String,
    steps: Vec<Step>,
}

fn lessons() -> &'static [Lesson] {
    static ALL: OnceLock<Vec<Lesson>> = OnceLock::new();
    ALL.get_or_init(|| {
        let mut all: Vec<Lesson> = serde_json::from_str(include_str!("../../assets/bai_hoc.json")).expect("bài học");
        // bản tự thử có thêm một bài đi qua mọi chỗ trợ lý biết chỉ, để thấy ngay chỗ nào không còn trên màn hình
        if cfg!(feature = "tu_thu") {
            let steps = helper::brain::brain().skills.iter().filter(|s| s.at.is_some()).map(|s| Step { title: s.key.clone(), text: s.text.clone(), at: s.at.clone() }).collect();
            all.push(Lesson { id: "moi_cho".into(), title: "Mọi chỗ trợ lý chỉ".into(), text: String::new(), page: "-".into(), steps });
        }
        all
    })
}

pub fn point(steps: Vec<Step>, helper: bool) {
    begin(Trip { steps, at: 0, helper, lesson: None });
}

fn begin(t: Trip) {
    *SHEET.write() = None;
    *TRIP.write() = Some(t);
    show();
}

/// Mở đúng tab, đúng mục của bước đang đứng rồi làm sáng chỗ đó.
fn show() {
    let Some(at) = TRIP.peek().as_ref().and_then(|t| t.steps.get(t.at)).map(|s| s.at.clone()) else { return };
    let Some(p) = at else { return js("cesSpot('')".into()) };
    match p.page.as_str() { "grid" => *PAGE.write() = Page::Grid, "develop" => go(Page::Develop), "retouch" => go(Page::Retouch), "export" => go(Page::Export), _ => {} }
    p.open.iter().for_each(|id| set_open(super::panel_id(id), true));
    *SHEET.write() = p.menu.then_some(Sheet::Menu);
    js(format!("setTimeout(() => cesSpot({}), 160)", serde_json::to_string(&p.sel).unwrap()));
}

fn step(d: isize) {
    let end = { let mut t = TRIP.write(); let Some(t) = t.as_mut() else { return }; let to = t.at as isize + d; if to >= t.steps.len() as isize { true } else { t.at = to.max(0) as usize; false } };
    if end { finish(true) } else { show() }
}

pub fn finish(whole: bool) {
    let Some(t) = TRIP.write().take() else { return };
    if *SHEET.peek() == Some(Sheet::Menu) { *SHEET.write() = None }
    js("cesSpot(null)".into());
    if let Some(id) = t.lesson.filter(|_| whole) { tweak(|s| if !s.learned.contains(&id) { s.learned.push(id) }); *SHEET.write() = Some(Sheet::Learn) }
    if t.helper { *helper::OPEN.write() = true }
}

pub fn on() -> bool {
    TRIP.peek().is_some()
}

/// Hướng dẫn nhanh cho tab đang mở.
pub fn here() {
    let page = match *PAGE.peek() { Page::Develop => "develop", Page::Retouch => "retouch", Page::Export => "export", _ => "grid" };
    if let Some(l) = lessons().iter().find(|l| l.page == page) { *helper::OPEN.write() = false; learn(l) }
}

/// Chưa mở thư mục nào thì học trên ảnh mẫu của app, ảnh của người dùng không bị đụng tới.
fn learn(l: &Lesson) {
    if PHOTOS.peek().is_empty() { folder::sample() }
    begin(Trip { steps: l.steps.clone(), at: 0, helper: false, lesson: Some(l.id.clone()) });
}

#[component]
pub fn Tour() -> Element {
    let Some(t) = TRIP.read().clone() else { return rsx! {} };
    let s = &t.steps[t.at];
    let (n, last) = (t.steps.len(), t.at + 1 == t.steps.len());
    rsx! {
        div { class: "spot", id: "spot", "aria-hidden": "true" }
        section { class: "coach", id: "coach", role: "dialog", "aria-label": "Hướng dẫn: {s.title}",
            b { "{s.title}" }
            p { dangerous_inner_html: "{s.text}" }
            footer {
                if n > 1 { small { "{t.at + 1} / {n}" } }
                button { onclick: |_| finish(false), if last && n == 1 { "Đóng" } else { "Thoát" } }
                if t.at > 0 { button { onclick: |_| step(-1), "Lùi" } }
                if n > 1 || t.helper { button { class: "main", autofocus: true, onclick: |_| step(1), if last { "Xong" } else { "Tiếp" } } }
            }
        }
    }
}

pub fn press(k: &str) {
    match k { "Esc" => finish(false), "Enter" | "Space" | "Right" | "Down" => step(1), "Left" | "Up" => step(-1), _ => {} }
}

#[component]
pub fn LearnBox() -> Element {
    let known = SETTINGS.read().learned.clone();
    rsx! {
        Frame { title: "Learn: học từng công cụ", class: "wide",
            p { class: "hint", if PHOTOS.read().is_empty() { "Chưa mở thư mục nào, nên bài học chạy trên ảnh mẫu của app." } else { "Bài học chỉ chỗ và giải thích, không tự đổi gì trên ảnh của bạn." } }
            for l in lessons() {
                button { key: "{l.id}", class: "lesson", onclick: move |_| learn(l), div { b { "{l.title}" } small { "{l.text}" } } em { if known.contains(&l.id) { "✓ đã xem" } else { "{l.steps.len()} bước" } } }
            }
            footer { button { onclick: |_| help(""), "Sách hướng dẫn (F1)" } button { class: "main", onclick: |_| *SHEET.write() = None, "Đóng" } }
        }
    }
}

// ------------------------------------------------------------ sách hướng dẫn
/// Mở sách ở mục này; rỗng: mục đầu.
pub fn help(head: &str) {
    *PAGE_AT.write() = book().parts.iter().position(|p| p.1 == head).or_else(|| book().parts.iter().position(|p| !head.is_empty() && p.1.starts_with(head))).unwrap_or(0);
    *SHEET.write() = Some(Sheet::Book);
}

/// Chữ trong sách -> HTML: đậm, phím, chữ nghiêng.
pub fn inline(s: &str) -> String {
    let (mut out, mut s) = (String::new(), helper::safe(s));
    for (mark, tag) in [("**", "b"), ("`", "kbd"), ("*", "i")] {
        out.clear();
        for (i, part) in s.split(mark).enumerate() { if i > 0 { out += &if i % 2 == 1 { format!("<{tag}>") } else { format!("</{tag}>") } } out += part }
        if s.matches(mark).count() % 2 == 1 { out = s.clone() }
        s = out.clone();
    }
    s
}

/// Một mục của sách -> HTML. Sách do app viết, chỉ có đoạn văn, danh sách và bảng.
fn html(body: &str) -> String {
    let (mut out, mut kind) = (String::new(), "");
    let mut turn = |out: &mut String, new: &'static str| if kind != new { if !kind.is_empty() { *out += &format!("</{kind}>") } if !new.is_empty() { *out += &format!("<{new}>") } kind = new };
    for l in body.lines().map(str::trim).filter(|l| !l.is_empty()) {
        if let Some(t) = l.strip_prefix("- ") { turn(&mut out, "ul"); out += &format!("<li>{}</li>", inline(t)) }
        else if let Some((_, t)) = l.split_once(". ").filter(|n| n.0.len() < 3 && n.0.chars().all(|c| c.is_ascii_digit())) { turn(&mut out, "ol"); out += &format!("<li>{}</li>", inline(t)) }
        else if l.starts_with('|') { if l.contains("---") { continue } turn(&mut out, "table"); out += &format!("<tr>{}</tr>", l.trim_matches('|').split('|').map(|c| format!("<td>{}</td>", inline(c.trim()))).collect::<String>()) }
        else { turn(&mut out, ""); out += &format!("<p>{}</p>", inline(l)) }
    }
    turn(&mut out, "");
    out
}

#[component]
pub fn HelpBox() -> Element {
    let mut find = use_signal(String::new);
    let at = *PAGE_AT.read();
    let b = book();
    let f = find.read().trim().to_string();
    let hits: Vec<usize> = if f.chars().count() < 2 { (0..b.parts.len()).collect() } else { let p = helper::brain::plain(&f); (0..b.parts.len()).filter(|i| helper::brain::plain(&b.parts[*i].1).contains(&p) || helper::brain::plain(&b.parts[*i].2).contains(&p)).collect() };
    use_effect(|| { let _ = PAGE_AT.read(); js("setTimeout(() => { $('.book article')?.scrollTo(0, 0); $('.book nav .on')?.scrollIntoView({ block: 'nearest' }) }, 30)".into()) });
    rsx! {
        Frame { title: "Sách hướng dẫn", class: "book",
            div { class: "two",
                nav {
                    input { r#type: "text", placeholder: "Tìm trong sách", "aria-label": "Tìm trong sách", value: "{find}", oninput: move |e| find.set(e.value()) }
                    for i in hits { button { key: "{i}", class: if i == at { "line on" } else { "line" }, style: "padding-left:{b.parts[i].0 * 12 - 4}px", onclick: move |_| *PAGE_AT.write() = i, "{b.parts[i].1}" } }
                }
                article { h2 { "{b.parts[at].1}" } div { dangerous_inner_html: "{html(&b.parts[at].2)}" } }
            }
            footer {
                button { onclick: |_| *SHEET.write() = Some(Sheet::Learn), "Learn: học từng bước" }
                button { class: "main", onclick: |_| *SHEET.write() = None, "Đóng" }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_book_becomes_plain_html() {
        assert_eq!(inline("Bấm **Lọc**, phím `Ctrl+A` & *nhẹ* <x>"), "Bấm <b>Lọc</b>, phím <kbd>Ctrl+A</kbd> &amp; <i>nhẹ</i> &lt;x&gt;");
        assert_eq!(html("Một\n- hai\n- ba\n\n| a | b |\n|---|---|\n| c | d |"), "<p>Một</p><ul><li>hai</li><li>ba</li></ul><table><tr><td>a</td><td>b</td></tr><tr><td>c</td><td>d</td></tr></table>");
        assert!(book().parts.len() > 25 && lessons().len() >= 5);
        // mục nào bài học, trợ lý mở cũng phải có thật
        for id in lessons().iter().flat_map(|l| &l.steps).filter_map(|s| s.at.as_ref()).chain(helper::brain::brain().skills.iter().filter_map(|s| s.at.as_ref())).flat_map(|p| &p.open) { assert_ne!(super::super::panel_id(id), "", "{id}") }
    }
}
