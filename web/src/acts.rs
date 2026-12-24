//! Các lệnh của app và phím tắt (cùng phím với bản 1.x).
use crate::{crew, load, model::*};
use ces_core::photo::{auto_tone, Edit};
use dioxus::{core::spawn_forever, prelude::*};
use wasm_bindgen::{prelude::*, JsCast};
use wasm_bindgen_futures::JsFuture;
use web_sys::{Blob, HtmlInputElement};

fn doc() -> web_sys::Document {
    web_sys::window().unwrap().document().unwrap()
}

// ------------------------------------------------------------ mở ảnh
pub fn open(id: &str) {
    if let Some(e) = doc().get_element_by_id(id) {
        e.unchecked_into::<HtmlInputElement>().click();
    }
}

fn take(list: Option<web_sys::FileList>) {
    let Some(list) = list else { return };
    let files: Vec<(String, Blob)> = (0..list.length()).filter_map(|i| list.get(i)).map(|f| (f.name(), f.unchecked_into())).collect();
    spawn_forever(load::add(files));
}

pub fn chosen(id: &str) {
    if let Some(e) = doc().get_element_by_id(id) {
        let e: HtmlInputElement = e.unchecked_into();
        take(e.files());
        e.set_value("");
    }
}

pub fn dropped(e: &Event<DragData>) {
    use dioxus::web::WebEventExt;
    let d: web_sys::DragEvent = e.data().as_web_event();
    take(d.data_transfer().and_then(|t| t.files()));
}

/// Năm ảnh hoạt động đi kèm trang, để thử khi chưa có ảnh trong tay.
pub fn sample() {
    spawn_forever(async {
        let mut files = vec![];
        for n in ["1_cup.jpg", "2_bong.jpg", "3_lau_san.jpg", "4_tap_the.jpg", "5_may_quay.jpg"] {
            let got = async {
                let r: web_sys::Response = JsFuture::from(web_sys::window().unwrap().fetch_with_str(&own(&format!("mau/{n}")))).await?.dyn_into()?;
                JsFuture::from(r.blob()?).await?.dyn_into::<Blob>()
            };
            if let Ok(b) = got.await {
                files.push((n.to_string(), b));
            }
        }
        load::add(files).await;
    });
}

// ------------------------------------------------------------ đánh dấu
pub fn flag(f: Flag) {
    let ids = targets();
    let all = PHOTOS.read().iter().filter(|p| ids.contains(&p.id)).all(|p| if f == Flag::Reject { p.out() } else { p.flag == f });
    change(&ids, |p| {
        p.flag = if all { Flag::None } else { f };
        if all && f == Flag::Reject {
            (p.auto, p.spare) = (None, true); // lấy lại ảnh mà lọc tự động đã loại
        }
    });
    onward(&ids);
}

pub fn stars(n: u8) {
    let ids = targets();
    change(&ids, |p| p.stars = n);
    onward(&ids);
}

pub fn label(n: u8) {
    change(&targets(), |p| p.label = if p.label == n { 0 } else { n });
}

/// Đang xem từng ảnh thì đánh dấu xong sang ảnh kế.
fn onward(ids: &[u32]) {
    if *PAGE.read() == Page::Loupe && ids.len() == 1 {
        walk(1);
    }
}

pub fn pick_all() {
    *PICKED.write() = shown().into_iter().collect();
}

// ------------------------------------------------------------ chỉnh ảnh
/// Ghi thiết lập cho các ảnh rồi dựng lại ảnh nhỏ.
pub fn apply(ids: Vec<u32>, name: &str, f: impl Fn(&Edit) -> Edit) {
    if ids.is_empty() {
        return;
    }
    change(&ids, |p| {
        let e = f(&p.edit);
        p.step(name, e);
    });
    *NOTE.write() = format!("{name}: {} ảnh", ids.len());
    spawn_forever(load::refresh(ids));
}

/// AI Auto Tone: nhận cảnh, đo sáng theo da, riêng từng ảnh.
pub fn tone() {
    auto(1, "tone", "AI Auto Tone");
}

/// Auto màu: cân các màu ở Color Mixer, riêng từng ảnh.
pub fn colour() {
    auto(2, "", "Auto màu");
}

