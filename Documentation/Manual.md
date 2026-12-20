# NachaLibre User Manual

NachaLibre takes a payroll spreadsheet (saved as a `.csv` file) and turns it into a bank-ready `.ach` file you can upload to your bank to pay employees via direct deposit.

---

## Before You Start

You need:
1. **Python 3.10 or newer** installed on your computer (download from [python.org/downloads](https://www.python.org/downloads/) — on Windows, check **"Add python.exe to PATH"** during installation).  
  On Linux, ensure Tk support (`tk` / `python3-tk`) is installed if you want to use the graphical interface; the launchers automatically prefer a Python installation with `tkinter` available and fall back to CLI mode otherwise.
2. **Your payroll spreadsheet** saved as a `.csv` file (for example, from Microsoft Excel, LibreOffice Calc, Apple Numbers, or Google Sheets).
3. **Your company bank details** (your bank name, company name, routing number, and funding account number).

> **Tip:** Not sure if Python is installed? Run the launcher script in `Launchers/` (`Launchers\NachaLibre.bat` on Windows or `./Launchers/NachaLibre.sh` on macOS/Linux).  
  If Python 3.10+ is missing, it will tell you and offer to open the Python download page in your browser.
>
> Look at `SourceCSVs/SampleCSV.xlsx` and `SourceCSVs/SampleCSV.csv` for a working example of how your spreadsheet should be laid out.

---

## Step 1: Prepare Your Settings (First-Time Setup)

You can configure your settings directly in the **NachaLibre GUI** (recommended) or by editing the `.ini` file in a text editor:

### Option A: Configure via the GUI (Recommended)
1. Launch NachaLibre using `./Launchers/NachaLibre.sh` (macOS/Linux), `Launchers\NachaLibre.bat` (Windows), or `python3 -m nachalibre`.  
   On first use of the Windows launcher, it asks whether to create a desktop shortcut; its icon matches the current Windows light or dark theme.
2. If no settings file exists yet, NachaLibre creates `ScriptFiles/DefaultSettingsFile.ini` automatically and opens the GUI with a prompt to review your settings.
3. Fill in your files, bank details, and schedule dates in the window (hover over any label, field, or button for a quick tooltip explanation).
4. **Recommended:** Click **Save As...** in the **Active Settings (.ini)** bar to save your personal configuration as `ScriptFiles/CustomSettingsFile.ini`. Future launches automatically load `CustomSettingsFile.ini` instead of `DefaultSettingsFile.ini`.
5. Click **Finalize Settings** anytime to validate your entries and save them to the active `.ini` file.

### Option B: Edit the `.ini` File Manually
1. Open your terminal / Command Prompt inside the `NachaLibre` folder.
2. Create the default settings file (if one doesn't already exist):
   ```bash
   ./Launchers/NachaLibre.sh --init-config
   ```
   *(On Windows, use `Launchers\NachaLibre.bat --init-config`. You can also run `python3 -m nachalibre --init-config` or `python -m nachalibre --init-config` directly.)*
3. Open `ScriptFiles/DefaultSettingsFile.ini` in Notepad, TextEdit, or any text editor (or copy it to `ScriptFiles/CustomSettingsFile.ini` and edit that copy).

### Settings to Fill In

Update these sections in your `.ini` file:

- **`[BankSettings]`**
  - `PayrollBankName`: Your bank's name (up to 23 characters, e.g., `JPMORGAN CHASE`).
  - `PayrollCompanyName`: Your company's legal name in ALL CAPS (up to 23 characters, e.g., `ACME CORP`).
  - `PayrollRecipientCompanyName`: Shorter company name shown on employee bank statements (up to 16 characters, e.g., `Acme Corp`).
  - `PayrollRoutingNumber`: Your bank's **9-digit** routing number (include any leading `0`, e.g., `021000021`).
  - `PayrollAccountNumber`: The checking account number the payroll funds come from.
  - `PayrollEIN`: Usually `0000000000` (check your bank's NACHA guide—Chase asks for ten zeros).
  - `MaxPayrollAmount`: Your bank's daily/batch dollar limit (default `500000`). NachaLibre will warn you if a payroll run meets or exceeds this amount.

- **`[PayrollSettings]`**
  - `CSVFileFolderName`: Folder where you keep your payroll `.csv` files (default `SourceCSVs`).
  - `CSVFileName`: Default `.csv` filename to process (default `SampleCSV.csv`).
  - `NachaFileFolderName`: Folder where finished `.ach` files will be saved (default `NachaOutput`).

- **`[TransactionSettings]`** (days relative to *today*)
  - `PayPeriodBeginOffset`: `-15` means 15 days ago.
  - `PayPeriodEndOffset`: `-2` means 2 days ago.
  - `PayDayOffset`: `1` means tomorrow.
  - `TransactionDayOffset`: `1` means the bank settles the payment tomorrow.

---

## Step 2: Prepare Your Payroll CSV

Your spreadsheet must have **these 7 columns in this exact order** (Row 1 is the header row and is automatically skipped):

| Column | What to Enter | Example |
| --- | --- | --- |
| 1. `EmployeeID` | Employee's ID number or code (no SSNs!) | `0001` |
| 2. `FirstName` | Employee's first name | `Jane` |
| 3. `LastName` | Employee's last name | `Doe` |
| 4. `AccountType` | `Checking` or `Savings` | `Checking` |
| 5. `RoutingNumber` | Employee bank's **9-digit** routing number | `021000021` |
| 6. `AccountNumber` | Employee's bank account number | `123456789012` |
| 7. `Amount` | Pay amount in dollars and cents | `1337.00` |

> **Important Excel Tips:** Excel likes to strip leading zeros off numbers like `021000021` (turning it into `21000021`, which is only 8 digits and will fail validation).  
  Format the `EmployeeID`, `RoutingNumber`, and `AccountNumber` columns as **Text** before typing or pasting numbers, and double-check that every routing number has all 9 digits before exporting to `.csv`.  
  Note that in Excel, Google Sheets, and LibreOffice Calc, you can prefix a number beginning with a 0 using a single quote mark ( ' ) so that you can use number format while retaining the leading 0.  
  You can also set a column's number format using a "mask." (i.e.: "0000" would "mask" a three-digit "123" to be "0123". Useful for fixed-length employee IDs.)  
  Note that it's not wise to automatically mask bank routing numbers, since you *want* there to be an error if the routing number is not 9 digits long. Masking a routing number prevents non-9-digit numbers from being automatically caught by the script.

Save/export your spreadsheet as a `.csv` file (for example, inside `SourceCSVs/`).

---

## Step 3: Preview and Create Your `.ach` File

### A. Using the Graphical Interface (Default)
Run `./Launchers/NachaLibre.sh`, `Launchers\NachaLibre.bat`, or `python3 -m nachalibre` with no conversion flags (or pass `--gui` / run `nachalibre-gui`) to open the Tkinter GUI:

1. **Active Settings (`.ini`)**: Shows which `.ini` file is loaded. Use **Load .ini...**, **Save As...**, or **Reload** to switch or revert settings files, and click **Dark Mode** / **Light Mode** to toggle the GUI theme (saved to `GUITheme` in your `.ini` file).
2. **Payroll Files**:
   - Click **Browse CSV...** (or type a path) to select your input payroll `.csv` file.
   - Set the **Output ACH File** using **Browse File...** (exact `.ach` path), **Folder...** (output folder with automatic timestamped filename), or **Auto Name** (`YYYYMMDDHHMMSS - <CSVName>.ach`).
3. **Bank & Company Settings**: Edit **Bank Name**, **Company Name**, **Statement Company Name**, **Max Payroll Amount ($)**, **Routing Number**, **Account Number**, **Tax EIN**, and **File ID Modifier** (`A`–`Z` / `0`–`9`).
4. **Schedule & Calendar Dates**: Type dates in `YYYY-MM-DD` format or click **Calendar...** next to **Pay Period Start Date**, **Pay Period End Date**, **Payday Date**, and **Transaction Settlement Date** to pick dates from a popup calendar. Live day-of-week and day-offset hints update automatically, and offsets are saved back to `.ini` relative to today.
5. **Dry Run (Optional Practice Check)**: Check **Dry Run** to validate your CSV and preview totals without writing an `.ach` file or log entries.
6. **Finalize or Convert**:
   - Click **Finalize Settings** to validate your inputs, save them to the active `.ini` file, and view a summary of saved settings.
   - Click **Run CSV to ACH Conversion** to validate both your settings and CSV rows, review a confirmation window summarizing all chosen settings and calculated payroll totals (including any Max Payroll Amount warning), choose whether to save modified settings to `.ini`, and generate the `.ach` file.

*(Tip: Hover your mouse over any label, field, checkbox, or button in the GUI for a brief tooltip explaining what it does.)*

### B. Using the Command-Line Interface (`--cli` / Flags)
If you prefer the terminal—or on headless systems without Tk or a graphical display—NachaLibre also supports full CLI operation:

- **Do a practice check first (`--dry-run`)**:
  ```bash
  python3 -m nachalibre --dry-run
  ```
  This checks every row, shows the employee count, total dollar amount, and dates, and tells you right away if anything needs fixing—without writing any files.

- **Run interactively in CLI mode (`--cli`)**:
  ```bash
  ./Launchers/NachaLibre.sh --cli
  ```
  *(Or `Launchers\NachaLibre.bat --cli` on Windows / `python3 -m nachalibre --cli`.)*
  When run interactively in CLI mode, NachaLibre displays the current **Pay Period Begin**, **Pay Period End**, **Payday**, and **Transaction Date** and asks:
  ```text
  Are these dates correct? [Y/n]:
  ```
  - Press **Enter** (or `y`) if they look good.
  - Enter `n` to type replacement dates in **`YYYYMMDD`** format (or press Enter on any line to keep that date as-is), confirm the updated dates, and automatically save the recalculated day offsets back to your active `.ini` settings file for future runs.

Your new file will be saved in `NachaOutput/` with a timestamped name like:
```text
NachaOutput/20261206214100 - SampleCSV.ach
```
*(The date and time at the start makes it easy to keep track of past payroll runs.)*

### Useful CLI Options

- **Skip the date confirmation prompt** (for automated scripts or when you already know the offsets are right):
  ```bash
  python3 -m nachalibre --yes
  ```

- **Pick a specific CSV file** without editing your `.ini` file:
  ```bash
  python3 -m nachalibre --csv SourceCSVs/Payroll_Dec15.csv
  ```
- **Choose exact payday / bank transaction dates** (`YYYY-MM-DD`):
  ```bash
  python3 -m nachalibre --payday 2026-12-15 --effective-date 2026-12-15
  ```
- **Save to a specific file or folder:**
  ```bash
  python3 -m nachalibre --csv SourceCSVs/Payroll_Dec15.csv -o ~/Desktop/Dec15.ach
  ```
- **Stop automatically if total payroll hits your bank's limit:**
  ```bash
  python3 -m nachalibre --strict-limit
  ```

---

## Step 4: Upload to Your Bank

1. Open the `NachaOutput` folder and locate the `.ach` file you just created.
2. Log in to your bank's business portal and upload the `.ach` file.
3. Verify the **total dollar amount** and **transaction count** shown by your bank match the summary printed by NachaLibre.
4. Keep your `.csv` and `.ach` files backed up in a safe place for your records.

*(NachaLibre also saves a history of each run in `ScriptLogs/ScriptLog.log`.)*

---

## Troubleshooting Common Messages

- **`routing number '...' must be exactly 9 numeric digits`**  
  Excel or another spreadsheet app probably removed a leading `0`, or the Routing Number and Account Number columns were swapped. Check that row in your CSV and add the missing `0` (or swap the columns back).

- **`unsupported account type '...' (expected 'Checking' or 'Savings')`**  
  Make sure Column 4 says `Checking` or `Savings` (not `Chk`, `Sav`, or blank).

- **`Warning: Max Payroll Amount Exceeded`**  
  The total payout is at or above `MaxPayrollAmount` in your `.ini` file. Check with your bank before uploading—you may need to split the payroll CSV into two smaller files for different days, or ask your bank to raise your daily ACH limit.

- **`Error: Input CSV file not found`**  
  Make sure `CSVFileFolderName` and `CSVFileName` in your `.ini` file match your file's actual location and name, or pass `--csv path/to/file.csv`.
