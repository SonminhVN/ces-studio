//! Đọc nhanh phần đầu file JPG: cỡ ảnh, EXIF cần cho danh mục, nhiều file cùng lúc; lấy ảnh xem trước mà máy ảnh nhúng sẵn
//! (thumbnail EXIF, ảnh MPF cỡ VGA / Full HD). Chỉ đọc vài chục KB mỗi file, không giải mã ảnh. File lạ hoặc hỏng được trả về cho Python tự đọc (state 2).
//! Thư viện dịch với panic = "abort", nên mọi chỗ lấy byte đều qua get(): dữ liệu hỏng không được làm sập app.
use std::fs::File;
use std::io::{Read, Seek, SeekFrom};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::UNIX_EPOCH;

const STEP: usize = 64 * 1024;
const MOST: usize = 8 * 1024 * 1024;

#[repr(C)]
#[derive(Clone, Copy)]
pub struct Text<const N: usize> {
    len: u32,
    data: [u8; N],
}

#[repr(C)]
#[derive(Clone, Copy)]
pub struct Head {
    size: u64,
    mtime: f64,
    w: u32,
    h: u32,
    orient: u32,
    /// 0: không mở được file, 1: đọc xong, 2: để Python đọc
    state: u32,
    date: Text<24>,
    subsec: Text<12>,
    make: Text<64>,
    model: Text<64>,
}

const NONE: Head = Head {
    size: 0,
    mtime: 0.0,
    w: 0,
    h: 0,
    orient: 1,
    state: 0,
    date: Text { len: 0, data: [0; 24] },
    subsec: Text { len: 0, data: [0; 12] },
    make: Text { len: 0, data: [0; 64] },
    model: Text { len: 0, data: [0; 64] },
};

struct Buf {
    f: File,
    v: Vec<u8>,
    end: bool,
    /// (vị trí trong file, số byte): thumbnail EXIF, khối MPF
    thumb: (usize, usize),
    mpf: (usize, usize),
}

impl Buf {
    fn open(path: &str) -> Option<Buf> {
        Some(Buf { f: File::open(path).ok()?, v: Vec::new(), end: false, thumb: (0, 0), mpf: (0, 0) })
    }
    /// Đọc tiếp cho tới khi có đủ n byte đầu file.
    fn need(&mut self, n: usize) -> Option<()> {
        while self.v.len() < n {
            if self.end || n > MOST {
                return None;
            }
            let at = self.v.len();
            self.v.resize(at + STEP.max(n - at), 0);
            let mut got = at;
            while got < self.v.len() {
                match self.f.read(&mut self.v[got..]) {
                    Ok(0) => {
                        self.end = true;
                        break;
                    }
                    Ok(k) => got += k,
                    Err(e) if e.kind() == std::io::ErrorKind::Interrupted => {}
                    Err(_) => return None,
                }
            }
            self.v.truncate(got);
        }
        Some(())
    }
    fn be16(&self, at: usize) -> Option<usize> {
        let b = self.v.get(at..at + 2)?;
        Some(u16::from_be_bytes([b[0], b[1]]) as usize)
    }
}

struct Tiff<'a> {
    d: &'a [u8],
    le: bool,
}

impl<'a> Tiff<'a> {
    fn u16(&self, at: usize) -> Option<u32> {
        let b: [u8; 2] = self.d.get(at..at.checked_add(2)?)?.try_into().ok()?;
        Some(if self.le { u16::from_le_bytes(b) } else { u16::from_be_bytes(b) } as u32)
    }
    fn u32(&self, at: usize) -> Option<u32> {
        let b: [u8; 4] = self.d.get(at..at.checked_add(4)?)?.try_into().ok()?;
        Some(if self.le { u32::from_le_bytes(b) } else { u32::from_be_bytes(b) })
    }
    /// Giá trị số của mục ở vị trí e (kiểu SHORT hoặc LONG).
    fn num(&self, e: usize) -> Option<u32> {
        if self.u16(e + 2)? == 3 {
            self.u16(e + 8)
        } else {
            self.u32(e + 8)
        }
    }
    /// Chuỗi, bỏ một byte 0 ở cuối như Pillow. Trả về false nếu dài quá chỗ chứa.
    fn text<const N: usize>(&self, e: usize, out: &mut Text<N>) -> Option<bool> {
        if self.u16(e + 2)? != 2 {
            return Some(false);
        }
        let n = self.u32(e + 4)? as usize;
        let at = if n > 4 { self.u32(e + 8)? as usize } else { e + 8 };
        let mut s = self.d.get(at..at.checked_add(n)?)?;
        if s.last() == Some(&0) {
            s = &s[..s.len() - 1];
        }
        if s.len() > N {
            return Some(false);
        }
        out.data[..s.len()].copy_from_slice(s);
        out.len = s.len() as u32;
        Some(true)
    }
    /// Gọi f(tag, vị trí mục) cho từng mục của một IFD, trả về vị trí IFD kế tiếp.
    fn each(&self, ifd: usize, mut f: impl FnMut(u32, usize) -> Option<()>) -> Option<usize> {
        let n = self.u16(ifd)? as usize;
        for k in 0..n {
            let e = ifd + 2 + 12 * k;
            f(self.u16(e)?, e)?;
        }
        Some(self.u32(ifd + 2 + 12 * n)? as usize)
    }
}

