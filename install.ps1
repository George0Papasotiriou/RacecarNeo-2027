<#
.SYNOPSIS
    Installs RACECAR Neo on Windows: WSL 2 and Ubuntu, the RACECAR software inside Ubuntu,
    and a Start-menu shortcut for RacecarSim.

.DESCRIPTION
    Run it once in PowerShell (an administrator is needed only if WSL itself is missing):

        powershell -ExecutionPolicy Bypass -File install.ps1 -Curriculum prereq

    Every step checks first and skips what is already done, so running it again is safe.
    -WhatIf prints every step without changing anything. Nothing is sent anywhere except the
    downloads (GitHub, Ubuntu packages, Python packages).

.PARAMETER Curriculum
    The labs your course uses: oneshot, outreach, prereq or mites (your course's setup page names it).

.PARAMETER Python
    Python version for racecar-venv, for example 3.12. Default: the installer's default.

.PARAMETER Distro
    The WSL distribution to use. Default: an installed Ubuntu (Ubuntu, Ubuntu-24.04, Ubuntu-22.04),
    otherwise Ubuntu-24.04 is installed.

.PARAMETER InstallerUrl
    Where to clone racecar-neo-installer from (inside Ubuntu).

.PARAMETER Ref
    Branch or tag of the installer to check out. Default: the repository's default branch.

.PARAMETER ShortcutDir
    Folder for the RacecarSim shortcut. Default: your Start menu.
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('oneshot', 'outreach', 'prereq', 'mites')]
    [string]$Curriculum,

    [ValidatePattern('^(3\.\d{1,2})?$')]
    [string]$Python = '',

    [string]$Distro = '',

    [string]$InstallerUrl = 'https://github.com/MITRacecarNeo/racecar-neo-installer.git',

    [string]$Ref = '',

    [string]$ShortcutDir = [Environment]::GetFolderPath('Programs')
)

$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'   # wsl.exe prints UTF-8 instead of UTF-16 (newer WSL); NULs are stripped too
$script:Step = 0

function Write-Step([string]$Text) {
    $script:Step++
    Write-Host ''
    Write-Host ("[{0}] {1}" -f $script:Step, $Text) -ForegroundColor Cyan
}

function Stop-Install([string]$Text) {
    Write-Host ''
    Write-Host $Text -ForegroundColor Red
    exit 1
}

# Runs wsl.exe and returns its output as text lines (without the UTF-16 NULs of older WSL).
function Invoke-Wsl {
    $ErrorActionPreference = 'Continue'   # Windows PowerShell turns native stderr into errors
    $out = & wsl.exe @args 2>&1
    $script:WslExit = $LASTEXITCODE
    @($out | ForEach-Object { "$_" -replace "`0", '' } | Where-Object { $_ -ne '' })
}

# Runs a command in the distro with its output shown on screen; stops on failure.
function Invoke-InDistro([string]$What, [string[]]$Command, [switch]$AsRoot) {
    $wslArgs = @('-d', $Distro)
    if ($AsRoot) { $wslArgs += @('-u', 'root') }
    $wslArgs += @('--cd', '~', '--exec') + $Command
    if (-not $PSCmdlet.ShouldProcess("${Distro}: $($Command -join ' ')", $What)) { return }
    & wsl.exe @wslArgs
    if ($LASTEXITCODE -ne 0) { Stop-Install "$What failed (exit code $LASTEXITCODE). Scroll up for the error." }
}

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)

# 1. Windows version and virtualization ----------------------------------------------------------
Write-Step 'Checking Windows and virtualization'
$build = [Environment]::OSVersion.Version.Build
if ($build -lt 19041) {
    Stop-Install "This Windows (build $build) is too old for WSL 2. Install the Windows updates (Windows 10 version 2004 or newer, or Windows 11), then run this script again."
}
$hypervisor, $firmware = & {
    $WhatIfPreference = $false   # loading the CIM module is not a change
    (Get-CimInstance Win32_ComputerSystem).HypervisorPresent
    (Get-CimInstance Win32_Processor | Select-Object -First 1).VirtualizationFirmwareEnabled
}
if ($hypervisor -or $firmware) {
    Write-Host "Windows build $build; virtualization is on."
} else {
    Write-Host 'Virtualization looks switched off. WSL 2 needs it: restart into the BIOS/UEFI settings' -ForegroundColor Yellow
    Write-Host 'and turn on Intel VT-x / AMD-V (SVM), then run this script again if WSL fails below.' -ForegroundColor Yellow
}

