//! AI Auto Tone và Auto màu cho một ảnh. Cùng quy trình với auto_tone trong autoedit/engine/ai_tone.py: nhận cảnh, đoán độ sáng đích, đo sáng theo
//! da nếu có mặt người, dò các thanh cho đạt đích; ảnh ngược sáng thì nâng da bằng Color Mixer.
use crate::{face, taste::{self, Taste}, Net, Res};
use ces_core::cull::Box4;
use ces_core::habit::{self, Pull, Sample};
use ces_core::mixer::{bands, hsv, marks, mixer, night, on_top, undo, SKIN};
use ces_core::photo::{light, precious, render, stats, tone_to, Edit, Goal, Stats, HUE, TONE};
use ces_core::plane::{even, lab, percentile, Plane};
use ces_core::settle::Seen;

pub const SIDE: usize = 512; // cạnh dài ảnh vào
const SKIN_IRE: f64 = 74.0;
const FACE_IRE: f64 = 60.0;
const BRIGHT: f64 = 0.62;
const INDOOR_TOP: f64 = 0.87;
const LIFT_FROM: f64 = 0.05;
const BACKLIT: f64 = 0.48;
const LIFT_SHADOWS: f32 = 80.0;
const SHADOWS: usize = 5;
const CLARITY: usize = 9;
const SATURATION: usize = 11;
/// Kiểu chân dung, rút từ các thông số và số đo trước, sau của 7 ảnh trong một video hướng dẫn hậu kỳ (youtu.be/t-3gAjCn6jo): da sáng lên và bớt
/// đậm, vùng tối mở ra, lá cây dịu lại để da nổi nhất, Contrast và Clarity âm.
const POSED: Posed = Posed { face: 7.0, skin: 5.0, open: 0.60, black: 0.06, colour: 0.85, clarity: -10.0, saturation: -10.0,
    mix: [(HUE + 8 + 3, -40.0), (HUE + 8 + 2, -20.0), (HUE + 3, 12.0), (HUE + 8 + 1, -14.0)] };

struct Posed {
    face: f64,   // mặt, phần sáng của da: thêm bấy nhiêu IRE
    skin: f64,
    open: f64,   // số mũ nâng độ sáng giữa của khung
    black: f64,  // vùng tối nhất phải lên tới đây
    colour: f64, // độ đậm màu còn lại
    clarity: f64,
    saturation: f64,
    mix: [(usize, f64); 4], // Color Mixer, chỉ khi FULL AUTO: Greens, Yellows bớt đậm, Greens bớt vàng, Oranges (da) bớt đậm
}

/// Kết quả Auto cho một ảnh.
pub struct Tuned {
    pub edit: Edit,
    pub seen: Seen,     // số đo để thống nhất với các tấm bên cạnh (ces_core::settle)
    pub own: Pull,      // phần thói quen đã cộng
    pub look: Vec<i8>,  // đặc trưng cảnh, để học khi người dùng chỉnh lại
}

pub struct Tuner {
    face: Net,
    scene: Net,
    taste: Taste,
}

fn linear(v: f64) -> f64 {
    if v <= 0.04045 { v / 12.92 } else { ((v.max(0.0) + 0.055) / 1.055).powf(2.4) }
}

fn display(v: f64) -> f64 {
    let v = v.clamp(0.0, 1.0);
    if v <= 0.0031308 { v * 12.92 } else { 1.055 * v.powf(1.0 / 2.4) - 0.055 }
}

/// Mức IRE -> độ sáng L (0..1).
fn ire(x: f64) -> f64 {
    let y = linear(x / 100.0);
    if y > 0.008856 { (116.0 * y.cbrt() - 16.0) / 100.0 } else { 9.033 * y }
}

fn small(rgb: &Plane, side: usize) -> Plane {
    if rgb.long() <= side {
        return rgb.clone();
    }
    let f = side as f64 / rgb.long() as f64;
    rgb.area(even(rgb.w as f64 * f), even(rgb.h as f64 * f))
}

fn show(p: &Plane, e: &Edit) -> Plane {
    Plane { v: render(&p.v, p.w, p.h, e), ..*p }
}

