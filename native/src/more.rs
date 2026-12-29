//! Các mục của Develop ngoài 36 thanh chính: thanh nào, mức nghỉ bao nhiêu, đổi thành bảng số thế nào. Cùng công thức với autoedit/engine/develop.py
//! (parametric_lut, monotone_curve, calibration_matrix) và grade.py.
use crate::photo::Edit;

macro_rules! dials {
    ($($name:ident $rest:literal),* $(,)?) => {
        /// Thứ tự này nằm trong thiết lập đã cất của người dùng: chỉ thêm vào cuối, không chèn, không bỏ.
        #[derive(Clone, Copy, PartialEq, Debug)]
        #[repr(usize)]
        pub enum Dial { $($name),* }
        const REST: &[f32] = &[$($rest),*];
    };
}

dials! {
    // màu, sáng tối
    Profile 0.0, ProfileAmount 100.0, Dehaze 0.0,
    CurveHighlights 0.0, CurveLights 0.0, CurveDarks 0.0, CurveShadows 0.0, Split1 25.0, Split2 50.0, Split3 75.0,
    BwRed 0.0, BwOrange 0.0, BwYellow 0.0, BwGreen 0.0, BwAqua 0.0, BwBlue 0.0, BwPurple 0.0, BwMagenta 0.0,
    ShadowHue 0.0, ShadowSat 0.0, ShadowLum 0.0, MidHue 0.0, MidSat 0.0, MidLum 0.0,
    HighHue 0.0, HighSat 0.0, HighLum 0.0, AllHue 0.0, AllSat 0.0, AllLum 0.0, Blending 50.0, Balance 0.0,
    CalTint 0.0, CalRedHue 0.0, CalRedSat 0.0, CalGreenHue 0.0, CalGreenSat 0.0, CalBlueHue 0.0, CalBlueSat 0.0,
    NrLight 0.0, NrLightDetail 50.0, NrLightContrast 0.0, NrColour 0.0, NrColourDetail 50.0, NrColourSmooth 50.0,
    // ống kính, hình học
    FixCa 0.0, FringePurple 0.0, FringeGreen 0.0, LensVig 0.0, LensVigMid 50.0,
    Distort 0.0, Upright 0.0, UpRotate 0.0, UpVertical 0.0, UpHorizontal 0.0,
    Vertical 0.0, Horizontal 0.0, Rotate 0.0, Aspect 0.0, Scale 100.0, ShiftX 0.0, ShiftY 0.0, Constrain 0.0,
    // khung cắt, theo tỉ lệ của ảnh đã qua hình học
    CropX 0.0, CropY 0.0, CropW 1.0, CropH 1.0,
    // sau khi cắt
    Sharp 0.0, SharpRadius 1.0, SharpDetail 25.0, SharpMask 0.0,
    VigStyle 0.0, Vig 0.0, VigMid 50.0, VigRound 0.0, VigFeather 50.0, VigKeep 0.0,
    Grain 0.0, GrainSize 25.0, GrainRough 50.0,
    // các mục đang tắt bằng công tắc, mỗi mục một bit theo SWITCHES
    Off 0.0,
    // Smart Denoise: mức khử, phục hồi nét, vân mịn; phục hồi nét sau crop: độ mạnh, cắt từ bao nhiêu %; vùng cháy
    Clean 0.0, CleanSharp 50.0, CleanTex 35.0, CropAmt 0.0, CropFrom 50.0, Burn 0.0,
    // Smart Deflicker: mức khử nháy, mức đều sáng
    Flick 0.0, Even 0.0,
    // Auto màu (cast.rs): 0 tắt, 1 đích mặc định, 2 trở lên các đích khác
    Cast 0.0,
}

