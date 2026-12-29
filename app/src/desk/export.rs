//! Tab Export, cùng bố cục với bản 1.x. Trái: ảnh nào được xuất, preset. Giữa: các mục thiết lập. Phải: xem trước, tên, cỡ, nơi lưu và nút Xuất.
//! Chỉ xuất khi người dùng bấm nút hoặc phím.
use super::{film::Film, js, Panel};
use crate::{acts, crew, dials::LEVELS, folder, host, mark, model::*, serve::url, settings::{tweak, SETTINGS}, ship::{self, Out, NAMES, VARS}, taste};
use dioxus::{core::spawn_forever, prelude::*};
use std::{cell::{Cell, RefCell}, collections::BTreeSet, path::{Path, PathBuf}, sync::{Arc, Mutex}};

/// Lượt xuất đang chờ hỏi vì trùng tên file có sẵn: ảnh, các thiết lập, số file trùng.
static WAIT: GlobalSignal<Option<(Vec<u32>, Vec<(String, Out)>, usize)>> = Signal::global(|| None);
/// Hình xem trước đúng như ảnh sẽ xuất. exact: đã dựng đúng file thật.
#[derive(Clone, PartialEq, Default)]
struct View {
    n: u64,
    id: u32,
    exact: bool,
    bytes: usize,
    free: Option<u64>,
}
static VIEW: GlobalSignal<View> = Signal::global(View::default);
/// Đang dựng: 0 không, 1 bản xem trước, 2 đúng file xuất.
static MAKING: GlobalSignal<u8> = Signal::global(|| 0);
static JPG: Mutex<Vec<u8>> = Mutex::new(Vec::new());
/// Người dùng bấm Dừng lúc đang xuất.
static STOP: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

pub fn picture() -> Vec<u8> {
    JPG.lock().unwrap().clone()
}

/// Dựng hình xem trước của ảnh đang xem. Đang dựng mà có yêu cầu mới thì bỏ kết quả cũ.
fn render(exact: bool) {
    static TURN: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    use std::sync::atomic::Ordering::Relaxed;
    let me = TURN.fetch_add(1, Relaxed) + 1;
    let Some(p) = NOW.peek().or_else(|| ids().first().copied()).and_then(photo) else { return *VIEW.write() = View::default() };
    let o = runs()[0].1.clone();
    *MAKING.write() = if exact { 2 } else { 1 };
    spawn_forever(async move {
        if !exact { crate::both::pause(220).await }
        if TURN.load(Relaxed) != me { return }
        let (id, dir) = (p.id, top().map(|t| ship::dir(&o, &p.path, &t)));
        let got = crew::run(move || ship::preview(&p, &o, exact).map(|v| (v, dir.and_then(|d| d.ancestors().find(|a| a.is_dir()).and_then(host::free_space))))).await;
        if TURN.load(Relaxed) != me { return }
        *MAKING.write() = 0;
        match got {
            Some(Ok(((jpg, _, bytes), free))) => {
                *JPG.lock().unwrap() = jpg;
                *VIEW.write() = View { n: me, id, exact, bytes, free };
            }
            Some(Err(e)) => *NOTE.write() = format!("Không dựng được ảnh này: {e}"),
            None => *NOTE.write() = "Hết bộ nhớ".into(),
        }
    });
}

/// Phóng to hình xem trước: cần đúng file thật.
pub fn closer() {
    if !VIEW.peek().exact && *MAKING.peek() != 2 { render(true) }
}

pub fn stop() {
    STOP.store(true, std::sync::atomic::Ordering::Relaxed);
}

/// Ctrl+Shift+E: xuất ngay; đã tích "Ctrl+Shift+E mở tab này" thì chỉ mở tab Export.
pub fn shortcut() {
    if SETTINGS.peek().ask_out && *PAGE.peek() != Page::Export { super::go(Page::Export) } else { run() }
}


pub fn put(f: impl FnOnce(&mut Out)) {
    tweak(|s| f(&mut s.out));
}

const SCOPES: [(&str, &str); 5] = [("sel", "Ảnh đang chọn"), ("tag", "Ảnh đã Tag"), ("shown", "Mọi ảnh đang hiện ở lưới"), ("good", "Ảnh đạt (không bị loại)"), ("todo", "Chưa xuất hoặc đã sửa sau khi xuất")];

/// Các ảnh sẽ xuất, theo thứ tự trên lưới.
pub fn ids() -> Vec<u32> {
    let (s, all, picked, now) = (SETTINGS.read(), PHOTOS.read(), PICKED.read(), *NOW.read());
    let takes = |p: &Photo| match s.scope.as_str() { "tag" => p.flag == Flag::Tag, "shown" => true, "good" => !p.out(), "todo" => p.sent != p.mark(), _ => if picked.is_empty() { Some(p.id) == now } else { picked.contains(&p.id) } };
    let from: Vec<&Photo> = if matches!(s.scope.as_str(), "shown" | "sel") { shown().iter().filter_map(|i| all.iter().find(|p| p.id == *i)).collect() } else { all.iter().collect() };
    // chọn thẳng ảnh bị loại để xuất thì vẫn xuất
    from.into_iter().filter(|p| takes(p) && !(s.skip_out && p.out() && s.scope != "sel")).map(|p| p.id).collect()
}

