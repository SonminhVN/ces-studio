//! Tab Export, cùng bố cục với bản 1.x. Trái: ảnh nào được xuất, preset. Giữa: các mục thiết lập. Phải: xem trước, tên, cỡ, nơi lưu và nút Xuất.
//! Chỉ xuất khi người dùng bấm nút hoặc phím.
use super::{cull::Film, js, Panel};
use crate::{acts, crew, dials::LEVELS, folder, host, look, model::*, serve::url, settings::{tweak, SETTINGS}, ship::{self, Mark, Out, NAMES, VARS}, taste};
use dioxus::{core::spawn_forever, prelude::*};
use std::{cell::{Cell, RefCell}, collections::BTreeSet, path::{Path, PathBuf}, sync::{Arc, Mutex}};

/// Lượt xuất đang chờ hỏi vì trùng tên file có sẵn: ảnh, các thiết lập, số file trùng.
static WAIT: GlobalSignal<Option<(Vec<u32>, Vec<(String, Out)>, usize)>> = Signal::global(|| None);
/// Kết quả "Dựng thử" của ảnh đang xem: (ảnh, thiết lập, số byte, rộng, cao).
static TRIED: GlobalSignal<Option<(u32, Out, usize, usize, usize)>> = Signal::global(|| None);
/// Logo cho hình xem trước: số lần đổi, cỡ.
static LOGO: GlobalSignal<(u32, usize, usize)> = Signal::global(|| (0, 0, 0));
pub static LOGO_PNG: Mutex<Vec<u8>> = Mutex::new(Vec::new());

