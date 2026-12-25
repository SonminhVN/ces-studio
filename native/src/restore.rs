//! Chạy các mô hình phục hồi ảnh (chuỗi lớp tích chập 3x3, 64 kênh), nhanh gấp 3-4 lần onnxruntime.
//!
//! - Ảnh ra to gấp đôi ảnh vào. Lớp đầu gộp mỗi khối 2 x 2 điểm thành một (nhân 6 x 6, bước 2) nên phần thân chạy trên lưới thưa
//!   hơn 4 lần; lớp cuối trả mỗi điểm thành khối 4 x 4.
//! - Mỗi lớp 64 -> 64 tính bằng Winograd F(6x6, 3x3): đổi khối 8x8 điểm sang miền khác, nhân ma trận 64x64 ở từng điểm, đổi về
//!   khối 6x6. Kết quả như tích chập thường (lệch cỡ 1e-5) mà ít phép nhân hơn 5 lần.
//! - Mỗi luồng chạy trọn một ô (nơi gọi chia ô, engine/smartdn.py), không phải chờ nhau sau từng lớp.
//! - Trong một ô, các lớp chạy cuốn chiếu và tính tại chỗ: kết quả của lớp sau ghi lùi lên một hàng so với lớp trước, nên cả ô
//!   chỉ cần một vùng nhớ nhỏ dù cao bao nhiêu.
//!
//! Cần AVX2 + FMA (mọi CPU Intel / AMD từ khoảng 2015). CPU khác: ces_restore_new trả về null, nơi gọi dùng onnxruntime.
use rayon::prelude::*;
use std::sync::atomic::{AtomicI32, Ordering};

const C: usize = 64; // số kênh
const S: usize = 2; // mỗi điểm của phần thân ứng với S x S điểm ảnh vào
const N1: usize = 3 * S; // cạnh nhân của lớp đầu
const UP: usize = 2 * S; // mỗi điểm của phần thân cho ra khối UP x UP
const OUT: usize = 3 * UP * UP; // số kênh của lớp cuối
const B: usize = 8; // cạnh khối vào của Winograd
const M: usize = 6; // cạnh khối ra
const PTS: usize = B * B;
const STEP: usize = 8 * M; // số hàng mỗi lượt cuốn chiếu

/// Hệ số đổi miền của trọng số (điểm nội suy 0, ±1, ±2, ±1/2, vô cực).
const G: [[f32; 3]; B] = [
    [1.0, 0.0, 0.0],
    [-2.0 / 9.0, -2.0 / 9.0, -2.0 / 9.0],
    [-2.0 / 9.0, 2.0 / 9.0, -2.0 / 9.0],
    [1.0 / 90.0, 1.0 / 45.0, 2.0 / 45.0],
    [1.0 / 90.0, -1.0 / 45.0, 2.0 / 45.0],
    [32.0 / 45.0, 16.0 / 45.0, 8.0 / 45.0],
    [32.0 / 45.0, -16.0 / 45.0, 8.0 / 45.0],
    [0.0, 0.0, 1.0],
];

/// Vector của CPU: cùng một đoạn mã chạy với AVX2 (8 số) và AVX-512 (16 số).
trait Vek: Copy {
    const N: usize;
    unsafe fn load(p: *const f32) -> Self;
    unsafe fn store(self, p: *mut f32);
    unsafe fn all(x: f32) -> Self;
    unsafe fn add(self, o: Self) -> Self;
    unsafe fn sub(self, o: Self) -> Self;
    unsafe fn mul(self, o: Self) -> Self;
    /// self + a * b
    unsafe fn fma(self, a: Self, b: Self) -> Self;
    /// PReLU: số âm nhân với hệ số a.
    unsafe fn prelu(self, a: Self) -> Self;
}

