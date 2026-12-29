//! Công cụ trên ảnh ở Develop: Crop, ống hút cân bằng trắng, kẻ đường cho Upright, kéo màu trên ảnh. desk.js gửi chỗ chuột theo tỉ lệ của ảnh (0..1,
//! ra ngoài ảnh thì vượt khoảng đó) kèm tên phần vừa nắm.
use super::{develop::Row, form, js, local, panels::{LINE, MIX, MODE}, room::{Glyph, TOOLS}, rub};
use crate::{acts, crew, dials::*, model::*, stage};
use ces_core::{lens::{self, Up}, measure, more::{at, Dial::*}, photo::Edit, plane::Plane};
use dioxus::{core::spawn_forever, prelude::*};

type Frame = [f32; 4];
const FULL: Frame = [0.0, 0.0, 1.0, 1.0];

/// Khung đang cắt dở: (ảnh, khung, khung lúc mở công cụ).
pub static CUT: GlobalSignal<Option<(u32, Frame, Frame)>> = Signal::global(|| None);
/// Tỉ lệ đang chọn: số thứ tự trong SHAPES, và có khoá không. Mặc định kéo tự do.
static SHAPE: GlobalSignal<(usize, bool)> = Signal::global(|| (FREE, false));
const FREE: usize = 2;
const LEAST: f32 = 0.03; // khung nhỏ nhất
/// Các đường đã kẻ cho Upright, đường cuối có thể đang kéo.
static LINES: GlobalSignal<Vec<[f32; 4]>> = Signal::global(Vec::new);
/// Đang kéo: (nắm chỗ nào, chỗ bắt đầu, khung hay thiết lập lúc bắt đầu)
static HELD: GlobalSignal<Option<Held>> = Signal::global(|| None);

#[derive(Clone)]
enum Held {
    Frame(String, [f32; 2], Frame),
    Draw([f32; 2], Frame),               // vẽ khung mới: chỗ đặt chuột, khung đang có
    Turn(f32, f32),                      // góc chuột lúc bắt đầu, góc xoay lúc bắt đầu
    Line,
    Pull(f32, Vec<(usize, f32)>, Edit), // chỗ bắt đầu theo chiều dọc, các thanh sẽ đổi kèm phần của mỗi thanh
}

const SHAPES: [(&str, f32); 10] = [("Theo khung hiện tại", 0.0), ("Như ảnh gốc", -1.0), ("Tự do", -2.0), ("1 x 1", 1.0), ("4 x 5 / 8 x 10", 0.8), ("5 x 7", 5.0 / 7.0), ("2 x 3 / 4 x 6", 2.0 / 3.0), ("3 x 4", 0.75), ("16 x 9", 16.0 / 9.0), ("16 x 10", 1.6)];

/// Tỉ lệ ảnh chưa cắt.
fn whole_ratio(p: &Photo) -> f32 {
    p.w.max(1) as f32 / p.h.max(1) as f32
}

/// Tỉ lệ rộng / cao phải giữ khi kéo khung `f`, tính trong toạ độ 0..1; None: kéo tự do.
fn locked(p: &Photo, f: Frame) -> Option<f32> {
    let (i, on) = *SHAPE.peek();
    let own = whole_ratio(p);
    match SHAPES[i].1 {
        _ if !on => None,
        -2.0 => None,
        -1.0 => Some(1.0),
        0.0 => Some(f[2] / f[3]),
        r => Some(if (r >= 1.0) == (own >= 1.0) { r } else { 1.0 / r } / own), // theo hướng ảnh dọc hay ngang
    }
}

