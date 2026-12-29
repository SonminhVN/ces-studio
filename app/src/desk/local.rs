//! Chỉnh riêng từng chỗ ở Develop: Spot Removal (Q), Red Eye, Masking (Shift+W). Ở đây là hộp công cụ, hình vẽ phủ trên ảnh và phần chuột;
//! phép tính nằm ở ces_core::local. Mọi toạ độ là trên ảnh chưa cắt khung.
use super::{develop::Slide, js, tools::{self, small, uncut}};
use crate::{acts, dials::*, model::*, refine, stage};
use ces_core::{local::{self, Adj, Eye, Join, Kind, Local, Mask, Part, Spot, Stroke, ADJ}, photo::Edit, plane::lab};
use dioxus::{core::spawn_forever, prelude::*};

type At = (usize, usize); // mask thứ mấy, thành phần thứ mấy của nó

/// Mask và thành phần đang chọn.
static SEL: GlobalSignal<At> = Signal::global(|| (0, 0));
/// Đang chờ vẽ trên ảnh: loại vùng, cách ghép vào mask đang chọn (None: mask mới).
static NEW: GlobalSignal<Option<(Kind, Option<Join>)>> = Signal::global(|| None);
/// Cọ đang dùng (không có điểm nào).
static PEN: GlobalSignal<Stroke> = Signal::global(|| Stroke { size: 0.04, feather: 60.0, flow: 100.0, density: 100.0, erase: false, pts: vec![] });
/// Lớp phủ đỏ: đang bật, và vừa được gọi lại sau khi tự ẩn.
static RED: GlobalSignal<(bool, bool)> = Signal::global(|| (true, false));
/// Hiện hình vẽ của vùng, của chấm trên ảnh.
pub static PINS: GlobalSignal<u8> = Signal::global(|| 0);
/// Chấm mới sẽ như thế nào, và chấm đang chọn.
static DOT: GlobalSignal<(Spot, Option<usize>)> = Signal::global(|| (Spot { at: [0.0; 2], from: [0.0; 2], r: 0.02, heal: true, feather: 50.0, opacity: 100.0 }, None));
static EYE: GlobalSignal<(Eye, Option<usize>)> = Signal::global(|| (Eye { at: [0.0; 2], r: [0.0; 2], pupil: 50.0, darken: 50.0 }, None));
/// Chỉ còn đường nét, để thấy vết bụi.
pub static DUST: GlobalSignal<bool> = Signal::global(|| false);
static GRAB: GlobalSignal<Option<Grab>> = Signal::global(|| None);

#[derive(Clone)]
enum Grab {
    Make(Part, Option<Join>),
    Paint(Stroke, At, Option<Join>, bool), // nét đang vẽ, vào đâu; true: phải tạo thành phần mới
    Move(usize, [f32; 2], Part),           // nắm chỗ nào của hình
    Spot(usize, bool),                     // true: vòng lấy mẫu
    Eye([f32; 2], [f32; 2]),
}

/// Đổi phần chỉnh riêng của ảnh đang xem. last: đã thả tay, ghi một bước vào History.
pub fn alter(name: &str, last: bool, f: impl Fn(&mut Local)) {
    let Some(p) = current() else { return };
    if last {
        *DRAFT.write() = None;
        acts::apply(vec![p.id], name, |old| { let mut e = old.clone(); f(&mut e.local); e });
    } else {
        let mut d = seen();
        f(&mut d.local);
        *DRAFT.write() = Some(d);
    }
}

/// Thêm một thành phần: vào mask thứ `m`, hay thành mask mới. -> chỗ của nó
fn put(l: &mut Local, part: &Part, join: Option<Join>, m: usize) -> At {
    match (join, l.masks.get_mut(m)) {
        (Some(join), Some(k)) => { k.parts.push(Part { join, ..part.clone() }); (m, k.parts.len() - 1) }
        _ => {
            let name = if part.kind.ai() { part.kind.name().to_string() } else { format!("Mask {}", l.masks.len() + 1) };
            l.masks.push(Mask::new(name, part.clone()));
            (l.masks.len() - 1, 0)
        }
    }
}

/// Ghi thành phần mới và chọn nó.
fn add(part: Part, join: Option<Join>) {
    let m = SEL.peek().0;
    let at = put(&mut seen().local, &part, join, m);
    alter(&format!("Mask: {}", part.kind.name()), true, |l| { put(l, &part, join, m); });
    *SEL.write() = at;
    *NEW.write() = None;
    RED.write().1 = false;
}

/// Nút chọn vùng, phím K, M, Shift+M: vùng AI và dải sáng thì có ngay, loại khác thì chờ vẽ trên ảnh.
pub fn begin(kind: Kind, join: Option<Join>) {
    if current().is_none() { return }
    if *TOOL.peek() != Tool::Mask { tools::hold(Tool::Mask) }
    if kind.ai() || kind == Kind::Light {
        add(Part::new(kind), join);
        if let Some(p) = current() { refine::retry(&[p.id]) }
    } else {
        *NEW.write() = Some((kind, join));
    }
}

/// Nút Chủ thể, Nền, Da, Răng: ảnh đã có mask của vùng đó thì mở lại, chưa có thì tạo.
/// Menu Tools: mở Masking rồi chọn luôn một vùng AI.
pub fn region(kind: Kind) {
    if *TOOL.peek() != Tool::Mask { tools::hold(Tool::Mask) }
    pick(kind);
}

fn pick(kind: Kind) {
    match seen().local.masks.iter().position(|m| is_region(m, kind)) {
        Some(i) => choose((i, 0)),
        None => begin(kind, None),
    }
}

