//! Đoán phần sáng đã mất ở chỗ cháy (highlight.onnx). Phần tính trước và sau mô hình: ces_core::smart.
use crate::{Net, Res};
use ces_core::{plane::Plane, smart};

pub struct Burn(Net);

impl Burn {
    pub fn new(model: Vec<u8>) -> Res<Burn> {
        Net::load(model).map(Burn)
    }

    /// Bản đồ số nấc sáng bị mất. None: ảnh không cháy.
    pub fn map(&self, rgb: &Plane) -> Res<Option<Plane>> {
        let mut bad = None;
        let got = smart::burnt(rgb, |x, w, h| match self.0.run([1, 6, h, w], x.to_vec(), &["y"]) {
            Ok(mut v) => Some(v.remove(0)),
            Err(e) => { bad = Some(e); None }
        });
        bad.map_or(Ok(got), Err)
    }
}
