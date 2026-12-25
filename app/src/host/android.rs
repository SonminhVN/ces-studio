//! Android 10 trở lên, gọi API của máy qua JNI. Không cần quyền nào: ảnh của app tự thêm vào thư viện thì không phải xin.
use jni::{objects::{JObject, JString, JValue}, AttachGuard, JavaVM};
use std::{fs, path::{Path, PathBuf}};

type Bad = String;

/// Làm f với môi trường Java của luồng này. Lỗi phía Java thì thành câu chữ, không làm sập app.
fn java<T>(f: impl FnOnce(&mut AttachGuard, &JObject) -> jni::errors::Result<T>) -> Result<T, Bad> {
    let c = ndk_context::android_context();
    // SAFETY: tao đặt hai con trỏ này lúc app mở, chúng sống suốt đời app
    let vm = unsafe { JavaVM::from_raw(c.vm().cast()) }.map_err(|e| e.to_string())?;
    let app = unsafe { JObject::from_raw(c.context().cast()) };
    let mut env = vm.attach_current_thread().map_err(|e| e.to_string())?;
    let r = f(&mut env, &app);
    if env.exception_check().unwrap_or(false) {
        let _ = env.exception_describe();
        let _ = env.exception_clear();
    }
    std::mem::forget(app); // không phải của mình, đừng trả
    r.map_err(|e| e.to_string())
}

pub fn home() -> PathBuf {
    java(|env, app| {
        let d = env.call_method(app, "getFilesDir", "()Ljava/io/File;", &[])?.l()?;
        let s: JString = env.call_method(&d, "getAbsolutePath", "()Ljava/lang/String;", &[])?.l()?.into();
        let s: String = env.get_string(&s)?.into();
        Ok(PathBuf::from(s))
    })
    .unwrap_or_else(|_| "/data/local/tmp".into())
}

/// Lưu một ảnh JPG vào thư viện, album CES Studio. -> địa chỉ content://
pub fn save(name: &str, jpg: &[u8]) -> Result<String, Bad> {
    java(|env, app| {
        env.with_local_frame(32, |env| {
            let cr = env.call_method(app, "getContentResolver", "()Landroid/content/ContentResolver;", &[])?.l()?;
            let v = env.new_object("android/content/ContentValues", "()V", &[])?;
            for (k, s) in [("_display_name", name), ("mime_type", "image/jpeg"), ("relative_path", "Pictures/CES Studio")] {
                let (k, s) = (env.new_string(k)?, env.new_string(s)?);
                env.call_method(&v, "put", "(Ljava/lang/String;Ljava/lang/String;)V", &[JValue::Object(&k), JValue::Object(&s)])?;
            }
            let all = env.get_static_field("android/provider/MediaStore$Images$Media", "EXTERNAL_CONTENT_URI", "Landroid/net/Uri;")?.l()?;
            let uri = env.call_method(&cr, "insert", "(Landroid/net/Uri;Landroid/content/ContentValues;)Landroid/net/Uri;", &[JValue::Object(&all), JValue::Object(&v)])?.l()?;
            let out = env.call_method(&cr, "openOutputStream", "(Landroid/net/Uri;)Ljava/io/OutputStream;", &[JValue::Object(&uri)])?.l()?;
            let b = env.byte_array_from_slice(jpg)?;
            env.call_method(&out, "write", "([B)V", &[JValue::Object(&b)])?;
            env.call_method(&out, "close", "()V", &[])?;
            let s: JString = env.call_method(&uri, "toString", "()Ljava/lang/String;", &[])?.l()?.into();
            let s: String = env.get_string(&s)?.into();
            Ok(s)
        })
    })
}

