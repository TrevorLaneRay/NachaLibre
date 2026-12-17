# Tkinter graphical interface for configuring settings and converting CSV to ACH.

from __future__ import annotations

import calendar
import dataclasses
import os
import platform
import subprocess
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from . import __author__, __version__
from .config import (
    DEFAULT_SETTINGS_PATH,
    Settings,
    load_settings,
    save_settings,
    update_settings_file,
)
from .csv_reader import CSVValidationError, PayrollEntry, read_csv_file
from .logger import EventLogger
from .nacha import NachaBuildResult, NachaValidationError, build_nacha_file, to_ascii

if TYPE_CHECKING:
    import tkinter as tk


class TkUnavailableError(RuntimeError):
    # Raised when Tkinter or a graphical display is unavailable.
    pass


LIGHT_PALETTE: dict[str, str] = {
    "bg": "#f3f4f6",
    "surface": "#ffffff",
    "input_bg": "#ffffff",
    "input_fg": "#111827",
    "fg": "#111827",
    "muted_fg": "#4b5563",
    "border": "#d1d5db",
    "button_bg": "#e5e7eb",
    "button_active_bg": "#d1d5db",
    "accent_bg": "#1f6feb",
    "accent_fg": "#ffffff",
    "today_bg": "#dbeafe",
    "today_fg": "#0b3d91",
    "other_month_fg": "#9ca3af",
    "status_fg": "#1f2937",
    "error_fg": "#b91c1c",
    "tooltip_bg": "#fffbeb",
    "tooltip_fg": "#1f2937",
    "tooltip_border": "#d1d5db",
    "select_bg": "#2563eb",
    "select_fg": "#ffffff",
}

DARK_PALETTE: dict[str, str] = {
    "bg": "#18181b",
    "surface": "#27272a",
    "input_bg": "#1f1f23",
    "input_fg": "#f4f4f5",
    "fg": "#f4f4f5",
    "muted_fg": "#a1a1aa",
    "border": "#3f3f46",
    "button_bg": "#3f3f46",
    "button_active_bg": "#52525b",
    "accent_bg": "#3b82f6",
    "accent_fg": "#ffffff",
    "today_bg": "#1e3a8a",
    "today_fg": "#bfdbfe",
    "other_month_fg": "#71717a",
    "status_fg": "#e4e4e7",
    "error_fg": "#f87171",
    "tooltip_bg": "#27272a",
    "tooltip_fg": "#f4f4f5",
    "tooltip_border": "#52525b",
    "select_bg": "#3b82f6",
    "select_fg": "#ffffff",
}


def get_theme_palette(theme: str) -> dict[str, str]:
    # Return the color palette dictionary for "light" or "dark" mode.
    return DARK_PALETTE if theme.strip().lower() == "dark" else LIGHT_PALETTE


@dataclass(frozen=True)
class GuiFormData:
    # Raw string/boolean values held by the GUI form widgets.

    csv_filepath: str
    output_ach_filepath: str
    max_payroll_amount: str
    payroll_bank_name: str
    payroll_company_name: str
    payroll_recipient_company_name: str
    payroll_routing_number: str
    payroll_account_number: str
    payroll_ein: str
    pay_period_begin: str
    pay_period_end: str
    payday: str
    transaction_date: str
    file_id_modifier: str = "A"
    dry_run: bool = False


@dataclass(frozen=True)
class ValidatedGuiState:
    # Validated form state ready for saving to INI and/or building NACHA.

    settings: Settings
    csv_path: Path
    output_path: Path
    pay_period_begin: date
    pay_period_end: date
    payday: date
    transaction_date: date
    file_id_modifier: str
    dry_run: bool


def build_default_ach_path(nacha_folder: Path, csv_path: Path, now: datetime) -> Path:
    # Return the default timestamped ACH output filepath.
    return nacha_folder / f"{now:%Y%m%d%H%M%S} - {csv_path.stem}.ach"


def form_data_from_settings(
    settings: Settings,
    *,
    today: date | None = None,
    now: datetime | None = None,
) -> GuiFormData:
    # Populate initial GUI form fields from a loaded "Settings" instance.
    current_now = now or datetime.now()
    ref_today = today or current_now.date()

    begin_date = ref_today + timedelta(days=settings.pay_period_begin_offset)
    end_date = ref_today + timedelta(days=settings.pay_period_end_offset)
    payday_date = ref_today + timedelta(days=settings.payday_offset)
    tx_date = ref_today + timedelta(days=settings.transaction_day_offset)

    csv_path = settings.csv_path
    output_path = build_default_ach_path(settings.nacha_folder, csv_path, current_now)

    return GuiFormData(
        csv_filepath=str(csv_path),
        output_ach_filepath=str(output_path),
        max_payroll_amount=str(settings.max_payroll_amount),
        payroll_bank_name=settings.payroll_bank_name,
        payroll_company_name=settings.payroll_company_name,
        payroll_recipient_company_name=settings.payroll_recipient_company_name,
        payroll_routing_number=settings.payroll_routing_number,
        payroll_account_number=settings.payroll_account_number,
        payroll_ein=settings.payroll_ein,
        pay_period_begin=begin_date.isoformat(),
        pay_period_end=end_date.isoformat(),
        payday=payday_date.isoformat(),
        transaction_date=tx_date.isoformat(),
        file_id_modifier="A",
        dry_run=False,
    )


def parse_gui_date(raw: str, label: str) -> date:
    # Parse a date string entered in "YYYY-MM-DD" or "YYYYMMDD" format.
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError(f"{label} is required (YYYY-MM-DD).")
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"{label} must be in YYYY-MM-DD format (got {raw!r}).")


def format_date_hint(raw: str, today: date) -> str:
    # Format a live day-of-week and offset hint for a date field.
    try:
        dt = parse_gui_date(raw, "Date")
    except ValueError:
        return "Invalid date (use YYYY-MM-DD)"
    offset = (dt - today).days
    sign = "+" if offset >= 0 else ""
    return f"{dt:%a, %b %d, %Y} ({sign}{offset}d)"


def _resolve_gui_output_path(
    raw_output: str,
    csv_path: Path,
    now: datetime,
    *,
    base_dir: Path | None = None,
) -> tuple[Path, Path]:
    # Return "(resolved_ach_file, nacha_folder)" from user output input.
    cleaned = raw_output.strip()
    if not cleaned:
        raise ValueError("Output ACH filepath is required.")

    raw_path = Path(cleaned).expanduser()
    if base_dir is not None and not raw_path.is_absolute():
        raw_path = base_dir / raw_path

    if cleaned.endswith(("/", "\\")) or raw_path.is_dir():
        folder = raw_path
        return build_default_ach_path(folder, csv_path, now), folder

    if not raw_path.suffix:
        raw_path = raw_path.with_suffix(".ach")
    return raw_path, raw_path.parent