/// FULL AUTO: AI Auto Tone, Auto màu và trắng da nhẹ (mức 30, kiểu Tự nhiên), riêng từng ảnh.
pub fn full() {
    auto(3, "tone skin", "FULL AUTO");
}

/// Tìm vùng da cho các ảnh có trắng da mà chưa có vùng da (vừa kéo thanh Trắng da, vừa dán thiết lập, hoặc mở lại ảnh cũ).
pub fn find_skin() {
    let ids: Vec<u32> = PHOTOS.peek().iter().filter(|p| p.lacks_skin()).map(|p| p.id).collect();
    if ids.is_empty() || BUSY.peek().is_some() {
        return;
    }
    spawn_forever(async move {
        let note = match crew::ready("skin").await {
            Ok(n) => {
                crew::each(n, &ids, "AI đang tìm vùng da", || true, |id| async move {
                    let Some(p) = photo(id) else { return };
                    let got = crew::skin(&p).await;
                    change(&[id], |p| (p.skin, p.no_skin) = (got.clone(), got.is_none()));
                    load::refresh(vec![id]).await;
                })
                .await;
                String::new()
            }
            Err(why) => {
                change(&ids, |p| p.no_skin = true);
                why
            }
        };
        *BUSY.write() = None;
        *NOTE.write() = note;
    });
}

fn auto(how: u8, kit: &'static str, name: &'static str) {
    let ids = targets();
    if ids.is_empty() || BUSY.peek().is_some() {
        return;
    }
    spawn_forever(async move {
        let note = match crew::ready(kit).await {
            Ok(n) => {
                let done = crew::each(n, &ids, name, || true, |id| async move {
                    let Some(p) = photo(id) else { return };
                    let got = if how == 3 { crew::full(&p).await.map(|(e, s)| (e, Some(s))) } else { crew::tune(&p.file, p.turn, &p.edit, how).await.map(|e| (e, p.skin.clone())) };
                    if let Some((e, skin)) = got {
                        change(&[id], |p| {
                            p.skin = skin.clone();
                            p.step(name, e.clone());
                        });
                        load::refresh(vec![id]).await;
                    }
                })
                .await;
                format!("{name}: {done} ảnh")
            }
            // máy không chạy được luồng phụ: Auto Tone theo biểu đồ sáng, không cần AI
            Err(_) if how == 1 => {
                for id in &ids {
                    let Some(p) = photo(*id) else { continue };
                    let Some(small) = p.small.clone() else { continue };
                    if let Ok(x) = load::pixels(&small, 240, 0).await {
                        let e = auto_tone(&x.rgb, x.w, x.h, &p.edit);
                        change(&[*id], |p| p.step("Auto Tone", e.clone()));
                        load::refresh(vec![*id]).await;
                    }
                }
                format!("Auto Tone (không dùng AI): {} ảnh", ids.len())
            }
            Err(why) => why,
        };
        *BUSY.write() = None;
        *NOTE.write() = note;
    });
}

pub fn reset() {
    apply(targets(), "Xoá chỉnh sửa", |_| Edit::default());
}

pub fn copy() {
    if let Some(p) = current() {
        *CLIP.write() = Some(p.edit);
        *NOTE.write() = format!("Đã chép thiết lập của {}", p.name);
    }
}

pub fn paste() {
    let Some(e) = CLIP.read().clone() else { return };
    apply(targets(), "Dán thiết lập", move |_| e.clone());
}

/// Lùi (-1) hoặc tới (+1) một bước trong History của ảnh đang xem.
pub fn undo(d: isize) {
    let Some(id) = *NOW.read() else { return };
    change(&[id], |p| {
        let to = p.at as isize + d;
        if to >= 0 && (to as usize) < p.past.len() {
            p.at = to as usize;
            p.edit = p.past[p.at].1.clone();
        }
    });
    spawn_forever(load::refresh(vec![id]));
}

pub fn go_develop() {
    if NOW.read().is_none() {
        walk(0);
    }
    *PAGE.write() = Page::Develop;
}

