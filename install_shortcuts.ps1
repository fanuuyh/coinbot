$root = $PSScriptRoot
$menu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$desktop = [Environment]::GetFolderPath("Desktop")
$ws = New-Object -ComObject WScript.Shell

$nameStart = -join ([char]0x91D1, [char]0x5E01, [char]0x4EFB, [char]0x52A1, [char]0x5DE5, [char]0x4F5C, [char]0x53F0)
$nameStop = (-join ([char]0x505C, [char]0x6B62)) + $nameStart

function Make-Shortcut($path, $bat, $desc) {
    $sc = $ws.CreateShortcut($path)
    $sc.TargetPath = $env:ComSpec
    $sc.Arguments = '/c "' + (Join-Path $root $bat) + '"'
    $sc.WorkingDirectory = $root
    $sc.IconLocation = (Join-Path $root "assets\coin.ico") + ",0"
    $sc.Description = $desc
    $sc.WindowStyle = 1
    $sc.Save()
    Write-Output $path
}

Make-Shortcut (Join-Path $menu ($nameStart + ".lnk")) "start.bat" "Start coin task workbench"
Make-Shortcut (Join-Path $menu ($nameStop + ".lnk")) "stop.bat" "Stop coin task workbench"
Make-Shortcut (Join-Path $desktop ($nameStart + ".lnk")) "start.bat" "Start coin task workbench"
