"""Settings loading and default INI generation for NachaLibre."""

from __future__ import annotations

import codecs
import configparser
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

DEFAULT_SETTINGS_PATH = Path("ScriptFiles") / "DefaultSettingsFile.ini"
SCRIPT_VERSION = "2.0.0a"
SCRIPT_AUTHOR = "TrevorLaneRay"


def _decode_text_with_meta(raw: bytes) -> tuple[str, str, bytes]:
    """Decode bytes and return ``(text, encoding_name, bom_bytes)``."""
    if raw.startswith(codecs.BOM_UTF16_LE):
        return raw[len(codecs.BOM_UTF16_LE) :].decode("utf-16-le"), "utf-16-le", codecs.BOM_UTF16_LE
    if raw.startswith(codecs.BOM_UTF16_BE):
        return raw[len(codecs.BOM_UTF16_BE) :].decode("utf-16-be"), "utf-16-be", codecs.BOM_UTF16_BE
    if raw.startswith(codecs.BOM_UTF8):
        return raw[len(codecs.BOM_UTF8) :].decode("utf-8"), "utf-8", codecs.BOM_UTF8
    try:
        return raw.decode("utf-8"), "utf-8", b""
    except UnicodeDecodeError:
        return raw.decode("cp1252"), "cp1252", b""


def read_text_auto(path: Path) -> str:
    """Read a text file supporting UTF-8, UTF-16 (Windows INI/Excel), and CP1252."""
    text, _, _ = _decode_text_with_meta(path.read_bytes())
    return text


def normalize_ini_path(raw_path: str) -> Path:
    """Convert a Windows- or POSIX-style relative path string into a local Path."""
    cleaned = raw_path.strip().replace("\\", "/")
    return Path(cleaned)


@dataclass(frozen=True)
class Settings:
    """Resolved application configuration loaded from an INI settings file."""

    settings_file: Path
    newly_created: bool
    settings_timestamp: str
    settings_version: str
    settings_author: str
    script_log_file: Path
    csv_folder: Path
    csv_filename: str
    nacha_folder: Path
    nacha_filename: str
    audit_log_folder: Path
    audit_log_filename: str
    max_payroll_amount: Decimal
    payroll_bank_name: str
    payroll_company_name: str
    payroll_recipient_company_name: str
    payroll_routing_number: str
    payroll_account_number: str
    payroll_ein: str
    pay_period_begin_offset: int
    pay_period_end_offset: int
    payday_offset: int
    transaction_day_offset: int

    @property
    def csv_path(self) -> Path:
        """Full path to the configured input CSV file."""
        return self.csv_folder / self.csv_filename


def _default_ini_sections(now: datetime | None = None) -> dict[str, dict[str, str]]:
    timestamp = (now or datetime.now()).strftime("%Y%m%d%H%M%S")
    return {
        "SettingsInfo": {
            "SettingsFileCreationTimestamp": timestamp,
            "SettingsFileCreationVersion": SCRIPT_VERSION,
            "SettingsFileCreationAuthor": SCRIPT_AUTHOR,
        },
        "ScriptSettings": {
            "SettingsFileLocation": "ScriptFiles\\CustomSettingsFile.ini",
            "ScriptLogFileLocation": "ScriptLogs\\ScriptLog.log",
        },
        "PayrollSettings": {
            "CSVFileFolderName": "SourceCSVs",
            "CSVFileName": "SampleCSV.csv",
            "NachaFileFolderName": "NachaOutput",
            "NachaFileName": "NachaFile",
            "AuditLogFileFolderName": "AuditLogs",
            "AuditLogFileName": "AuditLog",
        },
        "BankSettings": {
            "MaxPayrollAmount": "500000",
            "PayrollBankName": "BANK NAME",
            "PayrollCompanyName": "COMPANY NAME",
            "PayrollRecipientCompanyName": "Company Name",
            "PayrollRoutingNumber": "000000000",
            "PayrollAccountNumber": "000000000000",
            "PayrollEIN": "0000000000",
        },
        "TransactionSettings": {
            "PayPeriodBeginOffset": "-15",
            "PayPeriodEndOffset": "-2",
            "PayDayOffset": "1",
            "TransactionDayOffset": "1",
        },
    }