fn tiff(d: &[u8]) -> Option<Tiff<'_>> {
    let le = d.get(..2)? == b"II";
    (le || d.get(..2)? == b"MM").then_some(Tiff { d, le })
}

/// EXIF của ảnh vào h. -> (vị trí trong khối TIFF, số byte) của thumbnail. None: có gì đó lạ, để Python đọc lại.
fn exif(d: &[u8], h: &mut Head) -> Option<(usize, usize)> {
    let t = tiff(d)?;
    let (mut sub, mut own) = (0usize, NONE.date);
    let next = t.each(t.u32(4)? as usize, |tag, e| {
        let ok = match tag {
            0x010F => t.text(e, &mut h.make)?,
            0x0110 => t.text(e, &mut h.model)?,
            0x0132 => t.text(e, &mut own)?,
            0x0112 => {
                h.orient = t.num(e)?;
                true
            }
            0x8769 => {
                sub = t.num(e)? as usize;
                true
            }
            _ => true,
        };
        ok.then_some(())
    })?;
    if sub > 0 {
        t.each(sub, |tag, e| {
            let ok = match tag {
                0x9003 => t.text(e, &mut h.date)?,
                0x9291 => t.text(e, &mut h.subsec)?,
                _ => true,
            };
            ok.then_some(())
        })?;
    }
    if h.date.len == 0 {
        h.date = own;
    }
    if next > 0 {
        let (mut off, mut len) = (0usize, 0usize);
        t.each(next, |tag, e| {
            match tag {
                0x0201 => off = t.num(e)? as usize,
                0x0202 => len = t.num(e)? as usize,
                _ => {}
            }
            Some(())
        });
        if off > 0 && len > 2 && d.get(off..off.checked_add(len)?).is_some_and(|x| x.starts_with(&[0xFF, 0xD8])) {
            return Some((off, len));
        }
    }
    Some((0, 0))
}

/// Các ảnh xem trước trong khối MPF của máy ảnh: (vị trí tính từ đầu khối, số byte), nhỏ trước lớn sau.
fn previews(d: &[u8]) -> Option<Vec<(usize, usize)>> {
    let (t, mut out) = (tiff(d)?, Vec::new());
    t.each(t.u32(4)? as usize, |tag, e| {
        if tag == 0xB002 {
            let (n, at) = (t.u32(e + 4)? as usize / 16, t.u32(e + 8)? as usize);
            for k in 1..n {
                let a = at.checked_add(16 * k)?;
                // 0x01xxxx: ảnh xem trước cỡ lớn (VGA, Full HD). Kiểu khác (ảnh thứ hai của ảnh 3D, bản đồ HDR...) thì bỏ
                if t.u32(a)? & 0xFF_0000 == 0x01_0000 {
                    out.push((t.u32(a + 8)? as usize, t.u32(a + 4)? as usize));
                }
            }
        }
        Some(())
    })?;
    out.sort_by_key(|x| x.1);
    Some(out)
}

fn walk(b: &mut Buf, h: &mut Head) -> Option<()> {
    b.need(4)?;
    if b.v[..2] != [0xFF, 0xD8] {
        return None;
    }
    let (mut i, mut seen) = (2usize, false);
    loop {
        b.need(i + 10)?;
        if b.v[i] != 0xFF {
            return None;
        }
        let m = b.v[i + 1];
        if m == 0xFF {
            i += 1;
            continue;
        }
        if m == 0x01 || (0xD0..=0xD8).contains(&m) {
            i += 2;
            continue;
        }
        let n = b.be16(i + 2)?;
        if n < 2 || m == 0xDA || m == 0xD9 {
            return None;
        }
        if (0xC0..=0xCF).contains(&m) && ![0xC4, 0xC8, 0xCC].contains(&m) {
            h.h = b.be16(i + 5)? as u32;
            h.w = b.be16(i + 7)? as u32;
            return (h.w > 0 && h.h > 0).then_some(());
        }
        if m == 0xE1 && !seen && b.v.get(i + 4..i + 10) == Some(b"Exif\0\0") {
            b.need(i + 2 + n)?;
            seen = true;
            let (off, len) = exif(b.v.get(i + 10..i + 2 + n)?, h)?;
            b.thumb = (i + 10 + off, len);
        }
        if m == 0xE2 && b.v.get(i + 4..i + 8) == Some(b"MPF\0") {
            b.need(i + 2 + n)?;
            b.mpf = (i + 8, n - 6);
        }
        i += 2 + n;
    }
}