/// Tên của các thanh trong file preset, trong bản 1.x: 36 thanh chính rồi theo thứ tự Dial.
const NAMES: &str = "temp tint exposure contrast highlights shadows whites blacks texture clarity vibrance saturation \
    hue_red hue_orange hue_yellow hue_green hue_aqua hue_blue hue_purple hue_magenta sat_red sat_orange sat_yellow sat_green sat_aqua sat_blue sat_purple sat_magenta \
    lum_red lum_orange lum_yellow lum_green lum_aqua lum_blue lum_purple lum_magenta \
    profile profile_amount dehaze pc_highlights pc_lights pc_darks pc_shadows pc_split1 pc_split2 pc_split3 \
    bw_red bw_orange bw_yellow bw_green bw_aqua bw_blue bw_purple bw_magenta cg_shadow_h cg_shadow_s cg_shadow_l cg_mid_h cg_mid_s cg_mid_l \
    cg_high_h cg_high_s cg_high_l cg_global_h cg_global_s cg_global_l cg_blend cg_balance \
    cal_shadow_tint cal_red_h cal_red_s cal_green_h cal_green_s cal_blue_h cal_blue_s nr_lum nr_lum_detail nr_lum_contrast nr_color nr_color_detail nr_color_smooth \
    lens_ca defringe_purple defringe_green lens_vig lens_vig_mid lens_distort upright up_rot up_v up_h tr_vertical tr_horizontal rotate tr_aspect tr_scale tr_x tr_y tr_constrain \
    x y w h sharp_amount sharp_radius sharp_detail sharp_masking vig_style vig_amount vig_mid vig_round vig_feather vig_highlights grain_amount grain_size grain_rough \
    off sd_amt sd_sharp sd_tex ca_amt ca_from burn_amt flicker_amt flicker_even auto_cast";

/// Số thứ tự chung của thanh mang tên này.
pub fn by_name(k: &str) -> Option<usize> {
    match k {
        "bw" => Some(BW),
        "curve_rgb" | "curve_r" | "curve_g" | "curve_b" => ["curve_rgb", "curve_r", "curve_g", "curve_b"].iter().position(|c| *c == k).map(|i| CURVE + i),
        _ => NAMES.split_whitespace().position(|n| n == k).map(|i| if i < 36 { i } else { MORE + i - 36 }),
    }
}

/// Mục của hộp Copy, Sync chứa thanh này.
pub fn part_of(i: usize) -> Option<&'static Part> {
    PARTS.iter().find(|p| p.2.iter().any(|s| (s.0..=s.1).contains(&i)))
}

pub const COUNT: usize = REST.len();
const LAST_COLOUR: usize = Dial::NrColourSmooth as usize;

/// Số của mọi thanh ở trên, xếp theo Dial.
#[derive(Clone, PartialEq, Debug)]
pub struct More(pub [f32; COUNT]);

impl Default for More {
    fn default() -> More {
        More(std::array::from_fn(|i| REST[i]))
    }
}

impl std::ops::Index<Dial> for Edit {
    type Output = f32;
    fn index(&self, d: Dial) -> &f32 {
        &self.more.0[d as usize]
    }
}

impl std::ops::IndexMut<Dial> for Edit {
    fn index_mut(&mut self, d: Dial) -> &mut f32 {
        &mut self.more.0[d as usize]
    }
}

impl More {
    /// Những thanh khác mức nghỉ: số lượng, rồi (thứ tự, số).
    pub(crate) fn pack(&self, v: &mut Vec<f32>) {
        let at = v.len();
        v.push(0.0);
        for (i, (a, _)) in self.0.iter().zip(REST).enumerate().filter(|(_, (a, b))| a != b) {
            v.extend([i as f32, *a]);
            v[at] += 1.0;
        }
    }

    /// -> số phần tử đã đọc. Thanh của bản mới hơn mà bản này chưa biết thì bỏ qua.
    pub(crate) fn unpack(&mut self, v: &[f32]) -> Option<usize> {
        let n = *v.first()? as usize;
        for p in v.get(1..1 + n * 2)?.chunks_exact(2) {
            if let Some(o) = self.0.get_mut(p[0] as usize) {
                *o = p[1];
            }
        }
        Some(1 + n * 2)
    }
}