/// Số đo kèm độ sáng của da và của mặt.
fn measure(p: &Plane, faces: &[Box4]) -> (Stats, Option<(f64, f64)>) {
    let (s, lab) = light(&p.v, p.w, p.h);
    let l: Vec<f32> = lab.iter().step_by(2).map(|v| v / 100.0).collect();
    (s, taste::face_light(&l, p.w, faces).map(|f| (taste::skin_light(&l, p.w, faces) as f64, f.0 as f64)))
}

/// Khung mặt để đo sáng. Nửa dưới bị khẩu trang (bàn tay, micro) che thì chỉ lấy trán và mắt: khẩu trang trắng mà tính là da thì cả ảnh bị kéo tối.
fn bare(rgb: &Plane, f: Box4) -> Box4 {
    let [x, y, w, h] = f;
    let mid = |from: f32, to: f32| -> Option<[f32; 3]> {
        let span = |v: f32, d: f32, n: usize| ((v * n as f32).max(0.0) as usize).min(n)..(((v + d) * n as f32).max(0.0) as usize).min(n);
        let v: Vec<[f32; 3]> = span(y + from * h, (to - from) * h, rgb.h).step_by(2).flat_map(|y| span(x + 0.25 * w, 0.5 * w, rgb.w).step_by(2).map(move |x| (y * rgb.w + x) * 3))
            .map(|i| lab([0, 1, 2].map(|k| rgb.v[i + k].clamp(0.0, 1.0)))).collect();
        (v.len() >= 6).then(|| std::array::from_fn(|k| percentile(&mut v.iter().map(|v| v[k]).collect::<Vec<_>>(), 50.0)))
    };
    let (Some(up), Some(low)) = (mid(0.15, 0.45), mid(0.62, 0.90)) else { return f };
    let far = (low[1] - up[1]).hypot(low[2] - up[2]);
    let covered = far > (0.7 * up[1].hypot(up[2])).max(12.0) || low[0] < 0.45 * up[0] || low[0] > up[0] + 18.0;
    // các phép đo lấy 60 % ở giữa khung: khung này cho ra dải trán, mắt của mặt
    if covered { [x, y + 0.06 * h, w, 0.45 * h] } else { f }
}

fn plus(e: &Edit, p: &Pull) -> Edit {
    let mut e = e.clone();
    for (d, v) in TONE.iter().zip(p).filter(|(_, v)| **v != 0.0) {
        let most = if *d == 2 { 5.0 } else { 100.0 };
        e.set(*d, (((e.get(*d) + v) * 100.0).round() / 100.0).clamp(-most, most));
    }
    e
}

fn without(e: &Edit, dials: &[usize]) -> Edit {
    let mut e = e.clone();
    dials.iter().for_each(|d| e.set(*d, 0.0));
    e
}

impl Tuner {
    /// Nội dung các file face_detection_yunet.onnx, scene_lite0.onnx, tone.bin.
    pub fn new(face_net: Vec<u8>, scene: Vec<u8>, taste: &[u8]) -> Res<Tuner> {
        Ok(Tuner { face: Net::load(face::any_size(face_net))?, scene: Net::load(scene)?, taste: Taste::new(taste)? })
    }

    /// Đặc trưng cảnh, 1280 số.
    fn look(&self, p: &Plane) -> Res<Vec<f32>> {
        crate::moment::look(&self.scene, p)
    }

