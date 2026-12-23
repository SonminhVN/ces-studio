; =====================================================================================================
;  File cài đặt CES Studio (CES_Studio_Setup_<phiên bản>.exe) — giống các app thương mại:
;  trình cài tiếng Việt có hình, chọn thư mục, chọn shortcut, gỡ trong Settings → Apps.
;
;  Dong_Goi_EXE.bat tự biên dịch file này sau khi PyInstaller xong (cần NSIS 3: winget install NSIS.NSIS).
;  Biên dịch tay:  makensis "/DDIST=<đường dẫn dist\CES Studio>" /DVERSION=<phiên bản> tools\installer\CES_Studio.nsi
;
;  * Cài cho tài khoản hiện tại, không cần quyền Admin: %LOCALAPPDATA%\CES Studio
;  * Cài đè bản mới giữ nguyên config.json (cài đặt, FTP), presets\, logo\, ref\, splash_logo.png.
;  * Máy có bản 1.0.1 trở về trước (tên cũ AutoPhotoDesk): chuyển cả thư mục cũ sang CES Studio, không mất gì.
;  * Gỡ: hỏi giữ lại cài đặt hay xoá sạch. Không đụng tới ảnh và thư mục .autoedit của người dùng.
;  * Chạy im lặng: Setup.exe /S  (gỡ im lặng: uninstall.exe /S giữ cài đặt).
; =====================================================================================================
Unicode true
SetCompressor /SOLID lzma
SetCompressorDictSize 64
ManifestDPIAware true
RequestExecutionLevel user

!ifndef DIST
  !define DIST "..\..\dist\CES Studio"
!endif
!ifndef VERSION
  !searchparse /file "..\..\autoedit\__init__.py" 'APP_VERSION = "' VERSION '"'
!endif
!ifndef OUTDIR
  !define OUTDIR "..\..\dist"
!endif

!define APPNAME "CES Studio"
!define EXE "CES Studio.exe"
!define PUBLISHER "Ban điều hành Thể thao Nhân văn CES"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\CES Studio"
; bản 1.0.1 trở về trước cài dưới tên này
!define OLD_NAME "AutoPhotoDesk"
!define OLD_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${OLD_NAME}"
!define ROOT "..\.."

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "WordFunc.nsh"
!include "x64.nsh"

Name "${APPNAME}"
OutFile "${OUTDIR}\CES_Studio_Setup_${VERSION}.exe"
InstallDir "$LOCALAPPDATA\${APPNAME}"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
BrandingText "${APPNAME} ${VERSION} · ${PUBLISHER}"
ShowInstDetails show
ShowUninstDetails show

; ----------------------------------------------------------------- thông tin file Setup.exe (Properties → Details)
VIProductVersion "${VERSION}.0.0"
VIAddVersionKey /LANG=0 "ProductName" "${APPNAME}"
VIAddVersionKey /LANG=0 "CompanyName" "${PUBLISHER}"
VIAddVersionKey /LANG=0 "FileDescription" "Cài đặt ${APPNAME}"
VIAddVersionKey /LANG=0 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=0 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=0 "LegalCopyright" "© ${PUBLISHER}"

; ----------------------------------------------------------------- giao diện
!define MUI_ICON "${ROOT}\autoedit\assets\app.ico"
!define MUI_UNICON "${ROOT}\autoedit\assets\app.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "res\wizard.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "res\wizard.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "res\header.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "res\header.bmp"
!define MUI_ABORTWARNING
!define MUI_ABORTWARNING_TEXT "Huỷ cài đặt ${APPNAME}?"
!define MUI_COMPONENTSPAGE_NODESC

!define MUI_WELCOMEPAGE_TITLE "Chào mừng đến với ${APPNAME} ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Trình cài đặt sẽ cài ${APPNAME}: lọc ảnh, chỉnh màu kiểu Lightroom, ghép thiết kế kiểu Photoshop, xuất ảnh và gửi FTP cho ảnh sự kiện.$\r$\n$\r$\nKhông cần quyền quản trị (Admin) và không cần cài Python.$\r$\n$\r$\nNếu đã có bản cũ, cài đặt, FTP, preset và logo của bạn được giữ nguyên.$\r$\n$\r$\nBấm Tiếp để tiếp tục."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE DirLeave
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "Đã cài xong ${APPNAME}"
!define MUI_FINISHPAGE_TEXT "${APPNAME} đã được cài vào máy.$\r$\n$\r$\nMở app bằng shortcut ngoài Desktop hoặc trong Start Menu. Gỡ cài đặt trong Settings → Apps."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Mở ${APPNAME} ngay"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Xem hướng dẫn sử dụng"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION OpenGuide
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "Vietnamese"

; ----------------------------------------------------------------- tiện ích
; Đóng app đang chạy (hỏi trước). $0 = 1 nếu người dùng huỷ.
!macro CLOSE_APP UN
Function ${UN}CloseApp
  StrCpy $3 "${EXE}"
  Call ${UN}CloseOne
  ${If} $0 == 0
    StrCpy $3 "${OLD_NAME}.exe"
    Call ${UN}CloseOne
  ${EndIf}
