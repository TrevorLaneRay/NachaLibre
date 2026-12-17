# Command-line interface for NachaLibre.

from __future__ import annotations

import argparse
import dataclasses
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Sequence, TextIO

from . import __author__, __version__
from .config import (
    DEFAULT_SETTINGS_PATH,
    Settings,
    load_settings,
    update_transaction_offsets,
    write_default_settings_file,
)
from .csv_reader import CSVValidationError, read_csv_file
from .gui import TkUnavailableError, launch_gui
from .logger import EventLogger
from .nacha import NachaValidationError, build_nacha_file


def _parse_iso_date(raw: str) -> date:
    # Allow argparse to reject malformed date flags with a friendly YYYY-MM-DD message.
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected YYYY-MM-DD date, got {raw!r}") from exc


def build_parser() -> argparse.ArgumentParser:
    # Create the CLI argument parser.
    parser = argparse.ArgumentParser(
        prog="nachalibre",
        description="Convert a payroll CSV file into a 94-character NACHA (.ach) file.",
    )
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        default=None,
        help=f"Path to INI settings file (default: {DEFAULT_SETTINGS_PATH} or its SettingsFileLocation).",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=None,
        help="Path to input payroll CSV file (overrides CSVFileFolderName/CSVFileName in INI).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output .ach file path or output directory (overrides NachaFileFolderName in INI).",
    )
    parser.add_argument(
        "--payday",
        type=_parse_iso_date,
        default=None,
        help="Override descriptive payday (YYYY-MM-DD).",
    )
    parser.add_argument(
        "--effective-date",
        type=_parse_iso_date,
        default=None,
        help="Override effective entry date (YYYY-MM-DD).",
    )
    parser.add_argument(
        "--file-id",
        default="A",
        help="Single uppercase A-Z or 0-9 File ID Modifier for the File Header (default: A).",
    )
    parser.add_argument(
        "--init-config",
        action="store_true",
        help=f"Create {DEFAULT_SETTINGS_PATH} with default values if missing and exit.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate CSV and build NACHA output in memory without writing .ach or log files.",
    )
    parser.add_argument(
        "--strict-limit",
        action="store_true",
        help="Abort with a non-zero exit code if total payroll meets or exceeds MaxPayrollAmount.",
    )
    parser.add_argument(
        "--stdout",
        action="store_true",
        help="Write the generated NACHA file content to stdout.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress informational summary output.",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Accept configured transaction dates without prompting.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--gui",
        action="store_true",
        help="Launch the Tkinter GUI (default when no CLI conversion flags are passed).",
    )
    mode_group.add_argument(
        "--cli",
        action="store_true",
        help="Run in command-line mode instead of launching the GUI.",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"NachaLibre {__version__} ({__author__})",
    )
    return parser


def _resolve_output_path(
    output_arg: Path | None,
    settings: Settings,
    csv_path: Path,
    now: datetime,
) -> Path:
    # Turn --output into a complete filename or timestamped file in an output directory.
    default_filename = f"{now:%Y%m%d%H%M%S} - {csv_path.stem}.ach"
    if output_arg is None:
        return settings.nacha_folder / default_filename

    if output_arg.is_dir() or str(output_arg).endswith(("/", "\\")):
        return output_arg / default_filename

    return output_arg


def _format_summary(
    *,
    csv_path: Path,
    output_path: Path | None,
    settings: Settings,
    entry_count: int,
    line_count: int,
    block_count: int,
    total_credit_dollars: str,
    pay_period_begin: date,
    pay_period_end: date,
    payday: date,
    effective_entry_date: date,
    dry_run: bool,
) -> str:
    # Format the conversion summary shared by terminal output and event logs.
    dest_line = "(dry-run; not written)" if dry_run or output_path is None else str(output_path)
    return (
        f"{entry_count} entries processed.\n"
        f"Pay Period: {pay_period_begin:%b %d}-{pay_period_end:%b %d}\n"
        f"Total Amount: ${total_credit_dollars}\n"
        f"Payday: {payday:%b %d}\n"
        f"Transaction Date: {effective_entry_date:%b %d}\n"
        f"Source Account: {settings.payroll_account_number}\n"
        f"Source Routing: {settings.payroll_routing_number}\n"
        f"Lines: {line_count} ({block_count} block(s))\n"
        f"Input File: {csv_path}\n"
        f"Output File: {dest_line}"
    )


def _format_offset(days: int) -> str:
    # Render a day offset with an explicit plus sign for future dates.
    sign = "+" if days >= 0 else ""
    return f"{sign}{days}d"


def _format_date_summary_block(
    *,
    begin_date: date,
    end_date: date,
    payday_date: date,
    tx_date: date,
    today: date,
) -> str:
    rows = (
        ("Pay Period Begin", begin_date),
        ("Pay Period End  ", end_date),
        ("Payday          ", payday_date),
        ("Transaction Date", tx_date),
    )
    lines = []
    for label, dt in rows:
        offset = (dt - today).days
        lines.append(f"  {label} : {dt:%Y%m%d} ({dt:%b %d, %Y}, offset {_format_offset(offset)})")
    return "\n".join(lines)