    /// Đích độ sáng của ảnh, và đặc trưng cảnh.
    fn goal(&self, raw: &Plane, base: &Edit, faces: &[Box4]) -> Res<(Goal, Vec<f32>, f64)> {
        let cur = show(raw, base);
        let look = self.look(&cur)?;
        let s0 = stats(&cur.v, cur.w, cur.h);
        let [med0, a0, b0, top0, clip0] = [s0.med, s0.p25, s0.p75, s0.p995, s0.clip].map(|v| v as f64);
        let t0 = Goal::of(&s0);
        let better = self.taste.better(&cur);
        let tv = taste::tone(&cur, faces);
        let [med, p25, p75, p995, p005, colour, _] = self.taste.guess(&tv, &taste::tone(&better, faces), &look);
        let mut t = Goal { med, p25, p75, p995: p995.min(0.99), p005: p005.max(0.0), spread: p75 - p25, hot: s0.hot as f64 + 0.004, colour: colour * 100.0, ..t0 };
        // bộ đoán học từ ảnh sân đêm: cảnh lạ, hoặc khung không có vùng tối (ban ngày), thì tin ít đi
        let sure = ((1.5 - self.taste.novelty(&look)) / 0.5).clamp(0.25, 1.0).min(((0.42 - a0) / 0.17).clamp(0.25, 1.0));
        if sure < 0.999 {
            let mid = (stats(&better.v, better.w, better.h).med as f64 + t0.med) / 2.0;
            let mix = |a: &mut f64, b: f64| *a = sure * *a + (1.0 - sure) * b;
            mix(&mut t.med, mid);
            mix(&mut t.p25, t0.p25 + (mid - t0.med) * 0.8);
            mix(&mut t.p995, t0.p995);
            mix(&mut t.p005, t0.p005);
            mix(&mut t.spread, t0.spread);
            mix(&mut t.colour, t0.colour);
            t.p75 = t.p25 + t.spread;
        }
        let by_skin = tv[17] > 0.0;
        // ảnh chân dung: 0 không phải, 1 chắc chắn. Quá ba người chính là ảnh tập thể
        let main = faces.iter().map(|f| f[2] * f[3]).fold(0f32, f32::max);
        let few = faces.iter().filter(|f| f[2] * f[3] >= 0.3 * main).count() <= 3;
        let posed = if by_skin && few { ((self.taste.posed(&look) - 0.5) / 0.25).clamp(0.0, 1.0) } else { 0.0 };
        // chụp mẫu trong phòng thì nền trắng cứ để trắng, không như nhà thi đấu
        let inside = ((self.taste.indoor(&look) - 0.4) / 0.2).clamp(0.0, 1.0) * (1.0 - posed);
        // bộ đoán hay để khung tối theo ảnh đêm; quy tắc đo cả khung cho sáng hơn thì nghiêng theo. Đo sáng theo da, hoặc sân cỏ tối, thì thôi
        let up = if by_skin { 0.0 } else { (1.0 - night(&cur, &bands(&cur))) * ((t0.med - t.med).max(0.0) * 0.7).min(0.08) };
        (t.med, t.p25, t.p75) = (t.med + up, t.p25 + up * 0.7, t.p75 + up);
        if inside > 0.0 {
            // trong nhà: giữ dáng biểu đồ của chính ảnh, chỉ dời cho điểm sáng nhất về INDOOR_TOP
            let gain = (linear(INDOOR_TOP) / linear(top0.max(0.05))).clamp(if med0 > 0.55 { 0.6 } else { 0.85 }, 4.0);
            let move_ = |v: f64| display((linear(v) * gain).min(1.0));
            for (v, room) in [(&mut t.med, move_(med0)), (&mut t.p25, move_(a0)), (&mut t.p75, move_(b0)), (&mut t.p995, INDOOR_TOP)] {
                *v += (room - *v) * inside;
            }
        }
        let mut bright = BRIGHT;
        if posed > 0.0 {
            // mặt đã đủ sáng thì cả khung giữ như ảnh gốc, còn tối bao nhiêu thì nâng theo bấy nhiêu
            let need = ((ire(FACE_IRE + POSED.face) - tv[16] as f64) / 0.12).clamp(0.0, 1.0);
            for (v, old, g) in [(&mut t.med, med0, POSED.open), (&mut t.p25, a0, POSED.open + 0.08), (&mut t.p75, b0, POSED.open - 0.08)] {
                *v += (old + (old.max(0.02).powf(g) - old) * need - *v) * posed;
            }
            t.p005 += (t.p005.max(POSED.black) - t.p005) * posed;
            t.colour *= 1.0 - (1.0 - POSED.colour) * posed;
            bright = bright.max(t.med);
        }
        t.spread = t.p75 - t.p25;
        if by_skin {
            (t.face, t.skin, t.top) = (ire(FACE_IRE + POSED.face * posed), ire(SKIN_IRE + POSED.skin * posed), bright.max(med0 + 0.03));
            if inside < 0.5 && clip0 > 0.005 {
                // trời, đèn đã cháy sẵn: để trắng, kéo xuống chỉ ra màu xám
                (t.clip, t.p995) = (t.clip.max(clip0), t.p995.max(top0.min(0.995)));
            }
        }
        Ok((t, look, posed))
    }

