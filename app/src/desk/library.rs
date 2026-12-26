//! Cây Presets ở cột trái Develop: áp, xem thử, tạo, sửa, xoá; nhập preset Lightroom, đọc thiết lập Lightroom kèm ảnh, và Get more.
use super::{boxes::{subset, Frame, Parts}, export::{Check, Field}, js, left::peek};
use crate::{crew, host, lrc::{self, Found}, model::*, preset::{self, Preset, MINE, MY}, settings::{tweak, SETTINGS}, tones};
use ces_core::{more::PARTS, photo::Edit};
use dioxus::{core::spawn_forever, prelude::*};
use std::{collections::BTreeMap, io::Read, path::PathBuf, sync::{atomic::{AtomicBool, AtomicU64, Ordering::Relaxed}}, time::Duration};

/// Bảng báo kết quả: (tên bảng, các dòng).
pub static REPORT: GlobalSignal<(String, Vec<String>)> = Signal::global(Default::default);
/// Preset đang sửa: (nhóm, tên). None: tạo mới.
static EDITING: GlobalSignal<Option<(String, String)>> = Signal::global(|| None);
/// Đang tạo preset để tự áp cho ảnh mới nhập: các preset đã có từ trước.
pub static FOR_NEW: GlobalSignal<Option<Vec<String>>> = Signal::global(|| None);

fn say(title: &str, lines: Vec<String>) {
    *REPORT.write() = (title.into(), lines);
    *SHEET.write() = Some(Sheet::Report);
}

fn many<'a>(list: impl Iterator<Item = &'a String>) -> Vec<(String, usize)> {
    let mut n: BTreeMap<String, usize> = BTreeMap::new();
    list.for_each(|x| *n.entry(x.clone()).or_default() += 1);
    let mut v: Vec<_> = n.into_iter().collect();
    v.sort_by_key(|t| std::cmp::Reverse(t.1));
    v
}

// ------------------------------------------------------------ nhập
/// Ghi các preset vừa đọc vào thư viện. pack: bộ của Get more. -> số preset mới
fn store(found: &mut [Found], pack: Option<&Pack>) -> usize {
    let many = found.iter().any(|f| f.folder != found[0].folder);
    found.iter_mut().for_each(Found::keep);
    preset::add(found.iter().map(|f| {
        let folder = match pack { Some(p) if many && !f.folder.is_empty() => format!("{} · {}", p.title, f.folder), Some(p) => p.title.clone(), None if f.folder.is_empty() => "Lightroom".into(), None => f.folder.clone() };
        let name: String = f.name.trim().chars().filter(|c| !c.is_control()).take(80).collect();
        Preset { name: if name.is_empty() { "Preset".into() } else { name }, folder: folder.chars().take(80).collect(), edit: f.edit.pack(), parts: f.parts.iter().map(|p| p.to_string()).collect(), pack: pack.map(|p| p.id.clone()).unwrap_or_default(), ours: false }
    }).collect())
}

fn bring(paths: Vec<PathBuf>) {
    if paths.is_empty() { return }
    *BUSY.write() = Some(("Đang đọc preset".into(), 0, 0));
    spawn_forever(async move {
        let got = crew::run(move || lrc::scan(&paths)).await;
        *BUSY.write() = None;
        let Some((mut found, bad)) = got else { return *NOTE.write() = "Không đọc được các file này".into() };
        let n = if found.is_empty() { 0 } else { store(&mut found, None) };
        let mut t = vec![match (found.len(), n) { (0, _) => "Không nhập được preset nào.".into(), (a, b) if a == b => format!("Đã nhập {n} preset vào mục Presets."), (a, _) => format!("Đã nhập {n} preset vào mục Presets; {} preset đã có từ trước.", a - n) }];
        let notes = many(found.iter().flat_map(|f| &f.notes));
        if !notes.is_empty() {
            t.push("Phần Lightroom có mà app không đọc được, đã bỏ qua:".into());
            t.extend(notes.iter().take(8).map(|(k, n)| format!("•  {k}: {n} preset")));
        }
        if !bad.is_empty() {
            t.push(format!("Bỏ qua {} file:", bad.len()));
            t.extend(bad.iter().take(8).map(|(f, why)| format!("•  {f}: {why}")));
        }
        *NOTE.write() = t[0].clone();
        if t.len() > 1 { say("Nhập preset Lightroom", t) }
    });
}

