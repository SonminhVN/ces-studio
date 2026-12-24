#!/usr/bin/env bash
# Chạy bài tự thử trên máy ảo Android đang mở (adb thấy đúng một máy). Ra: app/ra/thu/ gồm ket_qua.txt và ảnh chụp màn hình.
cd "$(dirname "$0")"; out=ra/thu; mkdir -p $out; id=vn.ces.studio
shot() { adb exec-out screencap -p > "$out/$1.png"; }
adb install -r ra/ces_studio_x64.apk || exit 1
once() {                                          # một lượt mở app, tới dòng XONG hoặc hết giờ
  adb logcat -c; adb shell monkey -p $id -c android.intent.category.LAUNCHER 1 > /dev/null
  timeout "$1" adb logcat -v raw | grep --line-buffered -oE 'CES (MÁY|OK  |FAIL|HỎNG|XONG|CHỤP|    ).*|FATAL EXCEPTION.*|.*panicked at.*' | sed -u 's/", source:.*//; s/^CES //' | while IFS= read -r l; do
    case "$l" in "CHỤP "*) sleep 1; shot "${l#CHỤP }";; XONG*) echo "$l"; adb shell log -t het het; break;; *) echo "$l";; esac
  done | tee -a $out/ket_qua.txt
}
once 700
adb logcat -d > $out/logcat.txt
echo "--- mở lại" | tee -a $out/ket_qua.txt; adb shell am force-stop $id; sleep 1; once 90
echo "--- thư viện ảnh" | tee -a $out/ket_qua.txt; adb shell content query --uri content://media/external/images/media --projection _display_name:relative_path:_size | tee -a $out/ket_qua.txt
adb shell input keyevent KEYCODE_BACK; sleep 2; echo "sau nút lùi: $(adb shell dumpsys activity activities | grep -m1 topResumedActivity)" | tee -a $out/ket_qua.txt
adb shell monkey -p $id -c android.intent.category.LAUNCHER 1 > /dev/null; sleep 5; shot nen
w=$(adb shell wm size | grep -oE '[0-9]+x' | tail -1 | tr -d x); d=$(adb shell wm density | grep -oE '[0-9]+' | tail -1)
adb shell input tap $((w - 32 * d / 160)) $((${BAR:-52} * d / 160)); sleep 5; shot chon_anh_he_thong; adb shell input keyevent KEYCODE_BACK; sleep 1
adb shell dumpsys meminfo $id | grep -E "TOTAL PSS|TOTAL:" | tee -a $out/ket_qua.txt
grep -q "^XONG" $out/ket_qua.txt && ! grep -qE "^FAIL|panicked|FATAL" $out/ket_qua.txt
