//! Thư viện preset của Develop: có sẵn (assets/preset.json, dựng bằng tools/goi_preset.py) và của người dùng (home()/preset.json).
use crate::{acts, host, model::*};
use ces_core::{more::{at, by_name, rest, Dial::*, BW, COUNT, CROP, CURVE, LENS, LOOK, MORE, OWN, PARTS, SKIN, TRANSFORM}, photo::Edit};
use dioxus::prelude::*;
use serde::{Deserialize, Serialize};
use std::{fs, path::PathBuf, sync::OnceLock};

pub const MY: &str = "Preset của tôi";

#[derive(Clone, PartialEq, Debug, Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Preset {
    pub name: String,
    pub folder: String, // nhóm; rỗng là MY
    pub edit: Vec<f32>, // Edit::pack
    /// Các mục được ghi lên ảnh. Rỗng, preset có sẵn: chỉ những thanh nó có đặt. Rỗng, preset của tôi (lưu từ bản thử cũ): mọi thứ trừ phần của riêng ảnh.
    pub parts: Vec<String>,
    pub pack: String, // bộ tải ở Get more
    #[serde(skip)]
    pub ours: bool,
}

impl Preset {
    /// Tên không lẫn giữa các nhóm.
    pub fn key(&self) -> String {
        if self.folder.is_empty() { self.name.clone() } else { format!("{} · {}", self.folder, self.name) }
    }

    pub fn edit(&self) -> Edit {
        Edit::unpack(&self.edit).unwrap_or_default()
    }

    /// Ảnh sau khi áp preset. Vùng da đang bật mà preset không nói gì về da thì vẫn còn: FULL AUTO bấm trước hay sau đều được.
    pub fn over(&self, old: &Edit) -> Edit {
        let new = self.edit();
        if self.parts.is_empty() && !self.ours {
            let mut e = new.clone();
            e.take(old, &[(SKIN, BW - 1), (BW + 1, 55), LENS[0], TRANSFORM[0], CROP[0], (at(Clean), at(Even))]);
            e.local = old.local.clone();
            return e;
        }
        let mut e = old.clone();
        if self.parts.is_empty() {
            (0..LOOK).chain(MORE..MORE + COUNT).filter(|i| new.get(*i) != rest(*i)).for_each(|i| e.set(i, new.get(i)));
            (0..4).filter(|i| !new.curves[*i].is_empty()).for_each(|i| e.curves[i] = new.curves[i].clone());
        } else {
            PARTS.iter().filter(|p| self.parts.iter().any(|q| q == p.0) && p.0 != "crop" && (p.0 != "skin_tone" || new.skin.amt > 0.0)).for_each(|p| e.take_part(&new, p));
        }
        e
    }
}

/// Dạng của bản 1.x: {tên thanh: số}.
fn of_old(edit: &serde_json::Map<String, serde_json::Value>) -> Edit {
    let mut e = Edit::default();
    for (k, v) in edit {
        let Some(i) = by_name(k) else { continue };
        if let Some(c) = v.as_array() {
            e.curves[i - CURVE] = c.iter().filter_map(|p| Some([p[0].as_f64()? as f32, p[1].as_f64()? as f32])).collect();
        } else if let Some(n) = v.as_f64().or(v.as_bool().map(|b| b as u8 as f64)) {
            e.set(i, n as f32);
        } else if let Some(s) = v.as_str() {
            let list: &[&str] = if k == "profile" { &["color", "vivid", "landscape", "portrait", "neutral", "flat", "mono"] } else { &["highlight", "paint", "color"] };
            e.set(i, list.iter().position(|w| *w == s).map_or(rest(i), |n| n as f32));
        }
    }
    e
}

pub fn builtin() -> &'static [Preset] {
    static ALL: OnceLock<Vec<Preset>> = OnceLock::new();
    ALL.get_or_init(|| {
        #[derive(Deserialize)]
        struct One { name: String, edit: serde_json::Map<String, serde_json::Value>, #[serde(default)] parts: Vec<String> }
        #[derive(Deserialize)]
        struct Group { folder: String, presets: Vec<One> }
        let v: Vec<Group> = serde_json::from_str(include_str!("../assets/preset.json")).expect("preset có sẵn");
        v.into_iter().flat_map(|g| g.presets.into_iter().map(move |p| Preset { name: p.name, folder: g.folder.clone(), edit: of_old(&p.edit).pack(), parts: p.parts, pack: String::new(), ours: true })).collect()
    })
}

fn file() -> PathBuf {
    host::home().join("preset.json")
}

pub static MINE: GlobalSignal<Vec<Preset>> = Signal::global(|| {
    fs::read(file()).ok().and_then(|d| serde_json::from_slice(&d).ok())
        .unwrap_or_else(old)
});