# 2. WSL ---------------------------------------------------------------------------------------
Write-Step 'Checking the Windows Subsystem for Linux (WSL)'
$null = Invoke-Wsl --status
if ($script:WslExit -ne 0) {
    $cmd = 'wsl --install --no-distribution'
    if (-not $isAdmin) {
        Stop-Install ("WSL is not installed. Open PowerShell as administrator (right-click Start, then " +
            "'Terminal (Admin)' or 'Windows PowerShell (Admin)') and run:`n`n    $cmd`n`n" +
            "Restart Windows when it finishes, then run this script again (as yourself, not as administrator).")
    }
    if ($PSCmdlet.ShouldProcess('Windows', $cmd)) {
        & wsl.exe --install --no-distribution
        Write-Host ''
        Write-Host 'WSL was installed. Restart Windows now, then run this script again (as yourself, not as administrator).' -ForegroundColor Yellow
        exit 3010
    }
    Write-Host 'WhatIf: stopping here, because the next steps need WSL.'
    exit 0
}
Write-Host 'WSL is installed.'

# 3. Ubuntu ------------------------------------------------------------------------------------
Write-Step 'Checking for an Ubuntu distribution'
$installed = Invoke-Wsl -l -q | ForEach-Object { $_.Trim() }
if (-not $Distro) {
    $Distro = @('Ubuntu', 'Ubuntu-24.04', 'Ubuntu-22.04') | Where-Object { $installed -contains $_ } | Select-Object -First 1
    if (-not $Distro) { $Distro = 'Ubuntu-24.04' }
}
if ($installed -notcontains $Distro) {
    if ($Distro -notlike 'Ubuntu*') { Stop-Install "There is no WSL distribution named '$Distro' (wsl -l -v lists them)." }
    Write-Host "$Distro is not installed. Ubuntu will ask you for a new user name and password:" -ForegroundColor Yellow
    Write-Host 'choose them (they are only for Ubuntu), then type  exit  to come back here.' -ForegroundColor Yellow
    if ($PSCmdlet.ShouldProcess('Windows', "wsl --install -d $Distro")) {
        & wsl.exe --install -d $Distro
        if ($LASTEXITCODE -ne 0) { Stop-Install "Installing $Distro failed (exit code $LASTEXITCODE)." }
    } else {
        Write-Host 'WhatIf: stopping here, because the next steps need the distribution.'
        exit 0
    }
}
$version = Invoke-Wsl -l -v | Where-Object { $_ -match "^\*?\s*$([regex]::Escape($Distro))\s" } |
    ForEach-Object { ($_ -split '\s+')[-1] } | Select-Object -First 1
if ($version -eq '1') {
    Stop-Install ("$Distro runs on WSL 1; RACECAR Neo needs WSL 2. Close Ubuntu and run (your files are kept):`n`n" +
        "    wsl --set-version $Distro 2`n`nthen run this script again.")
}
$user = (Invoke-Wsl -d $Distro --exec id -un | Select-Object -Last 1)
if ($user -eq 'root') {
    Write-Host "$Distro logs in as root. RACECAR Neo will be installed for root; to use your own user, create it" -ForegroundColor Yellow
    Write-Host 'in Ubuntu (sudo adduser <name>) and make it the default user first.' -ForegroundColor Yellow
}
$linuxHome = (Invoke-Wsl -d $Distro --cd '~' --exec pwd | Select-Object -Last 1)
Write-Host "Using $Distro (WSL $version), user '$user', home $linuxHome."

