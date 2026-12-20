; Installer hooks for overte-mcp (Tauri NSIS).
; "Register in AI tools" page + register/unregister come from the vendored fleet
; include mcp-clients.nsh (copied from mcp-central-docs by native/build.ps1 -
; do not edit it here).
;
; NSIS syntax traps this file fell into before (it did not compile until 0.4.0):
; - ";" starts a comment, so one statement per line; "!macro X ; ... ; !macroend" on one
;   line opens a macro that never closes.
; - Variables and defines need their "$": $0, ${INSTALLMODE}, ${If}. A literal "$" inside a
;   string is written "$$".
!define MCP_REG_NAME "overte-mcp"
!define MCP_REG_EXE "overte-mcp-backend.exe"
!include "${__FILEDIR__}\mcp-clients.nsh"

; Tauri only checks the main binary; the backend child keeps resources\overte-mcp-backend.exe
; locked and the installer hangs on "Installing..." unless both are stopped first.
!macro KillFleetProcesses
  DetailPrint "Stopping overte-mcp MCP processes..."
  !if "${INSTALLMODE}" == "currentUser"
    nsis_tauri_utils::KillProcessCurrentUser "overte-mcp-backend.exe"
    Pop $0
    nsis_tauri_utils::KillProcessCurrentUser "overte_mcp-native.exe"
    Pop $0
  !else
    nsis_tauri_utils::KillProcess "overte-mcp-backend.exe"
    Pop $0
    nsis_tauri_utils::KillProcess "overte_mcp-native.exe"
    Pop $0
  !endif
  Sleep 3000
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro KillFleetProcesses
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro McpClientsUnregister
  !insertmacro KillFleetProcesses
!macroend

!macro NSIS_HOOK_POSTINSTALL
  !insertmacro McpClientsRegister
!macroend