    /// Như tune, khi chỉ làm một ảnh và không có thói quen nào.
    pub fn tone(&self, rgb: &Plane, old: &Edit, colour: bool) -> Res<Edit> {
        Ok(self.tune(rgb, old, colour, &[])?.edit)
    }

    /// Đặc trưng cảnh của một ảnh, đo như lúc tune chạy.
    pub fn scene(&self, rgb: &Plane, old: &Edit) -> Res<Vec<i8>> {
        let mut base = old.clone();
        for auto in [std::mem::take(&mut base.auto_lum), std::mem::take(&mut base.auto_mix)] {
            undo(&mut base, auto);
        }
        Ok(habit::pack(&self.look(&show(&small(rgb, 320), &without(&base, &TONE)))?))
    }

    /// Phần thói quen đã học cộng cho ảnh này. Ảnh nào cộng đủ thì cháy thêm nhiều thì cộng bớt lại; người dùng vẫn kéo sáng nhiều lần ở loại
    /// cảnh đó thì là chủ ý, cho cháy thêm nhiều hơn.
    fn habit(&self, raw: &Plane, e: &Edit, look: &[f32], known: &[Sample]) -> Pull {
        let (pull, similar) = habit::predict(known, look);
        if pull == [0.0; 7] {
            return pull;
        }
        let part_of = |f: f32| -> Pull { std::array::from_fn(|k| if k == 0 { (pull[k] * f * 100.0).round_ties_even() / 100.0 } else { (pull[k] * f).round_ties_even() }) };
        let burnt = |f: f32| {
            let v = show(raw, &plus(e, &pull.map(|v| v * f))).v;
            v.chunks_exact(3).filter(|q| q[0].min(q[1]).min(q[2]) > 0.99).count() as f64 / (v.len() / 3) as f64
        };
        let most = burnt(0.0) + 0.03 + 0.12 * (similar as f64 / 12.0).min(1.0);
        [1.0, 0.75, 0.5, 0.25].into_iter().find(|f| burnt(*f) <= most).map_or([0.0; 7], part_of)
    }

