//! Trình chiếu toàn màn hình (ảnh mới vào thì hiện ngay) và in ảnh. Cùng cách làm với bản 1.x (culling/slideshow.py, print_dialog.py).
use super::{boxes::Frame, export::{Check, Count, Field, Pick}, js, keys};
use crate::{acts, both::pause, caption, crew, look, model::*, serve::url, settings::{tweak, SETTINGS}, ship::{self, Out}};
use dioxus::{core::spawn_forever, prelude::*};
use serde::{Deserialize, Serialize};
use std::{collections::{BTreeMap, HashSet}, sync::Mutex};

// ------------------------------------------------------------ trình chiếu
#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Slide {
    pub sec: f32,
    pub fresh: bool, // ảnh mới vào thì hiện ngay
    pub again: bool, // hết thì chiếu lại từ đầu
    pub name: bool,
}
impl Default for Slide {
    fn default() -> Self {
        Slide { sec: 4.0, fresh: true, again: true, name: false }
    }
}

/// Các ảnh đang chiếu; danh sách rỗng: chiếu theo lưới, kể cả ảnh vào sau.
static LIST: GlobalSignal<Option<Vec<u32>>> = Signal::global(|| None);
static AT: GlobalSignal<u32> = Signal::global(|| 0);
static PLAY: GlobalSignal<bool> = Signal::global(|| true);
/// Ảnh mới vào, chờ tới lượt.
static NEW: GlobalSignal<Vec<u32>> = Signal::global(Vec::new);

pub fn on() -> bool {
    LIST.read().is_some()
}

/// Chọn từ hai ảnh trở lên thì chiếu các ảnh đó, không thì chiếu cả lưới từ ảnh đang chọn.
pub fn start() {
    let all = shown();
    let Some(first) = NOW.peek().filter(|i| all.contains(i)).or(all.first().copied()) else { return };
    let some: Vec<u32> = all.into_iter().filter(|i| PICKED.peek().contains(i)).collect();
    *SHEET.write() = None;
    NEW.write().clear();
    *PLAY.write() = true;
    *AT.write() = if some.len() > 1 && !some.contains(&first) { some[0] } else { first };
    *LIST.write() = Some(if some.len() > 1 { some } else { vec![] });
    keys::fullscreen(true);
}

fn stop() {
    *LIST.write() = None;
    keys::fullscreen(*keys::WIDE.peek());
    let at = *AT.peek();
    if photo(at).is_some() {
        pick(at); // về lưới ở đúng tấm vừa xem
    }
}

fn list() -> Vec<u32> {
    LIST.peek().clone().filter(|l| !l.is_empty()).unwrap_or_else(shown)
}

/// Ảnh kế (1) hoặc trước (-1). Hết danh sách mà không chiếu vòng lại thì None.
fn next(d: isize) -> Option<u32> {
    if let Some(n) = NEW.peek().first().filter(|_| d > 0) {
        return Some(*n);
    }
    let (l, at) = (list(), *AT.peek());
    let to = l.iter().position(|i| *i == at).map_or(0, |i| i as isize + d);
    if SETTINGS.peek().slide.again && !l.is_empty() { Some(l[to.rem_euclid(l.len() as isize) as usize]) } else { usize::try_from(to).ok().and_then(|i| l.get(i)).copied() }
}

fn step(d: isize) {
    let Some(n) = next(d) else { return };
    NEW.write().retain(|i| *i != n);
    *AT.write() = n;
}

pub fn press(k: &str) {
    let at = *AT.peek();
    match k {
        "Esc" | "F11" | "Ctrl+Alt+L" => stop(),
        "Space" => { let p = *PLAY.peek(); *PLAY.write() = !p }
        "Right" | "Down" | "PageDown" => step(1),
        "Left" | "Up" | "PageUp" => step(-1),
        "0" | "1" | "2" | "3" | "4" | "5" => change(&[at], |p| p.stars = k.parse().unwrap_or(0)),
        "T" => change(&[at], |p| p.flag = if p.flag == Flag::Tag { Flag::None } else { Flag::Tag }),
        _ => {}
    }
}