#[cfg(target_arch = "x86_64")]
mod x86 {
    use super::Vek;
    use std::arch::x86_64::*;
    impl Vek for __m256 {
        const N: usize = 8;
        #[inline(always)]
        unsafe fn load(p: *const f32) -> Self { _mm256_loadu_ps(p) }
        #[inline(always)]
        unsafe fn store(self, p: *mut f32) { _mm256_storeu_ps(p, self) }
        #[inline(always)]
        unsafe fn all(x: f32) -> Self { _mm256_set1_ps(x) }
        #[inline(always)]
        unsafe fn add(self, o: Self) -> Self { _mm256_add_ps(self, o) }
        #[inline(always)]
        unsafe fn sub(self, o: Self) -> Self { _mm256_sub_ps(self, o) }
        #[inline(always)]
        unsafe fn mul(self, o: Self) -> Self { _mm256_mul_ps(self, o) }
        #[inline(always)]
        unsafe fn fma(self, a: Self, b: Self) -> Self { _mm256_fmadd_ps(a, b, self) }
        #[inline(always)]
        unsafe fn prelu(self, a: Self) -> Self { _mm256_blendv_ps(self, _mm256_mul_ps(self, a), self) }
    }
    impl Vek for __m512 {
        const N: usize = 16;
        #[inline(always)]
        unsafe fn load(p: *const f32) -> Self { _mm512_loadu_ps(p) }
        #[inline(always)]
        unsafe fn store(self, p: *mut f32) { _mm512_storeu_ps(p, self) }
        #[inline(always)]
        unsafe fn all(x: f32) -> Self { _mm512_set1_ps(x) }
        #[inline(always)]
        unsafe fn add(self, o: Self) -> Self { _mm512_add_ps(self, o) }
        #[inline(always)]
        unsafe fn sub(self, o: Self) -> Self { _mm512_sub_ps(self, o) }
        #[inline(always)]
        unsafe fn mul(self, o: Self) -> Self { _mm512_mul_ps(self, o) }
        #[inline(always)]
        unsafe fn fma(self, a: Self, b: Self) -> Self { _mm512_fmadd_ps(a, b, self) }
        #[inline(always)]
        unsafe fn prelu(self, a: Self) -> Self { _mm512_mask_mul_ps(self, _mm512_cmp_ps_mask::<_CMP_LT_OQ>(self, _mm512_setzero_ps()), self, a) }
    }
}

/// CPU không có AVX2 (máy cũ, ARM): để trình biên dịch tự ghép vector.
impl Vek for [f32; 8] {
    const N: usize = 8;
    #[inline(always)]
    unsafe fn load(p: *const f32) -> Self { (p as *const [f32; 8]).read_unaligned() }
    #[inline(always)]
    unsafe fn store(self, p: *mut f32) { (p as *mut [f32; 8]).write_unaligned(self) }
    #[inline(always)]
    unsafe fn all(x: f32) -> Self { [x; 8] }
    #[inline(always)]
    unsafe fn add(self, o: Self) -> Self { std::array::from_fn(|i| self[i] + o[i]) }
    #[inline(always)]
    unsafe fn sub(self, o: Self) -> Self { std::array::from_fn(|i| self[i] - o[i]) }
    #[inline(always)]
    unsafe fn mul(self, o: Self) -> Self { std::array::from_fn(|i| self[i] * o[i]) }
    #[inline(always)]
    unsafe fn fma(self, a: Self, b: Self) -> Self { std::array::from_fn(|i| self[i] + a[i] * b[i]) }
    #[inline(always)]
    unsafe fn prelu(self, a: Self) -> Self { std::array::from_fn(|i| if self[i] < 0.0 { self[i] * a[i] } else { self[i] }) }
}

/// Đổi 8 số vào miền Winograd (một chiều).
#[inline(always)]
unsafe fn forward<V: Vek>(d: [V; B]) -> [V; B] {
    let k = |x: f32| V::all(x);
    let [d0, d1, d2, d3, d4, d5, d6, d7] = d;
    let a = d2.add(d6).fma(d4, k(-4.25));
    let b = d1.add(d5).fma(d3, k(-4.25));
    let c = d6.fma(d2, k(0.25)).fma(d4, k(-1.25));
    let e = d1.mul(k(0.5)).fma(d3, k(-2.5)).fma(d5, k(2.0));
    let f = d6.fma(d2, k(4.0)).fma(d4, k(-5.0));
    let g = d1.mul(k(2.0)).fma(d3, k(-2.5)).fma(d5, k(0.5));
    [
        d0.sub(d6).fma(d4.sub(d2), k(5.25)),
        a.add(b),
        a.sub(b),
        c.add(e),
        c.sub(e),
        f.add(g),
        f.sub(g),
        d7.sub(d1).fma(d3.sub(d5), k(5.25)),
    ]
}

