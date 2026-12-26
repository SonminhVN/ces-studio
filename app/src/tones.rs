//! Khớp màu theo ảnh mẫu (ces_core::alike) và Đồng bộ màu giữa các góc máy (ces_core::sync). Kết quả là số trên thanh kéo: xem được, sửa được, Undo được.
//! Hồ sơ màu nằm ở home()/mau/<tên>.json, cùng dạng với bản 1.x.
use crate::{acts, crew, host, model::*, settings::SETTINGS};
use ces_core::{alike::{self, Stats, Tone, Want, GREY_SPREAD, SPREAD}, mixer::Band, photo::Edit, sync};
use dioxus::{core::spawn_forever, prelude::*};
use serde::{Deserialize, Serialize};
use std::{cell::RefCell, fs, path::PathBuf, sync::Mutex};

/// Hồ sơ có sẵn của app mang dấu này ở đầu khoá.
pub const OURS: &str = "@bong_da";
const BUILTIN: &str = include_str!("../assets/mau_bong_da.json");

#[derive(Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Choice {
    pub key: String,
    pub wb: bool,
    pub hsl: bool,
    pub light: bool,
    pub force: f32,
}
impl Default for Choice {
    fn default() -> Self {
        Choice { key: OURS.into(), wb: true, hsl: true, light: false, force: 85.0 }
    }
}

#[derive(Serialize, Deserialize, Clone, Copy)]
struct One {
    #[serde(default)]
    frac: f64,
    h: f64,
    s: f64,
    #[serde(rename = "L")]
    l: f64,
}
#[derive(Serialize, Deserialize)]
struct Spread {
    bands: Vec<One>,
    neutral_ab: [f64; 2],
}
#[derive(Serialize, Deserialize)]
struct Profile {
    name: String,
    n_images: usize,
    bands: Vec<One>,
    neutral_ab: [f64; 2],
    #[serde(rename = "L_median")]
    light: f64,
    spread: Option<Spread>,
}

impl Profile {
    fn tone(&self) -> Option<Tone> {
        if self.bands.len() != 8 || self.spread.as_ref().is_some_and(|s| s.bands.len() != 8) { return None }
        Some(Tone {
            all: Stats { bands: std::array::from_fn(|i| { let b = self.bands[i]; Band { part: b.frac, hue: b.h, deep: b.s, light: b.l } }), grey: self.neutral_ab, light: self.light },
            spread: self.spread.as_ref().map_or([SPREAD; 8], |s| std::array::from_fn(|i| [s.bands[i].h, s.bands[i].s, s.bands[i].l])),
            grey_spread: self.spread.as_ref().map_or(GREY_SPREAD, |s| s.neutral_ab),
        })
    }

    fn of(name: &str, all: &[Stats]) -> Profile {
        let t = alike::gather(all);
        Profile { name: name.into(), n_images: all.len(), bands: t.all.bands.iter().map(|b| One { frac: b.part, h: b.hue, s: b.deep, l: b.light }).collect(), neutral_ab: t.all.grey, light: t.all.light,
            spread: Some(Spread { bands: t.spread.iter().map(|s| One { frac: 0.0, h: s[0], s: s[1], l: s[2] }).collect(), neutral_ab: t.grey_spread }) }
    }
}

fn dir() -> PathBuf {
    host::home().join("mau")
}

/// Các hồ sơ màu: (khoá, tên). Của app đứng đầu.
pub static LIST: GlobalSignal<Vec<(String, String)>> = Signal::global(list);

fn list() -> Vec<(String, String)> {
    let mut v: Vec<(String, String)> = fs::read_dir(dir()).into_iter().flatten().flatten().map(|f| f.path()).filter(|p| p.extension().is_some_and(|e| e == "json")).filter_map(|p| p.file_stem().map(|s| s.to_string_lossy().to_string())).map(|n| (n.clone(), n)).collect();
    v.sort();
    let ours = serde_json::from_str::<Profile>(BUILTIN).expect("hồ sơ màu có sẵn").name;
    v.insert(0, (OURS.into(), ours));
    v
}

fn load(key: &str) -> Option<(String, Tone)> {
    let p: Profile = if key == OURS { serde_json::from_str(BUILTIN).ok()? } else { serde_json::from_slice(&fs::read(dir().join(format!("{key}.json"))).ok()?).ok()? };
    Some((if key == OURS { p.name.clone() } else { key.into() }, p.tone()?))
}