#[component]
pub fn Slides() -> Element {
    let mut pair = use_signal(|| (None::<u32>, None::<u32>)); // ảnh vừa rồi, ảnh đang hiện
    let mut seen = use_signal(|| PHOTOS.peek().iter().map(|p| p.id).collect::<HashSet<u32>>());
    let mut turn = use_signal(|| 0u32);
    let mut bar = use_signal(|| true);
    let mut moved = use_signal(|| 0u32);
    // dựng sẵn ảnh này và ảnh kế; dựng xong mới đổi hình
    use_effect(move || { let at = *AT.read(); look::prepare([Some(at), next(1)].into_iter().flatten().collect()) });
    use_effect(move || {
        let at = *AT.read();
        if photo(at).is_some_and(|p| look::large_ready(&p)) && pair.peek().1 != Some(at) {
            let was = pair.peek().1;
            pair.set((was, Some(at)));
        }
    });
    // hết giờ thì sang ảnh kế; tới tấm cuối mà không chiếu vòng thì đứng chờ ảnh mới
    use_effect(move || {
        let (_, now) = pair();
        let (sec, play) = (SETTINGS.read().slide.sec, *PLAY.read());
        let me = turn.with_peek(|t| t + 1);
        turn.set(me);
        if now.is_some() && play {
            spawn(async move {
                pause((sec * 1000.0) as u64).await;
                while *turn.peek() == me && next(1).is_none() { pause(500).await }
                if *turn.peek() == me { step(1) }
            });
        }
    });
    use_effect(move || {
        let new: Vec<u32> = PHOTOS.read().iter().map(|p| p.id).filter(|i| !seen.peek().contains(i)).collect();
        if new.is_empty() { return }
        seen.write().extend(&new);
        let follow = LIST.peek().as_ref().is_some_and(Vec::is_empty);
        if follow && SETTINGS.peek().slide.fresh {
            NEW.write().extend(new);
            if *PLAY.peek() { step(1) }
        }
    });
    let mut wake = move || {
        let me = moved.with_peek(|m| m + 1);
        moved.set(me);
        if !*bar.peek() { bar.set(true) }
        spawn(async move { pause(2500).await; if *moved.peek() == me { bar.set(false) } });
    };
    use_hook(|| wake());
    let s = SETTINGS.read().slide.clone();
    let img = |id: u32, class: &'static str| photo(id).map(|p| rsx! { img { key: "{id}{class}", class, src: url("v", p.id, p.ver), alt: "{p.name}", draggable: "false" } });
    let now = pair().1.and_then(photo);
    let follow = LIST.read().as_ref().is_some_and(Vec::is_empty);
    rsx! {
        div { class: if bar() { "slides" } else { "slides idle" }, onmousemove: move |_| if !*bar.peek() || *moved.peek() % 2 == 0 { wake() },
            div { class: "shot", onclick: |_| step(1), oncontextmenu: |e| { e.prevent_default(); step(-1) },
                {pair().0.filter(|o| Some(*o) != pair().1).and_then(|o| img(o, "under"))}
                {pair().1.and_then(|n| img(n, "over"))}
                if now.is_none() { p { "Đang tải ảnh..." } }
            }
            if let Some(p) = now.filter(|_| s.name) { div { class: "badge say name", "{p.name}" if p.stars > 0 { "   " {"★".repeat(p.stars as usize)} } if p.flag == Flag::Tag { "   Tag" } } }
            div { class: "slidebar",
                p { "Space dừng / chạy · ← → chuyển ảnh · 1-5 chấm sao · T tag · Esc thoát" }
                div {
                    button { title: "Ảnh trước (←)", "aria-label": "Ảnh trước", onclick: |_| step(-1), "‹" }
                    button { title: "Space", onclick: |_| press("Space"), if *PLAY.read() { "Dừng" } else { "Chạy" } }
                    button { title: "Ảnh sau (→)", "aria-label": "Ảnh sau", onclick: |_| step(1), "›" }
                    span { "Mỗi ảnh" }
                    Count { value: s.sec, min: 0.5, max: 60.0, unit: "giây", set: |v| tweak(|s| s.slide.sec = v), label: "Số giây mỗi ảnh" }
                    if follow { Check { on: s.fresh, text: "Ảnh mới hiện ngay", set: |v| tweak(|s| s.slide.fresh = v) } }
                    Check { on: s.again, text: "Chiếu vòng lại", set: |v| tweak(|s| s.slide.again = v) }
                    Check { on: s.name, text: "Hiện tên ảnh", set: |v| tweak(|s| s.slide.name = v) }
                    button { title: "Esc", onclick: |_| stop(), "Thoát" }
                }
            }
        }
    }
}

