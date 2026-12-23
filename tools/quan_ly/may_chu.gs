/**
 * Máy chủ cấp quyền dùng CES Studio. Dán toàn bộ file này vào Tiện ích mở rộng > Apps Script của một Google Sheet trống.
 * Cách cài từng bước: HUONG_DAN_CAP_QUYEN.md cùng thư mục.
 *
 * Trang "Thành viên": ai được dùng. Trang "Máy": máy nào đang dùng. Sửa thẳng trong hai trang này, không cần đụng tới mã.
 * App gửi mã thành viên và mã máy; được phép thì nhận về một giấy phép có chữ ký, dùng được một số ngày kể cả khi không có mạng.
 * Khoá để ký tự sinh lúc cài đặt và chỉ nằm trong tài khoản Google này. App chỉ có nửa công khai, đủ để kiểm chữ ký chứ không ký được.
 */
const TV = 'Thành viên', MAY = 'Máy', CD = 'Cài đặt';
const COT_TV = ['Mã', 'Họ tên', 'Trạng thái', 'Số máy', 'Hết hạn', 'Ghi chú'];
const COT_MAY = ['Mã', 'Họ tên', 'Tên máy', 'Trạng thái', 'Đăng nhập lần đầu', 'Dùng lần cuối', 'Phiên bản', 'Mã máy'];
const DUOC = 'Cho phép', KHOA = 'Khoá', CHO = 'Chờ duyệt';
const NGAY = 'Số ngày dùng không cần mạng', SO_MAY = 'Số máy mỗi người', NHAN = 'Lời nhắn khi chưa vào được';
const MAC_DINH = [[NGAY, 14], [SO_MAY, 2], [NHAN, 'Liên hệ Ban điều hành Thể thao Nhân văn CES nếu cần giúp.']];
const CHU = 'BCDFGHJKMNPQRSTVWXYZ23456789';         // bỏ 0 O 1 I L cho khỏi gõ nhầm; bỏ A E U để bảng tính không tưởng mã là ngày (MAR2-2345)
const TOI_DA = 12;                                  // số dòng máy nhiều nhất của một mã, kể cả đang chờ và đã khoá

// ---------------------------------------------------------------- trong Google Sheet
function onOpen() {
  SpreadsheetApp.getUi().createMenu('CES Studio').addItem('Cài đặt lần đầu', 'caiDat').addItem('Thêm thành viên...', 'themThanhVien')
    .addToUi();
}

/** Tạo ba trang và khoá ký. Chạy lại bao nhiêu lần cũng được: thứ đã có thì giữ nguyên. */
function caiDat() {
  const so = SpreadsheetApp.getActiveSpreadsheet();
  trang_(so, TV, COT_TV, [DUOC, KHOA], 3);
  trang_(so, MAY, COT_MAY, [DUOC, KHOA, CHO], 4);
  const cd = trang_(so, CD, ['Mục', 'Giá trị']);
  const co = cd.getDataRange().getValues().map(d => d[0]);
  MAC_DINH.filter(d => co.indexOf(d[0]) < 0).forEach(d => cd.appendRow(d));
  const tu = PropertiesService.getScriptProperties();
  if (!tu.getProperty('N')) tu.setProperties(taoKhoa_());
  tu.setProperty('SO', so.getId());
  so.toast('Xong. Tiếp theo: Triển khai > Tuỳ chọn triển khai mới > Ứng dụng web.', 'CES Studio', 15);
}

function trang_(so, ten, cot, chon, cotChon) {
  let t = so.getSheetByName(ten);
  if (t) return t;
  t = so.insertSheet(ten);
  t.appendRow(cot);
  t.setFrozenRows(1);
  if (chon) t.getRange(2, 1, t.getMaxRows() - 1, 1).setNumberFormat('@');
  t.getRange(1, 1, 1, cot.length).setFontWeight('bold');
  if (chon) t.getRange(2, cotChon, t.getMaxRows() - 1, 1).setDataValidation(SpreadsheetApp.newDataValidation().requireValueInList(chon, true).build());
  return t;
}

/** Hỏi tên (nhiều người thì cách nhau bằng dấu phẩy), mỗi người một mã mới. */
function themThanhVien() {
  const ui = SpreadsheetApp.getUi();
  const r = ui.prompt('Thêm thành viên', 'Họ tên. Nhiều người thì cách nhau bằng dấu phẩy:', ui.ButtonSet.OK_CANCEL);
  if (r.getSelectedButton() !== ui.Button.OK) return;
  const t = so_().getSheetByName(TV);
  const co = t.getDataRange().getValues().map(d => gon_(d[0]));
  const moi = r.getResponseText().split(/[,\n]/).map(x => sach_(x, 60)).filter(x => x).map(ten => {
    let ma;
    do ma = maMoi_(); while (co.indexOf(gon_(ma)) >= 0);
    co.push(gon_(ma));
    t.appendRow([ma, ten, DUOC, caiDat_()[SO_MAY], '', '']);
    return ten + ': ' + ma;
  });
  if (moi.length) ui.alert('Gửi mã cho từng người', moi.join('\n'), ui.ButtonSet.OK);
}