def validate_form_data(
    form: GuiFormData,
    base_settings: Settings,
    *,
    today: date | None = None,
    now: datetime | None = None,
    base_dir: Path | None = None,
    require_existing_csv: bool = False,
) -> tuple[ValidatedGuiState, list[str]]:
    # Validate all GUI inputs and construct an updated "Settings" object.
    current_now = now or datetime.now()
    ref_today = today or current_now.date()

    errors: list[str] = []
    warnings: list[str] = []

    raw_csv = form.csv_filepath.strip()
    csv_path = Path(raw_csv).expanduser() if raw_csv else Path("")
    if raw_csv and base_dir is not None and not csv_path.is_absolute():
        csv_path = base_dir / csv_path
    if not raw_csv:
        errors.append("Source CSV filepath is required.")
    elif require_existing_csv and not csv_path.is_file():
        errors.append(f"Source CSV file not found: {csv_path}")
    elif not csv_path.is_file():
        warnings.append(f"Source CSV file does not currently exist on disk: {csv_path}")

    output_path = Path("")
    nacha_folder = base_settings.nacha_folder
    try:
        output_path, nacha_folder = _resolve_gui_output_path(
            form.output_ach_filepath,
            csv_path if raw_csv else base_settings.csv_path,
            current_now,
            base_dir=base_dir,
        )
    except ValueError as exc:
        errors.append(str(exc))

    raw_max = form.max_payroll_amount.strip().replace("$", "").replace(",", "")
    max_amount = base_settings.max_payroll_amount
    if not raw_max:
        errors.append("Max Payroll Amount is required.")
    else:
        try:
            max_amount = Decimal(raw_max)
            if not max_amount.is_finite() or max_amount <= 0:
                errors.append("Max Payroll Amount must be greater than zero.")
        except InvalidOperation:
            errors.append(f"Max Payroll Amount must be a valid number (got {form.max_payroll_amount!r}).")

    bank_name = form.payroll_bank_name.strip()
    if not bank_name:
        errors.append("Bank Name is required.")
    elif len(to_ascii(bank_name)) > 23:
        warnings.append("Bank Name exceeds 23 ASCII characters and will be truncated in the NACHA header.")

    company_name = form.payroll_company_name.strip()
    if not company_name:
        errors.append("Company Name is required.")
    elif len(to_ascii(company_name)) > 23:
        warnings.append("Company Name exceeds 23 ASCII characters and will be truncated in the NACHA header.")

    recipient_company_name = form.payroll_recipient_company_name.strip() or company_name
    if recipient_company_name and len(to_ascii(recipient_company_name)) > 16:
        warnings.append(
            "Recipient Statement Company Name exceeds 16 ASCII characters and will be truncated on bank statements."
        )

    routing_number = form.payroll_routing_number.strip()
    if len(routing_number) != 9 or not routing_number.isdigit():
        errors.append("Source Routing Number must be exactly 9 numeric digits.")

    account_number = form.payroll_account_number.strip()
    if not account_number or not account_number.isdigit():
        errors.append("Source Account Number must be numeric.")
    elif len(account_number) > 20:
        errors.append("Source Account Number cannot exceed 20 digits.")

    ein = form.payroll_ein.strip()
    if not ein or not ein.isdigit():
        errors.append("Tax EIN must be numeric (e.g., 10 digits or 0000000000).")
    elif len(ein) > 10:
        errors.append("Tax EIN cannot exceed 10 digits.")

    parsed_dates: dict[str, date] = {}
    for key, raw_val, label in (
        ("begin", form.pay_period_begin, "Pay Period Start Date"),
        ("end", form.pay_period_end, "Pay Period End Date"),
        ("payday", form.payday, "Payday Date"),
        ("tx", form.transaction_date, "Transaction Settlement Date"),
    ):
        try:
            parsed_dates[key] = parse_gui_date(raw_val, label)
        except ValueError as exc:
            errors.append(str(exc))

    if "begin" in parsed_dates and "end" in parsed_dates:
        if parsed_dates["end"] < parsed_dates["begin"]:
            warnings.append("Pay Period End Date is earlier than Pay Period Start Date.")
    if "tx" in parsed_dates and parsed_dates["tx"] < ref_today:
        warnings.append("Transaction Settlement Date is in the past.")

    file_id_modifier = form.file_id_modifier.strip().upper() or "A"
    if len(file_id_modifier) != 1 or file_id_modifier not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
        errors.append("File ID Modifier must be a single uppercase letter (A-Z) or digit (0-9).")

    if errors:
        raise ValueError("\n".join(f"• {msg}" for msg in errors))

    begin_dt = parsed_dates["begin"]
    end_dt = parsed_dates["end"]
    payday_dt = parsed_dates["payday"]
    tx_dt = parsed_dates["tx"]

    updated_settings = dataclasses.replace(
        base_settings,
        csv_folder=csv_path.parent,
        csv_filename=csv_path.name,
        nacha_folder=nacha_folder,
        max_payroll_amount=max_amount,
        payroll_bank_name=bank_name,
        payroll_company_name=company_name,
        payroll_recipient_company_name=recipient_company_name,
        payroll_routing_number=routing_number,
        payroll_account_number=account_number,
        payroll_ein=ein,
        pay_period_begin_offset=(begin_dt - ref_today).days,
        pay_period_end_offset=(end_dt - ref_today).days,
        payday_offset=(payday_dt - ref_today).days,
        transaction_day_offset=(tx_dt - ref_today).days,
    )

    return (
        ValidatedGuiState(
            settings=updated_settings,
            csv_path=csv_path,
            output_path=output_path,
            pay_period_begin=begin_dt,
            pay_period_end=end_dt,
            payday=payday_dt,
            transaction_date=tx_dt,
            file_id_modifier=file_id_modifier,
            dry_run=form.dry_run,
        ),
        warnings,
    )


def format_settings_summary(
    state: ValidatedGuiState,
    *,
    warnings: list[str] | None = None,
    result: NachaBuildResult | None = None,
    saved_to: Path | None = None,
    written_output: Path | None = None,
) -> str:
    # Build a human-readable summary of chosen settings and optional conversion totals.
    s = state.settings
    lines: list[str] = []

    if saved_to is not None:
        lines.append(f"Settings File : {saved_to}")
    else:
        lines.append(f"Settings File : {s.settings_file}")

    lines.append(f"Source CSV    : {state.csv_path}")
    if state.dry_run:
        lines.append(f"Output ACH    : (Dry Run - will not write {state.output_path})")
    elif written_output is not None:
        lines.append(f"Output ACH    : {written_output}")
    else:
        lines.append(f"Output ACH    : {state.output_path}")

    lines.extend(
        [
            "",
            "Bank & Company Settings:",
            f"  Bank Name       : {s.payroll_bank_name}",
            f"  Company Name    : {s.payroll_company_name}",
            f"  Statement Name  : {s.payroll_recipient_company_name}",
            f"  Routing Number  : {s.payroll_routing_number}",
            f"  Account Number  : {s.payroll_account_number}",
            f"  Tax EIN         : {s.payroll_ein}",
            f"  Max Payroll Amt : ${s.max_payroll_amount:,.2f}",
            f"  File ID Modifier: {state.file_id_modifier}",
            "",
            "Schedule & Dates:",
            f"  Pay Period Start: {state.pay_period_begin:%Y-%m-%d (%b %d, %Y)} [offset {s.pay_period_begin_offset:+d}d]",
            f"  Pay Period End  : {state.pay_period_end:%Y-%m-%d (%b %d, %Y)} [offset {s.pay_period_end_offset:+d}d]",
            f"  Payday          : {state.payday:%Y-%m-%d (%b %d, %Y)} [offset {s.payday_offset:+d}d]",
            f"  Settlement Date : {state.transaction_date:%Y-%m-%d (%b %d, %Y)} [offset {s.transaction_day_offset:+d}d]",
        ]
    )

    if result is not None:
        lines.extend(
            [
                "",
                "Payroll Conversion Totals:",
                f"  Entries         : {result.entry_count}",
                f"  Total Credit    : ${result.total_credit_dollars:,.2f}",
                f"  NACHA Lines     : {result.line_count} ({result.block_count} block(s))",
                f"  Entry Hash      : {result.entry_hash:010d}",
            ]
        )
        if result.exceeds_max_payroll:
            lines.extend(
                [
                    "",
                    "WARNING: MAX PAYROLL AMOUNT EXCEEDED!",
                    f"  Total Credit (${result.total_credit_dollars:,.2f}) meets or exceeds "
                    f"Max Payroll Amount (${s.max_payroll_amount:,.2f}).",
                    "  If this is a bank-imposed limit, this NACHA file may be rejected.",
                ]
            )

    if warnings:
        lines.extend(["", "Notices:"])
        lines.extend(f"  - {w}" for w in warnings)

    return "\n".join(lines)


@dataclass(frozen=True)
class GuiConversionOutcome:
    # Result of executing a confirmed GUI conversion.

    settings: Settings
    result: NachaBuildResult
    written_output: Path | None
    completion_summary: str