/// Đổi 8 số từ miền Winograd về 6 số (một chiều).
#[inline(always)]
unsafe fn back<V: Vek>(m: [V; B]) -> [V; M] {
    let k = |x: f32| V::all(x);
    let [m0, m1, m2, m3, m4, m5, m6, m7] = m;
    let (s1, t1) = (m1.add(m2), m1.sub(m2));
    let (s2, t2) = (m3.add(m4), m3.sub(m4));
    let (s3, t3) = (m5.add(m6), m5.sub(m6));
    [
        m0.add(s1).add(s2).add(s3),
        t1.fma(t2, k(2.0)).fma(t3, k(0.5)),
        s1.fma(s2, k(4.0)).fma(s3, k(0.25)),
        t1.fma(t2, k(8.0)).fma(t3, k(0.125)),
        s1.fma(s2, k(16.0)).fma(s3, k(0.0625)),
        m7.add(t1).fma(t2, k(32.0)).fma(t3, k(0.03125)),
    ]
}

/// Một lớp 64 -> 64: trọng số đã đổi miền, xếp [điểm][nhóm 16 kênh ra][64 kênh vào][16].
struct Layer {
    w: Vec<f32>,
    bias: Vec<f32>,
    slope: Vec<f32>,
}

pub struct Net {
    first: Vec<f32>, // [6][6][3 vào][64 ra]
    first_bias: Vec<f32>,
    first_slope: Vec<f32>,
    body: Vec<Layer>,
    last: Vec<f32>, // [48 ra][3][3][64 vào]
    last_bias: Vec<f32>,
}

impl Net {
    /// raw: mọi trọng số nối liền theo thứ tự lớp: w, bias, slope (lớp cuối không có slope).
    pub fn new(raw: &[f32], layers: usize) -> Option<Net> {
        const HEAD: usize = N1 * N1;
        if raw.len() != (3 * HEAD + 2) * C + layers * (C * 9 + 2) * C + OUT * (C * 9 + 1) {
            return None;
        }
        let mut at = 0;
        let mut take = |n: usize| {
            at += n;
            raw[at - n..at].to_vec()
        };
        let (head, first_bias, first_slope) = (take(C * 3 * HEAD), take(C), take(C));
        let first = (0..3 * HEAD * C).map(|i| head[(i % C * 3 + i / C % 3) * HEAD + i / C / 3]).collect();
        let raw_layers: Vec<_> = (0..layers).map(|_| (take(C * C * 9), take(C), take(C))).collect();
        let (tail, last_bias) = (take(OUT * C * 9), take(OUT));
        let last = (0..OUT * 9 * C).map(|n| tail[(n / (9 * C) * C + n % C) * 9 + n / C % 9]).collect();
        let body = raw_layers.into_par_iter().map(|(w, bias, slope)| Layer { w: to_winograd(&w), bias, slope }).collect();
        Some(Net { first, first_bias, first_slope, body, last, last_bias })
    }

    /// Trọng số cất dạng file: các số f32 nối liền.
    pub fn read(d: &[u8]) -> Option<Net> {
        let v: Vec<f32> = d.chunks_exact(4).map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]])).collect();
        let layers = v.len().checked_sub((3 * N1 * N1 + 2) * C + OUT * (C * 9 + 1))? / ((C * 9 + 2) * C);
        Net::new(&v, layers)
    }

    /// Chạy một ô ở ngay luồng đang gọi (như ces_restore). -> 2(h - 2 pad) x 2(w - 2 pad) x 3; None nếu bị bỏ giữa chừng.
    pub fn run(&self, img: &[f32], w: usize, h: usize, pad: usize, ctl: &AtomicI32) -> Option<Vec<f32>> {
        assert!(img.len() == w * h * 3 && w % 12 == 0 && h % 2 == 0 && pad % 2 == 0);
        let mut out = vec![0f32; 12 * (h - 2 * pad) * (w - 2 * pad)];
        // SAFETY: out đủ cỡ; hàm riêng của mỗi loại CPU chỉ được gọi khi máy có
        let ok = unsafe {
            match cpu() {
                #[cfg(target_arch = "x86_64")]
                Cpu::Avx512 => tile_avx512(self, img, w, h, pad, out.as_mut_ptr(), ctl),
                #[cfg(target_arch = "x86_64")]
                Cpu::Avx2 => tile_avx2(self, img, w, h, pad, out.as_mut_ptr(), ctl),
                _ => tile::<[f32; 8], 4, 2>(self, img, w, h, pad, out.as_mut_ptr(), ctl),
            }
        };
        ok.then_some(out)
    }
}

