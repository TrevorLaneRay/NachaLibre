# Changelog

## v1.1.0 (The GUI Upgrade)

### Added or Changed

- Added a built-in Tkinter GUI (`nachalibre/gui.py`), launched by default when running `python -m nachalibre` or double-clicking the launchers without CLI conversion flags (also available via `--gui` or `nachalibre-gui`).
- Added GUI controls for modifying all settings loaded from `ScriptFiles/*.ini` without editing the `.ini` file manually:
  - Active `.ini` file bar with **Load .ini...**, **Save As...** (e.g., to save a custom `CustomSettingsFile.ini`), and **Reload** buttons.
  - File/folder browse buttons and **Auto Name** helper for setting the source CSV filepath and output `.ach` filepath.
  - Text fields for Max Payroll Amount, Bank Name, Company Name, Statement Company Name, Routing Number, Account Number, Tax EIN, and File ID Modifier (`A`–`Z` / `0`–`9`).
  - `YYYY-MM-DD` date fields with live day-of-week/offset previews and interactive **Calendar...** popup pickers for Pay Period Start, Pay Period End, Payday, and Transaction Settlement Date.
  - **Dry Run** checkbox, **Finalize Settings** button (validates and persists changes back to `.ini` with a settings summary), and **Run CSV to ACH Conversion** button (displays a pre-write confirmation summary of chosen settings and payroll totals before generating the `.ach` file).
  - Hover tooltips on all fields, labels, checkboxes, and buttons for quick in-app guidance.
  - Added a **Light Mode / Dark Mode** toggle in the GUI (persisted as `GUITheme` under `[ScriptSettings]` in `.ini`, with adaptive black/white window icons from `ScriptIcons/`).
- Extended `nachalibre/config.py` with `update_settings_file()` and `save_settings()` to persist GUI edits back to `.ini` files while preserving comments, encoding/BOM, and line endings.
- Updated `Launchers/NachaLibre.sh` and `Launchers/NachaLibre.bat` to prefer a Python 3.10+ interpreter with `tkinter` support, falling back cleanly to CLI mode (`--cli`) when Tk or a graphical display is unavailable.

### Removed

- Sleep schedule

## v1.0.0a (Initial Release)

### Added or Changed

- Entire codebase rebuilt in Python.
  - Forced myself to operate within a Linux environment for this, to ensure everything works right.
  - Finally ported over my signing keys, so can now push this out.
  - As much as I love AutoHotKey, it's high time to bring it in line with industry standards.
  - Stripped everything down to core functionality, and streamlined it into a single execution of Python.
- Rebuilt for multiplatform compatibility. Now supports Windows, MacOS, and Linux. (Yay.)
  - Does require Python to be installed. The app itself will let you know about this.
  - Added .bat and .sh launchers for easy double-clickable use. (Lazy way is best way.)
  - Added ability to "install" it with `pip install -e .` (May need further testing.)
- Added better handling of Unicode characters in the CSV, converting them to ASCII where applicable.
- Added better stripping of unwanted leading/trailing spaces on CSV fields. (No longer have to deal with that in Excel.)
- Added dry run functionality for easy testing to make sure the script can launch correctly.
- Added confirmation of pay period start/end dates, and payday/transaction day dates, with simple date modification flow.
- Added command-line flags that can be passed for different functionality.
- Added an easy-to-use manual in the Documentation folder, clarifying new functionality. Worth reading.

### Removed

- Expunged all prototype AutoHotKey components.
  - All hotkey-initiated functions are now just simplified to a single execution of the script.  

# Early Prototyping

## v0.2.0a

### Added or Changed

- Changed ReadCSVFile() to use file name/path variables directly in the function, rather than as arguments passed into it.
  - This'll make it easier to grasp where the variables are used (now isolated to just the function that needs them).
- Changed .gitignore to just exclude the entire ScriptLogs directory, instead of just one file inside it.
- Started working on implementation of multiple batches for #2 in NachaConstructor().
  - Pondered creation of multiple files from one CSV, but that'd mean you'd have to upload two items. Better to consolidate to a single file.
  - Basically, when the deposit would exceed the bank's daily limit, a new "batch" would be created in the *.ach file, scheduling the deposit for the next day (TransactionDayOffset + 1).
  - The tough part is making sure the *.ach's checksumming remains sane.
  - (Incomplete for now, but implementing it slowly without breaking functionality.)
