# Windows starter for the one-command setup. Run setup-windows.cmd (it calls this).
#
# Checks for Python 3.10+, Git, adb and GitHub's gh tool. If any are missing it
# lists them and asks before installing them with winget. Then it runs
# scripts\setup.py, which signs you in to GitHub, gets your robot code repo,
# writes the settings and starts the helper. Safe to run again.

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Yes = $args -contains '--yes'

function Ask([string]$Question) {
    if ($Yes) { return $true }
    $reply = Read-Host "$Question [Y/n]"
    return ($reply -eq '' -or $reply -match '^(y|yes)$')
}

function Update-PathFromSystem {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $links = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'
    $env:Path = "$machine;$user;$links"
}

function Find-Python {
    # The py launcher first: a bare "python" may be the Microsoft Store shortcut.
    $candidates = @(@('py', '-3'), @('python'))
    foreach ($c in $candidates) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $rest = @($c | Select-Object -Skip 1)
        try {
            & $c[0] @rest -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>$null | Out-Null
            if ($LASTEXITCODE -eq 0) { return , $c }
        } catch { }
    }
    return $null
}

function Test-Tool([string]$Name) {
    if ($Name -eq 'python') { return [bool](Find-Python) }
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

$Packages = [ordered]@{
    python = 'Python.Python.3.12'
    git    = 'Git.Git'
    adb    = 'Google.PlatformTools'
    gh     = 'GitHub.cli'
}

Update-PathFromSystem
$missing = @($Packages.Keys | Where-Object { -not (Test-Tool $_) })

if ($missing.Count -gt 0) {
    Write-Host "These tools are missing: $($missing -join ', ')"
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Host 'They install with winget, which this PC does not have. Install "App Installer"'
        Write-Host 'from the Microsoft Store (or the tools themselves, see the README), then run setup again.'
        exit 1
    }
    Write-Host 'Setup will run:'
    foreach ($tool in $missing) { Write-Host "  winget install --id $($Packages[$tool]) --exact" }
    if (-not (Ask 'Install them now? Windows may ask for permission.')) {
        Write-Host 'Nothing installed. Install them yourself (see the README), then run setup again.'
        exit 1
    }
    foreach ($tool in $missing) {
        winget install --id $Packages[$tool] --exact --accept-package-agreements --accept-source-agreements
    }
    Update-PathFromSystem
    $still = @($missing | Where-Object { -not (Test-Tool $_) })
    if ($still.Count -gt 0) {
        Write-Host "Still missing after installing: $($still -join ', '). Close this window and run setup again."
        exit 1
    }
}

$py = Find-Python
$pyRest = @($py | Select-Object -Skip 1)
& $py[0] @pyRest (Join-Path $Root 'scripts\setup.py') @args
exit $LASTEXITCODE