// ------------------------------------------------------------ in ảnh
#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Paper {
    pub size: String,
    pub wide: bool,
    pub grid: usize,   // thứ tự trong GRIDS
    pub margin: f32,   // mm
    pub gap: f32,
    pub text: String,  // "" | name | caption | both
    pub fill: bool,    // phủ kín ô, cắt phần thừa
    pub turn: bool,    // xoay ảnh cho hợp chiều của ô
    pub edited: bool,
}
impl Default for Paper {
    fn default() -> Self {
        Paper { size: "A4".into(), wide: false, grid: 0, margin: 10.0, gap: 5.0, text: String::new(), fill: false, turn: true, edited: true }
    }
}

const SIZES: [(&str, f32, f32); 6] = [("A4", 210.0, 297.0), ("A3", 297.0, 420.0), ("A5", 148.0, 210.0), ("Letter", 215.9, 279.4), ("Postcard", 100.0, 148.0), ("A6", 105.0, 148.0)];
/// (hàng, cột) trên một trang đứng.
const GRIDS: [(usize, usize); 8] = [(1, 1), (2, 1), (2, 2), (3, 2), (3, 3), (4, 3), (5, 4), (6, 5)];
const CAP: f32 = 6.0; // chỗ cho chữ dưới ảnh, mm

type Box4 = [f32; 4];

fn paper(p: &Paper) -> (f32, f32) {
    let s = SIZES.iter().find(|s| s.0 == p.size).unwrap_or(&SIZES[0]);
    if p.wide { (s.2, s.1) } else { (s.1, s.2) }
}

/// Chia trang -> các ô ảnh [x, y, rộng, cao] theo mm, chưa kể dải chữ. Trang nằm ngang thì đổi hàng với cột cho ô đỡ dẹt. Rỗng: lề quá lớn.
fn cells(p: &Paper) -> Vec<Box4> {
    let ((w, h), (mut rows, mut cols)) = (paper(p), GRIDS[p.grid.min(GRIDS.len() - 1)]);
    if p.wide {
        (rows, cols) = (cols, rows);
    }
    let cap = if p.text.is_empty() { 0.0 } else { CAP };
    let (cw, ch) = ((w - 2.0 * p.margin - (cols - 1) as f32 * p.gap) / cols as f32, (h - 2.0 * p.margin - (rows - 1) as f32 * p.gap) / rows as f32);
    if cw < 5.0 || ch < 5.0 + cap {
        return vec![];
    }
    (0..rows * cols).map(|i| [p.margin + (i % cols) as f32 * (cw + p.gap), p.margin + (i / cols) as f32 * (ch + p.gap), cw, ch - cap]).collect()
}

/// Ảnh đã dựng để in, theo số ảnh.
static INK: Mutex<BTreeMap<u32, Vec<u8>>> = Mutex::new(BTreeMap::new());
/// Lượt in thứ mấy; 0: chưa có gì để in.
static RUN: GlobalSignal<(u32, Vec<u32>)> = Signal::global(|| (0, vec![]));

pub fn ink(id: u32) -> Option<Vec<u8>> {
    INK.lock().unwrap().get(&id).cloned()
}

