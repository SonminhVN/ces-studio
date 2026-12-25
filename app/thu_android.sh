#!/usr/bin/env bash
# Chạy bài tự thử trên máy ảo Android đang mở (adb thấy đúng một máy). Ra: app/ra/thu/ gồm ket_qua.txt và ảnh chụp màn hình.
cd "$(dirname "$0")"; out=ra/thu; mkdir -p $out; id=vn.ces.studio
shot() { adb exec-out screencap -p > "$out/$1.png"; }
adb install -r ra/ces_studio_x64.apk || exit 1
once() {                                          # một lượt mở app, tới dòng XONG hoặc hết giờ
  adb logcat -c; adb shell monkey -p $id -c android.intent.category.LAUNCHER 1 > /dev/null
  timeout "$1" adb logcat -v raw | grep --line-buffered -oE 'CES (MÁY|OK  |FAIL|HỎNG|XONG|CHỤP|    ).*|FATAL EXCEPTION.*|.*panicked at.*' | sed -u 's/", source:.*//; s/^CES //' | while IFS= read -r l; do
    case "$l" in "CHỤP chia_se") sleep 1; shot chia_se; echo "     bảng chia sẻ: $(adb shell dumpsys activity activities | grep -m1 topResumedActivity | sed 's/.* u0 //')"; adb shell input keyevent KEYCODE_BACK;; "CHỤP "*) sleep 1; shot "${l#CHỤP }";; XONG*) echo "$l"; adb shell log -t het het; break;; *) echo "$l";; esac
  done | tee -a $out/ket_qua.txt
}
once 700
adb logcat -d > $out/logcat.txt
echo "--- mở lại" | tee -a $out/ket_qua.txt; adb shell am force-stop $id; sleep 1; once 90
echo "--- thư viện ảnh" | tee -a $out/ket_qua.txt; adb shell content query --uri content://media/external/images/media --projection _display_name:relative_path:_size | tee -a $out/ket_qua.txt
top() { adb shell dumpsys activity activities | grep -m1 topResumedActivity | sed 's/.* u0 //; s/ t[0-9]*}.*//'; }
note() { echo "$*" | tee -a $out/ket_qua.txt; }
adb shell input keyevent KEYCODE_HOME; sleep 1; adb shell monkey -p $id -c android.intent.category.LAUNCHER 1 > /dev/null; sleep 4; note "mở lại từ nền: $(top)"; shot nen
# chọn ảnh thật từ máy: đẩy một ảnh vào thư viện, bấm dấu cộng, chọn ảnh đầu tiên
adb root > /dev/null; sleep 2; have() { adb shell ls /data/data/$id/files/anh | grep -c _m.jpg; }; before=$(have)
adb push ../autoedit/assets/demo/demo.jpg /sdcard/Pictures/thu_chon.jpg > /dev/null; adb shell content call --uri content://media --method scan_volume --arg external_primary > /dev/null 2>&1; sleep 3
w=$(adb shell wm size | grep -oE '[0-9]+x' | tail -1 | tr -d x); d=$(adb shell wm density | grep -oE '[0-9]+' | tail -1); bar=$(adb shell dumpsys window | grep -oE 'statusBars[^]]*frame=\[0,0\]\[[0-9]+,[0-9]+' | head -1 | grep -oE '[0-9]+$')
adb shell input tap $((w - 32 * d / 160)) $((${bar:-128} + 28 * d / 160)); sleep 5; note "bấm dấu cộng: $(top)"; shot chon_anh_he_thong
tap_on() {                                         # bấm vào phần tử có chữ khớp mẫu $1 trong màn hình hiện tại
  adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1
  local b; b=$(adb shell cat /sdcard/ui.xml | tr '>' '\n' | grep -E "$1" | head -1 | grep -oE 'bounds="\[[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+' | grep -oE '[0-9]+' | tr '\n' ' ')
  [ -n "$b" ] || return 1; set -- $b; adb shell input tap $((($1 + $3) / 2)) $((($2 + $4) / 2)); sleep 2
}
tap_on 'thu_chon|content-desc="Photo taken|icon_thumb' || note "không thấy ảnh trong bảng chọn"
tap_on 'text="(Select|SELECT|Add|Done|Open|OPEN)' || true
sleep 5; note "chọn ảnh từ máy: $before -> $(have) ảnh, $(top)"; [ "$(have)" -gt "$before" ] || note "FAIL chưa nhận được ảnh chọn từ máy"
adb shell input keyevent KEYCODE_BACK; sleep 4; note "nút lùi ở lưới: $(top)"; case "$(top)" in $id*) note "FAIL nút lùi không ra khỏi app";; esac
adb shell cmd uimode night no > /dev/null; adb shell monkey -p $id -c android.intent.category.LAUNCHER 1 > /dev/null; sleep 3; p=$(adb shell pidof $id); adb shell cmd uimode night yes > /dev/null; sleep 3; adb shell cmd uimode night no > /dev/null; sleep 2; [ "$(adb shell pidof $id)" = "$p" ] && note "đổi chế độ tối: app vẫn chạy" || note "FAIL đổi chế độ tối làm app mở lại"
adb shell dumpsys meminfo $id | grep -E "TOTAL PSS|TOTAL:" | tee -a $out/ket_qua.txt
grep -q "^XONG" $out/ket_qua.txt && ! grep -qE "^FAIL|panicked|FATAL" $out/ket_qua.txt
