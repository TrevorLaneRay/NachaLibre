# CSV parsing and validation for NachaLibre payroll inputs.

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Literal

from .config import read_text_auto

AccountType = Literal["Checking", "Savings"]

MAX_ENTRY_CENTS = 9_999_999_999  # 10 digits: $$$$$$$$cc
MAX_ACCOUNT_NUMBER_LEN = 17


class CSVValidationError(ValueError):
    # Raised when the input payroll CSV has structural or field errors.
    pass


@dataclass(frozen=True)
class PayrollEntry:
    # Validated single payroll entry parsed from a CSV row.

    row_number: int
    employee_id: str
    first_name: str
    last_name: str
    account_type: AccountType
    routing_number: str
    account_number: str
    amount_cents: int

    @property
    def full_name(self) -> str:
        # Combined first and last name.
        return " ".join(part for part in (self.first_name, self.last_name) if part).strip()

    @property
    def amount_dollars(self) -> Decimal:
        # Dollar amount as an exact Decimal with two decimal places.
        return Decimal(self.amount_cents) / Decimal(100)


def _parse_amount_cents(raw_amount: str) -> int:
    # Currency is stripped of formatting and converted through Decimal to avoid binary floating-point rounding errors before it becomes integer cents.
    cleaned = raw_amount.strip().lstrip("$").replace(",", "").strip()
    if not cleaned:
        raise ValueError("amount is empty")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"invalid dollar amount {raw_amount!r}") from exc

    if not dec.is_finite():
        raise ValueError(f"invalid dollar amount {raw_amount!r}")

    quantized = dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Reject fractions smaller than one cent. The finite Decimal check above guarantees that exponent is an integer for this value at runtime.
    # Personally, this is bad practice. Even if a check was performed to ensure that the exponent is an integer, it would be better to use a more explicit check for the number of decimal places.
    # For the time being, if it ain't broke...
    if quantized != dec and dec.as_tuple().exponent < -2:
        raise ValueError(f"amount has more than 2 decimal places: {raw_amount!r}")

    cents = int(quantized * 100)
    if cents <= 0:
        raise ValueError(f"amount must be greater than zero: {raw_amount!r}")
    if cents > MAX_ENTRY_CENTS:
        raise ValueError(f"amount exceeds 10-digit NACHA field limit: {raw_amount!r}")
    return cents


def _normalize_account_type(raw_type: str) -> AccountType:
    # Map a user-facing account type to the NACHA checking/savings code.
    normalized = raw_type.strip().lower()
    if normalized == "checking":
        return "Checking"
    if normalized == "savings":
        return "Savings"
    raise ValueError(f"unsupported account type {raw_type!r} (expected 'Checking' or 'Savings')")


def _validate_row(row_number: int, fields: list[str]) -> PayrollEntry:
    # Each row must provide the seven expected payroll columns. Column names and display-specific spaces are normalized before bank fields are checked.
    if len(fields) < 7:
        raise ValueError(f"expected at least 7 columns, got {len(fields)}")

    employee_id = fields[0].strip()
    first_name = fields[1].strip()
    last_name = fields[2].strip()
    raw_account_type = fields[3].strip()
    routing_number = fields[4].strip()
    account_number = fields[5].strip()
    raw_amount = fields[6].strip()

    if not employee_id:
        raise ValueError("EmployeeID is empty")
    if not (first_name or last_name):
        raise ValueError("both FirstName and LastName are empty")

    account_type = _normalize_account_type(raw_account_type)

    if len(routing_number) != 9 or not routing_number.isdigit():
        raise ValueError(
            f"routing number {routing_number!r} must be exactly 9 numeric digits "
            "(check for truncated leading zeros or swapped columns)"
        )

    if not account_number:
        raise ValueError("account number is empty")
    if len(account_number) > MAX_ACCOUNT_NUMBER_LEN:
        raise ValueError(
            f"account number {account_number!r} exceeds {MAX_ACCOUNT_NUMBER_LEN} characters"
        )
    if not account_number.isalnum():
        raise ValueError(f"account number {account_number!r} must be alphanumeric")

    amount_cents = _parse_amount_cents(raw_amount)

    return PayrollEntry(
        row_number=row_number,
        employee_id=employee_id,
        first_name=first_name,
        last_name=last_name,
        account_type=account_type,
        routing_number=routing_number,
        account_number=account_number,
        amount_cents=amount_cents,
    )


def read_csv_file(csv_path: Path) -> list[PayrollEntry]:
    """Read and validate payroll entries from "csv_path".

    Row 1 is treated as the header row and skipped, matching "ReadCSVFile.ahk".
    Blank rows are ignored. All row validation errors are collected and reported
    together in a single :class:`CSVValidationError`.
    """
    if not csv_path.is_file():
        raise FileNotFoundError(f"Input CSV file not found: {csv_path}")

    entries: list[PayrollEntry] = []
    errors: list[str] = []

    text = read_text_auto(csv_path)
    reader = csv.reader(io.StringIO(text, newline=""))
    for row_number, row in enumerate(reader, start=1):
        if row_number == 1:
            continue
        if not row or not any(cell.strip() for cell in row):
            continue
        try:
            entries.append(_validate_row(row_number, row))
        except ValueError as exc:
            errors.append(f"Row {row_number}: {exc}")

    if errors:
        preview = "\n".join(errors[:20])
        suffix = f"\n... and {len(errors) - 20} more error(s)" if len(errors) > 20 else ""
        raise CSVValidationError(f"CSV validation failed for {csv_path}:\n{preview}{suffix}")

    if not entries:
        raise CSVValidationError(f"CSV file contains no payroll entries: {csv_path}")

    return entries
