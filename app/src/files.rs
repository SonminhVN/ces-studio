//! Việc với file ảnh trong thư mục đang mở: chép, chuyển, đổi tên, bỏ vào Thùng rác. RAW, JPG, .xmp cùng tên luôn đi cùng nhau, và không việc nào ở
//! đây ghi đè lên một ảnh khác khi người dùng chưa chọn vậy.
use crate::{crew, folder, model::*, shelf, take::{self, One, Shot}};
use dioxus::{core::spawn_forever, prelude::*};
use std::{collections::{HashMap, HashSet}, fs, io, path::{Path, PathBuf}, time::UNIX_EPOCH};

/// Đổi tên hay chuyển một tấm: mọi file của nó, (chỗ cũ, chỗ mới).
#[derive(Clone, PartialEq, Debug, Default)]
pub struct Move {
    pub id: u32,
    pub stem: String, // tên mới, không đuôi
    pub files: Vec<(PathBuf, PathBuf)>,
}

/// Lần đổi tên / chuyển gần nhất, để hoàn tác: thư mục đang mở lúc đó, các file, các ảnh đã rời khỏi thư mục.
static LAST: GlobalSignal<Option<(PathBuf, Vec<Move>, Vec<Photo>)>> = Signal::global(|| None);

pub fn can_undo() -> bool {
    LAST.read().as_ref().is_some_and(|l| Some(&l.0) == folder::FOLDER.read().as_ref())
}

fn low(p: &Path) -> String {
    p.to_string_lossy().to_lowercase()
}

/// Các file cùng tên với từng ảnh. Mỗi thư mục chỉ đọc danh sách một lần.
pub fn shots(list: &[Photo]) -> Vec<Shot> {
    let mut dirs: HashMap<PathBuf, HashMap<String, Vec<One>>> = HashMap::new();
    list.iter().map(|p| {
        let path = PathBuf::from(&p.path);
        let (dir, stem) = (path.parent().unwrap_or(Path::new("")).to_path_buf(), path.file_stem().unwrap_or_default().to_string_lossy().to_string());
        let all = dirs.entry(dir.clone()).or_insert_with(|| {
            let mut m: HashMap<String, Vec<One>> = HashMap::new();
            for f in fs::read_dir(&dir).into_iter().flatten().flatten() {
                let (path, Ok(d)) = (f.path(), f.metadata()) else { continue };
                let ext = path.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default();
                if d.is_file() && take::is_photo(&ext) {
                    let time = d.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs());
                    m.entry(path.file_stem().unwrap_or_default().to_string_lossy().to_lowercase()).or_default().push(One { path, bytes: d.len(), time, ext });
                }
            }
            m
        });
        let mut files = all.get(&stem.to_lowercase()).cloned().unwrap_or_default();
        files.sort_by(|a, b| a.path.cmp(&b.path));
        Shot { stem, files, taken: p.date().to_string(), camera: p.info.camera.clone(), ..Default::default() }
    }).collect()
}

fn renamed(f: &One, dir: &Path, stem: &str) -> PathBuf {
    dir.join(format!("{stem}.{}", f.path.extension().unwrap_or_default().to_string_lossy()))
}

/// Tính tên mới cho từng tấm. Tên mà ảnh khác (không nằm trong lượt này) đang giữ thì thêm _1, _2...
pub fn plan_names(list: &[(u32, Shot)], pattern: &str, start: u32) -> Vec<Move> {
    let going: HashSet<String> = list.iter().flat_map(|s| &s.1.files).map(|f| low(&f.path)).collect();
    let mut taken = HashSet::new();
    let how = take::Plan { rename_on: true, rename: pattern.into(), start, ..Default::default() };
    list.iter().enumerate().filter(|(_, s)| !s.1.files.is_empty()).map(|(i, (id, s))| {
        let dir = s.files[0].path.parent().unwrap_or(Path::new("")).to_path_buf();
        let want = take::stem(s, &how, i, list.len());
        place(*id, s, &dir, &want, &mut taken, |p| !going.contains(&low(p)) && p.exists())
    }).collect()
}

