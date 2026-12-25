//! Thói quen của người dùng: ghi nhớ họ chỉnh lại số của AI ra sao để Auto lần sau làm sẵn. Công thức ở ces_core::habit; file cùng dạng
//! với presets/ai_style.json của bản 1.x nên hai bản đọc được của nhau.
//!
//! Auto đặt số xong gọi put(). Người dùng kéo thanh thì đi qua hand(). Họ làm xong (sang ảnh khác, chạy Auto tiếp, xuất, mở lại app) thì
//! learn() so hai bên. Chỉ học khi biết chắc họ kéo từ số của AI: lùi về trước, bỏ chỉnh, preset, dán từ ảnh khác không tính. Ảnh giữ
//! nguyên số của AI mà họ đã xem kỹ hoặc đem xuất thì tính là đồng ý, để sửa 5 tấm trong 200 tấm không thành "tấm nào cũng cần sửa".
use crate::{crew, host, model::*};
use base64::{engine::general_purpose::STANDARD, Engine};
use ces_core::habit::{self, pulls, Pull, Sample, FORMULA, MAX_SAMPLES};
use dioxus::{core::spawn_forever, prelude::*};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{collections::HashMap, fs, path::{Path, PathBuf}, sync::{Arc, Mutex}, time::{Duration, Instant, SystemTime, UNIX_EPOCH}};

const KEYS: [&str; 7] = ["exposure", "contrast", "highlights", "shadows", "whites", "blacks", "vibrance"];
const LOOKED: Duration = Duration::from_millis(1500); // xem một ảnh lâu hơn thế mà không chỉnh gì là đã ưng
const STEPS: usize = 12;
const AT_ONCE: usize = 40; // một lượt học tối đa chừng này ảnh sửa và chừng này ảnh giữ nguyên, lấy đều

/// AI đã đặt gì cho một ảnh, và người dùng đã kéo tới đâu.
#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Put {
    v: u32,
    t: Pull,
    own: Pull,
    bw: bool,
    by: Vec<Pull>,
    told: Option<Pull>, // đã học tới số này
    id: u64,            // mẫu của ảnh này trong bộ nhớ, 0: chưa có
    #[serde(skip)]
    ask: bool,
}

#[derive(Clone, Default)]
pub struct Memory {
    pub off: bool,       // không học thêm
    pub idle: bool,      // không cộng vào kết quả
    pub samples: Arc<Vec<Sample>>,
    old: Vec<Value>,     // mẫu của công thức cũ: giữ trong file, không dùng
}

pub static MEMORY: GlobalSignal<Memory> = Signal::global(|| read(&place()).unwrap_or_default());
/// Đặc trưng cảnh của các ảnh Auto đã chạy trong lần mở app này.
static LOOKS: Mutex<Option<HashMap<u32, Vec<i8>>>> = Mutex::new(None);
/// Ảnh đang xem, từ lúc nào.
static SINCE: Mutex<Option<(u32, Instant)>> = Mutex::new(None);

fn place() -> PathBuf {
    host::home().join("ai_style.json")
}

// ------------------------------------------------------------ file
fn read(f: &Path) -> Option<Memory> {
    let raw = fs::read(f).ok()?;
    let Ok(d) = serde_json::from_slice::<Value>(&raw) else {
        let _ = fs::rename(f, f.with_extension("json.hong")); // file hỏng: cất riêng, không ghi đè mất
        return None;
    };
    let one = |s: &Value| -> Option<Sample> {
        (s["v"] == FORMULA).then_some(())?;
        let look = STANDARD.decode(s["e"].as_str()?).ok()?.into_iter().map(|b| b as i8).collect();
        let want = KEYS.map(|k| s["s"][k].as_f64().unwrap_or(0.0) as f32);
        want.iter().all(|v| v.is_finite()).then(|| Sample { id: s["id"].as_u64().unwrap_or(0), look, want, weight: s["w"].as_f64().unwrap_or(1.0) as f32, name: s["n"].as_str().unwrap_or("").into() })
    };
    let (mut samples, mut old) = (vec![], d["old"].as_array().cloned().unwrap_or_default());
    for s in d["samples"].as_array().into_iter().flatten() {
        match one(s) { Some(s) => samples.push(s), None => old.push(s.clone()) }
    }
    samples.drain(..samples.len().saturating_sub(MAX_SAMPLES));
    old.truncate(MAX_SAMPLES);
    Some(Memory { off: d["enabled"] == false, idle: d["apply"] == false, samples: Arc::new(samples), old })
}