fn is_region(m: &Mask, kind: Kind) -> bool {
    matches!(&m.parts[..], [p] if p.kind == kind && !p.invert) && !m.invert
}

fn choose(at: At) {
    *SEL.write() = at;
    *NEW.write() = None;
    RED.write().1 = false;
}

/// Mask cần tô đỏ: tự ẩn khi mask đã có chỉnh, để thấy màu thật; phím O gọi lại.
pub fn veiled(e: &Edit) -> Option<usize> {
    let ((m, _), (on, again)) = (*SEL.read(), *RED.read());
    (*TOOL.read() == Tool::Mask && on).then_some(m).filter(|m| e.local.masks.get(*m).is_some_and(|k| again || k.adj.iter().all(|v| *v == 0.0)))
}

/// Phím O.
pub fn flip_red() {
    let shown = veiled(&seen()).is_some();
    *RED.write() = (!shown, !shown);
}

/// Phím H.
pub fn flip_pins() {
    let now = *PINS.peek();
    *PINS.write() = if now == 2 { 0 } else { 2 };
}

/// Cầm, buông công cụ: bỏ những gì đang vẽ dở.
pub fn reset() {
    *NEW.write() = None;
    *GRAB.write() = None;
    *DUST.write() = false;
    (DOT.write().1, EYE.write().1) = (None, None);
}

/// Esc, Enter: đang chờ vẽ thì thôi vẽ. -> có gì để bỏ không
pub fn cancel() -> bool {
    *GRAB.write() = None;
    NEW.write().take().is_some()
}

/// [ và ]: cỡ cọ, cỡ chấm.
pub fn size(up: bool) {
    let f = if up { 1.15 } else { 1.0 / 1.15 };
    match *TOOL.peek() {
        Tool::Mask => PEN.with_mut(|p| p.size = (p.size * f).clamp(0.005, 0.25)),
        Tool::Spot => dot(true, |s| s.r = (s.r * f).clamp(0.003, 0.15)),
        _ => {}
    }
}

/// Delete: bỏ thứ đang chọn.
pub fn delete() {
    match *TOOL.peek() {
        Tool::Spot => if let Some(i) = DOT.write().1.take() { alter("Xoá chấm", true, |l| if i < l.spots.len() { l.spots.remove(i); }) },
        Tool::Eye => if let Some(i) = EYE.write().1.take() { alter("Xoá Red Eye", true, |l| if i < l.eyes.len() { l.eyes.remove(i); }) },
        Tool::Mask => {
            let (m, k) = *SEL.peek();
            if seen().local.masks.get(m).is_some_and(|m| m.parts.len() > 1 && k < m.parts.len()) {
                alter("Xoá thành phần mask", true, |l| { l.masks[m].parts.remove(k); l.masks[m].parts[0].join = Join::Add; });
                choose((m, 0));
            } else {
                delete_mask();
            }
        }
        _ => {}
    }
}

fn delete_mask() {
    let (m, n) = (SEL.peek().0, seen().local.masks.len());
    if m < n {
        alter("Xoá mask", true, |l| { l.masks.remove(m); });
        choose(((n - 1).saturating_sub(1), 0));
    }
}

/// Đổi chấm đang chọn, và chấm mới về sau cũng như vậy.
fn dot(last: bool, f: impl Fn(&mut Spot)) {
    let sel = { let mut d = DOT.write(); f(&mut d.0); d.1 };
    if let Some(i) = sel {
        alter("Sửa chấm", last, |l| if let Some(s) = l.spots.get_mut(i) { f(s) });
    }
}

fn eye(last: bool, f: impl Fn(&mut Eye)) {
    let sel = { let mut d = EYE.write(); f(&mut d.0); d.1 };
    if let Some(i) = sel {
        alter("Sửa Red Eye", last, |l| if let Some(s) = l.eyes.get_mut(i) { f(s) });
    }
}

// ------------------------------------------------------------ chuột
/// Rộng, cao của ảnh chưa cắt, theo cạnh dài.
pub fn sides() -> [f32; 2] {
    let p = current().unwrap_or_default();
    let (w, h) = (p.w.max(1) as f32, p.h.max(1) as f32);
    [w / w.max(h), h / w.max(h)]
}

pub fn apart(a: [f32; 2], b: [f32; 2]) -> f32 {
    let s = sides();
    ((a[0] - b[0]) * s[0]).hypot((a[1] - b[1]) * s[1])
}

pub fn round([x, y]: [f32; 2]) -> [f32; 2] {
    [(x * 1e4).round() / 1e4, (y * 1e4).round() / 1e4]
}

/// Các chỗ nắm của một hình: Linear: hai đầu, giữa. Radial: tâm, bốn phía.
fn handles(p: &Part) -> Vec<[f32; 2]> {
    let q = p.q;
    match p.kind {
        Kind::Linear => vec![[q[0], q[1]], [q[2], q[3]], [(q[0] + q[2]) / 2.0, (q[1] + q[3]) / 2.0]],
        Kind::Radial => {
            let ((sin, cos), [w, h]) = (q[4].to_radians().sin_cos(), sides());
            let at = |u: f32, v: f32| { let (x, y) = (u * q[2] * w, v * q[3] * h); [q[0] + (x * cos - y * sin) / w, q[1] + (x * sin + y * cos) / h] };
            vec![[q[0], q[1]], at(1.0, 0.0), at(0.0, 1.0), at(-1.0, 0.0), at(0.0, -1.0)]
        }
        _ => vec![],
    }
}