    /// rgb: cạnh dài SIDE. colour: đặt luôn Auto của Color Mixer, trừ khi ảnh đã có màu của người dùng ở đó. known: các mẫu đã học.
    pub fn tune(&self, rgb: &Plane, old: &Edit, colour: bool, known: &[Sample]) -> Res<Tuned> {
        let mut mixed = old.clone(); // còn phần Auto của Color Mixer
        let lifted = std::mem::take(&mut mixed.auto_lum);
        undo(&mut mixed, lifted);
        let mut base = mixed.clone();
        let turned = std::mem::take(&mut base.auto_mix);
        undo(&mut base, turned);
        let (w, h) = (rgb.w as f32, rgb.h as f32);
        let people: Vec<Box4> = face::find(&self.face, rgb, 0.6)?.into_iter().take(6).map(|f| [f.at[0] / w, f.at[1] / h, f.at[2] / w, f.at[3] / h]).collect();
        let raw = small(rgb, 320);
        let flat = without(&base, &TONE);
        let faces: Vec<Box4> = people.iter().map(|f| bare(rgb, *f)).collect();
        let (t, look, posed) = self.goal(&raw, &flat, &faces)?;
        let (tiny, keep) = (small(rgb, 240), precious(&people));
        let gap = |s: &(Stats, Option<(f64, f64)>)| s.1.map_or(0.0, |(skin, face)| (skin - t.skin + face - t.face) / 2.0);
        let mut res = tone_to(&tiny.v, tiny.w, tiny.h, &base, &t, &faces, &keep, posed);
        let mut dark = false;
        if !t.skin.is_nan() {
            let now = measure(&show(&raw, &res), &faces);
            // sáng thêm nữa thì cháy: phần da còn thiếu để Color Mixer lo (lift), không đẩy cả ảnh
            dark = gap(&now) < -LIFT_FROM;
            if dark && now.0.med as f64 > BACKLIT && posed < 0.5 {
                let s0 = stats(&show(&raw, &flat).v, raw.w, raw.h);
                let most = |a: f64, b: f32| a.max(b as f64);
                let (p25, p75) = (most(t.p25, s0.p25), most(t.p75, s0.p75));
                let scene = Goal { med: most(t.med, s0.med), p25, p75, p995: most(t.p995, s0.p995), clip: most(t.clip, s0.clip), spread: p75 - p25, skin: f64::NAN, face: f64::NAN, top: f64::NAN, ..t };
                res = tone_to(&tiny.v, tiny.w, tiny.h, &base, &scene, &[], &keep, 0.0);
            }
        }
        // res: thanh sáng tối mới, Color Mixer của người dùng. Trả lại phần Color Mixer tự động đang có, hoặc tính mới
        let own = (HUE..HUE + 24).any(|d| base.get(d) != 0.0);
        let mut pull = self.habit(&raw, &res, &look, known);
        let mut out = res.clone();
        if colour && !base.bw && !own {
            // đo màu trên ảnh sáng tối đúng như người dùng sẽ thấy
            out = mixer(rgb, &plus(&res, &pull));
            TONE.iter().for_each(|d| out.set(*d, res.get(*d)));
        } else {
            (HUE..HUE + 24).for_each(|d| out.set(d, mixed.get(d)));
            out.auto_mix = mixed.auto_mix.clone();
        }
        let before = out.clone();
        if posed > 0.0 {
            let soften = |out: &mut Edit, d: usize, v: f64| out.set(d, (out.get(d) + (v * posed).round() as f32).clamp(-100.0, 100.0));
            soften(&mut out, CLARITY, POSED.clarity);
            if !base.bw {
                soften(&mut out, SATURATION, POSED.saturation);
                if colour && !own {
                    POSED.mix.iter().for_each(|(d, v)| soften(&mut out, *d, *v));
                }
            }
        }
        if dark {
            let lift = self.lift(&tiny, &res, woody(&tiny, &people), &faces, &keep, &gap);
            let toned = out.clone();
            let up: Vec<_> = lift.iter().filter(|l| l.0 != SHADOWS).map(|l| (l.0, l.1 - base.get(l.0))).collect();
            for (k, v) in on_top(&base, &toned, &up).into_iter().chain(lift.iter().copied().filter(|l| l.0 == SHADOWS)) {
                out.set(k, v);
            }
        }
        if dark || posed > 0.0 {
            out.auto_lum = marks(&before, &out, 0..36);
        }
        // thói quen của người dùng nằm trên cùng, không luật nào ở trên lấn mất
        let bare = habit::pulls(&out);
        out = plus(&out, &pull);
        pull = std::array::from_fn(|k| ((habit::pulls(&out)[k] - bare[k]) * 100.0).round() / 100.0); // thanh đã chạm mức cuối thì ghi đúng phần cộng được
        for m in out.auto_lum.iter_mut().filter(|m| m.0 as usize == SHADOWS) {
            (m.1, m.2) = (m.1 + pull[3], m.2 + pull[3]);
        }
        let seen = Seen::new(&show(&raw, &flat).v, &show(&raw, &Edit { skin: Default::default(), ..out.clone() }).v, raw.w, raw.h, &people);
        Ok(Tuned { edit: out, seen, own: pull, look: habit::pack(&look) })
    }

