Unicode true
!include MUI2.nsh
!define APP "Phone Display Calibrator"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PhoneDisplayCalibrator"
Name "${APP}"
OutFile "..\dist\PhoneDisplayCalibrator-${VERSION}-windows-setup.exe"
InstallDir "$LOCALAPPDATA\Programs\PhoneDisplayCalibrator"
RequestExecutionLevel user
SetCompressor /SOLID lzma
!define MUI_ICON icon.ico
!define MUI_UNICON icon.ico
!define MUI_FINISHPAGE_RUN "$INSTDIR\PhoneDisplayCalibrator.exe"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE English
!insertmacro MUI_LANGUAGE Italian
LangString KEEP ${LANG_ENGLISH} "Remove the display corrections too? If you keep them, HDR corrections stay active; the others last until the next restart."
LangString KEEP ${LANG_ITALIAN} "Tolgo anche le correzioni degli schermi? Se le tieni, quelle in HDR restano attive; le altre durano fino al prossimo riavvio."
Section
  SetOutPath $INSTDIR
  RMDir /r "$INSTDIR\_internal"
  File /r "..\dist\PhoneDisplayCalibrator\*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\PhoneDisplayCalibrator.exe"
  WriteRegStr HKCU "${KEY}" DisplayName "${APP}"
  WriteRegStr HKCU "${KEY}" DisplayVersion "${VERSION}"
  WriteRegStr HKCU "${KEY}" DisplayIcon "$INSTDIR\PhoneDisplayCalibrator.exe"
  WriteRegStr HKCU "${KEY}" UninstallString '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${KEY}" QuietUninstallString '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${KEY}" NoModify 1
  WriteRegDWORD HKCU "${KEY}" NoRepair 1
SectionEnd
Section Uninstall
  MessageBox MB_YESNO|MB_ICONQUESTION "$(KEEP)" /SD IDNO IDNO keep
  ExecWait '"$INSTDIR\PhoneDisplayCalibrator.exe" --remove-all'
  keep:
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "PhoneDisplayCalibrator"
  DeleteRegKey HKCU "${KEY}"
  Delete "$SMPROGRAMS\${APP}.lnk"
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\PhoneDisplayCalibrator.exe"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
