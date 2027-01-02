//! Công việc đã làm ở bản 1.x: thiết lập chỉnh màu dạng {tên thanh: số}, và sổ <thư mục ảnh>/.autoedit/catalog.json (autoedit/library/catalog.py). Chỉ đọc.
use ces_core::{local::{self, Eye, Join, Kind, Mask, Part, Spot, Stroke}, more::{by_name, rest, Dial::*, CURVE, SWITCHES}, photo::Edit, shape::{Own, Push, BRUSHES}};
use serde_json::{Map, Value};

type Old = Map<String, Value>;

fn num(m: &Value, k: &str, rest: f32) -> f32 {
    m.get(k).and_then(|v| v.as_f64().or(v.as_bool().map(|b| b as u8 as f64))).map_or(rest, |n| n as f32)
}

fn text<'a>(m: &'a Value, k: &str) -> &'a str {
    m.get(k).and_then(Value::as_str).unwrap_or("")
}

fn list<'a>(m: &'a Value, k: &str) -> &'a [Value] {
    m.get(k).and_then(Value::as_array).map_or(&[], |v| v)
}

fn points(v: &[Value]) -> Vec<[f32; 2]> {
    v.iter().filter_map(|p| Some([p.get(0)?.as_f64()? as f32, p.get(1)?.as_f64()? as f32])).collect()
}

const SHAPE: [&str; 13] = ["sh_face", "sh_jaw", "sh_chin", "sh_eyes", "sh_nose", "sh_head", "sh_slim", "sh_waist", "sh_hips", "sh_shoulders", "sh_arms", "sh_legs", "sh_height"];
const ADJ: [&str; local::ADJ] = ["exposure", "contrast", "highlights", "shadows", "whites", "blacks", "temp", "tint", "hue", "saturation", "texture", "clarity", "dehaze", "sharpness", "noise", "color_h", "color_s"];
/// Loại vùng chọn, theo thứ tự local::KINDS, và các số của nó (tên, mức khi thiếu).
const KINDS: [(&str, &[(&str, f32)]); 10] = {
    const AI: &[(&str, f32)] = &[("shift", 0.0), ("feather", 0.0)];
    [("linear", &[("x0", 0.0), ("y0", 0.0), ("x1", 0.0), ("y1", 0.0)]), ("radial", &[("cx", 0.5), ("cy", 0.5), ("rx", 0.2), ("ry", 0.2), ("angle", 0.0), ("feather", 50.0)]),
     ("lum_range", &[("lo", 0.0), ("hi", 100.0), ("smooth", 50.0)]), ("color_range", &[("a", 0.0), ("b", 0.0), ("tol", 50.0)]), ("brush", &[]),
     ("subject", AI), ("background", AI), ("skin", AI), ("teeth", AI), ("sky", AI)]
};

fn part(p: &Value) -> Option<Part> {
    let k = KINDS.iter().position(|k| k.0 == text(p, "type"))?;
    let mut o = Part::new(local::KINDS[k]);
    o.q = [0.0; 6];
    KINDS[k].1.iter().zip(&mut o.q).for_each(|((name, rest), q)| *q = num(p, name, *rest));
    o.join = match text(p, "mode") { "sub" => Join::Sub, "intersect" => Join::Cross, _ => Join::Add };
    o.invert = num(p, "invert", 0.0) > 0.0;
    if o.kind == Kind::Brush {
        o.strokes = list(p, "strokes").iter().map(|s| Stroke { size: num(s, "size", 0.03), feather: num(s, "feather", 50.0), flow: num(s, "flow", 100.0), density: num(s, "density", 100.0), erase: num(s, "erase", 0.0) > 0.0, pts: points(list(s, "pts")) }).collect();
    }
    Some(o)
}