// ---------------------------------------------------------------- app hỏi vào đây
function doPost(e) {
  const khoa = LockService.getScriptLock();
  let r;
  try {
    khoa.waitLock(20000);
    r = xuLy_(JSON.parse(e.postData.contents));
  } catch (loi) {
    console.error(loi);                               // xem ở Apps Script > Lượt thực thi
    r = {ok: false, why: 'ban', msg: 'Máy chủ cấp quyền đang bận, thử lại sau ít phút.'};
  } finally {
    khoa.releaseLock();
  }
  return ContentService.createTextOutput(JSON.stringify(r)).setMimeType(ContentService.MimeType.JSON);
}

/** Mở địa chỉ web app bằng trình duyệt: hiện dòng kết nối để gắn vào app. Dòng này không phải bí mật. */
function doGet() {
  const n = PropertiesService.getScriptProperties().getProperty('N');
  return ContentService.createTextOutput(n ? 'Máy chủ cấp quyền CES Studio đang chạy.\n\nDòng kết nối cho app:\nCES1 ' + ScriptApp.getService().getUrl() + ' ' + n
    : 'Chưa cài đặt: mở Google Sheet, chọn CES Studio > Cài đặt lần đầu.');
}

function xuLy_(q) {
  const so = so_(), cd = caiDat_(), nay = new Date();
  const tuChoi = (why, msg) => ({ok: false, why: why, msg: msg + (cd[NHAN] ? ' ' + cd[NHAN] : '')});
  const ma = gon_(q.code), may = String(q.dev || '');
  if (!/^m[0-9a-f]{32}$/.test(may) || !ma) return tuChoi('sai', 'Mã thành viên không đúng.');
  const nguoi = so.getSheetByName(TV).getDataRange().getValues().slice(1).find(d => gon_(d[0]) === ma);
  if (!nguoi) return tuChoi('sai', 'Mã thành viên không đúng.');
  const t = so.getSheetByName(MAY), ds = t.getDataRange().getValues().slice(1).map((d, i) => ({d: d, hang: i + 2})).filter(x => gon_(x.d[0]) === ma);
  const dong = ds.find(x => x.d[7] === may);
  if (q.do === 'ra') {
    if (dong && la_(dong.d[3], DUOC)) t.deleteRow(dong.hang);
    return {ok: true};
  }
  if (!la_(nguoi[2], DUOC)) return tuChoi('khoa', 'Mã thành viên này đang bị khoá.');
  const het = nguoi[4] instanceof Date ? nguoi[4].getTime() + 86400000 : Infinity;     // dùng được tới hết ngày ghi trong bảng
  if (nay.getTime() >= het) return tuChoi('het', 'Mã thành viên này đã hết hạn.');
  let duoc = dong ? la_(dong.d[3], DUOC) : false;
  if (!dong) {
    if (ds.length >= TOI_DA) return tuChoi('nhieu', 'Mã này đã đăng nhập trên quá nhiều máy.');
    duoc = ds.filter(x => la_(x.d[3], DUOC)).length < (Number(nguoi[3]) || 1);
    t.appendRow([nguoi[0], nguoi[1], sach_(q.name, 60), duoc ? DUOC : CHO, nay, nay, sach_(q.app, 20), may]);
  } else {
    t.getRange(dong.hang, 6, 1, 2).setValues([[nay, sach_(q.app, 20)]]);
  }
  if (!duoc) return dong && la_(dong.d[3], KHOA) ? tuChoi('khoa', 'Máy này đã bị khoá.')
    : tuChoi('cho', 'Mã này đã dùng đủ số máy. Máy này đang chờ duyệt.');
  const giay = JSON.stringify({v: 1, code: String(nguoi[0]), name: String(nguoi[1]), dev: may, at: Math.floor(nay.getTime() / 1000),
    until: Math.floor(Math.min(nay.getTime() + Math.max(1, Number(cd[NGAY]) || 14) * 86400000, het) / 1000)});
  return {ok: true, t: giay, s: ky_(giay)};
}

