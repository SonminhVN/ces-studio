//! Gu chỉnh sáng: đoán độ sáng mà ban sẽ chỉnh cho một ảnh. Gồm mô hình bảng màu 3D (LUT, FiveK) và bộ đoán học từ ảnh CES đã chỉnh. Cùng phép
//! tính với CESModel, enhance trong autoedit/engine/ai_tone.py; số liệu gói bằng tools/goi_tone.py.
use crate::Res;
use ces_core::{cull::Box4, photo::{conv, light, lut3d}, plane::{percentile, Plane}};

struct Reader<'a>(&'a [u8]);

impl Reader<'_> {
    fn raw(&mut self, size: usize) -> Res<&[u8]> {
        let n = u32::from_le_bytes(self.0.get(..4).ok_or("file gu màu bị cắt dở")?.try_into().unwrap()) as usize * size;
        let v = self.0.get(4..4 + n).ok_or("file gu màu bị cắt dở")?;
        self.0 = &self.0[(4 + n.next_multiple_of(4)).min(self.0.len())..];
        Ok(v)
    }

    fn half(&mut self) -> Res<Vec<f32>> {
        Ok(self.raw(2)?.chunks_exact(2).map(|b| half(u16::from_le_bytes([b[0], b[1]]))).collect())
    }

    fn full(&mut self) -> Res<Vec<f32>> {
        Ok(self.raw(4)?.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect())
    }

    fn whole(&mut self) -> Res<Vec<i32>> {
        Ok(self.raw(4)?.chunks_exact(4).map(|b| i32::from_le_bytes(b.try_into().unwrap())).collect())
    }
}

/// float16 -> float32.
fn half(b: u16) -> f32 {
    let (s, e, m) = ((b >> 15) as u32, (b >> 10 & 31) as i32, (b & 1023) as f32);
    let v = match e {
        0 => m * 2f32.powi(-24),
        31 => f32::INFINITY,
        _ => (1.0 + m / 1024.0) * 2f32.powi(e - 15),
    };
    if s == 1 { -v } else { v }
}

fn chance((weight, bias): &(Vec<f32>, f32), look: &[f32]) -> f64 {
    let s: f32 = weight.iter().zip(look).map(|(w, v)| w * v).sum::<f32>() + bias;
    1.0 / (1.0 + (-s as f64).exp())
}

struct Layer {
    weight: Vec<f32>,
    bias: Vec<f32>,
    norm: Option<(Vec<f32>, Vec<f32>)>,
}

pub struct Taste {
    luts: Vec<Vec<f32>>,
    layers: Vec<Layer>,
    mean: Vec<f32>, // đặc trưng cảnh trung bình của ảnh đã học
    axes: Vec<f32>, // 16 trục chính
    scene: (Vec<f32>, Vec<f32>),
    scale: (Vec<f32>, Vec<f32>),
    line: (Vec<f32>, Vec<f32>),
    feat: Vec<i32>, // cây quyết định; -1: lá, giá trị nằm ở thr
    thr: Vec<f32>,
    left: Vec<i32>,
    right: Vec<i32>,
    roots: Vec<i32>,
    base: Vec<f32>,
    share: f32, // phần của mô hình tuyến tính
    room: (Vec<f32>, f32),
    posed: (Vec<f32>, f32),
}

impl Taste {
    pub fn new(data: &[u8]) -> Res<Taste> {
        let mut r = Reader(data);
        let luts = (0..3).map(|_| r.half()).collect::<Res<_>>()?;
        let mut layers = vec![];
        for i in 0..6 {
            layers.push(Layer { weight: r.half()?, bias: r.half()?, norm: if i < 4 { Some((r.half()?, r.half()?)) } else { None } });
        }
        Ok(Taste {
            luts, layers, mean: r.full()?, axes: r.full()?, scene: (r.full()?, r.full()?), scale: (r.full()?, r.full()?), line: (r.full()?, r.full()?),
            feat: r.whole()?, thr: r.full()?, left: r.whole()?, right: r.whole()?, roots: r.whole()?, base: r.full()?, share: r.full()?[0], room: (r.half()?, r.full()?[0]), posed: (r.half()?, r.full()?[0]),
        })
    }

