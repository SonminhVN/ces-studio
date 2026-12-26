//! Bộ não của trợ lý: một mạng rất nhỏ tự dạy (tools/day_tro_ly.py), chạy trên máy, không gửi gì đi đâu. Cùng cách làm với autoedit/ai/helper.py.
//! Câu -> các mảnh chữ (từ, cặp từ, cụm 3 chữ cái, có dấu và không dấu) -> mỗi mảnh một véc-tơ, lấy trung bình -> điểm của từng việc.
use fancy_regex::Regex;
use serde::Deserialize;
use std::{collections::{HashMap, HashSet}, sync::{Arc, Mutex, OnceLock}};

pub const SURE: f32 = 0.55; // chắc hơn mức này thì làm luôn; từ MAYBE tới SURE thì hỏi lại
pub const MAYBE: f32 = 0.22;
pub const HINT: f32 = 0.06;
const COVER: f64 = 0.55; // đoạn sách phải chứa từng này phần từ khoá của câu hỏi mới đáng đưa ra

/// Viết tắt, tiếng lóng hay gặp khi nhắn tin.
const SHORT: &str = "ko=không k=không hok=không khong=không dc=được đc=được dk=được j=gì ntn=như_thế_nào z=vậy v=vậy r=rồi mik=mình mk=mình bn=bao_nhiêu nhìu=nhiều wa=quá wá=quá cx=cũng vs=với \
    hem=không lm=làm tớ=tôi t=tôi pic=ảnh hình=ảnh tấm=ảnh pix=ảnh ps=photoshop lr=lightroom lrc=lightroom xoá=xóa hoà=hòa in4=thông_tin tks=cảm_ơn thanks=cảm_ơn thank=cảm_ơn hi=chào hello=chào \
    coi=xem vô=vào zô=vào lun=luôn bự=to xéo=nghiêng phông=nền background=nền sạn=hạt hột=hạt mập=béo ú=béo nhoè=mờ nhòe=mờ nhoà=mờ nhòa=mờ lóa=loá tông=tone folder=thư_mục nhé= nha= ạ= á= \
    dùm=giúp giùm=giúp hộ=giúp hoài= ghê=quá";

/// Bỏ dấu tiếng Việt, về chữ thường.
pub fn plain(s: &str) -> String {
    const SETS: [&str; 7] = ["aàáảãạăằắẳẵặâầấẩẫậ", "eèéẻẽẹêềếểễệ", "iìíỉĩị", "oòóỏõọôồốổỗộơờớởỡợ", "uùúủũụưừứửữự", "yỳýỷỹỵ", "dđ"];
    s.to_lowercase().chars().filter(|c| !('\u{300}'..='\u{36f}').contains(c)).map(|c| if c.is_ascii() { c } else { SETS.iter().find(|s| s.contains(c)).map_or(c, |s| s.chars().next().unwrap()) }).collect()
}

/// Mẫu chữ đã dịch sẵn, dùng lại.
pub fn regex(p: &str) -> Arc<Regex> {
    static ALL: OnceLock<Mutex<HashMap<String, Arc<Regex>>>> = OnceLock::new();
    let mut all = ALL.get_or_init(Default::default).lock().unwrap();
    all.entry(p.into()).or_insert_with(|| Arc::new(Regex::new(p).unwrap_or_else(|e| panic!("mẫu chữ hỏng: {p}: {e}")))).clone()
}
pub fn has(p: &str, t: &str) -> bool {
    regex(p).is_match(t).unwrap_or(false)
}

