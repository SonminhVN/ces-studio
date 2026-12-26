//! Bài tự thử (bật bằng --features tu_thu, không có trong bản phát hành): app tự bấm vào giao diện của mình rồi ghi kết quả ra ket_qua.txt.
//! Dòng CHỤP là lúc nên chụp màn hình.
use crate::host;
use dioxus::prelude::*;
use std::io::Write;

pub async fn run() {
    crate::both::pause(if crate::model::desk() { 10 } else { 1500 }).await;
    // CES_BAI: phim là bài phím tắt, develop là các công cụ của Develop, file là các việc với file ảnh, vao là màn hình đăng nhập; đường dẫn tới một file .js là bài đang viết dở, khỏi phải dựng lại app
    let what = std::env::var("CES_BAI").unwrap_or_default();
    let lesson = match (crate::model::desk(), what.as_str()) {
        (false, _) => include_str!("../assets/trial.js").to_string(),
        (_, "") => concat!(include_str!("../assets/trial_base.js"), include_str!("../assets/trial_desk.js")).into(),
        (_, "develop") => concat!(include_str!("../assets/trial_base.js"), include_str!("../assets/trial_dev.js")).into(),
        (_, "file") => concat!(include_str!("../assets/trial_base.js"), include_str!("../assets/trial_files.js")).into(),
        (_, "vao") => concat!(include_str!("../assets/trial_base.js"), include_str!("../assets/trial_login.js")).into(),
        (_, "phim") => concat!(include_str!("../assets/trial_base.js"), include_str!("../assets/trial_keys.js")).into(),
        (_, file) => include_str!("../assets/trial_base.js").to_string() + &std::fs::read_to_string(file).unwrap_or_default(),
    };
    println!("     AI chạy bằng {}", crate::crew::engine());
    let mut e = document::eval(&lesson);
    let path = host::home().join("ket_qua.txt");
    while let Ok(line) = e.recv::<String>().await {
        println!("{line}");
        if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(&path) {
            let _ = writeln!(f, "{line}");
        }
    }
}