def execute_gui_conversion(
    state: ValidatedGuiState,
    result: NachaBuildResult,
    *,
    warnings: list[str] | None = None,
    save_to_ini: bool = True,
    launch_time: datetime | None = None,
    base_dir: Path | None = None,
) -> GuiConversionOutcome:
    # Persist settings (if requested), write the NACHA output file, and log the run.
    active_settings = (
        save_settings(state.settings, base_dir=base_dir) if save_to_ini else state.settings
    )

    logger = EventLogger(
        active_settings.script_log_file,
        launch_time=launch_time or datetime.now(),
        enabled=not state.dry_run,
    )
    logger.log(
        "Event",
        f"GUI conversion triggered. Version: {__version__}. Author: {__author__}.\n"
        f"Settings file: {active_settings.settings_file}\n"
        f"CSV file: {state.csv_path}\n"
        f"Entries: {result.entry_count}",
    )
    if result.exceeds_max_payroll:
        logger.log(
            "Warning",
            f"Max Payroll Amount Exceeded.\n"
            f"Payroll: ${result.total_credit_dollars:.2f}\n"
            f"Payroll Limit: ${active_settings.max_payroll_amount:.2f}",
        )

    written_output: Path | None = None
    if not state.dry_run:
        state.output_path.parent.mkdir(parents=True, exist_ok=True)
        state.output_path.write_text(result.content, encoding="ascii", newline="\n")
        written_output = state.output_path

    completion_summary = format_settings_summary(
        state,
        warnings=warnings,
        result=result,
        saved_to=active_settings.settings_file if save_to_ini else None,
        written_output=written_output,
    )
    logger.log("Notice", completion_summary)

    return GuiConversionOutcome(
        settings=active_settings,
        result=result,
        written_output=written_output,
        completion_summary=completion_summary,
    )


def _import_tk():
    # Import tkinter modules lazily and raise "TkUnavailableError" if unavailable.
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except Exception as exc:  # pragma: no cover - environment-dependent
        raise TkUnavailableError(
            "Tkinter is not available in this Python environment. "
            "Install Python with Tk support (e.g. 'tk' / 'python3-tk') or run with --cli."
            # TODO: Maybe provide a friendly way to prompt the user to install Tkinter if it's missing? Or do it automatically?
        ) from exc
    return tk, ttk, filedialog, messagebox


def _open_folder_in_explorer(folder: Path) -> None:
    # Best-effort open "folder" in the OS file manager.
    target = str(folder)
    system = platform.system()
    if system == "Windows":
        os.startfile(target)  # type: ignore[attr-defined]
    elif system == "Darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


