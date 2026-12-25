//! Cả đường đi của một ảnh: Retouch, ống kính và hình học, chỉnh màu, trắng da, cắt khung, nét và hạt. Cùng thứ tự với render_stages trong
//! autoedit/library/pipeline.py.
use crate::finish::finish;
pub use crate::finish::frame;
use crate::photo::Edit;
use crate::plane::Plane;
use crate::retouch::{Canvas, Face};
use crate::white::{develop_in, Area, Cover};
use crate::lens;

/// Những thứ đi kèm thiết lập: AI đã tìm được gì trong ảnh này.
#[derive(Clone, Copy, Default)]
pub struct With<'a> {
    pub faces: Option<&'a [Face]>,
    pub area: Option<&'a Area>,
    /// Cỡ ảnh đang dựng so với ảnh gốc.
    pub scale: f32,
    /// Để hạt phim của mỗi ảnh một khác.
    pub seed: u32,
}

/// Vùng da ở cỡ đang dựng, uốn theo Lens và Transform.
pub fn cover(a: &Area, w: usize, h: usize, e: &Edit) -> Cover {
    let c = a.at(w, h);
    if lens::bends(e) { c.map(|p| lens::bend(p, e, 0.0)) } else { c }
}

/// Mọi bước đứng trước chỉnh màu.
pub fn before(p: Plane, e: &Edit, faces: Option<&[Face]>) -> Plane {
    let p = match faces.filter(|_| e.retouch.on()) {
        Some(f) => Canvas::new(&p, f).apply(&p, &e.retouch),
        None => p,
    };
    lens::before(&p, e).unwrap_or(p)
}

/// Cắt khung. on: false thì để nguyên cả ảnh.
pub fn cut(p: &Plane, e: &Edit, on: bool) -> Plane {
    match e.crop().filter(|_| on) {
        Some(c) => { let [x0, y0, x1, y1] = frame(c, p.w, p.h); p.cut(x0, y0, x1, y1) }
        None => p.clone(),
    }
}

/// Các bước sau trắng da. cut: có cắt khung không (đang mở công cụ Crop thì thấy cả ảnh).
pub fn after(p: Plane, e: &Edit, cut: bool, scale: f32, seed: u32) -> Plane {
    let mut p = if cut && e.crop().is_some() { self::cut(&p, e, true) } else { p };
    finish(&mut p, e, scale, seed);
    p
}

/// Dựng trọn một ảnh.
pub fn build(p: Plane, e: &Edit, with: With) -> Plane {
    let e = &e.live();
    let p = before(p, e, with.faces);
    let (w, h) = (p.w, p.h);
    let cover = with.area.filter(|_| e.skin.amt > 0.0).map(|a| cover(a, w, h, e));
    after(Plane::new(w, h, 3, develop_in(p.v, w, h, e, cover.as_ref(), with.scale)), e, true, with.scale, with.seed)
}
