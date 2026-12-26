//! Phần chạy nền chung của hai giao diện: nhận khung hình, đưa ảnh cho khung web, ghi sổ, câu báo tự tắt.
use crate::{acts, dials::{FOUND, HIST}, model::*, serve, shell, stage, taste};
use dioxus::{core::spawn_forever, document, prelude::*};
use std::time::Duration;

pub fn js(code: String) {
    let _ = document::eval(&code);
}

pub async fn pause(ms: u64) {
    tokio::time::sleep(Duration::from_millis(ms)).await;
}

/// save: ghi sổ công việc; note: câu báo ở lại bao nhiêu mili giây.
pub fn use_both(save: fn(), note: u64) {
    use_hook(|| {
        let mut frames = stage::start();
        spawn_forever(async move {
            while let Some(mut f) = frames.recv().await {
                while let Ok(newer) = frames.try_recv() {
                    f = newer;
                }
                *HIST.write() = f.1;
                let found = *stage::FOUND.lock().unwrap();
                if *FOUND.peek() != found {
                    *FOUND.write() = found;
                }
                js(format!("cesPaint({})", f.0));
            }
        });
    });
    shell::use_asset_handler("ces", |q, r| {
        let id = q.uri().path().split('/').nth(3).and_then(|s| s.parse().ok()).unwrap_or(0);
        let p = PHOTOS.peek().iter().find(|p| p.id == id).cloned();
        serve::answer(q, r, p);
    });
    // gom các thay đổi liền nhau rồi mới ghi sổ
    let mut turn = use_signal(|| 0u32);
    let mut last = use_signal(std::time::Instant::now);
    use_effect(move || {
        let _ = PHOTOS.read().len();
        let me = turn.with_peek(|t| t + 1);
        turn.set(me);
        spawn(async move {
            pause(700).await;
            let quiet = *turn.peek() == me;
            // thư mục lớn đang làm ảnh nhỏ thì thay đổi tới liên tục hàng phút: vẫn ghi mỗi 5 giây, kẻo mất điện là mất cờ vừa chấm
            if quiet || last.peek().elapsed().as_secs() >= 5 {
                last.set(std::time::Instant::now());
                save();
            }
            if quiet {
                acts::find_skin();
                #[cfg(not(any(target_os = "android", target_os = "ios")))]
                {
                    crate::refine::start();
                    crate::flick::start();
                }
            }
        });
    });
    use_effect(move || {
        let now = NOTE.read().clone();
        spawn(async move {
            pause(note).await;
            if *NOTE.peek() == now && !now.is_empty() {
                NOTE.write().clear();
            }
        });
    });
    use_effect(|| taste::moved(NOW.read().filter(|_| *PAGE.read() != Page::Grid)));
}
