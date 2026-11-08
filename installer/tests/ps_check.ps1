# Checks the rendered PowerShell scripts in PowerShell 7 on Linux (installer audit test T11):
#   docker run --rm -v <release folder>:/w:ro -v <this folder>:/t:ro mcr.microsoft.com/powershell:lts-debian-12 \
#       pwsh -NoProfile -NonInteractive -File /t/ps_check.ps1 [-SkipTruncation]
# This proves parsing and the platform-neutral helpers only. It says nothing about Windows PowerShell 5.1, Windows
# paths, Defender, the VC++ runtime or whether the engine installs and runs on Windows: none of that has been run.
param([switch]$SkipTruncation)

$ErrorActionPreference = 'Stop'
$script:failed = 0
function Assert-That([bool]$Ok, [string]$What) {
    if ($Ok) { Write-Host "PASS $What" } else { Write-Host "FAIL $What"; $script:failed++ }
}

Write-Host "PowerShell $($PSVersionTable.PSVersion) on $($PSVersionTable.OS)"
$scripts = @{ 'install.ps1' = 'Install-NimboticsEngine'; 'uninstall.ps1' = 'Uninstall-NimboticsEngine' }

# 1. Parse, ASCII, no byte order mark.
foreach ($name in $scripts.Keys) {
    $path = "/w/$name"
    $tokens = $null; $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$tokens, [ref]$errors)
    Assert-That ($errors.Count -eq 0) "$name parses with no errors ($($errors.Count))"
    $bytes = [IO.File]::ReadAllBytes($path)
    Assert-That (@($bytes | Where-Object { $_ -gt 127 }).Count -eq 0) "$name is plain ASCII"
}

# 2. The only top-level statement is the last one.
foreach ($name in $scripts.Keys) {
    $ast = [System.Management.Automation.Language.Parser]::ParseFile("/w/$name", [ref]$null, [ref]$null)
    $top = @($ast.EndBlock.Statements | Where-Object { $_ -isnot [System.Management.Automation.Language.FunctionDefinitionAst] })
    Assert-That ($top.Count -eq 1 -and $top[0] -is [System.Management.Automation.Language.TryStatementAst]) "$name has one top-level statement, a try"
}

# 3. Helpers, loaded without running the last line.
$text = Get-Content -Raw /w/install.ps1
$ast = [System.Management.Automation.Language.Parser]::ParseInput($text, [ref]$null, [ref]$null)
$functions = $ast.EndBlock.Statements | Where-Object { $_ -is [System.Management.Automation.Language.FunctionDefinitionAst] }
Invoke-Expression (($functions | ForEach-Object { $_.Extent.Text }) -join "`n")

$echoed = Invoke-NbNative '/bin/echo' pip install --no-config --python '/a b/python' --require-hashes --no-build -r 'x y.lock' 6>&1 | Out-String
Assert-That ($echoed.Trim() -eq 'pip install --no-config --python /a b/python --require-hashes --no-build -r x y.lock') "Invoke-NbNative passes uv's arguments through ($($echoed.Trim()))"
$echoed = Invoke-NbNative '/bin/echo' -I -m app.engine_cli --check 6>&1 | Out-String
Assert-That ($echoed.Trim() -eq '-I -m app.engine_cli --check') "Invoke-NbNative passes -I -m through ($($echoed.Trim()))"
$threw = $false
try { Invoke-NbNative '/bin/false' } catch { $threw = $_.Exception.Message -match 'exit code 1' }
Assert-That $threw 'Invoke-NbNative turns a non-zero exit into an error'

$env:UV_INDEX_URL = 'http://evil'; $env:PYTHONPATH = '/evil'; $env:KEEP_ME = 'yes'
$saved = Use-NbEnvironment @{ UV_CACHE_DIR = '/c'; NIMBOTICS_HOME = '/h' }
Assert-That (-not $env:UV_INDEX_URL -and -not $env:PYTHONPATH -and $env:UV_CACHE_DIR -eq '/c' -and $env:KEEP_ME -eq 'yes') 'Use-NbEnvironment clears uv and Python settings and sets the install values'
Restore-NbEnvironment $saved
Assert-That ($env:UV_INDEX_URL -eq 'http://evil' -and $env:PYTHONPATH -eq '/evil' -and -not $env:UV_CACHE_DIR -and -not $env:NIMBOTICS_HOME) 'Restore-NbEnvironment puts the window back as it was'
Remove-Item Env:UV_INDEX_URL, Env:PYTHONPATH, Env:KEEP_ME