fn head(path: &str) -> Head {
    let mut h = NONE;
    let Some(mut b) = Buf::open(path) else { return h };
    let Ok(m) = b.f.metadata() else { return h };
    h.size = m.len();
    h.mtime = match m.modified().map(|t| t.duration_since(UNIX_EPOCH)) {
        Ok(Ok(d)) => d.as_secs() as f64 + 1e-9 * d.subsec_nanos() as f64,
        _ => 0.0,
    };
    let (size, mtime) = (h.size, h.mtime);
    if walk(&mut b, &mut h).is_some() {
        h.state = 1;
    } else {
        h = Head { size, mtime, state: 2, ..NONE };
    }
    h
}

unsafe fn text<'a>(p: *const u8, n: usize) -> &'a str {
    std::str::from_utf8(std::slice::from_raw_parts(p, n)).unwrap_or("")
}

/// names: các đường dẫn UTF-8 nối bằng byte 0; out: chỗ cho n Head. Đọc bằng tối đa `threads` luồng.
#[no_mangle]
pub unsafe extern "C" fn ces_heads(names: *const u8, len: usize, out: *mut Head, n: usize, threads: usize) {
    let list: Vec<&str> = text(names, len).split('\0').collect();
    let (next, at) = (AtomicUsize::new(0), out as usize);
    let work = || loop {
        let i = next.fetch_add(1, Ordering::Relaxed);
        if i >= n {
            return;
        }
        let h = list.get(i).map_or(NONE, |p| head(p));
        (at as *mut Head).add(i).write(h);
    };
    std::thread::scope(|s| {
        for _ in 1..threads.clamp(1, 64).min(n) {
            // không tạo thêm được luồng thì luồng này làm hết
            let _ = std::thread::Builder::new().spawn_scoped(s, &work);
        }
        work();
    });
}

fn embedded(path: &str, kind: u32, out: &mut [u8], info: &mut [u32]) -> Option<usize> {
    let (mut b, mut h) = (Buf::open(path)?, NONE);
    let _ = walk(&mut b, &mut h);
    info.copy_from_slice(&[h.orient, h.w, h.h]);
    let (at, n) = if kind == 0 {
        b.thumb
    } else {
        let all = previews(b.v.get(b.mpf.0..b.mpf.0 + b.mpf.1)?)?;
        let p = if kind == 1 { all.first()? } else { all.last()? };
        (b.mpf.0 + p.0, p.1)
    };
    if n < 4 {
        return None;
    }
    let out = out.get_mut(..n)?;
    match b.v.get(at..at.checked_add(n)?) {
        Some(x) => out.copy_from_slice(x),
        None => {
            b.f.seek(SeekFrom::Start(at as u64)).ok()?;
            b.f.read_exact(out).ok()?;
        }
    }
    out.starts_with(&[0xFF, 0xD8]).then_some(n)
}

/// Phần đầu của một file JPG, cho giao diện viết bằng Rust.
pub struct Peek {
    pub bytes: Vec<u8>, // phần đầu file đã đọc, đủ khối EXIF
    pub w: u32,         // cỡ ảnh chưa xoay
    pub h: u32,
    pub thumb: Option<Vec<u8>>, // ảnh nhỏ trong EXIF, khoảng 160 điểm
}

/// None: không phải JPG, hoặc file hỏng.
pub fn peek(path: &str) -> Option<Peek> {
    let (mut b, mut h) = (Buf::open(path)?, NONE);
    let _ = walk(&mut b, &mut h);
    if h.w == 0 || h.h == 0 {
        return None;
    }
    let thumb = b.v.get(b.thumb.0..b.thumb.0 + b.thumb.1).filter(|t| t.starts_with(&[0xFF, 0xD8])).map(<[u8]>::to_vec);
    Some(Peek { bytes: b.v, w: h.w, h: h.h, thumb })
}

/// Ảnh xem trước nhỏ nhất mà máy ảnh nhúng thêm (khối MPF, cỡ VGA tới Full HD).
pub fn preview(path: &str) -> Option<Vec<u8>> {
    let (mut buf, mut info) = (vec![0u8; MOST], [0u32; 3]);
    let n = embedded(path, 1, &mut buf, &mut info)?;
    buf.truncate(n);
    Some(buf)
}

/// Chép ảnh JPG nhúng của một file vào buf: kind 0 = thumbnail EXIF, 1 = ảnh xem trước nhỏ nhất, 2 = lớn nhất.
/// info: chỗ cho 3 số: mã xoay, chiều rộng và chiều cao của ảnh gốc (chưa xoay).
/// -> số byte (0: không có, hoặc không đủ chỗ).
#[no_mangle]
pub unsafe extern "C" fn ces_embedded(name: *const u8, len: usize, kind: u32, buf: *mut u8, cap: usize, info: *mut u32) -> usize {
    embedded(text(name, len), kind, std::slice::from_raw_parts_mut(buf, cap), std::slice::from_raw_parts_mut(info, 3)).unwrap_or(0)
}

#[no_mangle]
pub extern "C" fn ces_head_size() -> usize {
    std::mem::size_of::<Head>()
}