/// Mở bảng chia sẻ của máy.
pub fn share(uris: &[String]) -> Result<(), Bad> {
    java(|env, app| {
        let list = env.new_object("java/util/ArrayList", "()V", &[])?;
        for u in uris {
            let s = env.new_string(u)?;
            let u = env.call_static_method("android/net/Uri", "parse", "(Ljava/lang/String;)Landroid/net/Uri;", &[JValue::Object(&s)])?.l()?;
            env.call_method(&list, "add", "(Ljava/lang/Object;)Z", &[JValue::Object(&u)])?;
        }
        let act = env.new_string("android.intent.action.SEND_MULTIPLE")?;
        let i = env.new_object("android/content/Intent", "(Ljava/lang/String;)V", &[JValue::Object(&act)])?;
        let kind = env.new_string("image/jpeg")?;
        env.call_method(&i, "setType", "(Ljava/lang/String;)Landroid/content/Intent;", &[JValue::Object(&kind)])?;
        let key = env.new_string("android.intent.extra.STREAM")?;
        env.call_method(&i, "putParcelableArrayListExtra", "(Ljava/lang/String;Ljava/util/ArrayList;)Landroid/content/Intent;", &[JValue::Object(&key), JValue::Object(&list)])?;
        const READ_AND_NEW_TASK: i32 = 0x1 | 0x1000_0000;
        env.call_method(&i, "addFlags", "(I)Landroid/content/Intent;", &[JValue::Int(READ_AND_NEW_TASK)])?;
        let none = JObject::null();
        let c = env.call_static_method("android/content/Intent", "createChooser", "(Landroid/content/Intent;Ljava/lang/CharSequence;)Landroid/content/Intent;", &[JValue::Object(&i), JValue::Object(&none)])?.l()?;
        env.call_method(&c, "addFlags", "(I)Landroid/content/Intent;", &[JValue::Int(READ_AND_NEW_TASK)])?;
        env.call_method(app, "startActivity", "(Landroid/content/Intent;)V", &[JValue::Object(&c)])?;
        Ok(())
    })
}

/// Đổi file tại chỗ sang JPG bằng bộ giải mã của máy (PNG, WebP, HEIC), dựng thẳng theo EXIF.
pub fn to_jpg(f: &Path) -> Result<(), Bad> {
    let path = f.to_string_lossy().to_string();
    java(|env, _| {
        env.with_local_frame(32, |env| {
            let s = env.new_string(&path)?;
            let file = env.new_object("java/io/File", "(Ljava/lang/String;)V", &[JValue::Object(&s)])?;
            let src = env.call_static_method("android/graphics/ImageDecoder", "createSource", "(Ljava/io/File;)Landroid/graphics/ImageDecoder$Source;", &[JValue::Object(&file)])?.l()?;
            let pic = env.call_static_method("android/graphics/ImageDecoder", "decodeBitmap", "(Landroid/graphics/ImageDecoder$Source;)Landroid/graphics/Bitmap;", &[JValue::Object(&src)])?.l()?;
            // ảnh nằm trong bộ nhớ GPU không ghi ra file được: chép về bộ nhớ thường
            let kind = env.get_static_field("android/graphics/Bitmap$Config", "ARGB_8888", "Landroid/graphics/Bitmap$Config;")?.l()?;
            let pic = env.call_method(&pic, "copy", "(Landroid/graphics/Bitmap$Config;Z)Landroid/graphics/Bitmap;", &[JValue::Object(&kind), JValue::Bool(0)])?.l()?;
            let jpg = env.get_static_field("android/graphics/Bitmap$CompressFormat", "JPEG", "Landroid/graphics/Bitmap$CompressFormat;")?.l()?;
            let out = env.new_object("java/io/FileOutputStream", "(Ljava/lang/String;)V", &[JValue::Object(&s)])?;
            env.call_method(&pic, "compress", "(Landroid/graphics/Bitmap$CompressFormat;ILjava/io/OutputStream;)Z", &[JValue::Object(&jpg), JValue::Int(97), JValue::Object(&out)])?;
            env.call_method(&out, "close", "()V", &[])?;
            env.call_method(&pic, "recycle", "()V", &[])?;
            Ok(())
        })
    })
}

pub fn free_memory() -> u64 {
    fs::read_to_string("/proc/meminfo").ok().and_then(|t| t.lines().find(|l| l.starts_with("MemAvailable"))?.split_whitespace().nth(1)?.parse::<u64>().ok()).map_or(1 << 30, |k| k * 1024)
}

pub fn settle_window() {}

/// Trên điện thoại ảnh nào vào kho cũng đã thành JPG.
pub fn other(_: &[u8]) -> Result<crate::pics::Pic, String> {
    Err("ảnh không phải JPG".into())
}