/// Chuyển sang thư mục dest, giữ tên.
pub fn plan_move(list: &[(u32, Shot)], dest: &Path) -> Vec<Move> {
    let mut taken = HashSet::new();
    list.iter().filter(|(_, s)| s.files.first().is_some_and(|f| f.path.parent() != Some(dest))).map(|(id, s)| place(*id, s, dest, &s.stem, &mut taken, |p| p.exists())).collect()
}

fn place(id: u32, s: &Shot, dir: &Path, want: &str, taken: &mut HashSet<String>, held: impl Fn(&Path) -> bool) -> Move {
    for k in 0.. {
        let stem = if k == 0 { want.to_string() } else { format!("{want}_{k}") };
        let outs: Vec<PathBuf> = s.files.iter().map(|f| renamed(f, dir, &stem)).collect();
        if !outs.iter().any(|o| taken.contains(&low(o)) || held(o)) {
            taken.extend(outs.iter().map(|o| low(o)));
            return Move { id, stem, files: s.files.iter().map(|f| f.path.clone()).zip(outs).collect() };
        }
    }
    unreachable!()
}

/// Đổi chỗ một file. Khác ổ đĩa thì chép xong, đủ dung lượng mới xoá bản cũ.
fn shift(a: &Path, b: &Path) -> io::Result<()> {
    if a == b {
        return Ok(());
    }
    if b.exists() && low(a) != low(b) {
        return Err(io::Error::new(io::ErrorKind::AlreadyExists, "tên này đang có file khác"));
    }
    if let Some(d) = b.parent() { fs::create_dir_all(d)? }
    match fs::rename(a, b) {
        Err(e) if e.kind() == io::ErrorKind::CrossesDevices => {
            let m = fs::metadata(a)?;
            let time = m.modified()?.duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs());
            take::copy(&One { path: a.into(), bytes: m.len(), time, ext: String::new() }, b)?;
            fs::remove_file(a)
        }
        r => r,
    }
}

/// Cả nhóm file của một tấm; một file không đổi được thì trả các file trước đó về chỗ cũ.
fn shift_all(files: &[(PathBuf, PathBuf)]) -> io::Result<()> {
    for (i, (a, b)) in files.iter().enumerate() {
        if let Err(e) = shift(a, b) {
            files[..i].iter().rev().for_each(|(a, b)| { let _ = shift(b, a); });
            return Err(e);
        }
    }
    Ok(())
}

/// Đổi tên cả loạt. Tấm nào đang giữ tên mà tấm khác cần thì dời sang tên tạm trước (đổi vòng tròn A -> B -> A vẫn đúng). -> (đã xong, lỗi)
fn run(moves: Vec<Move>) -> (Vec<Move>, Vec<String>) {
    let wanted: HashSet<String> = moves.iter().flat_map(|m| m.files.iter().filter(|(a, b)| low(a) != low(b)).map(|f| low(&f.1))).collect();
    let (mut done, mut bad) = (vec![], vec![]);
    let mut ready: Vec<(Move, Option<Vec<(PathBuf, PathBuf)>>)> = vec![];
    for m in moves.into_iter().filter(|m| m.files.iter().any(|(a, b)| a != b)) {
        if m.files.iter().any(|(a, _)| wanted.contains(&low(a))) {
            let away: Vec<(PathBuf, PathBuf)> = m.files.iter().map(|(a, _)| (a.clone(), a.with_file_name(format!(".doi_ten_{}", a.file_name().unwrap_or_default().to_string_lossy())))).collect();
            match shift_all(&away) {
                Ok(()) => ready.push((m, Some(away))),
                Err(e) => bad.push(format!("{}: {e}", m.stem)),
            }
        } else {
            ready.push((m, None));
        }
    }
    for (m, away) in ready {
        let now: Vec<(PathBuf, PathBuf)> = match &away { Some(w) => w.iter().zip(&m.files).map(|(w, f)| (w.1.clone(), f.1.clone())).collect(), None => m.files.clone() };
        match shift_all(&now) {
            Ok(()) => done.push(m),
            Err(e) => {
                away.iter().flatten().for_each(|(a, t)| { let _ = shift(t, a); });
                bad.push(format!("{}: {e}", m.stem));
            }
        }
    }
    (done, bad)
}