/// Hình sau khi kéo chỗ nắm thứ `i` từ `a` tới `b`.
fn moved(p: &Part, i: usize, a: [f32; 2], b: [f32; 2]) -> Part {
    let (mut o, d) = (p.clone(), [b[0] - a[0], b[1] - a[1]]);
    match (p.kind, i) {
        (Kind::Linear, 0) => { o.q[0] += d[0]; o.q[1] += d[1] }
        (Kind::Linear, 1) => { o.q[2] += d[0]; o.q[3] += d[1] }
        (Kind::Linear, _) => (0..4).for_each(|k| o.q[k] += d[k % 2]),
        (_, 0) => { o.q[0] += d[0]; o.q[1] += d[1] }
        _ => {
            let ((sin, cos), [w, h]) = (p.q[4].to_radians().sin_cos(), sides());
            let (x, y) = ((b[0] - p.q[0]) * w, (b[1] - p.q[1]) * h);
            if i % 2 == 1 { o.q[2] = ((x * cos + y * sin).abs() / w).max(0.005) } else { o.q[3] = ((y * cos - x * sin).abs() / h).max(0.005) }
        }
    }
    o
}

/// alt: đang giữ phím Alt. tall: chiều cao ảnh trên màn hình.
pub fn hand(what: &str, alt: bool, x: f32, y: f32, tall: f32) {
    let e = seen();
    let (x, y) = uncut(&e, x, y);
    let at = [x, y];
    let near = 12.0 / tall.max(1.0) * e.crop().map_or(1.0, |c| c[3]) * sides()[1]; // 12 điểm màn hình
    match *TOOL.peek() {
        Tool::Spot => spot_hand(what, at, &e.local.spots),
        Tool::Eye => eye_hand(what, at, &e.local.eyes),
        Tool::Mask => mask_hand(what, alt, at, near, &e.local),
        _ => {}
    }
}

fn spot_hand(what: &str, at: [f32; 2], all: &[Spot]) {
    let held = GRAB.peek().clone();
    match (what, held) {
        ("down", _) => {
            if let Some((i, from)) = (0..all.len()).rev().flat_map(|i| [(i, false), (i, true)]).find(|(i, from)| apart(if *from { all[*i].from } else { all[*i].at }, at) < all[*i].r) {
                *DOT.write() = (all[i], Some(i));
                *GRAB.write() = Some(Grab::Spot(i, from));
            } else if at.iter().all(|v| (0.0..=1.0).contains(v)) {
                let s = Spot { at: round(at), ..DOT.peek().0 };
                spawn_forever(async move {
                    let Some((id, _, p)) = small().await else { return };
                    let s = Spot { from: round(local::source(&p, at[0], at[1], s.r)), ..s };
                    if current().map(|p| p.id) != Some(id) { return } // đã sang ảnh khác
                    let n = seen().local.spots.len();
                    alter("Spot Removal", true, |l| l.spots.push(s));
                    *DOT.write() = (s, Some(n));
                });
            }
        }
        ("move" | "up", Some(Grab::Spot(i, from))) => {
            alter("Sửa chấm", what == "up", |l| if let Some(s) = l.spots.get_mut(i) { *(if from { &mut s.from } else { &mut s.at }) = round(at.map(|v| v.clamp(0.0, 1.0))) });
            if what == "up" { *GRAB.write() = None }
        }
        _ => {}
    }
}

fn eye_hand(what: &str, at: [f32; 2], all: &[Eye]) {
    let held = GRAB.peek().clone();
    match (what, held) {
        ("down", _) => match all.iter().rposition(|e| ((at[0] - e.at[0]) / e.r[0]).hypot((at[1] - e.at[1]) / e.r[1]) < 1.0) {
            Some(i) => *EYE.write() = (all[i], Some(i)),
            None => { EYE.write().1 = None; *GRAB.write() = Some(Grab::Eye(at, at)) }
        },
        ("move", Some(Grab::Eye(from, _))) => *GRAB.write() = Some(Grab::Eye(from, at)),
        ("up", Some(Grab::Eye(from, _))) => {
            *GRAB.write() = None;
            let r = [(at[0] - from[0]).abs() / 2.0, (at[1] - from[1]).abs() / 2.0];
            if r[0].min(r[1]) < 0.002 { return }
            let new = Eye { at: round([(at[0] + from[0]) / 2.0, (at[1] + from[1]) / 2.0]), r: round(r), ..EYE.peek().0 };
            alter("Red Eye", true, |l| l.eyes.push(new));
            EYE.write().1 = Some(all.len());
        }
        _ => {}
    }
}