pub fn choose(folder: bool) {
    spawn_forever(async move {
        let d = rfd::AsyncFileDialog::new().set_title(if folder { "Chọn thư mục chứa preset Lightroom" } else { "Nhập preset Lightroom" });
        let got: Vec<PathBuf> = if folder { d.pick_folder().await.into_iter().map(|f| f.path().into()).collect() } else {
            d.add_filter("Preset Lightroom", &["xmp", "lrtemplate", "zip", "dng"]).add_filter("Ảnh đã chỉnh trong Lightroom", &["jpg", "jpeg", "tif", "tiff", "dng"]).pick_files().await.into_iter().flatten().map(|f| f.path().into()).collect()
        };
        bring(got);
    });
}

/// Đọc thiết lập Lightroom có trong ảnh, hoặc trong file .xmp cạnh ảnh, rồi áp cho các ảnh đang chọn.
pub fn from_photos() {
    let ids = targets();
    if ids.is_empty() || BUSY.peek().is_some() { return }
    *BUSY.write() = Some(("Đang đọc thiết lập Lightroom".into(), 0, 0));
    spawn_forever(async move {
        let files: Vec<(u32, String)> = ids.iter().filter_map(|i| photo(*i)).map(|p| (p.id, p.path)).collect();
        let got = crew::run(move || files.into_iter().map(|(id, p)| (id, lrc::of_photo(std::path::Path::new(&p)))).collect::<Vec<_>>()).await.unwrap_or_default();
        *BUSY.write() = None;
        let (mut done, mut baked, mut none, mut notes) = (vec![], 0, 0, vec![]);
        for (id, f) in got {
            let Some(mut f) = f else { none += 1; continue };
            if f.applied { baked += 1; continue }
            f.keep();
            change(&[id], |p| {
                let mut e = p.edit.clone();
                PARTS.iter().filter(|q| f.parts.contains(&q.0)).for_each(|q| e.take_part(&f.edit, q));
                if f.crop.is_some() { e.set_crop(f.crop) }
                p.step("Thiết lập Lightroom", e);
            });
            notes.extend(f.notes.clone());
            done.push(id);
        }
        let mut t = vec![];
        if !done.is_empty() { t.push(format!("Đã áp thiết lập Lightroom cho {} ảnh.", done.len())) }
        if !notes.is_empty() { t.push(format!("Không đọc được: {}.", many(notes.iter()).into_iter().map(|n| n.0).collect::<Vec<_>>().join(", "))) }
        if baked > 0 { t.push(format!("{baked} ảnh được Lightroom xuất ra với màu đã nằm sẵn trong ảnh, nên không áp thêm lần nữa. Muốn dùng màu đó cho ảnh khác, chọn Nhập file preset rồi mở chính file ảnh này.")) }
        if none > 0 { t.push(format!("{none} ảnh không kèm thiết lập Lightroom.")) }
        crew::refresh(done).await;
        *NOTE.write() = t.first().cloned().unwrap_or_default();
        if t.len() > 1 || baked > 0 { say("Thiết lập Lightroom", t) }
    });
}

// ------------------------------------------------------------ cây
/// Bấm chuột phải lên một preset.
fn preset_menu(p: &Preset) {
    use super::menubar::{act, line, open_at};
    let (a, b, c, d) = (p.clone(), p.clone(), p.clone(), p.clone());
    let mut v = vec![act("Áp cho ảnh đang chọn", "", true, move || preset::apply(targets(), &a))];
    if !p.ours {
        v.push(act("Cập nhật bằng thiết lập hiện tại", "", true, move || {
            let Some(e) = current().map(|c| c.edit) else { return };
            let new = Edit { auto_mix: vec![], auto_lum: vec![], ..e }.pack();
            preset::tweak(|v| if let Some(p) = v.iter_mut().find(|p| p.folder == b.folder && p.name == b.name) { p.edit = new.clone() });
            *NOTE.write() = format!("Đã cập nhật preset {}", b.name);
        }));
        v.push(act("Đổi tên, nhóm, mục áp dụng...", "", true, move || { *EDITING.write() = Some((c.folder.clone(), c.name.clone())); *SHEET.write() = Some(Sheet::Preset) }));
        v.push(act("Xoá", "", true, move || preset::tweak(|v| v.retain(|x| x.folder != d.folder || x.name != d.name))));
    }
    v.extend([line(), act("Tạo preset mới...", "Ctrl+Shift+N", true, new), act("Nhập preset Lightroom...", "", true, || choose(false)), act("Get more...", "", true, || *SHEET.write() = Some(Sheet::GetMore))]);
    open_at(v);
}

