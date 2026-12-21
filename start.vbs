Option Explicit

Dim shell
Dim scriptPath
Dim command
Dim exitCode
Dim errorFile
Dim fileSystem
Dim errorReader
Dim errorDetails

Set shell = CreateObject("WScript.Shell")
Set fileSystem = CreateObject("Scripting.FileSystemObject")
scriptPath = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\")) & "start.ps1"
command = "powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & scriptPath & """"
exitCode = shell.Run(command, 0, True)

If exitCode <> 0 Then
    errorFile = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\")) & ".runtime\startup-error.txt"
    errorDetails = "Briefly could not start. Check the repository files and try again."
    If fileSystem.FileExists(errorFile) Then
        Set errorReader = fileSystem.OpenTextFile(errorFile, 1)
        errorDetails = errorReader.ReadAll
        errorReader.Close
    End If
    shell.Popup errorDetails, 0, "Briefly startup error", 16
End If