/// Các thiết lập chạy trong một lượt: các preset đang tích, không tích cái nào thì là thiết lập đang hiện.
fn runs() -> Vec<(String, Out)> {
    let s = SETTINGS.read();
    let all: Vec<(String, Out)> = ship::builtin(&s.out).into_iter().map(|(n, o)| (n.to_string(), o)).chain(s.out_mine.iter().cloned()).collect();
    let mut v: Vec<(String, Out)> = all.into_iter().filter(|p| s.out_ticked.contains(&p.0)).collect();
    if s.out_each && v.len() > 1 {
        for (n, o) in &mut v {
            o.sub = if o.sub_on && !o.sub.trim().is_empty() { format!("{} {n}", o.sub.trim()) } else { n.split(" (").next().unwrap_or(n).to_string() };
            o.sub_on = true;
        }
    }
    if v.is_empty() { vec![(String::new(), s.out.clone())] } else { v }
}

fn top() -> Option<PathBuf> {
    folder::FOLDER.peek().clone()
}

/// Xuất theo tab Export. Ctrl+Shift+E ở tab nào cũng gọi vào đây.
pub fn run() {
    start(ids(), runs());
}

pub fn tagged() {
    let v = PHOTOS.peek().iter().filter(|p| p.flag == Flag::Tag).map(|p| p.id).collect();
    start(v, runs());
}

/// Lưu các ảnh này theo một thiết lập riêng (Save as).
pub fn to(ids: Vec<u32>, o: Out) {
    start(ids, vec![(String::new(), o)]);
}

fn start(ids: Vec<u32>, runs: Vec<(String, Out)>) {
    let Some(top) = top() else { return };
    if ids.is_empty() || BUSY.peek().is_some() {
        if ids.is_empty() { *NOTE.write() = "Chưa có ảnh nào để xuất: chọn ảnh, hoặc đổi nhóm ảnh ở tab Export".into() }
        return;
    }
    // hỏi trước khi đụng tới file có sẵn
    let clash: usize = runs.iter().filter(|r| r.1.existing == "ask").map(|(_, o)| ids.iter().enumerate().filter(|(i, id)| photo(**id).is_some_and(|p| ship::dir(o, &p.path, &top).join(ship::name(o, &p, *i, ids.len())).exists())).count()).sum();
    if clash > 0 {
        *WAIT.write() = Some((ids, runs, clash));
        *SHEET.write() = Some(Sheet::Clash);
        return;
    }
    go(ids, runs, top);
}

fn go(ids: Vec<u32>, runs: Vec<(String, Out)>, top: PathBuf) {
    *SHEET.write() = None;
    taste::learn(&ids); // ảnh đem giao là ảnh đã ưng: chỉ lúc này AI mới học thói quen
    STOP.store(false, std::sync::atomic::Ordering::Relaxed);
    spawn_forever(async move {
        *BUSY.write() = Some(("Chuẩn bị xuất".into(), 0, 0));
        crate::flick::fill(&ids).await; // ảnh đã bật khử nháy phải có số đo
        let (total, taken) = (ids.len(), Arc::new(Mutex::new(BTreeSet::<PathBuf>::new())));
        let (done, skip, bad, files, dirs) = (Cell::new(0), Cell::new(0), RefCell::new(String::new()), RefCell::new(vec![]), RefCell::new(BTreeSet::new()));
        for (name, o) in &runs {
            let order: std::collections::HashMap<u32, usize> = ids.iter().enumerate().map(|(i, id)| (*id, i)).collect();
            let what = if name.is_empty() { "Đang xuất".to_string() } else { format!("Đang xuất: {}", name.split(" (").next().unwrap_or(name)) };
            let o = Arc::new(o.clone());
            crew::each_by(crew::exporters(&ids), &ids, &what, || !STOP.load(std::sync::atomic::Ordering::Relaxed), |id| {
                let (o, taken, at, top) = (o.clone(), taken.clone(), order[&id], top.clone());
                let (done, skip, bad, files, dirs) = (&done, &skip, &bad, &files, &dirs);
                async move {
                    let Some(p) = photo(id) else { return };
                    let made = crew::run(move || -> Result<Option<PathBuf>, String> {
                        let dir = ship::dir(&o, &p.path, &top);
                        std::fs::create_dir_all(&dir).map_err(|e| format!("không tạo được thư mục {}: {e}", dir.display()))?;
                        let path = {
                            let mut taken = taken.lock().unwrap();
                            let want = dir.join(ship::name(&o, &p, at, total));
                            let (mine, origin) = (taken.contains(&want), want == Path::new(&p.path));
                            let path = match o.existing.as_str() {
                                "skip" if want.exists() && !mine => return Ok(None),
                                "overwrite" if !mine && !origin => want, // không bao giờ ghi đè lên chính ảnh gốc
                                _ => ship::fresh(want, |f| taken.contains(f)),
                            };
                            taken.insert(path.clone());
                            path
                        };
                        let (b, ..) = ship::make(&p, &o)?;
                        std::fs::write(&path, b).map_err(|e| e.to_string())?;
                        Ok(Some(path))
                    })
                    .await;
                    match made {
                        Some(Ok(Some(f))) => {
                            done.set(done.get() + 1);
                            dirs.borrow_mut().insert(f.parent().map(Path::to_path_buf).unwrap_or_default());
                            files.borrow_mut().push(f);
                            change(&[id], |p| p.sent = p.mark());
                        }
                        Some(Ok(None)) => skip.set(skip.get() + 1),
                        Some(Err(e)) => *bad.borrow_mut() = e,
                        None => *bad.borrow_mut() = "hết bộ nhớ".into(),
                    }
                }
            })
            .await;
        }
        let (bad, files, dirs) = (bad.into_inner(), files.into_inner(), dirs.into_inner());
        let mut say = format!("Đã xuất {} / {} ảnh", done.get(), total * runs.len());
        if STOP.load(std::sync::atomic::Ordering::Relaxed) { say += " (đã dừng)" }
        if skip.get() > 0 { say += &format!(", bỏ qua {} file có sẵn", skip.get()) }
        if !bad.is_empty() { say += &format!(". Lỗi: {bad}") }
        *acts::LAST.write() = dirs.iter().next().map(|d| d.to_string_lossy().to_string()).into_iter().collect();
        *NOTE.write() = say;
        let o = &runs[0].1;
        match o.after.as_str() {
            "explorer" => if let Some(d) = dirs.iter().next() { host::reveal(d) },
            "app" if !o.app.is_empty() && !files.is_empty() => if let Err(e) = host::launch(&o.app, &files) { *NOTE.write() = format!("Không mở được {}: {e}", o.app) },
            _ => {}
        }
        if o.ftp && !files.is_empty() {
            let was = NOTE.peek().clone();
            let sent = super::wire::upload(files.clone()).await;
            *NOTE.write() = format!("{was}. {sent}");
        }
        if o.beep { js("cesBeep()".into()) }
    });
}