/// Có việc khác đang dùng file ảnh thì chưa đụng vào được.
fn free() -> bool {
    let busy = BUSY.peek().clone();
    if let Some((what, ..)) = &busy {
        *NOTE.write() = format!("{what}: xong rồi hãy làm việc này");
    }
    busy.is_none()
}

pub fn chosen(ids: &[u32]) -> Vec<Photo> {
    let all = PHOTOS.peek();
    ids.iter().filter_map(|i| all.iter().find(|p| p.id == *i)).cloned().collect()
}

/// Làm các Move ở nền rồi cập nhật ảnh trên lưới.
pub fn go(moves: Vec<Move>, what: &'static str) {
    let Some(top) = folder::FOLDER.peek().clone().filter(|_| free() && !moves.is_empty()) else { return };
    let n = moves.len();
    *SHEET.write() = None;
    *BUSY.write() = Some((format!("Đang {what} {n} ảnh"), 0, 0));
    spawn_forever(async move {
        let (done, bad) = crew::run(move || run(moves)).await.unwrap_or_default();
        *BUSY.write() = None;
        let gone = settle(&top, &done);
        let lost = if let Some(e) = bad.first() { format!(", {} ảnh không được ({e})", bad.len()) } else { String::new() };
        *NOTE.write() = format!("Đã {what} {} ảnh{lost}", done.len());
        *LAST.write() = (what != "hoàn tác" && !done.is_empty()).then_some((top, done, gone));
    });
}

/// Ghi chỗ mới vào danh sách ảnh; các bản nhỏ đã làm đi theo. Ảnh sang thư mục khác thì mang sao, cờ, chỉnh sửa sang sổ của thư mục đó. -> ảnh đã đi
fn settle(top: &Path, done: &[Move]) -> Vec<Photo> {
    let to: HashMap<u32, &Move> = done.iter().map(|m| (m.id, m)).collect();
    let mut all = PHOTOS.write();
    let mut gone = vec![];
    for p in all.iter_mut() {
        let Some((_, new)) = to.get(&p.id).and_then(|m| m.files.iter().find(|f| f.0 == Path::new(&p.path))) else { continue };
        let old = p.clone();
        shelf::moved(p.id, new, p.bytes);
        p.path = new.to_string_lossy().into();
        match new.strip_prefix(top) {
            Ok(n) => p.name = n.to_string_lossy().replace('\\', "/"),
            Err(_) => { gone.push(old); p.name = new.file_name().unwrap_or_default().to_string_lossy().into() }
        }
    }
    let out: Vec<Photo> = all.iter().filter(|p| gone.iter().any(|g| g.id == p.id)).cloned().collect();
    all.retain(|p| !out.iter().any(|g| g.id == p.id));
    drop(all);
    folder::hand_over(&out);
    forget(&out.iter().map(|p| p.id).collect::<Vec<_>>());
    gone
}

/// Các ảnh này không còn trên lưới: bỏ khỏi vùng chọn, đang xem thì sang ảnh kế.
fn forget(ids: &[u32]) {
    PICKED.write().retain(|i| !ids.contains(i));
    if NOW.peek().is_some_and(|n| ids.contains(&n)) {
        *NOW.write() = None;
        if let Some(id) = shown().first() { pick(*id) } else { *PAGE.write() = Page::Grid }
    }
}

pub fn undo() {
    if !can_undo() || !free() {
        return;
    }
    let Some((_, moves, gone)) = LAST.peek().clone() else { return };
    let back: Vec<Move> = moves.into_iter().map(|m| Move { id: m.id, stem: m.stem, files: m.files.into_iter().map(|(a, b)| (b, a)).collect() }).collect();
    // ảnh đã sang thư mục khác: đưa lại lên lưới trước, rồi chuyển file về
    let far: Vec<Photo> = gone.into_iter().filter_map(|mut p| {
        let to = &back.iter().find(|m| m.id == p.id)?.files;
        p.path = to.iter().find(|f| f.1 == Path::new(&p.path))?.0.to_string_lossy().into();
        Some(p)
    }).collect();
    PHOTOS.write().extend(far);
    go(back, "hoàn tác");
}

