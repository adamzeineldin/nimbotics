# Removes the Nimbotics engine that install.ps1 put on this Windows computer.
# NOT YET SUPPORTED: like install.ps1, this has never run on Windows; it is parsed in tests, nothing more.
#
#   irm <release address>/uninstall.ps1 | iex
#
# It removes the engine, its launcher and its downloaded robot models, and forgets this computer's Library token.
# Your runs, files, log and settings stay. To delete them too, first run  $env:NIMBOTICS_DELETE_DATA = '1'  in the
# same window. Only things the installer or the engine made are removed: other files in the folder are left alone,
# and data is deleted only from a folder an engine has used (it holds the engine's database or log).
# Like install.ps1: functions only, one top-level line, never `exit`, plain ASCII with no byte order mark.

function Get-NbUninstallPins {
    @{
        Port = 17860
        Site = 'https://nimbotics.net'
        Mark = '.nimbotics-engine'
        Data = @('nimbotics.db', 'nimbotics.db-wal', 'nimbotics.db-shm', 'nimbotics.db-journal', 'artifacts', 'uploads',
                 'logs', 'engine.lock', '.env')
    }
}

function Get-NbHome {
    $home_ = $env:NIMBOTICS_HOME
    if (-not $home_) { $home_ = Join-Path $HOME '.nimbotics' }
    if (-not [IO.Path]::IsPathRooted($home_)) { throw "NIMBOTICS_HOME must be a full path (it is $home_)." }
    # Compared as full paths, so a home spelled with \. or a doubled separator cannot pass for a folder of its own.
    $home_ = [IO.Path]::GetFullPath($home_).TrimEnd('\', '/')
    $userHome = [IO.Path]::GetFullPath($HOME).TrimEnd('\', '/')
    if (-not $home_ -or $home_ -eq $userHome -or $home_ -eq [IO.Path]::GetPathRoot($home_).TrimEnd('\', '/')) {
        throw 'NIMBOTICS_HOME must be a folder of its own, not a drive or your home folder itself.'
    }
    return $home_
}

function Test-NbEngineRunning([int]$Port) {
    try {
        $request = [Net.WebRequest]::Create("http://127.0.0.1:$Port/api/health")
        $request.Proxy = $null
        $request.Timeout = 2000
        $response = $request.GetResponse()
        try { $text = (New-Object IO.StreamReader($response.GetResponseStream())).ReadToEnd() }
        finally { $response.Close() }
        return ($text -match '"mode"\s*:\s*"engine"')
    } catch {
        return $false
    }
}

function Remove-NbPath([string]$Path, [string]$What) {
    # Returns $true when something was removed.
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    try { Remove-Item -Recurse -Force -LiteralPath $Path }
    catch { throw "Could not remove $Path ($($_.Exception.Message)). Close any program using it and run this again." }
    Write-Host "Removed $What."
    return $true
}

function Remove-NbEngine($Pins, [string]$Home_) {
    $removed = $false
    $engine = Join-Path $Home_ 'engine'
    if (Test-Path -LiteralPath $engine) {
        if (Test-Path -LiteralPath (Join-Path $engine $Pins.Mark)) {
            $removed = (Remove-NbPath $engine "the engine, its Python and uv ($engine)") -or $removed
        } else {
            Write-Host "Note: $engine was not removed because the installer did not make it."
        }
    }
    $bin = Join-Path $Home_ 'bin'
    $removed = (Remove-NbPath (Join-Path $bin 'nimbotics-engine.cmd') 'the nimbotics-engine command') -or $removed
    if ((Test-Path -LiteralPath $bin) -and -not (Get-ChildItem -Force -LiteralPath $bin)) { Remove-Item -LiteralPath $bin }
    # Model folders are named after the pinned Menagerie commit: 40 hexadecimal characters.
    $models = Join-Path $Home_ 'models'
    if (Test-Path -LiteralPath $models) {
        $pinned = @(Get-ChildItem -LiteralPath $models -Directory | Where-Object { $_.Name -cmatch '^[0-9a-f]{40}$' })
        foreach ($folder in $pinned) {
            $removed = (Remove-NbPath $folder.FullName "the downloaded robot models ($($folder.FullName))") -or $removed
        }
        if (-not (Get-ChildItem -Force -LiteralPath $models)) { Remove-Item -LiteralPath $models }
    }
    return $removed
}

function Uninstall-NimboticsEngine([bool]$DeleteData) {
    $ErrorActionPreference = 'Stop'
    $pins = Get-NbUninstallPins
    $home_ = Get-NbHome
    if (Test-NbEngineRunning $pins.Port) {
        throw 'A Nimbotics engine is running on this computer. Stop it (Ctrl+C in its window), then run this again.'
    }
    $removed = $false
    if (Test-Path -LiteralPath $home_) {
        $removed = (Remove-NbEngine $pins $home_) -or $removed
        $removed = (Remove-NbPath (Join-Path $home_ 'library_token.json') "this computer's Library token") -or $removed
        $removed = (Remove-NbPath (Join-Path $home_ 'library_token.tmp') 'a half-written Library token') -or $removed
        $engineUsed = (Test-Path -LiteralPath (Join-Path $home_ 'nimbotics.db')) -or
            (Test-Path -LiteralPath (Join-Path $home_ 'logs\engine.log'))
        if ($DeleteData -and -not $engineUsed) {
            Write-Host "Note: $home_ holds no engine data (no nimbotics.db or logs\engine.log), so nothing else there was deleted."
        }
        if ($DeleteData -and $engineUsed) {
            foreach ($name in $pins.Data) {
                $path = Join-Path $home_ $name
                $removed = (Remove-NbPath $path $path) -or $removed
            }
            if (-not (Get-ChildItem -Force -LiteralPath $home_)) {
                Remove-Item -LiteralPath $home_
                Write-Host "Removed the empty folder $home_."
            }
        }
    }
    if (-not $removed) { Write-Host "Nothing to remove: no Nimbotics engine was found in $home_." }
    Write-Host 'Your PATH was not changed (the installer never changes it).'
    if (-not $DeleteData -and (Test-Path -LiteralPath $home_)) {
        Write-Host "Your runs, files, log and settings are kept in $home_."
        Write-Host "To delete them too, run  `$env:NIMBOTICS_DELETE_DATA = '1'  and then this command again."
    }
    Write-Host "If this computer was connected to the Library, also disconnect it there: open $($pins.Site)/engine,"
    Write-Host 'sign in, and press Disconnect next to this computer. Deleting the token here does not do that.'
}

try { Uninstall-NimboticsEngine ($env:NIMBOTICS_DELETE_DATA -eq '1') } catch { Write-Host "Nimbotics uninstall stopped: $($_.Exception.Message)" -ForegroundColor Red }