/// Thiết lập của một ảnh hay một preset. lut: số của bảng màu mà Profile "lut:<mã>" chỉ tới.
pub fn edit(m: &Old, lut: impl Fn(&str) -> Option<u32>) -> Edit {
    let (mut e, all) = (Edit::default(), Value::Object(m.clone()));
    let all = &all;
    for (k, v) in m.iter().filter(|(k, _)| *k != "off") {
        let Some(i) = by_name(k) else { continue };
        if let Some(c) = v.as_array().filter(|_| (CURVE..CURVE + 4).contains(&i)) {
            e.curves[i - CURVE] = points(c);
        } else if let Some(s) = v.as_str() {
            let names: &[&str] = match k.as_str() {
                "profile" => &["color", "vivid", "landscape", "portrait", "neutral", "flat", "mono"],
                "upright" => &["off", "auto", "guided", "level", "vertical", "full"],
                _ => &["highlight", "paint", "color"],
            };
            let n = if s.starts_with("lut:") { lut(s).map(|n| n as f32) } else { names.iter().position(|w| *w == s).map(|n| n as f32) };
            e.set(i, n.unwrap_or(rest(i)));
        } else {
            e.set(i, num(all, k, rest(i)));
        }
    }
    e.skin.amt = num(all, "skin_amt", 0.0);
    e.skin.look = ["natural", "beauty", "bright"].iter().position(|l| *l == text(all, "skin_look")).unwrap_or(0) as u8;
    (e.skin.light, e.skin.pink, e.skin.sat) = (num(all, "skin_light", 0.0), num(all, "skin_pink", 0.0), num(all, "skin_sat", 0.0));
    let r = &mut e.retouch;
    for (o, k) in [(&mut r.heal, "rt_heal"), (&mut r.sens, "rt_heal_sens"), (&mut r.size, "rt_heal_size"), (&mut r.even, "rt_db"), (&mut r.patch, "rt_db_size"), (&mut r.tint, "rt_color"),
        (&mut r.form, "rt_vol"), (&mut r.high, "rt_vol_hi"), (&mut r.low, "rt_vol_sh"), (&mut r.teeth, "rt_teeth"), (&mut r.shine, "rt_teeth_light")] { *o = num(all, k, *o) }
    (r.mole, r.body) = (num(all, "rt_mole", 1.0) > 0.0, num(all, "rt_body", 0.0) > 0.0);
    // mục đang tắt bằng công tắc
    let mut off = 0u32;
    for g in list(all, "off").iter().filter_map(Value::as_str) {
        if let Some(i) = SWITCHES.iter().position(|s| s.0 == g) { off |= 1 << i }
        if let Some(i) = ["rt_heal", "rt_db", "rt_vol", "rt_teeth"].iter().position(|t| *t == g) { e.retouch.off |= 1 << i }
    }
    e[Off] = off as f32;
    let marks = |k: &str| list(all, k).iter().filter_map(|m| Some((by_name(m.get(0)?.as_str()?).filter(|i| *i < 36)? as u8, m.get(1)?.as_f64()? as f32, m.get(2)?.as_f64()? as f32))).collect();
    if m.get("auto").and_then(Value::as_bool) == Some(true) {
        e[ces_core::more::Dial::Cast] = if m.get("preset").and_then(Value::as_str) == Some("@san_co_dem") { 2.0 } else { 1.0 };
    }
    (e.auto_mix, e.auto_lum) = (marks("auto_mix"), marks("auto_lum"));
    let l = &mut e.local;
    l.spots = list(all, "spots").iter().map(|s| Spot { at: [num(s, "x", 0.5), num(s, "y", 0.5)], from: [num(s, "sx", 0.5), num(s, "sy", 0.5)], r: num(s, "r", 0.01), heal: text(s, "mode") != "clone", feather: num(s, "feather", 50.0), opacity: num(s, "opacity", 100.0) }).collect();
    l.eyes = list(all, "redeye").iter().map(|e| Eye { at: [num(e, "x", 0.5), num(e, "y", 0.5)], r: [num(e, "rx", 0.01), num(e, "ry", 0.01)], pupil: num(e, "pupil", 50.0), darken: num(e, "darken", 50.0) }).collect();
    l.masks = list(all, "masks").iter().enumerate().map(|(i, m)| Mask {
        name: Some(text(m, "name")).filter(|n| !n.is_empty()).map_or_else(|| format!("Mask {}", i + 1), String::from),
        on: num(m, "on", 1.0) > 0.0, invert: num(m, "invert", 0.0) > 0.0, amount: num(m, "amount", 100.0),
        parts: list(m, "parts").iter().filter_map(part).collect(), adj: ADJ.map(|k| m.get("adj").map_or(0.0, |a| num(a, k, 0.0))),
    }).collect();
    l.shape.all = SHAPE.map(|k| num(all, k, 0.0));
    l.shape.own = list(all, "shape_who").iter().filter_map(|o| Some(Own { at: *points(&[o.get("at")?.clone()]).first()?, v: SHAPE.map(|k| o.get(k).map(|_| num(o, k, 0.0))) })).collect();
    l.shape.push = list(all, "shape_push").iter().filter_map(|s| Some(Push { how: BRUSHES[["push", "shrink", "grow", "restore"].iter().position(|b| *b == text(s, "mode"))?], r: num(s, "r", 0.05), k: num(s, "k", 50.0), pts: points(list(s, "pts")) })).collect();
    e
}