/// Câu -> các từ đã chuẩn hoá, giữ số và dấu + -.
pub fn words(s: &str) -> Vec<String> {
    static MAP: OnceLock<HashMap<&str, String>> = OnceLock::new();
    let map = MAP.get_or_init(|| SHORT.split_whitespace().filter_map(|p| p.split_once('=')).map(|(a, b)| (a, b.replace('_', " "))).collect());
    let s = s.to_lowercase();
    let re = regex(r"[+\-]?\d+(?:[.,:/]\d+)?%?|[^\W\d_]+\d*");
    re.find_iter(&s).flatten().map(|m| m.as_str()).map(|w| map.get(w).cloned().unwrap_or_else(|| w.into())).collect::<Vec<_>>().join(" ").split_whitespace().map(String::from).collect()
}

fn crc(s: &str) -> u32 {
    !s.bytes().fold(!0u32, |c, b| (0..8).fold(c ^ b as u32, |c, _| if c & 1 == 1 { c >> 1 ^ 0xEDB8_8320 } else { c >> 1 }))
}

/// Các mảnh chữ của câu, dạng số thứ tự trong bảng băm.
fn pieces(s: &str, buckets: usize) -> Vec<usize> {
    let ws = words(s);
    let flat: Vec<String> = ws.iter().map(|w| { let p = plain(w); if p.trim_start_matches(['+', '-']).starts_with(|c: char| c.is_ascii_digit()) { "#".into() } else { p } }).collect();
    let mut out: Vec<String> = flat.iter().chain(&flat).map(|w| format!("w{w}")).collect();
    out.extend(ws.iter().zip(&flat).filter(|(w, p)| w != p && *p != "#").map(|(w, _)| format!("a{w}")));
    out.extend(std::iter::once("^").chain(flat.iter().map(String::as_str)).zip(flat.iter().map(String::as_str).chain(["$"])).map(|(a, b)| format!("b{a}_{b}")));
    for w in &flat {
        let w: Vec<char> = format!("<{w}>").chars().collect();
        if w.len() > 4 { out.extend(w.windows(3).map(|c| format!("c{}", c.iter().collect::<String>()))) }
    }
    out.iter().map(|p| crc(p) as usize % buckets).collect()
}

#[derive(Deserialize, Clone, PartialEq, Debug)]
pub struct Place {
    pub page: String,
    #[serde(default)]
    pub open: Vec<String>,
    #[serde(default)]
    pub menu: bool,
    pub sel: String,
}

/// Một việc trợ lý biết.
#[derive(Deserialize, Clone, PartialEq, Debug)]
pub struct Skill {
    pub key: String,
    pub name: String,
    pub text: String,
    pub order: bool, // câu chỉ có tên (vd "full auto") cũng coi là lệnh
    pub act: bool,   // làm thay được
    pub at: Option<Place>,
}

pub struct Brain {
    table: &'static [u8],
    scale: f32,
    out: Vec<f32>,
    bias: Vec<f32>,
    names: Vec<String>,
    wide: usize,
    buckets: usize,
    pub skills: Vec<Skill>,
}

pub fn brain() -> &'static Brain {
    static ONE: OnceLock<Brain> = OnceLock::new();
    ONE.get_or_init(|| {
        #[derive(Deserialize)]
        struct Book { names: Vec<String>, skills: Vec<Skill> }
        let b: Book = serde_json::from_str(include_str!("../../assets/tro_ly.json")).expect("việc của trợ lý");
        let d: &'static [u8] = include_bytes!("../../../ai/models/tro_ly.bin");
        let int = |i: usize| u32::from_le_bytes(d[i * 4..i * 4 + 4].try_into().unwrap()) as usize;
        let real = |from: usize, n: usize| -> Vec<f32> { d[from..from + n * 4].chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect() };
        let (buckets, wide, n) = (int(0), int(1), int(2));
        Brain { scale: real(12, 1)[0], out: real(16, n * wide), bias: real(16 + n * wide * 4, n), table: &d[16 + n * (wide + 1) * 4..], names: b.names, wide, buckets, skills: b.skills }
    })
}