fn mask_hand(what: &str, alt: bool, at: [f32; 2], near: f32, l: &Local) {
    let (new, sel, held) = (*NEW.peek(), *SEL.peek(), GRAB.peek().clone());
    let part = l.masks.get(sel.0).and_then(|m| m.parts.get(sel.1));
    match (what, held) {
        ("down", _) => {
            let pen = || { let p = PEN.peek().clone(); Stroke { erase: p.erase || alt, pts: vec![round(at)], ..p } };
            match new {
                Some((Kind::Colour, join)) => return colour(at, join),
                Some((Kind::Brush, join)) => *GRAB.write() = Some(Grab::Paint(pen(), sel, join, true)),
                Some((kind, join)) => {
                    let mut p = Part::new(kind);
                    (p.q[0], p.q[1]) = (at[0], at[1]);
                    if kind == Kind::Linear { (p.q[2], p.q[3]) = (at[0], at[1]) } else { (p.q[2], p.q[3]) = (0.0, 0.0) }
                    *GRAB.write() = Some(Grab::Make(p, join));
                }
                None => match part {
                    Some(p) if p.kind == Kind::Brush => *GRAB.write() = Some(Grab::Paint(pen(), sel, None, false)),
                    Some(p) => if let Some(i) = handles(p).iter().position(|h| apart(*h, at) < near) { *GRAB.write() = Some(Grab::Move(i, at, p.clone())) },
                    None => {}
                },
            }
            let held = GRAB.peek().clone();
            if let Some(Grab::Paint(s, ..)) = held { paint(&s, false) }
        }
        ("move" | "up", Some(Grab::Make(mut p, join))) => {
            let ([w, h], d) = (sides(), apart([p.q[0], p.q[1]], at));
            if p.kind == Kind::Linear { (p.q[2], p.q[3]) = (at[0], at[1]) } else { (p.q[2], p.q[3]) = (((at[0] - p.q[0]).abs()).max(d * 0.3 / w), ((at[1] - p.q[1]).abs()).max(d * 0.3 / h)) }
            p.q.iter_mut().for_each(|v| *v = (*v * 1e4).round() / 1e4);
            if what == "up" {
                *GRAB.write() = None;
                *DRAFT.write() = None;
                if d > 0.01 { add(p, join) } // bấm mà không kéo: vẫn chờ vẽ
            } else {
                *GRAB.write() = Some(Grab::Make(p.clone(), join));
                let mut e = current().map(|p| p.edit).unwrap_or_default();
                let to = put(&mut e.local, &p, join, sel.0);
                *DRAFT.write() = Some(e);
                if join.is_none() { *SEL.write() = to }
            }
        }
        ("move" | "up", Some(Grab::Paint(mut s, to, join, fresh))) => {
            let q = round(at);
            if s.pts.last().is_none_or(|l| apart(*l, q) > 0.001) { s.pts.push(q) }
            *GRAB.write() = Some(Grab::Paint(s.clone(), to, join, fresh));
            paint(&s, what == "up");
            if what == "up" { *GRAB.write() = None }
        }
        ("move" | "up", Some(Grab::Move(i, from, p))) => {
            let new = moved(&p, i, from, at);
            alter("Sửa mask", what == "up", |l| if let Some(p) = l.masks.get_mut(sel.0).and_then(|m| m.parts.get_mut(sel.1)) { p.q = new.q });
            if what == "up" { *GRAB.write() = None }
        }
        _ => {}
    }
}

/// Đặt nét đang vẽ vào chỗ của nó. Tính lại từ thiết lập đã ghi, không cộng dồn vào bản nháp.
fn paint(s: &Stroke, last: bool) {
    let Some(Grab::Paint(_, to, join, fresh)) = GRAB.peek().clone() else { return };
    let place = |l: &mut Local| -> At {
        let at = if fresh { put(l, &Part::new(Kind::Brush), join, to.0) } else { to };
        if let Some(p) = l.masks.get_mut(at.0).and_then(|m| m.parts.get_mut(at.1)) { p.strokes.push(s.clone()) }
        at
    };
    let Some(p) = current() else { return };
    let mut e = p.edit;
    let at = place(&mut e.local);
    if last {
        alter(if s.erase { "Brush: xoá" } else { "Brush" }, true, |l| { place(l); });
        *NEW.write() = None;
    } else {
        *DRAFT.write() = Some(e);
    }
    if *SEL.peek() != at { *SEL.write() = at }
}

/// Dải màu: lấy màu ở điểm vừa bấm.
fn colour(at: [f32; 2], join: Option<Join>) {
    let c = seen().crop().unwrap_or([0.0, 0.0, 1.0, 1.0]);
    let Some(q) = stage::colour((at[0] - c[0]) / c[2], (at[1] - c[1]) / c[3]) else { return };
    let [_, a, b] = lab(q);
    let mut p = Part::new(Kind::Colour);
    (p.q[0], p.q[1]) = (a.round(), b.round());
    add(p, join);
}

/// Vòng màu Phủ màu.
pub fn tint_hand(what: &str, x: f32, y: f32) {
    let (dx, dy) = (x * 2.0 - 1.0, y * 2.0 - 1.0);
    let hue = dy.atan2(dx).to_degrees().rem_euclid(360.0).round();
    let sat = if what == "twice" { 0.0 } else { (dx.hypot(dy).min(1.0) * 100.0).round() };
    if matches!(what, "down" | "move" | "up" | "twice") {
        adjust("phủ màu", !matches!(what, "down" | "move"), |a| (a[Adj::TintHue as usize], a[Adj::TintSat as usize]) = (hue, sat));
    }
}

/// Đổi các thanh riêng của mask đang chọn.
fn adjust(name: &str, last: bool, f: impl Fn(&mut [f32; ADJ])) {
    let m = SEL.peek().0;
    let Some(who) = seen().local.masks.get(m).map(|m| m.name.clone()) else { return };
    if RED.peek().1 { RED.write().1 = false }
    alter(&format!("{who}: {name}"), last, |l| if let Some(m) = l.masks.get_mut(m) { f(&mut m.adj) });
}

/// Đổi thành phần đang chọn.
fn part(last: bool, f: impl Fn(&mut Part)) {
    let (m, k) = *SEL.peek();
    alter("Sửa mask", last, |l| if let Some(p) = l.masks.get_mut(m).and_then(|m| m.parts.get_mut(k)) { f(p) });
}

fn mask(name: &str, last: bool, f: impl Fn(&mut Mask)) {
    let m = SEL.peek().0;
    alter(name, last, |l| if let Some(m) = l.masks.get_mut(m) { f(m) });
}