/// Tên dùng được làm tên file.
fn clean(name: &str) -> String {
    name.trim().trim_start_matches('@').chars().filter(|c| !"\\/:*?\"<>|".contains(*c) && !c.is_control()).take(80).collect::<String>().trim_matches(['.', ' ']).into()
}

pub fn remove(key: &str) {
    if key != OURS { let _ = fs::remove_file(dir().join(format!("{key}.json"))); }
    *LIST.write() = list();
}

/// Đo bộ ảnh mẫu thành hồ sơ màu. files: ảnh trên đĩa; rỗng: các ảnh đang chọn, kể cả phần đã chỉnh.
pub fn build(name: String, files: Vec<PathBuf>) {
    let name = clean(&name);
    if name.is_empty() || BUSY.peek().is_some() { return }
    let shots: Vec<Photo> = if files.is_empty() { targets().into_iter().filter_map(photo).collect() } else {
        files.into_iter().map(|f| { let ext = f.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default(); Photo { raw: crate::pics::is_raw(&ext), ext, path: f.to_string_lossy().into(), turn: 1, ..Default::default() } }).collect()
    };
    spawn_forever(async move {
        let got = RefCell::new(vec![]);
        let at: Vec<u32> = (0..shots.len() as u32).collect();
        crew::each(&at, "Đang đo ảnh mẫu", || true, |i| {
            let (p, got) = (shots[i as usize].clone(), &got);
            async move {
                let s = crew::run(move || { let pic = if p.edit.is_plain() { crew::open(&p, alike::SIDE)? } else { crew::shown(&p)? }; Ok::<_, String>(alike::measure(&pic.small(alike::SIDE))) }).await;
                if let Some(Ok(s)) = s { got.borrow_mut().push(s) }
            }
        }).await;
        let all = got.into_inner();
        if all.is_empty() { return *NOTE.write() = "Không đọc được ảnh mẫu nào".into() }
        let made = fs::create_dir_all(dir()).and_then(|_| fs::write(dir().join(format!("{name}.json")), serde_json::to_vec_pretty(&Profile::of(&name, &all)).unwrap_or_default()));
        *NOTE.write() = match made { Ok(()) => format!("Đã tạo hồ sơ màu {name} từ {} ảnh mẫu", all.len()), Err(e) => format!("Chưa ghi được hồ sơ màu: {e}") };
        *LIST.write() = list();
        crate::settings::tweak(|s| s.tone.key = name);
    });
}

/// Khớp màu các ảnh theo hồ sơ đang chọn (key rỗng) hoặc hồ sơ này. Mỗi ảnh tính riêng.
pub fn fit(ids: Vec<u32>, key: &str) {
    let c = SETTINGS.peek().tone.clone();
    let key = if key.is_empty() { c.key.as_str() } else { key };
    if ids.is_empty() || BUSY.peek().is_some() || !(c.wb || c.hsl || c.light) { return }
    let Some((name, tone)) = load(key) else { return *NOTE.write() = format!("Không đọc được hồ sơ màu {key}") };
    let want = Want { force: c.force as f64 / 100.0, wb: c.wb, hsl: c.hsl, light: c.light };
    let step = format!("Khớp màu: {name}");
    spawn_forever(async move {
        let done = crew::each(&ids, "Khớp màu", || true, |id| {
            let (tone, step) = (tone.clone(), &step);
            async move {
                let Some(p) = photo(id) else { return };
                let got = crew::run(move || {
                    let mut m = crew::open(&p, alike::SIDE)?.small(alike::SIDE);
                    if let Some([x, y, w, h]) = p.edit.crop() {
                        let (fw, fh) = (m.w as f32, m.h as f32);
                        m = m.cut((x * fw) as usize, (y * fh) as usize, (((x + w) * fw) as usize).clamp(1, m.w), (((y + h) * fh) as usize).clamp(1, m.h));
                    }
                    Ok::<_, String>(alike::fit_to(&m, &p.edit, &tone, &want))
                }).await;
                match got { Some(Ok(e)) => change(&[id], |p| p.step(step, Edit { auto_mix: vec![], auto_lum: vec![], ..e.clone() })), _ => *NOTE.write() = "Khớp màu: có ảnh không đọc được".into() }
            }
        }).await;
        crew::refresh(ids).await;
        *NOTE.write() = format!("{step}, {done} ảnh");
    });
}

