//! Đọc ảnh trong trình duyệt. File nằm nguyên trên máy người dùng: không có dòng nào ở đây gửi gì ra mạng.
use crate::model::*;
use ces_core::{photo::Edit, white::{self, Area}};
use dioxus::prelude::*;
use std::cell::Cell;
use std::io::Cursor;
use wasm_bindgen::{prelude::*, Clamped, JsCast};
use wasm_bindgen_futures::JsFuture;
use web_sys::{Blob, BlobPropertyBag, ImageBitmap, ImageData, ImageEncodeOptions, OffscreenCanvas, OffscreenCanvasRenderingContext2d as Ctx, Url};

pub const THUMB: u32 = 480; // cạnh dài của ảnh nhỏ
const RAWS: [&str; 14] = ["arw", "cr2", "cr3", "nef", "nrw", "raf", "dng", "orf", "rw2", "pef", "srw", "3fr", "iiq", "sr2"];

pub type Res<T> = Result<T, JsValue>;

/// Ảnh điểm: rộng, cao, RGB 0..1.
#[derive(Clone)]
pub struct Pixels {
    pub w: usize,
    pub h: usize,
    pub rgb: Vec<f32>,
}

pub async fn bitmap(b: &Blob) -> Res<ImageBitmap> {
    let p = web_sys::window().unwrap().create_image_bitmap_with_blob(b)?;
    JsFuture::from(p).await?.dyn_into()
}

fn sheet(w: u32, h: u32) -> Res<(OffscreenCanvas, Ctx)> {
    let c = OffscreenCanvas::new(w, h)?;
    let x = c.get_context("2d")?.unwrap().dyn_into::<Ctx>()?;
    Ok((c, x))
}

/// Vẽ ảnh vào khung có cạnh dài `side` (không phóng to), xoay theo mã EXIF.
fn draw(b: &ImageBitmap, side: u32, turn: u16) -> Res<(OffscreenCanvas, Ctx)> {
    let k = (side as f64 / b.width().max(b.height()) as f64).min(1.0);
    let (w, h) = ((b.width() as f64 * k).round().max(1.0), (b.height() as f64 * k).round().max(1.0));
    let (cw, ch) = if turn >= 5 { (h, w) } else { (w, h) };
    let (c, x) = sheet(cw as u32, ch as u32)?;
    match turn {
        3 => x.transform(-1.0, 0.0, 0.0, -1.0, w, h)?,
        6 => x.transform(0.0, 1.0, -1.0, 0.0, h, 0.0)?,
        8 => x.transform(0.0, -1.0, 1.0, 0.0, 0.0, w)?,
        _ => {}
    }
    x.draw_image_with_image_bitmap_and_dw_and_dh(b, 0.0, 0.0, w, h)?;
    Ok((c, x))
}

async fn jpeg(c: &OffscreenCanvas, quality: f64) -> Res<Blob> {
    let o = ImageEncodeOptions::new();
    o.set_type("image/jpeg");
    o.set_quality(quality);
    JsFuture::from(c.convert_to_blob_with_options(&o)?).await?.dyn_into()
}

/// Ảnh điểm của một ảnh, cạnh dài tối đa `side`.
pub async fn pixels(b: &Blob, side: u32, turn: u16) -> Res<Pixels> {
    let m = bitmap(b).await?;
    let (c, x) = draw(&m, side, turn)?;
    m.close();
    let (w, h) = (c.width(), c.height());
    let d = x.get_image_data(0.0, 0.0, w as f64, h as f64)?.data();
    let rgb = d.0.chunks_exact(4).flat_map(|p| [p[0], p[1], p[2]]).map(|v| v as f32 / 255.0).collect();
    Ok(Pixels { w: w as usize, h: h as usize, rgb })
}

pub fn bytes(p: &Pixels, rgb: &[f32]) -> Res<ImageData> {
    let mut d = vec![255u8; p.w * p.h * 4];
    for (o, s) in d.chunks_exact_mut(4).zip(rgb.chunks_exact(3)) {
        for k in 0..3 {
            o[k] = (s[k].clamp(0.0, 1.0) * 255.0 + 0.5) as u8;
        }
    }
    ImageData::new_with_u8_clamped_array_and_sh(Clamped(&d), p.w as u32, p.h as u32)
}