// ------------------------------------------------------------ chép, xoá
/// how: both giữ cả hai khi trùng tên, skip bỏ qua, over ghi đè.
pub fn copy(ids: Vec<u32>, dest: PathBuf, how: String, reveal: bool) {
    let list = chosen(&ids);
    if list.is_empty() || !free() {
        return;
    }
    *SHEET.write() = None;
    spawn_forever(async move {
        let all = list.len();
        let shots = crew::run(move || shots(&list)).await.unwrap_or_default();
        let (mut new, mut same, mut bad, mut used) = (0, 0, vec![], HashSet::new());
        for (i, s) in shots.into_iter().enumerate() {
            *BUSY.write() = Some(("Đang chép ảnh".into(), i, all));
            let (dir, how) = (dest.clone(), how.clone());
            let stem = s.stem.clone();
            let (back, made) = match crew::run(move || { let r = copy_one(&s, &dir, &how, &mut used); (used, r) }).await { Some(r) => r, None => break };
            used = back;
            match made { Ok(true) => new += 1, Ok(false) => same += 1, Err(e) => bad.push(format!("{stem}: {e}")) }
        }
        *BUSY.write() = None;
        let mut say = format!("Đã chép {new} ảnh sang {}", dest.file_name().map_or_else(|| dest.to_string_lossy(), |n| n.to_string_lossy()));
        if same > 0 { say += &format!(", {same} ảnh đã có sẵn") }
        if let Some(e) = bad.first() { say += &format!(", {} ảnh lỗi ({e})", bad.len()) }
        *NOTE.write() = say;
        if reveal && new > 0 { crate::host::reveal(&dest) }
    });
}

fn copy_one(s: &Shot, dir: &Path, how: &str, used: &mut HashSet<PathBuf>) -> io::Result<bool> {
    fs::create_dir_all(dir)?;
    let name = if how == "both" {
        let (name, had) = take::free(dir, &s.stem, &s.files, used);
        if had { return Ok(false) }
        name
    } else {
        if how == "skip" && s.files.iter().any(|f| renamed(f, dir, &s.stem).exists()) { return Ok(false) }
        s.stem.clone()
    };
    for f in &s.files {
        let to = renamed(f, dir, &name);
        if to != f.path {
            if how == "over" { let _ = fs::remove_file(&to); }
            take::copy(f, &to)?;
        }
    }
    Ok(true)
}

/// Bỏ ảnh vào Thùng rác của máy. Máy không có Thùng rác (ổ mạng) thì báo lỗi, không xoá hẳn.
pub fn trash(ids: Vec<u32>) {
    let list = chosen(&ids);
    if list.is_empty() || !free() {
        return;
    }
    *SHEET.write() = None;
    *BUSY.write() = Some((format!("Đang bỏ {} ảnh vào Thùng rác", list.len()), 0, 0));
    spawn_forever(async move {
        let got = crew::run(move || {
            let mut bad = None;
            let ids: Vec<u32> = shots(&list).iter().zip(&list).filter_map(|(s, p)| match crate::host::trash(&s.files.iter().map(|f| f.path.clone()).collect::<Vec<_>>()) {
                Ok(()) => Some(p.id),
                Err(e) => { bad = Some(e); (!Path::new(&p.path).exists()).then_some(p.id) }
            }).collect();
            (ids, bad)
        }).await;
        *BUSY.write() = None;
        let Some((done, bad)) = got else { return };
        let next = NOW.peek().filter(|n| done.contains(n)).and_then(|n| { let v = shown(); let at = v.iter().position(|i| *i == n)?; v[at..].iter().chain(v[..at].iter().rev()).find(|i| !done.contains(i)).copied() });
        PHOTOS.write().retain(|p| !done.contains(&p.id));
        forget(&done);
        if let Some(id) = next { pick(id) }
        *NOTE.write() = format!("Đã bỏ {} ảnh vào Thùng rác{}", done.len(), bad.map_or(String::new(), |e| format!(". Có ảnh không bỏ được: {e}")));
    });
}

