; File cài CES Studio 2 (bản thử) cho Windows. Cài cho tài khoản hiện tại, không cần quyền Admin, nằm cạnh bản 1.x chứ không thay nó.
; Biên dịch: app/dung_windows.sh
Unicode true
SetCompressor /SOLID lzma
ManifestDPIAware true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "LogicLib.nsh"
!define APP "CES Studio 2"
!define EXE "CES Studio 2.exe"
!define WHO "Ban điều hành Thể thao Nhân văn CES"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\CES Studio 2"
Name "${APP}"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\${APP}"
InstallDirRegKey HKCU "${KEY}" "InstallLocation"
BrandingText "${APP} ${VERSION} · ${WHO}"
VIProductVersion "2.0.0.0"
VIAddVersionKey /LANG=0 "ProductName" "${APP}"
VIAddVersionKey /LANG=0 "CompanyName" "${WHO}"
VIAddVersionKey /LANG=0 "FileDescription" "Cài đặt ${APP}"
VIAddVersionKey /LANG=0 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=0 "LegalCopyright" "© ${WHO}"
!define MUI_ICON "..\autoedit\assets\app.ico"
!define MUI_UNICON "..\autoedit\assets\app.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "..\tools\installer\res\wizard.bmp"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "${APP}, bản thử ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Bản viết lại hoàn toàn của CES Studio, nhẹ và nhanh hơn.$\r$\n$\r$\nBản này nằm riêng, không đụng tới CES Studio 1.x đang có trong máy. Ảnh gốc không bao giờ bị sửa.$\r$\n$\r$\nBấm Tiếp để tiếp tục."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Mở ${APP} ngay"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Vietnamese"

; Khung web WebView2 có sẵn trên Windows 10, 11 còn cập nhật. Máy nào thiếu thì chỉ chỗ tải của Microsoft.
!define VIEW "Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
Function .onInstSuccess
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\${VIEW}" "pv"
  ${If} $0 == ""
    ReadRegStr $0 HKCU "Software\${VIEW}" "pv"
  ${EndIf}
  ${If} $0 == ""
    MessageBox MB_YESNO|MB_ICONINFORMATION "Máy này thiếu WebView2 của Microsoft, app cần nó để vẽ giao diện.$\r$\nMở trang tải của Microsoft bây giờ?" /SD IDNO IDNO +2
    ExecShell "open" "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
  ${EndIf}
FunctionEnd

Section
  nsExec::Exec 'taskkill /F /IM "${EXE}"'
  SetOutPath "$INSTDIR"
  File "/oname=${EXE}" "${BIN}"
  File "${LOADER}"
  File "/oname=GIAY_PHEP.txt" "giay_phep.txt"
  File "${LIBS}/onnxruntime.dll"
  File "${LIBS}/msvcp140.dll"
  File "${LIBS}/msvcp140_1.dll"
  File "${LIBS}/vcruntime140.dll"
  File "${LIBS}/vcruntime140_1.dll"
  File "${LIBS}/GIAY_PHEP_ONNX.txt"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\${EXE}"
  CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\${EXE}"
  WriteRegStr HKCU "${KEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${KEY}" "Publisher" "${WHO}"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\${EXE}"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  nsExec::Exec 'taskkill /F /IM "${EXE}"'
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\WebView2Loader.dll"
  Delete "$INSTDIR\GIAY_PHEP.txt"
  Delete "$INSTDIR\GIAY_PHEP_ONNX.txt"
  Delete "$INSTDIR\onnxruntime.dll"
  Delete "$INSTDIR\msvcp140.dll"
  Delete "$INSTDIR\msvcp140_1.dll"
  Delete "$INSTDIR\vcruntime140.dll"
  Delete "$INSTDIR\vcruntime140_1.dll"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${APP}.lnk"
  Delete "$DESKTOP\${APP}.lnk"
  DeleteRegKey HKCU "${KEY}"
  ; %LOCALAPPDATA%\CES Studio 2 giữ Tag, sao, chỉnh sửa và thói quen AI: hỏi trước khi xoá
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Xoá luôn Tag, sao và các chỉnh sửa đã lưu trong app?$\r$\nẢnh gốc và ảnh đã xuất không bị đụng tới." /SD IDNO IDNO +2
  RMDir /r "$LOCALAPPDATA\CES Studio 2"
SectionEnd