// ------------------------------------------------------------ hình vẽ trên ảnh
/// Câu nhắc trên ảnh.
pub fn say() -> &'static str {
    match (*TOOL.read(), *NEW.read()) {
        (Tool::Spot, _) => "Bấm vào vết bụi, mụn. Kéo vòng lấy mẫu để đổi chỗ lấy, [ ] đổi cỡ",
        (Tool::Eye, _) => "Kéo một khung quanh mắt đỏ",
        (_, Some((Kind::Linear, _))) => "Kéo trên ảnh để tạo Linear Gradient",
        (_, Some((Kind::Radial, _))) => "Kéo từ tâm ra để tạo Radial Gradient",
        (_, Some((Kind::Brush, _))) => "Tô lên vùng cần chỉnh, giữ Alt để xoá, [ ] đổi cỡ cọ",
        (_, Some((Kind::Colour, _))) => "Bấm vào màu cần chọn",
        _ => "",
    }
}

#[component]
pub fn Shapes() -> Element {
    let (tool, e, [w, h]) = (*TOOL.read(), seen(), sides());
    let [cx, cy, cw, ch] = e.crop().unwrap_or([0.0, 0.0, 1.0, 1.0]);
    let (vw, vh) = (cw * w * 1000.0, ch * h * 1000.0); // đơn vị vẽ vuông vắn, khung hình tròn không méo
    let to = |[x, y]: [f32; 2]| [(x - cx) * w * 1000.0, (y - cy) * h * 1000.0];
    let (sel, new, pins) = (*SEL.read(), *NEW.read(), *PINS.read() != 2);
    let part = e.local.masks.get(sel.0).and_then(|m| m.parts.get(sel.1)).cloned();
    // vòng cỡ cọ đi theo chuột
    let ring = match tool {
        Tool::Spot => Some(DOT.read().0.r),
        Tool::Mask if new.map(|n| n.0) == Some(Kind::Brush) || new.is_none() && part.as_ref().is_some_and(|p| p.kind == Kind::Brush) => Some(PEN.read().size),
        _ => None,
    };
    let part = part.filter(|_| tool == Tool::Mask && pins);
    let eyes: Vec<(Eye, bool)> = if tool == Tool::Eye { e.local.eyes.iter().enumerate().map(|(i, y)| (*y, EYE.read().1 == Some(i))).collect() } else { vec![] };
    let spots: Vec<(Spot, bool)> = if tool == Tool::Spot && pins { e.local.spots.iter().enumerate().map(|(i, s)| (*s, DOT.read().1 == Some(i))).collect() } else { vec![] };
    let frame = match &*GRAB.read() { Some(Grab::Eye(a, b)) if tool == Tool::Eye => Some((to(*a), to(*b))), _ => None };
    rsx! {
        div { class: if ring.is_some() { "grip bare" } else { "grip" },
            svg { view_box: "0 0 {vw} {vh}", preserve_aspect_ratio: "none",
                if let Some(p) = part {
                    if p.kind == Kind::Linear {
                        { let ([ax, ay], [bx, by]) = (to([p.q[0], p.q[1]]), to([p.q[2], p.q[3]]));
                          let n = (bx - ax).hypot(by - ay).max(1.0); let (nx, ny) = ((ay - by) / n * 3000.0, (bx - ax) / n * 3000.0);
                          let rows = [(ax, ay), ((ax + bx) / 2.0, (ay + by) / 2.0), (bx, by)];
                          rsx! { for (i, (x, y)) in rows.into_iter().enumerate() { line { key: "{i}", class: if i == 1 { "faint" }, x1: "{x - nx}", y1: "{y - ny}", x2: "{x + nx}", y2: "{y + ny}" } } } }
                    }
                    if p.kind == Kind::Radial {
                        { let [x, y] = to([p.q[0], p.q[1]]); let k = 1.0 - (p.q[5] / 100.0).max(0.01);
                          rsx! { for (i, k) in [1.0, k].into_iter().enumerate() { ellipse { key: "{i}", class: if i == 1 { "faint" }, cx: "{x}", cy: "{y}", rx: "{p.q[2] * w * 1000.0 * k}", ry: "{p.q[3] * h * 1000.0 * k}", transform: "rotate({p.q[4]} {x} {y})" } } } }
                    }
                }
                for (i, (s, on)) in spots.iter().enumerate() {
                    { let ([x, y], [u, v]) = (to(s.at), to(s.from)); rsx! { g { key: "{i}", class: if *on { "on" }, circle { cx: "{x}", cy: "{y}", r: "{s.r * 1000.0}" } if *on { circle { class: "faint", cx: "{u}", cy: "{v}", r: "{s.r * 1000.0}" } line { class: "faint", x1: "{x}", y1: "{y}", x2: "{u}", y2: "{v}" } } } } }
                }
                for (i, (y, on)) in eyes.iter().enumerate() {
                    { let [cx, cy] = to(y.at); rsx! { g { key: "e{i}", class: if *on { "on" }, ellipse { cx: "{cx}", cy: "{cy}", rx: "{y.r[0] * w * 1000.0}", ry: "{y.r[1] * h * 1000.0}" } } } }
                }
                if let Some(([ax, ay], [bx, by])) = frame { ellipse { cx: "{(ax + bx) / 2.0}", cy: "{(ay + by) / 2.0}", rx: "{(ax - bx).abs() / 2.0}", ry: "{(ay - by).abs() / 2.0}" } }
            }
            if let (Some(p), None) = (e.local.masks.get(sel.0).and_then(|m| m.parts.get(sel.1)).filter(|_| tool == Tool::Mask && pins), new) {
                for (i, q) in handles(p).into_iter().enumerate() { b { key: "{i}", class: "pin", style: "left:{(q[0] - cx) / cw * 100.0}%;top:{(q[1] - cy) / ch * 100.0}%" } }
            }
            if let Some(r) = ring { i { class: "ring", style: "width:{r * 2000.0 / vw * 100.0}%" } }
        }
    }
}

