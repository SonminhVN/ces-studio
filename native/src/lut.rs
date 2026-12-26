//! Bảng màu 3D (LUT) dùng làm Profile ở Develop, như autoedit/engine/colorlut.py. Thanh Profile mang số của bảng, từ FIRST trở lên; mỗi bảng là một
//! file trong thư mục đã báo ở home(). Mất file thì ảnh giữ nguyên màu.
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, OnceLock};

pub const FIRST: u32 = 1000;
const ROOM: u32 = 16_000_000; // f32 giữ đúng mọi số nguyên tới 2^24
const KEEP: usize = 6;

pub struct Lut {
    pub n: usize,
    pub t: Vec<u16>, // [r][g][b][3]
    pub lo: f32,     // độ mạnh ở Amount 0, 200; Amount 100 luôn là 1
    pub hi: f32,
    pub name: String,
}

static HOME: OnceLock<PathBuf> = OnceLock::new();
static OPEN: Mutex<Vec<(u32, Arc<Lut>)>> = Mutex::new(Vec::new());

pub fn home(dir: PathBuf) {
    let _ = HOME.set(dir);
}

fn file(id: u32) -> Option<PathBuf> {
    Some(HOME.get()?.join(format!("{id}.lut")))
}

impl Lut {
    /// Số của bảng: cùng nội dung, cùng tên thì cùng số.
    pub fn id(&self) -> u32 {
        let h = self.t.iter().flat_map(|v| v.to_le_bytes()).chain(self.name.bytes()).fold(0xcbf2_9ce4_8422_2325u64, |h, b| (h ^ b as u64).wrapping_mul(0x100_0000_01b3));
        FIRST + (h % ROOM as u64) as u32
    }

    /// Màu sau bảng, nội suy giữa tám nút quanh nó.
    #[inline]
    pub fn at(&self, c: [f32; 3]) -> [f32; 3] {
        let (n, m) = (self.n, (self.n - 1) as f32);
        let p = c.map(|v| v.clamp(0.0, 1.0) * m);
        let i = p.map(|v| (v as usize).min(n - 2));
        let f: [f32; 3] = std::array::from_fn(|k| p[k] - i[k] as f32);
        let mut o = [0f32; 3];
        for k in 0..8 {
            let on = [k & 1, k >> 1 & 1, k >> 2];
            let w: f32 = (0..3).map(|a| if on[a] == 1 { f[a] } else { 1.0 - f[a] }).product();
            let j = (((i[0] + on[0]) * n + i[1] + on[1]) * n + i[2] + on[2]) * 3;
            (0..3).for_each(|a| o[a] += w * self.t[j + a] as f32);
        }
        o.map(|v| v / 65535.0)
    }

    /// Độ mạnh thật ở mức Amount này (0..2).
    pub(crate) fn part(&self, amt: f32) -> f32 {
        if amt <= 1.0 { self.lo + (1.0 - self.lo) * amt } else { 1.0 + (self.hi - 1.0) * (amt - 1.0) }
    }

    fn bytes(&self) -> Vec<u8> {
        let mut o = [(self.n as u32).to_le_bytes(), self.lo.to_le_bytes(), self.hi.to_le_bytes(), (self.name.len() as u32).to_le_bytes()].concat();
        o.extend(self.name.bytes());
        o.extend(self.t.iter().flat_map(|v| v.to_le_bytes()));
        o
    }

    fn read(d: &[u8]) -> Option<Lut> {
        let four = |i: usize| -> Option<[u8; 4]> { d.get(i..i + 4)?.try_into().ok() };
        let (n, len) = (u32::from_le_bytes(four(0)?) as usize, u32::from_le_bytes(four(12)?) as usize);
        let name = String::from_utf8(d.get(16..16usize.checked_add(len)?)?.to_vec()).ok()?;
        let t: Vec<u16> = d[16 + len..].chunks_exact(2).map(|b| u16::from_le_bytes([b[0], b[1]])).collect();
        ((2..=65).contains(&n) && t.len() == n * n * n * 3).then_some(Lut { n, t, lo: f32::from_le_bytes(four(4)?), hi: f32::from_le_bytes(four(8)?), name })
    }