    /// Các thanh phải kéo thêm để da lên đúng mốc: Luminance kênh cam, đỏ; còn thiếu thì thêm Shadows.
    fn lift(&self, p: &Plane, e: &Edit, wood: f64, faces: &[Box4], keep: &[Box4], gap: &dyn Fn(&(Stats, Option<(f64, f64)>)) -> f64) -> Vec<(usize, f32)> {
        let room = 1.0 - 0.6 * ((wood - 0.25) / 0.25).clamp(0.0, 1.0);
        let values = |part: f64, shade: f64| -> Vec<(usize, f32)> {
            let to = |k: usize, v: f64| (k, (e.get(k) as f64 + v).round_ties_even().clamp(-100.0, 100.0) as f32);
            let mut v: Vec<_> = if e.bw { vec![] } else { SKIN.iter().map(|s| to(s.0, s.1 as f64 * room * part)).collect() };
            v.extend((shade > 0.0).then(|| to(SHADOWS, LIFT_SHADOWS as f64 * shade)));
            v
        };
        let seen = |new: &[(usize, f32)]| {
            let mut e = e.clone();
            new.iter().for_each(|(k, v)| e.set(*k, *v));
            show(p, &e)
        };
        // nâng tới mức mặt, áo cháy thêm thì coi như đủ, dù da chưa tới mốc
        let most = burnt(&seen(&[]), keep) + 0.01;
        let miss = |new: &[(usize, f32)]| { let q = seen(new); if burnt(&q, keep) > most { 1.0 } else { gap(&measure(&q, faces)) } };
        // phần nhỏ nhất đủ đưa da tới mốc; 1 nếu hết cỡ vẫn thiếu
        let solve = |f: &dyn Fn(f64) -> Vec<(usize, f32)>| {
            if miss(&f(1.0)) < 0.0 {
                return 1.0;
            }
            let (mut lo, mut hi) = (0.0, 1.0);
            for _ in 0..6 {
                let mid = (lo + hi) / 2.0;
                if miss(&f(mid)) < 0.0 { lo = mid } else { hi = mid }
            }
            hi
        };
        if miss(&[]) > -LIFT_FROM {
            return vec![];
        }
        let part = if e.bw { 0.0 } else { solve(&|x| values(x, 0.0)) };
        if miss(&values(part, 0.0)) > -LIFT_FROM / 2.0 {
            return values(part, 0.0);
        }
        values(part, solve(&|x| values(part, x)))
    }
}

/// Phần điểm có một kênh màu chạm trần trong các khung.
fn burnt(p: &Plane, spots: &[Box4]) -> f64 {
    let (mut hot, mut n) = (0, 0usize);
    for &[x, y, a, b] in spots {
        let span = |v: f32, d: f32, n: usize| ((v * n as f32).max(0.0) as usize).min(n)..(((v + d) * n as f32).max(0.0) as usize + 1).min(n);
        for y in span(y, b, p.h) {
            for q in p.v[y * p.w * 3..][..p.w * 3].chunks_exact(3).take(span(x, a, p.w).end).skip(span(x, a, p.w).start) {
                n += 1;
                hot += (q[0].max(q[1]).max(q[2]) > 0.98) as usize;
            }
        }
    }
    hot as f64 / n.max(1) as f64
}

/// Phần khung có màu như da mà nằm ngoài mọi người (sàn gỗ, sân đất).
fn woody(p: &Plane, faces: &[Box4]) -> f64 {
    let mut like: Vec<bool> = p.v.chunks_exact(3).map(|q| { let [h, s, _] = hsv(q); h > 10.0 && h < 48.0 && s > 0.18 }).collect();
    let (w, h) = (p.w as f32, p.h as f32);
    for &[x, y, a, b] in faces {
        let (x0, x1) = (((x - 1.6 * a) * w).max(0.0) as usize, (((x + 2.6 * a) * w) as usize + 1).min(p.w));
        for y in ((y - 0.3 * b) * h).max(0.0) as usize..(((y + 8.0 * b) * h) as usize + 1).min(p.h) {
            like[y * p.w + x0.min(x1)..y * p.w + x1].fill(false);
        }
    }
    like.iter().filter(|v| **v).count() as f64 / like.len() as f64
}

/// Chỉ Auto của Color Mixer.
pub fn colour(rgb: &Plane, old: &Edit) -> Edit {
    mixer(rgb, old)
}