/// Dựng bản đã chỉnh cạnh ảnh gốc rồi mở bằng ứng dụng khác (Ctrl+Alt+E). Bản đó vào lưới, chung stack với ảnh gốc.
pub fn edited(ids: Vec<u32>) {
    let list = chosen(&ids);
    if list.is_empty() || BUSY.peek().is_some() {
        return;
    }
    spawn_forever(async move {
        let Some(app) = editor(false).await else { return };
        let set = crate::settings::SETTINGS.peek().prefs.clone();
        let format = if set.ext == "jpg" { "jpg" } else { "tif" };
        let o = crate::ship::Out { place: "same".into(), rename_on: true, rename: "template".into(), template: if set.ext_name.trim().is_empty() { "{ten}-Edit".into() } else { set.ext_name.clone() }, format: format.into(), quality: 100, bits: if set.ext == "tif16" { 16 } else { 8 }, chroma: "444".into(), mark_on: false, ..Default::default() };
        let (made, bad) = (std::cell::RefCell::new(vec![]), std::cell::RefCell::new(String::new()));
        crate::flick::fill(&ids).await;
        crew::each(&ids, "Đang dựng ảnh cho app khác", || true, |id| { let (o, made, bad) = (o.clone(), &made, &bad); async move {
            let Some(p) = photo(id) else { return };
            match crew::run(move || -> Result<PathBuf, String> {
                let to = crate::ship::fresh(Path::new(&p.path).with_file_name(crate::ship::name(&o, &p, 0, 1)), |_| false);
                fs::write(&to, crate::ship::make(&p, &o)?.0).map_err(|e| e.to_string())?;
                Ok(to)
            }).await { Some(Ok(f)) => made.borrow_mut().push((id, f)), Some(Err(e)) => *bad.borrow_mut() = e, None => *bad.borrow_mut() = "hết bộ nhớ".into() }
        } }).await;
        let made = made.into_inner();
        let files: Vec<PathBuf> = made.iter().map(|m| m.1.clone()).collect();
        if !files.is_empty() {
            if let Err(e) = crate::host::launch(&app, &files) { *bad.borrow_mut() = e }
        }
        let bad = bad.into_inner();
        *NOTE.write() = if bad.is_empty() { format!("Đã mở {} ảnh đã chỉnh bằng {}", files.len(), Path::new(&app).file_stem().unwrap_or_default().to_string_lossy()) } else { format!("Có ảnh không mở được: {bad}") };
        for (id, f) in made {
            let Some(new) = crate::folder::bring_in(vec![f]).await.first().copied() else { continue };
            crate::acts::join(id, new);
            spawn_forever(crate::folder::follow(new));
        }
    });
}

/// Ứng dụng để mở ảnh; chưa chọn, hoặc choose: hỏi.
async fn editor(choose: bool) -> Option<String> {
    let app = crate::settings::SETTINGS.peek().editor.clone();
    if !choose && Path::new(&app).exists() { return Some(app) }
    let app: String = rfd::AsyncFileDialog::new().set_title("Chọn ứng dụng để mở ảnh").pick_file().await?.path().to_string_lossy().into();
    crate::settings::tweak(|s| s.editor = app.clone());
    Some(app)
}