    /// Cất bảng để dùng. -> số của bảng
    pub fn keep(&self) -> std::io::Result<u32> {
        let id = self.id();
        let to = file(id).ok_or_else(|| std::io::Error::other("chưa có thư mục"))?;
        if !to.exists() {
            std::fs::create_dir_all(to.parent().unwrap())?;
            let part = to.with_extension("tmp");
            std::fs::write(&part, self.bytes())?;
            std::fs::rename(part, to)?;
        }
        Ok(id)
    }
}

pub fn get(id: u32) -> Option<Arc<Lut>> {
    let mut open = OPEN.lock().unwrap();
    if let Some(i) = open.iter().position(|o| o.0 == id) {
        let l = open.remove(i);
        open.push(l.clone());
        return Some(l.1);
    }
    let l = Arc::new(Lut::read(&std::fs::read(file(id)?).ok()?)?);
    open.push((id, l.clone()));
    if open.len() > KEEP { open.remove(0); }
    Some(l)
}

/// Các bảng đang có: (số, tên).
pub fn names() -> Vec<(u32, String)> {
    let head = |p: &Path| -> Option<(u32, String)> {
        use std::io::Read;
        let id = p.file_stem()?.to_str()?.parse().ok()?;
        let mut f = std::fs::File::open(p).ok()?;
        let mut h = [0u8; 16];
        f.read_exact(&mut h).ok()?;
        let mut s = vec![];
        f.take(u32::from_le_bytes(h[12..].try_into().unwrap()).min(4096) as u64).read_to_end(&mut s).ok()?;
        Some((id, String::from_utf8(s).ok()?))
    };
    let mut v: Vec<_> = HOME.get().and_then(|d| std::fs::read_dir(d).ok()).into_iter().flatten().flatten().map(|f| f.path()).filter(|p| p.extension().is_some_and(|e| e == "lut")).filter_map(|p| head(&p)).collect();
    v.sort_by_key(|t| t.1.to_lowercase());
    v
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{more::Dial, photo::Edit, plane::Plane};

    #[test]
    fn a_table_works_as_a_profile() {
        let dir = std::env::temp_dir().join(format!("ces_lut_{}", std::process::id()));
        home(dir.clone());
        // bảng đổi đỏ thành lam và ngược lại
        let n = 5;
        let t = (0..n * n * n).flat_map(|i| [i % n, i / n % n, i / n / n].map(|v| (v * 65535 / (n - 1)) as u16)).collect();
        let l = Lut { n, t, lo: 0.0, hi: 2.0, name: "Đổi chỗ".into() };
        let id = l.keep().unwrap();
        assert_eq!(l.at([0.2, 0.5, 0.9]).map(|v| (v * 100.0).round()), [90.0, 50.0, 20.0]);
        assert_eq!(names(), [(id, "Đổi chỗ".to_string())]);
        let p = Plane::new(20, 20, 3, (0..400).flat_map(|_| [0.2, 0.5, 0.7]).collect());
        let mut e = Edit::default();
        e[Dial::Profile] = id as f32;
        let at = |e: &Edit| { let o = crate::photo::render(&p.v, 20, 20, e); [o[600], o[601], o[602]].map(|v| (v * 100.0).round()) };
        assert_eq!(at(&e), [70.0, 50.0, 20.0]);
        e[Dial::ProfileAmount] = 50.0;
        assert_eq!(at(&e), [45.0, 50.0, 45.0]);
        e[Dial::Profile] = 999_999.0;
        assert_eq!(at(&e), [20.0, 50.0, 70.0], "mất file bảng thì giữ nguyên màu");
        std::fs::remove_dir_all(dir).unwrap();
    }
}