/// Preset lưu từ các bản thử cũ, nằm trong cài đặt.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
fn old() -> Vec<Preset> {
    crate::settings::SETTINGS.peek().presets.iter().map(|(n, e)| Preset { name: n.clone(), edit: e.clone(), ..Default::default() }).collect()
}
#[cfg(any(target_os = "android", target_os = "ios"))]
fn old() -> Vec<Preset> {
    vec![]
}

/// Sửa danh sách preset của tôi rồi ghi ra đĩa.
pub fn tweak(f: impl FnOnce(&mut Vec<Preset>)) {
    let mut v = MINE.write();
    f(&mut v);
    v.sort_by(|a, b| (a.folder.to_lowercase(), a.name.to_lowercase()).cmp(&(b.folder.to_lowercase(), b.name.to_lowercase())));
    let part = file().with_extension("tmp");
    let done = serde_json::to_vec(&*v).map_err(std::io::Error::other).and_then(|d| fs::write(&part, d)).and_then(|_| fs::rename(&part, file()));
    if let Err(e) = done { *NOTE.write() = format!("Chưa ghi được preset: {e}") }
}

/// Thêm preset; trùng cả nhóm lẫn tên mà khác nội dung thì tên có thêm số. -> số preset mới
pub fn add(list: Vec<Preset>) -> usize {
    let mut n = 0;
    tweak(|v| for mut p in list {
        if v.iter().any(|o| o.folder == p.folder && o.edit == p.edit && o.parts == p.parts && (o.name == p.name || o.name.starts_with(&format!("{} ", p.name)))) { continue }
        let (base, mut i) = (p.name.clone(), 1);
        while v.iter().any(|o| o.folder == p.folder && o.name == p.name) { i += 1; p.name = format!("{base} {i}") }
        v.push(p);
        n += 1;
    });
    n
}

/// Preset theo tên đầy đủ, hoặc tên ngắn (cài đặt của các bản thử cũ nhớ tên ngắn).
pub fn find(key: &str) -> Option<Preset> {
    let (a, b) = (builtin(), MINE.peek());
    let all = || a.iter().chain(b.iter());
    all().find(|p| p.key() == key).or_else(|| all().find(|p| p.name == key)).cloned()
}

pub fn apply(ids: Vec<u32>, p: &Preset) {
    acts::apply(ids, &format!("Preset: {}", p.name), |old| p.over(old));
}

/// Các lựa chọn preset của một thẻ select, theo nhóm. now: đang chọn.
#[component]
pub fn Options(#[props(default)] now: String) -> Element {
    let mine = MINE.read();
    let mut groups: Vec<(String, Vec<(String, String)>)> = vec![];
    for p in builtin().iter().chain(mine.iter()) {
        let title = if p.ours { format!("Có sẵn · {}", p.folder) } else if p.folder.is_empty() { MY.into() } else { p.folder.clone() };
        if groups.last().is_none_or(|g| g.0 != title) { groups.push((title, vec![])) }
        groups.last_mut().unwrap().1.push((p.key(), p.name.clone()));
    }
    let now = find(&now).map(|p| p.key()).filter(|_| !now.is_empty()).unwrap_or_default();
    rsx! { for (g, list) in groups { optgroup { key: "{g}", label: "{g}", for (k, n) in list { option { key: "{k}", value: "{k}", selected: k == now, "{n}" } } } } }
}

/// Các mục chọn sẵn khi tạo preset.
pub fn usual_skip() -> Vec<String> {
    OWN.map(String::from).to_vec()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_preset_only_touches_its_own_parts() {
        let all = builtin();
        assert!(all.len() > 35 && all.iter().all(|p| p.edit() != Edit::default()), "{}", all.len());
        let old = Edit { exposure: 1.2, temp: -8.0, vibrance: 3.0, ..Default::default() };
        let warm = all.iter().find(|p| p.name == "Ấm áp").unwrap().over(&old);
        assert_eq!((warm.exposure, warm.temp, warm.vibrance), (1.2, 15.0, 10.0), "preset có sẵn không đụng tới Exposure mà AI vừa đặt");
        let p = Preset { edit: Edit { exposure: 0.3, contrast: 20.0, ..Default::default() }.pack(), parts: vec!["contrast".into(), "wb".into()], ..Default::default() };
        let e = p.over(&old);
        assert_eq!((e.exposure, e.temp, e.contrast), (1.2, 0.0, 20.0));
        let bw = all.iter().find(|p| p.name == "Phim cổ").unwrap().over(&old);
        assert!(bw.bw && bw[ShadowSat] == 12.0 && bw.exposure == 1.2);
    }
}
