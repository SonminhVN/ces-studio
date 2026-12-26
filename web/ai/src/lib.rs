//! Một người thợ trong luồng phụ của trình duyệt (xem look.js): chấm ảnh để lọc, và chỉnh sáng, màu tự động.
use ces_ai::{colour, Eyes, Finder, Tuner, BIG, SIDE, SKIN, TUNE};
use ces_core::{photo::{Edit, Skin}, plane::{Big, Shrink}, white::Area};
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
#[derive(Default)]
pub struct Hand {
    eyes: Option<Eyes>,
    tuner: Option<Tuner>,
    finder: Option<Finder>,
    shots: Vec<Shrink>, // ảnh đang nhận, ở các cỡ mà việc này cần
    area: Area,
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

    /// Đồ nghề để tìm da.
    pub fn kit_skin(&mut self, people: Vec<u8>, face: Vec<u8>, skin: Vec<u8>, points: Vec<u8>) -> Result<(), String> {
        self.finder = Some(Finder::new(people, face, skin, points)?);
        Ok(())
    }

    /// Bắt đầu một ảnh cỡ w x h cho việc: look, tune, skin, full.
    pub fn begin(&mut self, w: usize, h: usize, job: &str) {
        let sizes: &[usize] = match job {
            "look" if w.max(h) > SIDE => &[SIDE, BIG],
            "look" => &[SIDE],
            "tune" => &[TUNE],
            "skin" => &[SKIN],
            _ => &[SKIN, TUNE],
        };
        self.shots = sizes.iter().map(|s| Shrink::new(w, h, *s)).collect();
    }

    /// Các dòng kế tiếp của ảnh, RGBA.
    pub fn rows(&mut self, rgba: &[u8]) {
        self.shots.iter_mut().for_each(|s| s.push(rgba));
    }

    /// Đã đủ dòng: chấm điểm. -> Report::pack
    pub fn look(&mut self) -> Result<Vec<f32>, String> {
        let mut shots = std::mem::take(&mut self.shots).into_iter();
        let rgb = shots.next().ok_or("chưa có ảnh")?.plane();
        let big = shots.next().map(Shrink::bytes);
        Ok(self.eyes.as_ref().ok_or("chưa có mô hình")?.look(&rgb, big.as_ref().map(|b| Big::new(&b.v, b.w, b.h, usize::MAX)).as_ref())?.pack())
    }

    /// Đã đủ dòng: tính thiết lập mới. how: 1 Auto Tone, 2 Auto màu, 3 FULL AUTO (cả hai, và trắng da nhẹ). edit và kết quả: Edit::pack
    pub fn tune(&mut self, edit: &[f32], how: u8) -> Result<Vec<f32>, String> {
        let rgb = self.shots.pop().ok_or("chưa có ảnh")?.plane();
        let old = Edit::unpack(edit).ok_or("thiết lập hỏng")?;
        let mut new = if how == 2 { colour(&rgb, &old) } else { self.tuner.as_ref().ok_or("chưa có mô hình")?.tone(&rgb, &old, how == 3)? };
        if how == 3 {
            new.skin = Skin { amt: 30.0, ..Skin::default() };
        }
        Ok(new.pack())
    }

    /// Tìm da và môi -> cỡ (w, h); điểm ảnh lấy bằng area.
    pub fn skin(&mut self) -> Result<Vec<u32>, String> {
        let rgb = self.shots.pop().ok_or("chưa có ảnh")?.plane();
        self.area = self.finder.as_ref().ok_or("chưa có mô hình")?.find(&rgb)?;
        Ok(vec![self.area.w as u32, self.area.h as u32])
    }

    /// Vùng da (kênh đỏ) và môi (kênh lục) dưới dạng ảnh RGBA.
    pub fn area(&mut self) -> Vec<u8> {
        let a = std::mem::take(&mut self.area);
        a.skin.iter().zip(&a.lips).flat_map(|(s, l)| [*s, *l, 0, 255]).collect()
    }
}
