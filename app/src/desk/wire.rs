//! Ba cửa sổ FTP: nhận ảnh từ máy chủ, máy ảnh gửi thẳng vào app, gửi ảnh lên máy chủ. Phần chạy: ftp.rs, camera.rs.
use super::{boxes::Frame, export::{Check, Count, Field, Pick}, ingest::choose, js};
use crate::{both::pause, camera::{self, networks, new_password, Cam}, crew, folder, ftp::{self, friendly, readable, Entry, Host, Link, Puller, Up}, model::*, preset, settings::{tweak, SETTINGS}, ship, take};
use dioxus::{core::spawn_forever, prelude::*};
use std::{path::Path, sync::{Arc, Mutex}};

fn close() {
    *SHEET.write() = None;
}

/// Đang nhận từ máy chủ, đang mở cửa cho máy ảnh.
static PULL: GlobalSignal<Option<Arc<Puller>>> = Signal::global(|| None);
static DOOR: GlobalSignal<Option<Arc<camera::Box>>> = Signal::global(|| None);
pub static PULLED: GlobalSignal<ftp::State> = Signal::global(Default::default);
pub static CAMS: GlobalSignal<camera::State> = Signal::global(Default::default);

pub fn pulling() -> bool {
    PULL.read().is_some()
}
pub fn listening() -> bool {
    DOOR.read().is_some()
}

/// Cứ nửa giây lấy tình trạng mới của hai việc chạy nền ra màn hình.
pub async fn watch() {
    loop {
        pause(500).await;
        let (p, d) = (PULL.peek().clone(), DOOR.peek().clone());
        if let Some(s) = p.map(|p| p.state()) {
            if *PULLED.peek() != s {
                if !s.on { *PULL.write() = None; *NOTE.write() = s.say.clone(); }
                *PULLED.write() = s;
            }
        }
        if let Some(s) = d.map(|d| d.state()) {
            if *CAMS.peek() != s {
                if !s.say.is_empty() && CAMS.peek().say != s.say { *NOTE.write() = s.say.clone(); }
                *CAMS.write() = s;
            }
        }
    }
}

pub fn stop_pull() {
    if let Some(p) = PULL.write().take() { p.stop() }
}
pub fn stop_cam() {
    if let Some(d) = DOOR.write().take() { d.stop() }
}
pub fn stop_all() {
    stop_pull();
    stop_cam();
}

// ------------------------------------------------------------ máy chủ và thư mục trên đó
type Listing = Result<Vec<Entry>, String>;

/// Kết nối dùng lại giữa các lần bấm vào thư mục.
fn look_in(h: &Host, dir: &str) -> (String, Listing) {
    static LINE: Mutex<Option<(Host, Link)>> = Mutex::new(None);
    let mut line = LINE.lock().unwrap();
    let mut at = dir.to_string();
    let got = (|| {
        if !line.as_mut().is_some_and(|l| l.0 == *h && l.1.noop().is_ok()) {
            let mut f = ftp::connect(h)?;
            if at == "/" { at = f.pwd().unwrap_or("/".into()) } // máy chủ đưa thẳng vào thư mục riêng của tài khoản
            *line = Some((h.clone(), f));
        }
        ftp::list(&mut line.as_mut().unwrap().1, &at)
    })();
    if got.is_err() { *line = None }
    (at, got.map_err(|e| friendly(&e)))
}

