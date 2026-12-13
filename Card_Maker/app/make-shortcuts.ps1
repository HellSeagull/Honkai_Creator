# Creates the Start menu shortcuts for Card Maker HSR (run again if you move the folder).
# Then: Start menu > All apps > Card Maker HSR > right-click > Pin to Start.
$App = Split-Path -Parent $MyInvocation.MyCommand.Path
$Programs = [Environment]::GetFolderPath('Programs')   # your Start menu, current user only
$shell = New-Object -ComObject WScript.Shell
$wscript = Join-Path $env:WINDIR 'System32\wscript.exe'

$items = @(
  # "Launcher" tells it apart from the "Card Maker HSR" entry Edge adds for the installed app,
  # which opens the window without starting the server.
  @{ Name = 'Card Maker HSR Launcher'; Script = 'launch.vbs'; Desc = 'Starts the Card Maker HSR server and opens the app' },
  @{ Name = 'Card Maker HSR - Stop server'; Script = 'stop.vbs'; Desc = 'Stops the Card Maker HSR background server' }
)
# older name of the launcher shortcut (it clashed with Edge's entry)
$old = Join-Path $Programs 'Card Maker HSR.lnk'
if ((Test-Path $old) -and ($shell.CreateShortcut($old).Arguments -like '*launch.vbs*')) { Remove-Item $old }
foreach ($it in $items) {
  $lnk = $shell.CreateShortcut((Join-Path $Programs "$($it.Name).lnk"))
  $lnk.TargetPath = $wscript
  $lnk.Arguments = "`"$(Join-Path $App $it.Script)`""
  $lnk.WorkingDirectory = Split-Path -Parent $App
  $lnk.IconLocation = "$(Join-Path $App 'card-maker.ico'),0"
  $lnk.Description = $it.Desc
  $lnk.Save()
  Write-Host "Created: $(Join-Path $Programs "$($it.Name).lnk")"
}
