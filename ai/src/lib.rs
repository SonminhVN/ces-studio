//! Phần AI của CES Studio 2: người, khuôn mặt, bàn chân, vùng nổi bật trong một ảnh, rồi chấm điểm để lọc (ces_core::cull).
//!
//!   people.rs   dò người (YOLOX-Nano), tìm mặt ở vùng đầu
//!   face.rs     dò mặt (YuNet)
//!   pose.rs     người có thấy đủ bàn chân không (MediaPipe Pose)
//!   moment.rs   ảnh bóng đá này là khoảnh khắc gì: tranh bóng, thủ môn, ăn mừng...
//!   salient.rs  vùng nổi bật của ảnh không có người
//!   taste.rs    gu chỉnh sáng: đoán độ sáng đích theo cảnh
//!   tune.rs     AI Auto Tone, Auto màu
//!   form.rs     dáng từng người, cho Nắn dáng
//!   region.rs   chủ thể, bầu trời cho Masking
//!   skin.rs     vùng da của mọi người, cho trắng da (ces_core::white)
//!   burn.rs     đoán phần sáng đã mất ở chỗ cháy
//!   blink.rs    mắt mở hay nhắm, đang cười, hét
//!   squad.rs    tả từng cầu thủ, để gom ảnh theo người
//!   lips.rs     vùng môi, theo 478 điểm trên mặt
//!
//! Mô hình là chính các file .onnx trong autoedit/models, chạy bằng rten (Rust thuần) nên dùng được cả trên máy tính lẫn trong trình duyệt.
mod burn;
mod face;
mod form;
#[cfg(feature = "fast")]
mod fast;
mod lips;
mod moment;
mod people;
mod pose;
mod region;
mod salient;
pub mod blink;
mod skin;
pub mod squad;
mod taste;
mod tune;

pub use ces_core::{cull::Report, moment::Moment};
pub use burn::Burn;
pub use face::Face;
pub use form::measure;
pub use region::{sky, Cutter};
pub use skin::{Finder, FACES, SIDE as SKIN};
pub use tune::{colour, Tuner, SIDE as TUNE};
use ces_core::{cull, plane::{Big, Bytes, Plane}};
use rten::{op_registry, ModelOptions, Model, ValueOrView};
use rten_tensor::{prelude::*, NdTensor};

pub const SIDE: usize = 1500; // cạnh dài ảnh để phân tích
pub const BIG: usize = 3000; // bản lớn, để đo mặt nhỏ

pub type Res<T> = Result<T, String>;

/// Một mô hình: vào một khối số, ra một hoặc nhiều khối.
enum Net {
    Slow(Model),
    #[cfg(feature = "fast")]
    Fast(fast::Fast),
}

impl Net {
    #[cfg_attr(not(feature = "fast"), allow(unused_mut))]
    fn load(mut data: Vec<u8>) -> Res<Net> {
        #[cfg(feature = "fast")]
        if fast::ready() {
            match fast::Fast::load(data) {
                Ok(f) => return Ok(Net::Fast(f)),
                Err(back) => data = back,
            }
        }
        // chỉ mang theo các phép tính mà mô hình của app dùng: gói tải về của bản web nhẹ đi hơn nửa
        let ops = op_registry!(Add, BatchNormalization, Cast, Clip, Concat, Conv, ConvTranspose, Div, Gemm, GlobalAveragePool, Flatten, MatMul, MaxPool, Mul, Neg, Pad, PRelu, ReduceMean, ReduceSum, Relu, Reshape, Resize, Sigmoid, Slice, Softmax, Softplus, Sqrt, Sub, Transpose);
        ModelOptions::with_ops(ops).load(data).map(Net::Slow).map_err(|e| e.to_string())
    }

    /// -> các đầu ra mang tên `names`, mỗi cái một dãy số.
    fn run(&self, shape: [usize; 4], data: Vec<f32>, names: &[&str]) -> Res<Vec<Vec<f32>>> {
        self.go(shape, data, names, false)
    }

