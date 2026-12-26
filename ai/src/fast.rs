//! Chạy mô hình bằng ONNX Runtime. Thư viện (onnxruntime.dll, libonnxruntime.so, libonnxruntime.dylib) nằm cạnh app và được nạp lúc chạy; không có,
//! hoặc nạp hỏng, thì lib.rs dùng rten.
use crate::Res;
use ort::{environment::Environment, session::{builder::GraphOptimizationLevel, Session}, value::TensorRef};
use std::{path::PathBuf, sync::{atomic::{AtomicBool, Ordering::Relaxed}, Mutex, OnceLock}};

/// Đang chấm nhiều ảnh cùng lúc: mỗi ảnh một nhân, như `many`.
pub static CROWD: AtomicBool = AtomicBool::new(false);

const NAME: &str = if cfg!(windows) { "onnxruntime.dll" } else if cfg!(target_os = "macos") { "libonnxruntime.dylib" } else { "libonnxruntime.so" };

/// CES_ORT: đường dẫn thư viện, để thử; "0": không dùng.
fn place() -> Option<PathBuf> {
    match std::env::var_os("CES_ORT") {
        Some(p) if p == "0" => None,
        Some(p) => Some(p.into()),
        None => Some(std::env::current_exe().ok()?.parent()?.join(NAME)),
    }
    .filter(|p| p.is_file())
}

fn home() -> Option<&'static Environment> {
    static ONE: OnceLock<Option<Environment>> = OnceLock::new();
    ONE.get_or_init(|| place().and_then(|p| std::panic::catch_unwind(|| ort::init_from(p).ok()?.with_telemetry(false).build().ok()).ok()?)).as_ref()
}

/// Máy này dùng được ONNX Runtime.
pub fn ready() -> bool {
    home().is_some()
}

/// Một mô hình. Chạy một lần thì chia cho mọi nhân (wide). Mô hình nhỏ phải chạy nhiều lần cho một ảnh (mỗi người một ô) thì mỗi nhân ôm một lần là
/// nhanh hơn: các bản một nhân (thin) chỉ được mở khi cần, luồng nào cần thì tự mở bản của mình, nên các bản mở cùng lúc.
pub struct Fast {
    data: Vec<u8>,
    input: String,
    wide: Mutex<Session>,
    thin: Vec<Mutex<Option<Session>>>,
}

fn cores() -> usize {
    std::thread::available_parallelism().map_or(4, |n| n.get()).min(8)
}

fn open(data: &[u8], threads: usize) -> Res<Session> {
    let bad = |e: &dyn std::fmt::Display| e.to_string();
    Session::builder(home().ok_or("không có ONNX Runtime")?).map_err(|e| bad(&e))?.with_optimization_level(GraphOptimizationLevel::Level3).map_err(|e| bad(&e))?.with_intra_threads(threads).map_err(|e| bad(&e))?
        .with_intra_op_spinning(false).map_err(|e| bad(&e))?.commit_from_memory(data).map_err(|e| bad(&e))
}

impl Fast {
    pub fn load(data: Vec<u8>) -> Result<Fast, Vec<u8>> {
        let Ok(s) = open(&data, cores()) else { return Err(data) };
        let Some(input) = s.inputs().first().map(|i| i.name().to_string()) else { return Err(data) };
        Ok(Fast { data, input, wide: Mutex::new(s), thin: (0..cores()).map(|_| Mutex::new(None)).collect() })
    }

    /// many: đang có nhiều lần chạy cùng lúc.
    pub fn run(&self, shape: [usize; 4], data: &[f32], names: &[&str], many: bool) -> Res<Vec<Vec<f32>>> {
        if many || CROWD.load(Relaxed) {
            // ưu tiên bản rảnh đã mở, rồi mới mở thêm; tất cả đang bận thì chờ bản đầu
            let free = |ready: bool| self.thin.iter().filter_map(|s| s.try_lock().ok()).find(|s| s.is_some() == ready);
            let mut s = free(true).or_else(|| free(false)).unwrap_or_else(|| self.thin[0].lock().unwrap_or_else(|e| e.into_inner()));
            if s.is_none() {
                *s = open(&self.data, 1).ok();
            }
            if let Some(s) = s.as_mut() {
                return self.go(s, shape, data, names);
            }
        }
        self.go(&mut self.wide.lock().unwrap_or_else(|e| e.into_inner()), shape, data, names)
    }

    fn go(&self, s: &mut Session, shape: [usize; 4], data: &[f32], names: &[&str]) -> Res<Vec<Vec<f32>>> {
        let x = TensorRef::from_array_view((shape, data)).map_err(|e| e.to_string())?;
        let out = s.run(ort::inputs![self.input.as_str() => x]).map_err(|e| e.to_string())?;
        names.iter().map(|n| Ok(out.get(*n).ok_or("không có đầu ra này")?.try_extract_tensor::<f32>().map_err(|e| e.to_string())?.1.to_vec())).collect()
    }
}