/// Một nhóm. Của app thì mặc định gập, như bản 1.x; của người dùng thì mở nếu không quá dài.
#[component]
fn Group(title: String, items: Vec<Preset>) -> Element {
    let ours = items.first().is_some_and(|p| p.ours);
    let usual = !ours && items.len() <= 40;
    let key = format!("{}{title}", if usual { "-" } else { "+" });
    let open = SETTINGS.read().closed.contains(&key) != usual;
    let mut sure = use_signal(|| false);
    let (n, folder) = (items.len(), items.first().map(|p| p.folder.clone()).unwrap_or_default());
    rsx! {
        div { class: "leaf",
            button { class: if open { "tree open" } else { "tree" }, "aria-expanded": open, onclick: move |_| tweak(|s| if s.closed.contains(&key) { s.closed.retain(|c| *c != key) } else { s.closed.push(key.clone()) }), "{title}" }
            if !ours && n > 0 {
                button { class: if sure() { "x sure" } else { "x" }, title: "Xoá cả nhóm {title}", "aria-label": "Xoá cả nhóm {title}", onblur: move |_| sure.set(false),
                    onclick: move |_| if sure() { let f = folder.clone(); preset::tweak(|v| v.retain(|p| p.folder != f)); *NOTE.write() = format!("Đã xoá {n} preset") } else { sure.set(true) },
                    if sure() { "Xoá {n} preset?" } else { "×" } }
            }
        }
        if open {
            for p in items {
                { let key = p.key(); rsx! {
                div { key: "{key}", class: "leaf", oncontextmenu: { let p = p.clone(); move |e: Event<MouseData>| { e.prevent_default(); preset_menu(&p) } },
                    button { class: "line", title: "Bấm để áp cho các ảnh đang chọn, rê chuột để xem thử ở Navigator",
                        onclick: { let p = p.clone(); move |_| { peek(None); preset::apply(targets(), &p) } },
                        onmouseenter: { let p = p.clone(); move |_| if let Some(c) = current().filter(|_| !SETTINGS.peek().prefs.no_hover) { peek(Some(p.over(&c.edit))) } },
                        onmouseleave: |_| peek(None),
                        span { "{p.name}" }
                    }
                    if !ours {
                        button { class: "x", title: "Sửa: đổi tên, nhóm, lấy lại thiết lập", "aria-label": "Sửa preset {p.name}", onclick: { let k = (p.folder.clone(), p.name.clone()); move |_| { *EDITING.write() = Some(k.clone()); *SHEET.write() = Some(Sheet::Preset) } }, "✎" }
                        button { class: "x", title: "Xoá preset này", "aria-label": "Xoá preset {p.name}", onclick: { let (f, n) = (p.folder.clone(), p.name.clone()); move |_| preset::tweak(|v| v.retain(|x| x.folder != f || x.name != n)) }, "×" }
                    }
                } } }
            }
        }
    }
}

/// Hồ sơ khớp màu, bấm là khớp các ảnh đang chọn.
#[component]
fn Samples() -> Element {
    const KEY: &str = "+Theo ảnh mẫu";
    let open = SETTINGS.read().closed.iter().any(|c| c == KEY);
    rsx! {
        button { class: if open { "tree open" } else { "tree" }, "aria-expanded": open, title: "Khớp màu theo bộ ảnh mẫu, tính riêng cho từng ảnh. Xem ở Color Mixer", onclick: move |_| tweak(|s| if open { s.closed.retain(|c| c != KEY) } else { s.closed.push(KEY.into()) }), "Có sẵn · Theo ảnh mẫu" }
        if open {
            for (k, n) in tones::LIST.read().clone() {
                button { key: "{k}", class: "line leafline", title: "Tự đặt Temp, Tint, Color Mixer cho từng ảnh đang chọn", onclick: move |_| { tweak(|s| s.tone.key = k.clone()); tones::fit(targets(), &k) }, span { "{n}" } }
            }
        }
    }
}

