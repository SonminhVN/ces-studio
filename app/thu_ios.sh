#!/usr/bin/env bash
# Chạy bài tự thử trên iOS Simulator. Ra: app/ra/thu/ gồm ket_qua.txt và ảnh chụp màn hình.
cd "$(dirname "$0")"; out=ra/thu; mkdir -p $out; id=vn.ces.studio
dev=$(xcrun simctl list devices available | grep -oE 'iPhone 1[67]( Pro)? \([0-9A-F-]{36}\)' | tail -1 | grep -oE '[0-9A-F-]{36}'); echo "máy: $dev"
xcrun simctl boot "$dev"; xcrun simctl bootstatus "$dev" -b
xcrun simctl install "$dev" "ra/gia/Payload/CES Studio.app" || exit 1
xcrun simctl privacy "$dev" grant photos-add $id
once() {
  xcrun simctl launch --terminate-running-process --console-pty "$dev" $id > $out/noi.txt 2>&1 & local p=$!; local n=0 z=$((SECONDS + $1))
  while [ $SECONDS -lt $z ]; do
    local m; m=$(wc -l < $out/noi.txt)
    while [ $n -lt "$m" ]; do
      n=$((n + 1)); l=$(sed -n "${n}p" $out/noi.txt | tr -d '\r')
      case "$l" in "CHỤP "*) sleep 1; xcrun simctl io "$dev" screenshot "$out/${l#CHỤP }.png" > /dev/null 2>&1;; XONG*) echo "$l"; kill $p; return;; *"dựng khung"*) ;; *) echo "$l";; esac
    done; sleep .3
  done; echo "HẾT GIỜ"; kill $p
}
once 600 | tee -a $out/ket_qua.txt; cp $out/noi.txt $out/noi_1.txt
echo "--- mở lại" | tee -a $out/ket_qua.txt; once 60 | tee -a $out/ket_qua.txt
grep -q "^XONG" $out/ket_qua.txt && ! grep -qE "^FAIL|panicked|HẾT GIỜ" $out/ket_qua.txt
