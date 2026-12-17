# The batch launcher passes its own full path so the shortcut opens that launcher.
param(
	[Parameter(Mandatory = $true)]
	[string]$LauncherPath
)

# Treat command failures as errors so the catch block can report shortcut setup problems.
$ErrorActionPreference = 'Stop'

try {
	# This helper lives in Launchers/, so its parent directory is the project root.
	$projectRoot = Split-Path -Parent $PSScriptRoot
	$iconDirectory = Join-Path $projectRoot 'ScriptIcons'

	# Ask Windows for the user's Desktop folder; it may be redirected, for example to OneDrive.
	$desktop = [Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
	if ([string]::IsNullOrWhiteSpace($desktop) -or -not (Test-Path -LiteralPath $desktop)) {
		throw 'The Windows Desktop folder could not be found.'
	}

	# Read the current user's Windows personalization settings from the registry.
	$themeSettings = Get-ItemProperty `
		-LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' `
		-ErrorAction SilentlyContinue

	# Prefer the app theme, then the overall system theme; use light if neither is configured.
	$lightSetting = $themeSettings.AppsUseLightTheme
	if ($null -eq $lightSetting) {
		$lightSetting = $themeSettings.SystemUsesLightTheme
	}

	# Windows stores 0 for dark mode and 1 for light mode; select a contrasting icon.
	$isDarkTheme = $lightSetting -eq 0
	$iconName = if ($isDarkTheme) { 'ScriptIconWhite.ico' } else { 'ScriptIconBlack.ico' }
	$iconPath = Join-Path $iconDirectory $iconName
	if (-not (Test-Path -LiteralPath $iconPath)) {
		throw "Icon file not found: $iconPath"
	}

	# Use the standard shortcut name unless it belongs to another target; never overwrite
	# another app's link, and reuse this launcher's existing link if it is already present.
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

	# Set the project as the working directory because NachaLibre uses project-relative paths.
	# The ",0" suffix selects the first icon stored in the chosen ICO file.
	$shortcut = $shell.CreateShortcut($shortcutPath)
	$shortcut.TargetPath = $LauncherPath
	$shortcut.WorkingDirectory = $projectRoot
	$shortcut.IconLocation = "$iconPath,0"
	$shortcut.Description = 'Launch NachaLibre'
	$shortcut.Save()

	# Confirm the exact shortcut path and theme icon chosen for the user.
	$themeName = if ($isDarkTheme) { 'dark' } else { 'light' }
	Write-Output "Created desktop shortcut at $shortcutPath using the $themeName theme icon."
} catch {
	# Report the failure and return a nonzero status so the batch launcher can retry next time.
	Write-Error "Could not create the NachaLibre desktop shortcut: $_"
	exit 1
}