    /// Ảnh theo mắt người chỉnh chuyên nghiệp (FiveK): một mạng nhỏ nhìn ảnh rồi trộn ba bảng màu.
    pub fn better(&self, rgb: &Plane) -> Plane {
        let s = rgb.linear(256, 256);
        let mut x: Vec<f32> = (0..3).flat_map(|c| s.v.iter().skip(c).step_by(3).map(|v| v.clamp(0.0, 1.0)).collect::<Vec<_>>()).collect();
        let mut size = (3, 256, 256);
        for (i, l) in self.layers.iter().enumerate() {
            let last = i == 5;
            (x, size) = conv(&x, size, &l.weight, &l.bias, if last { 8 } else { 3 }, if last { 1 } else { 2 }, if last { 0 } else { 1 });
            if last {
                break;
            }
            x.iter_mut().for_each(|v| *v = if *v > 0.0 { *v } else { 0.2 * *v });
            if let Some((g, b)) = &l.norm {
                for (p, (g, b)) in x.chunks_exact_mut(size.1 * size.2).zip(g.iter().zip(b)) {
                    let n = p.len() as f64;
                    let m = p.iter().map(|v| *v as f64).sum::<f64>() / n;
                    let k = (p.iter().map(|v| (*v as f64 - m).powi(2)).sum::<f64>() / n + 1e-5).sqrt();
                    p.iter_mut().for_each(|v| *v = ((*v as f64 - m) / k) as f32 * g + b);
                }
            }
        }
        let lut: Vec<f32> = (0..self.luts[0].len()).map(|i| x[0] * self.luts[0][i] + x[1] * self.luts[1][i] + x[2] * self.luts[2][i]).collect();
        Plane { v: lut3d(&rgb.v, &lut, 33), ..*rgb }
    }

    fn place(&self, look: &[f32]) -> Vec<f32> {
        self.axes.chunks_exact(self.mean.len()).map(|a| a.iter().zip(look.iter().zip(&self.mean)).map(|(a, (v, m))| a * (v - m)).sum()).collect()
    }

    /// Cảnh này lạ cỡ nào so với ảnh đã học: khoảng 0,9 là quen, trên 1,5 là hiếm gặp.
    pub fn novelty(&self, look: &[f32]) -> f64 {
        let z = self.place(look);
        let s: f64 = z.iter().zip(self.scene.0.iter().zip(&self.scene.1)).map(|(z, (m, s))| (((z - m) / s) as f64).powi(2)).sum();
        (s / z.len() as f64).sqrt()
    }

    /// Xác suất ảnh chụp trong nhà.
    pub fn indoor(&self, look: &[f32]) -> f64 {
        chance(&self.room, look)
    }

    /// Xác suất là ảnh chân dung: chụp mẫu, ảnh cưới. Ảnh thể thao, đám đông thì thấp.
    pub fn posed(&self, look: &[f32]) -> f64 {
        chance(&self.posed, look)
    }

    /// -> đích: trung độ, p25, p75, p99,5, p0,5, độ đậm màu (0..1), độ sáng mặt.
    pub fn guess(&self, tone: &[f32], better: &[f32], look: &[f32]) -> [f64; 7] {
        let x: Vec<f64> = tone.iter().chain(better).chain(&self.place(look)).map(|v| *v as f64).collect();
        let n = x.len();
        std::array::from_fn(|k| {
            let line: f64 = (0..n).map(|i| (x[i] - self.scale.0[i] as f64) / self.scale.1[i] as f64 * self.line.0[k * n + i] as f64).sum::<f64>() + self.line.1[k] as f64;
            let each = self.roots.len() / 7;
            let trees: f64 = self.roots[k * each..(k + 1) * each]
                .iter()
                .map(|r| {
                    let mut i = *r as usize;
                    while self.feat[i] >= 0 {
                        i = if x[self.feat[i] as usize] <= self.thr[i] as f64 { self.left[i] } else { self.right[i] } as usize;
                    }
                    self.thr[i] as f64
                })
                .sum::<f64>()
                + self.base[k] as f64;
            self.share as f64 * line + (1.0 - self.share as f64) * trees
        })
    }
}