// ---------------------------------------------------------------- việc nhỏ
/** Bảng tính này. Chạy dưới dạng web app thì không có "bảng tính đang mở", nên mở theo mã đã ghi lúc cài đặt. */
function so_() { return SpreadsheetApp.openById(PropertiesService.getScriptProperties().getProperty('SO')); }

function caiDat_() {
  const r = {};
  MAC_DINH.forEach(d => r[d[0]] = d[1]);
  so_().getSheetByName(CD).getDataRange().getValues().forEach(d => { if (d[0] in r) r[d[0]] = d[1]; });
  return r;
}

/** Chữ app gửi lên -> chữ an toàn để ghi vào ô: không thành công thức, không quá dài. */
function sach_(x, dai) {
  return String(x == null ? '' : x).replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/^[\s=+\-@']+/, '').trim().slice(0, dai);
}

function gon_(ma) { return String(ma == null ? '' : ma).toUpperCase().replace(/[^0-9A-Z]/g, ''); }
function la_(o, chu) { return String(o).trim().normalize('NFC') === chu.normalize('NFC'); }
function byte_(x) { return x.map(b => (b + 256) % 256); }                       // Apps Script trả byte có dấu
function hex_(x) { return byte_(x).map(b => (b < 16 ? '0' : '') + b.toString(16)).join(''); }
function bam_(chu) { return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, chu, Utilities.Charset.UTF_8); }

/** `bit` bit ngẫu nhiên dạng hex. getUuid lấy từ bộ sinh số an toàn của máy chủ, mỗi mã 122 bit; băm bốn mã ra 256 bit. */
function ngauNhien_(bit) {
  let h = '';
  while (h.length * 4 < bit) h += hex_(bam_([1, 2, 3, 4].map(() => Utilities.getUuid()).join('')));
  return h.slice(0, bit / 4);
}

function maMoi_() {
  let so = BigInt('0x' + ngauNhien_(128)), r = '';
  const co = BigInt(CHU.length);
  for (let i = 0; i < 8; i++) { r += (i === 4 ? '-' : '') + CHU[Number(so % co)]; so /= co; }
  return /^\d/.test(r) ? maMoi_() : r;                                         // bắt đầu bằng chữ: không bị hiểu là số
}

// ---------------------------------------------------------------- chữ ký RSA 2048, SHA-256, PKCS#1 v1.5
function mu_(a, b, n) {
  let r = BigInt(1);
  const nhi = b.toString(2);
  for (let i = 0; i < nhi.length; i++) { r = r * r % n; if (nhi[i] === '1') r = r * a % n; }
  return r;
}

function nguyenTo_(n, nho) {
  const KHONG = BigInt(0), MOT = BigInt(1), HAI = BigInt(2);
  if (nho.some(p => n % p === KHONG)) return false;
  let d = n - MOT, s = 0;
  while (d % HAI === KHONG) { d /= HAI; s++; }
  for (let lan = 0; lan < 12; lan++) {                                           // Miller-Rabin
    let x = mu_(BigInt('0x' + ngauNhien_(256)) + HAI, d, n), dat = x === MOT || x === n - MOT;
    for (let i = 1; i < s && !dat; i++) { x = x * x % n; dat = x === n - MOT; }
    if (!dat) return false;
  }
  return true;
}

function taoKhoa_() {
  const MOT = BigInt(1), E = BigInt(65537), nho = [];
  for (let i = 3; i < 2000; i += 2) if (nho.every(p => i % p)) nho.push(i);
  const nhoB = nho.map(p => BigInt(p));
  const so = () => {
    for (;;) {
      let p = BigInt('0x' + ngauNhien_(1024)) | MOT | BigInt(3) << BigInt(1022);  // hai bit đầu bằng 1: tích đủ 2048 bit
      for (let i = 0; i < 2000; i++, p += BigInt(2)) if (p % E !== MOT && nguyenTo_(p, nhoB)) return p;
    }
  };
  const p = so(), q = so(), phi = (p - MOT) * (q - MOT);
  let a = phi, b = E, x = BigInt(0), y = MOT;                                    // nghịch đảo của E theo phi
  while (b) { const k = a / b; [a, b] = [b, a - k * b]; [x, y] = [y, x - k * y]; }
  return {N: (p * q).toString(16), D: (x < 0 ? x + phi : x).toString(16)};
}

function ky_(chu) {
  const tu = PropertiesService.getScriptProperties();
  const bam = '3031300d060960864801650304020105000420' + hex_(bam_(chu));
  const khoi = '0001' + 'f'.repeat(512 - 6 - bam.length) + '00' + bam;
  return mu_(BigInt('0x' + khoi), BigInt('0x' + tu.getProperty('D')), BigInt('0x' + tu.getProperty('N'))).toString(16).padStart(512, '0');
}