$pins = Get-NbPins
foreach ($bad in @('relative/home', $HOME, '/', "$HOME/.", "$HOME//", '//', '/.')) {
    $env:NIMBOTICS_HOME = $bad
    $threw = $false
    try { $null = Get-NbPaths $pins } catch { $threw = $true }
    Assert-That $threw "Get-NbPaths refuses NIMBOTICS_HOME='$bad'"
}
Remove-Item Env:NIMBOTICS_HOME

$scratch = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString('N'))
$paths = @{ Root = (Join-Path $scratch 'engine') }
$null = New-Item -ItemType Directory -Force -Path (Join-Path $scratch 'engine/src')
Set-Content -LiteralPath (Join-Path $scratch 'engine/src/main.c') -Value 'mine'
$threw = $false
try { Enter-NbRoot $pins $paths } catch { $threw = $_.Exception.Message -match 'not made by this installer' }
Assert-That ($threw -and -not (Test-Path (Join-Path $scratch "engine/$($pins.Mark)"))) 'Enter-NbRoot refuses an engine folder it did not make, and does not mark it'
Remove-Item -Recurse -Force (Join-Path $scratch 'engine/src')
Enter-NbRoot $pins $paths
Assert-That (Test-Path (Join-Path $scratch "engine/$($pins.Mark)")) 'Enter-NbRoot takes over an empty engine folder and marks it'
Enter-NbRoot $pins $paths
Assert-That (Test-Path (Join-Path $scratch "engine/$($pins.Mark)")) 'Enter-NbRoot accepts its own marked folder again'
$venv = @{ Venv = (Join-Path $scratch 'engine/versions/0.1.0') }
Assert-That (-not (Test-NbVenvStarts $venv)) 'Test-NbVenvStarts says no for a version folder with no Python'
Remove-Item -Recurse -Force $scratch

$scratch = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString('N'))
$paths = @{ Bin = (Join-Path $scratch 'bin'); Root = (Join-Path $scratch 'engine') }
$launcher = Write-NbLauncher $pins $paths
$content = [IO.File]::ReadAllText($launcher)
Assert-That ($content -match "versions\\$([regex]::Escape($pins.Version))\\Scripts\\python.exe`" -I -m app.engine_cli %\*`r`n") 'the launcher runs isolated Python from the version folder'
Assert-That ($content.Contains('%~dp0') -and -not $content.Contains($scratch)) 'the launcher finds its folders from its own place, so it stays ASCII'
Assert-That (-not (Test-Path "$launcher.new")) 'the launcher was renamed into place'
Remove-Item -Recurse -Force $scratch

$scratch = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString('N'))
$root = Join-Path $scratch 'engine'
foreach ($rel in @('versions/0.0.9/x', "versions/$($pins.Version)/x", 'uv/0.0.1/uv.exe', "uv/$($pins.UvVersion)/uv.exe",
                   'cache/w', 'tmp-0123abcd/uv.zip', 'tmp-current/lock')) {
    $p = Join-Path $root $rel
    $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $p)
    Set-Content -LiteralPath $p -Value 'x'
}
$paths = @{ Root = $root; Venv = (Join-Path $root "versions/$($pins.Version)"); Uv = (Join-Path $root "uv/$($pins.UvVersion)/uv.exe") }
Remove-NbOldCopies $paths (Join-Path $root 'tmp-current')
$left = @(Get-ChildItem -Recurse -Force -File $root | ForEach-Object { $_.FullName.Substring($root.Length + 1) } | Sort-Object)
$want = @("tmp-current/lock", "uv/$($pins.UvVersion)/uv.exe", "versions/$($pins.Version)/x") | Sort-Object
Assert-That (($left -join ',') -eq ($want -join ',')) "Remove-NbOldCopies keeps only this version, this uv and the running install's temp folder ($($left -join ','))"
Remove-Item -Recurse -Force $scratch

Assert-That (-not (Test-NbEngineRunning 9)) 'no engine is reported where nothing answers'

$out = try { Invoke-Expression $text 6>&1 | Out-String } catch { "uncaught: $($_.Exception.Message)" }
Assert-That ($out -match 'install stopped: This installer is for Windows') "the whole install.ps1 stops politely off Windows ($($out.Trim()))"