FunctionEnd

Function ${UN}CloseOne
  StrCpy $0 0
  nsExec::ExecToStack 'tasklist /FI "IMAGENAME eq $3" /NH'
  Pop $1
  Pop $2
  ClearErrors
  ${${UN}WordFind} "$2" "$3" "E+1{" $4
  IfErrors done
  MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "${APPNAME} đang mở.$\r$\nBấm OK để đóng app và tiếp tục (ảnh và thiết kế đã tự lưu)." /SD IDOK IDOK kill
  StrCpy $0 1
  Goto done
  kill:
    nsExec::Exec 'taskkill /F /IM "$3"'
    Pop $1
    Sleep 1500
  done:
FunctionEnd
!macroend
!insertmacro CLOSE_APP ""
!insertmacro CLOSE_APP "un."

; .md có thể chưa gắn với app nào trên máy: mở bằng Notepad cho chắc
Function OpenGuide
  Exec 'notepad.exe "$INSTDIR\HUONG_DAN.md"'
FunctionEnd

; Thư mục cài luôn có tên riêng (tránh cài thẳng vào Desktop / ổ C rồi lúc gỡ xoá nhầm).
Function DirLeave
  ${GetFileName} "$INSTDIR" $0
  ${If} $0 != "${APPNAME}"
    StrCpy $INSTDIR "$INSTDIR\${APPNAME}"
  ${EndIf}
FunctionEnd

Var OldDir      ; thư mục của bản cũ (AutoPhotoDesk), rỗng nếu không có

Function FindOld
  ReadRegStr $OldDir HKCU "${OLD_KEY}" "InstallLocation"
  ${If} $OldDir == ""
    StrCpy $OldDir "$LOCALAPPDATA\${OLD_NAME}"      ; đã gỡ nhưng giữ lại cài đặt
  ${EndIf}
  ${IfNot} ${FileExists} "$OldDir\config.json"
  ${OrIf} ${FileExists} "$OldDir\.git\*.*"         ; chạy từ thư mục mã nguồn: không đụng tới
    StrCpy $OldDir ""
  ${EndIf}
  ; bản cũ nằm ở ổ khác thì bản mới cũng về đó (trừ khi người dùng đã chỉ định thư mục)
  ${If} $OldDir != ""
  ${AndIf} $INSTDIR == "$LOCALAPPDATA\${APPNAME}"
    ${GetParent} "$OldDir" $0
    StrCpy $INSTDIR "$0\${APPNAME}"
  ${EndIf}
FunctionEnd

; Chuyển bản cũ sang thư mục mới: đổi tên cả thư mục; không đổi được (đang mở trong Explorer...) thì chép dữ liệu.
Function MoveOld
  ${If} $OldDir == ""
  ${OrIf} $OldDir == $INSTDIR
    Return
  ${EndIf}
  ${If} ${FileExists} "$INSTDIR\config.json"        ; đã có bản mới đang dùng: không ghi đè
    Return
  ${EndIf}
  DetailPrint "Chuyển cài đặt, preset, logo từ $OldDir"
  ${GetParent} "$INSTDIR" $0
  CreateDirectory "$0"
  RMDir "$INSTDIR"                                   ; chỉ xoá được khi thư mục rỗng
  ClearErrors
  Rename "$OldDir" "$INSTDIR"
  ${If} ${Errors}
    CreateDirectory "$INSTDIR"
    ClearErrors
    CopyFiles /SILENT "$OldDir\config.json" "$INSTDIR"
    ${If} ${FileExists} "$OldDir\splash_logo.png"
      CopyFiles /SILENT "$OldDir\splash_logo.png" "$INSTDIR"
    ${EndIf}
    ${If} ${FileExists} "$OldDir\presets\*.*"
      CopyFiles /SILENT "$OldDir\presets" "$INSTDIR"
    ${EndIf}
    ${If} ${FileExists} "$OldDir\logo\*.*"
      CopyFiles /SILENT "$OldDir\logo" "$INSTDIR"
    ${EndIf}
    ${If} ${FileExists} "$OldDir\ref\*.*"
      CopyFiles /SILENT "$OldDir\ref" "$INSTDIR"
    ${EndIf}
    ${If} ${Errors}
    ${OrIfNot} ${FileExists} "$INSTDIR\config.json"
      DetailPrint "Chưa chép hết được: giữ nguyên thư mục cũ $OldDir"
      Return
    ${EndIf}
    ; đã chép đủ: dọn chương trình cũ, dữ liệu cũ vẫn để lại
    RMDir /r "$OldDir\_internal"
    Delete "$OldDir\${OLD_NAME}.exe"
    Delete "$OldDir\uninstall.exe"
  ${EndIf}
  DeleteRegKey HKCU "${OLD_KEY}"
  Delete "$DESKTOP\${APPNAME}.lnk"                   ; shortcut đang trỏ tới file .exe tên cũ, tạo lại ở dưới
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
FunctionEnd

