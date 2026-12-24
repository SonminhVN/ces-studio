//! Một người thợ trong luồng phụ của trình duyệt (xem look.js): chấm ảnh để lọc, và chỉnh sáng, màu tự động.
use ces_ai::{colour, Eyes, Tuner, BIG, SIDE, TUNE};
use ces_core::{photo::Edit, plane::Shrink};
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
#[derive(Default)]
pub struct Hand {
    eyes: Option<Eyes>,
    tuner: Option<Tuner>,
    mid: Option<Shrink>,
    big: Option<Shrink>,
}

#[wasm_bindgen]
impl Hand {
    #[wasm_bindgen(constructor)]
    pub fn new() -> Hand {
        Hand::default()
    }

    /// Đồ nghề để chấm ảnh.
    pub fn kit_look(&mut self, people: Vec<u8>, face: Vec<u8>, pose: Vec<u8>) -> Result<(), String> {
        self.eyes = Some(Eyes::new(people, face, pose)?);
        Ok(())
    }

    /// Đồ nghề để chỉnh sáng.
    pub fn kit_tone(&mut self, face: Vec<u8>, scene: Vec<u8>, taste: Vec<u8>) -> Result<(), String> {
        self.tuner = Some(Tuner::new(face, scene, &taste)?);
        Ok(())
    }

    /// Bắt đầu một ảnh cỡ w x h; tune: để chỉnh (bản nhỏ là đủ).
    pub fn begin(&mut self, w: usize, h: usize, tune: bool) {
        self.mid = Some(Shrink::new(w, h, if tune { TUNE } else { SIDE }));
        self.big = (!tune && w.max(h) > SIDE).then(|| Shrink::new(w, h, BIG));
    }

    /// Các dòng kế tiếp của ảnh, RGBA.
    pub fn rows(&mut self, rgba: &[u8]) {
        for s in [&mut self.mid, &mut self.big].into_iter().flatten() {
            s.push(rgba);
        }
    }

    /// Đã đủ dòng: chấm điểm. -> Report::pack
    pub fn look(&mut self) -> Result<Vec<f32>, String> {
        let rgb = self.mid.take().ok_or("chưa có ảnh")?.plane();
        let big = self.big.take().map(Shrink::bytes);
        Ok(self.eyes.as_ref().ok_or("chưa có mô hình")?.look(&rgb, big.as_ref())?.pack())
    }

    /// Đã đủ dòng: tính thiết lập mới. how: 1 Auto Tone, 2 Auto màu. edit và kết quả: Edit::pack
    pub fn tune(&mut self, edit: &[f32], how: u8) -> Result<Vec<f32>, String> {
        let rgb = self.mid.take().ok_or("chưa có ảnh")?.plane();
        let old = Edit::unpack(edit).ok_or("thiết lập hỏng")?;
        let new = if how == 2 { colour(&rgb, &old) } else { self.tuner.as_ref().ok_or("chưa có mô hình")?.tone(&rgb, &old, false)? };
        Ok(new.pack())
    }
}
