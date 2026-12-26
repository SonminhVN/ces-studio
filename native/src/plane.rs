//! Phép tính trên một mặt phẳng số thực (ảnh xám): thu nhỏ, làm mờ, dò mép. Cùng kết quả với các hàm tương ứng của OpenCV, để điểm số chấm
//! bằng Rust và bằng Python là một.
use crate::area::weights;
use crate::each_row;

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

/// o += k * v, dùng AVX2 nếu máy có. Phép tính như nhau nên kết quả không đổi.
fn add(o: &mut [f32], v: &[f32], k: f32) {
    #[inline(always)]
    fn go(o: &mut [f32], v: &[f32], k: f32) {
        o.iter_mut().zip(v).for_each(|(o, v)| *o += k * v);
    }
    #[cfg(target_arch = "x86_64")]
    {
        #[target_feature(enable = "avx2")]
        unsafe fn wide(o: &mut [f32], v: &[f32], k: f32) {
            go(o, v, k)
        }
        if is_x86_feature_detected!("avx2") {
            // SAFETY: vừa kiểm là máy có AVX2
            return unsafe { wide(o, v, k) };
        }
    }
    go(o, v, k)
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

/// Màu sRGB 0..1 của một điểm -> Lab.
pub fn lab([r, g, b]: [f32; 3]) -> [f32; 3] {
    let lin = |v: f32| if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) };
    let (r, g, b) = (lin(r), lin(g), lin(b));
    let f = |t: f32| if t > 0.008856 { t.cbrt() } else { 7.787 * t + 16.0 / 116.0 };
    let y = 0.212671 * r + 0.715160 * g + 0.072169 * b;
    let (fx, fy, fz) = (f((0.412453 * r + 0.357580 * g + 0.180423 * b) / 0.950456), f(y), f((0.019334 * r + 0.119193 * g + 0.950227 * b) / 1.088754));
    [if y > 0.008856 { 116.0 * fy - 16.0 } else { 903.3 * y }, 500.0 * (fx - fy), 200.0 * (fy - fz)]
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
        let mut out = vec![0f32; w * h * n];
        each_row(&mut out, w * n, self.w * n * (self.h / h).max(1), |y, row| {
            let (y0, ks) = &wy[y];
            let mut sum = vec![0f32; self.w * n + 1];
            for (i, k) in ks.iter().enumerate() {
                add(&mut sum, &self.v[(y0 + i) * self.w * n..][..self.w * n], *k);
            }
            if n == 3 {
                return crate::area::across(row, &sum, 0, &wx);
            }
            for (o, (x0, ks)) in row.chunks_exact_mut(n).zip(&wx) {
                for (c, o) in o.iter_mut().enumerate() {
                    *o = ks.iter().enumerate().map(|(i, k)| sum[(x0 + i) * n + c] * k).sum();
                }
            }
        });
        Plane { w, h, n, v: out }
    }

    /// Cạnh dài tối đa `side`.
    pub fn fit(&self, side: usize) -> Plane {
        let (w, h) = self.fit_size(side);
        self.area(w, h)
    }

    pub fn fit_size(&self, side: usize) -> (usize, usize) {
        let s = side as f64 / self.long() as f64;
        if s >= 1.0 { (self.w, self.h) } else { (even(self.w as f64 * s), even(self.h as f64 * s)) }
    }

    /// Đổi cỡ như INTER_AREA của OpenCV khi có chiều phải phóng to: mỗi điểm đích trộn hai điểm nguồn theo phần diện tích phủ lên nhau.
    pub fn stretch(&self, w: usize, h: usize) -> Plane {
        if w <= self.w && h <= self.h {
            return self.area(w, h);
        }
        let axis = |src: usize, dst: usize| -> Vec<(usize, usize, f32)> {
            let (k, back) = (src as f64 / dst as f64, dst as f64 / src as f64);
            (0..dst)
                .map(|d| {
                    let i = (d as f64 * k).floor();
                    let f = (d as f64 + 1.0) - (i + 1.0) * back;
                    let i = i as usize;
                    if i + 1 >= src { (src - 1, src - 1, 0.0) } else { (i, i + 1, if f <= 0.0 { 0.0 } else { (f - f.floor()) as f32 }) }
                })
                .collect()
        };
        let mut v = vec![0f32; w * h * self.n];
        each_row(&mut v, w * self.n, w * self.n, self.mixed(axis(self.w, w), axis(self.h, h)));
        Plane { w, h, n: self.n, v }
    }

    /// Đổi cỡ bằng nội suy hai chiều (INTER_LINEAR).
    pub fn linear(&self, w: usize, h: usize) -> Plane {
        let mut v = vec![0f32; w * h * self.n];
        each_row(&mut v, w * self.n, w * self.n, self.stretched(w, h));
        Plane { w, h, n: self.n, v }
    }

    /// Như linear mà không dựng cả ảnh: hàm trả về ghi dòng thứ y của ảnh w x h.
    pub(crate) fn stretched(&self, w: usize, h: usize) -> impl Fn(usize, &mut [f32]) + Sync + '_ {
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
        self.mixed(axis(self.w, w), axis(self.h, h))
    }

    /// Mỗi điểm đích là hai điểm nguồn (số thứ tự, số thứ tự, phần của điểm sau) theo mỗi chiều.
    fn mixed(&self, ax: Vec<(usize, usize, f32)>, ay: Vec<(usize, usize, f32)>) -> impl Fn(usize, &mut [f32]) + Sync + '_ {
        let (n, wide) = (self.n, self.w * self.n);
        move |y, row| {
            let (y0, y1, fy) = ay[y];
            let line: Vec<f32> = self.v[y0 * wide..][..wide].iter().zip(&self.v[y1 * wide..][..wide]).map(|(a, b)| a + (b - a) * fy).collect();
            for (o, &(x0, x1, fx)) in row.chunks_exact_mut(n).zip(&ax) {
                for (c, o) in o.iter_mut().enumerate() {
                    let a = line[x0 * n + c];
                    *o = a + (line[x1 * n + c] - a) * fx;
                }
            }
        }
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
        each_row(&mut mid, w, w * kx.len(), |y, d| {
            let s = &self.v[y * w..][..w];
            let line: Vec<f32> = (0..w + 2 * rx).map(|x| s[mirror(x as isize - rx as isize, w)]).collect();
            for (i, k) in kx.iter().enumerate() {
                add(d, &line[i..], *k);
            }
        });
        let mut out = vec![0f32; w * h];
        each_row(&mut out, w, w * ky.len(), |y, d| {
            for (i, k) in ky.iter().enumerate() {
                let s = mirror(y as isize + i as isize - ry as isize, h);
                add(d, &mid[s * w..][..w], *k);
            }
        });
        Plane { w, h, n: 1, v: out }
    }

    /// Làm mờ Gauss (ảnh số thực: bán kính 4 sigma).
    pub fn blur(&self, sigma: f64) -> Plane {
        self.blur2(sigma, sigma)
    }

    /// Làm mờ Gauss, ngang và dọc khác nhau.
    pub fn blur2(&self, x: f64, y: f64) -> Plane {
        let kernel = |sigma: f64| -> Vec<f32> {
            let size = (sigma * 8.0 + 1.0).round_ties_even() as usize | 1;
            let r = (size / 2) as f64;
            let k: Vec<f64> = (0..size).map(|i| (-(i as f64 - r).powi(2) / (2.0 * sigma * sigma)).exp()).collect();
            let s: f64 = k.iter().sum();
            k.iter().map(|v| (v / s) as f32).collect()
        };
        self.sep(&kernel(x), &kernel(y))
    }

    /// Làm mờ rất rộng: thu nhỏ rồi mới làm mờ, phóng lại. Sai khác không đáng kể so với blur mà nhẹ hơn hàng chục lần.
    pub fn haze(&self, sigma: f64) -> Plane {
        let k = (sigma / 1.8).floor() as usize;
        if k < 2 {
            return self.blur(sigma);
        }
        let (w, h) = (self.w.div_ceil(k).max(2).min(self.w), self.h.div_ceil(k).max(2).min(self.h));
        let k = (self.w * self.h) as f64 / (w * h) as f64; // bình phương độ thu nhỏ
        // thu nhỏ rồi phóng lại tự nó đã làm mờ một ít: trừ phần đó ra
        self.area(w, h).blur(((sigma * sigma - (k - 1.0) / 12.0 - k / 6.0) / k).max(0.04).sqrt()).linear(self.w, self.h)
    }

    /// Trung bình ô (2 r + 1) x (2 r + 1), mép soi gương.
    pub fn boxed(&self, r: usize) -> Plane {
        let (w, h, n) = (self.w, self.h, (2 * r + 1) as f64);
        let mut mid = vec![0f32; w * h];
        for (s, d) in self.v.chunks_exact(w).zip(mid.chunks_exact_mut(w)) {
            let at = |i: isize| s[mirror(i, w)] as f64;
            let mut sum: f64 = (-(r as isize)..=r as isize).map(at).sum();
            for (x, o) in d.iter_mut().enumerate() {
                *o = (sum / n) as f32;
                sum += at((x + r + 1) as isize) - at(x as isize - r as isize);
            }
        }
        let line = |i: isize| &mid[mirror(i, h) * w..][..w];
        let mut sum = vec![0f64; w];
        for i in -(r as isize)..=r as isize {
            sum.iter_mut().zip(line(i)).for_each(|(s, v)| *s += *v as f64);
        }
        let mut out = Vec::with_capacity(w * h);
        for y in 0..h {
            out.extend(sum.iter().map(|s| (s / n) as f32));
            for (s, (a, b)) in sum.iter_mut().zip(line((y + r + 1) as isize).iter().zip(line(y as isize - r as isize))) {
                *s += (*a - *b) as f64;
            }
        }
        Plane { w, h, n: 1, v: out }
    }

    /// Làm mượt một thang của wavelet: nhân 1 4 6 4 1, các điểm cách nhau `step`.
    pub fn wavelet(&self, step: usize) -> Plane {
        let mut k = vec![0f32; 4 * step + 1];
        [1.0, 4.0, 6.0, 4.0, 1.0].iter().enumerate().for_each(|(i, v)| k[i * step] = v / 16.0);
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

/// Ảnh màu 8 bit: bản lớn chỉ dùng để cắt vài khuôn mặt nên giữ dạng gọn.
pub struct Bytes {
    pub w: usize,
    pub h: usize,
    pub v: Vec<u8>,
}

/// Thu ảnh RGB 8 bit về cạnh dài tối đa `side`, dùng mọi nhân. Kết quả như Shrink, không phóng to.
pub fn shrink8(rgb: &[u8], w: usize, h: usize, side: usize) -> Plane {
    assert_eq!(rgb.len(), w * h * 3);
    let s = (side as f64 / w.max(h) as f64).min(1.0);
    let (dw, dh) = (even(w as f64 * s).max(1), even(h as f64 * s).max(1));
    let mut v = vec![0f32; dw * dh * 3];
    // SAFETY: rgb có w x h điểm, v có dw x dh điểm
    unsafe { crate::area::ces_area(rgb.as_ptr(), (w * 3) as isize, w, h, v.as_mut_ptr(), (dw * 12) as isize, dw, dh) };
    Plane::new(dw, dh, 3, v)
}

impl Plane {
    /// Ảnh màu 0..1 -> 8 bit.
    pub fn bytes(&self) -> Bytes {
        Bytes { w: self.w, h: self.h, v: self.v.iter().map(|v| (v * 255.0).round_ties_even() as u8).collect() }
    }
}

impl Bytes {
    pub fn cut(&self, x0: usize, y0: usize, x1: usize, y1: usize) -> Plane {
        let v = (y0..y1).flat_map(|y| self.v[(y * self.w + x0) * 3..(y * self.w + x1) * 3].iter().map(|b| *b as f32 / 255.0)).collect();
        Plane { w: x1 - x0, h: y1 - y0, n: 3, v }
    }
}

/// Bản thu nhỏ của một ảnh 8 bit mà không dựng ra: chỉ tính những ô được hỏi tới. Từng số đúng như shrink8(...).bytes() rồi mới cắt.
pub struct Big<'a> {
    rgb: &'a [u8],
    from: (usize, usize),
    pub w: usize,
    pub h: usize,
}