// ------------------------------------------------------------ xuất
#[wasm_bindgen(inline_js = r#"
export async function save_file(name, blob) {
  const d = await globalThis.claude?.use?.("downloads");
  if (d) { await d.save({ filename: name, data: blob }); return; }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
"#)]
extern "C" {
    #[wasm_bindgen(catch)]
    async fn save_file(name: &str, blob: &Blob) -> Result<(), JsValue>;
}

#[wasm_bindgen(module = "/src/own.js")]
extern "C" {
    /// Địa chỉ một file đi kèm trang.
    pub fn own(name: &str) -> String;
}

/// Xuất các ảnh đang chọn thành JPG. Chỉ chạy khi người dùng bấm nút hoặc phím.
pub fn export(side: u32) {
    let ids = targets();
    spawn_forever(async move {
        let (n, mut done) = (ids.len(), 0);
        for (i, id) in ids.iter().enumerate() {
            *BUSY.write() = Some(("Đang xuất".into(), i, n));
            load::pause(10).await.ok();
            let Some(p) = photo(*id) else { continue };
            let Ok(b) = load::develop(&p.file, side, p.turn, &p.edit, p.skin.as_ref(), 0.92).await else { continue };
            let stem = p.name.rsplit_once('.').map_or(p.name.as_str(), |t| t.0);
            done += save_file(&format!("{stem}_CES.jpg"), &b).await.is_ok() as usize;
        }
        *BUSY.write() = None;
        *NOTE.write() = format!("Đã xuất {done} / {n} ảnh");
    });
}

// ------------------------------------------------------------ phím tắt
pub fn listen() {
    let rt = dioxus::core::Runtime::current();
    let scope = dioxus::core::current_scope_id();
    let f = Closure::<dyn FnMut(web_sys::KeyboardEvent)>::new(move |e: web_sys::KeyboardEvent| {
        let typing = e.target().and_then(|t| t.dyn_into::<HtmlInputElement>().ok()).is_some_and(|i| i.type_() == "search" || i.type_() == "number" || i.type_() == "text");
        if typing || PHOTOS.peek().is_empty() {
            return;
        }
        rt.in_scope(scope, || {
            if key(&e) {
                e.prevent_default();
            }
        });
    });
    doc().add_event_listener_with_callback("keydown", f.as_ref().unchecked_ref()).unwrap();
    f.forget();
}

/// -> phím này có việc hay không.
fn key(e: &web_sys::KeyboardEvent) -> bool {
    let (k, ctrl, page) = (e.key(), e.ctrl_key() || e.meta_key(), *PAGE.peek());
    let k = if k.len() == 1 { k.to_lowercase() } else { k };
    match (ctrl, k.as_str()) {
        (true, "a") => pick_all(),
        (true, "z") => undo(if e.shift_key() { 1 } else { -1 }),
        (true, "c") if e.shift_key() => copy(),
        (true, "v") if e.shift_key() => paste(),
        (true, "r") if e.shift_key() => reset(),
        (true, "u") if e.shift_key() => full(),
        (true, "u") => tone(),
        (true, _) => return false,
        (_, "ArrowRight") => walk(1),
        (_, "ArrowLeft") => walk(-1),
        (_, "ArrowDown") if page == Page::Cull => walk(crate::cull::columns() as isize),
        (_, "ArrowUp") if page == Page::Cull => walk(-(crate::cull::columns() as isize)),
        (_, "t") => flag(Flag::Tag),
        (_, "x") => flag(Flag::Reject),
        (_, "0" | "1" | "2" | "3" | "4" | "5") => stars(k.parse().unwrap()),
        (_, "6" | "7" | "8" | "9") => label(k.parse::<u8>().unwrap() - 5),
        (_, "g") => *PAGE.write() = Page::Cull,
        (_, "d") => go_develop(),
        (_, " " | "Enter") => {
            let next = if page == Page::Cull { Page::Loupe } else { Page::Cull };
            *PAGE.write() = next;
        }
        (_, "Escape") if page != Page::Cull => *PAGE.write() = Page::Cull,
        (_, "\\") => {
            let now = *BEFORE.peek();
            *BEFORE.write() = !now;
        }
        _ => return false,
    }
    true
}