/// Đọc lại vùng da từ ảnh PNG mà luồng phụ gửi về.
pub async fn area(b: &Blob) -> Res<Area> {
    let m = bitmap(b).await?;
    let (w, h) = (m.width(), m.height());
    let (_, x) = sheet(w, h)?;
    x.draw_image_with_image_bitmap(&m, 0.0, 0.0)?;
    m.close();
    let d = x.get_image_data(0.0, 0.0, w as f64, h as f64)?.data();
    Ok(Area { w: w as usize, h: h as usize, skin: d.0.iter().step_by(4).copied().collect(), lips: d.0.iter().skip(1).step_by(4).copied().collect() })
}

/// Dựng bản đã chỉnh thành file JPG. skin: vùng da nếu đã tìm.
pub async fn develop(b: &Blob, side: u32, turn: u16, e: &Edit, skin: Option<&Blob>, quality: f64) -> Res<Blob> {
    let p = pixels(b, side, turn).await?;
    let (c, x) = sheet(p.w as u32, p.h as u32)?;
    let cover = match skin {
        Some(s) if e.skin.amt > 0.0 => Some(area(s).await?.at(p.w, p.h)),
        _ => None,
    };
    x.put_image_data(&bytes(&p, &white::develop(&p.rgb, p.w, p.h, e, cover.as_ref()))?, 0.0, 0.0)?;
    jpeg(&c, quality).await
}

/// Dựng lại ảnh nhỏ trên lưới của các ảnh vừa đổi thiết lập.
pub async fn refresh(ids: Vec<u32>) {
    for id in ids {
        let Some(p) = photo(id) else { continue };
        let (Some(small), false) = (p.small, p.edit.is_plain()) else {
            change(&[id], |p| p.edited = None);
            continue;
        };
        if let Ok(b) = develop(&small, THUMB, 0, &p.edit, p.skin.as_ref(), 0.82).await {
            let u = Url::create_object_url_with_blob(&b).ok();
            change(&[id], |q| {
                if let Some(old) = q.edited.take() {
                    let _ = Url::revoke_object_url(&old);
                }
                q.edited = u.clone();
            });
        }
    }
}

pub fn pause(ms: i32) -> JsFuture {
    JsFuture::from(js_sys::Promise::new(&mut |ok, _| {
        let _ = web_sys::window().unwrap().set_timeout_with_callback_and_timeout_and_arguments_0(&ok, ms);
    }))
}

async fn slice(b: &Blob, from: f64, to: f64) -> Res<Vec<u8>> {
    let part = b.slice_with_f64_and_f64(from, to)?;
    Ok(js_sys::Uint8Array::new(&JsFuture::from(part.array_buffer()).await?).to_vec())
}

/// JPG lớn nhất nhúng trong file RAW: (vị trí, rộng, cao).
fn embedded(d: &[u8]) -> Option<(usize, u32, u32)> {
    let be = |i: usize| d.get(i..i + 2).map(|b| u16::from_be_bytes([b[0], b[1]]) as usize);
    let size = |start: usize| -> Option<(u32, u32)> {
        let mut i = start + 2;
        loop {
            let (m, n) = (be(i)?, be(i + 2)?);
            if m >> 8 != 0xFF || n < 2 {
                return None;
            }
            if matches!(m, 0xFFC0..=0xFFC2) {
                return Some((be(i + 7)? as u32, be(i + 5)? as u32));
            }
            if m == 0xFFDA {
                return None;
            }
            i += 2 + n;
        }
    };
    (0..d.len().saturating_sub(4)).filter(|&i| d[i] == 0xFF && d[i + 1] == 0xD8 && d[i + 2] == 0xFF).filter_map(|i| size(i).map(|(w, h)| (i, w, h))).max_by_key(|t| t.1 * t.2)
}