fn to_winograd(w: &[f32]) -> Vec<f32> {
    let mut out = vec![0f32; PTS * C * C];
    for o in 0..C {
        for i in 0..C {
            let k = &w[(o * C + i) * 9..][..9];
            let mut half = [[0f32; 3]; B];
            for (r, g) in half.iter_mut().zip(&G) {
                for (x, v) in r.iter_mut().enumerate() {
                    *v = g[0] * k[x] + g[1] * k[3 + x] + g[2] * k[6 + x];
                }
            }
            for (y, r) in half.iter().enumerate() {
                for (x, g) in G.iter().enumerate() {
                    out[(y * B + x) * C * C + (o / 16) * C * 16 + i * 16 + o % 16] = r[0] * g[0] + r[1] * g[1] + r[2] * g[2];
                }
            }
        }
    }
    out
}

/// Nhân: R hàng (mỗi hàng 64 kênh vào) với một nhóm 16 kênh ra. K: số vector cho 16 số.
#[inline(always)]
unsafe fn kernel<V: Vek, const R: usize, const K: usize>(a: *const f32, w: *const f32, out: *mut f32) {
    let mut acc = [[V::all(0.0); K]; R];
    for c in 0..C {
        let mut wv = [V::all(0.0); K];
        for (k, v) in wv.iter_mut().enumerate() {
            *v = V::load(w.add(c * 16 + k * V::N));
        }
        for (r, row) in acc.iter_mut().enumerate() {
            let x = V::all(*a.add(r * C + c));
            for k in 0..K {
                row[k] = row[k].fma(x, wv[k]);
            }
        }
    }
    for (r, row) in acc.iter().enumerate() {
        for (k, v) in row.iter().enumerate() {
            v.store(out.add(r * C + k * V::N));
        }
    }
}

/// Vùng làm việc của một ô. `map` là vòng tròn các hàng: hàng y của kết quả lớp l nằm ở vị trí (y - l) mod rows.
struct Work {
    map: Vec<f32>, // [hàng][cột][64]; cột đầu và cột cuối luôn bằng 0
    v: Vec<f32>,   // [điểm][khối][64] trong miền Winograd
    u: Vec<f32>,
    rows: usize,
    cols: usize, // bội của 6, cộng 2 cột lề
    pitch: usize, // số float giữa hai điểm của v, u; lẻ so với 4 KB để các điểm không tranh nhau một chỗ trong bộ đệm CPU
}

impl Work {
    fn new(w: usize, layers: usize) -> Work {
        let (rows, cols, tiles) = (STEP + 2 * (layers + 2), w + 2, w / M);
        let pitch = tiles * C + 16;
        Work { map: vec![0f32; rows * cols * C], v: vec![0f32; PTS * pitch], u: vec![0f32; PTS * pitch], rows, cols, pitch }
    }

    /// Hàng y (từ -1) của kết quả lớp l.
    #[inline(always)]
    unsafe fn row(&mut self, l: usize, y: isize) -> *mut f32 {
        let at = (y - l as isize).rem_euclid(self.rows as isize) as usize;
        self.map.as_mut_ptr().add(at * self.cols * C)
    }

    unsafe fn clear(&mut self, l: usize, y: isize) {
        let n = self.cols * C;
        std::ptr::write_bytes(self.row(l, y), 0, n);
    }
}

/// Một khối 8x8 điểm, 64 kênh (16 KB). Đổi miền ở đây rồi mới chép ra v / vào từ u: đọc ghi thẳng 64 chỗ xa nhau chậm gấp mấy lần.
#[repr(align(64))]
struct Near([f32; PTS * C]);

#[inline(always)]
unsafe fn copy<V: Vek>(a: *const f32, b: *mut f32) {
    for c in (0..C).step_by(V::N) {
        V::load(a.add(c)).store(b.add(c));
    }
}

/// Gọi sẵn 6 cột (24 mẩu 64 byte) vào bộ đệm CPU trước khi dùng tới. Địa chỉ quá cuối hàng cũng không sao.
const AHEAD: usize = 2;
#[inline(always)]
unsafe fn fetch(p: *const f32) {
    #[cfg(target_arch = "x86_64")]
    for i in 0..M * C / 16 {
        std::arch::x86_64::_mm_prefetch::<{ std::arch::x86_64::_MM_HINT_T0 }>(p.wrapping_add(i * 16) as *const i8);
    }
}