#[cfg(not(any(target_os = "android", target_os = "ios")))]
pub use book::{Books, touched};

/// Sổ của bản 1.x nằm trong các thư mục ảnh.
#[cfg(not(any(target_os = "android", target_os = "ios")))]
mod book {
    use super::*;
    use crate::{model::*, pics};
    use ces_core::lut::Lut;
    use serde::Deserialize;
    use std::{collections::{BTreeMap, HashMap, HashSet}, io::Read, path::{Path, PathBuf}, sync::{Arc, Mutex}};

    #[derive(Deserialize, Default, Debug)]
    #[serde(default)]
    struct Snap { n: String, e: Option<Old>, c: Option<[f32; 4]> }

    #[derive(Deserialize, Default, Debug)]
    #[serde(default)]
    struct Extra { snaps: Vec<Snap>, quick: bool, cols: Vec<String>, group: Option<String>, stack_top: bool, stale: bool }

    #[derive(Deserialize, Default, Debug)]
    #[serde(default)]
    struct Item { name: String, rating: u8, tag: bool, color: u8, reject: bool, auto_reject: bool, crop: Option<[f32; 4]>, auto_crop: Option<[f32; 4]>, export_path: String, edit: Option<Old>, extra: Extra }

    impl Item {
        fn worked(&self) -> bool {
            self.tag || self.rating > 0 || self.color > 0 || self.reject || self.auto_reject || self.crop.is_some() || !self.export_path.is_empty() || self.edit.as_ref().is_some_and(|e| !e.is_empty())
                || !self.extra.snaps.is_empty() || self.extra.quick || !self.extra.cols.is_empty() || self.extra.group.is_some()
        }
        /// Trước 1.4.0 có "crop gợi ý" bật riêng cho từng ảnh: bản 1.x sau này giữ khung đó, ở đây cũng vậy.
        fn frame(&self) -> Option<[f32; 4]> {
            self.crop.or_else(|| self.auto_crop.filter(|_| self.edit.as_ref().and_then(|e| e.get("auto_crop")?.as_bool()) == Some(true)))
        }
    }

    /// Mọi sổ 1.x liên quan tới các ảnh của một thư mục: đường dẫn ảnh -> việc đã làm.
    #[derive(Default)]
    pub struct Books {
        by: HashMap<PathBuf, Arc<Item>>,
        /// Máy chụp RAW + JPG: bản 1.x hiện tấm RAW, bản này hiện tấm JPG. Tìm theo đường dẫn không đuôi, chữ thường.
        raw: HashMap<String, Arc<Item>>,
        piles: Mutex<BTreeMap<(PathBuf, String), u32>>,
        last: u32, // số stack lớn nhất đang có ở bản này
    }

