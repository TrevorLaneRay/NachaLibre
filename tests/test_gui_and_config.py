"""Unit tests for config persistence, GUI model/conversion logic, and CLI routing."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from unittest import mock

from nachalibre import cli
from nachalibre.config import (
    load_settings,
    save_settings,
    update_settings_file,
    write_default_settings_file,
)
from nachalibre.csv_reader import read_csv_file
from nachalibre.gui import (
    GuiFormData,
    NachaLibreApp,
    TkUnavailableError,
    _CalendarPickerDialog,
    execute_gui_conversion,
    format_date_hint,
    format_settings_summary,
    form_data_from_settings,
    validate_form_data,
)
from nachalibre.nacha import build_nacha_file


SAMPLE_CSV = (
    "EmployeeID,FirstName,LastName,AccountType,RoutingNumber,AccountNumber,Amount\n"
    "0001,Jane,Doe,Checking,021000021,1234567890,1250.50\n"
    "0002,John,Smith,Savings,121000358,9876543210,749.50\n"
)


class ConfigPersistenceTests(unittest.TestCase):
    def test_update_settings_file_preserves_comments_bom_and_crlf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ini_path = Path(tmp) / "CustomSettingsFile.ini"
            original = (
                "; Top comment\r\n"
                "[SettingsInfo]\r\n"
                "SettingsFileCreationAuthor=TrevorLaneRay\r\n"
                "\r\n"
                "[BankSettings]\r\n"
                "# Bank comment\r\n"
                "PayrollBankName=OLD BANK\r\n"
                "PayrollRoutingNumber=000000000\r\n"
            )
            ini_path.write_bytes(b"\xff\xfe" + original.encode("utf-16-le"))

            update_settings_file(
                ini_path,
                {
                    "BankSettings": {
                        "PayrollBankName": "CHASE BANK",
                        "PayrollEIN": "1234567890",
                    },
                    "TransactionSettings": {
                        "PayDayOffset": "3",
                    },
                },
            )

            raw = ini_path.read_bytes()
            self.assertTrue(raw.startswith(b"\xff\xfe"))
            decoded = raw[2:].decode("utf-16-le")
            self.assertIn("; Top comment\r\n", decoded)
            self.assertIn("# Bank comment\r\n", decoded)
            self.assertIn("PayrollBankName=CHASE BANK\r\n", decoded)
            self.assertIn("PayrollEIN=1234567890\r\n", decoded)
            self.assertIn("[TransactionSettings]\r\nPayDayOffset=3\r\n", decoded)

    def test_save_settings_round_trip_with_relative_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ini_path = root / "ScriptFiles" / "DefaultSettingsFile.ini"
            write_default_settings_file(ini_path)
            csv_file = root / "SourceCSVs" / "Payroll.csv"
            csv_file.parent.mkdir(parents=True, exist_ok=True)
            csv_file.write_text(SAMPLE_CSV, encoding="utf-8")

            loaded = load_settings(config_path=ini_path, base_dir=root)
            modified = loaded.__class__(
                **{
                    **loaded.__dict__,
                    "csv_folder": csv_file.parent,
                    "csv_filename": csv_file.name,
                    "nacha_folder": root / "CustomAchOut",
                    "max_payroll_amount": Decimal("250000.50"),
                    "payroll_bank_name": "JPMORGAN CHASE",
                    "payroll_company_name": "ACME CORP",
                    "payroll_recipient_company_name": "Acme Corp",
                    "payroll_routing_number": "021000021",
                    "payroll_account_number": "000123456789",
                    "payroll_ein": "1234567890",
                    "pay_period_begin_offset": -14,
                    "pay_period_end_offset": -1,
                    "payday_offset": 2,
                    "transaction_day_offset": 3,
                }
            )
            save_settings(modified, base_dir=root)

            reloaded = load_settings(config_path=ini_path, base_dir=root)
            self.assertEqual(reloaded.csv_filename, "Payroll.csv")
            self.assertEqual(reloaded.csv_path, csv_file)
            self.assertEqual(reloaded.nacha_folder, root / "CustomAchOut")
            self.assertEqual(reloaded.max_payroll_amount, Decimal("250000.50"))
            self.assertEqual(reloaded.payroll_bank_name, "JPMORGAN CHASE")
            self.assertEqual(reloaded.payroll_company_name, "ACME CORP")
            self.assertEqual(reloaded.payroll_recipient_company_name, "Acme Corp")
            self.assertEqual(reloaded.payroll_routing_number, "021000021")
            self.assertEqual(reloaded.payroll_account_number, "000123456789")
            self.assertEqual(reloaded.payroll_ein, "1234567890")
            self.assertEqual(reloaded.pay_period_begin_offset, -14)
            self.assertEqual(reloaded.pay_period_end_offset, -1)
            self.assertEqual(reloaded.payday_offset, 2)
            self.assertEqual(reloaded.transaction_day_offset, 3)

            ini_text = ini_path.read_text(encoding="utf-8")
            self.assertIn("CSVFileFolderName=SourceCSVs", ini_text)
            self.assertIn("NachaFileFolderName=CustomAchOut", ini_text)


class GuiModelAndConversionTests(unittest.TestCase):
    def test_form_data_from_settings_and_date_hints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ini_path = root / "ScriptFiles" / "DefaultSettingsFile.ini"
            write_default_settings_file(ini_path)
            settings = load_settings(config_path=ini_path, base_dir=root)

            now = datetime(2026, 12, 17, 9, 30, 0)
            form = form_data_from_settings(settings, today=date(2026, 12, 17), now=now)

            self.assertEqual(form.pay_period_begin, "2026-12-02")
            self.assertEqual(form.pay_period_end, "2026-12-15")
            self.assertEqual(form.payday, "2026-12-18")
            self.assertEqual(form.transaction_date, "2026-12-18")
            self.assertTrue(form.output_ach_filepath.endswith("20261217093000 - SampleCSV.ach"))
            self.assertIn("(+1d)", format_date_hint("2026-12-18", date(2026, 12, 17)))

    def test_validate_form_data_errors_and_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ini_path = root / "ScriptFiles" / "DefaultSettingsFile.ini"
            write_default_settings_file(ini_path)
            settings = load_settings(config_path=ini_path, base_dir=root)

            bad_form = GuiFormData(
                csv_filepath="",
                output_ach_filepath="",
                max_payroll_amount="-10",
                payroll_bank_name="",
                payroll_company_name="",
                payroll_recipient_company_name="",
                payroll_routing_number="12345",
                payroll_account_number="ABC",
                payroll_ein="99999999999",
                pay_period_begin="bad-date",
                pay_period_end="2026-12-15",
                payday="2026-12-18",
                transaction_date="2026-12-18",
                file_id_modifier="!!",
            )
            with self.assertRaises(ValueError) as ctx:
                validate_form_data(bad_form, settings, today=date(2026, 12, 17))
            msg = str(ctx.exception)
            self.assertIn("Source CSV filepath", msg)
            self.assertIn("Output ACH filepath", msg)
            self.assertIn("Max Payroll Amount", msg)
            self.assertIn("9 numeric digits", msg)
            self.assertIn("Account Number", msg)
            self.assertIn("Tax EIN", msg)
            self.assertIn("Pay Period Start Date", msg)
            self.assertIn("File ID Modifier", msg)

            csv_file = root / "SourceCSVs" / "Payroll.csv"
            csv_file.parent.mkdir(parents=True, exist_ok=True)
            csv_file.write_text(SAMPLE_CSV, encoding="utf-8")

            warn_form = GuiFormData(
                csv_filepath=str(csv_file),
                output_ach_filepath=str(root / "NachaOutput" / "MyPayroll.ach"),
                max_payroll_amount="$1,500.00",
                payroll_bank_name="A" * 25,
                payroll_company_name="ACME CORP",
                payroll_recipient_company_name="Long Statement Name",
                payroll_routing_number="021000021",
                payroll_account_number="123456789012",
                payroll_ein="1234567890",
                pay_period_begin="2026-12-15",
                pay_period_end="2026-12-10",
                payday="20261218",
                transaction_date="2026-12-16",
                file_id_modifier="b",
            )
            state, warnings = validate_form_data(
                warn_form,
                settings,
                today=date(2026, 12, 17),
                now=datetime(2026, 12, 17, 10, 0, 0),
                require_existing_csv=True,
            )
            self.assertEqual(state.settings.max_payroll_amount, Decimal("1500.00"))
            self.assertEqual(state.payday, date(2026, 12, 18))
            self.assertEqual(state.file_id_modifier, "B")
            self.assertEqual(state.settings.pay_period_begin_offset, -2)
            self.assertEqual(state.settings.pay_period_end_offset, -7)
            self.assertEqual(state.settings.payday_offset, 1)
            self.assertEqual(state.settings.transaction_day_offset, -1)
            self.assertTrue(any("23 ASCII" in w for w in warnings))
            self.assertTrue(any("16 ASCII" in w for w in warnings))
            self.assertTrue(any("earlier than" in w for w in warnings))
            self.assertTrue(any("in the past" in w for w in warnings))

    def test_execute_gui_conversion_writes_ach_ini_and_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ini_path = root / "ScriptFiles" / "DefaultSettingsFile.ini"
            write_default_settings_file(ini_path)
            csv_file = root / "SourceCSVs" / "Run.csv"
            csv_file.parent.mkdir(parents=True, exist_ok=True)
            csv_file.write_text(SAMPLE_CSV, encoding="utf-8")

            settings = load_settings(config_path=ini_path, base_dir=root)
            out_ach = root / "NachaOutput" / "ConfirmedPayroll.ach"
            form = GuiFormData(
                csv_filepath=str(csv_file),
                output_ach_filepath=str(out_ach),
                max_payroll_amount="1500.00",
                payroll_bank_name="CHASE",
                payroll_company_name="ACME CORP",
                payroll_recipient_company_name="Acme Corp",
                payroll_routing_number="021000021",
                payroll_account_number="000123456789",
                payroll_ein="0000000000",
                pay_period_begin="2026-12-01",
                pay_period_end="2026-12-15",
                payday="2026-12-18",
                transaction_date="2026-12-18",
                file_id_modifier="A",
                dry_run=False,
            )
            now = datetime(2026, 12, 17, 11, 0, 0)
            state, warnings = validate_form_data(
                form, settings, today=now.date(), now=now, base_dir=root, require_existing_csv=True
            )
            entries = read_csv_file(state.csv_path)
            result = build_nacha_file(
                entries,
                state.settings,
                now=now,
                payday_override=state.payday,
                effective_date_override=state.transaction_date,
                file_id_modifier=state.file_id_modifier,
            )
            self.assertTrue(result.exceeds_max_payroll)

            preview_summary = format_settings_summary(state, warnings=warnings, result=result)
            self.assertIn("MAX PAYROLL AMOUNT EXCEEDED", preview_summary)
            self.assertIn("CHASE", preview_summary)
            self.assertIn("$2,000.00", preview_summary)

            outcome = execute_gui_conversion(
                state,
                result,
                warnings=warnings,
                save_to_ini=True,
                launch_time=now,
                base_dir=root,
            )
            self.assertEqual(outcome.written_output, out_ach)
            self.assertTrue(out_ach.is_file())
            ach_lines = out_ach.read_text(encoding="ascii").splitlines()
            self.assertEqual(len(ach_lines) % 10, 0)
            self.assertTrue(all(len(line) == 94 for line in ach_lines))
            self.assertTrue(outcome.settings.script_log_file.is_file())

            reloaded = load_settings(config_path=ini_path, base_dir=root)
            self.assertEqual(reloaded.payroll_bank_name, "CHASE")
            self.assertEqual(reloaded.csv_filename, "Run.csv")

    def test_execute_gui_conversion_dry_run_skips_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ini_path = root / "ScriptFiles" / "DefaultSettingsFile.ini"
            write_default_settings_file(ini_path)
            csv_file = root / "SourceCSVs" / "Run.csv"
            csv_file.parent.mkdir(parents=True, exist_ok=True)
            csv_file.write_text(SAMPLE_CSV, encoding="utf-8")

            settings = load_settings(config_path=ini_path, base_dir=root)
            out_ach = root / "NachaOutput" / "DryRun.ach"
            form = GuiFormData(
                csv_filepath=str(csv_file),
                output_ach_filepath=str(out_ach),
                max_payroll_amount="500000",
                payroll_bank_name="CHASE",
                payroll_company_name="ACME CORP",
                payroll_recipient_company_name="Acme Corp",
                payroll_routing_number="021000021",
                payroll_account_number="000123456789",
                payroll_ein="0000000000",
                pay_period_begin="2026-12-01",
                pay_period_end="2026-12-15",
                payday="2026-12-18",
                transaction_date="2026-12-18",
                dry_run=True,
            )
            now = datetime(2026, 12, 17, 11, 0, 0)
            state, warnings = validate_form_data(
                form, settings, today=now.date(), now=now, base_dir=root, require_existing_csv=True
            )
            entries = read_csv_file(state.csv_path)
            result = build_nacha_file(entries, state.settings, now=now)

            outcome = execute_gui_conversion(
                state,
                result,
                warnings=warnings,
                save_to_ini=False,
                launch_time=now,
                base_dir=root,
            )
            self.assertIsNone(outcome.written_output)
            self.assertFalse(out_ach.exists())
            self.assertFalse(outcome.settings.script_log_file.exists())


class CliModeRoutingTests(unittest.TestCase):
    def test_default_launch_tries_gui_and_falls_back_when_tk_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ini_path = Path(tmp) / "DefaultSettingsFile.ini"
            write_default_settings_file(ini_path)

            with mock.patch("nachalibre.cli.launch_gui", side_effect=TkUnavailableError("no tk")) as mocked_gui:
                with mock.patch("nachalibre.cli.read_csv_file", side_effect=FileNotFoundError("missing csv")):
                    exit_code = cli.main(["-c", str(ini_path)])

            self.assertEqual(mocked_gui.call_count, 1)
            self.assertEqual(exit_code, 1)

    def test_explicit_gui_flag_fails_when_tk_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ini_path = Path(tmp) / "DefaultSettingsFile.ini"
            write_default_settings_file(ini_path)

            with mock.patch("nachalibre.cli.launch_gui", side_effect=TkUnavailableError("no tk")) as mocked_gui:
                exit_code = cli.main(["-c", str(ini_path), "--gui"])

            self.assertEqual(mocked_gui.call_count, 1)
            self.assertEqual(exit_code, 1)

    def test_cli_flag_bypasses_gui(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ini_path = root / "DefaultSettingsFile.ini"
            write_default_settings_file(ini_path)
            csv_file = root / "payroll.csv"
            csv_file.write_text(SAMPLE_CSV, encoding="utf-8")

            with mock.patch("nachalibre.cli.launch_gui") as mocked_gui:
                exit_code = cli.main(["-c", str(ini_path), "--cli", "--csv", str(csv_file), "--dry-run", "-y", "-q"])

            mocked_gui.assert_not_called()
            self.assertEqual(exit_code, 0)


class _FakeVar:
    def __init__(self, value: object = "") -> None:
        self._value = value
        self._traces: list[object] = []

    def get(self):
        return self._value

    def set(self, value: object) -> None:
        self._value = value
        for cb in self._traces:
            cb()

    def trace_add(self, _mode: str, callback) -> None:
        self._traces.append(callback)


class _FakeWidget:
    def __init__(self, *args, **kwargs) -> None:
        self.kwargs = dict(kwargs)
        self.children: list[_FakeWidget] = []
        self.destroyed = False

    def pack(self, *args, **kwargs) -> None:
        pass

    def grid(self, *args, **kwargs) -> None:
        pass

    def bind(self, *args, **kwargs) -> None:
        pass

    def bind_all(self, *args, **kwargs) -> None:
        pass

    def columnconfigure(self, *args, **kwargs) -> None:
        pass

    def configure(self, **kwargs) -> None:
        self.kwargs.update(kwargs)

    def cget(self, key: str):
        return self.kwargs.get(key, "#ffffff")

    def create_window(self, *args, **kwargs) -> int:
        return 1

    def itemconfigure(self, *args, **kwargs) -> None:
        pass

    def bbox(self, *args):
        return (0, 0, 800, 700)

    def yview(self, *args) -> None:
        pass

    def yview_scroll(self, *args) -> None:
        pass

    def set(self, *args) -> None:
        pass

    def insert(self, *args, **kwargs) -> None:
        pass

    def title(self, *args) -> None:
        pass

    def minsize(self, *args) -> None:
        pass

    def resizable(self, *args) -> None:
        pass

    def transient(self, *args) -> None:
        pass

    def grab_set(self) -> None:
        pass

    def focus_set(self) -> None:
        pass

    def iconphoto(self, *args) -> None:
        pass

    def iconbitmap(self, *args, **kwargs) -> None:
        pass

    def update_idletasks(self) -> None:
        pass

    def winfo_reqwidth(self) -> int:
        return 760

    def winfo_reqheight(self) -> int:
        return 660

    def winfo_screenwidth(self) -> int:
        return 1920

    def winfo_screenheight(self) -> int:
        return 1080

    def winfo_ismapped(self) -> bool:
        return False

    def winfo_rootx(self) -> int:
        return 100

    def winfo_rooty(self) -> int:
        return 100

    def winfo_width(self) -> int:
        return 120

    def winfo_height(self) -> int:
        return 24

    def winfo_pointerxy(self) -> tuple[int, int]:
        return (110, 110)

    def after(self, ms: int, func):
        if ms >= 400:
            func()
        return f"after-{ms}"

    def after_cancel(self, _after_id: str) -> None:
        pass

    def withdraw(self) -> None:
        pass

    def deiconify(self) -> None:
        pass

    def overrideredirect(self, _flag: bool) -> None:
        pass

    def attributes(self, *args) -> None:
        pass

    def geometry(self, *args) -> None:
        pass

    def wait_window(self) -> None:
        pass

    def destroy(self) -> None:
        self.destroyed = True

    def mainloop(self) -> None:
        pass


class _FakeTkModule:
    TclError = RuntimeError

    def Tk(self):
        return _FakeWidget()

    def Toplevel(self, *args, **kwargs):
        return _FakeWidget(*args, **kwargs)

    def Canvas(self, *args, **kwargs):
        return _FakeWidget(*args, **kwargs)

    def Label(self, *args, **kwargs):
        return _FakeWidget(*args, **kwargs)

    def Button(self, *args, **kwargs):
        return _FakeWidget(*args, **kwargs)

    def Text(self, *args, **kwargs):
        return _FakeWidget(*args, **kwargs)

    def PhotoImage(self, *args, **kwargs):
        return _FakeWidget(*args, **kwargs)

    def StringVar(self, value: str = ""):
        return _FakeVar(value)

    def BooleanVar(self, value: bool = False):
        return _FakeVar(value)


class _FakeTtkModule:
    def __getattr__(self, _name: str):
        return lambda *args, **kwargs: _FakeWidget(*args, **kwargs)


class FakeTkWidgetTests(unittest.TestCase):
    def test_app_calendar_finalize_and_convert_with_fake_tk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ini_path = root / "ScriptFiles" / "DefaultSettingsFile.ini"
            write_default_settings_file(ini_path)
            csv_file = root / "SourceCSVs" / "Payroll.csv"
            csv_file.parent.mkdir(parents=True, exist_ok=True)
            csv_file.write_text(SAMPLE_CSV, encoding="utf-8")

            settings = load_settings(config_path=ini_path, base_dir=root)
            fake_tk = _FakeTkModule()
            fake_ttk = _FakeTtkModule()
            fake_filedialog = mock.MagicMock()
            fake_messagebox = mock.MagicMock()

            now = datetime(2026, 12, 17, 12, 0, 0)
            with mock.patch(
                "nachalibre.gui._import_tk",
                return_value=(fake_tk, fake_ttk, fake_filedialog, fake_messagebox),
            ):
                app = NachaLibreApp(settings, now=now, base_dir=root)
                self.assertGreaterEqual(len(app._tooltips), 25)
                tip = app._tooltips[0]
                tip._schedule()
                self.assertIsNotNone(tip._tip_window)
                # Synthetic <Leave> while pointer is still inside widget bounds keeps tooltip open.
                tip._on_leave()
                self.assertIsNotNone(tip._tip_window)
                # Moving pointer outside bounds hides tooltip.
                with mock.patch.object(tip._widget, "winfo_pointerxy", return_value=(10, 10)):
                    tip._on_leave()
                self.assertIsNone(tip._tip_window)
                tip._schedule()
                tip._cancel_and_hide()
                self.assertIsNone(tip._tip_window)
                app._vars["csv_filepath"].set(str(csv_file))
                out_path = root / "NachaOutput" / "GuiRun.ach"
                app._vars["output_ach_filepath"].set(str(out_path))
                app._vars["payroll_bank_name"].set("CHASE BANK")
                app._vars["payroll_company_name"].set("ACME CORP")
                app._vars["payroll_routing_number"].set("021000021")
                app._vars["payroll_account_number"].set("000123456789")

                chosen_dates: list[date] = []
                cal = _CalendarPickerDialog(
                    app.root,
                    title="Pick Payday",
                    initial_date=date(2026, 12, 18),
                    today=date(2026, 12, 17),
                    on_select=chosen_dates.append,
                )
                cal._shift_month(1)
                self.assertEqual((cal._year, cal._month), (2027, 1))
                cal._shift_month(-1)
                self.assertEqual((cal._year, cal._month), (2026, 12))
                cal._shift_year(1)
                self.assertEqual(cal._year, 2027)
                cal._pick_today()
                self.assertEqual(chosen_dates, [date(2026, 12, 17)])

                # Finalize settings writes INI and displays summary dialog.
                app._on_finalize_settings()
                fake_messagebox.showerror.assert_not_called()
                self.assertIn("CHASE BANK", ini_path.read_text(encoding="utf-8"))

                # Run conversion confirms via _SummaryDialog and writes ACH file.
                with mock.patch("nachalibre.gui._SummaryDialog") as summary_cls:
                    summary_cls.return_value.confirmed = True
                    app._on_run_conversion()

                self.assertTrue(out_path.is_file())
                self.assertEqual(summary_cls.call_count, 2)


if __name__ == "__main__":
    unittest.main()