# 4. uninstall.ps1 on a fake home (platform-neutral parts only).
$fake = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString('N'))
$commit = 'f3b6013629c7b94f8ee93fd977b161fa8350f9bc'
foreach ($rel in @('engine/.nimbotics-engine', 'engine/versions/0.1.0/x', 'bin/nimbotics-engine.cmd', "models/$commit/arm/scene.xml",
                   'models/my-arm/x', 'library_token.json', 'nimbotics.db', 'artifacts/runs/r1/video.mp4', 'logs/engine.log', '.env', 'notes.txt')) {
    $p = Join-Path $fake $rel
    $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $p)
    Set-Content -LiteralPath $p -Value 'x'
}
$env:NIMBOTICS_HOME = $fake
$out = Invoke-Expression (Get-Content -Raw /w/uninstall.ps1) 6>&1 | Out-String
$left = @(Get-ChildItem -Recurse -Force -File $fake | ForEach-Object { $_.FullName.Substring($fake.Length + 1) } | Sort-Object)
Assert-That (($left -join ',') -eq '.env,artifacts/runs/r1/video.mp4,logs/engine.log,models/my-arm/x,nimbotics.db,notes.txt') "uninstall.ps1 keeps runs and unknown files, removes the engine, launcher, pinned models and token ($($left -join ','))"
Assert-That ($out -match 'Disconnect') 'uninstall.ps1 says how to disconnect on the Library'
$env:NIMBOTICS_DELETE_DATA = '1'
$null = Invoke-Expression (Get-Content -Raw /w/uninstall.ps1) 6>&1
$left = @(Get-ChildItem -Recurse -Force -File $fake | ForEach-Object { $_.FullName.Substring($fake.Length + 1) } | Sort-Object)
Assert-That (($left -join ',') -eq 'models/my-arm/x,notes.txt') "uninstall.ps1 with NIMBOTICS_DELETE_DATA=1 removes data too, never unknown files ($($left -join ','))"
Remove-Item Env:NIMBOTICS_HOME, Env:NIMBOTICS_DELETE_DATA
Remove-Item -Recurse -Force $fake

$mine = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString('N'))
foreach ($rel in @('.env', 'logs/app.log', 'artifacts/thesis.pdf')) {
    $p = Join-Path $mine $rel
    $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $p)
    Set-Content -LiteralPath $p -Value 'x'
}
$env:NIMBOTICS_HOME = $mine; $env:NIMBOTICS_DELETE_DATA = '1'
$out = Invoke-Expression (Get-Content -Raw /w/uninstall.ps1) 6>&1 | Out-String
$left = @(Get-ChildItem -Recurse -Force -File $mine | ForEach-Object { $_.FullName.Substring($mine.Length + 1) } | Sort-Object)
Assert-That (($left -join ',') -eq '.env,artifacts/thesis.pdf,logs/app.log' -and $out -match 'no engine data') "uninstall.ps1 deletes no data from a folder no engine used ($($left -join ','))"
Remove-Item Env:NIMBOTICS_HOME, Env:NIMBOTICS_DELETE_DATA
Remove-Item -Recurse -Force $mine

# 5. Every cut-short copy must run nothing. A breakpoint counts calls of the main function, and stubs count the
#    commands with side effects, in case a statement outside it ever ran.
if (-not $SkipTruncation) {
    foreach ($name in $scripts.Keys) {
        $main = $scripts[$name]
        $full = Get-Content -Raw "/w/$name"
        $global:hits = 0
        $bp = Set-PSBreakpoint -Command $main -Action { $global:hits++ }
        foreach ($stub in @('New-Item', 'Remove-Item', 'Move-Item', 'Invoke-WebRequest', 'Expand-Archive', 'Set-Content', 'Set-Location')) {
            Set-Item -Path "function:global:$stub" -Value { $global:hits++ }
        }
        $bad = 0; $first = -1
        for ($i = 1; $i -lt $full.TrimEnd().Length; $i++) {
            $global:hits = 0
            try { $null = Invoke-Expression $full.Substring(0, $i) 2>$null 6>$null } catch { }
            if ($global:hits -gt 0) { $bad++; if ($first -lt 0) { $first = $i } }
        }
        $global:hits = 0
        try { $null = Invoke-Expression $full 2>$null 6>$null } catch { }
        $control = $global:hits
        foreach ($stub in @('New-Item', 'Remove-Item', 'Move-Item', 'Invoke-WebRequest', 'Expand-Archive', 'Set-Content', 'Set-Location')) {
            Remove-Item -Path "function:global:$stub"
        }
        Remove-PSBreakpoint $bp
        Assert-That ($control -gt 0) "$name control: the whole script is seen running ($control calls)"
        Assert-That ($bad -eq 0) "$name : $($full.TrimEnd().Length - 1) cut-short copies, $bad ran something (first at $first)"
    }
}

Write-Host "$script:failed failed"
if ($script:failed -gt 0) { exit 1 }
