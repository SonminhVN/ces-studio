//! Đo từng phép tính của một mô hình: cargo run --release --example tung_phep -- mô_hình.onnx 1,256,256,3
use rten::{Model, RunOptions, ValueOrView};
use rten_tensor::{prelude::*, NdTensor};
use std::time::Instant;

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let m = Model::load_file(&a[1]).unwrap();
    let s: Vec<usize> = a[2].split(',').map(|v| v.parse().unwrap()).collect();
    let shape = [s[0], s[1], s[2], s[3]];
    let x = NdTensor::from_data(shape, (0..shape.iter().product::<usize>()).map(|i| (i % 251) as f32 / 251.0).collect::<Vec<_>>());
    let (i, o) = (m.input_ids()[0], m.output_ids().to_vec());
    for k in 0..4 {
        let t = Instant::now();
        m.run(vec![(i, ValueOrView::from(x.view()))], &o, Some(RunOptions::default().with_timing(k == 3).with_timing_by_shape(true))).unwrap();
        println!("lượt {k}: {} ms", t.elapsed().as_millis());
    }
}