/// Lớp thứ l (từ 1): tính hàng y0..y1 từ kết quả lớp l - 1.
#[inline(always)]
unsafe fn layer<V: Vek, const R: usize, const K: usize>(net: &Layer, k: &mut Work, l: usize, y0: usize, y1: usize) {
    let (tiles, pitch) = ((k.cols - 2) / M, k.pitch);
    let (v, u) = (k.v.as_mut_ptr(), k.u.as_mut_ptr());
    let mut near = Near([0.0; PTS * C]);
    let mut y = y0;
    while y < y1 {
        let mut src = [std::ptr::null::<f32>(); B]; // hàng kết quả y..y+6 cần hàng vào y-1..y+7
        for (r, s) in src.iter_mut().enumerate() {
            *s = k.row(l - 1, (y + r) as isize - 1);
        }
        for t in 0..tiles {
            for s in &src {
                fetch(s.wrapping_add(((t + AHEAD) * M + 2) * C)); // hai cột đầu là của khối trước, đã có
            }
            let mut c = 0;
            while c < C {
                let mut half = [[V::all(0.0); B]; B];
                for r in 0..B {
                    let q = src[r].add(t * M * C + c);
                    half[r] = forward([
                        V::load(q), V::load(q.add(C)), V::load(q.add(2 * C)), V::load(q.add(3 * C)),
                        V::load(q.add(4 * C)), V::load(q.add(5 * C)), V::load(q.add(6 * C)), V::load(q.add(7 * C)),
                    ]);
                }
                for x in 0..B {
                    let col = forward([half[0][x], half[1][x], half[2][x], half[3][x], half[4][x], half[5][x], half[6][x], half[7][x]]);
                    for (r, z) in col.iter().enumerate() {
                        z.store(near.0.as_mut_ptr().add((r * B + x) * C + c));
                    }
                }
                c += V::N;
            }
            for p in 0..PTS {
                copy::<V>(near.0.as_ptr().add(p * C), v.add(p * pitch + t * C));
            }
        }
        for p in 0..PTS {
            let (a, w, o) = (v.add(p * pitch), net.w.as_ptr().add(p * C * C), u.add(p * pitch));
            for g in 0..C / 16 {
                let w = w.add(g * C * 16);
                let mut t = 0;
                while t + R <= tiles {
                    kernel::<V, R, K>(a.add(t * C), w, o.add(t * C + g * 16));
                    t += R;
                }
                while t < tiles {
                    kernel::<V, 1, K>(a.add(t * C), w, o.add(t * C + g * 16));
                    t += 1;
                }
            }
        }
        let n = (y1 - y).min(M);
        let mut dst = [std::ptr::null_mut::<f32>(); M];
        for (r, d) in dst.iter_mut().enumerate() {
            *d = k.row(l, (y + r) as isize).add(C);
        }
        for t in 0..tiles {
            for d in dst.iter().take(n) {
                fetch(d.wrapping_add((t + AHEAD) * M * C));
            }
            for p in 0..PTS {
                copy::<V>(u.add(p * pitch + t * C), near.0.as_mut_ptr().add(p * C));
            }
            let mut c = 0;
            while c < C {
                let at = |r: usize, x: usize| V::load(near.0.as_ptr().add((r * B + x) * C + c));
                let mut half = [[V::all(0.0); B]; M];
                for x in 0..B {
                    let col = back([at(0, x), at(1, x), at(2, x), at(3, x), at(4, x), at(5, x), at(6, x), at(7, x)]);
                    for (r, z) in col.iter().enumerate() {
                        half[r][x] = *z;
                    }
                }
                let (bias, slope) = (V::load(net.bias.as_ptr().add(c)), V::load(net.slope.as_ptr().add(c)));
                for (r, row) in half.iter().enumerate().take(n) {
                    for (x, z) in back(*row).iter().enumerate() {
                        z.add(bias).prelu(slope).store(dst[r].add((t * M + x) * C + c));
                    }
                }
                c += V::N;
            }
        }
        y += M;
    }
}

