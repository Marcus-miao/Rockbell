Attribute VB_Name = "Launch_Rockbell"
' ============================================================================
' Rockbell — One-Click SolidWorks Toolbar Macro (Compatible with SW 2018-2026+)
' ============================================================================
' Purpose:
'   Checks if the local Rockbell workbench server (http://127.0.0.1:8788/) is
'   already running; if so, opens it immediately in the default browser.
'   Otherwise, launches `start_rockbell.bat` from ROCKBELL_DIR automatically!
'
' Setup:
'   1. Update ROCKBELL_DIR below if you placed Rockbell in a custom folder.
'   2. In SolidWorks: Tools -> Macro -> New (save as Launch_Rockbell.swp),
'      or import this .bas module in the VBA Editor (Alt+F11) and save.
'   3. Bind to a CommandManager toolbar button via Tools -> Customize -> Commands -> Macro.
' ============================================================================
Option Explicit

Private Const ROCKBELL_URL As String = "http://127.0.0.1:8788/"
Private Const ROCKBELL_DIR As String = "D:\Rockbell"

Sub main()
    Dim sh As Object
    Set sh = CreateObject("WScript.Shell")

    If IsServerAlive(ROCKBELL_URL & "api/ping") Then
        sh.Run ROCKBELL_URL, 1, False
    Else
        Dim batPath As String
        batPath = ROCKBELL_DIR & "\start_rockbell.bat"
        If Dir(batPath) <> "" Then
            sh.Run """" & batPath & """", 1, False
        Else
            MsgBox "未在 " & batPath & " 找到 start_rockbell.bat。" & vbCrLf & _
                   "请先手动双击项目目录下的 start_rockbell.bat，或修改宏顶部 ROCKBELL_DIR 路径。", _
                   vbInformation, "Rockbell 启动提示"
            sh.Run ROCKBELL_URL, 1, False
        End If
    End If
End Sub

Private Function IsServerAlive(ByVal url As String) As Boolean
    On Error GoTo ErrHandler
    Dim http As Object
    Set http = CreateObject("MSXML2.XMLHTTP")
    http.Open "GET", url, False
    http.send
    If http.Status = 200 Then
        IsServerAlive = True
        Exit Function
    End If
ErrHandler:
    IsServerAlive = False
End Function
