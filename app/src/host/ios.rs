//! iPhone, iPad: gọi Photos và UIKit thẳng từ Rust.
use block2::RcBlock;
use objc2::{msg_send, rc::Retained, runtime::AnyObject, AllocAnyThread, MainThreadMarker, MainThreadOnly};
use objc2_foundation::{NSArray, NSData, NSString, NSURL};
use objc2_photos::{PHAssetChangeRequest, PHPhotoLibrary};
use objc2_ui_kit::{UIActivityViewController, UIApplication, UIImage};
use std::{env, fs, path::{Path, PathBuf}};

type Bad = String;

pub fn home() -> PathBuf {
    // Library/Application Support: được giữ khi cập nhật app, không hiện trong ứng dụng Tệp
    PathBuf::from(env::var_os("HOME").unwrap_or_default()).join("Library/Application Support/ces")
}

fn url(f: &Path) -> Retained<NSURL> {
    NSURL::fileURLWithPath(&NSString::from_str(&f.to_string_lossy()))
}

/// Lưu một ảnh JPG vào thư viện; lần đầu máy hỏi quyền thêm ảnh. -> file tạm để chia sẻ
pub fn save(name: &str, jpg: &[u8]) -> Result<String, Bad> {
    let d = env::temp_dir().join("xuat");
    fs::create_dir_all(&d).map_err(|e| e.to_string())?;
    let f = d.join(name);
    fs::write(&f, jpg).map_err(|e| e.to_string())?;
    let at = f.clone();
    let add = RcBlock::new(move || {
        // SAFETY: gọi đúng trong khối thay đổi của thư viện ảnh
        unsafe { PHAssetChangeRequest::creationRequestForAssetFromImageAtFileURL(&url(&at)) };
    });
    // SAFETY: đang ở luồng phụ, được phép chờ
    unsafe { PHPhotoLibrary::sharedPhotoLibrary().performChangesAndWait_error(RcBlock::as_ptr(&add)) }.map_err(|e| e.localizedDescription().to_string())?;
    Ok(f.to_string_lossy().into())
}

/// Gọi một lần khi cửa sổ đã có: khung web phủ kín màn hình, giao diện tự chừa tai thỏ và vạch dưới bằng env(safe-area-inset-*). Để mặc định
/// thì máy chừa thêm lần nữa.
pub fn settle_window() {
    use crate::shell::wry::WebViewExtIOS;
    let web = crate::shell::window().webview.webview();
    const NEVER: isize = 2;
    // SAFETY: WKWebView luôn có scrollView; hai thuộc tính này có từ iOS 11
    unsafe {
        let scroll: Retained<AnyObject> = msg_send![&*web, scrollView];
        let _: () = msg_send![&*scroll, setContentInsetAdjustmentBehavior: NEVER];
        let _: () = msg_send![&*scroll, setBounces: false];
    }
}

/// Mở bảng chia sẻ của máy. Phải gọi ở luồng chính.
pub fn share(files: &[String]) -> Result<(), Bad> {
    let mark = MainThreadMarker::new().ok_or("phải mở bảng chia sẻ từ luồng chính")?;
    let list: Vec<Retained<AnyObject>> = files.iter().map(|f| Retained::into_super(Retained::into_super(url(Path::new(f))))).collect();
    // SAFETY: các đối tượng đều là NSURL của file có thật
    unsafe {
        let sheet = UIActivityViewController::initWithActivityItems_applicationActivities(UIActivityViewController::alloc(mark), &NSArray::from_retained_slice(&list), None);
        #[allow(deprecated)]
        let root = UIApplication::sharedApplication(mark).keyWindow().and_then(|w| w.rootViewController()).ok_or("chưa có cửa sổ")?;
        if let (Some(p), Some(v)) = (sheet.popoverPresentationController(), root.view()) {
            p.setSourceView(Some(&v)); // iPad hiện bảng chia sẻ dạng khung nổi, phải có chỗ bám
        }
        root.presentViewController_animated_completion(&sheet, true, None);
    }
    Ok(())
}

/// Đổi file tại chỗ sang JPG bằng bộ giải mã của máy (PNG, WebP, HEIC).
pub fn to_jpg(f: &Path) -> Result<(), Bad> {
    let data = NSData::with_bytes(&fs::read(f).map_err(|e| e.to_string())?);
    let pic = UIImage::initWithData(UIImage::alloc(), &data).ok_or("máy không đọc được ảnh này")?;
    let jpg = pic.jpeg_representation(0.97).ok_or("không đổi được sang JPG")?;
    fs::write(f, jpg.to_vec()).map_err(|e| e.to_string())
}

pub fn free_memory() -> u64 {
    extern "C" {
        fn os_proc_available_memory() -> usize;
    }
    // SAFETY: hàm của hệ thống, không nhận gì
    unsafe { os_proc_available_memory() as u64 }
}

/// Trên điện thoại ảnh nào vào kho cũng đã thành JPG.
pub fn other(_: &[u8]) -> Result<crate::pics::Pic, String> {
    Err("ảnh không phải JPG".into())
}