pub fn open_last() {
    if let Some(d) = acts::LAST.peek().first() {
        host::reveal(&PathBuf::from(d));
    }
}

/// Hỏi khi trùng tên với file có sẵn.
#[component]
pub fn Clash() -> Element {
    let Some((ids, runs, n)) = WAIT.read().clone() else { return rsx! {} };
    let close = |_| { *WAIT.write() = None; *SHEET.write() = None };
    let choose = move |how: &'static str| {
        let runs = runs.iter().cloned().map(|(n, mut o)| { if o.existing == "ask" { o.existing = how.into() } (n, o) }).collect();
        *WAIT.write() = None;
        if let Some(t) = top() { go(ids.clone(), runs, t) }
    };
    let (a, b, c) = (choose.clone(), choose.clone(), choose);
    rsx! {
        div { class: "veil", onclick: close }
        section { class: "dialog", role: "dialog", "aria-label": "Trùng tên file",
            h1 { "{n} ảnh trùng tên với file có sẵn" }
            p { "Thư mục xuất đã có file cùng tên. Bạn muốn làm gì?" }
            footer {
                button { onclick: close, "Thôi" }
                button { onclick: move |_| a("skip"), "Bỏ qua ảnh đó" }
                button { onclick: move |_| b("overwrite"), "Ghi đè" }
                button { class: "main", onclick: move |_| c("unique"), "Giữ cả hai" }
            }
        }
    }
}

// ------------------------------------------------------------ các loại ô nhập
#[component]
pub fn Field(name: &'static str, children: Element) -> Element {
    rsx! { div { class: "field", span { "{name}" } div { {children} } } }
}

#[component]
pub fn Pick(value: String, options: Vec<(&'static str, &'static str)>, set: EventHandler<String>, #[props(default)] off: bool, label: &'static str) -> Element {
    rsx! {
        select { disabled: off, "aria-label": label, onchange: move |e| set.call(e.value()),
            for (v, t) in options { option { key: "{v}", value: v, selected: v == value, "{t}" } }
        }
    }
}

