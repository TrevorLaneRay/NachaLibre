# NACHA (.ach) file builder following Chase PPD payroll specifications.

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Sequence

from .config import Settings
from .csv_reader import PayrollEntry

RECORD_LENGTH = 94
BLOCKING_FACTOR = 10
PADDING_LINE = "9" * RECORD_LENGTH
ENTRY_HASH_MODULUS = 10_000_000_000  # 10 digits


class NachaValidationError(ValueError):
    # Raised when bank/header settings or totals violate NACHA constraints.
    pass


@dataclass(frozen=True)
class NachaBuildResult:
    # Constructed NACHA file text and summary metadata.

    content: str
    line_count: int
    padding_line_count: int
    entry_count: int
    batch_count: int
    block_count: int
    total_credit_cents: int
    entry_hash: int
    exceeds_max_payroll: bool
    pay_period_begin: date
    pay_period_end: date
    payday: date
    effective_entry_date: date

    @property
    def total_credit_dollars(self) -> Decimal:
        # Total credit amount as an exact Decimal with two decimal places.
        return Decimal(self.total_credit_cents) / Decimal(100)


def to_ascii(text: str) -> str:
    # Normalize Unicode characters to closest ASCII representation.
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    normalized = unicodedata.normalize("NFKD", text)
    ascii_bytes = normalized.encode("ascii", "ignore")
    # Strip control chars such as newlines/tabs that would break fixed-width records.
    return "".join(ch if ch >= " " else " " for ch in ascii_bytes.decode("ascii"))


def _validate_bank_settings(settings: Settings, file_id_modifier: str) -> None:
    # Check fixed-width NACHA fields that require a bank account or tax identifier.
    if len(settings.payroll_routing_number) != 9 or not settings.payroll_routing_number.isdigit():
        raise NachaValidationError(
            f"PayrollRoutingNumber must be exactly 9 numeric digits, got {settings.payroll_routing_number!r}"
        )
    if not settings.payroll_account_number or not settings.payroll_account_number.isdigit():
        raise NachaValidationError(
            f"PayrollAccountNumber must be numeric, got {settings.payroll_account_number!r}"
        )
    if len(settings.payroll_account_number) > 20:
        raise NachaValidationError(
            f"PayrollAccountNumber exceeds 20 digits: {settings.payroll_account_number!r}"
        )
    if not settings.payroll_ein or not settings.payroll_ein.isdigit():
        raise NachaValidationError(
            f"PayrollEIN must be numeric, got {settings.payroll_ein!r}"
        )
    if len(settings.payroll_ein) > 10:
        raise NachaValidationError(
            f"PayrollEIN exceeds 10 digits: {settings.payroll_ein!r}"
        )
    if len(file_id_modifier) != 1 or file_id_modifier not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
        raise NachaValidationError(
            f"file_id_modifier must be a single uppercase A-Z or 0-9 character, got {file_id_modifier!r}"
        )


def _format_record(fields: Sequence[str], label: str) -> str:
    # Join fields into one NACHA record and enforce the required 94-character length.
    record = "".join(fields)
    if len(record) != RECORD_LENGTH:
        raise AssertionError(
            f"{label} record length mismatch: expected {RECORD_LENGTH}, got {len(record)} ({record!r})"
        )
    return record