/// Mở ảnh gốc bằng ứng dụng khác (Photoshop...), nhớ ứng dụng đã chọn.
pub fn outside(ids: Vec<u32>, choose: bool) {
    let files: Vec<PathBuf> = chosen(&ids).iter().map(|p| PathBuf::from(&p.path)).collect();
    if files.is_empty() {
        return;
    }
    spawn_forever(async move {
        let Some(app) = editor(choose).await else { return };
        if let Err(e) = crate::host::launch(&app, &files) {
            *NOTE.write() = format!("Không mở được ứng dụng: {e}");
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dir(name: &str, files: &[(&str, &str)]) -> PathBuf {
        let d = std::env::temp_dir().join(format!("ces_file_{name}_{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        files.iter().for_each(|(n, t)| fs::write(d.join(n), t).unwrap());
        d
    }
    fn list(d: &Path, names: &[&str]) -> Vec<(u32, Shot)> {
        let p: Vec<Photo> = names.iter().enumerate().map(|(i, n)| Photo { id: i as u32, path: d.join(n).to_string_lossy().into(), saved: "2026-12-25 08:30:00".into(), ..Default::default() }).collect();
        p.iter().map(|p| p.id).zip(shots(&p)).collect()
    }
    fn read(d: &Path, n: &str) -> String {
        fs::read_to_string(d.join(n)).unwrap_or_default()
    }

    #[test]
    fn raw_and_xmp_follow_the_jpg() {
        let d = dir("ten", &[("A.JPG", "a"), ("A.ARW", "raw"), ("A.xmp", "x"), ("B.JPG", "b"), ("tran_002.JPG", "khác")]);
        let m = plan_names(&list(&d, &["A.JPG", "B.JPG"]), "tran_{so}", 1);
        assert_eq!(m.iter().map(|m| m.stem.as_str()).collect::<Vec<_>>(), ["tran_001", "tran_002_1"], "không đè lên ảnh có sẵn");
        let (done, bad) = run(m);
        assert!(done.len() == 2 && bad.is_empty());
        assert_eq!([read(&d, "tran_001.JPG"), read(&d, "tran_001.ARW"), read(&d, "tran_001.xmp"), read(&d, "tran_002_1.JPG"), read(&d, "tran_002.JPG")], ["a", "raw", "x", "b", "khác"]);
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn names_can_swap_and_shift() {
        let d = dir("vong", &[("1.JPG", "một"), ("2.JPG", "hai"), ("3.JPG", "ba")]);
        let to = |a: &str, b: &str, id| Move { id, stem: b.into(), files: vec![(d.join(a), d.join(b))] };
        let (done, bad) = run(vec![to("1.JPG", "2.JPG", 0), to("2.JPG", "1.JPG", 1), to("3.JPG", "4.JPG", 2)]);
        assert!(done.len() == 3 && bad.is_empty(), "{bad:?}");
        assert_eq!([read(&d, "1.JPG"), read(&d, "2.JPG"), read(&d, "4.JPG")], ["hai", "một", "ba"]);
        assert_eq!(fs::read_dir(&d).unwrap().count(), 3, "không sót file tạm");
        // một file của tấm không đổi được: cả tấm ở nguyên chỗ cũ
        fs::write(d.join("5.ARW"), "chặn").unwrap();
        fs::write(d.join("4.ARW"), "raw").unwrap();
        let (done, bad) = run(vec![Move { id: 9, stem: "5".into(), files: vec![(d.join("4.JPG"), d.join("5.JPG")), (d.join("4.ARW"), d.join("5.ARW"))] }]);
        assert!(done.is_empty() && bad.len() == 1 && read(&d, "4.JPG") == "ba" && read(&d, "4.ARW") == "raw" && read(&d, "5.ARW") == "chặn");
        fs::remove_dir_all(d).unwrap();
    }

    #[test]
    fn copying_never_overwrites_unless_asked() {
        let d = dir("chep", &[("A.JPG", "mới"), ("A.ARW", "raw")]);
        let to = dir("dich", &[("A.JPG", "cũ rồi")]);
        let s = &list(&d, &["A.JPG"])[0].1;
        assert!(!copy_one(s, &to, "skip", &mut HashSet::new()).unwrap());
        assert!(copy_one(s, &to, "both", &mut HashSet::new()).unwrap());
        assert_eq!([read(&to, "A.JPG"), read(&to, "A_1.JPG"), read(&to, "A_1.ARW")], ["cũ rồi", "mới", "raw"]);
        assert!(copy_one(s, &to, "over", &mut HashSet::new()).unwrap());
        assert_eq!([read(&to, "A.JPG"), read(&d, "A.JPG")], ["mới", "mới"]);
        fs::remove_dir_all(d).unwrap();
        fs::remove_dir_all(to).unwrap();
    }
}
