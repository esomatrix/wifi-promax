; The Windows setup program for Wifi ProMax. Built by windows/build.sh with NSIS 3:
;   makensis -DVERSION=1.3.0 -DARCH=x64 -DPAYLOAD=<folder with the files> -DOUTFILE=<Setup.exe> installer.nsi
;
; It installs for the person who runs it, in their own folder, so Windows does not ask for an
; administrator. It adds a Start menu entry and an entry in "Installed apps" with an uninstaller.

Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"
!include "WinMessages.nsh"

!define APP "Wifi ProMax"
!define EXE "Wifi ProMax.exe"
!define MUTEX "WifiProMax.Running"      ; the same name as in wifi_promax.py
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\WifiProMax"
!define WEBSITE "https://esomatrix.github.io/wifi-promax/"

Name "${APP}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\${APP}"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ManifestDPIAware true
BrandingText "${APP} ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${APP}"
VIAddVersionKey "FileDescription" "${APP} Setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "CompanyName" "Wifi ProMax contributors"
VIAddVersionKey "LegalCopyright" "MIT License"

!define MUI_ICON "WifiProMax.ico"
!define MUI_UNICON "WifiProMax.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TEXT "This puts ${APP} ${VERSION} on this computer, for you only.$\r$\n$\r$\nIt shows live how your Wi-Fi and internet are doing. It needs nothing else installed and does not ask for an administrator.$\r$\n$\r$\nPress Install to continue."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Open ${APP} now"
!define MUI_FINISHPAGE_TEXT "${APP} is installed. You will find it in the Start menu.$\r$\n$\r$\nMinimize its small window to keep it next to the clock. To stop it, close the window."

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; Closes the app if it is open, because Windows will not replace or remove files that are in use.
; $0: the app's mark, $1: half seconds waited, $2: the app's window.
!macro CloseAppFunction un
Function ${un}CloseApp
  StrCpy $1 0
  ${Do}
    System::Call 'kernel32::OpenMutexW(i 0x00100000, i 0, w "${MUTEX}") p .r0'
    ${If} $0 == 0
      ${ExitDo}
    ${EndIf}
    System::Call 'kernel32::CloseHandle(p r0)'
    ${If} $1 == 0
      FindWindow $2 "TkTopLevel" "${APP}"
      ${If} $2 == 0
        FindWindow $2 "#32770" "${APP}"
      ${EndIf}
      ${If} $2 != 0
        SendMessage $2 ${WM_CLOSE} 0 0 /TIMEOUT=3000
      ${EndIf}
    ${EndIf}
    ${If} $1 >= 20
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "${APP} is still open.$\r$\n$\r$\nClose its window, then press Retry." /SD IDCANCEL IDRETRY +2
      Abort "${APP} is still open."
      StrCpy $1 0
    ${EndIf}
    IntOp $1 $1 + 1
    Sleep 500
  ${Loop}
FunctionEnd
!macroend
!insertmacro CloseAppFunction ""
!insertmacro CloseAppFunction "un."

; Only the files this setup program put there, so nothing else in the folder is ever touched.
!macro RemoveAppFiles
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\DLLs"
  RMDir /r "$INSTDIR\Lib"
  RMDir /r "$INSTDIR\tcl"
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\python3.dll"
  Delete "$INSTDIR\python312.dll"
  Delete "$INSTDIR\vcruntime140.dll"
  Delete "$INSTDIR\vcruntime140_1.dll"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\PYTHON-LICENSE.txt"
!macroend

Function .onInit
  !if "${ARCH}" == "arm64"
    ${IfNot} ${IsNativeARM64}
      MessageBox MB_OK|MB_ICONSTOP "This setup program is for Windows on ARM computers.$\r$\n$\r$\nGet the other one, for ordinary (x64) computers." /SD IDOK
      Abort
    ${EndIf}
  !else
    ${IfNot} ${IsNativeAMD64}
    ${AndIfNot} ${IsNativeARM64}
      MessageBox MB_OK|MB_ICONSTOP "${APP} needs 64-bit Windows 10 or 11." /SD IDOK
      Abort
    ${EndIf}
  !endif
FunctionEnd

Section "Install"
  Call CloseApp
  !insertmacro RemoveAppFiles               ; an older version, if there is one
  SetOutPath "$INSTDIR"
  File /r "${PAYLOAD}\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\${EXE}"

  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "Wifi ProMax contributors"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\${EXE}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "URLInfoAbout" "${WEBSITE}"
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "EstimatedSize" "$0"
SectionEnd

Section "Uninstall"
  Call un.CloseApp
  !insertmacro RemoveAppFiles
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"                          ; only if nothing else is left in it
  Delete "$SMPROGRAMS\${APP}.lnk"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  ; What the dashboard remembers (device names, history) stays unless the person says to remove it.
  MessageBox MB_YESNO|MB_ICONQUESTION "Also remove what ${APP} remembers on this computer: the names you gave your devices and your Wi-Fi history?" /SD IDNO IDNO +2
  RMDir /r "$LOCALAPPDATA\WifiTuner"
SectionEnd
