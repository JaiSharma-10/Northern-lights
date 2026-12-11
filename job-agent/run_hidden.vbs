' Starts run_scheduled.cmd with no console window, so nothing on screen can be closed by accident.
' If the agent reports that Google sign-in expired (exit code 2), shows a popup that closes itself
' after 10 minutes. Any other failure is only recorded in scheduled.log.
Set sh = CreateObject("WScript.Shell")
folder = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = folder
code = sh.Run("cmd /c """ & folder & "\run_scheduled.cmd""", 0, True)
If code = 2 Then
    sh.Popup "Your job digest is paused: Google sign-in expired." & vbCrLf & vbCrLf & _
             "Open PowerShell in the job-agent folder and run:" & vbCrLf & _
             "  python agent.py dump" & vbCrLf & _
             "then approve the sign-in page in your browser." & vbCrLf & vbCrLf & _
             "(See README, 'Google sign-in expired'.)", 600, "Job agent needs you", 48
End If
WScript.Quit code