Function .onInit
  ; trình cài là 32-bit (NSIS bản Windows không kèm lõi 64-bit), còn app chỉ có bản 64-bit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "${APPNAME} cần Windows 64-bit." /SD IDOK
    Abort
  ${EndIf}
  System::Call 'kernel32::CreateMutex(p 0, i 0, t "CESStudioSetupMutex") p .r1 ?e'
  Pop $0
  ${If} $0 == 183
    MessageBox MB_ICONINFORMATION "Trình cài đặt ${APPNAME} đang chạy rồi."
    Abort
  ${EndIf}
  Call FindOld
FunctionEnd

; ----------------------------------------------------------------- phần cài
Section "${APPNAME} (bắt buộc)" SecApp
  SectionIn RO
  Call CloseApp
  ${If} $0 == 1
    Abort "Đã huỷ: ${APPNAME} đang mở."
  ${EndIf}

  Call MoveOld
  SetOutPath "$INSTDIR"
  ; xoá chương trình bản cũ để không sót file thừa (dữ liệu người dùng giữ nguyên)
  DetailPrint "Xoá chương trình bản cũ (nếu có)..."
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\${OLD_NAME}.exe"
  ; bản cài trước bằng Cai_Dat.bat (dạng mã nguồn)
  RMDir /r "$INSTDIR\.venv"
  RMDir /r "$INSTDIR\autoedit"
  RMDir /r "$INSTDIR\tools"
  Delete "$INSTDIR\run_gui.py"
  Delete "$INSTDIR\Cai_Dat.bat"
  Delete "$INSTDIR\Go_Cai_Dat.bat"

  DetailPrint "Chép chương trình..."
  File "${DIST}\${EXE}"
  File /r "${DIST}\_internal"
  File /nonfatal "${ROOT}\HUONG_DAN.md"

  ; dữ liệu người dùng: chỉ thêm file chưa có, không ghi đè
  SetOverwrite off
  File "${ROOT}\config.json"
  SetOutPath "$INSTDIR\logo"
  File /r "${ROOT}\logo\*.*"
  SetOverwrite on
  CreateDirectory "$INSTDIR\presets"
  SetOutPath "$INSTDIR"
  ; ảnh mẫu màu của bản cũ: app không dùng nữa. Ảnh do người dùng tự thêm vào ref\ thì để yên
  Delete "$INSTDIR\ref\ref_mau.jpg"
  RMDir "$INSTDIR\ref"

  WriteUninstaller "$INSTDIR\uninstall.exe"
  FileOpen $1 "$INSTDIR\install_info.json" w
  FileWrite $1 '{"app": "${APPNAME}", "version": "${VERSION}", "mode": "setup"}'
  FileClose $1

  ; Start Menu luôn có (giống app thương mại); Desktop tuỳ chọn ở phần dưới
  Delete "$SMPROGRAMS\Auto Photo Desk.lnk"   ; shortcut tên cũ nhất
  CreateShortcut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\${EXE}" 0

  ; Settings → Apps
  ${GetSize} "$INSTDIR" "/S=0K" $1 $2 $3
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${EXE}"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" $1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
SectionEnd

Section "Shortcut ngoài Desktop" SecDesktop
  Delete "$DESKTOP\Auto Photo Desk.lnk"
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\${EXE}" 0
SectionEnd

; ----------------------------------------------------------------- phần gỡ
Var KeepData

Function un.onInit
  StrCpy $KeepData 1
FunctionEnd

Section "Uninstall"
  Call un.CloseApp
  ${If} $0 == 1
    Abort "Đã huỷ: ${APPNAME} đang mở."
  ${EndIf}
  MessageBox MB_YESNO|MB_ICONQUESTION "Giữ lại cài đặt (config.json, FTP), preset màu và logo để lần cài sau dùng lại?$\r$\n$\r$\nCó: giữ lại (khuyên dùng)$\r$\nKhông: xoá sạch" /SD IDYES IDYES keep
    StrCpy $KeepData 0
  keep:

  Delete "$DESKTOP\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  Delete "$DESKTOP\Auto Photo Desk.lnk"
  Delete "$SMPROGRAMS\Auto Photo Desk.lnk"
  DeleteRegKey HKCU "${UNINST_KEY}"

  ; chỉ xoá đúng những gì trình cài đã đặt vào (không bao giờ xoá đệ quy cả thư mục cài)
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\HUONG_DAN.md"
  Delete "$INSTDIR\install_info.json"
  Delete "$INSTDIR\uninstall.exe"
  ${If} $KeepData == 0
    Delete "$INSTDIR\config.json"
    Delete "$INSTDIR\dang_nhap.json"
    Delete "$INSTDIR\splash_logo.png"
    RMDir /r "$INSTDIR\presets"
    RMDir /r "$INSTDIR\logo"
    RMDir /r "$INSTDIR\ref"
  ${Else}
    DetailPrint "Giữ lại cài đặt / preset / logo ở $INSTDIR"
  ${EndIf}
  RMDir "$INSTDIR"
SectionEnd