/// Thông số chụp và mã xoay.
fn shot(d: &[u8]) -> (Info, u16, f64) {
    use exif::{In, Tag, Value};
    let Ok(x) = exif::Reader::new().continue_on_error(true).read_from_container(&mut Cursor::new(d)).or_else(|e| e.distill_partial_result(|_| {})) else {
        return Default::default();
    };
    let text = |t: Tag| x.get_field(t, In::PRIMARY).map(|f| f.display_value().to_string().trim_matches('"').trim().to_string()).unwrap_or_default();
    let turn = match x.get_field(Tag::Orientation, In::PRIMARY).map(|f| &f.value) {
        Some(Value::Short(v)) => v.first().copied().unwrap_or(1),
        _ => 1,
    };
    let unit = |s: String, a: &str, b: &str| if s.is_empty() { s } else { format!("{a}{s}{b}") };
    let clean = |s: String| s.split('"').next().unwrap_or("").trim().to_string();
    let i = Info {
        taken: text(Tag::DateTimeOriginal),
        camera: clean(text(Tag::Model)),
        lens: clean(text(Tag::LensModel)),
        shutter: unit(text(Tag::ExposureTime), "", " s"),
        aperture: unit(text(Tag::FNumber), "f/", ""),
        iso: unit(text(Tag::PhotographicSensitivity), "ISO ", ""),
        focal: unit(text(Tag::FocalLength), "", " mm"),
    };
    // số giây chỉ để so các ảnh chụp gần nhau nên không cần lịch chính xác
    let n: Vec<f64> = i.taken.split(|c: char| !c.is_ascii_digit()).filter_map(|s| s.parse().ok()).collect();
    let part: f64 = format!("0.{}", text(Tag::SubSecTimeOriginal).trim()).parse().unwrap_or(0.0);
    let when = if n.len() >= 6 { (((n[0] * 372.0 + n[1] * 31.0 + n[2]) * 24.0 + n[3]) * 60.0 + n[4]) * 60.0 + n[5] + part } else { 0.0 };
    (i, turn, when)
}

thread_local!(static NEXT: Cell<u32> = const { Cell::new(1) });

/// Đọc một file thành ảnh trong phiên. Err: không phải ảnh, hoặc trình duyệt không mở được.
async fn read(name: String, file: Blob) -> Res<Photo> {
    let ext = name.rsplit('.').next().unwrap_or("").to_lowercase();
    let raw = RAWS.contains(&ext.as_str());
    let (mut view, mut turn) = (file.clone(), 1);
    let (info, when);
    if raw {
        let d = slice(&file, 0.0, file.size()).await?;
        (info, turn, when) = shot(&d);
        let (at, ..) = embedded(&d).ok_or("không thấy JPG trong file RAW")?;
        let o = BlobPropertyBag::new();
        o.set_type("image/jpeg");
        let list = js_sys::Array::of1(&js_sys::Uint8Array::from(&d[at..]));
        view = Blob::new_with_u8_array_sequence_and_options(&list, &o)?;
    } else {
        (info, _, when) = shot(&slice(&file, 0.0, 262_144.0).await?);
    }
    let m = bitmap(&view).await?;
    let (mut w, mut h) = (m.width(), m.height());
    if w.max(h) == 0 {
        return Err("ảnh rỗng".into());
    }
    let (c, _) = draw(&m, THUMB, turn)?;
    m.close();
    if turn >= 5 {
        (w, h) = (h, w);
    }
    let small = jpeg(&c, 0.86).await?;
    let id = NEXT.with(|n| n.replace(n.get() + 1));
    Ok(Photo {
        id, name, raw, turn, full: Url::create_object_url_with_blob(&view)?, bytes: file.size(), file: view, thumb: Url::create_object_url_with_blob(&small)?, small: Some(small), edited: None, w, h,
        flag: Flag::None, stars: 0, label: 0, edit: Edit::default(), skin: None, no_skin: false, past: vec![], at: 0, info, when, report: None, unread: false, auto: None, spare: false,
    })
}

/// Thêm các file người dùng vừa chọn, ảnh hiện dần lên lưới.
pub async fn add(files: Vec<(String, Blob)>) {
    let known: Vec<(String, f64)> = PHOTOS.read().iter().map(|p| (p.name.clone(), p.bytes)).collect();
    let mut files: Vec<_> = files.into_iter().filter(|(n, b)| !n.starts_with('.') && !known.contains(&(n.clone(), b.size()))).collect();
    files.sort_by(|a, b| a.0.cmp(&b.0));
    let (n, mut bad) = (files.len(), 0);
    if n == 0 {
        return;
    }
    for (i, (name, b)) in files.into_iter().enumerate() {
        *BUSY.write() = Some(("Đang mở ảnh".into(), i, n));
        match read(name, b).await {
            Ok(mut p) => {
                let id = p.id;
                crate::keep::recall(&mut p);
                let old = !p.edit.is_plain();
                PHOTOS.write().push(p);
                if old {
                    refresh(vec![id]).await;
                }
                if NOW.read().is_none() {
                    pick(id);
                }
            }
            Err(_) => bad += 1,
        }
    }
    crate::sift::judge();
    *BUSY.write() = None;
    *NOTE.write() = if bad > 0 { format!("Đã mở {} ảnh, {bad} file không đọc được", n - bad) } else { format!("Đã mở {n} ảnh") };
}