/// Lớp đầu (3 -> 64), hàng y0..y1 của phần thân, tính thẳng. img: h x w x 3, ngoài ảnh = 0.
#[inline(always)]
unsafe fn first<V: Vek>(net: &Net, img: &[f32], w: usize, h: usize, k: &mut Work, y0: usize, y1: usize) {
    for y in y0..y1 {
        let row = k.row(0, y as isize).add(C);
        for x in 0..w / S {
            // ô (0, 0) của nhân đặt ở (x S - S, y S - S)
            let near = |d: usize, at: usize, end: usize| (at * S + d).checked_sub(S).filter(|&v| v < end);
            let mut c = 0;
            while c < C {
                let mut a = V::load(net.first_bias.as_ptr().add(c));
                for dy in 0..N1 {
                    let Some(yy) = near(dy, y, h) else { continue };
                    for dx in 0..N1 {
                        let Some(xx) = near(dx, x, w) else { continue };
                        let p = img.as_ptr().add((yy * w + xx) * 3);
                        for i in 0..3 {
                            a = a.fma(V::all(*p.add(i)), V::load(net.first.as_ptr().add(((dy * N1 + dx) * 3 + i) * C + c)));
                        }
                    }
                }
                a.prelu(V::load(net.first_slope.as_ptr().add(c))).store(row.add(x * C + c));
                c += V::N;
            }
        }
    }
}

/// Lớp cuối (64 -> 48) ở một điểm. rows: ba hàng của lớp trước, đã lệch tới cột x - 1.
#[inline(always)]
unsafe fn last<V: Vek>(net: &Net, rows: [*const f32; 3]) -> [f32; OUT] {
    let mut out = [0f32; OUT];
    for (g, part) in out.chunks_mut(12).enumerate() {
        let mut acc = [V::all(0.0); 12];
        for (dy, p) in rows.iter().enumerate() {
            for i in (0..3 * C).step_by(V::N) {
                let v = V::load(p.add(i));
                for (o, a) in acc.iter_mut().enumerate() {
                    *a = a.fma(v, V::load(net.last.as_ptr().add(((g * 12 + o) * 9 + dy * 3) * C + i)));
                }
            }
        }
        for (o, (v, a)) in part.iter_mut().zip(acc).enumerate() {
            let mut s = [0f32; 16];
            a.store(s.as_mut_ptr());
            *v = net.last_bias[g * 12 + o] + s.iter().sum::<f32>();
        }
    }
    out
}

/// Cờ điều khiển dùng chung với giao diện (tiến trình khác), xem trước mỗi lớp: vài mili giây một lần.
const STOP: i32 = 1;
const PAUSE: i32 = 2;

/// Tạm dừng thì đứng chờ ở đây. -> true: bỏ, không chạy nữa.
unsafe fn halted(ctl: *const AtomicI32) -> bool {
    let Some(ctl) = ctl.as_ref() else { return false };
    while ctl.load(Ordering::Relaxed) == PAUSE {
        std::thread::sleep(std::time::Duration::from_millis(15));
    }
    ctl.load(Ordering::Relaxed) == STOP
}

