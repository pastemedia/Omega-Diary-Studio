Unicode True
!include "x64.nsh"
!include "MUI2.nsh"
Name "Omega Design Studio"
OutFile "../shared/downloads/Omega-Design-Studio-1.3.1-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\OmegaDesignStudio"
RequestExecutionLevel user
SetCompressor zlib
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION Launch
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK "Windows x64 is required."
    Abort
  ${EndIf}
FunctionEnd
Section
  SetOutPath "$INSTDIR\runtime"
  File /r "${RUNTIME}\*"
  File "proofing.py" "design_tools.py" "calendar_tools.py" "publishing.py" "pressroom.py" "inks.py" "launch.py" "main.py" "studio_tools.py" "production.py" "festivals.json" "setup_dialog.py" "render.py" "model.py" "labels.json" "README.txt" "NOTICE.txt" "Omega.ico"
  File "validate-windows.cmd" "tests.py" "pro_tests.py" "studio_tests.py" "upgrade_tests.py"
  File /r "fonts" "licenses"
  CreateShortCut "$DESKTOP\Omega Design Studio.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\runtime\launch.py"' "$INSTDIR\runtime\Omega.ico"
  CreateShortCut "$SMPROGRAMS\Omega Design Studio.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\runtime\launch.py"' "$INSTDIR\runtime\Omega.ico"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\OmegaDesignStudio" "DisplayName" "Omega Design Studio"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\OmegaDesignStudio" "DisplayIcon" "$INSTDIR\runtime\Omega.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\OmegaDesignStudio" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  Delete "$DESKTOP\Omega Design Studio.lnk"
  Delete "$SMPROGRAMS\Omega Design Studio.lnk"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\OmegaDesignStudio"
  RMDir /r "$INSTDIR\runtime"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
Function Launch
  Exec '"$INSTDIR\runtime\pythonw.exe" "$INSTDIR\runtime\launch.py"'
FunctionEnd
