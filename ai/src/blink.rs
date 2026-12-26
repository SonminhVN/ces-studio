//! Mắt mở hay nhắm, đang cười hay không, của các khuôn mặt chính trong ảnh. Cùng cách đo với autoedit/ai/faceai.py: độ hở mí so với đường kính mống
//! mắt trên 478 mốc; đầu cúi hay quay ngang nhiều thì không chấm; há miệng to, cười to thì mắt khép là cảm xúc chứ không phải chớp mắt.
use crate::{face, lips, salient, Finder, Net, Res};
use ces_core::{cull::Gaze, plane::{Bytes, Plane}};

const MOST: usize = 5;
const MAIN: f32 = 0.55; // chỉ chấm các mặt cao từ bấy nhiêu lần mặt lớn nhất
const LARGE: f32 = 140.0; // mặt thấp hơn mức này (điểm ảnh) thì đo trên bản ảnh lớn hơn
const LEAST: f32 = 34.0; // vẫn thấp hơn mức này thì không chấm
const JAW: f32 = 0.35;
const SMILE: (f32, f32) = (0.6, 0.2);
/// Mô hình biểu cảm nhận 146 mốc này.
const PICK: [u16; 146] = [0, 1, 4, 5, 6, 7, 8, 10, 13, 14, 17, 21, 33, 37, 39, 40, 46, 52, 53, 54, 55, 58, 61, 63, 65, 66, 67, 70, 78, 80, 81, 82, 84, 87, 88, 91, 93, 95, 103, 105, 107, 109, 127, 132, 133, 136, 144, 145, 146, 148, 149, 150, 152, 153, 154, 155, 157, 158, 159, 160, 161, 162, 163, 168, 172, 173, 176, 178, 181, 185, 191, 195, 197, 234, 246, 249, 251, 263, 267, 269, 270, 276, 282, 283, 284, 285, 288, 291, 293, 295, 296, 297, 300, 308, 310, 311, 312, 314, 317, 318, 321, 323, 324, 332, 334, 336, 338, 356, 361, 362, 365, 373, 374, 375, 377, 378, 379, 380, 381, 382, 384, 385, 386, 387, 388, 389, 390, 397, 398, 400, 402, 405, 409, 415, 454, 466, 468, 469, 470, 471, 472, 473, 474, 475, 476, 477];
const JAW_OPEN: usize = 25;
const SMILES: [usize; 2] = [44, 45];

pub struct Moods(Net);

impl Moods {
    pub fn new(d: Vec<u8>) -> Res<Moods> {
        Net::load(d).map(Moods)
    }
}

/// Độ hở mí so với đường kính mống mắt: 0,5 tới 0,9 là mở, dưới 0,25 là nhắm.
fn lid(p: &[[f32; 3]], up: [usize; 3], low: [usize; 3], iris: [usize; 4]) -> f32 {
    let mid = |v: [usize; 3]| [0, 1].map(|c| v.iter().map(|i| p[*i][c]).sum::<f32>() / 3.0);
    let far = |a: usize, b: usize| (p[a][0] - p[b][0]).hypot(p[a][1] - p[b][1]);
    let (a, b) = (mid(up), mid(low));
    (a[0] - b[0]).hypot(a[1] - b[1]) / (0.5 * (far(iris[0], iris[2]) + far(iris[1], iris[3])) + 1e-6)
}

/// rgb: cạnh dài cull::SIDE; big: bản lớn hơn, cho mặt nhỏ; known: khuôn mặt Eyes::look_faces đã dò trên chính rgb này.
pub fn read(finder: &Finder, moods: &Moods, rgb: &Plane, big: Option<&Bytes>, known: Option<Vec<face::Face>>) -> Res<Gaze> {
    let k = rgb.w as f32 / rgb.fit_size(salient::SIDE).0 as f32;
    let known = match known { Some(f) => f, None => face::find(&finder.face, &rgb.fit(salient::SIDE), 0.6)? };
    let mut found: Vec<face::Face> = known.iter().map(|f| face::Face { at: f.at.map(|v| v * k), points: f.points.map(|p| p.map(|v| v * k)) }).collect();
    found.sort_by(|a, b| (b.at[2] * b.at[3]).total_cmp(&(a.at[2] * a.at[3])));
    found.truncate(MOST);
    let top = found.iter().map(|f| f.at[3]).fold(0.0, f32::max);
    let mut out = Gaze::default();
    let least = |a: Option<f32>, b: f32| Some(a.map_or(b, |a| a.min(b)));
    for f in found.iter().filter(|f| f.at[3] >= MAIN * top) {
        let big = big.filter(|_| f.at[3] < LARGE);
        let k = big.map_or(1.0, |b| b.w as f32 / rgb.w as f32);
        if f.at[3] * k < LEAST { continue }
        let f = face::Face { at: f.at.map(|v| v * k), points: f.points.map(|p| p.map(|v| v * k)) };
        let (p, sure) = match big { Some(b) => lips::depth(&finder.points, b, &f)?, None => lips::depth(&finder.points, rgb, &f)? };
        if sure < 0.6 { continue }
        let open = lid(&p, [159, 158, 160], [145, 153, 144], [469, 470, 471, 472]).max(lid(&p, [386, 385, 387], [374, 380, 373], [474, 475, 476, 477])) * 100.0;
        let tilt = |a: usize, b: usize| { let d: [f32; 3] = std::array::from_fn(|c| p[a][c] - p[b][c]); (d[2], d[0].hypot(d[1])) };
        let ((pz, pf), (yz, yf)) = (tilt(152, 10), tilt(454, 234)); // trán tới cằm, má tới má
        let (pitch, yaw) = ((-pz).atan2(pf).to_degrees(), yz.atan2(yf).to_degrees());
        let mood = moods.0.run([1, 1, PICK.len(), 2], PICK.iter().flat_map(|i| [p[*i as usize][0], p[*i as usize][1]]).collect(), &["t195"])?.remove(0);
        let (jaw, smile) = (mood[JAW_OPEN], (mood[SMILES[0]] + mood[SMILES[1]]) / 2.0);
        out.smile = Some(out.smile.map_or(smile, |s| s.max(smile)));
        if pitch <= -15.0 || yaw.abs() >= 50.0 { continue } // cúi nhìn bóng, quay ngang: mí che mống mắt dù mắt vẫn mở
        let open = open.min(100.0);
        out.open = least(out.open, open);
        if jaw < JAW && !(smile >= SMILE.0 && jaw >= SMILE.1) { out.calm = least(out.calm, open) }
    }
    Ok(out)
}
