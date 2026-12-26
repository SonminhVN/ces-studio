//! Đối chiếu smart.rs với bản Python (Smart Denoise, phục hồi nét, vùng cháy): đọc anh.bin (w, h dạng u32, rồi RGB 8 bit). Chạy bởi tools/doi_chieu_phuc_hoi.py.
use ces_core::{measure, plane::{Bytes, Plane}, smart::*};
use std::{env, fs, sync::atomic::AtomicI32, time::Instant};

fn main() {
    let dir = env::args().nth(1).expect("thư mục");
    let read = |f: &str| fs::read(format!("{dir}/{f}")).unwrap();
    let size = |d: &[u8]| (u32::from_le_bytes(d[..4].try_into().unwrap()) as usize, u32::from_le_bytes(d[4..8].try_into().unwrap()) as usize);
    let d = read("anh.bin");
    let (w, h) = size(&d);
    let img = Bytes { w, h, v: d[8..].to_vec() };
    let floats = |p: &Plane| p.v.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>();
    let net = |n: &str| Net::read(include_bytes_of(n)).expect("mô hình");
    let (den, crop, ctl) = (net("denoise_x2"), net("crop_x2"), AtomicI32::new(0));
    let whole = img.cut(0, 0, w, h);
    let noise = measure::noise(&whole);
    println!("nhiễu {noise:?}, nên đặt {}", advise(noise.0));
    let t = Instant::now();
    let got = clean(&img, noise.0, &den, &ctl, &|_| ()).unwrap();
    println!("khử nhiễu {:.2} giây", t.elapsed().as_secs_f64());
    fs::write(format!("{dir}/khu.bin"), &got.v).unwrap();
    let small = |b: &Bytes| b.cut(w / 4, h / 4, w / 4 + 900, h / 4 + 600);
    let t = Instant::now();
    fs::write(format!("{dir}/hoa.bin"), floats(&mix(&small(&img), &small(&got), 0.8, 0.7, 0.35, 1.0))).unwrap();
    let c = detail(&small(&img), &crop, &ctl, &|_| ()).unwrap();
    fs::write(format!("{dir}/net.bin"), &c.v).unwrap();
    let mut p = small(&img);
    blend(&mut p, &c, 70.0);
    fs::write(format!("{dir}/ghep.bin"), floats(&p)).unwrap();
    let m = read("chay.bin");
    let (mw, mh) = size(&m);
    let map = Plane::new(mw, mh, 3, m[8..].chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect());
    let mut p = whole.clone();
    unburn(&mut p, &map, 80.0);
    fs::write(format!("{dir}/sang.bin"), floats(&p)).unwrap();
    // mô hình vùng cháy chạy bên Python: ở đây kiểm phần trước và sau nó
    let out: Vec<f32> = read("ra_mo_hinh.bin").chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
    let e = burnt(&whole, |x, _, _| { fs::write(format!("{dir}/vao_mo_hinh.bin"), x.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>()).unwrap(); Some(out) });
    fs::write(format!("{dir}/ban_do.bin"), e.map(|e| floats(&e)).unwrap_or_default()).unwrap();
    println!("phần còn lại {:.2} giây", t.elapsed().as_secs_f64());
}

fn include_bytes_of(n: &str) -> &'static [u8] {
    if n == "denoise_x2" { include_bytes!("../../ai/models/denoise_x2.bin") } else { include_bytes!("../../ai/models/crop_x2.bin") }
}