def _center_window(win: tk.Misc, parent: tk.Misc | None = None) -> None:
    # Place a Tkinter dialog in the center of its parent or the screen.
    win.update_idletasks()
    width = win.winfo_reqwidth()
    height = win.winfo_reqheight()
    if parent is not None and parent.winfo_ismapped():
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        x = px + max((pw - width) // 2, 0)
        y = py + max((ph - height) // 2, 0)
    else:
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        x = max((sw - width) // 2, 0)
        y = max((sh - height) // 2, 0)
    win.geometry(f"+{x}+{y}")


class _ToolTip:  # pragma: no cover - requires display
    # Delayed hover tooltip for Tkinter/ttk widgets.

    def __init__(
        self,
        widget: tk.Misc,
        text: str,
        *,
        delay_ms: int = 450,
        palette_getter: Callable[[], dict[str, str]] | None = None,
    ) -> None:
        self._widget = widget
        self.text = text
        self._delay_ms = delay_ms
        self._palette_getter = palette_getter or (lambda: LIGHT_PALETTE)
        self._after_id: str | None = None
        self._poll_id: str | None = None
        self._tip_window: tk.Toplevel | None = None

        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        widget.bind("<ButtonPress>", self._cancel_and_hide, add="+")
        widget.bind("<Destroy>", self._cancel_and_hide, add="+")

    def _schedule(self, _event: object = None) -> None:
        # A timer keeps tooltips from flashing while the pointer crosses controls.
        self._cancel()
        self._after_id = self._widget.after(self._delay_ms, self.show)

    def _cancel(self) -> None:
        if self._after_id is not None:
            try:
                self._widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _cancel_poll(self) -> None:
        if self._poll_id is not None:
            try:
                self._widget.after_cancel(self._poll_id)
            except Exception:
                pass
            self._poll_id = None

    def _is_pointer_inside_widget(self) -> bool:
        try:
            px, py = self._widget.winfo_pointerxy()
            rx = self._widget.winfo_rootx()
            ry = self._widget.winfo_rooty()
            rw = self._widget.winfo_width()
            rh = self._widget.winfo_height()
        except Exception:
            return False
        return rx <= px < rx + rw and ry <= py < ry + rh

    def _on_leave(self, _event: object = None) -> None:
        # On Wayland/XWayland, mapping an overrideredirect tooltip can emit a synthetic <Leave> even while the pointer remains over the widget.
        # This results in the tooltip flickering into existence, then immediately disappearing. So we check if the pointer is still inside the widget before hiding.
        if self._tip_window is not None and self._is_pointer_inside_widget():
            return
        self._cancel_and_hide()

    def _check_pointer(self) -> None:
        self._poll_id = None
        if self._tip_window is None:
            return
        if not self._is_pointer_inside_widget():
            self.hide()
            return
        self._poll_id = self._widget.after(200, self._check_pointer)

    def _cancel_and_hide(self, _event: object = None) -> None:
        self._cancel()
        self.hide()

    def show(self) -> None:
        self._after_id = None
        if self._tip_window is not None or not self.text:
            return
        tk, _, _, _ = _import_tk()
        tip = tk.Toplevel(self._widget)
        tip.withdraw()
        tip.overrideredirect(True)
        for attr, val in (("-type", "tooltip"), ("-topmost", True)):
            try:
                tip.attributes(attr, val)
            except tk.TclError:
                pass

        palette = self._palette_getter()
        tip.configure(background=palette["tooltip_border"])
        label = tk.Label(
            tip,
            text=self.text,
            justify="left",
            wraplength=340,
            background=palette["tooltip_bg"],
            foreground=palette["tooltip_fg"],
            relief="solid",
            borderwidth=1,
            padx=8,
            pady=5,
            font=("TkDefaultFont", 9),
        )
        label.pack()

        tip.update_idletasks()
        tip_w = tip.winfo_reqwidth()
        tip_h = tip.winfo_reqheight()
        screen_w = self._widget.winfo_screenwidth()
        screen_h = self._widget.winfo_screenheight()

        x = min(self._widget.winfo_rootx() + 14, max(0, screen_w - tip_w - 8))
        y = self._widget.winfo_rooty() + self._widget.winfo_height() + 8
        if y + tip_h > screen_h - 8:
            y = max(0, self._widget.winfo_rooty() - tip_h - 8)

        tip.geometry(f"+{x}+{y}")
        tip.deiconify()
        self._tip_window = tip
        self._cancel_poll()
        self._poll_id = self._widget.after(200, self._check_pointer)

    def hide(self) -> None:
        self._cancel_poll()
        if self._tip_window is not None:
            try:
                self._tip_window.destroy()
            except Exception:
                pass
            self._tip_window = None


class _CalendarPickerDialog:  # pragma: no cover - requires display
    # Modal month-grid calendar dialog built with standard-library "calendar" + "tkinter".
    # TODO: Maybe implement some sort of visual highlighting for specific dates if they're a bank holiday? And/or the day preceeding a bank holiday?
    def __init__(
        self,
        parent: tk.Misc,
        *,
        title: str,
        initial_date: date,
        today: date,
        on_select: Callable[[date], None],
        palette: dict[str, str] | None = None,
    ) -> None:
        tk, ttk, _, _ = _import_tk()
        self._tk = tk
        self._ttk = ttk
        self._on_select = on_select
        self._today = today
        self._selected = initial_date
        self._year = initial_date.year
        self._month = initial_date.month
        self._palette = palette or LIGHT_PALETTE
        self._cal = calendar.Calendar(firstweekday=calendar.SUNDAY)

        self.win = tk.Toplevel(parent)
        self.win.title(title)
        self.win.configure(background=self._palette["bg"])
        self.win.resizable(False, False)
        self.win.transient(parent)
        self.win.grab_set()

        container = ttk.Frame(self.win, padding=10)
        container.pack(fill="both", expand=True)

        nav = ttk.Frame(container)
        nav.pack(fill="x", pady=(0, 8))

        prev_yr_btn = ttk.Button(nav, text="<<", width=3, command=lambda: self._shift_year(-1))
        prev_yr_btn.pack(side="left")
        _ToolTip(prev_yr_btn, "Previous year", palette_getter=lambda: self._palette)
        prev_mo_btn = ttk.Button(nav, text="<", width=3, command=lambda: self._shift_month(-1))
        prev_mo_btn.pack(side="left", padx=(2, 0))
        _ToolTip(prev_mo_btn, "Previous month", palette_getter=lambda: self._palette)
        self._month_label = ttk.Label(nav, text="", anchor="center", font=("TkDefaultFont", 10, "bold"))
        self._month_label.pack(side="left", fill="x", expand=True, padx=6)
        next_yr_btn = ttk.Button(nav, text=">>", width=3, command=lambda: self._shift_year(1))
        next_yr_btn.pack(side="right")
        _ToolTip(next_yr_btn, "Next year", palette_getter=lambda: self._palette)
        next_mo_btn = ttk.Button(nav, text=">", width=3, command=lambda: self._shift_month(1))
        next_mo_btn.pack(side="right", padx=(0, 2))
        _ToolTip(next_mo_btn, "Next month", palette_getter=lambda: self._palette)

        self._grid = ttk.Frame(container)
        self._grid.pack(fill="both", expand=True)

        for col, day_name in enumerate(("Su", "Mo", "Tu", "We", "Th", "Fr", "Sa")):
            ttk.Label(self._grid, text=day_name, anchor="center", width=4).grid(
                row=0, column=col, padx=1, pady=(0, 4)
            )

        self._day_buttons: list[tk.Button] = []
        for row_idx in range(1, 7):
            for col_idx in range(7):
                btn = tk.Button(
                    self._grid,
                    width=3,
                    relief="flat",
                    bd=1,
                    highlightthickness=0,
                    cursor="hand2",
                )
                btn.grid(row=row_idx, column=col_idx, padx=1, pady=1, sticky="nsew")
                self._day_buttons.append(btn)

        footer = ttk.Frame(container)
        footer.pack(fill="x", pady=(8, 0))
        today_btn = ttk.Button(footer, text="Today", command=self._pick_today)
        today_btn.pack(side="left")
        _ToolTip(today_btn, "Select today's date", palette_getter=lambda: self._palette)
        cancel_btn = ttk.Button(footer, text="Cancel", command=self.win.destroy)
        cancel_btn.pack(side="right")
        _ToolTip(cancel_btn, "Close the calendar without changing the date", palette_getter=lambda: self._palette)

        self.win.bind("<Escape>", lambda _e: self.win.destroy())
        self._render()
        _center_window(self.win, parent)
        self.win.focus_set()

    def _shift_month(self, delta: int) -> None:
        new_month = self._month + delta
        if new_month < 1:
            self._month = 12
            self._year -= 1
        elif new_month > 12:
            self._month = 1
            self._year += 1
        else:
            self._month = new_month
        self._render()

    def _shift_year(self, delta: int) -> None:
        self._year = max(1900, min(2100, self._year + delta))
        self._render()

    def _pick_today(self) -> None:
        self._choose(self._today)

    def _choose(self, chosen: date) -> None:
        self._on_select(chosen)
        self.win.destroy()

    def _render(self) -> None:
        # Draw 42 calendar cells so the grid size stays constant across months.
        month_name = calendar.month_name[self._month]
        self._month_label.configure(text=f"{month_name} {self._year}")

        dates = list(self._cal.itermonthdates(self._year, self._month))
        # Pad or trim to 42 cells (6 weeks)
        while len(dates) < 42:
            dates.append(dates[-1] + timedelta(days=1))
        dates = dates[:42]

        p = self._palette
        for btn, cell_date in zip(self._day_buttons, dates):
            in_month = cell_date.month == self._month
            is_selected = cell_date == self._selected
            is_today = cell_date == self._today

            bg = p["bg"]
            fg = p["fg"] if in_month else p["other_month_fg"]
            relief = "flat"
            font = ("TkDefaultFont", 9)

            if is_selected:
                bg = p["accent_bg"]
                fg = p["accent_fg"]
                relief = "solid"
                font = ("TkDefaultFont", 9, "bold")
            elif is_today:
                bg = p["today_bg"]
                fg = p["today_fg"]
                relief = "ridge"
                font = ("TkDefaultFont", 9, "bold")

            btn.configure(
                text=str(cell_date.day),
                bg=bg,
                fg=fg,
                activebackground=p["accent_bg"],
                activeforeground=p["accent_fg"],
                relief=relief,
                font=font,
                command=lambda d=cell_date: self._choose(d),
            )


class _SummaryDialog:  # pragma: no cover - requires display
    # Modal summary dialog for settings confirmation and conversion results.

    def __init__(
        self,
        parent: tk.Misc,
        *,
        title: str,
        heading: str,
        summary_text: str,
        confirm_label: str = "OK",
        cancel_label: str | None = None,
        save_ini_var: tk.BooleanVar | None = None,
        save_ini_label: str | None = None,
        extra_folder_to_open: Path | None = None,
        palette: dict[str, str] | None = None,
    ) -> None:
        tk, ttk, _, _ = _import_tk()
        self.confirmed = False
        p = palette or LIGHT_PALETTE

        self.win = tk.Toplevel(parent)
        self.win.title(title)
        self.win.configure(background=p["bg"])
        self.win.minsize(560, 420)
        self.win.transient(parent)
        self.win.grab_set()

        frame = ttk.Frame(self.win, padding=14)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text=heading, font=("TkDefaultFont", 11, "bold")).pack(
            anchor="w", pady=(0, 8)
        )

        text_frame = ttk.Frame(frame)
        text_frame.pack(fill="both", expand=True)

        text_widget = tk.Text(
            text_frame,
            wrap="word",
            height=18,
            width=72,
            padx=8,
            pady=8,
            font=("TkFixedFont", 9),
            background=p["input_bg"],
            foreground=p["input_fg"],
            insertbackground=p["input_fg"],
            selectbackground=p["select_bg"],
            selectforeground=p["select_fg"],
            highlightthickness=1,
            highlightbackground=p["border"],
            highlightcolor=p["border"],
            relief="flat",
        )
        scrollbar = ttk.Scrollbar(text_frame, orient="vertical", command=text_widget.yview)
        text_widget.configure(yscrollcommand=scrollbar.set)
        text_widget.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        text_widget.insert("1.0", summary_text)
        text_widget.configure(state="disabled")

        if save_ini_var is not None and save_ini_label:
            ttk.Checkbutton(frame, text=save_ini_label, variable=save_ini_var).pack(
                anchor="w", pady=(10, 0)
            )

        btn_bar = ttk.Frame(frame)
        btn_bar.pack(fill="x", pady=(12, 0))

        if extra_folder_to_open is not None and extra_folder_to_open.exists():
            ttk.Button(
                btn_bar,
                text="Open Output Folder",
                command=lambda: _open_folder_in_explorer(extra_folder_to_open),
            ).pack(side="left")

        if cancel_label is not None:
            ttk.Button(btn_bar, text=cancel_label, command=self.win.destroy).pack(
                side="right", padx=(6, 0)
            )

        confirm_btn = ttk.Button(btn_bar, text=confirm_label, command=self._on_confirm)
        confirm_btn.pack(side="right")
        confirm_btn.focus_set()

        self.win.bind("<Escape>", lambda _e: self.win.destroy())
        _center_window(self.win, parent)
        self.win.wait_window()

    def _on_confirm(self) -> None:
        self.confirmed = True
        self.win.destroy()


class NachaLibreApp:  # pragma: no cover - requires display
    # Main Tkinter application window for NachaLibre.

    def __init__(
        self,
        settings: Settings,
        *,
        now: datetime | None = None,
        base_dir: Path | None = None,
    ) -> None:
        tk, ttk, filedialog, messagebox = _import_tk()
        self._tk = tk
        self._ttk = ttk
        self._filedialog = filedialog
        self._messagebox = messagebox

        self._base_dir = (base_dir or Path.cwd()).resolve()
        self._launch_now = now or datetime.now()
        self._today = self._launch_now.date()
        self._settings = settings

        self.root = tk.Tk()
        self.root.title(f"NachaLibre {__version__} - CSV to ACH Converter")
        self.root.minsize(760, 660)
        self._apply_window_icon()

        self._vars: dict[str, tk.StringVar] = {}
        self._dry_run_var = tk.BooleanVar(value=False)
        self._date_hint_labels: dict[str, ttk.Label] = {}
        self._tooltips: list[_ToolTip] = []
        self._last_auto_output = ""
        self._theme = "dark" if settings.gui_theme == "dark" else "light"
        self._status_is_error = False
        self._style = ttk.Style()

        self._build_ui()
        self._load_form_from_settings(self._settings)

        if self._settings.newly_created:
            self._set_status(
                f"Created default settings file at {self._settings.settings_file}. "
                "Review your settings below and click Finalize Settings to save.",
                is_error=False,
            )
        else:
            self._set_status(
                f"Loaded settings from {self._settings.settings_file}.",
                is_error=False,
            )

        _center_window(self.root)

    def _apply_window_icon(self) -> None:
        # Try theme-aware PNG/ICO icons and silently ignore unsupported platforms.
        icon_dir = Path(__file__).resolve().parent.parent / "ScriptIcons"
        is_dark = getattr(self, "_theme", "light") == "dark"
        png_name = "ScriptIconWhite.png" if is_dark else "ScriptIconBlack.png"
        ico_name = "ScriptIconWhite.ico" if is_dark else "ScriptIconBlack.ico"
        png_icon = icon_dir / "SourceImages" / png_name
        ico_icon = icon_dir / ico_name
        try:
            if png_icon.is_file():
                self._icon_image = self._tk.PhotoImage(file=str(png_icon))
                self.root.iconphoto(True, self._icon_image)
            if platform.system() == "Windows" and ico_icon.is_file():
                self.root.iconbitmap(default=str(ico_icon))
        except self._tk.TclError:
            pass

    def _apply_theme(self, theme: str) -> None:
        # Apply a named palette to all Tk and ttk widgets used by the main window.
        self._theme = "dark" if theme == "dark" else "light"
        p = get_theme_palette(self._theme)

        try:
            self._style.theme_use("clam")
        except self._tk.TclError:
            pass

        self.root.configure(background=p["bg"])
        if hasattr(self, "_canvas"):
            self._canvas.configure(background=p["bg"])

        self._style.configure("TFrame", background=p["bg"])
        self._style.configure(
            "TLabelframe",
            background=p["bg"],
            bordercolor=p["border"],
            lightcolor=p["border"],
            darkcolor=p["border"],
        )
        self._style.configure("TLabelframe.Label", background=p["bg"], foreground=p["fg"])
        self._style.configure("TLabel", background=p["bg"], foreground=p["fg"])
        self._style.configure(
            "Status.TLabel",
            background=p["bg"],
            foreground=p["error_fg"] if self._status_is_error else p["status_fg"],
        )
        self._style.configure(
            "TEntry",
            fieldbackground=p["input_bg"],
            foreground=p["input_fg"],
            insertcolor=p["input_fg"],
            bordercolor=p["border"],
            lightcolor=p["border"],
            darkcolor=p["border"],
            selectbackground=p["select_bg"],
            selectforeground=p["select_fg"],
        )
        self._style.configure(
            "TCombobox",
            fieldbackground=p["input_bg"],
            background=p["button_bg"],
            foreground=p["input_fg"],
            arrowcolor=p["fg"],
            bordercolor=p["border"],
            lightcolor=p["border"],
            darkcolor=p["border"],
            selectbackground=p["select_bg"],
            selectforeground=p["select_fg"],
        )
        self._style.map(
            "TCombobox",
            fieldbackground=[("readonly", p["input_bg"])],
            foreground=[("readonly", p["input_fg"])],
            selectbackground=[("readonly", p["input_bg"])],
            selectforeground=[("readonly", p["input_fg"])],
        )
        self.root.option_add("*TCombobox*Listbox.background", p["input_bg"])
        self.root.option_add("*TCombobox*Listbox.foreground", p["input_fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", p["select_bg"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", p["select_fg"])

        self._style.configure(
            "TButton",
            background=p["button_bg"],
            foreground=p["fg"],
            bordercolor=p["border"],
            lightcolor=p["border"],
            darkcolor=p["border"],
            focuscolor=p["accent_bg"],
        )
        self._style.map(
            "TButton",
            background=[("active", p["button_active_bg"]), ("pressed", p["button_active_bg"])],
        )
        self._style.configure(
            "TCheckbutton",
            background=p["bg"],
            foreground=p["fg"],
            indicatorbackground=p["input_bg"],
            indicatorcolor=p["input_fg"],
        )
        self._style.map(
            "TCheckbutton",
            background=[("active", p["bg"])],
            indicatorbackground=[("selected", p["accent_bg"]), ("active", p["button_bg"])],
        )
        self._style.configure(
            "Vertical.TScrollbar",
            background=p["button_bg"],
            troughcolor=p["bg"],
            bordercolor=p["border"],
            arrowcolor=p["fg"],
        )
        self._style.map(
            "Vertical.TScrollbar",
            background=[("active", p["button_active_bg"])],
        )

        if hasattr(self, "_theme_btn_var"):
            self._theme_btn_var.set("Light Mode" if self._theme == "dark" else "Dark Mode")
        if hasattr(self, "_status_label"):
            self._status_label.configure(style="Status.TLabel")

        self._apply_window_icon()

    def _on_toggle_theme(self) -> None:
        # Theme is both a visual preference and a small setting worth saving immediately.
        new_theme = "light" if self._theme == "dark" else "dark"
        self._apply_theme(new_theme)
        self._settings = dataclasses.replace(self._settings, gui_theme=new_theme)
        if self._settings.settings_file.is_file():
            update_settings_file(
                self._settings.settings_file,
                {"ScriptSettings": {"GUITheme": new_theme}},
            )
        self._set_status(f"Switched to {new_theme} mode.", is_error=False)

    def _add_tooltip(self, widget: tk.Misc, text: str) -> _ToolTip:
        tip = _ToolTip(widget, text, palette_getter=lambda: get_theme_palette(self._theme))
        self._tooltips.append(tip)
        return tip

    def _build_ui(self) -> None:
        tk = self._tk
        ttk = self._ttk

        # Outer scrollable canvas so the form remains usable on smaller screens.
        outer = ttk.Frame(self.root)
        outer.pack(fill="both", expand=True)

        canvas = tk.Canvas(outer, highlightthickness=0)
        self._canvas = canvas
        v_scroll = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=v_scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        v_scroll.pack(side="right", fill="y")

        main = ttk.Frame(canvas, padding=14)
        window_id = canvas.create_window((0, 0), window=main, anchor="nw")

        main.bind(
            "<Configure>",
            lambda _e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.bind(
            "<Configure>",
            lambda e: canvas.itemconfigure(window_id, width=e.width),
        )
        def _scroll_main_canvas(event: object, units: int) -> None:
            widget = getattr(event, "widget", None)
            if widget is not None and widget.winfo_toplevel() is not self.root:
                return
            if canvas.yview() == (0.0, 1.0):
                return
            canvas.yview_scroll(units, "units")

        # Bind to self.root (not bind_all) so scrolling in modal dialogs stays isolated.
        self.root.bind(
            "<MouseWheel>",
            lambda e: _scroll_main_canvas(
                e, int(-1 * (e.delta / 120 or (1 if e.delta > 0 else -1)))
            ),
            add="+",
        )
        self.root.bind("<Button-4>", lambda e: _scroll_main_canvas(e, -1), add="+")
        self.root.bind("<Button-5>", lambda e: _scroll_main_canvas(e, 1), add="+")

        # 1. Settings file header
        ini_frame = ttk.LabelFrame(main, text="Active Settings (.ini)", padding=10)
        ini_frame.pack(fill="x", pady=(0, 8))
        ini_frame.columnconfigure(0, weight=1)

        self._ini_path_var = tk.StringVar()
        ini_path_lbl = ttk.Label(ini_frame, textvariable=self._ini_path_var)
        ini_path_lbl.grid(row=0, column=0, sticky="w", padx=(0, 8))
        self._add_tooltip(
            ini_path_lbl,
            "Path to the currently loaded .ini settings file. Clicking Finalize Settings updates this file.",
        )
        load_ini_btn = ttk.Button(ini_frame, text="Load .ini...", command=self._on_load_ini)
        load_ini_btn.grid(row=0, column=1, padx=2)
        self._add_tooltip(load_ini_btn, "Open a different .ini settings file and load its values into the form.")

        save_as_btn = ttk.Button(ini_frame, text="Save As...", command=self._on_save_ini_as)
        save_as_btn.grid(row=0, column=2, padx=2)
        self._add_tooltip(
            save_as_btn,
            "Save the current settings to a new .ini file (such as CustomSettingsFile.ini) to keep defaults separate.",
        )

        reload_btn = ttk.Button(ini_frame, text="Reload", command=self._on_reload_ini)
        reload_btn.grid(row=0, column=3, padx=2)
        self._add_tooltip(reload_btn, "Discard unsaved edits in the form and reload values from the active .ini file.")

        self._theme_btn_var = tk.StringVar(
            value="Light Mode" if self._theme == "dark" else "Dark Mode"
        )
        theme_btn = ttk.Button(
            ini_frame,
            textvariable=self._theme_btn_var,
            command=self._on_toggle_theme,
        )
        theme_btn.grid(row=0, column=4, padx=(6, 0))
        self._add_tooltip(
            theme_btn,
            "Toggle the interface between Light Mode and Dark Mode (saved to your .ini settings).",
        )

        # 2. Source CSV & Output ACH files
        files_frame = ttk.LabelFrame(main, text="Payroll Files", padding=10)
        files_frame.pack(fill="x", pady=(0, 8))
        files_frame.columnconfigure(1, weight=1)

        self._vars["csv_filepath"] = tk.StringVar()
        self._vars["output_ach_filepath"] = tk.StringVar()

        csv_tip = (
            "Path to the payroll spreadsheet exported as .csv. Row 1 is skipped as a header; "
            "columns must be EmployeeID, FirstName, LastName, AccountType, RoutingNumber, AccountNumber, Amount."
        )
        csv_lbl = ttk.Label(files_frame, text="Source CSV File:")
        csv_lbl.grid(row=0, column=0, sticky="w", pady=3, padx=(0, 8))
        csv_entry = ttk.Entry(files_frame, textvariable=self._vars["csv_filepath"])
        csv_entry.grid(row=0, column=1, columnspan=2, sticky="ew", pady=3)
        browse_csv_btn = ttk.Button(files_frame, text="Browse CSV...", command=self._browse_csv)
        browse_csv_btn.grid(row=0, column=3, padx=(6, 0), pady=3)
        self._add_tooltip(csv_lbl, csv_tip)
        self._add_tooltip(csv_entry, csv_tip)
        self._add_tooltip(browse_csv_btn, "Browse your computer to select the input payroll .csv file.")

        ach_tip = (
            "Destination filepath (or folder) for the generated .ach NACHA file. "
            "If set to a folder, a timestamped filename is generated automatically."
        )
        ach_lbl = ttk.Label(files_frame, text="Output ACH File:")
        ach_lbl.grid(row=1, column=0, sticky="w", pady=3, padx=(0, 8))
        ach_entry = ttk.Entry(files_frame, textvariable=self._vars["output_ach_filepath"])
        ach_entry.grid(row=1, column=1, sticky="ew", pady=3)
        browse_ach_btn = ttk.Button(files_frame, text="Browse File...", command=self._browse_ach_file)
        browse_ach_btn.grid(row=1, column=2, padx=(6, 0), pady=3)
        out_btns = ttk.Frame(files_frame)
        out_btns.grid(row=1, column=3, padx=(4, 0), pady=3, sticky="e")
        folder_btn = ttk.Button(out_btns, text="Folder...", command=self._browse_ach_folder)
        folder_btn.pack(side="left")
        auto_name_btn = ttk.Button(out_btns, text="Auto Name", command=self._reset_auto_ach_name)
        auto_name_btn.pack(side="left", padx=(4, 0))
        self._add_tooltip(ach_lbl, ach_tip)
        self._add_tooltip(ach_entry, ach_tip)
        self._add_tooltip(browse_ach_btn, "Choose a specific folder and filename for the output .ach file.")
        self._add_tooltip(folder_btn, "Pick an output folder and use an automatic timestamped .ach filename.")
        self._add_tooltip(
            auto_name_btn,
            "Reset the output filename to YYYYMMDDHHMMSS - <CSVName>.ach inside the current output folder.",
        )

        # 3. Bank & Company Settings
        bank_frame = ttk.LabelFrame(main, text="Bank & Company Settings", padding=10)
        bank_frame.pack(fill="x", pady=(0, 8))
        bank_frame.columnconfigure(1, weight=1)
        bank_frame.columnconfigure(3, weight=1)

        bank_tooltips = {
            "payroll_bank_name": "Name of your originating bank placed in the NACHA File Header (up to 23 characters, e.g. JPMORGAN CHASE).",
            "payroll_company_name": "Your company's legal name placed in the NACHA File Header, usually ALL CAPS (up to 23 characters).",
            "payroll_recipient_company_name": "Shorter company name shown on employee bank statements (up to 16 characters, e.g. Acme Corp). Defaults to Company Name if blank.",
            "max_payroll_amount": "Maximum payroll warning limit in dollars. NachaLibre alerts you if total payroll meets or exceeds this bank limit.",
            "payroll_routing_number": "Your originating bank's 9-digit ABA routing number (include any leading zero, e.g. 021000021).",
            "payroll_account_number": "Your company's funding checking account number (numeric, up to 20 digits) that pays out payroll.",
            "payroll_ein": "Company tax EIN / Immediate Origin identifier required by your bank (up to 10 digits; some banks like Chase use 0000000000).",
            "file_id_modifier": "Single character (A-Z or 0-9) used to distinguish multiple ACH files sent on the same day (default: A).",
        }

        bank_fields = (
            ("payroll_bank_name", "Bank Name:", "payroll_company_name", "Company Name:"),
            (
                "payroll_recipient_company_name",
                "Statement Company Name:",
                "max_payroll_amount",
                "Max Payroll Amount ($):",
            ),
            ("payroll_routing_number", "Routing Number (9 digits):", "payroll_account_number", "Account Number:"),
            ("payroll_ein", "Tax EIN (up to 10 digits):", "file_id_modifier", "File ID Modifier:"),
        )
        for row_idx, (left_key, left_lbl, right_key, right_lbl) in enumerate(bank_fields):
            self._vars[left_key] = tk.StringVar()
            self._vars[right_key] = tk.StringVar()

            l_lbl = ttk.Label(bank_frame, text=left_lbl)
            l_lbl.grid(row=row_idx, column=0, sticky="w", pady=3, padx=(0, 8))
            l_entry = ttk.Entry(bank_frame, textvariable=self._vars[left_key])
            l_entry.grid(row=row_idx, column=1, sticky="ew", pady=3, padx=(0, 14))
            self._add_tooltip(l_lbl, bank_tooltips[left_key])
            self._add_tooltip(l_entry, bank_tooltips[left_key])

            r_lbl = ttk.Label(bank_frame, text=right_lbl)
            r_lbl.grid(row=row_idx, column=2, sticky="w", pady=3, padx=(0, 8))
            if right_key == "file_id_modifier":
                choices = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
                r_widget: tk.Misc = ttk.Combobox(
                    bank_frame,
                    textvariable=self._vars[right_key],
                    values=choices,
                    width=6,
                    state="readonly",
                )
                r_widget.grid(row=row_idx, column=3, sticky="w", pady=3)
            else:
                r_widget = ttk.Entry(bank_frame, textvariable=self._vars[right_key])
                r_widget.grid(row=row_idx, column=3, sticky="ew", pady=3)
            self._add_tooltip(r_lbl, bank_tooltips[right_key])
            self._add_tooltip(r_widget, bank_tooltips[right_key])

        # 4. Schedule & Calendar Selection Dates
        dates_frame = ttk.LabelFrame(main, text="Schedule & Calendar Dates (YYYY-MM-DD)", padding=10)
        dates_frame.pack(fill="x", pady=(0, 8))
        dates_frame.columnconfigure(3, weight=1)

        date_rows = (
            (
                "pay_period_begin",
                "Pay Period Start Date:",
                "First day of the payroll period (YYYY-MM-DD). Saved to .ini as an offset in days from today.",
            ),
            (
                "pay_period_end",
                "Pay Period End Date:",
                "Last day of the payroll period (YYYY-MM-DD). Saved to .ini as an offset in days from today.",
            ),
            (
                "payday",
                "Payday Date:",
                "Descriptive payday written into the NACHA Batch Header (YYYY-MM-DD). Saved to .ini as an offset in days from today.",
            ),
            (
                "transaction_date",
                "Transaction Settlement Date:",
                "Effective Entry Date when the bank settles ACH funds into employee accounts (YYYY-MM-DD). Saved as a day offset from today.",
            ),
        )
        for row_idx, (key, label_text, tip_text) in enumerate(date_rows):
            var = tk.StringVar()
            self._vars[key] = var
            d_lbl = ttk.Label(dates_frame, text=label_text)
            d_lbl.grid(row=row_idx, column=0, sticky="w", pady=3, padx=(0, 8))
            d_entry = ttk.Entry(dates_frame, textvariable=var, width=14)
            d_entry.grid(row=row_idx, column=1, sticky="w", pady=3)
            cal_btn = ttk.Button(
                dates_frame,
                text="Calendar...",
                command=lambda k=key, l=label_text: self._open_calendar_for(k, l),
            )
            cal_btn.grid(row=row_idx, column=2, padx=(6, 10), pady=3)

            self._add_tooltip(d_lbl, tip_text)
            self._add_tooltip(d_entry, tip_text)
            self._add_tooltip(cal_btn, f"Open a calendar popup to pick the {label_text.rstrip(':')}.")

            hint_lbl = ttk.Label(dates_frame, text="")
            hint_lbl.grid(row=row_idx, column=3, sticky="w", pady=3)
            self._date_hint_labels[key] = hint_lbl
            self._add_tooltip(hint_lbl, "Calculated day of week and day offset relative to today's date.")
            var.trace_add("write", lambda *_args, k=key: self._refresh_date_hint(k))

        # 5. Options & Status
        options_frame = ttk.Frame(main)
        options_frame.pack(fill="x", pady=(0, 8))
        dry_run_chk = ttk.Checkbutton(
            options_frame,
            text="Dry Run (validate CSV and build NACHA in memory without writing .ach or log files)",
            variable=self._dry_run_var,
        )
        dry_run_chk.pack(anchor="w")
        self._add_tooltip(
            dry_run_chk,
            "Test your settings and CSV file without writing any .ach file or ScriptLog entries to disk.",
        )

        self._status_var = tk.StringVar()
        self._status_label = ttk.Label(
            main,
            textvariable=self._status_var,
            style="Status.TLabel",
            wraplength=700,
            justify="left",
        )
        self._status_label.pack(fill="x", pady=(0, 10))

        # 6. Action Buttons
        actions = ttk.Frame(main)
        actions.pack(fill="x")

        finalize_btn = ttk.Button(actions, text="Finalize Settings", command=self._on_finalize_settings)
        finalize_btn.pack(side="left")
        self._add_tooltip(
            finalize_btn,
            "Validate the fields above, save them to the active .ini file, and view a summary of your finalized settings.",
        )

        convert_btn = ttk.Button(
            actions,
            text="Run CSV to ACH Conversion",
            command=self._on_run_conversion,
        )
        convert_btn.pack(side="left", padx=(8, 0))
        self._add_tooltip(
            convert_btn,
            "Validate settings and the CSV file, confirm a summary of chosen settings and totals, and create the .ach file.",
        )

        close_btn = ttk.Button(actions, text="Close", command=self.root.destroy)
        close_btn.pack(side="right")
        self._add_tooltip(close_btn, "Close the NachaLibre window without running a conversion.")

    def _load_form_from_settings(self, settings: Settings) -> None:
        # Reset every form widget from a Settings object and refresh derived date hints.
        self._settings = settings
        self._apply_theme(settings.gui_theme)
        self._ini_path_var.set(str(settings.settings_file))
        form = form_data_from_settings(settings, today=self._today, now=self._launch_now)
        for field in dataclasses.fields(GuiFormData):
            val = getattr(form, field.name)
            if field.name == "dry_run":
                self._dry_run_var.set(bool(val))
            elif field.name in self._vars:
                self._vars[field.name].set(str(val))
        for key in self._date_hint_labels:
            self._refresh_date_hint(key)
        self._last_auto_output = form.output_ach_filepath

    def _collect_form_data(self) -> GuiFormData:
        # Snapshot the current Tkinter widget values into one immutable data object.
        return GuiFormData(
            csv_filepath=self._vars["csv_filepath"].get(),
            output_ach_filepath=self._vars["output_ach_filepath"].get(),
            max_payroll_amount=self._vars["max_payroll_amount"].get(),
            payroll_bank_name=self._vars["payroll_bank_name"].get(),
            payroll_company_name=self._vars["payroll_company_name"].get(),
            payroll_recipient_company_name=self._vars["payroll_recipient_company_name"].get(),
            payroll_routing_number=self._vars["payroll_routing_number"].get(),
            payroll_account_number=self._vars["payroll_account_number"].get(),
            payroll_ein=self._vars["payroll_ein"].get(),
            pay_period_begin=self._vars["pay_period_begin"].get(),
            pay_period_end=self._vars["pay_period_end"].get(),
            payday=self._vars["payday"].get(),
            transaction_date=self._vars["transaction_date"].get(),
            file_id_modifier=self._vars["file_id_modifier"].get(),
            dry_run=self._dry_run_var.get(),
        )

    def _refresh_date_hint(self, key: str) -> None:
        hint = format_date_hint(self._vars[key].get(), self._today)
        self._date_hint_labels[key].configure(text=hint)

    def _set_status(self, message: str, *, is_error: bool) -> None:
        self._status_is_error = is_error
        self._status_var.set(message)
        p = get_theme_palette(self._theme)
        self._style.configure(
            "Status.TLabel",
            background=p["bg"],
            foreground=p["error_fg"] if is_error else p["status_fg"],
        )

    def _open_calendar_for(self, key: str, label_text: str) -> None:
        raw = self._vars[key].get()
        try:
            initial = parse_gui_date(raw, label_text)
        except ValueError:
            initial = self._today

        _CalendarPickerDialog(
            self.root,
            title=f"Select {label_text.rstrip(':')}",
            initial_date=initial,
            today=self._today,
            on_select=lambda chosen: self._vars[key].set(chosen.isoformat()),
            palette=get_theme_palette(self._theme),
        )

    def _browse_csv(self) -> None:
        # Choosing a new CSV may invalidate the old automatic output name; update it once.
        current = Path(self._vars["csv_filepath"].get().strip() or str(self._settings.csv_folder))
        initial_dir = current.parent if current.is_file() else (current if current.is_dir() else self._base_dir)
        selected = self._filedialog.askopenfilename(
            parent=self.root,
            title="Select Source Payroll CSV File",
            initialdir=str(initial_dir),
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if selected:
            self._vars["csv_filepath"].set(selected)
            current_out = self._vars["output_ach_filepath"].get().strip()
            if not current_out or current_out == self._last_auto_output:
                folder = Path(current_out).parent if current_out else self._settings.nacha_folder
                auto_out = str(build_default_ach_path(folder, Path(selected), datetime.now()))
                self._vars["output_ach_filepath"].set(auto_out)
                self._last_auto_output = auto_out

    def _browse_ach_file(self) -> None:
        current = Path(self._vars["output_ach_filepath"].get().strip() or str(self._settings.nacha_folder))
        initial_dir = current.parent if not current.is_dir() else current
        initial_file = current.name if not current.is_dir() else ""
        selected = self._filedialog.asksaveasfilename(
            parent=self.root,
            title="Select Output ACH File",
            initialdir=str(initial_dir),
            initialfile=initial_file,
            defaultextension=".ach",
            filetypes=[("NACHA ACH files", "*.ach"), ("All files", "*.*")],
        )
        if selected:
            self._vars["output_ach_filepath"].set(selected)

    def _browse_ach_folder(self) -> None:
        current = Path(self._vars["output_ach_filepath"].get().strip() or str(self._settings.nacha_folder))
        initial_dir = current if current.is_dir() else current.parent
        selected = self._filedialog.askdirectory(
            parent=self.root,
            title="Select Output ACH Folder",
            initialdir=str(initial_dir),
        )
        if selected:
            csv_raw = self._vars["csv_filepath"].get().strip()
            csv_path = Path(csv_raw) if csv_raw else self._settings.csv_path
            out_path = str(build_default_ach_path(Path(selected), csv_path, datetime.now()))
            self._vars["output_ach_filepath"].set(out_path)
            self._last_auto_output = out_path

    def _reset_auto_ach_name(self) -> None:
        current = Path(self._vars["output_ach_filepath"].get().strip() or str(self._settings.nacha_folder))
        folder = current if current.is_dir() else current.parent
        csv_raw = self._vars["csv_filepath"].get().strip()
        csv_path = Path(csv_raw) if csv_raw else self._settings.csv_path
        out_path = str(build_default_ach_path(folder, csv_path, datetime.now()))
        self._vars["output_ach_filepath"].set(out_path)
        self._last_auto_output = out_path

    def _on_load_ini(self) -> None:
        # Loading another INI replaces the active settings and immediately repopulates the form.
        selected = self._filedialog.askopenfilename(
            parent=self.root,
            title="Load INI Settings File",
            initialdir=str(self._settings.settings_file.parent),
            filetypes=[("INI files", "*.ini"), ("All files", "*.*")],
        )
        if not selected:
            return
        try:
            loaded = load_settings(config_path=Path(selected), base_dir=self._base_dir)
        except (FileNotFoundError, ValueError) as exc:
            self._messagebox.showerror("Error Loading Settings", str(exc), parent=self.root)
            return
        self._load_form_from_settings(loaded)
        self._set_status(f"Loaded settings from {loaded.settings_file}.", is_error=False)

    def _on_save_ini_as(self) -> None:
        try:
            state, warnings = validate_form_data(
                self._collect_form_data(),
                self._settings,
                today=self._today,
                now=datetime.now(),
                base_dir=self._base_dir,
                require_existing_csv=False,
            )
        except ValueError as exc:
            self._set_status("Please fix the validation errors before saving.", is_error=True)
            self._messagebox.showerror("Invalid Settings", str(exc), parent=self.root)
            return

        default_name = (
            "CustomSettingsFile.ini"
            if self._settings.settings_file.name == DEFAULT_SETTINGS_PATH.name
            else self._settings.settings_file.name
        )
        selected = self._filedialog.asksaveasfilename(
            parent=self.root,
            title="Save Settings INI File As",
            initialdir=str(self._settings.settings_file.parent),
            initialfile=default_name,
            defaultextension=".ini",
            filetypes=[("INI files", "*.ini"), ("All files", "*.*")],
        )
        if not selected:
            return

        saved = save_settings(state.settings, target_path=Path(selected), base_dir=self._base_dir)
        self._settings = saved
        self._ini_path_var.set(str(saved.settings_file))
        self._set_status(f"Finalized and saved settings to {saved.settings_file}.", is_error=False)

        _SummaryDialog(
            self.root,
            title="Settings Finalized",
            heading=f"Settings saved to {saved.settings_file.name}",
            summary_text=format_settings_summary(state, warnings=warnings, saved_to=saved.settings_file),
            confirm_label="OK",
            palette=get_theme_palette(self._theme),
        )

    def _on_reload_ini(self) -> None:
        try:
            loaded = load_settings(config_path=self._settings.settings_file, base_dir=self._base_dir)
        except (FileNotFoundError, ValueError) as exc:
            self._messagebox.showerror("Error Reloading Settings", str(exc), parent=self.root)
            return
        self._load_form_from_settings(loaded)
        self._set_status(f"Reloaded settings from {loaded.settings_file}.", is_error=False)

    def _on_finalize_settings(self) -> None:
        try:
            state, warnings = validate_form_data(
                self._collect_form_data(),
                self._settings,
                today=self._today,
                now=datetime.now(),
                base_dir=self._base_dir,
                require_existing_csv=False,
            )
        except ValueError as exc:
            self._set_status("Settings validation failed.", is_error=True)
            self._messagebox.showerror("Invalid Settings", str(exc), parent=self.root)
            return

        saved = save_settings(state.settings, base_dir=self._base_dir)
        self._settings = saved
        self._ini_path_var.set(str(saved.settings_file))
        self._set_status(f"Settings finalized and saved to {saved.settings_file}.", is_error=False)

        _SummaryDialog(
            self.root,
            title="Settings Finalized",
            heading=f"Settings finalized and saved to {saved.settings_file.name}",
            summary_text=format_settings_summary(state, warnings=warnings, saved_to=saved.settings_file),
            confirm_label="OK",
            palette=get_theme_palette(self._theme),
        )

    def _on_run_conversion(self) -> None:
        # Validate fields and CSV first, build in memory, then ask for confirmation.
        run_now = datetime.now()
        try:
            state, warnings = validate_form_data(
                self._collect_form_data(),
                self._settings,
                today=self._today,
                now=run_now,
                base_dir=self._base_dir,
                require_existing_csv=True,
            )
            entries: list[PayrollEntry] = read_csv_file(state.csv_path)
            result: NachaBuildResult = build_nacha_file(
                entries,
                state.settings,
                now=run_now,
                payday_override=state.payday,
                effective_date_override=state.transaction_date,
                file_id_modifier=state.file_id_modifier,
            )
        except (FileNotFoundError, CSVValidationError, NachaValidationError, ValueError) as exc:
            self._set_status("Conversion validation failed.", is_error=True)
            self._messagebox.showerror("Cannot Run Conversion", str(exc), parent=self.root)
            return

        save_ini_var = self._tk.BooleanVar(value=True)
        confirm_dialog = _SummaryDialog(
            self.root,
            title="Confirm Settings & Run Conversion",
            heading="Review chosen settings and payroll totals before generating the ACH file:",
            summary_text=format_settings_summary(state, warnings=warnings, result=result),
            confirm_label="Dry Run" if state.dry_run else "Generate ACH File",
            cancel_label="Cancel",
            save_ini_var=save_ini_var,
            save_ini_label=f"Save these settings to {state.settings.settings_file.name}",
            palette=get_theme_palette(self._theme),
        )
        if not confirm_dialog.confirmed:
            self._set_status("Conversion cancelled.", is_error=False)
            return

        outcome = execute_gui_conversion(
            state,
            result,
            warnings=warnings,
            save_to_ini=save_ini_var.get(),
            launch_time=self._launch_now,
            base_dir=self._base_dir,
        )
        self._settings = outcome.settings
        self._ini_path_var.set(str(self._settings.settings_file))
        written_output = outcome.written_output

        if state.dry_run:
            self._set_status(
                f"Dry run complete: {result.entry_count} entries (${result.total_credit_dollars:,.2f}). No files written.",
                is_error=False,
            )
            heading = "Dry Run Successful (no .ach file written)"
        else:
            self._set_status(
                f"Generated {written_output} ({result.entry_count} entries, ${result.total_credit_dollars:,.2f}).",
                is_error=False,
            )
            heading = f"ACH File Created: {written_output.name if written_output else ''}"

        _SummaryDialog(
            self.root,
            title="Conversion Complete",
            heading=heading,
            summary_text=outcome.completion_summary,
            confirm_label="Done",
            extra_folder_to_open=written_output.parent if written_output else None,
            palette=get_theme_palette(self._theme),
        )

    def run(self) -> int:
        self.root.mainloop()
        return 0


def launch_gui(
    settings: Settings,
    *,
    now: datetime | None = None,
    base_dir: Path | None = None,
) -> int:
    # Launch the NachaLibre Tkinter GUI with "settings" loaded.
    tk, _, _, _ = _import_tk()
    try:
        app = NachaLibreApp(settings, now=now, base_dir=base_dir)
    except tk.TclError as exc:  # pragma: no cover - environment-dependent
        raise TkUnavailableError(f"Could not open graphical display: {exc}") from exc
    return app.run()


def main(config_path: Path | None = None) -> int:
    # Direct entrypoint for launching the GUI.
    now = datetime.now()
    try:
        settings = load_settings(config_path=config_path)
    except (FileNotFoundError, ValueError) as exc:
        sys.stderr.write(f"Error loading settings: {exc}\n")
        return 1

    try:
        return launch_gui(settings, now=now)
    except TkUnavailableError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1