    /// Một ảnh trong sổ. Chỗ ghi null thì coi như không có, kẻo cả ảnh bị bỏ qua vì một mục trống.
    fn item(mut v: Value) -> Option<Item> {
        fn full(v: &mut Value) {
            if let Value::Object(m) = v { m.retain(|_, v| { full(v); !v.is_null() }) }
        }
        full(&mut v);
        serde_json::from_value(v).ok()
    }

    fn stem(p: &Path) -> String {
        p.with_extension("").to_string_lossy().to_lowercase()
    }

    impl Books {
        /// Tìm sổ ở thư mục của từng ảnh và mọi thư mục mẹ: bản 1.x có thể đã mở thư mục cha, hay từng thư mục con. None: không có sổ nào.
        pub fn find<'a>(photos: impl Iterator<Item = &'a Photo>) -> Option<Books> {
            let (mut dirs, mut o): (HashSet<PathBuf>, Books) = Default::default();
            for p in photos {
                if p.pile < TEAMS { o.last = o.last.max(p.pile) }
                for d in Path::new(&p.path).ancestors().skip(1) {
                    if !dirs.insert(d.to_path_buf()) { break }
                }
            }
            let mut found: Vec<(f64, PathBuf, Vec<Value>)> = dirs.into_iter().filter_map(|d| {
                let mut v: Value = serde_json::from_slice(&std::fs::read(d.join(".autoedit").join("catalog.json")).ok()?).ok()?;
                let items = match v.get_mut("items")?.take() { Value::Array(a) => a, _ => return None };
                Some((v.get("saved").and_then(Value::as_f64).unwrap_or(0.0), d, items))
            }).collect();
            found.sort_by(|a, b| a.0.total_cmp(&b.0)); // một ảnh có trong hai sổ thì lấy sổ ghi sau
            for (_, dir, items) in &mut found {
                for i in items.drain(..).filter_map(item).filter(Item::worked) {
                    let (path, i) = (dir.join(i.name.replace('\\', "/")), Arc::new(i));
                    if path.extension().is_some_and(|e| pics::is_raw(&e.to_string_lossy().to_lowercase())) { o.raw.insert(stem(&path), i.clone()); }
                    o.by.insert(path, i);
                }
            }
            (!found.is_empty()).then_some(o)
        }