/// Một trang. src: ảnh lấy từ đâu.
fn page(p: &Paper, ids: &[u32], words: &BTreeMap<u32, String>, src: impl Fn(&Photo) -> String) -> Element {
    let (w, h) = paper(p);
    rsx! {
        div { class: "sheet", style: "width:{w}mm;height:{h}mm",
            for (n, ([x, y, cw, ch], ph)) in cells(p).into_iter().zip(ids.iter().filter_map(|i| photo(*i))).enumerate() {
                { let (iw, ih) = ph.size();
                  let side = p.turn && (iw as f32 - ih as f32) * (cw - ch) < 0.0;
                  let (a, b) = if side { (ch, cw) } else { (cw, ch) };
                  let (fit, spin) = (if p.fill { "cover" } else { "contain" }, if side { " rotate(90deg)" } else { "" });
                  let text = match p.text.as_str() { "" => String::new(), "name" => ph.name.clone(), k => { let c = words.get(&ph.id).cloned().unwrap_or_default(); if k == "both" && !c.is_empty() { format!("{}: {c}", ph.name) } else if k == "both" { ph.name.clone() } else { c } } };
                  rsx! {
                    div { key: "{n}", class: "spot", style: "left:{x}mm;top:{y}mm;width:{cw}mm;height:{ch}mm", img { src: src(&ph), alt: "", style: "width:{a}mm;height:{b}mm;object-fit:{fit};transform:translate(-50%,-50%){spin}" } }
                    if !text.is_empty() { p { style: "left:{x}mm;top:{y + ch}mm;width:{cw}mm;height:{CAP}mm", "{text}" } }
                  } }
            }
        }
    }
}

/// Dựng ảnh đủ nét cho cỡ ô (300 điểm mỗi inch), xong thì mở hộp in của máy. Lưu thành PDF cũng ở trong hộp đó.
fn ready(ids: Vec<u32>) {
    let s = SETTINGS.peek().clone();
    let Some([_, _, w, h]) = cells(&s.paper).first().copied() else { return };
    let px = (w.max(h) / 25.4 * 300.0).round() as u32;
    let out = Out { format: "jpg".into(), quality: 93, limit_on: false, space: "srgb".into(), resize_on: true, resize: "long".into(), wide: px, high: px, no_enlarge: true, metadata: "none".into(), edit: s.paper.edited, mark_on: s.paper.edited && s.out.mark_on, ..s.out };
    INK.lock().unwrap().clear();
    let mut one: Vec<u32> = ids.clone();
    one.sort_unstable();
    one.dedup();
    spawn_forever(async move {
        crew::each_by(crew::exporters(&one), &one, "Đang dựng ảnh để in", || true, |id| {
            let o = out.clone();
            async move {
                let Some(p) = photo(id) else { return };
                match crew::run(move || ship::make(&p, &o)).await {
                    Some(Ok((b, ..))) => { INK.lock().unwrap().insert(id, b); }
                    Some(Err(e)) => *NOTE.write() = format!("Không dựng được một ảnh: {e}"),
                    None => *NOTE.write() = "Hết bộ nhớ".into(),
                }
            }
        })
        .await;
        let n = RUN.peek().0 + 1;
        *RUN.write() = (n, ids);
        js(format!("cesPrint({n})"));
    });
}

/// Khung web đã nạp xong ảnh của lượt in: mở hộp in.
pub fn go() {
    if !cfg!(feature = "tu_thu") {
        let _ = crate::shell::window().webview.print();
    }
}