def write_default_settings_file(path: Path, now: datetime | None = None) -> None:
    """Create a default INI settings file at ``path``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # preserve PascalCase key names
    for section, values in _default_ini_sections(now).items():
        parser[section] = values
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        parser.write(handle, space_around_delimiters=False)


def _read_ini(path: Path) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read_string(read_text_auto(path), source=str(path))
    return parser


def _parse_int(value: str, key: str) -> int:
    try:
        return int(value.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid integer for setting '{key}': {value!r}") from exc


def _parse_decimal(value: str, key: str) -> Decimal:
    cleaned = value.strip().replace("$", "").replace(",", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal amount for setting '{key}': {value!r}") from exc


def load_settings(
    config_path: Path | None = None,
    base_dir: Path | None = None,
) -> Settings:
    """Load settings from ``config_path`` or resolve Default/Custom INI files.

    Mirrors ``LoadSettingsFile.ahk``:
    - If ``config_path`` is provided, loads directly from it (erroring if missing).
    - Otherwise looks for ``ScriptFiles/DefaultSettingsFile.ini`` relative to ``base_dir``.
      If missing, creates it with defaults and sets ``newly_created=True``.
    - If ``DefaultSettingsFile.ini`` specifies a different ``SettingsFileLocation`` that
      exists on disk, loads from that custom INI file instead.
    """
    root = base_dir or Path.cwd()
    defaults = _default_ini_sections()

    def resolve(rel_or_abs: Path) -> Path:
        return rel_or_abs if rel_or_abs.is_absolute() else root / rel_or_abs

    newly_created = False
    if config_path is not None:
        active_path = resolve(config_path)
        if not active_path.is_file():
            raise FileNotFoundError(f"Settings file not found: {active_path}")
    else:
        default_path = resolve(DEFAULT_SETTINGS_PATH)
        if not default_path.exists():
            write_default_settings_file(default_path)
            newly_created = True
            active_path = default_path
        else:
            default_parser = _read_ini(default_path)
            custom_raw = default_parser.get(
                "ScriptSettings",
                "SettingsFileLocation",
                fallback=defaults["ScriptSettings"]["SettingsFileLocation"],
            )
            custom_path = resolve(normalize_ini_path(custom_raw))
            active_path = custom_path if custom_path.is_file() else default_path

    parser = _read_ini(active_path)

    def get_val(section: str, key: str) -> str:
        return parser.get(section, key, fallback=defaults[section][key]).strip()

    return Settings(
        settings_file=active_path,
        newly_created=newly_created,
        settings_timestamp=get_val("SettingsInfo", "SettingsFileCreationTimestamp"),
        settings_version=get_val("SettingsInfo", "SettingsFileCreationVersion"),
        settings_author=get_val("SettingsInfo", "SettingsFileCreationAuthor"),
        script_log_file=resolve(normalize_ini_path(get_val("ScriptSettings", "ScriptLogFileLocation"))),
        csv_folder=resolve(normalize_ini_path(get_val("PayrollSettings", "CSVFileFolderName"))),
        csv_filename=get_val("PayrollSettings", "CSVFileName"),
        nacha_folder=resolve(normalize_ini_path(get_val("PayrollSettings", "NachaFileFolderName"))),
        nacha_filename=get_val("PayrollSettings", "NachaFileName"),
        audit_log_folder=resolve(normalize_ini_path(get_val("PayrollSettings", "AuditLogFileFolderName"))),
        audit_log_filename=get_val("PayrollSettings", "AuditLogFileName"),
        max_payroll_amount=_parse_decimal(get_val("BankSettings", "MaxPayrollAmount"), "MaxPayrollAmount"),
        payroll_bank_name=get_val("BankSettings", "PayrollBankName"),
        payroll_company_name=get_val("BankSettings", "PayrollCompanyName"),
        payroll_recipient_company_name=get_val("BankSettings", "PayrollRecipientCompanyName"),
        payroll_routing_number=get_val("BankSettings", "PayrollRoutingNumber"),
        payroll_account_number=get_val("BankSettings", "PayrollAccountNumber"),
        payroll_ein=get_val("BankSettings", "PayrollEIN"),
        pay_period_begin_offset=_parse_int(
            get_val("TransactionSettings", "PayPeriodBeginOffset"), "PayPeriodBeginOffset"
        ),
        pay_period_end_offset=_parse_int(
            get_val("TransactionSettings", "PayPeriodEndOffset"), "PayPeriodEndOffset"
        ),
        payday_offset=_parse_int(get_val("TransactionSettings", "PayDayOffset"), "PayDayOffset"),
        transaction_day_offset=_parse_int(
            get_val("TransactionSettings", "TransactionDayOffset"), "TransactionDayOffset"
        ),
    )


_SECTION_HEADER_RE = re.compile(r"^\s*\[([^\]]+)\]\s*(?:[;#].*)?$")
_KEY_VALUE_RE = re.compile(r"^(\s*)([^=;#\s][^=]*?)(\s*=\s*)(.*)$")


def update_transaction_offsets(
    settings_file: Path,
    *,
    pay_period_begin_offset: int,
    pay_period_end_offset: int,
    payday_offset: int,
    transaction_day_offset: int,
) -> None:
    """Update ``[TransactionSettings]`` offsets in ``settings_file`` in place.

    Preserves the file's original encoding/BOM, line endings, comments, and other sections.
    """
    updates = {
        "PayPeriodBeginOffset": str(pay_period_begin_offset),
        "PayPeriodEndOffset": str(pay_period_end_offset),
        "PayDayOffset": str(payday_offset),
        "TransactionDayOffset": str(transaction_day_offset),
    }

    text, encoding, bom = _decode_text_with_meta(settings_file.read_bytes())
    newline = "\r\n" if "\r\n" in text else "\n"
    raw_lines = text.splitlines(keepends=True)

    out_lines: list[str] = []
    seen_section = False
    in_section = False
    remaining = dict(updates)
    last_section_content_idx: int | None = None

    def flush_missing_into_section() -> None:
        if not remaining:
            return
        insert_at = (
            last_section_content_idx + 1 if last_section_content_idx is not None else len(out_lines)
        )
        # Ensure the preceding line ends with a newline before inserting new keys.
        if insert_at > 0 and not out_lines[insert_at - 1].endswith(("\n", "\r")):
            out_lines[insert_at - 1] += newline
        new_entries = [f"{k}={v}{newline}" for k, v in remaining.items()]
        out_lines[insert_at:insert_at] = new_entries
        remaining.clear()

    for line in raw_lines:
        stripped = line.rstrip("\r\n")
        line_ending = line[len(stripped) :]
        section_match = _SECTION_HEADER_RE.match(stripped)
        if section_match:
            if in_section:
                flush_missing_into_section()
            section_name = section_match.group(1).strip()
            in_section = section_name == "TransactionSettings"
            if in_section:
                seen_section = True
                last_section_content_idx = len(out_lines)
            out_lines.append(line)
            continue

        if in_section:
            kv_match = _KEY_VALUE_RE.match(stripped)
            if kv_match:
                indent, key_raw, sep, _old_val = kv_match.groups()
                key = key_raw.strip()
                if key in remaining:
                    new_val = remaining.pop(key)
                    line = f"{indent}{key_raw}{sep}{new_val}{line_ending}"
            if stripped.strip():
                last_section_content_idx = len(out_lines)

        out_lines.append(line)

    if in_section:
        flush_missing_into_section()
    elif not seen_section:
        if out_lines and not out_lines[-1].endswith(("\n", "\r")):
            out_lines[-1] += newline
        if out_lines and out_lines[-1].strip():
            out_lines.append(newline)
        out_lines.append(f"[TransactionSettings]{newline}")
        for key, value in updates.items():
            out_lines.append(f"{key}={value}{newline}")

    updated_text = "".join(out_lines)
    settings_file.write_bytes(bom + updated_text.encode(encoding))