fn write(f: &Path, m: &Memory) -> std::io::Result<()> {
    let samples: Vec<Value> = m.samples.iter().map(|s| {
        let look: Vec<u8> = s.look.iter().map(|v| *v as u8).collect();
        let pulls: serde_json::Map<String, Value> = KEYS.iter().zip(s.want).filter(|(_, v)| *v != 0.0).map(|(k, v)| (k.to_string(), json!((v as f64 * 100.0).round() / 100.0))).collect();
        json!({ "v": FORMULA, "id": s.id, "t": 0, "e": STANDARD.encode(look), "s": pulls, "w": s.weight, "n": s.name })
    }).collect();
    let tmp = f.with_extension("tmp");
    fs::write(&tmp, json!({ "version": 2, "enabled": !m.off, "apply": !m.idle, "samples": samples, "old": m.old }).to_string())?;
    fs::rename(tmp, f)
}

pub fn save() {
    let m = MEMORY.peek().clone();
    std::thread::spawn(move || {
        static ONE: Mutex<()> = Mutex::new(());
        let _one = ONE.lock();
        let _ = write(&place(), &m);
    });
}

/// Thêm các mẫu từ một file (của bản 1.x hoặc của người khác). -> số mẫu nhận thêm
#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub fn import(f: &Path) -> Option<usize> {
    let raw = f.with_extension("ces_doc"); // đọc bản chép: file hỏng cũng không bị đổi tên
    fs::copy(f, &raw).ok()?;
    let got = read(&raw);
    let _ = fs::remove_file(&raw);
    let got = got?;
    let mut m = MEMORY.write();
    let mut all = m.samples.to_vec();
    let new: Vec<Sample> = got.samples.iter().filter(|s| s.id == 0 || !all.iter().any(|a| a.id == s.id)).cloned().collect();
    all.extend(new.iter().cloned());
    all.drain(..all.len().saturating_sub(MAX_SAMPLES));
    m.samples = Arc::new(all);
    drop(m);
    save();
    Some(new.len())
}

pub fn forget() {
    let mut m = MEMORY.write();
    (m.samples, m.old) = (Default::default(), vec![]);
    drop(m);
    save();
}

/// Các mẫu dùng cho lần Auto này.
pub fn known() -> Arc<Vec<Sample>> {
    let m = MEMORY.peek();
    if m.idle { Default::default() } else { m.samples.clone() }
}

// ------------------------------------------------------------ theo dõi
/// Mở thư mục khác trên máy tính: số thứ tự ảnh dùng lại từ đầu.
pub fn new_folder() {
    *LOOKS.lock().unwrap() = None;
    *SINCE.lock().unwrap() = None;
}

/// AI vừa đặt xong các thanh của ảnh này.
pub fn put(id: u32, own: Pull, look: Option<Vec<i8>>, ask: bool) {
    if let Some(l) = look {
        LOOKS.lock().unwrap().get_or_insert_default().insert(id, l);
    }
    change(&[id], |p| p.ai = Some(Put { v: FORMULA, t: pulls(&p.edit), own, bw: p.edit.bw, ask, ..Default::default() }));
}

/// Bọc quanh một lần người dùng tự kéo thanh của các ảnh này.
pub fn hand(ids: &[u32], f: impl FnOnce()) {
    let follow: Vec<(u32, Pull)> = PHOTOS.peek().iter().filter(|p| ids.contains(&p.id)).filter_map(|p| {
        let (ai, now) = (p.ai.as_ref()?, pulls(&p.edit));
        (ai.v == FORMULA && (now == ai.t || ai.by.contains(&now))).then_some((p.id, now)) // đang ở số của AI, hoặc số họ đã kéo từ đó
    }).collect();
    f();
    for (id, before) in follow {
        change(&[id], |p| {
            let now = pulls(&p.edit);
            if let Some(ai) = p.ai.as_mut().filter(|_| now != before) {
                ai.by.push(now);
                let extra = ai.by.len().saturating_sub(STEPS);
                ai.by.drain(..extra);
            }
        });
    }
}