fn put(f: impl FnOnce(&mut Out)) {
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
    taste::learn(&ids, 1.0); // ảnh đem giao là ảnh đã ưng
    spawn_forever(async move {
        *BUSY.write() = Some(("Chuẩn bị xuất".into(), 0, 0));
        crate::flick::fill(&ids).await; // ảnh đã bật khử nháy phải có số đo
        let (total, taken) = (ids.len(), Arc::new(Mutex::new(BTreeSet::<PathBuf>::new())));
        let (done, skip, bad, files, dirs) = (Cell::new(0), Cell::new(0), RefCell::new(String::new()), RefCell::new(vec![]), RefCell::new(BTreeSet::new()));
        for (name, o) in &runs {
            let order: std::collections::HashMap<u32, usize> = ids.iter().enumerate().map(|(i, id)| (*id, i)).collect();
            let what = if name.is_empty() { "Đang xuất".to_string() } else { format!("Đang xuất: {}", name.split(" (").next().unwrap_or(name)) };
            let o = Arc::new(o.clone());
            crew::each_by(crew::exporters(&ids), &ids, &what, || true, |id| {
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
pub fn Check(on: bool, text: &'static str, set: EventHandler<bool>, #[props(default)] off: bool) -> Element {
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
    // hình xem trước cần ảnh lớn và logo
    use_effect(|| if let Some(id) = *NOW.read() { look::prepare(vec![id]) });
    let mark = use_memo(|| SETTINGS.read().out.mark.clone());
    use_effect(move || {
        let m = mark();
        spawn(async move {
            if let Some(Some((b, w, h))) = crew::run(move || ship::sample(&m)).await {
                *LOGO_PNG.lock().unwrap() = b;
                let k = LOGO.peek().0 + 1;
                *LOGO.write() = (k, w, h);
            }
        });
    });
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
                        div { key: "{name}", class: if i == 4 { "leaf first" } else { "leaf" },
                            input { r#type: "checkbox", checked: s.out_ticked.contains(&name), "aria-label": "Xuất cả bản {name}", onchange: { let name = name.clone(); move |e: FormEvent| tweak(|s| { s.out_ticked.retain(|t| *t != name); if e.checked() { s.out_ticked.push(name.clone()) } }) } }
                            button { class: if one == o { "line on" } else { "line" }, title: "{name}", onclick: { let one = one.clone(); move |_| put(|o| *o = one.clone()) }, span { "{name}" } }
                            if i >= 4 { button { class: "x", "aria-label": "Xoá preset {name}", onclick: { let name = name.clone(); move |_| tweak(|s| { s.out_mine.retain(|m| m.0 != name); s.out_ticked.retain(|t| *t != name) }) }, "×" } }
                        }
                    }
                    if s.out_ticked.len() > 1 { Check { on: s.out_each, text: "Mỗi preset một thư mục con", set: |v| tweak(|s| s.out_each = v) } }
                    Save {}
                }
                main { class: "form", Form {} }
                aside { class: "side",
                    if let Some(id) = now { Look { id, o: runs[0].1.clone(), at: 0, total: n.max(1) } }
                    button { class: "main full", disabled: n == 0 || busy, title: "Ctrl+Shift+E", onclick: |_| run(), if runs.len() > 1 { "Xuất {n} ảnh × {runs.len()} bản" } else { "Xuất {n} ảnh" } }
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
    rsx! {
        div { class: "pair",
            input { r#type: "text", placeholder: "Tên preset mới", value: "{name}", "aria-label": "Tên preset mới", oninput: move |e| name.set(e.value()) }
            button { disabled: name.read().trim().is_empty(), onclick: move |_| {
                let n = name.peek().trim().to_string();
                tweak(|s| { let o = s.out.clone(); s.out_mine.retain(|m| m.0 != n); s.out_mine.push((n.clone(), o)) });
                name.set(String::new());
            }, "Lưu" }
        }
    }
}

/// Hình xem trước kèm logo đúng chỗ, và các con số của file sẽ ra.
#[component]
fn Look(id: u32, o: Out, at: usize, total: usize) -> Element {
    let Some(p) = photo(id) else { return rsx! {} };
    let large = look::large_ready(&p);
    let (w, h) = ship::size_of(&o, &p);
    let (k, lw, lh) = *LOGO.read();
    let m = &o.mark;
    // cùng cách đặt với ship::spot, tính theo phần trăm của khung ảnh
    let wide = m.size.min(if lw > 0 { 100.0 / p.ratio() * lw as f32 / lh.max(1) as f32 } else { 100.0 });
    let (gx, gy) = (m.inset * p.ratio().recip().min(1.0), m.inset * p.ratio().min(1.0));
    let mut c = m.anchor.chars();
    let (v, u) = (c.next().unwrap_or('t'), c.next().unwrap_or('c'));
    let place = format!("width:{wide}%;opacity:{};{}{}", m.opacity / 100.0, match u { 'l' => format!("left:{gx}%;"), 'r' => format!("right:{gx}%;"), _ => format!("left:{}%;", (100.0 - wide) / 2.0) },
        match v { 'b' => format!("bottom:{gy}%"), 'm' => "top:50%;transform:translateY(-50%)".into(), _ => format!("top:{gy}%") });
    let dir = top().map(|t| ship::dir(&o, &p.path, &t).to_string_lossy().to_string()).unwrap_or_default();
    let tried = TRIED.read().clone().filter(|t| t.0 == p.id && t.1 == o);
    let cm = |v: usize| v as f64 / o.ppi.max(1) as f64 * 2.54;
    rsx! {
        div { class: "shot2", style: "--r:{p.ratio()}",
            div {
                img { src: if large { url("v", p.id, p.ver) } else { url("t", p.id, p.ver) }, alt: "{p.name}", draggable: "false" }
                if o.mark_on && k > 0 { img { class: "logo", src: "/ces/o/logo/{k}", alt: "", style: "{place}", draggable: "false" } }
            }
        }
        dl {
            dt { "Tên file" } dd { "{ship::name(&o, &p, at, total)}" }
            dt { "Kích thước" } dd { "{w} × {h} px · {w as f64 * h as f64 / 1e6:.1} MP · in {cm(w):.1} × {cm(h):.1} cm" }
            dt { "Dung lượng" } dd { if let Some(t) = &tried { "{size_text(t.2)}" } else { button { class: "tiny", onclick: { let (p, o) = (p.clone(), o.clone()); move |_| measure(p.clone(), o.clone()) }, "Dựng thử" } } }
            dt { "Nơi lưu" } dd { "{dir} " if Path::new(&dir).is_dir() { button { class: "tiny", onclick: { let d = dir.clone(); move |_| host::reveal(Path::new(&d)) }, "Mở" } } }
        }
    }
}

fn size_text(b: usize) -> String {
    if b >= 1 << 20 { format!("{:.1} MB", b as f64 / 1048576.0) } else { format!("{:.0} KB", b as f64 / 1024.0) }
}

fn measure(p: Photo, o: Out) {
    spawn_forever(async move {
        let (id, set) = (p.id, o.clone());
        match crew::run(move || ship::make(&p, &o)).await {
            Some(Ok((b, w, h))) => *TRIED.write() = Some((id, set, b.len(), w, h)),
            Some(Err(e)) => *NOTE.write() = format!("Không dựng được ảnh này: {e}"),
            None => *NOTE.write() = "Hết bộ nhớ".into(),
        }
    });
}

/// Các mục thiết lập, cùng thứ tự và tên với bản 1.x.
#[component]
fn Form() -> Element {
    let o = SETTINGS.read().out.clone();
    let folder_name = if o.folder.is_empty() { "Chọn thư mục...".to_string() } else { o.folder.clone() };
    let lossy = matches!(o.format.as_str(), "jpg" | "webp");
    let example = current().map(|p| ship::name(&o, &p, 0, ids().len().max(1))).unwrap_or_default();
    let level = LEVELS[o.retouch_level.min(3)].1;
    let two = o.resize == "wh";
    rsx! {
        Panel { id: "x-place", title: "Export Location: nơi lưu",
            Field { name: "Export To", Pick { value: o.place.clone(), options: vec![("default", "Thư mục Xuat cạnh ảnh gốc"), ("folder", "Thư mục tự chọn"), ("same", "Cùng thư mục với ảnh gốc"), ("desktop", "Desktop")], set: |v: String| { let ask = v == "folder" && SETTINGS.peek().out.folder.is_empty(); put(|o| o.place = v); if ask { choose() } }, label: "Nơi lưu" } }
            if o.place == "folder" { Field { name: "Folder", span { class: "path", title: "{o.folder}", "{folder_name}" } button { onclick: |_| choose(), "Choose..." } } }
            Field { name: "Subfolder", Check { on: o.sub_on, text: "Đặt vào thư mục con", set: |v| put(|o| o.sub_on = v) } Words { value: o.sub.clone(), hint: "tên thư mục con", off: !o.sub_on, set: |v| put(|o| o.sub = v), label: "Tên thư mục con" } }
            Field { name: "Existing Files", Pick { value: o.existing.clone(), options: vec![("ask", "Hỏi tôi (Ask what to do)"), ("unique", "Thêm số vào tên mới"), ("overwrite", "Ghi đè không hỏi"), ("skip", "Bỏ qua ảnh đó")], set: |v| put(|o| o.existing = v), label: "Khi trùng tên file" } }
        }
        Panel { id: "x-name", title: "File Naming: đặt tên file",
            Field { name: "Rename To", Check { on: o.rename_on, text: "Đổi tên theo", set: |v| put(|o| o.rename_on = v) } Pick { value: o.rename.clone(), options: NAMES.to_vec(), off: !o.rename_on, set: |v| put(|o| o.rename = v), label: "Cách đặt tên" } }
            if o.rename_on && o.rename == "template" {
                Field { name: "Template", Words { value: o.template.clone(), hint: "{{ngay}}_{{chu}}_{{so}}", set: |v| put(|o| o.template = v), label: "Mẫu tên" }
                    select { "aria-label": "Chèn biến", onchange: |e| { let v = e.value(); if !v.is_empty() { put(|o| o.template += &v) } js("document.querySelector('[aria-label=\"Chèn biến\"]').value = ''".into()) }, option { value: "", selected: true, "Chèn biến" } for (v, t) in VARS { option { key: "{v}", value: v, "{v}  {t}" } } }
                }
            }
            if o.rename_on { Field { name: "Custom Text", Words { value: o.custom.clone(), hint: "vd: ThuanHai_vs_HaiCa", set: |v| put(|o| o.custom = v), label: "Chữ tự đặt" } Count { value: o.start as f32, min: 0.0, max: 999999.0, unit: "số bắt đầu", set: |v| put(|o| o.start = v as u32), label: "Số bắt đầu" } } }
            Field { name: "Extensions", Pick { value: if o.upper { "u" } else { "l" }, options: vec![("l", "chữ thường (.jpg)"), ("u", "CHỮ HOA (.JPG)")], set: |v: String| put(|o| o.upper = v == "u"), label: "Đuôi file" } }
            Field { name: "Example", b { "{example}" } }
        }
        Panel { id: "x-file", title: "File Settings: định dạng",
            Field { name: "Image Format", Pick { value: o.format.clone(), options: vec![("jpg", "JPEG"), ("webp", "WebP (nhẹ hơn JPEG, cho web)"), ("png", "PNG"), ("tif", "TIFF")], set: |v| put(|o| o.format = v), label: "Định dạng" } }
            Field { name: "Color Space", Pick { value: o.space.clone(), options: vec![("srgb", "sRGB (web, điện thoại, tiệm in thường)"), ("adobe", "Adobe RGB (1998)"), ("p3", "Display P3")], off: o.format == "webp", set: |v| put(|o| o.space = v), label: "Hệ màu" } }
            if lossy {
                Field { name: "Quality", input { r#type: "range", min: 30, max: 100, value: "{o.quality}", style: "--p:{(o.quality as f32 - 30.0) / 70.0};--z:0", "aria-label": "Chất lượng", oninput: |e| if let Ok(v) = e.value().parse() { put(|o| o.quality = v) } } output { "{o.quality}" } }
                Field { name: "File Size", Check { on: o.limit_on, text: "Giới hạn dung lượng", set: |v| put(|o| o.limit_on = v) } Count { value: o.limit_kb as f32, min: 20.0, max: 100000.0, unit: "KB", off: !o.limit_on, set: |v| put(|o| o.limit_kb = v as u32), label: "Giới hạn KB" } }
            }
            if o.format == "jpg" { Field { name: "JPEG", Pick { value: o.chroma.clone(), options: vec![("auto", "Màu: tự động"), ("444", "Màu: đủ (4:4:4)"), ("420", "Màu: gọn (4:2:0)")], set: |v| put(|o| o.chroma = v), label: "Độ mịn màu" } Check { on: o.progressive, text: "Progressive (hiện dần trên web)", set: |v| put(|o| o.progressive = v) } } }
            if !lossy { Field { name: "Bit Depth", Pick { value: o.bits.to_string(), options: vec![("8", "8 bit"), ("16", "16 bit")], set: |v: String| put(|o| o.bits = v.parse().unwrap_or(8)), label: "Số bit" } if o.format == "tif" { Check { on: o.zip, text: "Nén ZIP (không mất gì)", set: |v| put(|o| o.zip = v) } } } }
        }
        Panel { id: "x-size", title: "Image Sizing: kích thước",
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
        Panel { id: "x-sharp", title: "Output Sharpening: làm nét khi xuất",
            Field { name: "Sharpen For", Check { on: o.sharpen_on, text: "Làm nét cho", set: |v| put(|o| o.sharpen_on = v) } Pick { value: o.sharpen_for.clone(), options: vec![("screen", "Màn hình (Screen)"), ("matte", "Giấy mờ (Matte)"), ("glossy", "Giấy bóng (Glossy)")], off: !o.sharpen_on, set: |v| put(|o| o.sharpen_for = v), label: "Làm nét cho" } }
            Field { name: "Amount", Pick { value: o.sharpen.clone(), options: vec![("low", "Nhẹ (Low)"), ("standard", "Vừa (Standard)"), ("high", "Mạnh (High)")], off: !o.sharpen_on, set: |v| put(|o| o.sharpen = v), label: "Mức làm nét" } }
        }
        Panel { id: "x-what", title: "Nội dung ảnh: áp những chỉnh sửa nào", Field { name: "Áp vào ảnh", Check { on: o.edit, text: "Chỉnh màu, trắng da, retouch", set: |v| put(|o| o.edit = v) } } }
        Panel { id: "x-face", title: "Retouch: da mặt",
            Field { name: "", Check { on: o.retouch_on, text: "Retouch tất cả ảnh khi xuất", set: |v| put(|o| o.retouch_on = v) } Pick { value: o.retouch_level.to_string(), options: vec![("0", LEVELS[0].0), ("1", LEVELS[1].0), ("2", LEVELS[2].0), ("3", LEVELS[3].0)], off: !o.retouch_on, set: |v: String| put(|o| o.retouch_level = v.parse().unwrap_or(0)), label: "Mức retouch" } }
            Field { name: "Công cụ", for (bit, t) in [(1u8, "Heal"), (2, "Dodge & Burn"), (4, "Portrait Volumes")] { Check { key: "{t}", on: o.retouch_off & bit == 0, text: t, off: !o.retouch_on, set: move |v| put(|o| if v { o.retouch_off &= !bit } else { o.retouch_off |= bit }) } } Check { on: o.retouch_teeth, text: "Làm trắng răng", off: !o.retouch_on, set: |v| put(|o| o.retouch_teeth = v) } }
            Field { name: "Mức đang đặt", b { "Heal {level.heal:.0} · Dodge & Burn {level.even:.0} · Portrait Volumes {level.form:.0}" if o.retouch_teeth { " · Làm trắng răng {level.teeth.max(50.0):.0}" } } }
            Field { name: "", Check { on: o.retouch_keep, text: "Ảnh đã retouch riêng thì giữ thiết lập của ảnh đó", off: !o.retouch_on, set: |v| put(|o| o.retouch_keep = v) } }
        }
        Panel { id: "x-mark", title: "Watermarking: logo, chữ bản quyền",
            Field { name: "Watermark", Check { on: o.mark_on, text: "Gắn", set: |v| put(|o| o.mark_on = v) }
                Pick { value: o.mark.kind.clone(), options: vec![("logo", "Logo CES"), ("image", "Hình khác (PNG)"), ("text", "Chữ bản quyền")], off: !o.mark_on, set: |v: String| { let ask = v == "image" && SETTINGS.peek().out.mark.image.is_empty(); put(|o| o.mark.kind = v); if ask { choose_mark() } }, label: "Loại watermark" }
                button { disabled: !o.mark_on, onclick: |_| *SHEET.write() = Some(Sheet::Mark), "Sửa..." } }
        }
        Panel { id: "x-meta", title: "Metadata: thông tin ghi trong file",
            Field { name: "Include", Pick { value: o.metadata.clone(), options: vec![("all", "Tất cả metadata (EXIF)"), ("copyright", "Chỉ tác giả, bản quyền"), ("none", "Không ghi gì")], set: |v| put(|o| o.metadata = v), label: "Metadata" } }
            Field { name: "Remove", Check { on: o.strip_person, text: "Bỏ tên người", set: |v| put(|o| o.strip_person = v) } Check { on: o.strip_gps, text: "Bỏ vị trí GPS", set: |v| put(|o| o.strip_gps = v) } Check { on: o.strip_caption, text: "Bỏ caption", set: |v| put(|o| o.strip_caption = v) } }
            Field { name: "Tác giả", Words { value: o.artist.clone(), hint: "trống = giữ như ảnh gốc", set: |v| put(|o| o.artist = v), label: "Tác giả" } }
            Field { name: "Bản quyền", Words { value: o.copyright.clone(), hint: "trống = giữ như ảnh gốc", set: |v| put(|o| o.copyright = v), label: "Bản quyền" } }
        }
        Panel { id: "x-after", title: "Post-Processing: sau khi xuất",
            Field { name: "After Export", Pick { value: o.after.clone(), options: vec![("nothing", "Không làm gì (Do nothing)"), ("explorer", "Mở thư mục chứa ảnh"), ("app", "Mở bằng ứng dụng khác")], set: |v| put(|o| o.after = v), label: "Sau khi xuất" } }
            if o.after == "app" { Field { name: "Application", span { class: "path", if o.app.is_empty() { "Chọn ứng dụng (vd Photoshop, Zalo)..." } else { "{o.app}" } } button { onclick: |_| choose_app(), "Choose..." } } }
            Field { name: "Thêm", Check { on: o.beep, text: "Kêu bíp khi xong", set: |v| put(|o| o.beep = v) } }
        }
    }
}

/// Hộp sửa logo, chữ bản quyền. Xem kết quả ngay ở hình bên phải.
#[component]
pub fn MarkBox() -> Element {
    let m = SETTINGS.read().out.mark.clone();
    let set = |f: fn(&mut Mark, f32), v: f32| put(|o| f(&mut o.mark, v));
    rsx! {
        div { class: "veil clear", onclick: |_| *SHEET.write() = None }
        section { class: "dialog left", role: "dialog", "aria-label": "Watermark",
            h1 { "Watermark" }
            match m.kind.as_str() {
                "text" => rsx! { Field { name: "Chữ", Words { value: m.text.clone(), hint: "© tên bạn", set: |v| put(|o| o.mark.text = v), label: "Chữ bản quyền" } } },
                "image" => rsx! { Field { name: "Hình", span { class: "path", if m.image.is_empty() { "Chưa chọn, đang dùng logo CES" } else { "{m.image}" } } button { onclick: |_| choose_mark(), "Chọn..." } } },
                _ => rsx! { Field { name: "Hình", b { "Logo CES" } } },
            }
            Field { name: "Vị trí", div { class: "nine", for a in ["tl", "tc", "tr", "ml", "mc", "mr", "bl", "bc", "br"] { button { key: "{a}", class: if m.anchor == a { "on" }, "aria-label": "Vị trí {a}", onclick: move |_| put(|o| o.mark.anchor = a.into()) } } } }
            for (name, v, min, max, unit, f) in [("Cỡ", m.size, 2.0f32, 100.0f32, "% bề rộng", (|m, v| m.size = v) as fn(&mut Mark, f32)), ("Cách mép", m.inset, 0.0, 25.0, "%", |m, v| m.inset = v), ("Độ đậm", m.opacity, 5.0, 100.0, "%", |m, v| m.opacity = v)] {
                Field { key: "{name}", name, input { r#type: "range", min: "{min}", max: "{max}", step: 0.5, value: "{v}", style: "--p:{(v - min) / (max - min)};--z:0", "aria-label": name, oninput: move |e| if let Ok(v) = e.value().parse() { set(f, v) } } output { "{v:.1} {unit}" } }
            }
            footer { button { onclick: |_| put(|o| o.mark = Mark { kind: o.mark.kind.clone(), image: o.mark.image.clone(), text: o.mark.text.clone(), ..Default::default() }), "Về mặc định" } button { class: "main", onclick: |_| *SHEET.write() = None, "Xong" } }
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

fn choose_mark() {
    spawn_forever(async {
        if let Some(d) = rfd::AsyncFileDialog::new().set_title("Hình logo").add_filter("Hình", &["png", "webp", "tif", "tiff"]).pick_file().await {
            put(|o| (o.mark.image, o.mark.kind) = (d.path().to_string_lossy().into(), "image".into()));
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
