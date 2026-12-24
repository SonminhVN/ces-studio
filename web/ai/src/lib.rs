//! Một người chấm ảnh trong luồng phụ của trình duyệt (xem look.js).
use ces_ai::{Eyes, BIG, SIDE};
use ces_core::plane::Shrink;
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct Judge {
    eyes: Eyes,
    mid: Option<Shrink>,
    big: Option<Shrink>,
}

#[wasm_bindgen]
impl Judge {
    #[wasm_bindgen(constructor)]
    pub fn new(people: Vec<u8>, face: Vec<u8>, pose: Vec<u8>) -> Result<Judge, String> {
        Ok(Judge { eyes: Eyes::new(people, face, pose)?, mid: None, big: None })
    }

    /// Bắt đầu một ảnh cỡ w x h.
    pub fn begin(&mut self, w: usize, h: usize) {
        self.mid = Some(Shrink::new(w, h, SIDE));
        self.big = (w.max(h) > SIDE).then(|| Shrink::new(w, h, BIG));
    }

    /// Các dòng kế tiếp của ảnh, RGBA.
    pub fn rows(&mut self, rgba: &[u8]) {
        for s in [&mut self.mid, &mut self.big].into_iter().flatten() {
            s.push(rgba);
        }
    }

    /// Đã đủ dòng: chấm điểm. -> Report::pack
    pub fn done(&mut self) -> Result<Vec<f32>, String> {
        let rgb = self.mid.take().ok_or("chưa có ảnh")?.plane();
        let big = self.big.take().map(Shrink::bytes);
        Ok(self.eyes.look(&rgb, big.as_ref())?.pack())
    }
}