impl Big<'_> {
    /// Ảnh gốc w x h, bản nhỏ cạnh dài tối đa side.
    pub fn new(rgb: &[u8], w: usize, h: usize, side: usize) -> Big<'_> {
        assert_eq!(rgb.len(), w * h * 3);
        let s = (side as f64 / w.max(h) as f64).min(1.0);
        Big { rgb, from: (w, h), w: even(w as f64 * s).max(1), h: even(h as f64 * s).max(1) }
    }

    pub fn cut(&self, x0: usize, y0: usize, x1: usize, y1: usize) -> Plane {
        let mut v = crate::area::part(self.rgb, self.from, (self.w, self.h), [x0, y0, x1, y1]);
        v.iter_mut().for_each(|v| *v = (*v * 255.0).round_ties_even() as u8 as f32 / 255.0);
        Plane { w: x1 - x0, h: y1 - y0, n: 3, v }
    }
}

/// Thu nhỏ một ảnh lớn nhận dần từng dải, để không lúc nào phải giữ cả ảnh gốc trong bộ nhớ. Kết quả như Plane::area.
pub struct Shrink {
    src: usize,
    wx: Vec<(usize, Vec<f32>)>,
    wy: Vec<(usize, Vec<f32>)>,
    y: usize,                // dòng gốc sắp nhận
    d: usize,                // dòng đích đang gom
    sums: [Vec<f32>; 2],     // tổng của dòng đích d và d + 1: một dòng gốc góp vào nhiều nhất hai dòng
    pub out: Vec<f32>,       // các dòng đích đã xong, 0..1
}