#[component]
pub fn Tree() -> Element {
    let mine = MINE.read();
    let mut groups: Vec<(String, Vec<Preset>)> = vec![];
    for p in preset::builtin().iter().chain(mine.iter()) {
        let t = if p.ours { format!("Có sẵn · {}", p.folder) } else if p.folder.is_empty() { MY.into() } else { p.folder.clone() };
        if groups.last().is_none_or(|g| g.0 != t) { groups.push((t, vec![])) }
        groups.last_mut().unwrap().1.push(p.clone());
    }
    let at = groups.iter().position(|g| !g.1[0].ours).unwrap_or(groups.len());
    if !mine.iter().any(|p| p.folder.is_empty()) { groups.insert(at, (MY.into(), vec![])) }
    rsx! {
        for (t, items) in groups.drain(..at) { Group { key: "{t}", title: t, items } }
        Samples {}
        for (t, items) in groups { Group { key: "{t}", title: t, items } }
        button { class: "tree more", title: "Tải thêm bộ preset miễn phí", onclick: |_| *SHEET.write() = Some(Sheet::GetMore), "＋  Get more..." }
    }
}

/// Nút Nhập ở đầu mục Presets.
#[component]
pub fn Bring() -> Element {
    rsx! {
        select { class: "tiny", id: "bring", title: "Nhập preset Lightroom, đọc thiết lập Lightroom kèm ảnh", "aria-label": "Nhập preset",
            onchange: |e| { match e.value().as_str() { "file" => choose(false), "folder" => choose(true), "photo" => from_photos(), "more" => *SHEET.write() = Some(Sheet::GetMore), _ => {} } js("$('#bring').value = ''; $('#bring').blur()".into()) },
            option { value: "", selected: true, "Nhập" }
            option { value: "file", "File preset (.xmp, .lrtemplate, .zip, .dng)..." }
            option { value: "folder", "Cả thư mục preset..." }
            option { value: "photo", "Áp thiết lập Lightroom có sẵn trong ảnh đang chọn" }
            option { value: "more", "Get more: tải bộ preset miễn phí..." }
        }
    }
}

// ------------------------------------------------------------ tạo, sửa
/// Ctrl+Shift+N, nút +.
pub fn new() {
    if current().is_none() { return }
    *EDITING.write() = None;
    *SHEET.write() = Some(Sheet::Preset);
}

