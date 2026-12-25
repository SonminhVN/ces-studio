//! Ảnh lớn cho màn hình xem: dựng sẵn ảnh đang xem và ảnh hai bên, đưa bản đủ cỡ ra khi phóng to. Dùng chung cho hai giao diện.
use crate::{crew, model::*, stage};
use dioxus::{core::spawn_forever, prelude::*};

/// Ảnh lớn đã dựng xong: (ảnh, bản, đủ cỡ).
pub static LARGE: GlobalSignal<Vec<(u32, u32, bool)>> = Signal::global(Vec::new);
/// Ảnh đủ cỡ đang có sẵn: (ảnh, bản).
pub static SHARP: GlobalSignal<Option<(u32, u32)>> = Signal::global(|| None);

/// Có sẵn bản vừa trong kho để xem thẳng, khỏi dựng.
fn stored(p: &Photo) -> bool {
    p.path.is_empty() && p.edit.is_plain()
}

/// Địa chỉ /ces/v/... của ảnh này đã có ảnh.
pub fn large_ready(p: &Photo) -> bool {
    stored(p) || LARGE.read().contains(&(p.id, p.ver, false))
}

pub fn sharp_ready(p: &Photo) -> bool {
    *SHARP.read() == Some((p.id, p.ver))
}

/// File gốc xem thẳng được: chưa chỉnh, không phải xoay, trình xem nào cũng mở được.
fn direct(p: &Photo) -> bool {
    p.edit.is_plain() && !p.raw && p.turn <= 1 && matches!(p.ext.as_str(), "jpg" | "jpeg")
}

/// Đang phóng to: đưa bản đủ cỡ ra khi dựng xong.
pub fn whole(id: u32) {
    let Some(p) = photo(id).map(Photo::as_seen) else { return };
    let k = (id, p.ver, true);
    if sharp_ready(&p) || LARGE.peek().contains(&k) {
        return;
    }
    LARGE.write().push(k);
    spawn_forever(async move {
        let ok = direct(&p) || crew::run(move || stage::ready(&p, true)).await.unwrap_or(false);
        LARGE.write().retain(|t| *t != k);
        if ok {
            *SHARP.write() = Some((k.0, k.1));
        }
    });
}

/// Dựng sẵn các ảnh này theo thứ tự.
pub fn prepare(ids: Vec<u32>) {
    static TURN: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
    use std::sync::atomic::Ordering::Relaxed;
    let me = TURN.fetch_add(1, Relaxed) + 1;
    spawn_forever(async move {
        for id in ids {
            if TURN.load(Relaxed) != me {
                return; // người dùng đã lướt sang ảnh khác
            }
            let Some(p) = photo(id).map(Photo::as_seen) else { continue };
            let k = (id, p.ver, false);
            if stored(&p) || LARGE.peek().contains(&k) {
                continue;
            }
            if crew::run(move || stage::ready(&p, false)).await.unwrap_or(false) {
                let mut l = LARGE.write();
                l.retain(|t| t.0 != id || t.2);
                l.push(k);
                let extra = l.len().saturating_sub(stage::KEPT - 2);
                l.drain(..extra);
            }
        }
    });
}