/// Khung mới khi kéo phần `h` đi (dx, dy). rr: tỉ lệ phải giữ.
fn dragged(h: &str, [x, y, w, t]: Frame, dx: f32, dy: f32, rr: Option<f32>) -> Frame {
    if h == "move" {
        return [(x + dx).clamp(0.0, 1.0 - w), (y + dy).clamp(0.0, 1.0 - t), w, t];
    }
    let (l, r, u, d) = (h.contains('l'), h.contains('r'), h.contains('t'), h.contains('b'));
    let (mut x0, mut y0, mut x1, mut y1) = (x, y, x + w, y + t);
    if l { x0 = (x0 + dx).max(0.0).min(x1 - LEAST) }
    if r { x1 = (x1 + dx).min(1.0).max(x0 + LEAST) }
    if u { y0 = (y0 + dy).max(0.0).min(y1 - LEAST) }
    if d { y1 = (y1 + dy).min(1.0).max(y0 + LEAST) }
    let Some(rr) = rr else { return [x0, y0, x1 - x0, y1 - y0] };
    let (mut nw, mut nh) = (x1 - x0, y1 - y0);
    if (l || r) && !(u || d) || (l || r) && nw / nh > rr { nh = nw / rr } else { nw = nh * rr }
    let s = (1.0 / nw).min(1.0 / nh).min(1.0);
    (nw, nh) = (nw * s, nh * s);
    // góc, cạnh đối diện đứng yên; kéo một cạnh thì chiều kia nở đều từ giữa
    let nx = if l { x1 - nw } else if r { x0 } else { x + w / 2.0 - nw / 2.0 };
    let ny = if u { y1 - nh } else if d { y0 } else { y + t / 2.0 - nh / 2.0 };
    [nx.clamp(0.0, 1.0 - nw), ny.clamp(0.0, 1.0 - nh), nw, nh]
}

/// Khung vẽ từ a tới b, theo hướng nào cũng được. None: còn nhỏ quá, coi như chỉ bấm chuột.
fn drawn(a: [f32; 2], b: [f32; 2], rr: Option<f32>) -> Option<Frame> {
    let (a, b) = (a.map(|v| v.clamp(0.0, 1.0)), b.map(|v| v.clamp(0.0, 1.0)));
    let (left, up) = (b[0] < a[0], b[1] < a[1]);
    let (mut w, mut h) = ((b[0] - a[0]).abs(), (b[1] - a[1]).abs());
    if let Some(rr) = rr {
        if w / h.max(1e-6) > rr { h = w / rr } else { w = h * rr }
        let s = (if left { a[0] } else { 1.0 - a[0] } / w.max(1e-6)).min(if up { a[1] } else { 1.0 - a[1] } / h.max(1e-6)).min(1.0);
        (w, h) = (w * s, h * s);
    }
    (w.min(h) >= LEAST).then_some([if left { a[0] - w } else { a[0] }, if up { a[1] - h } else { a[1] }, w, h])
}

/// Khung đang là cả ảnh.
fn whole([_, _, w, h]: Frame) -> bool {
    w > 0.995 && h > 0.995
}

/// Ép khung về tỉ lệ mới, giữ tâm và diện tích nếu được.
fn reshaped([x, y, w, h]: Frame, rr: f32) -> Frame {
    let nw = (w * h * rr).sqrt();
    let s = (1.0 / nw).min(rr / nw).min(1.0);
    let (nw, nh) = (nw * s, nw / rr * s);
    [(x + w / 2.0 - nw / 2.0).clamp(0.0, 1.0 - nw), (y + h / 2.0 - nh / 2.0).clamp(0.0, 1.0 - nh), nw, nh]
}

// ------------------------------------------------------------ cầm, buông công cụ
pub fn toggle(t: Tool) {
    let was = *TOOL.peek();
    hold(if was == t { Tool::None } else { t });
}

/// Đổi công cụ. Khung cắt, đường kẻ của công cụ cũ được nhận luôn.
pub fn hold(t: Tool) {
    let was = *TOOL.peek();
    if was == Tool::Crop { commit_crop() }
    if was == Tool::Lines { commit_lines() }
    *HELD.write() = None;
    if t == Tool::Crop {
        open_crop();
        super::keys::sides();
    }
    if let Tool::Pull(part) = t {
        // mở đúng mục để thấy số đang đổi
        if part == 3 { *LINE.write() = 4 } else if !seen().grey() && *MODE.peek() == 0 && *MIX.peek() != 3 { *MIX.write() = part as usize }
        super::keys::unfold(if part < 3 { "mixer" } else { "curve" });
    }
    LINES.write().clear();
    local::reset();
    form::reset();
    rub::reset();
    *TOOL.write() = t;
    if was == Tool::Crop || t == Tool::Crop {
        js("if (zoom.el) place(zoom.el, 1, 0, 0); cesFit()".into());
    }
}

/// Esc: bỏ những gì đang làm dở.
pub fn drop_tool() {
    if local::cancel() || form::cancel() {
        *DRAFT.write() = None;
        return;
    }
    *CUT.write() = None;
    LINES.write().clear();
    hold(Tool::None);
}