// ------------------------------------------------------------ mọi thiết lập theo một số thứ tự, để chép từng mục
/// 0..36 các thanh chính (Edit::dials), rồi trắng da, Retouch, các ô bật tắt, bốn đường cong, và từ MORE là các thanh ở trên.
pub const SKIN: usize = 36; // Mức, Sáng, Hồng, Đậm
pub const TOUCH: usize = 40; // Heal, Độ nhạy, Cỡ đốm, D&B, Cỡ mảng, Đều màu da, Volumes, Vùng sáng, Vùng tối, Răng, Răng sáng
pub const BW: usize = 51;
pub const LOOK: usize = 52; // kiểu trắng da
const MOLE: usize = 53;
const BODY: usize = 54;
const HALT: usize = 55; // công cụ Retouch đang tắt
pub const CURVE: usize = 60;
pub const MORE: usize = 64;

/// Số thứ tự chung của một thanh.
pub const fn at(d: Dial) -> usize {
    MORE + d as usize
}

impl Edit {
    fn slot(&mut self, i: usize) -> Option<&mut f32> {
        if i < 36 {
            return self.dials().into_iter().nth(i);
        }
        let (s, r) = (&mut self.skin, &mut self.retouch);
        Some(match i {
            36 => &mut s.amt, 37 => &mut s.light, 38 => &mut s.pink, 39 => &mut s.sat,
            40 => &mut r.heal, 41 => &mut r.sens, 42 => &mut r.size, 43 => &mut r.even, 44 => &mut r.patch, 45 => &mut r.tint,
            46 => &mut r.form, 47 => &mut r.high, 48 => &mut r.low, 49 => &mut r.teeth, 50 => &mut r.shine,
            MORE.. => self.more.0.get_mut(i - MORE)?,
            _ => return None,
        })
    }

    pub fn get(&self, i: usize) -> f32 {
        match i {
            BW => self.bw as u8 as f32,
            LOOK => self.skin.look as f32,
            MOLE => self.retouch.mole as u8 as f32,
            BODY => self.retouch.body as u8 as f32,
            HALT => self.retouch.off as f32,
            MORE.. => self.more.0[i - MORE],
            _ => self.clone().slot(i).map_or(0.0, |v| *v),
        }
    }

    pub fn set(&mut self, i: usize, v: f32) {
        match i {
            BW => self.bw = v != 0.0,
            LOOK => self.skin.look = v as u8,
            MOLE => self.retouch.mole = v != 0.0,
            BODY => self.retouch.body = v != 0.0,
            HALT => self.retouch.off = v as u8,
            _ => if let Some(o) = self.slot(i) { *o = v },
        }
    }

    /// Lấy các mục này của `from`.
    pub fn take(&mut self, from: &Edit, what: &[Span]) {
        for i in what.iter().flat_map(|s| s.0..=s.1) {
            if (CURVE..CURVE + 4).contains(&i) {
                self.curves[i - CURVE] = from.curves[i - CURVE].clone();
            } else {
                self.set(i, from.get(i));
            }
        }
    }

    /// Lấy từ `from` một mục của hộp Copy, Sync.
    pub fn take_part(&mut self, from: &Edit, part: &Part) {
        match part.0 {
            "spots" => (self.local.spots, self.local.rubs) = (from.local.spots.clone(), from.local.rubs.clone()),
            "redeye" => self.local.eyes = from.local.eyes.clone(),
            "masks" => self.local.masks = from.local.masks.clone(),
            "shape" => self.local.shape.all = from.local.shape.all, // mức riêng từng người, nét nắn tay gắn với chỗ đứng trong ảnh nên ở lại
            _ => self.take(from, part.2),
        }
    }

