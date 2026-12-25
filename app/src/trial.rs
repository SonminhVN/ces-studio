//! Bài tự thử (bật bằng --features tu_thu, không có trong bản phát hành): app tự bấm vào giao diện của mình rồi ghi kết quả ra ket_qua.txt.
//! Dòng CHỤP là lúc nên chụp màn hình.
use crate::host;
use dioxus::prelude::*;
use std::io::Write;

pub async fn run() {
    crate::phone::pause(if crate::model::desk() { 10 } else { 1500 }).await;
    let mut e = document::eval(if crate::model::desk() { include_str!("../assets/trial_desk.js") } else { include_str!("../assets/trial.js") });
    let path = host::home().join("ket_qua.txt");
    while let Ok(line) = e.recv::<String>().await {
        println!("{line}");
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(&path) {
            let _ = writeln!(f, "{line}");
        }
    }
}