/// Ảnh đang xem vừa đổi (None: về lưới).
pub fn moved(now: Option<u32>) {
    let old = {
        let mut s = SINCE.lock().unwrap();
        if s.map(|s| s.0) == now {
            return;
        }
        std::mem::replace(&mut *s, now.map(|n| (n, Instant::now())))
    };
    if let Some((id, since)) = old {
        let ask = PHOTOS.peek().iter().any(|p| p.id == id && p.ai.as_ref().is_some_and(|a| a.ask));
        learn(&[id], if ask || since.elapsed() >= LOOKED { 0.5 } else { 0.0 });
    }
}

// ------------------------------------------------------------ học
/// Học mọi ảnh đã kéo lại mà chưa học.
pub fn flush() {
    let ids: Vec<u32> = PHOTOS.peek().iter().filter(|p| p.ai.as_ref().is_some_and(|a| !a.by.is_empty())).map(|p| p.id).collect();
    learn(&ids, 0.0);
}

/// agree: ảnh còn nguyên số của AI thì tính là đồng ý, nặng chừng này; 0 thì bỏ qua.
pub fn learn(ids: &[u32], agree: f32) {
    if MEMORY.peek().off {
        return;
    }
    let (mut fixed, mut same) = (vec![], vec![]);
    for p in PHOTOS.peek().iter().filter(|p| ids.contains(&p.id)) {
        let (Some(ai), now) = (&p.ai, pulls(&p.edit)) else { continue };
        if ai.v != FORMULA || ai.told == Some(now) || ai.bw != p.edit.bw {
            continue;
        }
        if now == ai.t {
            same.extend((agree > 0.0).then_some((p.id, now, agree)));
        } else if ai.by.contains(&now) {
            fixed.push((p.id, now, 1.0));
        }
    }
    let told: Vec<(u32, Pull)> = fixed.iter().chain(&same).map(|t| (t.0, t.1)).collect();
    if told.is_empty() {
        return;
    }
    for (id, now) in told {
        change(&[id], |p| if let Some(a) = p.ai.as_mut() { a.told = Some(now) });
    }
    let some = |v: Vec<(u32, Pull, f32)>| -> Vec<(u32, Pull, f32)> { let n = v.len(); if n <= AT_ONCE { v } else { (0..AT_ONCE).map(|i| v[i * n / AT_ONCE]).collect() } };
    let todo: Vec<_> = some(fixed).into_iter().chain(some(same)).collect();
    let lost: Vec<u32> = { let l = LOOKS.lock().unwrap(); todo.iter().map(|t| t.0).filter(|id| !l.as_ref().is_some_and(|l| l.contains_key(id))).collect() };
    if lost.is_empty() {
        return add(todo);
    }
    // ảnh được Auto chỉnh từ lần mở app trước: nhận lại cảnh
    let kin = photos_kin();
    spawn_forever(async move {
        for id in lost {
            let Some(p) = photo(id) else { continue };
            if let Some(Ok(l)) = crew::run(move || crew::scene(&p)).await {
                if photos_kin() == kin {
                    LOOKS.lock().unwrap().get_or_insert_default().insert(id, l);
                }
            }
        }
        if photos_kin() == kin {
            add(todo);
        }
    });
}

/// Dấu của thư mục đang mở, để việc nền của thư mục cũ không ghi nhầm vào ảnh của thư mục mới.
fn photos_kin() -> Option<String> {
    PHOTOS.peek().first().map(|p| if p.path.is_empty() { String::new() } else { Path::new(&p.path).parent().map_or(String::new(), |d| d.to_string_lossy().into()) })
}

