//! Đọc một yêu cầu trọn gói: "lọc 100 tấm đẹp nhất, mỗi người 2, 3 tấm, hậu kỳ đẹp, không cháy sáng, da trắng". Bắt từng ý bằng mẫu chữ trên câu đã bỏ
//! dấu, cùng bộ mẫu với autoedit/ai/wish.py; đủ từ hai ý trở lên thì trợ lý lập kế hoạch (plan.rs).
use super::brain::{has, plain, regex};
use fancy_regex::Captures;
use std::collections::BTreeSet;

const WHO: &str = r"(?:nguoi|nhan vat|cau thu|ban|em|be|vdv|van dong vien|thanh vien|chu the|guong mat|khuon mat|mat|dua|thang|ong|co|chu|khach|sinh vien|hoc sinh|doi vien)";
const PIC: &str = r"(?:anh|tam|hinh|pic|pics|pix|photo|photos|buc|kieu|file|shot)";
const SPAN: &str = r"(\d+)(?:\s*(?:,|-|/|~|den|toi|hoac|hay|\s)\s*(\d+)(?!\d))?";
const NOT: &str = r"(?:khong|ko|dung|tranh|chong|khoi|het|chang|cam|han che|mien)";
const ONE: &str = "mot|hai|ba|bon|tu|nam|lam|sau|bay|chin";

fn digit(s: &str) -> u32 {
    s.parse().unwrap_or(match s { "mot" => 1, "hai" => 2, "ba" => 3, "bon" | "tu" => 4, "nam" | "lam" => 5, "sau" => 6, "bay" => 7, "chin" => 9, "muoi" => 10, _ => 0 })
}
fn swap(p: &str, t: String, f: impl Fn(&Captures) -> String) -> String {
    regex(p).replace_all(&t, |c: &Captures| f(c)).into_owned()
}