/// Vùng lõi 60 % của một khung mặt: (x0, y0, x1, y1) theo điểm ảnh.
fn core([x, y, w, h]: Box4, (iw, ih): (usize, usize)) -> [usize; 4] {
    let (x, y, w, h, iw, ih) = (x as f64, y as f64, w as f64, h as f64, iw as f64, ih as f64);
    [((x + w * 0.2) * iw) as usize, ((y + h * 0.2) * ih) as usize, ((x + w * 0.8) * iw) as usize, ((y + h * 0.8) * ih) as usize]
}

fn part(l: &[f32], w: usize, [x0, y0, x1, y1]: [usize; 4]) -> Vec<f32> {
    let h = l.len() / w;
    (y0..y1.min(h)).flat_map(|y| l[y * w + x0.min(w)..y * w + x1.min(w)].iter().copied()).collect()
}

/// Độ sáng trung vị của các khuôn mặt, tổng diện tích. l: độ sáng 0..1.
pub fn face_light(l: &[f32], w: usize, faces: &[Box4]) -> Option<(f32, f32)> {
    let (mut sum, mut area) = (0f32, 0f32);
    for f in faces {
        let c = core(*f, (w, l.len() / w));
        if c[2] >= c[0] + 2 && c[3] >= c[1] + 2 {
            sum += percentile(&mut part(l, w, c), 50.0) * f[2] * f[3];
            area += f[2] * f[3];
        }
    }
    (area > 0.0).then(|| (sum / area, area))
}

/// Độ sáng phần sáng của da trên các khuôn mặt chính.
pub fn skin_light(l: &[f32], w: usize, faces: &[Box4]) -> f32 {
    let big = faces.iter().map(|f| f[2] * f[3]).fold(0f32, f32::max);
    let (mut sum, mut area) = (0f32, 0f32);
    for f in faces.iter().filter(|f| f[2] * f[3] >= 0.3 * big) {
        let [x0, y0, x1, y1] = core(*f, (w, l.len() / w));
        let mut v = part(l, w, [x0, y0, x1.max(x0 + 1), y1.max(y0 + 1)]);
        if !v.is_empty() {
            sum += percentile(&mut v, 90.0) * f[2] * f[3];
            area += f[2] * f[3];
        }
    }
    sum / area.max(1e-9)
}

/// 19 số tả độ sáng, độ đậm màu của ảnh; số thứ 17 (tính từ 0) cho biết có đo được mặt không.
pub fn tone(p: &Plane, faces: &[Box4]) -> Vec<f32> {
    let lab = light(&p.v, p.w, p.h).1;
    let l: Vec<f32> = lab.iter().step_by(2).map(|v| v / 100.0).collect();
    let mut c: Vec<f32> = lab.iter().skip(1).step_by(2).map(|v| v / 100.0).collect();
    let n = l.len() as f64;
    let mean = |v: &[f32]| v.iter().map(|x| *x as f64).sum::<f64>() / n;
    let m = mean(&l);
    let sd = (l.iter().map(|x| (*x as f64 - m).powi(2)).sum::<f64>() / n).sqrt();
    let count = |f: &dyn Fn(f32) -> bool| (l.iter().filter(|v| f(**v)).count() as f64 / n) as f32;
    let mut s = l.clone();
    let mut out: Vec<f32> = [1.0, 5.0, 10.0, 25.0, 50.0, 75.0, 90.0, 95.0, 99.0].iter().map(|q| percentile(&mut s, *q)).collect();
    out.extend([m as f32, sd as f32, count(&|v| v > 0.985), count(&|v| v < 0.02), mean(&c) as f32, percentile(&mut c, 90.0)]);
    let centre = percentile(&mut part(&l, p.w, [p.w / 4, p.h / 4, p.w * 3 / 4, p.h * 3 / 4]), 50.0);
    let f = face_light(&l, p.w, faces);
    out.extend([centre, f.map_or(centre, |f| f.0), f.is_some() as u8 as f32, f.map_or(0.0, |f| f.1.min(1.0))]);
    out
}