/// Chạy một ô: img là h x w x 3 (0..1), w chia hết cho 12; h, pad chẵn. Ghi phần trong lề `pad` ra `out` (cỡ gấp đôi, 3 kênh).
///
/// Tính cuốn chiếu STEP hàng một lượt: lớp nào cũng làm ngay khi lớp trước vừa đủ hàng, nên cả ô cao bao nhiêu cũng chỉ
/// cần một vùng nhớ nhỏ.
#[inline(always)]
unsafe fn tile<V: Vek, const R: usize, const K: usize>(net: &Net, img: &[f32], w: usize, h: usize, pad: usize, out: *mut f32, ctl: *const AtomicI32) -> bool {
    let ostride = (w - 2 * pad) * 6;
    let n = net.body.len();
    let (rows, cols, edge) = (h / S, w / S, pad / S); // cỡ và lề của phần thân
    let mut k = Work::new(cols, n);
    // hàng của lớp l trong lượt bắt đầu từ s: lùi l hàng vì cần một hàng bên dưới của lớp trước
    let span = |s: usize, l: usize| (s.saturating_sub(l).min(rows), (s + STEP).saturating_sub(l).min(rows));
    let mut s = 0;
    while s < rows + n + 1 {
        let (a, b) = span(s, 0);
        first::<V>(net, img, w, h, &mut k, a, b);
        for l in 0..=n {
            let (a, b) = span(s, l);
            if halted(ctl) {
                return false;
            }
            if l > 0 && a < b {
                layer::<V, R, K>(&net.body[l - 1], &mut k, l, a, b);
            }
            if a < b && b == rows {
                k.clear(l, rows as isize); // hàng ngay dưới ô phải là 0: chỗ đó còn kết quả của lớp trước
            }
        }
        let (a, b) = span(s, n + 1);
        for y in a.max(edge)..b.min(rows - edge) {
            let near = [k.row(n, y as isize - 1) as *const f32, k.row(n, y as isize), k.row(n, y as isize + 1)];
            for x in edge..cols - edge {
                let px = last::<V>(net, near.map(|r| r.add(x * C)));
                for q in 0..UP * UP {
                    // DepthToSpace kiểu CRD: kênh c * UP^2 + (hàng con * UP + cột con), cộng với điểm ảnh gốc phóng to gấp đôi
                    let (yy, xx) = (y * UP + q / UP, x * UP + q % UP);
                    let base = &img[(yy / 2 * w + xx / 2) * 3..][..3];
                    let to = out.add((yy - 2 * pad) * ostride + (xx - 2 * pad) * 3);
                    for (c, b) in base.iter().enumerate() {
                        *to.add(c) = px[c * UP * UP + q] + b;
                    }
                }
            }
        }
        s += STEP;
    }
    true
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2,fma")]
unsafe fn tile_avx2(net: &Net, img: &[f32], w: usize, h: usize, pad: usize, out: *mut f32, ctl: *const AtomicI32) -> bool {
    tile::<std::arch::x86_64::__m256, 6, 2>(net, img, w, h, pad, out, ctl)
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx512f")]
unsafe fn tile_avx512(net: &Net, img: &[f32], w: usize, h: usize, pad: usize, out: *mut f32, ctl: *const AtomicI32) -> bool {
    tile::<std::arch::x86_64::__m512, 12, 1>(net, img, w, h, pad, out, ctl)
}

#[derive(Clone, Copy, PartialEq)]
enum Cpu {
    Old,
    Avx2,
    Avx512,
}

fn cpu() -> Cpu {
    #[cfg(target_arch = "x86_64")]
    {
        if is_x86_feature_detected!("avx512f") {
            return Cpu::Avx512;
        }
        if is_x86_feature_detected!("avx2") && is_x86_feature_detected!("fma") {
            return Cpu::Avx2;
        }
    }
    Cpu::Old
}

/// Nạp mô hình. raw: n số, mọi trọng số nối liền theo thứ tự lớp. -> null nếu số lượng không khớp hoặc CPU không đủ.
/// # Safety
/// raw phải có đủ n số.
#[no_mangle]
pub unsafe extern "C" fn ces_restore_new(raw: *const f32, n: usize, layers: usize) -> *mut Net {
    if cpu() == Cpu::Old {
        return std::ptr::null_mut();
    }
    let raw = std::slice::from_raw_parts(raw, n);
    super::pool().install(|| Net::new(raw, layers)).map_or(std::ptr::null_mut(), |n| Box::into_raw(Box::new(n)))
}

/// Chạy một ô ở ngay luồng đang gọi. img: h x w x 3 (0..1), w chia hết cho 12, h và pad chẵn; out: 2(h - 2 pad) x 2(w - 2 pad) x 3.
/// wide = 0: không dùng AVX-512 dù CPU có (để thử). ctl: null, hoặc cờ 0 chạy / 1 bỏ / 2 tạm dừng. -> 1 xong, 0 bị bỏ giữa chừng.
/// # Safety
/// net lấy từ ces_restore_new; con trỏ phải trỏ tới vùng nhớ đủ cỡ nói trên.
#[no_mangle]
pub unsafe extern "C" fn ces_restore(net: *const Net, img: *const f32, w: usize, h: usize, pad: usize, out: *mut f32, wide: i32, ctl: *const AtomicI32) -> i32 {
    #[cfg(target_arch = "x86_64")]
    {
        let img = std::slice::from_raw_parts(img, w * h * 3);
        let run = if wide != 0 && cpu() == Cpu::Avx512 { tile_avx512 } else { tile_avx2 };
        run(&*net, img, w, h, pad, out, ctl) as i32
    }
    #[cfg(not(target_arch = "x86_64"))]
    0
}