fn open_crop() {
    let Some(p) = current() else { return };
    let c = p.edit.crop().unwrap_or(FULL);
    *CUT.write() = Some((p.id, c, c));
    let mut s = SHAPE.write();
    if !s.1 { s.0 = FREE } else if s.0 < FREE { s.0 = p.edit.crop().is_none() as usize } // đang khoá một tỉ lệ định sẵn thì ảnh sau dùng tiếp
}

fn commit_crop() {
    let Some((id, now, first)) = CUT.write().take() else { return };
    if now == first {
        return;
    }
    let all = whole(now);
    acts::apply(vec![id], "Crop", move |old| { let mut e = old.clone(); e.set_crop((!all).then_some(now)); e });
}

/// Sang ảnh khác lúc đang cắt: nhận khung của ảnh cũ, mở tiếp cho ảnh mới. Rời Develop, Retouch thì buông công cụ của tab đó.
pub fn use_tools() {
    use_effect(|| {
        let (now, page) = (*NOW.read(), *PAGE.read());
        let own = match *TOOL.peek() { Tool::None => true, Tool::Rub => page == Page::Retouch, _ => page == Page::Develop };
        if !own {
            hold(Tool::None);
        } else if *TOOL.peek() == Tool::Crop && CUT.peek().as_ref().map(|c| c.0) != now {
            commit_crop();
            open_crop();
        }
    });
}

pub fn uncrop() {
    acts::apply(targets(), "Bỏ crop", |old| { let mut e = old.clone(); e.set_crop(None); e[Rotate] = 0.0; e });
    if *TOOL.peek() == Tool::Crop { open_crop() }
}

// ------------------------------------------------------------ chuột
/// what: "down", "move", "up", "twice"; part: phần vừa nắm; (x, y): theo tỉ lệ ảnh; tall: chiều cao ảnh trên màn hình; with: 1 đang giữ Shift,
/// cộng 2 đang giữ Ctrl.
pub fn hand(what: &str, part: &str, x: f32, y: f32, tall: f32, with: u8) {
    match *TOOL.peek() {
        Tool::None => {}
        Tool::Crop => crop_hand(what, part, x, y, with),
        Tool::Pipette => if what == "down" && (0.0..1.0).contains(&x) && (0.0..1.0).contains(&y) { pipette(x, y) },
        Tool::Lines => {
            let [x, y] = [x, y].map(|v| v.clamp(0.0, 1.0));
            let mut l = LINES.write();
            match what {
                "down" => {
                    if l.len() >= 4 { l.remove(0); }
                    l.push([x, y, x, y]);
                    *HELD.write() = Some(Held::Line);
                }
                "move" if HELD.peek().is_some() => if let Some(l) = l.last_mut() { (l[2], l[3]) = (x, y) },
                "up" => {
                    if let (Some(_), Some(l)) = (HELD.write().take(), l.last_mut()) { (l[2], l[3]) = (x, y) }
                    l.retain(|l| (l[2] - l[0]).hypot(l[3] - l[1]) > 0.03);
                }
                _ => {}
            }
        }
        Tool::Pull(part) => pull_hand(what, part, x, y, tall),
        Tool::Spot | Tool::Eye | Tool::Mask => local::hand(what, part == "!", x, y, tall),
        Tool::Shape => form::hand(what, x, y),
        Tool::Rub => rub::hand(what, part == "!", x, y),
    }
}

