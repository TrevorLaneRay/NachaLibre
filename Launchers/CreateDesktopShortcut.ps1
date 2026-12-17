param(
	[Parameter(Mandatory = $true)]
	[string]$LauncherPath
)

$ErrorActionPreference = 'Stop'

try {
	$projectRoot = Split-Path -Parent $PSScriptRoot
	$iconDirectory = Join-Path $projectRoot 'ScriptIcons'
	$desktop = [Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
	if ([string]::IsNullOrWhiteSpace($desktop) -or -not (Test-Path -LiteralPath $desktop)) {
		throw 'The Windows Desktop folder could not be found.'
	}

	# Prefer the Windows app-theme setting, falling back to the system-theme setting.
	$themeSettings = Get-ItemProperty `
		-LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' `
		-ErrorAction SilentlyContinue
	$lightSetting = $themeSettings.AppsUseLightTheme
	if ($null -eq $lightSetting) {
		$lightSetting = $themeSettings.SystemUsesLightTheme
	}
	$isDarkTheme = $lightSetting -eq 0
	$iconName = if ($isDarkTheme) { 'ScriptIconWhite.ico' } else { 'ScriptIconBlack.ico' }
	$iconPath = Join-Path $iconDirectory $iconName
	if (-not (Test-Path -LiteralPath $iconPath)) {
		throw "Icon file not found: $iconPath"
	}

	# Reuse this launcher's shortcut if present; never overwrite another app's link.
	$shell = New-Object -ComObject WScript.Shell
	$shortcutPath = Join-Path $desktop 'NachaLibre.lnk'
	$suffix = 2
	while (Test-Path -LiteralPath $shortcutPath) {
		$existingShortcut = $shell.CreateShortcut($shortcutPath)
		if ($existingShortcut.TargetPath -ieq $LauncherPath) {
			break
		}
		$shortcutPath = Join-Path $desktop "NachaLibre ($suffix).lnk"
		$suffix++
	}

	$shortcut = $shell.CreateShortcut($shortcutPath)
	$shortcut.TargetPath = $LauncherPath
	$shortcut.WorkingDirectory = $projectRoot
	$shortcut.IconLocation = "$iconPath,0"
	$shortcut.Description = 'Launch NachaLibre'
	$shortcut.Save()

	$themeName = if ($isDarkTheme) { 'dark' } else { 'light' }
	Write-Output "Created desktop shortcut at $shortcutPath using the $themeName theme icon."
} catch {
	Write-Error "Could not create the NachaLibre desktop shortcut: $_"
	exit 1
}
