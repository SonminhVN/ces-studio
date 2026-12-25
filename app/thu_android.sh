#!/usr/bin/env bash
# Chạy bài tự thử trên máy ảo Android đang mở (adb thấy đúng một máy). Ra: app/ra/thu/ gồm ket_qua.txt và ảnh chụp màn hình.
cd "$(dirname "$0")"; out=ra/thu; mkdir -p $out; id=vn.ces.studio
shot() { adb exec-out screencap -p > "$out/$1.png"; }
adb install -r ra/ces_studio_x64.apk || exit 1
once() {                                          # một lượt mở app, tới dòng XONG hoặc hết giờ
  local n=0 z=$((SECONDS + $1)) m l
  adb logcat -c; adb shell monkey -p $id -c android.intent.category.LAUNCHER 1 > /dev/null
  adb logcat -v raw > $out/noi.txt 2>/dev/null & local p=$!
  while [ $SECONDS -lt $z ]; do
    grep -oE 'CES (MÁY|OK  |FAIL|HỎNG|XONG|CHỤP|    ).*|FATAL EXCEPTION.*|.*panicked at.*' $out/noi.txt | sed 's/", source:.*//; s/^CES //' > $out/loc.txt
    m=$(wc -l < $out/loc.txt)
    while [ $n -lt "$m" ]; do
      n=$((n + 1)); l=$(sed -n "${n}p" $out/loc.txt)
      case "$l" in
        "CHỤP chia_se") sleep 1; shot chia_se; echo "     bảng chia sẻ: $(top)"; adb shell input keyevent KEYCODE_BACK;;
        "CHỤP "*) sleep 1; shot "${l#CHỤP }";;
        XONG*) echo "$l"; kill $p; return;;
        *) echo "$l";;
      esac
    done; sleep .4
  done; echo "HẾT GIỜ"; kill $p
}
top() { adb shell dumpsys activity activities | grep -m1 topResumedActivity | sed 's/.* u0 //; s/ t[0-9]*}.*//'; }
note() { echo "$*" | tee -a $out/ket_qua.txt; }
# máy ảo vừa khởi động xong thì màn hình chính còn nặng, có lần đứng hẳn và nuốt luôn lần mở app đầu tiên: chờ nó yên, đóng hộp "không phản hồi" nếu có
for i in $(seq 1 20); do case "$(top)" in *auncher*) break;; esac; sleep 3; done; sleep 12; adb shell am broadcast -a android.intent.action.CLOSE_SYSTEM_DIALOGS > /dev/null 2>&1
adb shell monkey -p $id -c android.intent.category.LAUNCHER 1 > /dev/null; sleep 15; case "$(top)" in $id*) ;; *) note "lần mở đầu chưa lên: $(top)";; esac; adb shell am force-stop $id; adb shell pm clear $id > /dev/null; sleep 2
once 420 | tee -a $out/ket_qua.txt
adb logcat -d > $out/logcat.txt
echo "--- mở lại" | tee -a $out/ket_qua.txt; adb shell am force-stop $id; sleep 1; once 60 | tee -a $out/ket_qua.txt
echo "--- thư viện ảnh" | tee -a $out/ket_qua.txt; adb shell content query --uri content://media/external/images/media --projection _display_name:relative_path:_size | tee -a $out/ket_qua.txt
adb shell input keyevent KEYCODE_HOME; sleep 1; adb shell monkey -p $id -c android.intent.category.LAUNCHER 1 > /dev/null; sleep 4; note "mở lại từ nền: $(top)"; shot nen
# chọn ảnh thật từ máy: đẩy một ảnh vào thư viện, bấm dấu cộng, chọn ảnh đầu tiên
adb root > /dev/null; sleep 2; have() { adb shell ls /data/data/$id/files/anh | grep -c _m.jpg; }; before=$(have)
adb push ../autoedit/assets/demo/demo.jpg /sdcard/Pictures/thu_chon.jpg > /dev/null; timeout 20 adb shell content call --uri content://media --method scan_volume --arg external_primary > /dev/null 2>&1; sleep 3
w=$(adb shell wm size | grep -oE '[0-9]+x' | tail -1 | tr -d x); d=$(adb shell wm density | grep -oE '[0-9]+' | tail -1); bar=$(adb shell dumpsys window | grep -oE 'statusBars[^]]*frame=\[0,0\]\[[0-9]+,[0-9]+' | head -1 | grep -oE '[0-9]+$')
adb shell input tap $((w - 32 * d / 160)) $((${bar:-128} + 28 * d / 160)); sleep 5; note "bấm dấu cộng: $(top)"; shot chon_anh_he_thong
tap_on() {                                         # bấm vào phần tử có chữ khớp mẫu $1 trong màn hình hiện tại
  timeout 25 adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1
  local b; b=$(adb shell cat /sdcard/ui.xml | tr '>' '\n' | grep -E "$1" | head -1 | grep -oE 'bounds="\[[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+' | grep -oE '[0-9]+' | tr '\n' ' ')
  [ -n "$b" ] || return 1; set -- $b; adb shell input tap $((($1 + $3) / 2)) $((($2 + $4) / 2)); sleep 2
}
tap_on 'thu_chon|content-desc="Photo taken|icon_thumb' || note "không thấy ảnh trong bảng chọn"
tap_on 'text="(Select|SELECT|Add|Done|Open|OPEN)' || true
for i in $(seq 1 15); do [ "$(have)" -gt "$before" ] && break; sleep 2; [ $i = 6 ] && { shot chon_chua_xong; note "đang ở $(top), chữ trên màn hình: $(timeout 25 adb shell uiautomator dump /sdcard/ui.xml > /dev/null 2>&1; adb shell cat /sdcard/ui.xml | grep -oE 'text="[^"]+"' | tr '\n' ' ' | cut -c1-300)"; tap_on 'text="(Select|SELECT|Add|Done|Open|OPEN)' || true; }; done; note "chọn ảnh từ máy: $before -> $(have) ảnh, $(top)"; [ "$(have)" -gt "$before" ] || note "FAIL chưa nhận được ảnh chọn từ máy"
adb shell input keyevent KEYCODE_BACK; sleep 4; note "nút lùi ở lưới: $(top)"; case "$(top)" in $id*) note "FAIL nút lùi không ra khỏi app";; esac
adb shell cmd uimode night no > /dev/null; adb shell monkey -p $id -c android.intent.category.LAUNCHER 1 > /dev/null; sleep 3; p=$(adb shell pidof $id); adb shell cmd uimode night yes > /dev/null; sleep 3; adb shell cmd uimode night no > /dev/null; sleep 2; [ "$(adb shell pidof $id)" = "$p" ] && note "đổi chế độ tối: app vẫn chạy" || note "FAIL đổi chế độ tối làm app mở lại"
adb shell dumpsys meminfo $id | grep -E "TOTAL PSS|TOTAL:" | tee -a $out/ket_qua.txt
grep -q "^XONG" $out/ket_qua.txt && ! grep -qE "^FAIL|panicked|FATAL|HẾT GIỜ" $out/ket_qua.txt