fn crop_hand(what: &str, part: &str, x: f32, y: f32, with: u8) {
    let Some(p) = current() else { return };
    let Some((id, now, first)) = *CUT.peek() else { return };
    // góc của chuột quanh tâm khung, theo điểm ảnh thật
    let angle = || ((y - now[1] - now[3] / 2.0) / whole_ratio(&p)).atan2(x - now[0] - now[2] / 2.0).to_degrees();
    match what {
        "twice" => hold(Tool::None),
        // Ctrl + kéo ở đâu cũng được, hoặc chưa cắt gì mà kéo trong ảnh: vẽ khung mới
        "down" if with & 2 != 0 || part == "move" && whole(now) => *HELD.write() = Some(Held::Draw([x, y], now)),
        "down" => *HELD.write() = Some(if part.is_empty() { Held::Turn(angle(), seen()[Rotate]) } else { Held::Frame(part.into(), [x, y], now) }),
        "move" | "up" => {
            let held = HELD.peek().clone();
            let keep = |f: Frame| locked(&p, f).or((with & 1 != 0).then_some(f[2] / f[3])); // Shift: giữ tỉ lệ trong lúc kéo
            match held {
                Some(Held::Frame(h, from, start)) => *CUT.write() = Some((id, dragged(&h, start, x - from[0], y - from[1], keep(start)), first)),
                Some(Held::Draw(from, start)) => *CUT.write() = Some((id, drawn(from, [x, y], keep(start)).unwrap_or(start), first)),
                Some(Held::Turn(a, start)) => {
                    let v = (((start - (angle() - a) + 540.0).rem_euclid(360.0) - 180.0).clamp(-45.0, 45.0) * 10.0).round() / 10.0;
                    if what == "move" {
                        let mut e = seen();
                        e[Rotate] = v;
                        *DRAFT.write() = Some(e);
                    } else {
                        *DRAFT.write() = None;
                        acts::apply(vec![id], "Angle", move |old| { let mut e = old.clone(); e[Rotate] = v; e });
                    }
                }
                _ => {}
            }
            if what == "up" { *HELD.write() = None }
        }
        _ => {}
    }
}

/// Điểm trên ảnh đang hiện -> điểm trên ảnh chưa cắt.
pub fn uncut(e: &Edit, x: f32, y: f32) -> (f32, f32) {
    let [cx, cy, cw, ch] = e.crop().unwrap_or(FULL);
    (cx + x * cw, cy + y * ch)
}

/// Màu trung bình quanh một điểm.
fn around(p: &Plane, x: f32, y: f32) -> [f32; 3] {
    let at = |v: f32, n: usize| ((v * n as f32) as usize).min(n - 1);
    let (cx, cy, r) = (at(x, p.w), at(y, p.h), (p.w / 400).max(2));
    let part = p.cut(cx.saturating_sub(r), cy.saturating_sub(r), (cx + r + 1).min(p.w), (cy + r + 1).min(p.h));
    std::array::from_fn(|c| part.v.iter().skip(c).step_by(3).sum::<f32>() / (part.v.len() / 3) as f32)
}

/// Bản nhỏ của ảnh đang xem, đã uốn hình, chưa chỉnh màu.
pub async fn small() -> Option<(u32, Edit, Plane)> {
    let p = current()?;
    crew::run(move || {
        let e = p.edit.live();
        let s = crew::small(&p).ok()?.plane();
        Some((p.id, p.edit, lens::before(&s, &e).unwrap_or(s)))
    }).await?
}

fn white_balance(ids: Vec<u32>, (temp, tint): (f32, f32), name: &str) {
    let [temp, tint] = [temp, tint].map(f32::round);
    acts::pull(ids, name, move |old| Edit { temp, tint, ..old.clone() });
}

/// Ống hút: điểm vừa bấm thành xám.
fn pipette(x: f32, y: f32) {
    spawn_forever(async move {
        if let Some((id, e, p)) = small().await {
            let (x, y) = uncut(&e, x, y);
            white_balance(vec![id], measure::wb_from(around(&p, x, y)), "Ống hút cân bằng trắng");
            hold(Tool::None);
        }
    });
}

pub fn auto_wb() {
    spawn_forever(async {
        if let Some((id, _, p)) = small().await {
            white_balance(vec![id], measure::auto_wb(&p), "Auto White Balance");
        }
    });
}

/// Kéo trên ảnh: màu, vùng sáng dưới con trỏ quyết định thanh nào đổi.
fn pull_hand(what: &str, part: u8, x: f32, y: f32, tall: f32) {
    if what == "down" {
        let e = seen();
        *HELD.write() = stage::colour(x, y).map(|c| Held::Pull(y, aimed(c, part, &e), e));
        return;
    }
    let Some(Held::Pull(from, dials, first)) = HELD.peek().clone() else { return };
    let d = (from - y) * tall * 0.5;
    let mut e = first;
    for (i, k) in &dials {
        e.set(*i, (e.get(*i) + d * k).round().clamp(-100.0, 100.0));
    }
    if what == "move" {
        *DRAFT.write() = Some(e);
    } else {
        *DRAFT.write() = None;
        *HELD.write() = None;
        acts::pull(crate::model::hand(), "Kéo trên ảnh", move |old| { let mut o = old.clone(); dials.iter().for_each(|(i, _)| o.set(*i, e.get(*i))); o });
    }
}