#[component]
pub fn Check(on: bool, text: String, set: EventHandler<bool>, #[props(default)] off: bool) -> Element {
    rsx! { label { class: "tick", input { r#type: "checkbox", checked: on, disabled: off, onchange: move |e| set.call(e.checked()) } "{text}" } }
}

#[component]
pub fn Words(value: String, hint: &'static str, set: EventHandler<String>, #[props(default)] off: bool, label: &'static str) -> Element {
    rsx! { input { r#type: "text", value: "{value}", placeholder: hint, disabled: off, "aria-label": label, onchange: move |e| set.call(e.value()) } }
}

#[component]
pub fn Count(value: f32, min: f32, max: f32, unit: &'static str, set: EventHandler<f32>, #[props(default)] off: bool, label: &'static str) -> Element {
    rsx! { label { class: "count", input { r#type: "text", inputmode: "decimal", value: "{value}", disabled: off, "aria-label": label, onchange: move |e| set.call(e.value().trim().replace(',', ".").parse::<f32>().unwrap_or(value).clamp(min, max)) } "{unit}" } }
}

/// Cỡ hay dùng, như bản 1.x.
const COMMON: [(&str, u32); 6] = [("Facebook, web: 2048 px", 2048), ("Instagram: 1350 px", 1350), ("Zalo, Messenger: 1200 px", 1200), ("Màn hình 4K: 3840 px", 3840), ("In 13 x 18 cm: 2126 px", 2126), ("In A4: 3508 px", 3508)];

#[component]
pub fn Export() -> Element {
    let s = SETTINGS.read().clone();
    let o = s.out.clone();
    let list = ids();
    let n = list.len();
    let runs = runs();
    let (busy, now) = (BUSY.read().is_some(), NOW.read().or(list.first().copied()));
    let mp: f64 = list.iter().filter_map(|i| photo(*i)).map(|p| { let (w, h) = p.size(); w as f64 * h as f64 / 1e6 }).sum();
    use_effect(|| {
        let _ = (NOW.read().and_then(photo).map(|p| (p.id, p.ver)), SETTINGS.read().out.clone(), SETTINGS.read().out_ticked.clone());
        render(false);
    });
    let heavy = list.iter().filter_map(|i| photo(*i)).filter(|p| p.edit.live()[ces_core::more::Dial::Clean] > 0.0).count();
    let doing = BUSY.read().clone().filter(|b| b.0.starts_with("Đang xuất") || b.0.starts_with("Chuẩn bị xuất"));
    rsx! {
        div { class: "ship",
            div { class: "ship3",
                aside { class: "rail",
                    h2 { "Ảnh sẽ xuất" }
                    Pick { value: s.scope.clone(), options: SCOPES.to_vec(), set: |v| tweak(|s| s.scope = v), label: "Nhóm ảnh được xuất" }
                    if s.scope != "sel" { Check { on: s.skip_out, text: "Bỏ qua ảnh bị loại", set: |v| tweak(|s| s.skip_out = v) } }
                    p { class: "hint", "{n} ảnh · {mp:.0} MP" }
                    h2 { "Preset xuất" }
                    p { class: "hint", "Bấm tên để nạp vào bảng bên phải. Tích ô để xuất một lượt nhiều bản, ví dụ bản web và bản cỡ gốc." }
                    for (i, (name, one)) in ship::builtin(&o).into_iter().map(|(n, o)| (n.to_string(), o)).chain(s.out_mine.iter().cloned()).enumerate() {
                        if i == 0 || i == 4 { p { class: "group", if i == 0 { "Có sẵn" } else { "Preset của tôi" } } }
                        div { class: "leaf",
                            input { r#type: "checkbox", checked: s.out_ticked.contains(&name), "aria-label": "Xuất cả bản {name}", onchange: { let name = name.clone(); move |e: FormEvent| tweak(|s| { s.out_ticked.retain(|t| *t != name); if e.checked() { s.out_ticked.push(name.clone()) } }) } }
                            button { class: if one == o { "line on" } else { "line" }, title: "{name}", onclick: { let one = one.clone(); move |_| put(|o| *o = one.clone()) }, span { "{name}" } }
                            if i >= 4 { button { class: "x", "aria-label": "Xoá preset {name}", onclick: { let name = name.clone(); move |_| tweak(|s| { s.out_mine.retain(|m| m.0 != name); s.out_ticked.retain(|t| *t != name) }) }, "×" } }
                        }
                    }
                    Check { on: s.out_each, off: s.out_ticked.len() < 2, text: "Mỗi preset một thư mục con", set: |v| tweak(|s| s.out_each = v) }
                    Save {}
                }
                main { class: "form", Form {} }
                aside { class: "side",
                    if let Some(id) = now { Look { id, o: runs[0].1.clone(), at: list.iter().position(|i| *i == id).unwrap_or(0), total: n.max(1) } }
                    if let Some((what, done, all)) = doing {
                        div { class: "going", role: "status", i { style: "--p:{done as f32 / all.max(1) as f32}" } button { class: "btn", onclick: |_| stop(), "Dừng" } }
                        p { class: "hint", "{what}: {done} / {all}" }
                    }
                    button { class: "main full", disabled: n == 0 || busy, title: "Ctrl+Shift+E", onclick: |_| run(), if runs.len() > 1 { "Xuất {n} ảnh × {runs.len()} preset" } else if !s.out_ticked.is_empty() { "Xuất {n} ảnh theo preset đã tích" } else { "Xuất {n} ảnh" } }
                    if heavy > 0 && o.edit { Check { on: !o.clean, text: format!("Bỏ qua Smart Denoise ({heavy} ảnh đang bật)"), set: |v: bool| put(|o| o.clean = !v) } }
                    Check { on: s.ask_out, text: "Ctrl+Shift+E mở tab này", set: |v| tweak(|s| s.ask_out = v) }
                }
            }
            Film {}
        }
    }
}

/// Lưu thiết lập đang hiện thành preset.
#[component]
fn Save() -> Element {
    let mut name = use_signal(String::new);
    let mut keep = move || {
        let n = name.peek().trim().to_string();
        if n.is_empty() { return }
        tweak(|s| { let o = s.out.clone(); s.out_mine.retain(|m| m.0 != n); s.out_mine.push((n.clone(), o)) });
        name.set(String::new());
    };
    rsx! {
        div { class: "pair",
            input { r#type: "text", placeholder: "Tên preset mới", value: "{name}", "aria-label": "Tên preset mới", onkeydown: move |e: KeyboardEvent| if e.key() == Key::Enter { keep() }, oninput: move |e| name.set(e.value()) }
            button { disabled: name.read().trim().is_empty(), title: "Lưu thiết lập đang hiện thành preset", onclick: move |_| keep(), "Lưu" }
        }
    }
}

/// Hình xem trước đúng ảnh sẽ xuất (bấm để xem 100 % của file thật), và các con số của file sẽ ra.
#[component]
fn Look(id: u32, o: Out, at: usize, total: usize) -> Element {
    let Some(p) = photo(id) else { return rsx! {} };
    let (v, making) = (VIEW.read().clone(), *MAKING.read());
    let q = ship::dressed(&p, &o);
    let (w, h) = ship::size_of(&o, &q);
    let dir = top().map(|t| ship::dir(&o, &p.path, &t).to_string_lossy().to_string()).unwrap_or_default();
    let cm = |v: usize| v as f64 / o.ppi.max(1) as f64 * 2.54;
    let ours = v.id == id && v.n > 0;
    let low = v.free.is_some_and(|f| (f as f64) < v.bytes as f64 * total as f64 * 1.1 + 52e6);
    rsx! {
        div { class: "loupe outview",
            div { class: "zoom", "data-out": "1", "data-w": "{w}", style: "--r:{w.max(1) as f32 / h.max(1) as f32}", title: "Bấm: xem ở 100 %, đúng như file xuất ra. Kéo để dời, bấm lại để thu về",
                img { src: if ours { format!("/ces/o/ra/{}", v.n) } else { url("t", p.id, p.ver) }, alt: "{p.name}", draggable: "false" }
            }
            if making == 2 { span { class: "badge say", role: "status", "Đang dựng đúng như file xuất..." } }
        }
        dl {
            dt { "Tên file" } dd { "{ship::name(&o, &p, at, total)}" }
            dt { "Kích thước" } dd { "{w} × {h} px · {w as f64 * h as f64 / 1e6:.1} MP · in {cm(w):.1} × {cm(h):.1} cm" }
            dt { "Dung lượng" } dd { class: "withbtn",
                span { class: if low { "bad" }, if ours && v.bytes > 0 {
                    if !v.exact { "≈ " } {size_text(v.bytes as u64)}
                    if total > 1 { " mỗi ảnh · ≈ {size_text(v.bytes as u64 * total as u64)} cho {total} ảnh" }
                    if let Some(f) = v.free { " · ổ còn {size_text(f)}" }
                } else { "đang tính..." } }
                button { class: "btn", disabled: making == 2, title: "Dựng ảnh đang xem đúng như khi xuất (không ghi file): xem ở 100 % và biết dung lượng chính xác", onclick: |_| render(true), "Dựng thử" } }
            dt { "Nơi lưu" } dd { class: "withbtn", span { title: "{dir}", "{dir}" } button { class: "btn", disabled: !Path::new(&dir).is_dir(), title: "Mở thư mục xuất", onclick: { let d = dir.clone(); move |_| host::reveal(Path::new(&d)) }, "Mở" } }
        }
    }
}

fn size_text(b: u64) -> String {
    let t = if b >= 1 << 30 { format!("{:.1} GB", b as f64 / 1073741824.0) } else if b >= 1 << 20 { format!("{:.1} MB", b as f64 / 1048576.0) } else { format!("{:.0} KB", b as f64 / 1024.0) };
    t.replace('.', ",")
}

/// Mức Retouch đang đặt, viết gọn.
fn face_text(o: &Out) -> String {
    let r = ship::face_level(o);
    let mut v = vec![];
    for (bit, name, amt) in [(1u8, "Heal", r.heal), (2, "Dodge & Burn", r.even), (4, "Portrait Volumes", r.form), (8, "Làm trắng răng", r.teeth)] {
        if o.retouch_off & bit == 0 && amt > 0.0 { v.push(format!("{name} {amt:.0}")) }
    }
    if v.is_empty() { "Chưa chọn công cụ nào".into() } else { v.join(" · ") }
}

/// Tóm tắt của một mục, hiện cạnh tên khi mục đang gập.
#[component]
fn Brief(id: &'static str, text: String) -> Element {
    rsx! { if !crate::settings::is_open(id) { span { class: "brief", "{text}" } } }
}

/// Các mục thiết lập, cùng thứ tự và tên với bản 1.x.
#[component]
fn Form() -> Element {
    let o = SETTINGS.read().out.clone();
    let folder_name = if o.folder.is_empty() { "Chọn thư mục...".to_string() } else { o.folder.clone() };
    let lossy = matches!(o.format.as_str(), "jpg" | "webp" | "avif");
    let example = current().map(|p| ship::name(&o, &p, 0, ids().len().max(1))).unwrap_or_default();
    let two = o.resize == "wh";
    let named = o.rename_on && o.rename == "template";
    let format = match o.format.as_str() { "jpg" => "JPEG", "webp" => "WebP", "avif" => "AVIF", "png" => "PNG", _ => "TIFF" };
    let side = if !o.resize_on { "cỡ gốc".into() } else { match o.resize.as_str() { "mp" => format!("{} MP", o.mp), "pct" => format!("{} %", o.pct), "wh" => format!("{} × {} px", o.wide, o.high), "short" => format!("cạnh ngắn {} px", o.wide), _ => format!("cạnh dài {} px", o.wide) } };
    let skipped: Vec<&str> = [(o.edit, "không chỉnh màu"), (o.clean, "không Smart Denoise"), (o.crop, "không crop")].into_iter().filter(|t| !t.0).map(|t| t.1).collect();
    rsx! {
        Panel { id: "x-place", title: "Export Location: nơi lưu", extra: rsx! { Brief { id: "x-place", text: match o.place.as_str() { "folder" => o.folder.clone(), "same" => "Cùng thư mục với ảnh gốc".into(), "desktop" => "Desktop".into(), _ => "Thư mục Xuat cạnh ảnh gốc".into() } } },
            Field { name: "Export To", Pick { value: o.place.clone(), options: vec![("default", "Thư mục Xuat cạnh ảnh gốc"), ("folder", "Thư mục tự chọn"), ("same", "Cùng thư mục với ảnh gốc"), ("desktop", "Desktop")], set: |v: String| { let ask = v == "folder" && SETTINGS.peek().out.folder.is_empty(); put(|o| o.place = v); if ask { choose() } }, label: "Nơi lưu" } }
            Field { name: "Folder", span { class: "path", title: "{o.folder}", "{folder_name}" } button { onclick: |_| choose(), "Choose..." } }
            Field { name: "Subfolder", Check { on: o.sub_on, text: "Đặt vào thư mục con", set: |v| put(|o| o.sub_on = v) } Words { value: o.sub.clone(), hint: "tên thư mục con", off: !o.sub_on, set: |v| put(|o| o.sub = v), label: "Tên thư mục con" } }
            Field { name: "Existing Files", Pick { value: o.existing.clone(), options: vec![("ask", "Hỏi tôi (Ask what to do)"), ("unique", "Thêm số vào tên mới"), ("overwrite", "Ghi đè không hỏi"), ("skip", "Bỏ qua ảnh đó")], set: |v| put(|o| o.existing = v), label: "Khi trùng tên file" } }
        }
        Panel { id: "x-name", title: "File Naming: đặt tên file", extra: rsx! { Brief { id: "x-name", text: example.clone() } },
            Field { name: "Rename To", Check { on: o.rename_on, text: "Đổi tên theo", set: |v| put(|o| o.rename_on = v) } Pick { value: o.rename.clone(), options: NAMES.to_vec(), off: !o.rename_on, set: |v| put(|o| o.rename = v), label: "Cách đặt tên" } }
            Field { name: "Template", Words { value: o.template.clone(), off: !named, hint: "{{ngay}}_{{chu}}_{{so}}", set: |v| put(|o| o.template = v), label: "Mẫu tên" }
                select { "aria-label": "Chèn biến", disabled: !named, onchange: |e| { let v = e.value(); if !v.is_empty() { put(|o| o.template += &v) } js("document.querySelector('[aria-label=\"Chèn biến\"]').value = ''".into()) }, option { value: "", selected: true, "Chèn biến" } for (v, t) in VARS { option { key: "{v}", value: v, "{v}  {t}" } } }
            }
            Field { name: "Custom Text", Words { value: o.custom.clone(), off: !o.rename_on, hint: "vd: ThuanHai_vs_HaiCa", set: |v| put(|o| o.custom = v), label: "Chữ tự đặt" } Count { value: o.start as f32, min: 0.0, max: 999999.0, unit: "số bắt đầu", off: !o.rename_on, set: |v| put(|o| o.start = v as u32), label: "Số bắt đầu" } }
            Field { name: "Extensions", Pick { value: if o.upper { "u" } else { "l" }, options: vec![("l", "chữ thường (.jpg)"), ("u", "CHỮ HOA (.JPG)")], set: |v: String| put(|o| o.upper = v == "u"), label: "Đuôi file" } }
            Field { name: "Example", b { "{example}" } }
        }
        Panel { id: "x-file", title: "File Settings: định dạng", extra: rsx! { Brief { id: "x-file", text: if lossy { format!("{format} {}", o.quality) } else { format!("{format} {} bit", o.bits) } } },
            Field { name: "Image Format", Pick { value: o.format.clone(), options: vec![("jpg", "JPEG"), ("webp", "WebP (nhẹ hơn JPEG, cho web)"), ("avif", "AVIF (nhẹ nhất, xuất chậm)"), ("png", "PNG"), ("tif", "TIFF")], set: |v| put(|o| o.format = v), label: "Định dạng" } }
            Field { name: "Color Space", Pick { value: o.space.clone(), options: vec![("same", "Như ảnh gốc (thường là sRGB)"), ("srgb", "sRGB (web, điện thoại, tiệm in thường)"), ("adobe", "Adobe RGB (1998) (in ấn)"), ("p3", "Display P3 (màn hình rộng màu)")], off: matches!(o.format.as_str(), "webp" | "avif"), set: |v| put(|o| o.space = v), label: "Hệ màu" } }
            if lossy {
                Field { name: "Quality", input { r#type: "range", min: 10, max: 100, value: "{o.quality}", style: "--p:{(o.quality as f32 - 10.0) / 90.0};--z:0", "aria-label": "Chất lượng", oninput: |e| if let Ok(v) = e.value().parse() { put(|o| o.quality = v) } } output { "{o.quality}" } }
                Field { name: "File Size", Check { on: o.limit_on, text: "Giới hạn dung lượng", set: |v| put(|o| o.limit_on = v) } Count { value: o.limit_kb as f32, min: 20.0, max: 100000.0, unit: "KB", off: !o.limit_on, set: |v| put(|o| o.limit_kb = v as u32), label: "Giới hạn KB" } }
            }
            if o.format == "jpg" { Field { name: "JPEG", Pick { value: o.chroma.clone(), options: vec![("auto", "Màu: tự động"), ("444", "Màu: đủ (4:4:4)"), ("420", "Màu: gọn (4:2:0)")], set: |v| put(|o| o.chroma = v), label: "Độ mịn màu" } Check { on: o.progressive, text: "Progressive (hiện dần trên web)", set: |v| put(|o| o.progressive = v) } } }
            if !lossy { Field { name: "Bit Depth", Pick { value: o.bits.to_string(), options: vec![("8", "8 bit"), ("16", "16 bit")], set: |v: String| put(|o| o.bits = v.parse().unwrap_or(8)), label: "Số bit" } if o.format == "tif" { Pick { value: o.tiff.clone(), options: vec![("lzw", "Nén LZW"), ("zip", "Nén ZIP"), ("none", "Không nén")], set: |v| put(|o| o.tiff = v), label: "Nén TIFF" } } } }
        }
        Panel { id: "x-size", title: "Image Sizing: kích thước", extra: rsx! { Brief { id: "x-size", text: format!("{side} · {} ppi", o.ppi) } },
            Field { name: "Resize to Fit", Check { on: o.resize_on, text: "Đổi cỡ theo", set: |v| put(|o| o.resize_on = v) }
                Pick { value: o.resize.clone(), options: vec![("long", "Cạnh dài (Long Edge)"), ("short", "Cạnh ngắn (Short Edge)"), ("wh", "Vừa khung rộng x cao"), ("mp", "Số megapixel"), ("pct", "Phần trăm")], off: !o.resize_on, set: |v| put(|o| o.resize = v), label: "Đổi cỡ theo" }
                select { "aria-label": "Cỡ hay dùng", onchange: |e| { if let Ok(v) = e.value().parse::<u32>() { put(|o| (o.resize_on, o.resize, o.wide, o.high) = (true, "long".into(), v, v)) } js("document.querySelector('[aria-label=\"Cỡ hay dùng\"]').value = ''".into()) }, option { value: "", selected: true, "Cỡ hay dùng" } for (t, v) in COMMON { option { key: "{v}", value: "{v}", "{t}" } } }
            }
            Field { name: "Size",
                match o.resize.as_str() {
                    "mp" => rsx! { Count { value: o.mp, min: 0.1, max: 400.0, unit: "MP", off: !o.resize_on, set: |v| put(|o| o.mp = v), label: "Megapixel" } },
                    "pct" => rsx! { Count { value: o.pct, min: 1.0, max: 400.0, unit: "%", off: !o.resize_on, set: |v| put(|o| o.pct = v), label: "Phần trăm" } },
                    _ => rsx! { Count { value: o.wide as f32, min: 16.0, max: 60000.0, unit: "px", off: !o.resize_on, set: |v| put(|o| o.wide = v as u32), label: "Cạnh (px)" } },
                }
                if two { Count { value: o.high as f32, min: 16.0, max: 60000.0, unit: "px cao", off: !o.resize_on, set: |v| put(|o| o.high = v as u32), label: "Chiều cao (px)" } }
                Check { on: o.no_enlarge, text: "Không phóng to (Don't Enlarge)", off: !o.resize_on, set: |v| put(|o| o.no_enlarge = v) }
            }
            Field { name: "Resolution", Count { value: o.ppi as f32, min: 1.0, max: 2400.0, unit: "ppi", set: |v| put(|o| o.ppi = v as u32), label: "Độ phân giải in" } }
        }
        Panel { id: "x-sharp", title: "Output Sharpening: làm nét khi xuất", extra: rsx! { Brief { id: "x-sharp", text: if o.sharpen_on { "Đang bật".to_string() } else { "Tắt".into() } } },
            Field { name: "Sharpen For", Check { on: o.sharpen_on, text: "Làm nét cho", set: |v| put(|o| o.sharpen_on = v) } Pick { value: o.sharpen_for.clone(), options: vec![("screen", "Màn hình (Screen)"), ("matte", "Giấy mờ (Matte)"), ("glossy", "Giấy bóng (Glossy)")], off: !o.sharpen_on, set: |v| put(|o| o.sharpen_for = v), label: "Làm nét cho" } }
            Field { name: "Amount", Pick { value: o.sharpen.clone(), options: vec![("low", "Nhẹ (Low)"), ("standard", "Vừa (Standard)"), ("high", "Mạnh (High)")], off: !o.sharpen_on, set: |v| put(|o| o.sharpen = v), label: "Mức làm nét" } }
        }
        Panel { id: "x-what", title: "Nội dung ảnh: áp những chỉnh sửa nào", extra: rsx! { Brief { id: "x-what", text: if skipped.is_empty() { "Đầy đủ như trong app".to_string() } else { skipped.join(", ") } } },
            Field { name: "Áp vào ảnh", Check { on: o.edit, text: "Chỉnh màu, retouch, khử nháy đèn", set: |v| put(|o| o.edit = v) } }
            Field { name: "", Check { on: o.clean, off: !o.edit, text: "Smart Denoise", set: |v| put(|o| o.clean = v) } Check { on: o.crop, text: "Crop", set: |v| put(|o| o.crop = v) } }
        }
        Panel { id: "x-face", title: "Retouch: da mặt", extra: rsx! { Brief { id: "x-face", text: if o.retouch_on { face_text(&o) } else { "Tắt".into() } } },
            Field { name: "", Check { on: o.retouch_on, text: "Retouch tất cả ảnh khi xuất", set: |v| put(|o| o.retouch_on = v) } Pick { value: if o.retouch_own.is_some() { "own".to_string() } else { o.retouch_level.to_string() }, options: { let mut v = vec![("0", LEVELS[0].0), ("1", LEVELS[1].0), ("2", LEVELS[2].0), ("3", LEVELS[3].0)]; if o.retouch_own.is_some() { v.push(("own", "Tự đặt")) } v }, off: !o.retouch_on, set: |v: String| if v != "own" { put(|o| (o.retouch_level, o.retouch_own) = (v.parse().unwrap_or(0), None)) }, label: "Mức retouch" }
                button { class: "btn", disabled: ids().is_empty(), title: "Mở tab Retouch để đặt mức cho lần xuất này, xem thử trên ảnh. Ảnh thật không bị đổi", onclick: |_| { let r = ship::face_level(&SETTINGS.peek().out); *SESSION.write() = Some(r); super::go(Page::Retouch) }, "Cài đặt..." } }
            Field { name: "Công cụ", for (bit, t) in [(1u8, "Heal"), (2, "Dodge & Burn"), (4, "Portrait Volumes")] { Check { key: "{t}", on: o.retouch_off & bit == 0, text: t, off: !o.retouch_on, set: move |v| put(|o| if v { o.retouch_off &= !bit } else { o.retouch_off |= bit }) } } Check { on: if o.retouch_own.is_some() { o.retouch_off & 8 == 0 } else { o.retouch_teeth }, text: "Làm trắng răng", off: !o.retouch_on, set: |v| put(|o| if o.retouch_own.is_some() { if v { o.retouch_off &= !8 } else { o.retouch_off |= 8 } } else { o.retouch_teeth = v }) } }
            Field { name: "Mức đang đặt", b { {face_text(&o)} } }
            Field { name: "", Check { on: o.retouch_keep, text: "Ảnh đã retouch riêng thì giữ thiết lập của ảnh đó", off: !o.retouch_on, set: |v| put(|o| o.retouch_keep = v) } }
        }
        Panel { id: "x-mark", title: "Watermarking: logo, chữ bản quyền", extra: rsx! { Brief { id: "x-mark", text: if o.mark_on { "Đang gắn".to_string() } else { "Tắt".into() } } },
            Field { name: "Watermark", Check { on: o.mark_on, text: "Gắn", set: |v| put(|o| o.mark_on = v) }
select { "aria-label": "Bộ watermark", disabled: !o.mark_on, onchange: |e| { let v = e.value(); let got = mark::builtin().into_iter().find(|b| b.0 == v).map(|b| b.1).or_else(|| SETTINGS.peek().marks.iter().find(|b| b.0 == v).map(|b| b.1.clone())); if let Some(m) = got { put(|o| o.mark = m) } },
                    option { value: "", selected: !SETTINGS.read().marks.iter().any(|b| b.1 == o.mark) && !mark::builtin().iter().any(|b| b.1 == o.mark), if o.mark.count() > 1 { "Tự đặt ({o.mark.count()} logo, chữ)" } else { "Tự đặt" } }
                    for (n, b) in mark::builtin() { option { key: "{n}", value: n, selected: b == o.mark, "{n}" } }
                    for (n, b) in SETTINGS.read().marks.iter() { option { key: "+{n}", value: "{n}", selected: *b == o.mark, "★ {n}" } } }
                button { disabled: !o.mark_on, onclick: |_| *SHEET.write() = Some(Sheet::Mark), "Sửa..." } }
        }
        Panel { id: "x-meta", title: "Metadata: thông tin ghi trong file", extra: rsx! { Brief { id: "x-meta", text: match o.metadata.as_str() { "all" => "Tất cả".to_string(), "none" => "Không có".into(), _ => "Chỉ bản quyền".into() } } },
            Field { name: "Include", Pick { value: o.metadata.clone(), options: vec![("all", "Tất cả metadata (EXIF, caption)"), ("copyright", "Chỉ bản quyền (Artist, Copyright)"), ("none", "Không có")], set: |v| put(|o| o.metadata = v), label: "Metadata" } }
            Field { name: "Remove", Check { on: o.strip_person, text: "Bỏ tên người", set: |v| put(|o| o.strip_person = v) } Check { on: o.strip_gps, text: "Bỏ vị trí GPS", set: |v| put(|o| o.strip_gps = v) } Check { on: o.strip_caption, text: "Bỏ caption, từ khoá", set: |v| put(|o| o.strip_caption = v) } }
            Field { name: "Tác giả", Words { value: o.artist.clone(), hint: "trống = giữ như ảnh gốc", set: |v| put(|o| o.artist = v), label: "Tác giả" } }
            Field { name: "Bản quyền", Words { value: o.copyright.clone(), hint: "trống = giữ như ảnh gốc", set: |v| put(|o| o.copyright = v), label: "Bản quyền" } }
        }
        Panel { id: "x-after", title: "Post-Processing: sau khi xuất", extra: rsx! { Brief { id: "x-after", text: { let mut v = vec![match o.after.as_str() { "explorer" => "Mở thư mục", "app" => "Mở bằng app khác", _ => "" }]; if o.ftp { v.push("Upload FTP") } if o.beep { v.push("Kêu bíp") } v.retain(|t| !t.is_empty()); if v.is_empty() { "Không làm gì".to_string() } else { v.join(", ") } } } },
            Field { name: "After Export", Pick { value: o.after.clone(), options: vec![("nothing", "Không làm gì (Do nothing)"), ("explorer", "Mở thư mục chứa ảnh"), ("app", "Mở bằng ứng dụng khác")], set: |v| put(|o| o.after = v), label: "Sau khi xuất" } }
            Field { name: "Application", span { class: "path", if o.app.is_empty() { "Chọn ứng dụng (vd Photoshop, Zalo)..." } else { "{o.app}" } } button { disabled: o.after != "app", onclick: |_| choose_app(), "Choose..." } }
            Field { name: "Thêm", Check { on: o.ftp, text: "Upload FTP", set: |v| put(|o| o.ftp = v) } button { onclick: |_| *SHEET.write() = Some(Sheet::FtpPut), "Cài đặt FTP..." } }
            Field { name: "", Check { on: o.beep, text: "Kêu bíp khi xong", set: |v| put(|o| o.beep = v) } }
        }
    }
}

fn choose() {
    spawn_forever(async {
        if let Some(d) = rfd::AsyncFileDialog::new().set_title("Lưu ảnh xuất vào").pick_folder().await {
            put(|o| (o.folder, o.place) = (d.path().to_string_lossy().into(), "folder".into()));
        }
    });
}

fn choose_app() {
    spawn_forever(async {
        if let Some(d) = rfd::AsyncFileDialog::new().set_title("Mở ảnh xuất bằng").pick_file().await {
            put(|o| o.app = d.path().to_string_lossy().into());
        }
    });
}

/// Những gì AI đã học từ cách người dùng chỉnh ảnh.
#[component]
pub fn Habits() -> Element {
    rsx! {
        div { class: "veil", onclick: |_| *SHEET.write() = None }
        section { class: "dialog", role: "dialog", "aria-label": "Thói quen AI đã học",
            h1 { "Thói quen AI đã học" }
            taste::Habits {}
            footer {
                button { title: "File ai_style.json của bản 1.x, hoặc file người khác gửi", onclick: |_| bring(), "Nhập từ file..." }
                button { class: "main", onclick: |_| *SHEET.write() = None, "Xong" }
            }
        }
    }
}

fn bring() {
    spawn_forever(async {
        if let Some(f) = rfd::AsyncFileDialog::new().set_title("File thói quen").add_filter("Thói quen AI", &["json"]).pick_file().await {
            *NOTE.write() = match taste::import(f.path()) {
                Some(0) => "File này không có mẫu nào dùng được: các mẫu đã có sẵn, hoặc do bản trước 1.12.2 ghi".into(),
                Some(n) => format!("Đã nhận thêm {n} mẫu"),
                None => "Không đọc được file này".into(),
            };
        }
    });
}