    /// Thiết lập thật sự dùng để dựng: mục nào tắt công tắc thì coi như chưa chỉnh.
    pub fn live(&self) -> Edit {
        let (mut e, off) = (self.clone(), self[Dial::Off] as u32);
        for (_, (_, parts)) in SWITCHES.iter().enumerate().filter(|(i, _)| off >> i & 1 == 1) {
            e.take(&Edit::default(), parts);
        }
        e
    }
}

/// Mức nghỉ của thanh thứ i.
pub fn rest(i: usize) -> f32 {
    if i >= MORE { REST[i - MORE] } else { Edit::default().get(i) }
}

/// Từ thanh nào tới thanh nào, kể cả hai đầu.
pub type Span = (usize, usize);

pub const CURVES: [Span; 2] = [(at(Dial::CurveHighlights), at(Dial::Split3)), (CURVE, CURVE + 3)];
pub const MIXER: [Span; 2] = [(12, 35), (at(Dial::BwRed), at(Dial::BwMagenta))];
pub const GRADING: [Span; 1] = [(at(Dial::ShadowHue), at(Dial::Balance))];
pub const DETAIL: [Span; 4] = [(at(Dial::Flick), at(Dial::Even)), (at(Dial::Sharp), at(Dial::SharpMask)), (at(Dial::NrLight), at(Dial::NrColourSmooth)), (at(Dial::Clean), at(Dial::CleanTex))];
pub const LENS: [Span; 1] = [(at(Dial::FixCa), at(Dial::Distort))];
pub const TRANSFORM: [Span; 1] = [(at(Dial::Upright), at(Dial::Constrain))];
pub const EFFECTS: [Span; 1] = [(at(Dial::VigStyle), at(Dial::GrainRough))];
pub const CALIBRATION: [Span; 1] = [(at(Dial::CalTint), at(Dial::CalBlueSat))];
pub const CROP: [Span; 1] = [(at(Dial::CropX), at(Dial::CropH))];

/// Các mục có công tắc bật tắt ở Develop: (tên mục trong giao diện, gồm những gì). Thứ tự là số bit của Dial::Off.
pub const SWITCHES: [(&str, &[Span]); 8] = [
    ("curve", &CURVES), ("mixer", &MIXER), ("grading", &GRADING), ("detail", &DETAIL), ("lens", &LENS), ("transform", &TRANSFORM), ("effects", &EFFECTS), ("calibration", &CALIBRATION),
];