impl Brain {
    /// Các việc theo thứ tự hợp dần: (tên việc, xác suất).
    pub fn rank(&self, text: &str) -> Vec<(String, f32)> {
        let p = pieces(text, self.buckets);
        let mut v = vec![0f32; self.wide];
        p.iter().for_each(|i| v.iter_mut().zip(&self.table[i * self.wide..][..self.wide]).for_each(|(v, t)| *v += *t as i8 as f32 * self.scale / p.len() as f32));
        let s: Vec<f32> = self.bias.iter().enumerate().map(|(k, b)| b + self.out[k * self.wide..][..self.wide].iter().zip(&v).map(|(a, b)| a * b).sum::<f32>()).collect();
        let top = s.iter().copied().fold(f32::MIN, f32::max);
        let sum: f32 = s.iter().map(|x| (x - top).exp()).sum();
        let mut out: Vec<_> = self.names.iter().cloned().zip(s.iter().map(|x| (x - top).exp() / sum)).collect();
        out.sort_by(|a, b| b.1.total_cmp(&a.1));
        out
    }

    pub fn skill(&self, key: &str) -> Option<&Skill> {
        self.skills.iter().find(|s| s.key == key)
    }
}

// ------------------------------------------------------------ các chi tiết trong câu
const ALL: &str = r"\b(tat ca|het|toan bo|moi (anh|tam)|ca (thu muc|album|bo|lo)|cac anh)\b";
const TAGGED: &str = r"\b(da tag|co tag|gan co|da gan co|anh tag|da chon co)\b";
const UP: &str = r"\b(tang|nang|them|keo len|cao hon|dam hon|sang hon|ruc hon|net hon|am hon|hong hon|manh hon|sang len|len|cho sang|cho ruc)\b";
const DOWN: &str = r"\b(giam|ha|bot|keo xuong|thap hon|nhat hon|toi hon|toi di|diu|bot di|xuong|lanh hon|nhe di)\b";
const ASK: &str = r"(\?|\b(lam sao|lam the nao|the nao|cach|kieu gi|la gi|de lam gi|dung lam gi|tai sao|vi sao|sao (lai|no|app|anh)|co (the|the nao)|duoc khong|khong vay|nghia la|co .* khong|khac gi|khi nao|bao nhieu)\b)";
const WHERE: &str = r"\b(o dau|cho nao|nam dau|nam o|chi (toi|minh|em|cho)|dan (toi|minh|em)|tim .* o|mo cho|den cho|toi cho|vao dau|bam vao dau|nut nao)\b";

// "tất cả", "toàn bộ", "cả bộ", "bộ lọc" viết không dấu thì lẫn với "tắt", "bỏ"
const OFF: &str = r"\b(tat(?! ca\b)|(?<!toan )(?<!ca )bo(?! (loc|suu|anh)\b)|huy|go|ngung|dung lai|thoi)\b";

/// Một câu đã đọc: văn bản không dấu và các chi tiết tìm được trong đó.
#[derive(Clone, Debug)]
pub struct Said {
    pub text: String,
    pub flat: String,
    pub all: bool,
    pub tagged: bool,
    pub ask: bool,
    pub place: bool,
    pub up: i32,
    pub much: f32,
    pub off: bool,
    pub num: Option<f32>,
    pub signed: bool,
    pub to: bool,
    pub stars: Option<u8>,
}

impl Said {
    pub fn new(text: &str) -> Said {
        let t = words(text).iter().map(|w| plain(w)).collect::<Vec<_>>().join(" ");
        let h = |p: &str| has(p, &t);
        let star = regex(r"\b([1-5]) sao\b").captures(&t).ok().flatten().and_then(|c| c[1].parse().ok());
        Said {
            all: h(ALL), tagged: h(TAGGED), place: h(WHERE), ask: text.contains('?') || h(ASK),
            up: match (h(UP), h(DOWN)) { (_, true) => -1, (true, _) => 1, _ => 0 },
            much: if h(r"\b(chut|xiu|ti|nhe|hoi|mot it)\b") { 0.5 } else if h(r"\b(nhieu|manh|han|that|rat|hon nua)\b") { 2.0 } else { 1.0 },
            off: h(OFF) && !h(r"\bbat\b"),
            num: regex(r"(?<![\w.])[+\-]?\d+(?:[.,]\d+)?").find(&t).ok().flatten().and_then(|m| m.as_str().replace(',', ".").parse().ok()),
            signed: h(r"(?<!\w)[+\-]\d"), to: h(r"\b(len|ve|toi|den|muc|bang|la|=) \d"),
            stars: star.or(h(r"\bnam sao\b").then_some(5)),
            text: text.into(), flat: t.clone(),
        }
    }
}