/// Các thanh ứng với một màu, kèm phần của mỗi thanh.
fn aimed(c: [f32; 3], part: u8, e: &Edit) -> Vec<(usize, f32)> {
    if part == 3 {
        let l = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
        let zone = [(Split1, CurveShadows), (Split2, CurveDarks), (Split3, CurveLights)].into_iter().find(|(s, _)| l * 100.0 < e[*s]).map_or(CurveHighlights, |t| t.1);
        return vec![(at(zone), 1.0)];
    }
    let (hi, lo) = (c[0].max(c[1]).max(c[2]), c[0].min(c[1]).min(c[2]));
    let d = (hi - lo).max(1e-6);
    let hue = 60.0 * if hi == c[0] { ((c[1] - c[2]) / d).rem_euclid(6.0) } else if hi == c[1] { (c[2] - c[0]) / d + 2.0 } else { (c[0] - c[1]) / d + 4.0 };
    const AT: [f32; 9] = [0.0, 30.0, 60.0, 120.0, 180.0, 240.0, 270.0, 300.0, 360.0];
    let i = (0..8).rev().find(|i| AT[*i] <= hue).unwrap_or(0);
    let t = (hue - AT[i]) / (AT[i + 1] - AT[i]);
    let base = if e.grey() { at(BwRed) } else { 12 + part as usize * 8 };
    [(base + i, 1.0 - t), (base + (i + 1) % 8, t)].into_iter().filter(|t| t.1 > 0.05).collect()
}

// ------------------------------------------------------------ dựng thẳng
/// Tìm đường thẳng trong ảnh rồi đặt Upright. level_only: chỉ xoay (nút Auto của Crop).
pub fn upright(how: Up, level_only: bool) {
    let n = lens::UPS.iter().position(|u| *u == how).unwrap() as f32;
    if how == Up::Guided {
        acts::apply(crate::model::hand(), "Upright: Guided", move |old| up(old, n, [0.0; 3]));
        return hold(Tool::Lines);
    }
    if *TOOL.peek() == Tool::Lines {
        drop_tool();
    }
    if how == Up::Off {
        return acts::apply(crate::model::hand(), "Upright: Off", move |old| up(old, n, [0.0; 3]));
    }
    let Some(p) = current() else { return };
    let id = p.id;
    spawn_forever(async move {
        let Some(got) = crew::run(move || {
            let e = if level_only { p.edit.clone() } else { up(&p.edit, 0.0, [0.0; 3]) };
            let s = crew::proxy(&p).ok()?.plane();
            Some(lens::upright(&lens::before(&s, &e).unwrap_or(s), how))
        }).await.flatten() else { return };
        if level_only {
            acts::apply(vec![id], "Xoay thẳng", move |old| { let mut e = old.clone(); e[Rotate] = ((e[Rotate] + got[0]).clamp(-45.0, 45.0) * 10.0).round() / 10.0; e });
        } else {
            acts::apply(vec![id], &format!("Upright: {how:?}"), move |old| up(old, n, got));
        }
        if got == [0.0; 3] {
            *NOTE.write() = "Không thấy đường thẳng nào rõ để dựa vào".into();
        }
    });
}

fn up(old: &Edit, how: f32, [a, b, c]: [f32; 3]) -> Edit {
    let mut e = old.clone();
    (e[Upright], e[UpRotate], e[UpVertical], e[UpHorizontal]) = (how, a, b, c);
    e
}

fn commit_lines() {
    let l = LINES.peek().clone();
    let Some(p) = current().filter(|_| l.len() >= 2) else { return };
    let got = lens::guided(&l, p.w.max(1) as f64, p.h.max(1) as f64);
    acts::apply(vec![p.id], "Upright: Guided", move |old| up(old, 2.0, got));
}

pub fn auto_noise() {
    let Some(p) = current() else { return };
    let id = p.id;
    spawn_forever(async move {
        if let Some((l, c)) = crew::run(move || crew::real_size(&p).ok().map(|p| measure::noise(&p))).await.flatten() {
            acts::apply(vec![id], "Noise Reduction: Auto", move |old| { let mut e = old.clone(); (e[NrLight], e[NrColour]) = (l, c); e });
        }
    });
}