// ------------------------------------------------------------ hộp công cụ ở cột phải
#[component]
pub fn Box_(title: &'static str, children: Element) -> Element {
    rsx! { section { class: "panel open toolbox", div { class: "ph", span { class: "pt", "{title}" } } div { class: "pb", {children} } } }
}

/// Hàng đầu của ngăn Masking: hai trang.
#[component]
pub fn Tabs(here: Tool) -> Element {
    rsx! {
        div { class: "pages",
            for (t, name, tip) in [(Tool::Mask, "Mask", "Chọn vùng rồi chỉnh màu, ánh sáng riêng cho vùng đó"), (Tool::Shape, "Nắn dáng", "Bóp mặt, chỉnh form người, nắn tay từng chỗ")] {
                button { key: "{name}", class: if t == here { "on" }, title: tip, onclick: move |_| if t != here { tools::hold(t) }, "{name}" }
            }
        }
    }
}

#[component]
pub fn SpotBox() -> Element {
    let ((s, sel), n) = (*DOT.read(), seen().local.spots.len());
    rsx! {
        Box_ { title: "Spot Removal",
            div { class: "tabs3", for (heal, name) in [(true, "Heal"), (false, "Clone")] { button { key: "{name}", class: if s.heal == heal { "on" }, onclick: move |_| dot(true, move |s| s.heal = heal), "{name}" } } }
            Slide { name: "Size", v: s.r * 100.0, min: 0.3, max: 15.0, step: 0.1, rest: 2.0, on: |(v, last): (f32, bool)| dot(last, move |s| s.r = v / 100.0) }
            Slide { name: "Feather", v: s.feather, max: 100.0, rest: 50.0, on: |(v, last): (f32, bool)| dot(last, move |s| s.feather = v) }
            Slide { name: "Opacity", v: s.opacity, max: 100.0, rest: 100.0, on: |(v, last): (f32, bool)| dot(last, move |s| s.opacity = v) }
            label { class: "check", title: "Chỉ còn đường nét, đốm bụi hiện rõ trên nền trắng", input { r#type: "checkbox", checked: *DUST.read(), onchange: |e| *DUST.write() = e.checked() } "Hiện vết bụi" }
            div { class: "pair",
                button { disabled: sel.is_none(), title: "Delete", onclick: |_| delete(), "Xoá chấm chọn" }
                button { disabled: n == 0, onclick: |_| { DOT.write().1 = None; alter("Xoá hết chấm", true, |l| l.spots.clear()) }, "Xoá hết" }
            }
            button { class: "main full", onclick: |_| tools::hold(Tool::None), "Xong" }
            p { class: "hint", "Bấm vào vết bụi, mụn: app tự chọn chỗ lấy mẫu. Kéo vòng lấy mẫu để đổi. Đang có {n} chấm." }
        }
    }
}

#[component]
pub fn EyeBox() -> Element {
    let ((e, sel), n) = (*EYE.read(), seen().local.eyes.len());
    rsx! {
        Box_ { title: "Red Eye",
            Slide { name: "Pupil Size", v: e.pupil, max: 100.0, rest: 50.0, on: |(v, last): (f32, bool)| eye(last, move |e| e.pupil = v) }
            Slide { name: "Darken", v: e.darken, max: 100.0, rest: 50.0, on: |(v, last): (f32, bool)| eye(last, move |e| e.darken = v) }
            div { class: "pair",
                button { disabled: sel.is_none(), title: "Delete", onclick: |_| delete(), "Xoá mắt chọn" }
                button { disabled: n == 0, onclick: |_| { EYE.write().1 = None; alter("Xoá hết Red Eye", true, |l| l.eyes.clear()) }, "Xoá hết" }
            }
            button { class: "main full", onclick: |_| tools::hold(Tool::None), "Xong" }
            p { class: "hint", "Kéo một khung quanh mắt đỏ. Bấm vào một mắt để chọn lại." }
        }
    }
}

const HUES: &str = "linear-gradient(90deg,#4fd1c5,#4f7be0,#c04fd1,#e04040,#d9a93a,#5fbf4d,#4fd1c5)";
type Dials = &'static [(Adj, &'static str, f32, f32, f32, &'static str)]; // thanh, tên, nhỏ nhất, lớn nhất, bước, màu rãnh
const GROUPS: [(&str, Dials); 4] = [
    ("Ánh sáng", &[(Adj::Exposure, "Exposure", -4.0, 4.0, 0.05, ""), (Adj::Contrast, "Contrast", -100.0, 100.0, 1.0, ""), (Adj::Highlights, "Highlights", -100.0, 100.0, 1.0, ""), (Adj::Shadows, "Shadows", -100.0, 100.0, 1.0, ""), (Adj::Whites, "Whites", -100.0, 100.0, 1.0, ""), (Adj::Blacks, "Blacks", -100.0, 100.0, 1.0, "")]),
    ("Màu", &[(Adj::Temp, "Temp", -100.0, 100.0, 1.0, TEMP), (Adj::Tint, "Tint", -100.0, 100.0, 1.0, TINT), (Adj::Hue, "Hue", -180.0, 180.0, 1.0, HUES), (Adj::Saturation, "Saturation", -100.0, 100.0, 1.0, "linear-gradient(90deg,#777,#e04040)")]),
    ("Hiệu ứng", &[(Adj::Texture, "Texture", -100.0, 100.0, 1.0, ""), (Adj::Clarity, "Clarity", -100.0, 100.0, 1.0, ""), (Adj::Dehaze, "Dehaze", -100.0, 100.0, 1.0, "")]),
    ("Chi tiết", &[(Adj::Sharpness, "Sharpness", -100.0, 100.0, 1.0, ""), (Adj::Noise, "Noise", 0.0, 100.0, 1.0, "")]),
];

/// Các thanh riêng của một loại thành phần: (chỗ trong q, tên, nhỏ nhất, lớn nhất, mức ban đầu).
fn knobs(k: Kind) -> &'static [(usize, &'static str, f32, f32, f32)] {
    match k {
        Kind::Radial => &[(5, "Feather", 0.0, 100.0, 50.0), (4, "Góc xoay", -180.0, 180.0, 0.0)],
        Kind::Light => &[(0, "Từ độ sáng", 0.0, 100.0, 50.0), (1, "Đến độ sáng", 0.0, 100.0, 100.0), (2, "Độ mềm", 0.0, 100.0, 50.0)],
        Kind::Colour => &[(2, "Độ rộng màu", 0.0, 100.0, 50.0)],
        k if k.ai() => &[(0, "Nở / co mép", -100.0, 100.0, 0.0), (1, "Feather", 0.0, 100.0, 0.0)],
        _ => &[],
    }
}