#[component]
pub fn PrintBox() -> Element {
    let ids: Vec<u32> = targets();
    let p = SETTINGS.read().paper.clone();
    let mut copies = use_signal(|| 1.0f32);
    let mut at = use_signal(|| 0usize);
    let words = use_resource({ let ids = ids.clone(); move || { let all: Vec<(u32, String, bool)> = ids.iter().filter_map(|i| photo(*i)).map(|p| (p.id, p.path, p.raw)).collect(); async move { crew::run(move || all.into_iter().filter_map(|(i, f, raw)| caption::read(std::path::Path::new(&f), raw).remove("caption").map(|c| (i, c))).collect::<BTreeMap<_, _>>()).await.unwrap_or_default() } } });
    let words = words.read().clone().unwrap_or_default();
    let list: Vec<u32> = ids.iter().flat_map(|i| std::iter::repeat_n(*i, copies() as usize)).collect();
    let per = cells(&p).len();
    let pages = list.len().div_ceil(per.max(1));
    let now = at().min(pages.saturating_sub(1));
    let (w, h) = paper(&p);
    let k = (400.0 / (w * 3.7795)).min(500.0 / (h * 3.7795));
    let put = |f: &dyn Fn(&mut Paper)| tweak(|s| f(&mut s.paper));
    let grids: Vec<(&'static str, &'static str)> = vec![("0", "1 ảnh mỗi trang"), ("1", "2 ảnh mỗi trang (2 × 1)"), ("2", "4 ảnh mỗi trang (2 × 2)"), ("3", "6 ảnh mỗi trang (3 × 2)"), ("4", "9 ảnh mỗi trang (3 × 3)"), ("5", "12 ảnh mỗi trang (4 × 3)"), ("6", "20 ảnh mỗi trang (5 × 4)"), ("7", "30 ảnh mỗi trang (6 × 5)")];
    let (run, sent) = RUN.read().clone();
    rsx! {
        Frame { title: "In {ids.len()} ảnh", class: "print",
            div { class: "two",
                div { class: "desk2",
                    div { class: "hold", style: "width:{w * 3.7795 * k}px;height:{h * 3.7795 * k}px", div { style: "transform:scale({k});transform-origin:0 0", {page(&p, list.chunks(per.max(1)).nth(now).unwrap_or_default(), &words, |p| url("t", p.id, p.ver))} } }
                    if per == 0 { p { class: "hint bad", role: "alert", "Lề hoặc khoảng cách quá lớn so với khổ giấy." } }
                    div { class: "turn", button { disabled: now == 0, "aria-label": "Trang trước", onclick: move |_| at.set(now.saturating_sub(1)), "‹" } span { "Trang {now + 1} / {pages.max(1)}" } button { disabled: now + 1 >= pages, "aria-label": "Trang sau", onclick: move |_| at.set(now + 1), "›" } }
                }
                div {
                    Field { name: "Khổ giấy", Pick { value: p.size.clone(), options: SIZES.iter().map(|s| (s.0, s.0)).collect::<Vec<_>>(), set: move |v: String| put(&|p| p.size = v.clone()), label: "Khổ giấy" } }
                    Field { name: "Hướng giấy", Pick { value: if p.wide { "w" } else { "t" }, options: vec![("t", "Đứng"), ("w", "Ngang")], set: move |v: String| put(&|p| p.wide = v == "w"), label: "Hướng giấy" } }
                    Field { name: "Bố cục", Pick { value: p.grid.to_string(), options: grids, set: move |v: String| put(&|p| p.grid = v.parse().unwrap_or(0)), label: "Bố cục" } }
                    Field { name: "Mỗi ảnh in", Count { value: copies(), min: 1.0, max: 99.0, unit: "bản", set: move |v: f32| copies.set(v.round()), label: "Số bản" } }
                    Field { name: "Lề giấy", Count { value: p.margin, min: 0.0, max: 60.0, unit: "mm", set: move |v| put(&|p| p.margin = v), label: "Lề giấy" } }
                    Field { name: "Khoảng cách", Count { value: p.gap, min: 0.0, max: 40.0, unit: "mm", set: move |v| put(&|p| p.gap = v), label: "Khoảng cách" } }
                    Field { name: "Chữ dưới ảnh", Pick { value: p.text.clone(), options: vec![("", "Không ghi gì"), ("name", "Tên file"), ("caption", "Caption"), ("both", "Tên file và caption")], set: move |v: String| put(&|p| p.text = v.clone()), label: "Chữ dưới ảnh" } }
                    Check { on: p.fill, text: "Phủ kín ô, cắt phần thừa của ảnh", set: move |v| put(&|p| p.fill = v) }
                    Check { on: p.turn, text: "Xoay ảnh cho hợp chiều của ô", set: move |v| put(&|p| p.turn = v) }
                    Check { on: p.edited, text: "In bản đã chỉnh (màu, crop, logo)", set: move |v| put(&|p| p.edited = v) }
                    p { class: "hint", "Bấm In sẽ mở hộp in của máy: chọn máy in ở đó, hoặc chọn lưu thành PDF. Trong hộp đó để tỉ lệ 100 % và cùng khổ giấy." }
                }
            }
            footer {
                button { onclick: |_| *SHEET.write() = None, "Đóng" }
                button { class: "main", disabled: per == 0 || ids.is_empty() || BUSY.read().is_some(), onclick: { let list = list.clone(); move |_| ready(list.clone()) }, "In..." }
            }
        }
        if run > 0 {
            style { "@page {{ size: {w}mm {h}mm; margin: 0 }}" }
            div { class: "paperout", for (i, part) in sent.chunks(per.max(1)).enumerate() { div { key: "{run}-{i}", {page(&p, part, &words, |p| format!("/ces/o/in/{}/{run}", p.id))} } } }
        }
    }
}