fn add(todo: Vec<(u32, Pull, f32)>) {
    let mut all = MEMORY.peek().samples.to_vec();
    let mut names = vec![];
    for (id, now, w) in todo {
        let (Some(p), Some(look)) = (photo(id), LOOKS.lock().unwrap().as_ref().and_then(|l| l.get(&id).cloned())) else { continue };
        let Some(ai) = &p.ai else { continue };
        // dưới 2^53 để bản 1.x và JSON đọc đúng
        let me = if ai.id > 0 { ai.id } else { (SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_micros() as u64) + id as u64) & ((1 << 52) - 1) };
        let Some(s) = habit::sample(me, look, &ai.t, &ai.own, &now, w, &p.name) else { continue };
        all.retain(|a| a.id != me);
        all.push(s);
        change(&[id], |p| if let Some(a) = p.ai.as_mut() { a.id = me });
        if now != ai.t {
            names.push(p.name);
        }
    }
    all.drain(..all.len().saturating_sub(MAX_SAMPLES));
    let n = all.len();
    MEMORY.write().samples = Arc::new(all);
    save();
    if let (Some(name), true) = (names.first(), BUSY.peek().is_none()) {
        *NOTE.write() = if names.len() == 1 { format!("AI đã nhớ cách bạn chỉnh {name} (đã học {n} ảnh)") } else { format!("AI đã nhớ cách bạn chỉnh {} ảnh (đã học {n})", names.len()) };
    }
}

// ------------------------------------------------------------ cho người dùng xem và bật tắt
#[component]
pub fn Habits() -> Element {
    let mut sure = use_signal(|| false);
    let m = MEMORY.read();
    let n = m.samples.len();
    let (usual, moved) = habit::usual(&m.samples);
    let told = habit::told(&usual);
    let set = |f: fn(&mut Memory, bool)| move |e: FormEvent| { f(&mut MEMORY.write(), !e.checked()); save() };
    rsx! {
        div { class: "habits",
            p {
                if n == 0 { "Chưa học được gì. Chạy FULL AUTO hoặc AI Auto Tone rồi kéo lại thanh theo ý bạn, AI sẽ nhớ và lần sau làm sẵn." }
                else { "Đã học {n} ảnh: {moved} ảnh bạn chỉnh thêm, {n - moved} ảnh giữ nguyên. " if told.is_empty() { "Nhìn chung bạn giữ gần như nguyên số của AI." } else { "Bạn thường kéo thêm: {told}. Mỗi loại cảnh có thói quen riêng." } }
            }
            label { input { r#type: "checkbox", checked: !m.off, onchange: set(|m, no| m.off = no) } "Học từ chỉnh sửa của tôi" }
            label { input { r#type: "checkbox", checked: !m.idle, onchange: set(|m, no| m.idle = no) } "Cộng thói quen vào Auto" }
            if n > 0 {
                button { onclick: move |_| if sure() { forget(); sure.set(false) } else { sure.set(true) }, if sure() { "Bấm lần nữa để quên {n} ảnh đã học" } else { "Quên hết" } }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn memory_file_round_trip_and_broken_file_is_kept() {
        let f = std::env::temp_dir().join("ces_thu_thoi_quen.json");
        let s = Sample { id: 7, look: vec![-127, 0, 5], want: [0.35, 0.0, -8.0, 0.0, 0.0, 0.0, 3.0], weight: 0.5, name: "a.jpg".into() };
        write(&f, &Memory { idle: true, samples: Arc::new(vec![s.clone()]), old: vec![json!({ "d": 1 })], ..Default::default() }).unwrap();
        let m = read(&f).unwrap();
        assert!(m.idle && !m.off && *m.samples == [s] && m.old.len() == 1);
        fs::write(&f, b"{\"samples\": [").unwrap();
        assert!(read(&f).is_none() && f.with_extension("json.hong").exists() && !f.exists());
    }

    /// File do bản 1.x ghi: CES_FILE_1X=ai_style.json cargo test --release ban_1x -- --nocapture
    #[test]
    fn ban_1x() {
        let Ok(f) = std::env::var("CES_FILE_1X") else { return };
        let m = read(Path::new(&f)).unwrap();
        println!("{} mẫu, {} mẫu cũ, thường kéo: {}", m.samples.len(), m.old.len(), habit::told(&habit::usual(&m.samples).0));
        for s in m.samples.iter() {
            let look: Vec<f32> = s.look.iter().map(|v| *v as f32).collect();
            println!("{} {:?}", s.name, habit::predict(&m.samples, &look));
        }
    }
}