pub fn auto_grey() {
    spawn_forever(async {
        if let Some((id, _, p)) = small().await {
            let v = measure::auto_grey(&p);
            acts::apply(vec![id], "B&W Mix: Auto", move |old| { let mut e = old.clone(); v.iter().enumerate().for_each(|(i, v)| e.set(at(BwRed) + i, *v)); e });
        }
    });
}

// ------------------------------------------------------------ giao diện
/// Lớp phủ trên ảnh của công cụ đang cầm.
#[component]
pub fn Over() -> Element {
    let t = *TOOL.read();
    let say = match t {
        Tool::None => return rsx! {},
        Tool::Crop => "",
        Tool::Spot | Tool::Eye | Tool::Mask => local::say(),
        Tool::Shape => form::say(),
        Tool::Rub => rub::say(),
        Tool::Pipette => "Bấm vào chỗ đáng lẽ màu xám hoặc trắng",
        Tool::Lines => "Kẻ 2 tới 4 đường dọc theo những cạnh phải thẳng, Enter để xong",
        Tool::Pull(0) => "Hue: kéo lên, xuống trên màu muốn đổi",
        Tool::Pull(1) => "Saturation: kéo lên, xuống trên màu muốn đổi",
        Tool::Pull(2) => "Luminance: kéo lên, xuống trên màu muốn đổi",
        Tool::Pull(_) => "Tone Curve: kéo lên, xuống trên vùng muốn sáng, tối",
    };
    let pc = |v: f32| v * 100.0;
    rsx! {
        if let (Tool::Crop, Some((_, [x, y, w, h], _))) = (t, *CUT.read()) {
            div { class: "grip round" }
            div { class: if whole([x, y, w, h]) { "grip cut whole" } else { "grip cut" }, "data-h": "move", style: "left:{pc(x)}%;top:{pc(y)}%;width:{pc(w)}%;height:{pc(h)}%",
                for k in 0..4 { i { key: "{k}", class: "third t{k}" } }
                for h in ["t", "b", "l", "r", "tl", "tr", "bl", "br"] { b { key: "{h}", class: "h {h}", "data-h": h } }
            }
        } else if matches!(t, Tool::Spot | Tool::Eye | Tool::Mask) {
            local::Shapes {}
        } else if t == Tool::Shape {
            form::Shapes {}
        } else if t == Tool::Rub {
            rub::Shapes {}
        } else {
            div { class: "grip",
                if t == Tool::Lines {
                    svg { view_box: "0 0 100 100", preserve_aspect_ratio: "none",
                        for (i, l) in LINES.read().iter().enumerate() { line { key: "{i}", x1: "{pc(l[0])}", y1: "{pc(l[1])}", x2: "{pc(l[2])}", y2: "{pc(l[3])}" } }
                    }
                }
            }
        }
        if !say.is_empty() { span { class: "badge say", "{say}" } }
    }
}

/// Hàng công cụ dưới histogram: chỉ hình, tên ở chú thích.
#[component]
pub fn Strip() -> Element {
    let now = *TOOL.read();
    rsx! {
        div { class: "strip", role: "toolbar", "aria-label": "Công cụ",
            for (t, d, name, tip) in TOOLS {
                { let on = now == t || t == Tool::Mask && now == Tool::Shape; rsx! { button { key: "{name}", class: if on { "pic on" } else { "pic" }, "aria-pressed": on, "aria-label": name, title: tip, onclick: move |_| if on { hold(Tool::None) } else { toggle(t) }, Glyph { d } } } }
            }
        }
    }
}