# 4. The installer inside Ubuntu ---------------------------------------------------------------
Write-Step 'Getting racecar-neo-installer inside Ubuntu'
$scripts = "$linuxHome/racecar-neo-installer/racecar-student/scripts"
$null = Invoke-Wsl -d $Distro --exec test -f "$scripts/setup.sh"
if ($script:WslExit -eq 0) {
    Write-Host "Already there: ~/racecar-neo-installer (kept as it is)."
} else {
    Invoke-InDistro 'Install git' -AsRoot @('sh', '-c',
        'command -v git >/dev/null || { apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -y -q git ca-certificates; }')
    $clone = @('git', 'clone')
    if ($Ref) { $clone += @('--branch', $Ref) }
    Invoke-InDistro 'Clone the installer' ($clone + @($InstallerUrl, 'racecar-neo-installer'))
}

# 5. System packages (as root, so setup.sh needs no sudo password) -----------------------------
Write-Step 'Installing the Ubuntu packages RACECAR Neo needs'
Invoke-InDistro 'Install system packages' -AsRoot @('bash', "$scripts/setup.sh", '--system-deps')

# 6. setup.sh ------------------------------------------------------------------------------------
Write-Step 'Running setup.sh in Ubuntu (simulator, library, labs, Python)'
# The Windows profile reaches setup.sh through WSLENV, so paths with spaces need no quoting.
$env:RACECAR_WIN_PROFILE = $env:USERPROFILE
if ($env:WSLENV -notmatch '(^|:)RACECAR_WIN_PROFILE(/|:|$)') {
    $env:WSLENV = (@($env:WSLENV, 'RACECAR_WIN_PROFILE/u') | Where-Object { $_ }) -join ':'
}
$setup = @('bash', "$scripts/setup.sh", '--yes', '--os', 'windows', '--curriculum', $Curriculum)
if ($Python) { $setup += @('--python', $Python) }
Invoke-InDistro 'setup.sh' $setup

# 7. Start-menu shortcut -----------------------------------------------------------------------
Write-Step 'Creating the RacecarSim shortcut'
$simDir = Join-Path $env:USERPROFILE 'RacecarNeo-Simulator'
$exe = $null
if (Test-Path -LiteralPath $simDir -PathType Container) {
    # RacecarNeo-Simulator\RacecarSim_Windows_v<version>\RacecarSim.exe
    $exe = Get-ChildItem -LiteralPath $simDir -Directory -Filter 'RacecarSim_Windows_*' |
        ForEach-Object { Join-Path $_.FullName 'RacecarSim.exe' } |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1 | ForEach-Object { Get-Item -LiteralPath $_ }
}
$lnk = Join-Path $ShortcutDir 'RacecarSim.lnk'
$shell = New-Object -ComObject WScript.Shell
if (-not $exe) {
    Write-Host "RacecarSim.exe is not in $env:USERPROFILE\RacecarNeo-Simulator yet; no shortcut was made." -ForegroundColor Yellow
} elseif ((Test-Path -LiteralPath $lnk) -and $shell.CreateShortcut($lnk).TargetPath -eq $exe.FullName) {
    Write-Host "Shortcut already there: $lnk"
} elseif ($PSCmdlet.ShouldProcess($lnk, "Create a shortcut to $($exe.FullName)")) {
    $null = New-Item -ItemType Directory -Force -Path $ShortcutDir
    $link = $shell.CreateShortcut($lnk)
    $link.TargetPath = $exe.FullName
    $link.WorkingDirectory = $exe.DirectoryName
    $link.Description = 'RACECAR Neo simulator'
    $link.Save()
    Write-Host "Shortcut: $lnk"
}

Write-Host ''
if ($WhatIfPreference) {
    Write-Host 'Dry run (-WhatIf): nothing was changed. Run again without -WhatIf to install.' -ForegroundColor Yellow
    exit 0
}
Write-Host 'RACECAR Neo is installed.' -ForegroundColor Green
Write-Host "Start RacecarSim from the Start menu, then open Ubuntu ($Distro) and run:  racecar cd  and  racecar sim demo.py"
Write-Host 'If something does not work, run  racecar doctor  in Ubuntu and share its output with your instructor.'
