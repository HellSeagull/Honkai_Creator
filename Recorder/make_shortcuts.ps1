# Creates "Honkai Recorder" shortcuts (project folder, Desktop, Start menu) that launch the app
# silently with the custom icon. Run again if you move the folder.
$root    = $PSScriptRoot
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
$icon    = Join-Path $root "assets\icon.ico"
$targets = @(
    (Join-Path $root "Honkai Recorder.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "Honkai Recorder.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "Honkai Recorder.lnk")
)
$shell = New-Object -ComObject WScript.Shell
foreach ($path in $targets) {
    $lnk = $shell.CreateShortcut($path)
    $lnk.TargetPath       = $pythonw
    $lnk.Arguments        = "`"$(Join-Path $root 'app.py')`""
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation     = "$icon,0"
    $lnk.Description      = "Honkai Recorder - instant replay and game recording"
    $lnk.Save()
    Write-Output "Created $path"
}