/// Câu không dấu, chữ số thay cho số viết bằng chữ, dấu câu còn lại là phẩy và chấm.
fn flat(text: &str) -> String {
    let t = swap(r"\btám\b", text.to_lowercase(), |_| "8".into()); // bỏ dấu rồi thì "tám" lẫn với "tấm"
    let t = swap(r"\b(k|ko|hok|hem|khg|kg)\b(?!\s*\d)", plain(&t), |_| "khong".into());
    let t = swap(r#"[()"'!?:;]"#, t.replace('\n', ", "), |_| ",".into());
    let t = swap(r"(?<=\d)(?=[a-z])", t, |_| " ".into());
    let num = format!(r"(\d+|{ONE})");
    let t = swap(&format!(r"\b{num} tram ruoi\b"), t, |c| (digit(&c[1]) * 100 + 50).to_string());
    let t = swap(&format!(r"\b{num} tram (?:linh )?{num} (?:chuc|muoi)\b"), t, |c| (digit(&c[1]) * 100 + digit(&c[2]) * 10).to_string());
    let t = swap(&format!(r"\b{num} tram\b"), t, |c| (digit(&c[1]) * 100).to_string());
    let t = swap(&format!(r"\b{num} (?:chuc|muoi)\b"), t, |c| (digit(&c[1]) * 10).to_string());
    let t = swap(&format!(r"\btram (?={PIC}\b)"), t, |_| "100 ".into());
    let t = swap(&format!(r"\bchuc (?={PIC}\b)"), t, |_| "10 ".into());
    let t = swap(&format!(r"\b({ONE}) ({ONE}) (?={PIC}\b)"), t, |c| format!("{},{} ", digit(&c[1]), digit(&c[2])));
    let t = swap(&format!(r"\b({ONE}) (?={PIC}\b)"), t, |c| format!("{} ", digit(&c[1])));
    let t = swap(&format!(r"\bmot (?={WHO}\b)"), t, |_| "1 ".into());
    t.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// None: câu không nói tới. count: số ảnh; share: phần của tổng số; per: mỗi người tối đa.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Wish {
    pub count: Option<usize>,
    pub share: Option<f32>,
    pub per: Option<usize>,
    pub need: BTreeSet<&'static str>, // sharp, whole, eyes, dup, face
    pub best: bool,
    pub moment: bool,
    pub edit: Option<bool>,
    pub unburnt: bool,
    pub skin: Option<u32>, // mức trắng da, 0: không làm
    pub smooth: bool,
    pub teeth: bool,
    pub clean: bool,
    pub tag: bool,
    pub out: Option<bool>,
    pub text: String,
}

impl Wish {
    /// Số ý bắt được.
    pub fn ideas(&self) -> usize {
        [self.count.is_some() || self.share.is_some(), self.per.is_some(), !self.need.is_empty(), self.moment, self.edit.is_some(), self.unburnt, self.skin.is_some(), self.smooth, self.teeth, self.clean, self.tag, self.out.is_some()].iter().filter(|v| **v).count()
    }
    pub fn picks(&self) -> bool {
        self.count.is_some() || self.share.is_some() || self.per.is_some() || !self.need.is_empty() || self.best
    }
    /// Đây là một yêu cầu trọn gói, không phải một lệnh lẻ.
    pub fn whole(&self, words: usize) -> bool {
        let n = self.ideas();
        n >= 3 || n == 2 && (self.count.is_some() || self.share.is_some() || self.per.is_some() || words >= 9)
    }
    /// Câu nói thêm sau khi đã có kế hoạch: ý nào mới thì thay, còn lại giữ.
    pub fn over(&self, new: Wish) -> Wish {
        Wish {
            count: new.count.or(if new.share.is_some() { None } else { self.count }), share: if new.count.is_some() { None } else { new.share.or(self.share) }, per: new.per.or(self.per), need: self.need.union(&new.need).copied().collect(),
            best: self.best || new.best, moment: self.moment || new.moment, edit: new.edit.or(self.edit), unburnt: self.unburnt || new.unburnt, skin: new.skin.or(self.skin), smooth: self.smooth || new.smooth,
            teeth: self.teeth || new.teeth, clean: self.clean || new.clean, tag: self.tag || new.tag, out: new.out.or(self.out), text: self.text.clone(),
        }
    }
}

fn any(p: &str, t: &str) -> bool {
    has(&format!(r"\b(?:{p})\b"), t)
}
/// "không cần chỉnh màu", "đừng trắng da", "hậu kỳ khỏi cần".
fn off(what: &str, t: &str) -> bool {
    any(&format!(r"(?:{what})(?: \w+)? (?:thi )?(?:khoi|khong|ko|mien)(?: can| phai| lam)?(?= ?(?:,|\.|$|nhe|nha|dau))"), t)
        || any(&format!(r"(?:khong|chua|dung|khoi|bo|mien|khong phai|dung co|khong muon|tru|ngoai tru)(?: (?:can|phai|co|lam|phan|them|nen|ap|tu|duoc)){{0,3}} (?:{what})"), t)
}

const LOOK: &str = r"trang da|da(?: \w+){0,3} (?:trang|sang|hong|dep|hong hao)|(?:trang|sang|hong) (?:hon |dep |min )?da|len da|tone da";
const EDIT: &str = r"hau k[iy]|chinh(?! nghieng| toi)|edit|blend|len mau|lam mau|phoi mau|sua mau|xu ly mau|xu ly anh|mau me|mau (?:dep|tuoi|trong|dam|chuan|an tuong|on)|full auto|auto (?:tone|mau)|lam dep|lam anh dep|chinh chu|can mau|can sang|do mau|retouch|sang (?:dep|sua)|tuoi (?:tan|sang)|trong treo";
const BURN: &str = r"chay(?: (?:sang|trang|troi|ao|nen|highlight|da|xuc|xem))*|loa|gat|du sang|over|qua sang|bet trang|trang xoa|trang bech";

pub fn read(text: &str) -> Wish {
    let t = flat(text);
    let mut w = Wish { text: text.into(), ..Default::default() };
    // mỗi người mấy tấm: đọc trước, rồi bỏ khỏi câu để khỏi lẫn với tổng số
    let mut rest = t.clone();
    for p in [
        format!(r"\b(?:moi|1|tung|cung 1|trung 1|cung|trung|cho moi|cua moi|cu) {WHO}\b(?: (?!\d)\w+){{0,5}}? {SPAN}(?: {PIC})?\b"),
        format!(r"\b{SPAN} {PIC}(?: \w+){{0,3}}? ?(?:/|moi|cho moi|cua moi|tren|tren moi|cung|cung 1|1|tren 1|cho 1|cua 1|trung) ?{WHO}\b"),
        format!(r"\b(?:trung|lap)(?: \w+){{0,4}}? {SPAN} {PIC}\b"),
    ] {
        let Ok(Some(c)) = regex(&p).captures(&rest) else { continue };
        let top = [1, 2].iter().filter_map(|i| c.get(*i)?.as_str().parse::<usize>().ok()).max().unwrap_or(99);
        if top <= 20 {
            let m = c.get(0).unwrap();
            let new = format!("{} {}", &rest[..m.start()], &rest[m.end()..]);
            (w.per, rest) = (Some(top), new);
            break;
        }
    }
    let first = |p: &str| regex(p).captures(&rest).ok().flatten().and_then(|c| c[1].parse::<usize>().ok());
    let n = first(&format!(r"\b(\d+) (?:\w+ ){{0,1}}?{PIC}\b(?! sao)")).or_else(|| first(r"\b(?:loc|chon|lua|lay|giu|con|tong|tong cong|du|khoang|tam|top)(?: \w+){0,2} (\d+)\b(?! ?(?:sao|%|phan))"));
    match first(r"\b(\d+) ?(?:%|phan tram)") {
        Some(p) if (1..100).contains(&p) => w.share = Some(p as f32 / 100.0),
        _ if any(r"(?:1 )?nua (?:so )?(?:anh|tam|hinh|album)|mot nua", &rest) => w.share = Some(0.5),
        _ => w.count = n.filter(|n| *n > 0),
    }
    // "bỏ ảnh mờ, ảnh trùng, ảnh nhắm mắt": một động từ, nhiều tật
    let re = regex(&format!(r"\b(?:bo|loai|loc bo|xoa|vut|tru|{NOT})\b(.{{0,80}}?)(?=\b(?:roi|xong|sau do|chinh|hau k[iy]|full|giu|lay|chon|edit|nhung)\b|\.|$)"));
    let faults = re.captures_iter(&rest).flatten().map(|c| c[1].to_string()).collect::<Vec<_>>().join(" ");
    let r = rest.as_str();
    if any(&format!(r"net|ro net|sac net|{NOT} (?:bi |anh |co |lay |chon |dinh |con |tam |hinh )*(?:mo|nhoe|nhoa|rung|out net|mat net)|(?:bo|loai|loc|xoa|vut)(?: \w+){{0,4}}? (?:mo|nhoe|nhoa|rung|out net|mat net)"), r) && !any("bu net|lam net|tang net", r)
        || any("(?:anh |bi )(?:mo|nhoe|rung|out net)", &faults) || any(r"anh nao(?: \w+){0,2} (?:mo|nhoe|rung|out net)", r) { w.need.insert("sharp"); }
    if any(&format!(r"tron (?:nguoi|khung|ven|than|chu the)|toan ven|du (?:nguoi|dau|chan|tay chan|than)|{NOT} (?:bi |de |co |lay |chon |tam |anh |hinh |nao |cai )*(?:cat|cut|mat|lem|lep)(?: \w+){{0,3}}? ?(?:dau|chan|tay|nguoi|chu the)|(?:bo|loai|loc)(?: \w+){{0,4}}? (?:cat|cut) (?:dau|chan|nguoi)"), r)
        || any("(?:cat|cut|mat) (?:dau|chan|nguoi|tay)", &faults) { w.need.insert("whole"); }
    if any(&format!(r"mo mat|mat mo(?! {PIC})|(?:{NOT}|bo|loai|loc)(?: \w+){{0,5}}? (?:nham mat|chop mat|lim dim|nham nghien)"), r) || any("nham mat|chop mat|lim dim", &faults) { w.need.insert("eyes"); }
    if any(&format!(r"{NOT} (?:bi |anh |co )*(?:trung|lap|giong nhau)|(?:bo|loai|gom|gop|loc)(?: \w+){{0,3}}? (?:trung|lap|giong nhau)"), r) && w.per.is_none() || any("(?:anh |bi )(?:trung|lap|giong nhau)", &faults) { w.need.insert("dup"); }
    if any(r"(?:thay|ro|co) (?:ro )?mat|mat(?: \w+){0,2} ro", r) { w.need.insert("face"); }
    w.best = any(r"(?:on|dep|xin|tot|chat|dinh|ngon|hay|dang|xuat sac|chat luong|an tuong|top|best)(?: nhat)?|nhat", r) && any(r"loc|chon|lua|lay|giu|nhat|tuyen|gom|pick|cull|con|cho (?:minh|toi|em|anh|tui)|tam|anh", r);
    w.moment = any(r"khoanh khac|bieu cam|cam xuc|hanh dong|cuoi|an mung|than thai|pha bong|moment", r);
    // chỉnh thế nào
    w.edit = if off(EDIT, r) || any(r"(?:giu|de) (?:nguyen|mau goc)|chua chinh|anh goc", r) { Some(false) } else { any(EDIT, r).then_some(true) };
    w.unburnt = any(&format!(r"(?:{NOT}|bot|giam|cuu)(?: \w+){{0,4}}? (?:{BURN})|giu (?:chi tiet )?(?:vung sang|highlight|troi|chi tiet)"), r);
    w.skin = if off(r"trang da|lam da|da(?: \w+)? trang|dung (?:toi|den) da", r) { Some(0) } else if any(LOOK, r) {
        Some(if any(r"tu nhien|nhe|vua|chut|that da", r) { 30 } else if any(r"that trang|trang bat|trang sang|trang tinh|rat trang|cuc trang|trang nhieu|trang hon", r) { 60 } else { 45 })
    } else { None };
    w.smooth = any(r"min da|da(?: \w+)? min|min mang|xoa mun|lam da mat|muot da|lang min", r) && !off(r"min da|lam min", r);
    w.teeth = any(r"(?:trang|sang|tay trang) (?:cai |ham )?rang|(?<!ro )rang (?:phai |cho |cung |thi |that )?(?:trang|sang|dep)|(?<!ro )rang(?: \w+)? (?:vang|o|xin)|(?:het|bot|khong) (?:o |vang )+rang", r) && !off(r"(?:trang|lam|sua) rang", r);
    w.clean = any(r"(?:khu|giam|bot|het|loc|sach|xoa|khong|dung)(?: \w+)? (?:nhieu(?! anh| tam| hinh| nguoi)|noise|hat)|denoise", r) && !off(r"khu (?:nhieu|noise)", r);
    // xong thì sao
    w.tag = any(r"tag|gan co|danh dau(?! loai)|cam co", r) && !any(r"da tag|co tag|bo tag", r);
    w.out = if off(r"xuat|export|luu ra", r) { Some(false) } else { any(r"xuat(?! sac)|export|luu ra|ra file|giao khach|gui khach", r).then_some(true) };
    if w.edit.is_none() && (w.skin.is_some_and(|s| s > 0) || w.smooth || w.teeth || w.clean || w.unburnt && (w.count.is_some() || w.per.is_some() || w.moment)) { w.edit = Some(true) }
    w
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_a_whole_request() {
        let w = read("lọc cho tôi 100 tấm ổn nhất, trùng 1 nhân vật 2,3 tấm, khoảnh khắc đẹp, hậu kì đẹp, không cháy sáng, da trắng đẹp");
        assert_eq!((w.count, w.per, w.moment, w.edit, w.unburnt, w.skin), (Some(100), Some(3), true, Some(true), true, Some(45)), "{w:?}");
        assert!(w.whole(20));
        let w = w.over(read("50 tấm thôi, không cần trắng da"));
        assert_eq!((w.count, w.per, w.skin), (Some(50), Some(3), Some(0)));
        let w = read("chọn hai trăm ảnh nét, bỏ ảnh mờ, ảnh trùng, ảnh nhắm mắt rồi xuất");
        assert_eq!((w.count, w.out), (Some(200), Some(true)));
        assert!(["sharp", "dup", "eyes"].iter().all(|k| w.need.contains(k)), "{w:?}");
        assert!(!read("tăng sáng 0.5").whole(3) && !read("full auto tất cả ảnh").whole(5));
        assert_eq!(read("lấy 30% ảnh đẹp nhất").share, Some(0.3));
    }

    /// Đọc các câu trong CES_CAU (mỗi dòng một câu), ghi kết quả ra CES_CAU_RA cho tools/doi_chieu_tro_ly.py so.
    #[test]
    fn dump_wishes() {
        let (Ok(from), Ok(to)) = (std::env::var("CES_CAU"), std::env::var("CES_CAU_RA")) else { return };
        let v: Vec<_> = std::fs::read_to_string(from).unwrap().lines().map(|l| { let (w, r) = (read(l), super::super::brain::brain().rank(l)); let s = super::super::brain::Said::new(l);
            serde_json::json!({"count": w.count, "share": w.share, "per": w.per, "need": w.need, "best": w.best, "moment": w.moment, "edit": w.edit, "unburnt": w.unburnt, "skin": w.skin, "smooth": w.smooth, "teeth": w.teeth, "clean": w.clean, "tag": w.tag, "out": w.out,
                "top": r[0].0, "p": r[0].1, "steps": super::super::brain::steps(l), "all": s.all, "tagged": s.tagged, "ask": s.ask, "where": s.place, "up": s.up, "much": s.much, "off": s.off, "num": s.num, "signed": s.signed, "to": s.to, "stars": s.stars}) }).collect();
        std::fs::write(to, serde_json::to_vec(&v).unwrap()).unwrap();
    }
}