/// Câu lệnh nhiều việc -> từng việc: "chọn ảnh 4 sao rồi full auto" -> hai câu.
pub fn steps(text: &str) -> Vec<String> {
    let re = regex(r"(?i)\s*(?:,|;|\.\s|\brồi\b|\bsau đó\b|\bxong\b|\btiếp theo\b|\broi\b|\bsau do\b)\s*(?:rồi|thì|sau đó|roi|thi|xong)?\s*");
    let (mut out, mut at) = (vec![], 0);
    for m in re.find_iter(text).flatten() { out.push(&text[at..m.start()]); at = m.end() }
    out.push(&text[at..]);
    let v: Vec<String> = out.into_iter().map(|s| s.trim().to_string()).filter(|s| !words(s).is_empty()).collect();
    if v.is_empty() { vec![text.into()] } else { v }
}

// ------------------------------------------------------------ sách hướng dẫn
/// Tìm đoạn hợp với câu hỏi trong sách hướng dẫn (BM25 trên từ không dấu, từ ở đề mục nặng hơn).
pub struct Book {
    pub parts: Vec<(usize, String, String)>, // cấp đề mục, đề mục, nội dung
    bags: Vec<HashMap<String, f64>>,
    idf: HashMap<String, f64>,
    mean: f64,
}

pub fn book() -> &'static Book {
    static ONE: OnceLock<Book> = OnceLock::new();
    ONE.get_or_init(|| Book::new(include_str!("../../assets/huong_dan.md")))
}

fn terms(s: &str) -> Vec<String> {
    const STOP: &str = " la co the cua cho va de duoc khong thi ma nay do toi minh ban app anh lam sao nao gi o khi vao ra len hay hoac mot cac nhung voi bang trong theo muon ";
    let ws: Vec<String> = plain(s).split(|c: char| !c.is_alphanumeric()).filter(|w| !w.is_empty() && !STOP.contains(&format!(" {w} "))).map(String::from).collect();
    let two: Vec<String> = ws.windows(2).map(|w| w.join(" ")).collect();
    [ws, two].concat()
}

impl Book {
    fn new(text: &str) -> Book {
        let mut parts: Vec<(usize, String, String)> = vec![];
        for line in text.lines() {
            if line.starts_with('#') { parts.push((line.chars().take_while(|c| *c == '#').count(), line.trim_start_matches(['#', ' ']).trim().into(), String::new())) } else if let Some(p) = parts.last_mut() { p.2.push_str(line); p.2.push('\n') }
        }
        let bags: Vec<HashMap<String, f64>> = parts.iter().map(|(_, h, b)| { let mut m: HashMap<String, f64> = HashMap::new(); terms(h).into_iter().for_each(|w| *m.entry(w).or_default() += 4.0); terms(b).into_iter().for_each(|w| *m.entry(w).or_default() += 1.0); m }).collect();
        let n = bags.len() as f64;
        let mut df: HashMap<String, f64> = HashMap::new();
        bags.iter().flat_map(|b| b.keys()).for_each(|w| *df.entry(w.clone()).or_default() += 1.0);
        Book { mean: bags.iter().map(|b| b.values().sum::<f64>()).sum::<f64>() / n.max(1.0), idf: df.into_iter().map(|(w, d)| (w, (1.0 + (n - d + 0.5) / (d + 0.5)).ln())).collect(), parts, bags }
    }