/// Hộp của công cụ Crop, trên cùng cột phải.
#[component]
pub fn CropBox() -> Element {
    let (shape, on) = *SHAPE.read();
    let choose = |i: usize, on: bool| {
        *SHAPE.write() = (i, on);
        let Some(p) = current() else { return };
        let c = *CUT.peek();
        let Some((id, now, first)) = c else { return };
        if let Some(rr) = locked(&p, now) {
            *CUT.write() = Some((id, reshaped(now, rr), first));
        }
    };
    rsx! {
        section { class: "panel open toolbox",
            div { class: "ph", span { class: "pt", "Crop & Straighten" } }
            div { class: "pb",
                div { class: "line2",
                    label { class: "cap", r#for: "shape", "Aspect" }
                    select { id: "shape", onchange: move |e| { let i = e.value().parse().unwrap_or(FREE); choose(i, i != FREE) },
                        for (i, (n, _)) in SHAPES.iter().enumerate() { option { key: "{i}", value: "{i}", selected: i == shape, "{n}" } }
                    }
                    button { class: if on { "btn on" } else { "btn" }, "aria-pressed": on, "aria-label": "Khoá tỉ lệ", title: if on { "Đang giữ tỉ lệ. Bấm để kéo tự do" } else { "Đang kéo tự do. Bấm để giữ đúng tỉ lệ của khung này" }, onclick: move |_| if on { choose(FREE, false) } else { choose(0, true) }, if on { "🔒" } else { "🔓" } }
                }
                Row { i: at(Rotate), name: "Angle" }
                div { class: "line2",
                    button { class: "btn", title: "Tự xoay thẳng theo đường chân trời, đường dọc", onclick: |_| upright(Up::Level, true), "Auto" }
                    label { class: "check", title: "Phóng ảnh vừa đủ để mép không hở", input { r#type: "checkbox", checked: seen()[Constrain] != 0.0, onchange: |e| { let v = e.checked() as u8 as f32; acts::apply(crate::model::hand(), "Constrain Crop", move |old| { let mut e = old.clone(); e[Constrain] = v; e }) } } "Constrain to Image" }
                }
                div { class: "line2",
                    button { class: "btn", title: "Cả ảnh, góc 0", onclick: |_| { *SHAPE.write() = (FREE, false); if let Some(c) = CUT.write().as_mut() { c.1 = FULL } acts::apply(NOW.peek().into_iter().collect(), "Angle", |old| { let mut e = old.clone(); e[Rotate] = 0.0; e }) }, "Reset" }
                    i { class: "push" }
                    button { class: "btn", onclick: |_| hold(Tool::None), "Xong" }
                }
                h2 { title: "Crop sâu thì ảnh còn ít điểm ảnh nên mờ. AI dựng lại phần còn lại ở cỡ gấp đôi với cạnh gọn, giữ nguyên màu", "Phục hồi nét sau crop" }
                div { title: "Cắt bỏ từ bấy nhiêu phần trăm ảnh trở lên thì AI mới chạy. 50: khung crop còn nửa tấm ảnh hoặc ít hơn. 0: crop bao nhiêu cũng chạy", Row { i: at(CropFrom), name: "Ngưỡng crop" } }
                div { title: "Mức phục hồi nét: 0 là tắt, 70 là tự nhiên, 100 là nét gắt. Kéo tới đâu thấy tới đó, không phải chạy lại AI", Row { i: at(CropAmt), name: "Độ mạnh AI" } }
                if let Some(p) = current() { p { class: "hint", role: "status", {crate::refine::describe_crop(&p)} } }
                Peek {}
                button { class: "btn wide", title: "Đặt hai thanh trên cho mọi ảnh trong thư mục. AI chỉ chạy ở ảnh crop quá ngưỡng", onclick: |_| {
                    let e = seen();
                    let ids: Vec<u32> = PHOTOS.peek().iter().map(|p| p.id).collect();
                    acts::apply(ids, "Phục hồi nét sau crop", move |old| { let mut o = old.clone(); (o[CropFrom], o[CropAmt]) = (e[CropFrom], e[CropAmt]); o });
                }, "Áp cho cả thư mục" }
                p { class: "hint", "Kéo góc, cạnh để cắt tự do, giữ Shift để giữ tỉ lệ · kéo trong khung để dời · Ctrl + kéo để vẽ khung mới · kéo ngoài khung để xoay · nhấp đúp hoặc Enter để xong · Esc để huỷ" }
            }
        }
    }
}

/// Hai mẩu ảnh cạnh nhau: phóng thường và có AI phục hồi nét, ở giữa khung cắt.
#[component]
fn Peek() -> Element {
    let mut got = use_signal(|| None::<(String, String)>);
    let want = use_memo(|| { let id = (*NOW.read())?; let p = photo(id)?; let c = CUT.read().filter(|c| c.0 == p.id).map(|c| c.1).or_else(|| p.edit.crop()).unwrap_or(FULL); let mut e = seen(); e.set_crop(Some(c)); Some((id, e)) });
    use_effect(move || {
        let w = want();
        static TURN: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
        let me = TURN.fetch_add(1, std::sync::atomic::Ordering::Relaxed) + 1;
        spawn(async move {
            crate::both::pause(500).await; // tay còn đang kéo thì chưa dựng
            if TURN.load(std::sync::atomic::Ordering::Relaxed) != me { return }
            let Some((p, e)) = w.and_then(|(id, e)| Some((photo(id)?, e))) else { return got.set(None) };
            let made = crew::run(move || crate::refine::peek_crop(&p, &e)).await.flatten();
            if TURN.load(std::sync::atomic::Ordering::Relaxed) == me { got.set(made) }
        });
    });
    let Some((plain, ai)) = got() else { return rsx! {} };
    rsx! { div { class: "duo", figure { img { src: plain, alt: "Phóng thường" } figcaption { "Thường" } } figure { img { src: ai, alt: "Có AI phục hồi nét" } figcaption { "AI" } } } }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn close(a: Frame, b: Frame) -> bool {
        a.iter().zip(b).all(|(a, b)| (a - b).abs() < 1e-4)
    }

    #[test]
    fn the_frame_follows_the_hand() {
        let f = [0.2, 0.2, 0.5, 0.5];
        assert!(close(dragged("move", f, 0.9, -0.9, None), [0.5, 0.0, 0.5, 0.5]));
        assert!(close(dragged("br", f, 0.1, 0.2, None), [0.2, 0.2, 0.6, 0.7]));
        assert!(close(dragged("l", f, 0.9, 0.0, None), [0.67, 0.2, 0.03, 0.5]), "không lật ngược khung");
        // giữ tỉ lệ: góc đối diện đứng yên, kéo cạnh thì nở từ giữa
        assert!(close(dragged("tl", f, 0.1, 0.0, Some(1.0)), [0.2, 0.2, 0.5, 0.5]));
        assert!(close(dragged("br", f, 0.2, 0.0, Some(1.0)), [0.2, 0.2, 0.7, 0.7]));
        assert!(close(dragged("r", f, -0.2, 0.0, Some(1.0)), [0.2, 0.3, 0.3, 0.3]));
        for h in ["t", "b", "l", "r", "tl", "tr", "bl", "br", "move"] {
            for (dx, dy) in [(2.0, 2.0), (-2.0, -2.0), (2.0, -2.0), (0.1, -0.3)] {
                for rr in [None, Some(0.6), Some(1.8)] {
                    let [x, y, w, t] = dragged(h, f, dx, dy, rr);
                    assert!(x >= -1e-5 && y >= -1e-5 && x + w <= 1.00001 && y + t <= 1.00001 && w > 0.0 && t > 0.0, "{h} {dx} {dy} {rr:?}");
                    assert!(h == "move" || rr.is_none_or(|r| (w / t - r).abs() < 1e-3), "{h} {rr:?}: {}", w / t);
                }
            }
        }
        assert!(close(reshaped(FULL, 0.5), [0.25, 0.0, 0.5, 1.0]));
        // vẽ khung mới: hướng nào cũng ra cùng một khung, bấm nhẹ thì không tính
        for (a, b) in [([0.2, 0.3], [0.6, 0.9]), ([0.6, 0.9], [0.2, 0.3]), ([0.6, 0.3], [0.2, 0.9])] {
            assert!(close(drawn(a, b, None).unwrap(), [0.2, 0.3, 0.4, 0.6]));
        }
        assert!(drawn([0.5, 0.5], [0.51, 0.9], None).is_none());
        assert!(close(drawn([0.5, 0.5], [2.0, 0.6], Some(1.0)).unwrap(), [0.5, 0.5, 0.5, 0.5]));
        assert!(close(drawn([0.5, 0.2], [0.1, 0.1], Some(1.0)).unwrap(), [0.3, 0.0, 0.2, 0.2]));
    }

    #[test]
    fn a_colour_finds_its_dials() {
        let e = Edit::default();
        assert_eq!(aimed([1.0, 0.0, 0.0], 0, &e), [(12, 1.0)]);
        let mix = aimed([0.0, 1.0, 0.5], 1, &e); // 150 độ: giữa xanh lá và xanh ngọc
        assert!(mix.iter().map(|m| m.0).eq([23, 24]) && mix.iter().all(|m| (m.1 - 0.5).abs() < 0.01), "{mix:?}");
        assert_eq!(aimed([0.1; 3], 3, &e), [(at(CurveShadows), 1.0)]);
        assert_eq!(aimed([0.95; 3], 3, &e), [(at(CurveHighlights), 1.0)]);
    }
}