/// Điền máy chủ, bấm Kết nối, rồi bấm vào từng thư mục. Thư mục đang đứng là thư mục được chọn.
#[component]
pub fn Server(host: Host, dir: String, set: EventHandler<Host>, go: EventHandler<String>, on: Signal<bool>) -> Element {
    let mut rows = use_signal(|| None::<Listing>);
    let mut busy = use_signal(|| false);
    let mut on = on;
    let visit = use_callback(move |(h, to): (Host, String)| {
        busy.set(true);
        spawn(async move {
            let (at, got) = crew::run(move || look_in(&h, &to)).await.unwrap_or((String::new(), Err("hết bộ nhớ".into())));
            on.set(got.is_ok());
            if got.is_ok() { go.call(at) }
            rows.set(Some(got));
            busy.set(false);
        });
    });
    // đổi một ô: phải kết nối lại
    let put = |f: fn(&mut Host, String)| { let h = host.clone(); move |v: String| { let mut h = h.clone(); f(&mut h, v); on.set(false); rows.set(None); set.call(h) } };
    let (mut p1, mut p2, mut p3, mut p4, mut p5, mut p6, mut p7) = (put(|h, v| h.host = v.trim().into()), put(|h, v| h.port = v.parse().unwrap_or(21)), put(|h, v| h.user = v.trim().into()), put(|h, v| h.password = v), put(|h, v| h.tls = v == "true"), put(|h, v| h.passive = v == "true"), put(|h, v| h.loose = v == "true"));
    let to = { let h = host.clone(); move |dir: String| { let h = h.clone(); move |_| visit((h.clone(), dir.clone())) } };
    use_hook({ let (h, d) = (host.clone(), dir.clone()); move || if !h.host.is_empty() { visit((h, d)) } });
    let up = dir.trim_end_matches('/').rsplit_once('/').map(|t| if t.0.is_empty() { "/".to_string() } else { t.0.to_string() }).filter(|_| dir != "/");
    rsx! {
        div { class: "server",
            Field { name: "Máy chủ", input { r#type: "text", class: "wide", value: "{host.host}", placeholder: "vd: ftp.toasoan.vn hoặc 192.168.1.20", "aria-label": "Địa chỉ máy chủ", onchange: move |e| p1(e.value()) } Count { value: host.port as f32, min: 1.0, max: 65535.0, unit: "", set: move |v: f32| p2(v.to_string()), label: "Cổng" } }
            Field { name: "Tài khoản", input { r#type: "text", value: "{host.user}", "aria-label": "Tài khoản", autocomplete: "off", onchange: move |e| p3(e.value()) } input { r#type: "password", value: "{host.password}", placeholder: "Mật khẩu", "aria-label": "Mật khẩu", autocomplete: "off", onchange: move |e| p4(e.value()) } }
            Field { name: "", Check { on: host.tls, text: "FTPS (TLS)", set: move |v: bool| p5(v.to_string()) } if host.tls { Check { on: host.loose, text: "Chấp nhận chứng chỉ tự ký", set: move |v: bool| p7(v.to_string()) } } Check { on: host.passive, text: "Passive", set: move |v: bool| p6(v.to_string()) }
                button { disabled: busy() || host.host.is_empty(), onclick: to(dir.clone()), if busy() { "Đang kết nối..." } else if on() { "Đọc lại" } else { "Kết nối" } } }
            div { class: "list dirs", "aria-busy": busy(),
                match &*rows.read() {
                    None => rsx! { p { class: "hint", "Kết nối rồi chọn thư mục ở đây." } },
                    Some(Err(e)) => rsx! { p { class: "hint bad", role: "alert", "Không đọc được: {e}" } },
                    Some(Ok(v)) => { let n = v.iter().filter(|e| !e.dir && ftp::wanted(&e.name)).count(); rsx! {
                        p { b { "{readable(&dir)}" } "  {n} ảnh" }
                        if let Some(u) = up { button { class: "line", disabled: busy(), onclick: to(u), "↑ Lên một cấp" } }
                        for e in v.iter().filter(|e| e.dir && !e.name.starts_with('.')) {
                            button { key: "{e.name}", class: "line", disabled: busy(), onclick: to(ftp::join(&dir, &e.name)), "{readable(&e.name)}" }
                        }
                    } }
                }
            }
        }
    }
}

const PLAIN: &str = "Mật khẩu lưu dạng chữ thường trong file cài đặt trên máy này.";

/// Vì sao chưa lưu ảnh vào đây được; rỗng: được.
fn bad_place(d: &str) -> &'static str {
    if !Path::new(d).is_absolute() { "Hãy chọn thư mục lưu ảnh trên máy." } else if take::CARDS.read().iter().any(|c| Path::new(d).starts_with(&c.0)) { "Nơi lưu đang nằm trên thẻ nhớ. Hãy chọn thư mục trên máy." } else { "" }
}

fn here() -> String {
    folder::FOLDER.peek().as_ref().map(|d| d.to_string_lossy().to_string()).unwrap_or_default()
}

/// Nơi lưu và việc tự làm cho ảnh mới, chung cho hai cửa sổ nhận ảnh.
#[component]
fn Into(dest: String, set: EventHandler<String>, off: bool) -> Element {
    let then = SETTINGS.read().live_then.clone();
    rsx! {
        Field { name: "Lưu vào", input { r#type: "text", class: "wide", disabled: off, value: "{dest}", placeholder: "thư mục trên máy", "aria-label": "Lưu vào", onchange: move |e| set.call(e.value().trim().into()) } button { disabled: off, onclick: move |_| choose("Chọn thư mục lưu ảnh", move |d| set.call(d)), "Chọn..." } }
        Field { name: "Ảnh mới", select { "aria-label": "Tự làm cho ảnh mới", onchange: |e| tweak(|s| s.live_then = e.value()),
            option { value: "", selected: then.is_empty(), "(để nguyên ảnh)" }
            option { value: "full", selected: then == "full", "FULL AUTO" }
            preset::Options { now: then.clone() }
        } }
    }
}

// ------------------------------------------------------------ nhận ảnh từ máy chủ
#[component]
pub fn GetBox() -> Element {
    let s = SETTINGS.read().ftp_get.clone();
    let on = use_signal(|| false);
    use_hook(|| if SETTINGS.peek().ftp_get.dest.is_empty() { let d = here(); tweak(|s| s.ftp_get.dest = d) });
    let (bad, busy, st) = (bad_place(&s.dest), pulling(), PULLED.read().clone());
    let start = move |_| {
        let s = SETTINGS.peek().ftp_get.clone();
        if let Err(e) = folder::pour_into(Path::new(&s.dest)) { return *NOTE.write() = e }
        *PULL.write() = Some(Puller::start(s));
        close();
        *NOTE.write() = "Nhận ảnh từ máy chủ FTP: ảnh về tới đâu hiện trong lưới tới đó".into();
    };
    rsx! {
        Frame { title: "Nhận ảnh từ máy chủ FTP", class: "wide wire",
            if busy {
                p { class: "state on", role: "status", b { "{st.say}" } span { "Đã nhận {st.done.saturating_sub(st.bad)} / {st.all} ảnh" if st.bad > 0 { ", {st.bad} ảnh lỗi" } if !st.last.is_empty() { " · {st.last}" } } }
            } else {
                Server { host: s.from.clone(), dir: s.remote.clone(), on, set: |h| tweak(|s| s.ftp_get.from = h), go: |d| tweak(|s| s.ftp_get.remote = d) }
                Field { name: "", Check { on: s.deep, text: "Lấy cả thư mục con (mỗi máy ảnh một thư mục)", set: |v| tweak(|s| s.ftp_get.deep = v) } }
                Field { name: "Tải", Pick { value: if s.old { "o" } else { "n" }, options: vec![("n", "Chỉ ảnh gửi lên từ lúc này"), ("o", "Cả ảnh đã có sẵn trong thư mục")], set: |v: String| tweak(|s| s.ftp_get.old = v == "o"), label: "Tải ảnh nào" } }
                Field { name: "Xem ảnh mới", Count { value: s.every as f32, min: 1.0, max: 60.0, unit: "giây một lần, tải cùng lúc", set: |v| tweak(|s| s.ftp_get.every = v as u32), label: "Số giây" } Count { value: s.hands as f32, min: 1.0, max: 5.0, unit: "ảnh", set: |v| tweak(|s| s.ftp_get.hands = v as u32), label: "Tải cùng lúc" } }
                Into { dest: s.dest.clone(), off: false, set: |d| tweak(|s| s.ftp_get.dest = d) }
                p { class: "hint", "Chỉ đọc máy chủ, không xoá hay sửa gì trên đó. {PLAIN}" }
                if on() && !bad.is_empty() { p { class: "hint bad", role: "alert", "{bad}" } }
            }
            footer {
                button { onclick: |_| close(), "Đóng" }
                if busy { button { class: "main", onclick: |_| { if let Some(p) = PULL.write().take() { p.stop() } *NOTE.write() = "Đã dừng nhận ảnh từ máy chủ FTP".into() }, "Dừng nhận" } }
                else { button { class: "main", disabled: !on() || !bad.is_empty(), onclick: start, "Bắt đầu nhận" } }
            }
        }
    }
}

// ------------------------------------------------------------ máy ảnh gửi vào app
#[component]
pub fn CamBox() -> Element {
    let s = SETTINGS.read().cam.clone();
    use_hook(|| if SETTINGS.peek().cam.dest.is_empty() { let d = here(); tweak(|s| s.cam.dest = d) });
    let mut nets = use_signal(networks);
    // vừa nối Wi-Fi, vừa bật điểm phát sóng: địa chỉ tự cập nhật
    use_future(move || async move { loop { pause(3000).await; let n = networks(); if *nets.peek() != n { nets.set(n) } } });
    let mut which = use_signal(|| 0usize);
    let mut fail = use_signal(String::new);
    let (on, st) = (listening(), CAMS.read().clone());
    let list = nets.read().clone();
    let ip = list.get(which()).or(list.first()).map_or("Chưa nối mạng".into(), |n| n.1.clone());
    let plain = |t: &str| !t.is_empty() && t.len() <= 32 && t.bytes().all(|c| (0x21..0x7f).contains(&c)); // máy ảnh không gõ được dấu, dấu cách
    let bad = if s.port == 0 { "Cổng là một số từ 1 đến 65535. Máy ảnh thường để sẵn 21." } else if !plain(&s.user) || !plain(&s.password) { "Tên đăng nhập và mật khẩu: chữ không dấu, không dấu cách, tối đa 32 ký tự." } else { bad_place(&s.dest) };
    let start = move |_| {
        let c = SETTINGS.peek().cam.clone();
        fail.set(String::new());
        if let Err(e) = folder::pour_into(Path::new(&c.dest)) { return fail.set(e) }
        match camera::Box::open(c.clone()) {
            Ok(b) => { *CAMS.write() = Default::default(); *DOOR.write() = Some(b) }
            Err(e) => fail.set(format!("Chưa bật được: {}.", camera::friendly(&e, c.port))),
        }
    };
    let set = |f: &dyn Fn(&mut Cam)| tweak(|s| f(&mut s.cam));
    let copy = |t: String| js(format!("navigator.clipboard.writeText({})", serde_json::to_string(&t).unwrap_or_default()));
    let rows = [("Địa chỉ máy chủ (IP)", ip.clone()), ("Cổng (port)", s.port.to_string()), ("Tên đăng nhập (user)", s.user.clone()), ("Mật khẩu (password)", s.password.clone())];
    rsx! {
        Frame { title: "Máy ảnh gửi ảnh vào app", class: "wide wire",
            div { class: if !on { "state" } else if st.cams > 0 { "state on" } else { "state wait" }, role: "status",
                div { b { if !on { "Đang tắt" } else if st.cams > 0 { "{st.cams} máy ảnh đang nối" } else { "Đang bật, chờ máy ảnh nối vào" } }
                    span { if !on { "Bật lên rồi nhập các dòng dưới vào máy ảnh." } else if st.n > 0 { "Đã nhận {st.n} ảnh ({st.bytes / 1048576} MB), mới nhất: {st.last}" } else { "Ảnh gửi tới sẽ hiện ngay trong lưới." } } }
                if on { button { onclick: |_| { if let Some(d) = DOOR.write().take() { d.stop() } *NOTE.write() = format!("Đã tắt nhận ảnh từ máy ảnh, nhận được {} ảnh", CAMS.peek().n) }, "Tắt" } } else { button { class: "main", disabled: !bad.is_empty(), onclick: start, "Bật nhận ảnh" } }
            }
            div { class: "card4",
                for (i, (k, v)) in rows.into_iter().enumerate() {
                    label { key: "{k}", span { "{k}" }
                        input { r#type: "text", readonly: i == 0 || on, value: "{v}", onchange: move |e| { let t = e.value().trim().to_string(); set(&|c| match i { 1 => c.port = t.parse().unwrap_or(0), 2 => c.user = t.clone(), _ => c.password = t.clone() }) } }
                        button { onclick: move |_| copy(v.clone()), "Chép" } }
                }
                if list.len() > 1 { label { span { "Mạng đang dùng" } select { onchange: move |e| which.set(e.value().parse().unwrap_or(0)), for (i, (n, a)) in list.iter().enumerate() { option { key: "{n}{a}", value: "{i}", selected: which() == i, "{n}  ({a})" } } } } }
            }
            p { class: "hint", "Máy ảnh và máy tính nối cùng một Wi-Fi hoặc cùng một bộ phát. Trong máy ảnh, mở phần FTP, tạo máy chủ mới kiểu FTP (không phải FTPS hay SFTP), nhập bốn dòng trên, thư mục đích để trống hoặc “/”, rồi bật gửi ảnh tự động. Máy hỏi về tường lửa thì bấm Cho phép (Allow), nếu không máy ảnh sẽ báo không nối được." }
            Into { dest: s.dest.clone(), off: on, set: |d| tweak(|s| s.cam.dest = d) }
            if !fail.read().is_empty() || (!on && !bad.is_empty()) { p { class: "hint bad", role: "alert", if fail.read().is_empty() { "{bad}" } else { "{fail}" } } }
            footer {
                if on { p { class: "hint", "Đóng cửa sổ này, app vẫn nhận ảnh." } }
                button { disabled: on, onclick: move |_| set(&|c| c.password = new_password()), "Đổi mật khẩu khác" }
                button { onclick: |_| close(), "Đóng" }
            }
        }
    }
}

// ------------------------------------------------------------ gửi ảnh lên máy chủ
/// Ctrl+U ở Culling: đã đặt máy chủ thì gửi luôn, chưa thì hỏi.
pub fn send_now() {
    if targets().is_empty() { return }
    if SETTINGS.peek().ftp_put.host.is_empty() { *SHEET.write() = Some(Sheet::FtpPut) } else { send(targets()) }
}

/// Dựng ảnh theo thiết lập ở tab Export rồi gửi thẳng, không để lại file trên máy.
fn send(ids: Vec<u32>) {
    if ids.is_empty() || BUSY.peek().is_some() { return }
    close();
    let s = SETTINGS.peek().clone();
    let pool: Arc<Mutex<Vec<Up>>> = Arc::default();
    spawn_forever(async move {
        let (n, bad, done) = (ids.len(), std::cell::RefCell::new(String::new()), std::cell::Cell::new(0usize));
        let order: std::collections::HashMap<u32, usize> = ids.iter().enumerate().map(|(i, id)| (*id, i)).collect();
        crew::each_by(crew::exporters(&ids).min(3), &ids, "Đang gửi lên FTP", || true, |id| {
            let (o, to, dir, pool, at) = (s.out.clone(), s.ftp_put.clone(), s.ftp_put_dir.clone(), pool.clone(), order[&id]);
            let (bad, done) = (&bad, &done);
            async move {
                let Some(p) = photo(id) else { return };
                let got = crew::run(move || {
                    let (b, ..) = ship::make(&p, &o)?;
                    let mut up = pool.lock().unwrap().pop().unwrap_or_else(|| Up::new(to, dir));
                    let r = up.send(&ship::name(&o, &p, at, n), &b);
                    pool.lock().unwrap().push(up);
                    r
                }).await;
                match got { Some(Ok(())) => done.set(done.get() + 1), Some(Err(e)) => *bad.borrow_mut() = e, None => *bad.borrow_mut() = "hết bộ nhớ".into() }
            }
        }).await;
        let bad = bad.into_inner();
        *NOTE.write() = format!("Đã gửi {} / {n} ảnh lên máy chủ FTP{}", done.get(), if bad.is_empty() { String::new() } else { format!(". Lỗi: {bad}") });
    });
}

/// Gửi các file vừa xuất lên máy chủ. -> câu báo
pub async fn upload(files: Vec<std::path::PathBuf>) -> String {
    let s = SETTINGS.peek().clone();
    if s.ftp_put.host.is_empty() { return "Chưa gửi FTP: chưa đặt máy chủ (Cài đặt FTP ở tab Export)".into() }
    let n = files.len();
    let up = Arc::new(Mutex::new(Up::new(s.ftp_put, s.ftp_put_dir)));
    let (mut done, mut bad) = (0, String::new());
    for (i, f) in files.into_iter().enumerate() {
        *BUSY.write() = Some(("Đang gửi lên FTP".into(), i, n));
        let up = up.clone();
        match crew::run(move || { let b = std::fs::read(&f).map_err(|e| e.to_string())?; up.lock().unwrap().send(&f.file_name().unwrap_or_default().to_string_lossy(), &b) }).await {
            Some(Ok(())) => done += 1,
            Some(Err(e)) => { bad = e; break }
            None => { bad = "hết bộ nhớ".into(); break }
        }
    }
    *BUSY.write() = None;
    format!("Đã gửi {done} / {n} ảnh lên máy chủ FTP{}", if bad.is_empty() { String::new() } else { format!(". Lỗi: {bad}") })
}

#[component]
pub fn PutBox() -> Element {
    let s = SETTINGS.read().clone();
    let on = use_signal(|| false);
    let n = targets().len();
    rsx! {
        Frame { title: "Gửi ảnh lên máy chủ FTP", class: "wide wire",
            Server { host: s.ftp_put.clone(), dir: s.ftp_put_dir.clone(), on, set: |h| tweak(|s| s.ftp_put = h), go: |d| tweak(|s| s.ftp_put_dir = d) }
            Field { name: "Gửi vào", input { r#type: "text", class: "wide", value: "{s.ftp_put_dir}", "aria-label": "Thư mục trên máy chủ", onchange: |e| tweak(|s| s.ftp_put_dir = if e.value().trim().is_empty() { "/".into() } else { e.value().trim().into() }) } }
            p { class: "hint", "Ảnh được dựng theo thiết lập ở tab Export (định dạng, cỡ, logo, tên file) rồi gửi thẳng. Thư mục chưa có thì app tạo; file trùng tên trên máy chủ bị thay. Lần sau bấm Ctrl+U ở Culling là gửi luôn. {PLAIN}" }
            footer {
                button { onclick: |_| close(), "Đóng" }
                button { class: "main", disabled: n == 0 || s.ftp_put.host.is_empty() || BUSY.read().is_some(), onclick: |_| send(targets()), if n > 0 { "Gửi {n} ảnh" } else { "Chưa chọn ảnh" } }
            }
        }
    }
}