// ------------------------------------------------------------ Save as
/// Ctrl+S: lưu ảnh đang chọn thành file mới theo thiết lập ở tab Export. Một ảnh: đặt tên; nhiều ảnh: chọn thư mục.
pub fn save_as() {
    let ids = targets();
    let Some(first) = ids.first().copied().and_then(photo) else { return };
    let o = SETTINGS.peek().out.clone();
    let start = SETTINGS.peek().save_dir.clone();
    spawn_forever(async move {
        let mut d = rfd::AsyncFileDialog::new();
        if std::path::Path::new(&start).is_dir() { d = d.set_directory(&start) }
        if ids.len() > 1 {
            let Some(to) = d.set_title(format!("Lưu {} ảnh vào thư mục", ids.len())).pick_folder().await else { return };
            let to = to.path().to_string_lossy().to_string();
            tweak(|s| s.save_dir = to.clone());
            return super::export::to(ids, Out { place: "folder".into(), folder: to, sub_on: false, existing: "ask".into(), ..o });
        }
        // định dạng đang đặt ở tab Export đứng đầu; gõ đuôi khác thì theo đuôi gõ
        let mut kinds = [("jpg", "JPEG"), ("png", "PNG"), ("tif", "TIFF"), ("webp", "WebP")];
        kinds.sort_by_key(|k| k.0 != o.format);
        let name = ship::name(&Out { rename_on: false, upper: false, ..o.clone() }, &first, 0, 1);
        d = d.set_title("Lưu ảnh thành").set_file_name(name);
        for (ext, n) in kinds { d = d.add_filter(n, &[ext]) }
        let Some(f) = d.save_file().await else { return };
        let mut path = f.path().to_path_buf();
        let given = path.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default();
        let format = match given.as_str() { "jpg" | "jpeg" => "jpg", "png" => "png", "tif" | "tiff" => "tif", "webp" => "webp", _ => { path = std::path::PathBuf::from(format!("{}.{}", path.display(), o.format)); &o.format } }.to_string();
        if path == std::path::Path::new(&first.path) {
            return *NOTE.write() = "Không ghi đè lên ảnh gốc. Chọn tên khác.".into();
        }
        tweak(|s| s.save_dir = path.parent().map(|d| d.to_string_lossy().to_string()).unwrap_or_default());
        *NOTE.write() = "Đang lưu...".into();
        let to = path.clone();
        let made = crew::run(move || ship::make(&first, &Out { format, ..o }).and_then(|b| std::fs::write(&to, b.0).map_err(|e| e.to_string()))).await;
        *NOTE.write() = match made { Some(Ok(())) => format!("Đã lưu {}", path.display()), Some(Err(e)) => format!("Không lưu được: {e}"), None => "Hết bộ nhớ".into() };
        *acts::LAST.write() = path.parent().map(|d| d.to_string_lossy().to_string()).into_iter().collect();
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cells_stay_on_the_paper() {
        for (grid, wide) in (0..GRIDS.len()).flat_map(|g| [(g, false), (g, true)]) {
            for (size, ..) in SIZES {
                let p = Paper { size: size.into(), grid, wide, text: "name".into(), ..Default::default() };
                let ((w, h), c) = (paper(&p), cells(&p));
                assert_eq!(c.len(), GRIDS[grid].0 * GRIDS[grid].1, "{size} {grid}");
                assert!(c.iter().all(|c| c[0] >= p.margin && c[1] >= p.margin && c[0] + c[2] <= w - p.margin + 0.01 && c[1] + c[3] + CAP <= h - p.margin + 0.01));
            }
        }
        assert!(cells(&Paper { margin: 60.0, size: "A6".into(), ..Default::default() }).is_empty());
    }
}