    /// many: có nhiều lần chạy cùng lúc trên các luồng khác nhau.
    #[cfg_attr(not(feature = "fast"), allow(unused_variables))]
    fn go(&self, shape: [usize; 4], data: Vec<f32>, names: &[&str], many: bool) -> Res<Vec<Vec<f32>>> {
        let m = match self {
            Net::Slow(m) => m,
            #[cfg(feature = "fast")]
            Net::Fast(f) => return f.run(shape, &data, names, many),
        };
        let x = NdTensor::from_data(shape, data);
        let ids = names.iter().map(|n| m.node_id(n)).collect::<Result<Vec<_>, _>>().map_err(|e| e.to_string())?;
        let out = m.run(vec![(m.input_ids()[0], ValueOrView::from(x.view()))], &ids, None).map_err(|e| e.to_string())?;
        out.into_iter().map(|v| Ok(v.into_tensor::<f32>().ok_or("đầu ra không phải số thực")?.to_vec())).collect()
    }
}

/// Bộ chạy mô hình đang dùng, để ghi trong phần giới thiệu và khi đo tốc độ.
pub fn engine() -> &'static str {
    #[cfg(feature = "fast")]
    if fast::ready() {
        return "ONNX Runtime";
    }
    "rten"
}

/// Báo trước là sắp chấm nhiều ảnh cùng lúc trên các luồng khác nhau (true), hoặc đã xong (false). Chỉ đổi cách chia việc, không đổi kết quả.
/// -> mỗi ảnh có nên ôm riêng một nhân không.
pub fn crowd(#[cfg_attr(not(feature = "fast"), allow(unused_variables))] on: bool) -> bool {
    #[cfg(feature = "fast")]
    if fast::ready() {
        fast::CROWD.store(on, std::sync::atomic::Ordering::Relaxed);
        return true;
    }
    false
}

/// Bộ mô hình để phân tích ảnh.
pub struct Eyes {
    people: Net,
    face: Net,
    pose: Net,
}

/// Bộ nhận khoảnh khắc; dùng chung ba mô hình của Eyes.
pub struct Judge {
    scene: Net,
    table: moment::Judge,
}

impl Judge {
    /// Nội dung các file scene_lite0.onnx, moment.bin.
    pub fn new(scene: Vec<u8>, table: &[u8]) -> Res<Judge> {
        Ok(Judge { scene: Net::load(scene)?, table: moment::Judge::new(table)? })
    }
}

impl Eyes {
    /// Nội dung các file yolox_nano.onnx, face_detection_yunet.onnx, pose_mediapipe.onnx.
    pub fn new(people: Vec<u8>, face: Vec<u8>, pose: Vec<u8>) -> Res<Eyes> {
        Ok(Eyes { people: Net::load(people)?, face: Net::load(face::any_size(face))?, pose: Net::load(pose)? })
    }

    /// Ảnh này là khoảnh khắc gì. rgb: cạnh dài SIDE.
    pub fn moment(&self, judge: &Judge, rgb: &Plane) -> Res<Moment> {
        moment::read(&judge.table, &judge.scene, [&self.people, &self.face, &self.pose], rgb)
    }

    /// Các số đo của `moment`, để so với bản Python.
    pub fn moment_parts(&self, judge: &Judge, rgb: &Plane) -> Res<(Vec<f32>, Vec<f32>)> {
        Ok((moment::look(&judge.scene, rgb)?, moment::measure([&self.people, &self.face, &self.pose], rgb)?.to_vec()))
    }

    /// Phân tích một ảnh. rgb: cạnh dài SIDE; big: bản cạnh dài BIG (None nếu ảnh gốc không lớn tới đó).
    pub fn look(&self, rgb: &Plane, big: Option<&Big>) -> Res<Report> {
        self.look_faces(rgb, big).map(|r| r.0)
    }