    /// (số thứ tự đoạn, câu trích, điểm), hợp nhất trước.
    pub fn find(&self, text: &str) -> Vec<(usize, String, f64)> {
        let q: HashSet<String> = terms(&words(text).join(" ")).into_iter().collect();
        let rare = self.idf.values().copied().fold(1.0, f64::max);
        let one: Vec<&String> = q.iter().filter(|w| !w.contains(' ')).collect();
        let weigh = |w: &&String| self.idf.get(*w).copied().unwrap_or(rare);
        let mut out: Vec<(usize, String, f64)> = self.bags.iter().enumerate().filter_map(|(i, b)| {
            let size: f64 = b.values().sum();
            let s: f64 = q.iter().filter_map(|w| b.get(w).map(|n| self.idf[w] * n * 2.2 / (n + 1.2 * (0.25 + 0.75 * size / self.mean)))).sum();
            (s > 0.0 && one.iter().filter(|w| b.contains_key(**w)).map(weigh).sum::<f64>() >= COVER * one.iter().map(weigh).sum::<f64>()).then(|| (i, self.quote(&self.parts[i].2, &q), s))
        }).collect();
        out.sort_by(|a, b| b.2.total_cmp(&a.2));
        out.truncate(3);
        out
    }

    /// Một dòng trong đoạn hợp với câu hỏi nhất.
    fn quote(&self, body: &str, q: &HashSet<String>) -> String {
        let score = |l: &str| terms(l).into_iter().collect::<HashSet<_>>().intersection(q).map(|w| self.idf.get(w).copied().unwrap_or(0.0)).sum::<f64>() / (1.0 + l.len() as f64 / 900.0);
        let best = body.lines().map(|l| l.trim().trim_start_matches(['-', '*', ' '])).filter(|l| !l.is_empty() && !l.starts_with('|')).max_by(|a, b| score(a).total_cmp(&score(b))).unwrap_or("");
        if best.chars().count() <= 420 { best.into() } else { let s: String = best.chars().take(420).collect(); format!("{}...", s.rsplit_once(' ').map_or(s.as_str(), |s| s.0)) }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn understands_short_messages() {
        let b = brain();
        let top = |t: &str| b.rank(t)[0].0.clone();
        for (t, k) in [("full auto tất cả ảnh", "full"), ("loại ảnh mờ", "cull_blur"), ("tang sang 0.5", "slider"), ("làm trắng da giúp mình", "skin"), ("ghép panorama", "merge"), ("xuất ảnh đã tag", "export_tag"), ("chào bạn", "hello"), ("thời tiết hôm nay", "other")] {
            assert_eq!(top(t), k, "{t}");
        }
        assert!(b.skills.len() > 80 && b.names.iter().all(|n| b.skill(n).is_some()));
        assert_eq!(plain("Đường cong MÀU"), "duong cong mau");
        assert_eq!(crc("123456789"), 0xCBF4_3926);
        assert_eq!(steps("chọn ảnh 4 sao rồi full auto, xong xuất ảnh"), ["chọn ảnh 4 sao", "full auto", "xuất ảnh"]);
        let s = Said::new("giảm tương phản 10 cho tất cả ảnh");
        assert!(s.all && s.up == -1 && s.num == Some(10.0) && !s.signed && !s.ask);
        assert_eq!(Said::new("highlights -30").num, Some(-30.0));
        for (t, off) in [("bỏ tag tất cả ảnh", true), ("tắt trắng da", true), ("chọn toàn bộ ảnh", false), ("tag tất cả ảnh", false), ("bỏ ảnh mờ", false), ("bỏ chọn", true)] { assert_eq!(Said::new(t).off, off, "{t}") }
        assert!(book().find("máy ảnh gửi ảnh qua wifi").first().is_some_and(|f| f.2 > 5.0));
    }
}