// ------------------------------------------------------------ đồng bộ màu giữa các góc máy
/// Mẫu màu đã đo: (ảnh, mẫu). Số đo chỉ phụ thuộc ảnh gốc.
static SEEN: Mutex<Vec<(String, sync::Sample)>> = Mutex::new(Vec::new());
const KEEP: usize = 600;
/// Phần được chép từ ảnh mẫu.
const LOOK: [&str; 21] = ["treatment", "wb", "exposure", "contrast", "highlights", "shadows", "whites", "blacks", "burn", "texture", "clarity", "dehaze", "vibrance", "saturation", "pcurve", "pointcurve", "hsl", "bwmix", "skin_tone", "grading", "calibration"];

fn sample(p: &Photo) -> Result<sync::Sample, String> {
    if let Some(s) = SEEN.lock().unwrap().iter().find(|s| s.0 == p.path) { return Ok(s.1.clone()) }
    let m = crew::open(p, 1000)?.small(1000);
    let (boxes, faces) = crew::finder()?.places(&m)?;
    let s = sync::sample(&m, &boxes, &faces);
    let mut seen = SEEN.lock().unwrap();
    seen.push((p.path.clone(), s.clone()));
    if seen.len() > KEEP { seen.remove(0); }
    Ok(s)
}

/// Ctrl+Alt+M: các ảnh đang chọn nhận màu và ánh sáng của ảnh đang xem, rồi Temp, Tint, Exposure của từng ảnh được bù riêng theo góc máy.
pub fn together() {
    let Some(p) = current() else { return };
    let ids: Vec<u32> = PICKED.peek().iter().copied().filter(|i| *i != p.id).collect();
    if ids.is_empty() { return *NOTE.write() = "Đồng bộ màu: mở ảnh mẫu, rồi chọn thêm các ảnh cần đồng bộ (Ctrl hoặc Shift + bấm)".into() }
    if BUSY.peek().is_some() { return }
    let skip: Vec<String> = ces_core::more::PARTS.iter().map(|q| q.0).filter(|q| !LOOK.contains(q)).map(String::from).collect();
    acts::apply(ids.clone(), "Đồng bộ màu", |old| acts::mixed(old, &p.edit, &skip));
    even(p.id, ids);
}

/// Bù Temp, Tint, Exposure cho các ảnh đã mang thiết lập của ảnh mẫu.
pub fn even(from: u32, ids: Vec<u32>) {
    spawn_forever(async move {
        let list: Vec<u32> = std::iter::once(from).chain(ids).collect();
        let got = RefCell::new(vec![]);
        crew::each(&list, "Đang so màu giữa các ảnh", || true, |id| {
            let got = &got;
            async move {
                let Some(p) = photo(id) else { return };
                if let Some(Ok(s)) = crew::run(move || sample(&p)).await { got.borrow_mut().push((id, s)) }
            }
        }).await;
        let all = got.into_inner();
        let (Some(at), Some(base)) = (all.iter().position(|a| a.0 == from), photo(from).map(|p| p.edit)) else { return *NOTE.write() = "Đồng bộ màu: không đọc được ảnh mẫu".into() };
        let ids: Vec<u32> = all.iter().map(|a| a.0).collect();
        let Some(add) = crew::run(move || sync::align(&all.into_iter().map(|a| a.1).collect::<Vec<_>>(), at)).await else { return };
        for (id, [t, n, ev]) in ids.iter().zip(add).filter(|a| *a.0 != from) {
            change(&[*id], |p| p.step("Đồng bộ màu: bù theo góc máy", Edit { temp: ((base.temp + t) * 10.0).round().clamp(-1000.0, 1000.0) / 10.0, tint: ((base.tint + n) * 10.0).round().clamp(-1000.0, 1000.0) / 10.0, exposure: ((base.exposure + ev) * 100.0).round().clamp(-500.0, 500.0) / 100.0, ..p.edit.clone() }));
        }
        let n = ids.len() - 1;
        crew::refresh(ids).await;
        *NOTE.write() = format!("Đồng bộ màu: {n} ảnh đã khớp với ảnh đang xem");
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn profiles_keep_their_numbers() {
        let p: Profile = serde_json::from_str(BUILTIN).unwrap();
        let t = p.tone().unwrap();
        assert!(p.n_images == 300 && t.all.bands[3].part > 0.05 && t.spread[3][0] > 0.0);
        let q: Profile = serde_json::from_slice(&serde_json::to_vec(&Profile::of("a", &[t.all.clone()])).unwrap()).unwrap();
        assert!((q.tone().unwrap().all.bands[3].hue - t.all.bands[3].hue).abs() < 1e-6);
        assert_eq!(clean(" @a/b:c. "), "abc");
    }
}
