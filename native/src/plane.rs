//! Phép tính trên một mặt phẳng số thực (ảnh xám): thu nhỏ, làm mờ, dò mép. Cùng kết quả với các hàm tương ứng của OpenCV, để điểm số chấm
//! bằng Rust và bằng Python là một.
use crate::area::weights;

/// Ảnh nhiều kênh, điểm xếp liền nhau.
#[derive(Clone)]
pub struct Plane {
    pub w: usize,
    pub h: usize,
    pub n: usize, // số kênh
    pub v: Vec<f32>,
}

/// Số thứ tự soi gương qua mép (mép không lặp lại): -1 -> 1.
pub fn mirror(i: isize, n: usize) -> usize {
    if n == 1 {
        return 0;
    }
    let m = 2 * (n as isize - 1);
    let k = i.rem_euclid(m);
    k.min(m - k) as usize
}

/// Làm tròn tới số chẵn gần nhất như round() của Python.
pub fn even(x: f64) -> usize {
    x.round_ties_even().max(0.0) as usize
}

/// Phân vị kiểu nội suy tuyến tính. v bị xáo trộn.
pub fn percentile(v: &mut [f32], q: f64) -> f32 {
    let at = (v.len() - 1) as f64 * q / 100.0;
    let i = at.floor() as usize;
    let (_, a, rest) = v.select_nth_unstable_by(i, f32::total_cmp);
    let a = *a;
    let b = rest.iter().copied().min_by(f32::total_cmp).unwrap_or(a);
    (a as f64 + (b as f64 - a as f64) * (at - i as f64)) as f32
}

impl Plane {
    pub fn new(w: usize, h: usize, n: usize, v: Vec<f32>) -> Plane {
        assert_eq!(v.len(), w * h * n);
        Plane { w, h, n, v }
    }

    pub fn long(&self) -> usize {
        self.w.max(self.h)
    }

    /// Thu nhỏ về đúng cỡ, lấy trung bình vùng (INTER_AREA). Không phóng to.
    pub fn area(&self, w: usize, h: usize) -> Plane {
        if (w, h) == (self.w, self.h) {
            return self.clone();
        }
        let (wx, wy, n) = (weights(self.w, w), weights(self.h, h), self.n);
        let (mut out, mut sum) = (Vec::with_capacity(w * h * n), vec![0f32; self.w * n]);
        for (y0, ks) in &wy {
            sum.fill(0.0);
            for (i, k) in ks.iter().enumerate() {
                for (o, v) in sum.iter_mut().zip(&self.v[(y0 + i) * self.w * n..][..self.w * n]) {
                    *o += v * k;
                }
            }
            for (x0, ks) in &wx {
                for c in 0..n {
                    out.push(ks.iter().enumerate().map(|(i, k)| sum[(x0 + i) * n + c] * k).sum());
                }
            }
        }
        Plane { w, h, n, v: out }
    }

    /// Cạnh dài tối đa `side`.
    pub fn fit(&self, side: usize) -> Plane {
        let s = side as f64 / self.long() as f64;
        if s >= 1.0 {
            return self.clone();
        }
        self.area(even(self.w as f64 * s), even(self.h as f64 * s))
    }

    /// Đổi cỡ bằng nội suy hai chiều (INTER_LINEAR).
    pub fn linear(&self, w: usize, h: usize) -> Plane {
        let axis = |src: usize, dst: usize| -> Vec<(usize, usize, f32)> {
            let k = src as f64 / dst as f64;
            (0..dst)
                .map(|d| {
                    let f = (d as f64 + 0.5) * k - 0.5;
                    let i = f.floor();
                    if i < 0.0 {
                        (0, 0, 0.0)
                    } else if i as usize + 1 >= src {
                        (src - 1, src - 1, 0.0)
                    } else {
                        (i as usize, i as usize + 1, (f - i) as f32)
                    }
                })
                .collect()
        };
        let (ax, ay, n) = (axis(self.w, w), axis(self.h, h), self.n);
        let mut out = Vec::with_capacity(w * h * n);
        for &(y0, y1, fy) in &ay {
            for &(x0, x1, fx) in &ax {
                for c in 0..n {
                    let p = |x: usize, y: usize| self.v[(y * self.w + x) * n + c];
                    let (a, b) = (p(x0, y0) + (p(x1, y0) - p(x0, y0)) * fx, p(x0, y1) + (p(x1, y1) - p(x0, y1)) * fx);
                    out.push(a + (b - a) * fy);
                }
            }
        }
        Plane { w, h, n, v: out }
    }

