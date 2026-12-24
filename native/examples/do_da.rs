//! Đo giờ bước trắng da ở cỡ đang kéo thanh (640) và cỡ xem (1600).
use ces_core::{photo::{render, Edit, Skin}, white::{develop, Area}};
use std::time::Instant;
fn main() {
    for (w, h) in [(640usize, 427usize), (1600, 1067)] {
        let rgb: Vec<f32> = (0..w * h).flat_map(|i| { let v = ((i * 7919) % 97) as f32 / 400.0; [0.62 + v, 0.45 + v, 0.36 + v] }).collect();
        let on = |i: usize| ((i % 1600) / 130 % 8 == 3) as u8 * 255;
        let a = Area { w: 1600, h: 1067, skin: (0..1600 * 1067).map(on).collect(), lips: (0..1600 * 1067).map(|i| (i % 1600 > 700 && i % 1600 < 720) as u8 * 255).collect() };
        let t = Instant::now();
        let c = a.at(w, h);
        let fit = t.elapsed().as_secs_f64() * 1e3;
        let e = Edit { exposure: 0.2, skin: Skin { amt: 50.0, ..Skin::default() }, ..Edit::default() };
        let go = |f: &dyn Fn()| { let mut b = 1e9f64; for _ in 0..5 { let t = Instant::now(); f(); b = b.min(t.elapsed().as_secs_f64() * 1e3); } b };
        println!("{w}: đổi cỡ vùng da {fit:.0} ms, chỉnh màu {:.1} ms, kèm trắng da {:.1} ms", go(&|| { render(&rgb, w, h, &e); }), go(&|| { develop(&rgb, w, h, &e, Some(&c)); }));
    }
}