#[component]
pub fn MaskBox() -> Element {
    let (e, sel, new, red) = (seen(), *SEL.read(), *NEW.read(), *RED.read());
    let mut naming = use_signal(|| None::<usize>);
    let all = &e.local.masks;
    let now = all.get(sel.0).cloned();
    let p = now.as_ref().and_then(|m| m.parts.get(sel.1)).cloned();
    let brush = new.map_or(p.as_ref().is_some_and(|p| p.kind == Kind::Brush), |n| n.0 == Kind::Brush);
    let pen = PEN.read().clone();
    let say = match current() {
        _ if all.is_empty() => "Bấm Chủ thể hoặc Nền: AI tự chọn vùng, rồi kéo các thanh bên dưới để chỉnh riêng vùng đó.".to_string(),
        Some(p) => { let s = refine::describe_masks(&p); if !s.is_empty() || e.local.needs().is_empty() { s } else { "Copy, Sync mask này sang ảnh khác: AI tự tìm lại vùng của từng ảnh.".into() } }
        None => String::new(),
    };
    let off = now.is_none();
    let (hue, sat) = now.as_ref().map_or((0.0, 0.0), |m| (m.adj[Adj::TintHue as usize], m.adj[Adj::TintSat as usize]));
    let (sin, cos) = hue.to_radians().sin_cos();
    rsx! {
        section { class: "panel open toolbox",
            Tabs { here: Tool::Mask }
            div { class: "pb",
            div { class: "regions",
                for (k, tip) in [(Kind::Subject, "AI tìm người trong ảnh, rồi chỉnh màu và ánh sáng riêng cho họ"), (Kind::Back, "Mọi thứ phía sau chủ thể: làm tối nền, bớt màu nền..."), (Kind::Skin, "AI tìm da mặt, tay, chân của mọi người trong ảnh"), (Kind::Teeth, "AI tìm răng của mọi người đang cười. Muốn làm trắng nhanh: tab Retouch, mục Làm trắng răng")] {
                    button { key: "{k.name()}", class: if now.as_ref().is_some_and(|m| is_region(m, k)) { "top on" } else { "top" }, title: tip, onclick: move |_| pick(k), "{k.name()}" }
                }
                for (k, name, tip) in [(Kind::Sky, "Bầu trời", "AI tìm bầu trời"), (Kind::Brush, "Brush", "Tô vùng bằng cọ (K)"), (Kind::Linear, "Linear", "Linear Gradient: kéo trên ảnh (M)"), (Kind::Radial, "Radial", "Radial Gradient: kéo từ tâm (Shift+M)"), (Kind::Colour, "Dải màu", "Bấm chọn màu trên ảnh"), (Kind::Light, "Dải sáng", "Chọn theo độ sáng")] {
                    button { key: "{name}", class: if new == Some((k, None)) { "on" }, title: tip, onclick: move |_| begin(k, None), "{name}" }
                }
            }
            if !say.is_empty() { p { class: "hint", role: "status", "{say}" } }
            div { class: "masks",
                for (i, m) in all.iter().enumerate() {
                    div { key: "{i}", class: if i == sel.0 { "on" }, onclick: move |_| choose((i, 0)), ondoubleclick: move |_| naming.set(Some(i)),
                        input { r#type: "checkbox", "aria-label": "Bật mask {m.name}", checked: m.on, onclick: |e| e.stop_propagation(), onchange: move |e| { let on = e.checked(); alter(if on { "Bật mask" } else { "Tắt mask" }, true, move |l| if let Some(m) = l.masks.get_mut(i) { m.on = on }) } }
                        if naming() == Some(i) {
                            input { r#type: "text", value: "{m.name}", "aria-label": "Tên mask", onmounted: move |e| async move { let _ = e.set_focus(true).await; }, onblur: move |_| naming.set(None),
                                onchange: move |e| { let t: String = e.value().trim().chars().take(60).collect(); if !t.is_empty() { alter("Đổi tên mask", true, |l| if let Some(m) = l.masks.get_mut(i) { m.name = t.clone() }) } naming.set(None) } }
                        } else { span { title: "Nhấp đúp để đổi tên", "{m.name}" } }
                    }
                }
            }
            if let Some(m) = &now {
                if m.parts.len() > 1 {
                    div { class: "masks parts",
                        for (k, p) in m.parts.iter().enumerate() { div { key: "{k}", class: if k == sel.1 { "on" }, onclick: move |_| choose((sel.0, k)), span { { match p.join { _ if k == 0 => "", Join::Add => "+ ", Join::Sub => "− ", Join::Cross => "∩ " } } "{p.kind.name()}" } } }
                    }
                }
                div { class: "joins",
                    for (j, name, tip) in [(Join::Add, "Thêm ▾", "Thêm vùng vào mask"), (Join::Sub, "Trừ ▾", "Trừ vùng khỏi mask"), (Join::Cross, "Giao ▾", "Giữ phần giao với vùng mới")] {
                        select { key: "{name}", title: tip, "aria-label": tip, onchange: move |e| { if let Some(k) = e.value().parse::<usize>().ok().and_then(|i| local::KINDS.get(i)) { begin(*k, Some(j)) } js("document.querySelectorAll('.joins select').forEach(s => s.value = '')".into()) },
                            option { value: "", selected: true, "{name}" }
                            for (i, k) in local::KINDS.iter().enumerate() { option { key: "{i}", value: "{i}", "{k.name()}" } }
                        }
                    }
                    button { title: "Xoá thành phần đang chọn, hoặc cả mask nếu chỉ còn một (Delete)", onclick: |_| delete(), "Xoá" }
                }
                div { class: "ticks",
                    label { class: "check", input { r#type: "checkbox", checked: m.invert, onchange: |e| { let v = e.checked(); mask("Đảo mask", true, move |m| m.invert = v) } } "Đảo mask" }
                    label { class: "check", title: "Tô đỏ vùng đang chọn. Tự ẩn khi bắt đầu kéo thanh để thấy màu thật; O để hiện lại", input { r#type: "checkbox", checked: red.0, onchange: |e| *RED.write() = (e.checked(), e.checked()) } "Phủ đỏ (O)" }
                }
            }
            if brush {
                h2 { "Cọ" }
                div { class: "tabs3", for (v, name) in [(false, "Tô"), (true, "Xoá (Alt)")] { button { key: "{name}", class: if pen.erase == v { "on" }, onclick: move |_| PEN.write().erase = v, "{name}" } } }
                Slide { name: "Size", v: pen.size * 100.0, min: 0.5, max: 25.0, step: 0.1, rest: 4.0, on: |(v, _): (f32, bool)| PEN.write().size = v / 100.0 }
                Slide { name: "Feather", v: pen.feather, max: 100.0, rest: 60.0, on: |(v, _): (f32, bool)| PEN.write().feather = v }
                Slide { name: "Flow", v: pen.flow, min: 1.0, max: 100.0, rest: 100.0, on: |(v, _): (f32, bool)| PEN.write().flow = v }
                Slide { name: "Density", v: pen.density, min: 1.0, max: 100.0, rest: 100.0, on: |(v, _): (f32, bool)| PEN.write().density = v }
            }
            if let (Some(p), None) = (&p, new) {
                for (i, name, min, max, rest) in knobs(p.kind).iter().copied() {
                    Slide { key: "{name}", name, v: p.q[i], min, max, rest, on: move |(v, last): (f32, bool)| part(last, move |p| p.q[i] = v) }
                }
            }
            div { class: if off { "off" },
                Slide { name: "Amount", v: now.as_ref().map_or(100.0, |m| m.amount), max: 200.0, rest: 100.0, on: |(v, last): (f32, bool)| mask("Sửa mask: Amount", last, move |m| m.amount = v) }
                for (title, rows) in GROUPS {
                    h2 { key: "{title}", "{title}" }
                    for (a, name, min, max, step, groove) in rows.iter().copied() {
                        Slide { key: "{name}", name, v: now.as_ref().map_or(0.0, |m| m.adj[a as usize]), min, max, step, groove: groove.to_string(), on: move |(v, last): (f32, bool)| adjust(name, last, move |k| k[a as usize] = v) }
                    }
                    if title == "Màu" {
                        div { class: "tint", span { "Phủ màu" } div { class: "wheel small", "data-pad": "tint", title: "Phủ một màu lên vùng mask: kéo ra xa tâm để đậm hơn, nhấp đúp để bỏ", i { style: "left:{50.0 + sat / 2.0 * cos}%;top:{50.0 + sat / 2.0 * sin}%;background:lch(65% {sat * 0.6} {hue})" } } }
                    }
                }
            }
            div { class: "pair",
                button { disabled: off, onclick: |_| delete_mask(), "Xoá mask" }
                button { disabled: off, title: "Đưa các thanh của mask về 0, giữ vùng chọn", onclick: |_| mask("Mask: reset thanh", true, |m| (m.adj, m.amount) = ([0.0; ADJ], 100.0)), "Reset thanh" }
            }
            button { class: "main full", onclick: |_| tools::hold(Tool::None), "Xong" }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parts_go_where_they_should() {
        let mut l = Local::default();
        assert_eq!(put(&mut l, &Part::new(Kind::Subject), None, 0), (0, 0));
        assert_eq!(put(&mut l, &Part::new(Kind::Brush), Some(Join::Sub), 0), (0, 1));
        assert_eq!(put(&mut l, &Part::new(Kind::Linear), None, 0), (1, 0));
        assert_eq!(put(&mut l, &Part::new(Kind::Light), Some(Join::Add), 9), (2, 0), "mask không còn thì thành mask mới");
        assert_eq!((l.masks[0].name.as_str(), l.masks[1].name.as_str(), l.masks[0].parts[1].join), ("Chủ thể", "Mask 2", Join::Sub));
    }
}