    /// Kèm các khuôn mặt đã dò, để blink::read khỏi dò lại.
    pub fn look_faces(&self, rgb: &Plane, big: Option<&Big>) -> Res<(Report, Vec<Face>)> {
        let found = people::detect(&self.people, rgb)?;
        let small = rgb.fit(salient::SIDE);
        let seen = face::find(&self.face, &small, 0.6)?;
        let faces = face::boxes(&seen);
        let area = salient::subject(&small, &faces, &found);
        let faces: Vec<_> = faces.iter().map(|[x, y, w, h]| [x / small.w as f32, y / small.h as f32, w / small.w as f32, h / small.h as f32]).collect();
        let crowd = found.iter().map(|(at, sure)| cull::Person { at: *at, sure: *sure, face: people::face_of(rgb, *at, &faces) }).collect();
        Ok((cull::analyze(rgb, big, &faces, crowd, Some(area), |b| pose::feet_shown(&self.pose, rgb, b).unwrap_or(false)), seen))
    }
}

/// Nơi lấy điểm ảnh cho `warp`.
trait Dots {
    /// (rộng, cao, số kênh)
    fn size(&self) -> (usize, usize, usize);
    fn dot(&self, i: usize) -> f32;
}
impl Dots for Plane {
    fn size(&self) -> (usize, usize, usize) { (self.w, self.h, self.n) }
    fn dot(&self, i: usize) -> f32 { self.v[i] }
}
impl Dots for Bytes {
    fn size(&self) -> (usize, usize, usize) { (self.w, self.h, 3) }
    fn dot(&self, i: usize) -> f32 { self.v[i] as f32 / 255.0 }
}

/// Lấy ô w x h từ ảnh theo phép đổi điểm của ô -> điểm của ảnh (x = t0 u + t1 v + t2, y = t3 u + t4 v + t5), nội suy hai chiều, ngoài ảnh là 0.
/// Toạ độ làm tròn tới 1/32 điểm như OpenCV.
fn warp(p: &impl Dots, t: [f32; 6], w: usize, h: usize) -> Plane {
    let (pw, ph, n) = p.size();
    let mut out = Vec::with_capacity(w * h * n);
    let at = |x: isize, y: isize, c: usize| if x < 0 || y < 0 || x >= pw as isize || y >= ph as isize { 0.0 } else { p.dot((y as usize * pw + x as usize) * n + c) };
    for v in 0..h {
        for u in 0..w {
            let (u, v) = (u as f32, v as f32);
            let (px, py) = (((t[0] * u + t[1] * v + t[2]) * 32.0).round() / 32.0, ((t[3] * u + t[4] * v + t[5]) * 32.0).round() / 32.0);
            let (fx, fy) = (px - px.floor(), py - py.floor());
            let (ix, iy) = (px.floor() as isize, py.floor() as isize);
            for c in 0..n {
                let a = at(ix, iy, c) * (1.0 - fx) + at(ix + 1, iy, c) * fx;
                let b = at(ix, iy + 1, c) * (1.0 - fx) + at(ix + 1, iy + 1, c) * fx;
                out.push(a * (1.0 - fy) + b * fy);
            }
        }
    }
    Plane { w, h, n, v: out }
}

/// Bỏ các khung trùng nhau, giữ khung điểm cao. -> số thứ tự, điểm cao trước.
fn thin(boxes: &[[f32; 4]], sure: &[f32], most: f32) -> Vec<usize> {
    let mut order: Vec<usize> = (0..boxes.len()).collect();
    order.sort_by(|a, b| sure[*b].total_cmp(&sure[*a]));
    let mut keep: Vec<usize> = vec![];
    for i in order {
        let a = boxes[i];
        let clash = keep.iter().any(|j| {
            let b = boxes[*j];
            let w = ((a[0] + a[2]).min(b[0] + b[2]) - a[0].max(b[0])).max(0.0);
            let h = ((a[1] + a[3]).min(b[1] + b[3]) - a[1].max(b[1])).max(0.0);
            w * h / (a[2] * a[3] + b[2] * b[3] - w * h).max(1e-9) > most
        });
        if !clash {
            keep.push(i);
        }
    }
    keep
}