    /// Ảnh màu RGB -> xám.
    pub fn gray(&self) -> Plane {
        Plane { w: self.w, h: self.h, n: 1, v: self.v.chunks_exact(3).map(|p| 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2]).collect() }
    }

    /// Ảnh màu 0..1 -> xám 0..255 qua số nguyên, như đổi về 8 bit rồi mới lấy xám.
    pub fn gray8(&self) -> Plane {
        let q = |v: f32| (v.clamp(0.0, 1.0) * 255.0) as i32;
        Plane { w: self.w, h: self.h, n: 1, v: self.v.chunks_exact(3).map(|p| ((q(p[0]) * 4899 + q(p[1]) * 9617 + q(p[2]) * 1868 + 8192) >> 14) as f32).collect() }
    }

    /// Vùng chữ nhật (x0, y0) .. (x1, y1).
    pub fn cut(&self, x0: usize, y0: usize, x1: usize, y1: usize) -> Plane {
        let n = self.n;
        let v = (y0..y1).flat_map(|y| self.v[(y * self.w + x0) * n..(y * self.w + x1) * n].iter().copied()).collect();
        Plane { w: x1 - x0, h: y1 - y0, n, v }
    }

    /// Nhân chập với một dãy số theo cả hai chiều, mép soi gương. Chỉ dùng cho một kênh.
    fn sep(&self, kx: &[f32], ky: &[f32]) -> Plane {
        let (w, h, rx, ry) = (self.w, self.h, kx.len() / 2, ky.len() / 2);
        let mut mid = vec![0f32; w * h];
        let mut line = vec![0f32; w + 2 * rx];
        for (s, d) in self.v.chunks_exact(w).zip(mid.chunks_exact_mut(w)) {
            for (x, o) in line.iter_mut().enumerate() {
                *o = s[mirror(x as isize - rx as isize, w)];
            }
            for (i, k) in kx.iter().enumerate() {
                for (o, v) in d.iter_mut().zip(&line[i..]) {
                    *o += k * v;
                }
            }
        }
        let mut out = vec![0f32; w * h];
        for (y, d) in out.chunks_exact_mut(w).enumerate() {
            for (i, k) in ky.iter().enumerate() {
                let s = mirror(y as isize + i as isize - ry as isize, h);
                for (o, v) in d.iter_mut().zip(&mid[s * w..][..w]) {
                    *o += k * v;
                }
            }
        }
        Plane { w, h, n: 1, v: out }
    }

    /// Làm mờ Gauss (ảnh số thực: bán kính 4 sigma).
    pub fn blur(&self, sigma: f64) -> Plane {
        let size = (sigma * 8.0 + 1.0).round_ties_even() as usize | 1;
        let r = (size / 2) as f64;
        let k: Vec<f64> = (0..size).map(|i| (-(i as f64 - r).powi(2) / (2.0 * sigma * sigma)).exp()).collect();
        let s: f64 = k.iter().sum();
        let k: Vec<f32> = k.iter().map(|v| (v / s) as f32).collect();
        self.sep(&k, &k)
    }

    /// Trung bình ô 3 x 3.
    pub fn box3(&self) -> Plane {
        let k = [1.0 / 3.0; 3];
        self.sep(&k, &k)
    }

    /// Độ dốc ngang, dọc (Sobel 3 x 3).
    pub fn slopes(&self) -> (Plane, Plane) {
        let (d, s) = ([-1.0, 0.0, 1.0], [1.0, 2.0, 1.0]);
        (self.sep(&d, &s), self.sep(&s, &d))
    }

    pub fn slope(&self) -> Plane {
        let (x, y) = self.slopes();
        Plane { v: x.v.iter().zip(&y.v).map(|(a, b)| (a * a + b * b).sqrt()).collect(), ..x }
    }

    /// Số lớn nhất trong ô 3 x 3 quanh mỗi điểm.
    pub fn peak3(&self) -> Plane {
        let (w, h) = (self.w, self.h);
        let mut mid = self.v.clone();
        for (s, d) in self.v.chunks_exact(w).zip(mid.chunks_exact_mut(w)) {
            for x in 0..w {
                d[x] = s[x].max(s[x.saturating_sub(1)]).max(s[(x + 1).min(w - 1)]);
            }
        }
        let v = (0..w * h).map(|i| mid[i].max(if i >= w { mid[i - w] } else { mid[i] }).max(if i + w < w * h { mid[i + w] } else { mid[i] })).collect();
        Plane { w, h, n: 1, v }
    }
}