def build_nacha_file(
    entries: Sequence[PayrollEntry],
    settings: Settings,
    *,
    now: datetime | None = None,
    payday_override: date | None = None,
    effective_date_override: date | None = None,
    file_id_modifier: str = "A",
) -> NachaBuildResult:
    # Build a complete 94-character-per-line NACHA PPD payroll file.
    if not entries:
        raise NachaValidationError("Cannot build NACHA file with zero entries.")

    _validate_bank_settings(settings, file_id_modifier)

    # Relative date offsets are resolved once from the creation timestamp. Overrides
    # are applied by callers (CLI or GUI) only after the user confirms or enters them.
    creation_dt = now or datetime.now()
    today = creation_dt.date()
    pay_period_begin = today + timedelta(days=settings.pay_period_begin_offset)
    pay_period_end = today + timedelta(days=settings.pay_period_end_offset)
    payday = payday_override or (today + timedelta(days=settings.payday_offset))
    effective_entry_date = effective_date_override or (
        today + timedelta(days=settings.transaction_day_offset)
    )

    originating_dfi_id = settings.payroll_routing_number[:8]
    immediate_dest = settings.payroll_routing_number.zfill(10)
    immediate_origin = settings.payroll_ein.zfill(10)
    company_id = settings.payroll_ein.zfill(10)
    discretionary_account = settings.payroll_account_number.zfill(20)

    dest_name = f"{to_ascii(settings.payroll_bank_name)[:23]:<23}"
    origin_name = f"{to_ascii(settings.payroll_company_name)[:23]:<23}"
    batch_company_raw = settings.payroll_recipient_company_name or settings.payroll_company_name
    batch_company_name = f"{to_ascii(batch_company_raw)[:16]:<16}"

    lines: list[str] = []

    # 1. File Header (Type 1): identifies the bank, company, creation time, and file format.
    lines.append(
        _format_record(
            (
                "1",
                "01",
                immediate_dest,
                immediate_origin,
                creation_dt.strftime("%y%m%d"),
                creation_dt.strftime("%H%M"),
                file_id_modifier,
                "094",
                "10",
                "1",
                dest_name,
                origin_name,
                " " * 8,
            ),
            "File Header",
        )
    )

    # 2. Batch Header (Type 5): identifies this PPD payroll batch and settlement dates.
    batch_number = 1
    lines.append(
        _format_record(
            (
                "5",
                "220",
                batch_company_name,
                discretionary_account,
                company_id,
                "PPD",
                f"{'PAYROLL':<10}",
                f"{payday.strftime('%b %d')[:6]:<6}",
                effective_entry_date.strftime("%y%m%d"),
                "   ",
                "1",
                originating_dfi_id,
                f"{batch_number:07d}",
            ),
            "Batch Header",
        )
    )

    # 3. Entry Details (Type 6): one credit for every employee, with routing/account and trace fields.
    batch_entry_hash = 0
    file_entry_hash = 0
    total_credit_cents = 0

    for seq, entry in enumerate(entries, start=1):
        if seq > 9_999_999:
            raise NachaValidationError("Entry sequence number exceeds 7-digit NACHA trace limit.")
        tx_code = "22" if entry.account_type == "Checking" else "32"
        recv_dfi_id = entry.routing_number[:8]
        check_digit = entry.routing_number[8]

        batch_entry_hash += int(recv_dfi_id)
        file_entry_hash += int(recv_dfi_id)
        total_credit_cents += entry.amount_cents

        account_field = f"{to_ascii(entry.account_number)[:17]:<17}"
        amount_field = f"{entry.amount_cents:010d}"
        id_field = f"{to_ascii(entry.employee_id).upper()[:15]:<15}"
        name_field = f"{to_ascii(entry.full_name)[:22]:<22}"
        trace_field = f"{originating_dfi_id}{seq:07d}"

        lines.append(
            _format_record(
                (
                    "6",
                    tx_code,
                    recv_dfi_id,
                    check_digit,
                    account_field,
                    amount_field,
                    id_field,
                    name_field,
                    "  ",
                    "0",
                    trace_field,
                ),
                f"Entry Detail #{seq}",
            )
        )

    if total_credit_cents > 999_999_999_999:
        raise NachaValidationError("Total credit amount exceeds 12-digit NACHA control field limit.")

    batch_hash_field = f"{batch_entry_hash % ENTRY_HASH_MODULUS:010d}"
    file_hash_field = f"{file_entry_hash % ENTRY_HASH_MODULUS:010d}"
    total_credit_field = f"{total_credit_cents:012d}"

    # 4. Batch Control (Type 8): totals, entry count, and routing-number hash for this batch.
    lines.append(
        _format_record(
            (
                "8",
                "220",
                f"{len(entries):06d}",
                batch_hash_field,
                f"{0:012d}",
                total_credit_field,
                company_id,
                " " * 19,
                " " * 6,
                originating_dfi_id,
                f"{batch_number:07d}",
            ),
            "Batch Control",
        )
    )

    # 5. File Control (Type 9): totals and block count for the complete ACH file.
    non_padding_lines = len(lines) + 1
    block_count = (non_padding_lines + BLOCKING_FACTOR - 1) // BLOCKING_FACTOR
    lines.append(
        _format_record(
            (
                "9",
                f"{batch_number:06d}",
                f"{block_count:06d}",
                f"{len(entries):08d}",
                file_hash_field,
                f"{0:012d}",
                total_credit_field,
                " " * 39,
            ),
            "File Control",
        )
    )

    # 6. Block Padding: NACHA blocks are 10 records, so trailing 9-lines fill the final block.
    remainder = len(lines) % BLOCKING_FACTOR
    padding_line_count = (BLOCKING_FACTOR - remainder) if remainder else 0
    for _ in range(padding_line_count):
        lines.append(PADDING_LINE)

    max_payroll_cents = int(settings.max_payroll_amount * Decimal(100))
    exceeds_max_payroll = total_credit_cents >= max_payroll_cents

    return NachaBuildResult(
        content="\n".join(lines),
        line_count=len(lines),
        padding_line_count=padding_line_count,
        entry_count=len(entries),
        batch_count=batch_number,
        block_count=block_count,
        total_credit_cents=total_credit_cents,
        entry_hash=file_entry_hash % ENTRY_HASH_MODULUS,
        exceeds_max_payroll=exceeds_max_payroll,
        pay_period_begin=pay_period_begin,
        pay_period_end=pay_period_end,
        payday=payday,
        effective_entry_date=effective_entry_date,
    )