def _read_prompt_line(prompt: str, stream: TextIO) -> str:
    # Read one terminal answer and translate end-of-input into an explicit cancellation.
    stream.write(prompt)
    stream.flush()
    raw = sys.stdin.readline()
    if raw == "":
        raise EOFError("End of input")
    return raw.strip()


def _prompt_yyyymmdd(label: str, current: date, stream: TextIO) -> date:
    # Prompt repeatedly until the user enters a valid YYYYMMDD date or keeps the current value.
    while True:
        raw = _read_prompt_line(f"  {label} [{current:%Y%m%d}]: ", stream)
        if raw == "":
            return current
        if len(raw) == 8 and raw.isdigit():
            try:
                return datetime.strptime(raw, "%Y%m%d").date()
            except ValueError:
                pass
        print(
            "  Invalid date. Enter 8 digits in YYYYMMDD format (e.g. 20261207), "
            "or press Enter to keep current.",
            file=stream,
        )


def _confirm_or_update_transaction_dates(
    settings: Settings,
    *,
    today: date,
    payday_override: date | None,
    effective_date_override: date | None,
    dry_run: bool,
    stream: TextIO,
    logger: EventLogger,
) -> tuple[Settings, date | None, date | None]:
    # Prompt to confirm or interactively update transaction dates and INI offsets.
    begin_date = today + timedelta(days=settings.pay_period_begin_offset)
    end_date = today + timedelta(days=settings.pay_period_end_offset)
    payday_date = payday_override or (today + timedelta(days=settings.payday_offset))
    tx_date = effective_date_override or (today + timedelta(days=settings.transaction_day_offset))

    print(f"\nCurrent transaction dates (today: {today:%Y%m%d} / {today:%b %d, %Y}):", file=stream)
    print(
        _format_date_summary_block(
            begin_date=begin_date,
            end_date=end_date,
            payday_date=payday_date,
            tx_date=tx_date,
            today=today,
        ),
        file=stream,
    )

    while True:
        ans = _read_prompt_line("Are these dates correct? [Y/n]: ", stream).lower()
        if ans in ("", "y", "yes"):
            return settings, payday_override, effective_date_override
        if ans in ("n", "no"):
            break
        print("Please answer 'y' or 'n'.", file=stream)

    new_begin = begin_date
    new_end = end_date
    new_payday = payday_date
    new_tx = tx_date

    while True:
        print("\nEnter new dates in YYYYMMDD format (press Enter to keep current):", file=stream)
        new_begin = _prompt_yyyymmdd("Pay Period Begin", new_begin, stream)
        new_end = _prompt_yyyymmdd("Pay Period End  ", new_end, stream)
        new_payday = _prompt_yyyymmdd("Payday          ", new_payday, stream)
        new_tx = _prompt_yyyymmdd("Transaction Date", new_tx, stream)

        new_begin_offset = (new_begin - today).days
        new_end_offset = (new_end - today).days
        new_payday_offset = (new_payday - today).days
        new_tx_offset = (new_tx - today).days

        print("\nUpdated transaction dates and offsets:", file=stream)
        print(
            _format_date_summary_block(
                begin_date=new_begin,
                end_date=new_end,
                payday_date=new_payday,
                tx_date=new_tx,
                today=today,
            ),
            file=stream,
        )
        if new_end < new_begin:
            print("Warning: Pay Period End is earlier than Pay Period Begin.", file=stream)

        if dry_run:
            confirm_prompt = (
                f"[dry-run] Use these dates without saving to {settings.settings_file.name}? "
                "[Y/n(re-enter)/c(ancel)]: "
            )
        else:
            confirm_prompt = (
                f"Save these offsets to {settings.settings_file.name} and continue? "
                "[Y/n(re-enter)/c(ancel)]: "
            )

        while True:
            confirm = _read_prompt_line(confirm_prompt, stream).lower()
            if confirm in ("", "y", "yes"):
                if not dry_run:
                    update_transaction_offsets(
                        settings.settings_file,
                        pay_period_begin_offset=new_begin_offset,
                        pay_period_end_offset=new_end_offset,
                        payday_offset=new_payday_offset,
                        transaction_day_offset=new_tx_offset,
                    )
                    logger.log(
                        "Event",
                        f"Updated transaction offsets in {settings.settings_file}: "
                        f"PayPeriodBeginOffset={new_begin_offset}, "
                        f"PayPeriodEndOffset={new_end_offset}, "
                        f"PayDayOffset={new_payday_offset}, "
                        f"TransactionDayOffset={new_tx_offset}",
                    )
                    print(f"Saved updated offsets to {settings.settings_file}.", file=stream)

                updated_settings = dataclasses.replace(
                    settings,
                    pay_period_begin_offset=new_begin_offset,
                    pay_period_end_offset=new_end_offset,
                    payday_offset=new_payday_offset,
                    transaction_day_offset=new_tx_offset,
                )
                next_payday_override = None if new_payday != payday_date else payday_override
                next_tx_override = None if new_tx != tx_date else effective_date_override
                return updated_settings, next_payday_override, next_tx_override
            if confirm in ("n", "no"):
                break
            if confirm in ("c", "cancel", "q", "quit"):
                raise InterruptedError("Cancelled by user.")
            print("Please answer 'y' (confirm), 'n' (re-enter dates), or 'c' (cancel).", file=stream)