#[component]
pub fn PresetBox() -> Element {
    let old = use_hook(|| EDITING.peek().clone().and_then(|(f, n)| MINE.peek().iter().find(|p| p.folder == f && p.name == n).cloned()));
    let mut name = use_signal(|| old.as_ref().map_or_else(|| "Preset mới".into(), |p| p.name.clone()));
    let mut folder = use_signal(|| old.as_ref().map(|p| p.folder.clone()).unwrap_or_default());
    let mut again = use_signal(|| false);
    let skip = use_signal(|| match &old { Some(p) if !p.parts.is_empty() => PARTS.iter().map(|q| q.0.to_string()).filter(|q| !p.parts.contains(q)).collect(), _ => preset::usual_skip() });
    let folders: Vec<String> = { let mut v: Vec<String> = MINE.read().iter().map(|p| p.folder.clone()).filter(|f| !f.is_empty()).collect(); v.dedup(); v };
    let was = old.clone();
    let done = move |_| {
        let n = name.peek().trim().to_string();
        if n.is_empty() { return }
        let edit = match (&was, *again.peek()) {
            (Some(p), false) => p.edit.clone(),
            _ => { let Some(c) = current() else { return }; Edit { auto_mix: vec![], auto_lum: vec![], ..c.edit }.pack() }
        };
        let new = Preset { name: n.clone(), folder: folder.peek().trim().to_string(), edit, parts: PARTS.iter().map(|p| p.0.to_string()).filter(|p| p != "crop" && !skip.peek().contains(p)).collect(), pack: was.as_ref().map(|p| p.pack.clone()).unwrap_or_default(), ours: false };
        let was = was.clone();
        preset::tweak(|v| {
            v.retain(|p| !(p.folder == new.folder && p.name == new.name) && was.as_ref().is_none_or(|w| p != w));
            v.push(new);
        });
        *NOTE.write() = format!("Đã lưu preset {n}");
        if FOR_NEW.write().take().is_some() {
            if let Some(p) = MINE.peek().iter().find(|p| p.name == n) { let k = p.key(); crate::settings::tweak(|s| s.live_then = k) }
            *NOTE.write() = format!("Ảnh mới nhập sẽ tự áp preset {n}");
        }
        *SHEET.write() = None;
    };
    rsx! {
        Frame { title: if old.is_some() { "Sửa preset" } else { "Tạo preset mới" }, class: "parts",
            div { class: "two",
                Field { name: "Tên preset", input { r#type: "text", value: "{name}", "aria-label": "Tên preset", onmounted: |e| async move { let _ = e.set_focus(true).await; js("document.activeElement?.select?.()".into()); }, oninput: move |e| name.set(e.value()) } }
                Field { name: "Nhóm", input { r#type: "text", list: "groups", value: "{folder}", placeholder: MY, "aria-label": "Nhóm", oninput: move |e| folder.set(e.value()) } datalist { id: "groups", for f in folders { option { key: "{f}", value: "{f}" } } } }
            }
            if old.is_some() { Check { on: again(), text: "Lấy thiết lập của ảnh đang xem thay cho thiết lập cũ", set: move |v| again.set(v) } }
            p { class: "hint", "Tick những mục preset này ghi lên ảnh. Mục không tick thì áp preset xong vẫn giữ nguyên." }
            Parts { skip }
            footer { class: "copyfoot",
                button { onclick: move |_| { let mut skip = skip; skip.set(vec![]) }, "Check All" }
                button { onclick: move |_| { let mut skip = skip; skip.set(PARTS.iter().map(|p| p.0.to_string()).filter(|p| !subset("default").contains(&p.as_str())).collect()) }, "Mặc định" }
                button { class: "main", disabled: name.read().trim().is_empty(), onclick: done, if old.is_some() { "Lưu" } else { "Create" } }
                button { onclick: |_| *SHEET.write() = None, "Cancel" }
            }
        }
    }
}

#[component]
pub fn ReportBox() -> Element {
    let (title, lines) = REPORT.read().clone();
    rsx! {
        Frame { title, class: "wide",
            div { class: "report", for (i, l) in lines.iter().enumerate() { p { key: "{i}", "{l}" } } }
            footer { button { class: "main", onclick: |_| *SHEET.write() = None, "Đóng" } }
        }
    }
}

// ------------------------------------------------------------ Get more
/// Một bộ preset miễn phí. App chỉ chứa địa chỉ, không chứa file: có url thì tải thẳng từ trang tác giả, không thì người dùng tự tải rồi chọn file.
#[derive(Clone, PartialEq, serde::Deserialize)]
struct Pack {
    id: String,
    title: String,
    author: String,
    count: usize,
    personal: bool,
    tag: String,
    license: String,
    desc: String,
    page: String,
    url: String,
}

fn packs() -> Vec<Pack> {
    serde_json::from_str(include_str!("../../assets/get_more.json")).expect("danh sách bộ preset")
}

const LIMIT: u64 = 400 << 20;
/// Tiến độ tải từng bộ: (đã tải, tổng).
static LOAD: [(AtomicU64, AtomicU64); 8] = [const { (AtomicU64::new(0), AtomicU64::new(0)) }; 8];
static HALT: AtomicBool = AtomicBool::new(false);

fn fetch(url: &str, at: usize) -> Result<Vec<u8>, String> {
    use ureq::tls::{RootCerts, TlsConfig, TlsProvider};
    let agent: ureq::Agent = ureq::Agent::config_builder().timeout_connect(Some(Duration::from_secs(30))).timeout_recv_response(Some(Duration::from_secs(60))).https_only(true).user_agent("CES-Studio")
        .tls_config(TlsConfig::builder().provider(TlsProvider::NativeTls).root_certs(RootCerts::PlatformVerifier).build()).build().into();
    let mut r = agent.get(url).call().map_err(|e| match e { ureq::Error::StatusCode(404) => "file không còn ở địa chỉ này".into(), ureq::Error::StatusCode(403) => "trang từ chối tải tự động".into(), ureq::Error::StatusCode(c) => format!("trang báo lỗi {c}"), _ => "không kết nối được, kiểm tra mạng".into() })?;
    let total = r.headers().get("content-length").and_then(|v| v.to_str().ok()?.parse::<u64>().ok()).unwrap_or(0);
    if total > LIMIT { return Err("file quá lớn".into()) }
    LOAD[at].1.store(total, Relaxed);
    let (mut from, mut out, mut part) = (r.body_mut().with_config().limit(LIMIT).reader(), vec![], vec![0u8; 1 << 16]);
    loop {
        if HALT.load(Relaxed) { return Err(String::new()) }
        match from.read(&mut part) { Ok(0) => break, Ok(n) => out.extend(&part[..n]), Err(_) => return Err("đứt giữa chừng".into()) }
        LOAD[at].0.store(out.len() as u64, Relaxed);
    }
    if total > 0 && (out.len() as u64) < total { return Err("đứt giữa chừng".into()) }
    Ok(out)
}

#[derive(Clone, PartialEq)]
enum State {
    Wait,
    Loading,
    Ask(String), // người dùng tự tải; lý do
    Done(usize),
}

/// Cài các file của một bộ. -> số preset
async fn install(p: Pack, files: Vec<PathBuf>) -> Result<usize, String> {
    let mut found = crew::run(move || lrc::scan(&files).0).await.unwrap_or_default();
    if found.is_empty() { return Err("File này không có preset Lightroom nào đọc được.".into()) }
    store(&mut found, Some(&p));
    let n = MINE.peek().iter().filter(|x| x.pack == p.id).count();
    *NOTE.write() = format!("Get more: đã cài {}, {n} preset", p.title);
    Ok(n)
}

const PLEDGE: &str = "Tôi cam kết chỉ dùng các preset này cho mục đích cá nhân, phi thương mại; không bán, không chia sẻ lại file preset.";

#[component]
pub fn GetMore() -> Element {
    let all = use_hook(packs);
    let mut page = use_signal(|| 0u8); // 0 chọn bộ, 1 cam kết, 2 tải và cài
    let mut picked = use_signal(Vec::<usize>::new);
    let mut agree = use_signal(|| false);
    let mut states = use_signal(|| vec![State::Wait; packs().len()]);
    let mut tick = use_signal(|| 0u32);
    use_hook(|| HALT.store(false, Relaxed));
    use_drop(|| HALT.store(true, Relaxed));
    use_future(move || async move { loop { crate::both::pause(200).await; if states.peek().iter().any(|s| *s == State::Loading) { tick += 1 } } });
    let have = |id: &str| MINE.read().iter().filter(|p| p.pack == id).count();
    let personal: Vec<Pack> = picked.read().iter().map(|i| all[*i].clone()).filter(|p| p.personal).collect();
    let list = all.clone();
    let mut start = move || {
        page.set(2);
        for i in picked.peek().clone() {
            let p = list[i].clone();
            if p.url.is_empty() { states.write()[i] = State::Ask("Trang này không cho app tải thẳng. Bấm 1 để tải bản miễn phí ở trang tác giả, rồi bấm 2 và chọn file vừa tải.".into()); continue }
            states.write()[i] = State::Loading;
            spawn(async move {
                let (url, tmp) = (p.url.clone(), std::env::temp_dir().join(format!("ces_preset_{}_{}.zip", std::process::id(), p.id)));
                let to = tmp.clone();
                let got = crew::run(move || fetch(&url, i).and_then(|d| std::fs::write(&to, d).map_err(|e| e.to_string()))).await.unwrap_or_else(|| Err("hỏng giữa chừng".into()));
                let got = match got { Ok(()) => install(p, vec![tmp.clone()]).await, Err(e) => Err(format!("Không tải được: {e}. Bạn có thể tải ở trang tác giả rồi chọn file vừa tải.")) };
                let _ = std::fs::remove_file(tmp);
                states.write()[i] = got.map_or_else(State::Ask, State::Done);
            });
        }
    };
    let busy = states.read().iter().any(|s| *s == State::Loading);
    let _ = tick.read();
    let (head, sub) = [("Chọn bộ preset", "Tích các bộ muốn cài. File được tải từ trang của tác giả."), ("Cam kết sử dụng", "Các bộ sau miễn phí với điều kiện chỉ dùng cá nhân, phi thương mại."), ("Tải và cài", "Cài xong, preset nằm trong mục Presets, mỗi bộ một nhóm.")][page() as usize];
    rsx! {
        Frame { title: "Get more: {head}", class: "wide more",
            p { class: "hint", "{sub}" }
            if page() == 0 {
                for (i, p) in all.iter().enumerate() {
                    { let n = have(&p.id); let id = p.id.clone(); let site = p.page.clone(); rsx! {
                    div { key: "{p.id}", class: "pack",
                        label { input { r#type: "checkbox", disabled: n > 0, checked: picked.read().contains(&i), onchange: move |e| { let mut v = picked.write(); v.retain(|k| *k != i); if e.checked() { v.push(i); v.sort_unstable() } } }
                            div { b { "{p.title}" } em { class: if p.personal { "own" }, "{p.tag}" } p { "{p.desc}" } small { "{p.count} preset, {p.author}. {p.license}" } } }
                        div { class: "acts2", button { class: "text", onclick: move |_| host::browse(&site), "Trang tác giả" }
                            if n > 0 { button { onclick: move |_| preset::tweak(|v| v.retain(|x| x.pack != id)), "Gỡ ({n} preset)" } } }
                    } } }
                }
            } else if page() == 1 {
                for p in personal.iter() { { let site = p.page.clone(); rsx! { p { key: "{p.id}", b { "{p.title}" } ", {p.author}. {p.license}. " button { class: "text", onclick: move |_| host::browse(&site), "Xem điều khoản trên trang tác giả" } } } } }
                ul {
                    li { "Bạn được dùng preset để chỉnh ảnh của mình, không dùng cho việc có thu tiền (chụp thuê, bán ảnh, quảng cáo)." }
                    li { "Không bán, không đăng lại, không gửi file preset cho người khác. Ai cần thì tự tải ở trang tác giả." }
                    li { "File được tải thẳng từ trang tác giả về máy bạn. Muốn dùng cho việc thương mại, hãy mua giấy phép của tác giả." }
                }
                label { class: "tick pledge", input { r#type: "checkbox", checked: agree(), onchange: move |e| agree.set(e.checked()) } "{PLEDGE}" }
            } else {
                for i in picked.read().iter().copied() {
                    { let p = all[i].clone(); let (site, q) = (p.page.clone(), p.clone()); let s = states.read()[i].clone(); let (a, b) = (LOAD[i].0.load(Relaxed), LOAD[i].1.load(Relaxed)); rsx! {
                    div { key: "{p.id}", class: "pack col",
                        b { "{p.title}" }
                        match s {
                            State::Wait => rsx! { p { "Đang chờ…" } },
                            State::Loading => rsx! { p { role: "status", if b > 0 { "Đang tải {a as f64 / 1e6:.1} / {b as f64 / 1e6:.1} MB" } else { "Đang tải {a as f64 / 1e6:.1} MB" } } progress { max: "{b.max(1)}", value: "{a.min(b.max(1))}" } },
                            State::Done(n) => rsx! { p { class: "good", role: "status", "✓ Đã cài {n} preset vào mục Presets" } },
                            State::Ask(why) => rsx! { p { role: "alert", "{why}" } div { class: "acts2",
                                button { onclick: move |_| host::browse(&site), "1. Mở trang tải" }
                                button { onclick: move |_| { let p = q.clone(); spawn(async move {
                                    let Some(f) = rfd::AsyncFileDialog::new().set_title(format!("Chọn file của bộ {}", p.title)).add_filter("Preset Lightroom", &["zip", "xmp", "lrtemplate", "dng"]).pick_files().await else { return };
                                    let r = install(p, f.iter().map(|f| f.path().into()).collect()).await;
                                    states.write()[i] = r.map_or_else(State::Ask, State::Done);
                                }); }, "2. Chọn file đã tải..." } } },
                        }
                    } } }
                }
            }
            footer {
                if page() == 1 { button { onclick: move |_| page.set(0), "Quay lại" } }
                if page() < 2 || busy { button { onclick: |_| *SHEET.write() = None, "Huỷ" } }
                button { class: "main", disabled: match page() { 0 => picked.read().is_empty(), 1 => !agree(), _ => busy },
                    onclick: move |_| match page() {
                        0 if picked.peek().iter().any(|i| packs()[*i].personal) => page.set(1),
                        0 => start(),
                        1 => { let day = crate::folder::stamp(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs())); let ids: Vec<String> = personal.iter().map(|p| p.id.clone()).collect(); tweak(|s| ids.into_iter().for_each(|i| { s.pledged.insert(i, day.clone()); })); start() }
                        _ => *SHEET.write() = None,
                    },
                    {["Tiếp", "Đồng ý và cài", "Xong"][if page() == 0 && personal.is_empty() { 0 } else { page() as usize }]} }
            }
        }
    }
}