/// Một mục chép được trong hộp Copy / Sync: (mã, tên, gồm những gì). Rỗng: không phải là thanh (xem take_part), hay bản này chưa có (xem ready).
pub type Part = (&'static str, &'static str, &'static [Span]);

pub const PARTS: [Part; 45] = [
    ("treatment", "Treatment & Profile", &[(BW, BW), (at(Dial::Profile), at(Dial::ProfileAmount)), (at(Dial::Cast), at(Dial::Cast))]),
    ("wb", "White Balance", &[(0, 1)]), ("exposure", "Exposure", &[(2, 2)]), ("contrast", "Contrast", &[(3, 3)]), ("highlights", "Highlights", &[(4, 4)]), ("shadows", "Shadows", &[(5, 5)]),
    ("whites", "Whites", &[(6, 6)]), ("blacks", "Blacks", &[(7, 7)]), ("burn", "Vùng cháy (AI)", &[(at(Dial::Burn), at(Dial::Burn))]), ("texture", "Texture", &[(8, 8)]), ("clarity", "Clarity", &[(9, 9)]),
    ("dehaze", "Dehaze", &[(at(Dial::Dehaze), at(Dial::Dehaze))]), ("vibrance", "Vibrance", &[(10, 10)]), ("saturation", "Saturation", &[(11, 11)]),
    ("pcurve", "Parametric Curve", &[CURVES[0]]), ("pointcurve", "Point Curve", &[CURVES[1]]),
    ("hsl", "Mixer (HSL)", &[MIXER[0]]), ("bwmix", "B&W Mix", &[MIXER[1]]), ("skin_tone", "Auto trắng da", &[(SKIN, SKIN + 3), (LOOK, LOOK)]), ("grading", "Color Grading", &GRADING),
    ("sharpen", "Sharpening", &[(at(Dial::Sharp), at(Dial::SharpMask))]), ("smart_dn", "Smart Denoise", &[(at(Dial::Clean), at(Dial::CleanTex))]), ("nr_lum", "Luminance Noise Reduction", &[(at(Dial::NrLight), at(Dial::NrLightContrast))]),
    ("nr_color", "Color Noise Reduction", &[(at(Dial::NrColour), at(Dial::NrColourSmooth))]), ("flicker_rm", "Smart Deflicker (khử nháy, đều sáng)", &[(at(Dial::Flick), at(Dial::Even))]),
    ("lens_ca", "Remove Chromatic Aberration", &[(at(Dial::FixCa), at(Dial::FringeGreen))]), ("lens_distort", "Manual Distortion", &[(at(Dial::Distort), at(Dial::Distort))]), ("lens_vig", "Manual Vignetting", &[(at(Dial::LensVig), at(Dial::LensVigMid))]),
    ("upright_mode", "Upright Mode", &[(at(Dial::Upright), at(Dial::Upright))]), ("upright_tr", "Upright Transforms", &[(at(Dial::UpRotate), at(Dial::UpHorizontal))]), ("manual_tr", "Manual Transform", &[(at(Dial::Vertical), at(Dial::Constrain))]),
    ("pc_vignette", "Post-Crop Vignetting", &[(at(Dial::VigStyle), at(Dial::VigKeep))]), ("grain", "Grain", &[(at(Dial::Grain), at(Dial::GrainRough))]),
    ("spots", "Spot Removal, cọ tẩy", &[]), ("redeye", "Red Eye", &[]), ("crop", "Crop", &CROP), ("crop_ai", "Phục hồi nét sau crop", &[(at(Dial::CropAmt), at(Dial::CropFrom))]), ("calibration", "Calibration", &CALIBRATION),
    ("masks", "Masking", &[]), ("shape", "Nắn dáng", &[]),
    ("rt_heal", "Heal", &[(TOUCH, TOUCH + 2), (MOLE, MOLE)]), ("rt_db", "Dodge & Burn", &[(TOUCH + 3, TOUCH + 5)]), ("rt_vol", "Portrait Volumes", &[(TOUCH + 6, TOUCH + 8)]), ("rt_teeth", "Làm trắng răng", &[(TOUCH + 9, TOUCH + 10)]), ("rt_area", "Vùng da", &[(BODY, HALT)]),
];
/// Mục này đã làm ở bản này chưa.
pub fn ready(p: &Part) -> bool {
    !p.2.is_empty() || matches!(p.0, "spots" | "redeye" | "masks" | "shape")
}
/// Mặc định không chép: những mục gắn với riêng từng tấm.
pub const OWN: [&str; 8] = ["upright_mode", "upright_tr", "manual_tr", "spots", "redeye", "crop", "masks", "shape"];

/// Bố cục hộp Copy / Sync, bốn cột như Lightroom: (nhãn mục cha, các mục con). Một mục con trùng nhãn thì mục cha chính là nó.
pub const COLUMNS: [&[(&str, &[&str])]; 4] = [
    &[("Treatment & Profile", &["treatment"]), ("Basic", &["wb", "exposure", "contrast", "highlights", "shadows", "whites", "blacks", "burn", "texture", "clarity", "dehaze", "vibrance", "saturation"]), ("Curve", &["pcurve", "pointcurve"])],
    &[("Color Mixer", &["hsl", "bwmix", "skin_tone"]), ("Color Grading", &["grading"]), ("Detail", &["sharpen", "smart_dn", "nr_lum", "nr_color", "flicker_rm"]), ("Lens Corrections", &["lens_ca", "lens_distort", "lens_vig"]), ("Transform", &["upright_mode", "upright_tr", "manual_tr"])],
    &[("Effects", &["pc_vignette", "grain"]), ("Remove", &["spots", "redeye"]), ("Crop", &["crop"]), ("Phục hồi nét sau crop", &["crop_ai"]), ("Calibration", &["calibration"])],
    &[("Masking", &["masks"]), ("Nắn dáng", &["shape"]), ("Retouch", &["rt_heal", "rt_db", "rt_vol", "rt_teeth", "rt_area"])],
];

/// Bốn đường cong: chung, đỏ, lục, lam. Mỗi điểm (vào, ra) 0..255; rỗng là đường thẳng.
pub type Curves = [Vec<[f32; 2]>; 4];

const STEPS: usize = 4096;
/// Profile: (tương phản, độ rực, ấm, đẩy riêng xanh lá và xanh trời).
const LOOKS: [(f32, f32, f32, f32); 5] = [(0.18, 0.28, 0.0, 0.0), (0.10, 0.12, 0.0, 0.22), (-0.06, -0.05, 0.08, 0.0), (-0.16, -0.14, 0.0, 0.0), (-0.38, -0.12, 0.0, 0.0)];
pub const PORTRAIT: usize = 3;
pub const MONO: usize = 6;

impl Edit {
    /// Ảnh ra đen trắng.
    pub fn grey(&self) -> bool {
        self.bw || self[Dial::Profile] as usize == MONO
    }

    /// Khung cắt (x, y, rộng, cao) 0..1; None: cả ảnh.
    pub fn crop(&self) -> Option<[f32; 4]> {
        let c = [Dial::CropX, Dial::CropY, Dial::CropW, Dial::CropH].map(|d| self[d]);
        (c != [0.0, 0.0, 1.0, 1.0]).then_some(c)
    }

    pub fn set_crop(&mut self, c: Option<[f32; 4]>) {
        for (d, v) in [Dial::CropX, Dial::CropY, Dial::CropW, Dial::CropH].into_iter().zip(c.unwrap_or([0.0, 0.0, 1.0, 1.0])) {
            self[d] = v;
        }
    }

    /// Không có gì phải làm ở bước chỉnh màu.
    pub(crate) fn no_colour(&self) -> bool {
        !self.bw && self.clone().dials().iter().all(|d| **d == 0.0) && self.curves.iter().all(|c| straight(c)) && self.more.0[..=LAST_COLOUR] == REST[..=LAST_COLOUR]
    }

    /// Hệ số profile đã nhân Amount.
    pub(crate) fn look(&self) -> Option<[f32; 5]> {
        let (i, k) = (self[Dial::Profile] as usize, self[Dial::ProfileAmount] / 100.0);
        let l = LOOKS.get(i.wrapping_sub(1))?;
        (k != 0.0).then(|| [l.0 * k, l.1 * k, l.2 * k, l.3 * k, if i == PORTRAIT { 0.12 * k } else { 0.0 }])
    }

    /// Bảng của ba kênh R, G, B: đường tham số, rồi đường chung, rồi đường riêng.
    pub(crate) fn curve_tables(&self) -> Option<Vec<f32>> {
        let mut whole = self.parametric();
        if !straight(&self.curves[0]) {
            let c = monotone(&self.curves[0]);
            whole = Some(whole.map_or_else(|| c.clone(), |w| through(&w, &c)));
        }
        if whole.is_none() && self.curves[1..].iter().all(|c| straight(c)) {
            return None;
        }
        let whole = whole.unwrap_or_else(line);
        Some(self.curves[1..].iter().flat_map(|c| if straight(c) { whole.clone() } else { through(&whole, &monotone(c)) }).collect())
    }

    /// Đường cong tham số: bốn vùng, ba mốc chia.
    pub fn parametric(&self) -> Option<Vec<f32>> {
        use Dial::*;
        let v = [CurveShadows, CurveDarks, CurveLights, CurveHighlights].map(|d| self[d] / 100.0);
        if v == [0.0; 4] {
            return None;
        }
        let [a, b, c] = [Split1, Split2, Split3].map(|d| self[d] / 100.0);
        let edges = [(0.0, a), (a, b), (b, c), (c, 1.0)];
        let mut top = 0f32;
        Some(line().into_iter().map(|x| {
            let push: f32 = edges.iter().zip(v).map(|((a, b), v)| v * 0.22 * (1.0 - ((x - (a + b) / 2.0) / (b - a).max(0.05)).powi(2)).max(0.0).powf(1.5)).sum();
            top = top.max((x + push * (x * 6.0).min((1.0 - x) * 6.0).min(1.0)).clamp(0.0, 1.0));
            top
        }).collect())
    }

    /// Ma trận (tuyến tính) dịch Hue, Saturation của ba màu cơ bản, giữ nguyên điểm trắng.
    pub(crate) fn calibration(&self) -> Option<[[f32; 3]; 3]> {
        use Dial::*;
        let v = [(CalRedHue, CalRedSat), (CalGreenHue, CalGreenSat), (CalBlueHue, CalBlueSat)].map(|(h, s)| (self[h] / 100.0, self[s] / 100.0));
        if v.iter().all(|v| *v == (0.0, 0.0)) {
            return None;
        }
        let mut m = [[0f32; 3]; 3];
        for (i, (h, s)) in v.into_iter().enumerate() {
            let mut col = [0f32; 3];
            col[i] = 1.0;
            col[if h > 0.0 { i + 1 } else { i + 2 } % 3] += 0.35 * h.abs();
            let grey = col.iter().sum::<f32>() / 3.0;
            for (row, c) in m.iter_mut().zip(col) {
                row[i] = grey + (c - grey) * (1.0 + 0.6 * s);
            }
        }
        Some(m.map(|r| { let s = r.iter().sum::<f32>().max(1e-6); r.map(|v| v / s) }))
    }
}

fn line() -> Vec<f32> {
    (0..STEPS).map(|i| i as f32 / (STEPS - 1) as f32).collect()
}

fn through(first: &[f32], then: &[f32]) -> Vec<f32> {
    first.iter().map(|v| then[(v * (STEPS - 1) as f32 + 0.5) as usize]).collect()
}

pub fn straight(c: &[[f32; 2]]) -> bool {
    c.iter().all(|p| (p[0] - p[1]).abs() < 0.5)
}

/// Đường cong đơn điệu (Fritsch–Carlson) qua các điểm -> bảng STEPS mức, 0..1.
pub fn monotone(points: &[[f32; 2]]) -> Vec<f32> {
    let mut p: Vec<[f64; 2]> = points.iter().map(|p| p.map(|v| v as f64 / 255.0)).collect();
    p.sort_by(|a, b| a[0].total_cmp(&b[0]).then(a[1].total_cmp(&b[1])));
    p.dedup_by_key(|p| p[0]);
    if p.len() < 2 {
        return line();
    }
    let n = p.len();
    let d: Vec<f64> = p.windows(2).map(|w| (w[1][1] - w[0][1]) / (w[1][0] - w[0][0]).max(1e-9)).collect();
    let mut m: Vec<f64> = (0..n).map(|i| match i { 0 => d[0], i if i == n - 1 => d[n - 2], i if d[i - 1] * d[i] <= 0.0 => 0.0, i => (d[i - 1] + d[i]) / 2.0 }).collect();
    for i in 0..n - 1 {
        if d[i] == 0.0 {
            (m[i], m[i + 1]) = (0.0, 0.0);
        } else {
            let (a, b) = (m[i] / d[i], m[i + 1] / d[i]);
            let s = a * a + b * b;
            if s > 9.0 {
                let t = 3.0 / s.sqrt();
                (m[i], m[i + 1]) = (t * a * d[i], t * b * d[i]);
            }
        }
    }
    let mut at = 0;
    (0..STEPS).map(|i| {
        let x = i as f64 / (STEPS - 1) as f64;
        if x <= p[0][0] || x >= p[n - 1][0] {
            return if x <= p[0][0] { p[0][1] } else { p[n - 1][1] } as f32;
        }
        while p[at + 1][0] < x {
            at += 1;
        }
        let h = (p[at + 1][0] - p[at][0]).max(1e-9);
        let t = (x - p[at][0]) / h;
        let (t2, t3) = (t * t, t * t * t);
        ((2.0 * t3 - 3.0 * t2 + 1.0) * p[at][1] + (t3 - 2.0 * t2 + t) * h * m[at] + (3.0 * t2 - 2.0 * t3) * p[at + 1][1] + (t3 - t2) * h * m[at + 1]).clamp(0.0, 1.0) as f32
    }).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_pack_brings_everything_back() {
        let mut e = Edit { exposure: 0.5, bw: true, ..Default::default() };
        let old = e.pack();
        e[Dial::Dehaze] = 30.0;
        e.set_crop(Some([0.1, 0.2, 0.5, 0.6]));
        e.curves[2] = vec![[0.0, 0.0], [100.0, 130.0], [255.0, 255.0]];
        assert_eq!(Edit::unpack(&e.pack()).unwrap(), e);
        // sổ của bản trước khi có các mục này, và của bản sau có thêm thanh lạ
        let cut = old.len() - 5;
        assert_eq!(Edit::unpack(&old[..cut]).unwrap(), Edit { exposure: 0.5, bw: true, ..Default::default() });
        let mut new = old[..cut].to_vec();
        new.extend([2.0, 2.0, 30.0, 999.0, 5.0, 0.0, 0.0, 0.0, 0.0]);
        assert_eq!(Edit::unpack(&new).unwrap()[Dial::Dehaze], 30.0);
    }

    #[test]
    fn taking_parts_leaves_the_rest() {
        let mut a = Edit { exposure: 1.0, ..Default::default() };
        a[Dial::Vig] = -40.0;
        a.curves[0] = vec![[0.0, 20.0], [255.0, 255.0]];
        let mut b = Edit { contrast: 10.0, ..Default::default() };
        b.take(&a, &EFFECTS);
        b.take(&a, &CURVES);
        assert!(b[Dial::Vig] == -40.0 && b.exposure == 0.0 && b.contrast == 10.0 && b.curves == a.curves);
        b[Dial::Off] = 64.0; // tắt Effects
        assert!(b.live()[Dial::Vig] == 0.0 && b.live().curves == a.curves);
        for i in (0..56).chain(MORE..MORE + COUNT) {
            let mut e = Edit::default();
            e.set(i, 1.0);
            assert_eq!(e.get(i), 1.0, "thanh {i}");
        }
    }

    #[test]
    fn every_part_has_its_place_in_the_box() {
        let mut shown: Vec<&str> = COLUMNS.iter().flat_map(|c| c.iter()).flat_map(|g| g.1.iter().copied()).collect();
        let mut all: Vec<&str> = PARTS.iter().map(|p| p.0).collect();
        shown.sort_unstable();
        all.sort_unstable();
        assert_eq!(shown, all);
        // không thiết lập nào nằm ngoài các mục, trừ dấu bật tắt của các mục ở cột phải
        let missed: Vec<usize> = (0..56).chain(CURVE..MORE + COUNT).filter(|i| *i != at(Dial::Off) && !PARTS.iter().flat_map(|p| p.2).any(|s| (s.0..=s.1).contains(i))).collect();
        assert_eq!(missed, []);
    }

    #[test]
    fn curves_pass_through_their_points() {
        let t = monotone(&[[0.0, 10.0], [70.0, 50.0], [255.0, 250.0]]);
        for (x, y) in [(0.0, 10.0), (70.0, 50.0), (255.0, 250.0)] {
            assert!((t[(x / 255.0 * 4095.0f32).round() as usize] * 255.0 - y).abs() < 0.2);
        }
        assert!(t.windows(2).all(|w| w[0] <= w[1]));
    }
}