        /// Đưa việc đã làm ở bản 1.x vào ảnh. -> None: ảnh này không có gì; Some(true): có phần bản này không làm lại được (Preset màu, bảng màu đã mất).
        pub fn give(&self, p: &mut Photo) -> Option<bool> {
            let path = PathBuf::from(&p.path);
            let i = self.by.get(&path).or_else(|| self.raw.get(&stem(&path)).filter(|_| matches!(p.ext.as_str(), "jpg" | "jpeg")))?;
            p.flag = if i.reject || i.auto_reject && !i.tag { Flag::Reject } else if i.tag { Flag::Tag } else { Flag::None };
            (p.stars, p.label) = (i.rating.min(5), i.color.min(5));
            let build = |e: &Option<Old>, crop: Option<[f32; 4]>| {
                let mut e = e.as_ref().map(|e| edit(e, lut)).unwrap_or_default();
                e.set_crop(crop);
                e
            };
            let e = build(&i.edit, i.frame());
            if e != p.edit { p.step("Từ bản 1.x", e) }
            // Snapshots, bộ sưu tập, stack đã có ở bản này thì giữ, chỉ cộng thêm
            for s in i.extra.snaps.iter().map(|s| (s.n.clone(), build(&s.e, s.c))) { if !p.snaps.contains(&s) { p.snaps.push(s) } }
            for c in &i.extra.cols { if !p.cols.contains(c) { p.cols.push(c.clone()) } }
            p.quick |= i.extra.quick;
            p.sent = if i.export_path.is_empty() || i.extra.stale { 0 } else { p.mark() };
            if let Some(g) = i.extra.group.as_ref().filter(|_| p.pile == 0) {
                let mut all = self.piles.lock().unwrap();
                let next = self.last + all.len() as u32 + 1;
                (p.pile, p.head) = (*all.entry((path.parent().unwrap_or(&path).to_path_buf(), g.clone())).or_insert(next), i.extra.stack_top);
            }
            let old = i.edit.as_ref();
            Some(old.is_some_and(|e| e.get("profile").and_then(Value::as_str).is_some_and(|k| k.starts_with("lut:") && lut(k).is_none())
                || e.get("auto").and_then(Value::as_bool) == Some(true) && e.get("preset").and_then(Value::as_str).is_some_and(|k| !k.starts_with('@')))) // Preset màu tự đo
        }
    }

    /// Ảnh đã được người dùng làm gì đó ở bản này.
    pub fn touched(p: &Photo) -> bool {
        p.flag != Flag::None || p.stars > 0 || p.label > 0 || p.spare || !p.edit.is_plain() || !p.snaps.is_empty() || p.sent > 0 || p.quick || p.pile > 0 || !p.cols.is_empty()
    }

    /// Bảng màu của preset Lightroom mà bản 1.x cất cạnh app: presets/profiles/<mã>.npz -> số của bảng trong bản này.
    /// shortcut: chỉ tìm ở nơi bộ cài 1.x đặt app; ai cài chỗ khác hay dùng Lite thì ảnh giữ màu Profile gốc, và app báo số ảnh đó. Đọc khoá Uninstall trong registry nếu có người cần.
    fn lut(key: &str) -> Option<u32> {
        static SEEN: Mutex<BTreeMap<String, Option<u32>>> = Mutex::new(BTreeMap::new());
        let id = key.strip_prefix("lut:").filter(|k| !k.is_empty() && k.bytes().all(|b| b.is_ascii_hexdigit()))?;
        *SEEN.lock().unwrap().entry(id.into()).or_insert_with(|| {
            let home = std::env::var_os("LOCALAPPDATA").map(PathBuf::from).or_else(|| Some(PathBuf::from(std::env::var_os("HOME")?).join(if cfg!(target_os = "macos") { "Library/Application Support" } else { ".local/share" })))?;
            read_lut(&home.join("CES Studio").join("presets").join("profiles").join(format!("{id}.npz")))?.keep().ok()
        })
    }

    fn read_lut(file: &Path) -> Option<Lut> {
        let mut z = zip::ZipArchive::new(std::fs::File::open(file).ok()?).ok()?;
        // .npy: 6 byte tên, 2 byte phiên bản, độ dài phần đầu, phần đầu {'descr', 'fortran_order', 'shape'}, rồi số liệu
        let mut get = |name: &str| -> Option<(String, Vec<u8>)> {
            let mut d = vec![];
            z.by_name(name).ok()?.take(4 << 20).read_to_end(&mut d).ok()?;
            let n = u16::from_le_bytes(d.get(8..10)?.try_into().ok()?) as usize;
            let body = d.get(10 + n..)?.to_vec();
            Some((String::from_utf8_lossy(d.get(10..10 + n)?).into(), body))
        };
        let (head, t) = get("table.npy")?;
        let n: usize = head.split_once("'shape': (")?.1.split(',').next()?.trim().parse().ok()?;
        if !head.contains("'<u2'") || !(2..=65).contains(&n) || t.len() != n * n * n * 6 { return None }
        let amount: Vec<f64> = get("amount.npy")?.1.chunks_exact(8).map(|b| f64::from_le_bytes(b.try_into().unwrap())).collect();
        let name = get("name.npy")?.1.chunks_exact(4).filter_map(|b| char::from_u32(u32::from_le_bytes(b.try_into().unwrap()))).filter(|c| *c != '\0').collect();
        let &[lo, hi] = amount.as_slice() else { return None };
        Some(Lut { n, t: t.chunks_exact(2).map(|b| u16::from_le_bytes([b[0], b[1]])).collect(), lo: lo as f32, hi: hi as f32, name })
    }

    #[cfg(test)]
    mod tests {
        use super::*;

        #[test]
        fn work_from_1x_lands_on_the_right_photo() {
            let top = std::env::temp_dir().join("ces_thu_1x");
            let _ = std::fs::remove_dir_all(&top);
            std::fs::create_dir_all(top.join("CamA").join(".autoedit")).unwrap();
            std::fs::create_dir_all(top.join(".autoedit")).unwrap();
            let put = |d: &Path, s: &str| std::fs::write(d.join(".autoedit").join("catalog.json"), s).unwrap();
            put(&top, r#"{"saved": 2.5, "version": 2, "ignored": [], "items": [
                {"path": "E:\\cu\\CamA\\1.JPG", "name": "CamA\\1.JPG", "rating": 4, "tag": true, "color": 2, "crop": [0.1, 0.2, 0.5, 0.6], "export_path": "x.jpg", "edit": {"exposure": 0.5, "auto": true, "preset": "Sân nhà"}, "extra": {"cols": ["Bìa"], "quick": true, "group": "a", "stack_top": true, "snaps": [{"n": "đậm", "e": {"contrast": 20}, "c": null, "t": 1}], "hist": [1]}},
                {"name": "2.NEF", "rating": 5, "edit": null}, {"name": "3.JPG", "auto_reject": true, "tag": true, "extra": {"group": "a"}}, {"name": "4.JPG", "auto_reject": true}, {"name": "5.JPG"}, {"name": 7}]}"#);
            put(&top.join("CamA"), r#"{"saved": 1.0, "items": [{"name": "1.JPG", "rating": 1}, {"name": "9.JPG", "rating": 3, "export_path": null, "extra": {"group": null, "cols": null}}]}"#);
            let of = |name: &str| Photo { path: top.join(name).to_string_lossy().into(), ext: name.rsplit('.').next().unwrap().to_lowercase(), ..Default::default() };
            let mut all = ["CamA/1.JPG", "2.JPG", "3.JPG", "4.JPG", "5.JPG", "CamA/9.JPG", "2.PNG"].map(of);
            let b = Books::find(all.iter()).unwrap();
            let got = all.each_mut().map(|p| b.give(p));
            assert_eq!(got, [Some(true), Some(false), Some(false), Some(false), None, Some(false), None]);
            let a = &all[0];
            assert_eq!(a.edit[ces_core::more::Dial::Cast], 1.0, "Auto màu sang theo, dùng đích mặc định");
            assert_eq!((a.stars, a.label, a.flag, a.edit.exposure, a.edit.crop(), a.quick, a.cols.join(","), a.head, a.sent), (4, 2, Flag::Tag, 0.5, Some([0.1, 0.2, 0.5, 0.6]), true, "Bìa".into(), true, a.mark()));
            assert_eq!((a.snaps[0].0.as_str(), a.snaps[0].1.contrast, a.past.last().unwrap().0.as_str()), ("đậm", 20.0, "Từ bản 1.x"));
            assert_eq!([1, 2, 3, 4, 5].map(|i| (all[i].stars, all[i].flag)), [(5, Flag::None), (0, Flag::Tag), (0, Flag::Reject), (0, Flag::None), (3, Flag::None)]);
            assert!(!touched(&all[4]) && touched(&all[3]));
            assert!(Books::find([of("x/1.JPG")].iter()).is_some() && Books::find([Photo { path: "/khong/co/1.JPG".into(), ..Default::default() }].iter()).is_none());
            // lấy lại lần nữa sau khi đã làm thêm ở bản này: Snapshots, bộ sưu tập, stack của bản này còn nguyên
            all[0].snaps.push(("ở bản 2".into(), Edit::default()));
            all[0].cols.push("Riêng".into());
            (all[0].stars, all[2].pile) = (1, 7);
            let b = Books::find(all.iter()).unwrap();
            assert_eq!((b.last, b.give(&mut all[0]), b.give(&mut all[2])), (7, Some(true), Some(false)));
            assert_eq!((all[0].snaps.len(), all[0].cols.join(","), all[0].stars, all[0].pile, all[2].pile), (2, "Bìa,Riêng".into(), 4, 1, 7));
        }
    }
}