impl Shrink {
    /// Ảnh gốc w x h, bản nhỏ cạnh dài tối đa side.
    pub fn new(w: usize, h: usize, side: usize) -> Shrink {
        let s = (side as f64 / w.max(h) as f64).min(1.0);
        let (dw, dh) = (even(w as f64 * s).max(1), even(h as f64 * s).max(1));
        Shrink { src: w, wx: weights(w, dw), wy: weights(h, dh), y: 0, d: 0, sums: [vec![0.0; w * 3], vec![0.0; w * 3]], out: Vec::with_capacity(dw * dh * 3) }
    }

    pub fn size(&self) -> (usize, usize) {
        (self.wx.len(), self.wy.len())
    }

    /// Các dòng kế tiếp của ảnh gốc, RGBA 8 bit.
    pub fn push(&mut self, rgba: &[u8]) {
        for line in rgba.chunks_exact(self.src * 4) {
            for i in 0..2 {
                let Some((y0, ks)) = self.wy.get(self.d + i) else { continue };
                if let Some(k) = self.y.checked_sub(*y0).and_then(|j| ks.get(j)) {
                    let k = k / 255.0;
                    for (o, p) in self.sums[i].chunks_exact_mut(3).zip(line.chunks_exact(4)) {
                        o[0] += p[0] as f32 * k;
                        o[1] += p[1] as f32 * k;
                        o[2] += p[2] as f32 * k;
                    }
                }
            }
            self.y += 1;
            while self.wy.get(self.d).is_some_and(|(y0, ks)| y0 + ks.len() <= self.y) {
                for (x0, ks) in &self.wx {
                    let mut c = [0f32; 3];
                    for (p, k) in self.sums[0][x0 * 3..].chunks_exact(3).zip(ks) {
                        for i in 0..3 {
                            c[i] += p[i] * k;
                        }
                    }
                    self.out.extend(c);
                }
                self.sums.swap(0, 1);
                self.sums[1].fill(0.0);
                self.d += 1;
            }
        }
    }

    pub fn plane(self) -> Plane {
        let (w, h) = self.size();
        Plane::new(w, h, 3, self.out)
    }

    pub fn bytes(self) -> Bytes {
        self.plane().bytes()
    }
}
