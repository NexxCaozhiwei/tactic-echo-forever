Option Explicit
' No-console source launcher: pythonw runs the Qt workbench without a cmd window.
Dim fso, shell, root, python, launcher, cmd, args, i
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(WScript.ScriptFullName)
python = fso.BuildPath(root, "build\tek-next-qt-venv\Scripts\pythonw.exe")
launcher = fso.BuildPath(root, "experiments\tef-next-mvp\tek_next\qt_workbench_launcher.py")
If Not fso.FileExists(python) Then
    MsgBox "Qt venv not found: " & python, 16, "TEK Next Qt Workbench"
    WScript.Quit 1
End If
If Not fso.FileExists(launcher) Then
    MsgBox "Launcher not found: " & launcher, 16, "TEK Next Qt Workbench"
    WScript.Quit 1
End If
shell.CurrentDirectory = root
args = ""
For i = 0 To WScript.Arguments.Count - 1
    args = args & " """ & WScript.Arguments(i) & """"
Next
cmd = """" & python & """ """ & launcher & """" & args
shell.Run cmd, 0, False