def main(argv: Sequence[str] | None = None) -> int:
    # CLI entrypoint.
    parser = build_parser()
    args = parser.parse_args(argv)
    now = datetime.now()

    if args.init_config:
        target = args.config or DEFAULT_SETTINGS_PATH
        if target.exists():
            if not args.quiet:
                print(f"Settings file already exists: {target}")
            return 0
        write_default_settings_file(target, now=now)
        if not args.quiet:
            print(
                f"Created default settings file at {target}.\n"
                "Review and update bank/payroll settings before generating a production ACH file."
            )
        return 0

    try:
        settings = load_settings(config_path=args.config)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error loading settings: {exc}", file=sys.stderr)
        return 1

    # Conversion flags take precedence over the default GUI launch. Merely setting a display mode or quiet/output preference still counts as CLI usage.
    has_cli_flags = any(
        (
            args.cli,
            args.csv is not None,
            args.output is not None,
            args.payday is not None,
            args.effective_date is not None,
            args.file_id != "A",
            args.dry_run,
            args.strict_limit,
            args.stdout,
            args.quiet,
            args.yes,
        )
    )
    if args.gui or not has_cli_flags:
        try:
            return launch_gui(settings, now=now)
        except TkUnavailableError as exc:
            if args.gui:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            print(f"Note: {exc} Falling back to CLI mode.", file=sys.stderr)

    if settings.newly_created and args.csv is None and not args.dry_run:
        print(
            f"No settings file was found, so a default one was created at {settings.settings_file}.\n"
            "Review and update it (or create a custom copy referenced by SettingsFileLocation), "
            "then run nachalibre again."
        )
        return 0

    logger = EventLogger(settings.script_log_file, launch_time=now, enabled=not args.dry_run)
    logger.log(
        "Event",
        f"Script launched. Version: {__version__}. Author: {__author__}.\n"
        f"Settings loaded from file: {settings.settings_file}",
    )

    # Command-line paths override settings paths; otherwise use the configured CSV.
    csv_path = args.csv if args.csv is not None else settings.csv_path
    payday_override = args.payday
    effective_date_override = args.effective_date
    prompt_stream = sys.stderr if args.stdout else sys.stdout

    try:
        entries = read_csv_file(csv_path)
        logger.log("Event", f"CSV successfully processed.\nFile: {csv_path}\nEntries: {len(entries)}")
        if not args.yes and not args.quiet and sys.stdin is not None and sys.stdin.isatty():
            settings, payday_override, effective_date_override = _confirm_or_update_transaction_dates(
                settings,
                today=now.date(),
                payday_override=payday_override,
                effective_date_override=effective_date_override,
                dry_run=args.dry_run,
                stream=prompt_stream,
                logger=logger,
            )
        result = build_nacha_file(
            entries,
            settings,
            now=now,
            payday_override=payday_override,
            effective_date_override=effective_date_override,
            file_id_modifier=args.file_id.upper(),
        )
    except (EOFError, InterruptedError, KeyboardInterrupt):
        print("\nCancelled by user.", file=sys.stderr)
        return 1
    except (FileNotFoundError, CSVValidationError, NachaValidationError) as exc:
        logger.log("Error", str(exc))
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if result.exceeds_max_payroll:
        warning_msg = (
            f"Max Payroll Amount Exceeded.\n"
            f"Payroll: ${result.total_credit_dollars:.2f}\n"
            f"Payroll Limit: ${settings.max_payroll_amount:.2f}\n"
            "If this is a bank-imposed limit, this NACHA file may be rejected."
        )
        logger.log("Error" if args.strict_limit else "Warning", warning_msg)
        print(f"Warning: {warning_msg}", file=sys.stderr)
        if args.strict_limit:
            return 1

    output_path: Path | None = None
    if not args.dry_run:
        output_path = _resolve_output_path(args.output, settings, csv_path, now)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(result.content, encoding="ascii", newline="\n")

    summary = _format_summary(
        csv_path=csv_path,
        output_path=output_path,
        settings=settings,
        entry_count=result.entry_count,
        line_count=result.line_count,
        block_count=result.block_count,
        total_credit_dollars=f"{result.total_credit_dollars:.2f}",
        pay_period_begin=result.pay_period_begin,
        pay_period_end=result.pay_period_end,
        payday=result.payday,
        effective_entry_date=result.effective_entry_date,
        dry_run=args.dry_run,
    )
    logger.log("Notice", summary)

    if args.stdout:
        print(result.content)
    if not args.quiet:
        out_stream = sys.stderr if args.stdout else sys.stdout
        print(summary, file=out_stream)

    return 0