- Recompiled executable for v0.2.0a (tested, working).
  - In the future, I might just move compiled builds to a separate folder, to keep a historical copy of each version.

## v0.1.5b

### Added or Changed

- Clarified what each array is for in ReadCSVFile().
- Refactored for better consistency - added parenthesis on functions (not necessary, but makes sense.)

## v0.1.5a

### Added or Changed

- Nothing (yet).

### Removed

- Removed prototype base64 icon encoding libraries.  
    (Because who expects an average office worker to understand what base64 is, or how/why image data would be encoded for script use?)

## v0.1.4

### Added or Changed

- Light/Dark Mode Icon switch functionality.

## v0.1.3

### Added or Changed

- Reverted NachaConstructor()'s output filename to be "DateStamp - CSVFileName" format instead.
  - (In a folder with hundreds of output .ach files, this helps with sorting. Should've kept it this way, honestly.)
- Gave up (for now) on trying to implement some sort of Unicode - ASCII conversion for weird characters in employee names.
- Added a black icon for future possibility of light/dark mode adaptive icons.

## v0.1.2

### Added or Changed

- Changed NachaConstructor()'s output file name to be csvFileName - timeDateStamp format.
- Added input/output filenames to log entries for completed NachaConstructor() runs.

## v0.1.1

### Added or Changed

- Tweaked .gitignore to prevent accidental push of sensitive files.
- Adjusted LogEvent() to have a blank line in between each log entry for readability.
- Added compiler instruction to include icons in the compiled executable.
- Executable is now fully capable of self-deploying all necessary files as a standalone program. 🥳  
 (This means you should probably put it somewhere production-ready, and not in your freakin' Downloads folder.)  
 (Make a folder on your Desktop, and stick it in there perhaps?)

## v0.1.0

### Added or Changed

- Finished refactoring script to offload most functions to libraries.
- Overhauled the loading of the settings file to be more... sane.
  - Now the script can cleanly create a default settings file from scratch.
  - If a new default settings file was created in its absence, it will now automatically open for quick, easy editing.
  - (Still deciding on a way to ensure all settings fields are present in the file, to handle if they're absent.)
- Simplified icon names.
- Fixed LogEvent() not checking to make sure a tray icon file exists before attempting to set it.
- Moved dates' calculations for pay periods, payday and transaction day to NachaConstructor(), instead of being in the main file.

## v0.0.3

### Added or Changed

- Started sorting core functions into separate [libraries](Libraries) for better modularity/organization.
- Started working on [functions to encode icons](Libraries/IconEncoder.ahk) to Base64 for default icon deployment from executable. (Decoding will come later.)

## v0.0.2

### Added or Changed

- Added an error handler to panic if a routing number isn't 9 digits long. (Fixed in commit 3e11354)
  - This can happen if Excel removes a leading 0 or the account/routing number columns get transposed, or a typo.
  - Recompiled [executable](NachaLibre.exe) to reflect this version.
- Corrected [SampleCSV.csv](SourceCSVs/SampleCSV.csv); the account/routing number columns were switched.
- Added an [Excel spreadsheet version](SourceCSVs/SampleCSV.xlsx) of the sample CSV for ease of use.

### Removed

- Removed broken version of example CSV.

## v0.0.1

### Added or Changed

- New icons.
- Added ReadMe mention of F10 hotkey for quick opening of script's settings.

### Removed

- Old version's icons didn't feel right, so replaced.
- Duplicate keyboard hook on line 63 removed. (Unsure how I duplicated that.)

## v0.0.0

### Added or Changed

- Initial commit of first working version.
- Added a changelog.
- Added ReadMe.
- Decided on using CC0 1.0 Universal for licensing.
- Started using VSCode for development, instead of SciTE4AHK.
- Added placeholder icons for display in tray. (Will change later.)
- Split most hard-coded settings to separate .ini file (useful for compiled versions).

### Removed

- Destroyed old repo with skeleton script snippets.
- Original prototype and ancillary files.
