//! So phép tìm răng, làm trắng răng với bản Python: mỗi file gồm rộng, cao, 478 điểm (x, y), rồi ảnh RGB float32. In ra có thấy răng không và ghi
//! ảnh đã làm trắng ra <file>.ra
use ces_core::{plane::Plane, teeth};

fn main() {
    for f in std::env::args().skip(1) {
        let v: Vec<f32> = std::fs::read(&f).unwrap().chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        let pts: Vec<[f32; 2]> = v[2..2 + 956].chunks_exact(2).map(|p| [p[0], p[1]]).collect();
        let mut im = Plane::new(v[0] as usize, v[1] as usize, 3, v[958..].to_vec());
        let t = teeth::look(&im, &pts);
        println!("{}", t.is_some() as u8);
        if let Some(t) = t {
            t.whiten(&mut im, 0, 0, 1.0, 0.5);
        }
        std::fs::write(f + ".ra", im.v.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<_>>()).unwrap();
    }
}
