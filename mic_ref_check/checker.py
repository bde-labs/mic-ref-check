from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
from typing import Callable

from .calendar_util import fourth_monday, next_fourth_monday
from .lei import is_valid_lei
from .models import Finding, RegistryRow
from .parser import parse_registry_bytes, parse_trades_bytes

MIC_RE = re.compile(r'[A-Z0-9]{4}', re.ASCII)
COUNTRY_RE = re.compile(r'[A-Z]{2}', re.ASCII)
YYYYMMDD_RE = re.compile(r'[0-9]{8}', re.ASCII)
MARKET_CATEGORIES = frozenset({'APPA', 'ARMS', 'ATSS', 'CASP', 'CTPS', 'DCMS', 'IDQS', 'MLTF', 'NSPD', 'OTFS', 'OTHR', 'RMKT', 'RMOS', 'SEFS', 'SINT', 'TRFS'})


def parse_date(raw: str) -> date | None:
    if not YYYYMMDD_RE.fullmatch(raw):
        return None
    try:
        return date(int(raw[:4]), int(raw[4:6]), int(raw[6:8]))
    except ValueError:
        return None


@dataclass(frozen=True)
class Entry:
    row: RegistryRow
    mic_valid: bool
    op_mic_valid: bool
    country_valid: bool
    creation_date: date | None
    expiry_date: date | None


def check_bytes(registry_bytes: bytes, trades_bytes: bytes) -> list[Finding]:
    rows = parse_registry_bytes(registry_bytes)
    trades = parse_trades_bytes(trades_bytes)
    findings: list[Finding] = []
    entries: list[Entry] = []
    by_mic: dict[str, Entry] = {}
    snapshot = None
    for row in rows:
        target = f'registry:row-{row.row_num}'
        def add(rule, message, severity='error'):
            findings.append(Finding(target, rule, severity, message))
        mic_valid = bool(MIC_RE.fullmatch(row.mic))
        op_valid = bool(MIC_RE.fullmatch(row.operating_mic))
        country_valid = bool(COUNTRY_RE.fullmatch(row.country))
        if not mic_valid: add('invalid-mic', f'expected [A-Z0-9]{{4}} vs found {row.mic!r}')
        if not op_valid: add('invalid-operating-mic', f'expected [A-Z0-9]{{4}} vs found {row.operating_mic!r}')
        if row.oprt_sgmt not in ('OPRT', 'SGMT'): add('invalid-type', f'expected OPRT or SGMT vs found {row.oprt_sgmt!r}')
        if row.status not in ('ACTIVE', 'UPDATED', 'EXPIRED'): add('invalid-status', f'expected ACTIVE, UPDATED, or EXPIRED vs found {row.status!r}')
        if not country_valid: add('invalid-country', f'expected [A-Z]{{2}} vs found {row.country!r}')
        dates = []
        for name, raw, required in [('CREATION DATE', row.creation_raw, True), ('LAST UPDATE DATE', row.last_update_raw, False), ('LAST VALIDATION DATE', row.last_validation_raw, False), ('EXPIRY DATE', row.expiry_raw, False)]:
            parsed = parse_date(raw)
            dates.append(parsed)
            if parsed is None and (required or raw): add('invalid-date', f'{name} invalid YYYYMMDD {raw!r}')
        creation, update, _, expiry = dates
        if update is not None and (snapshot is None or update > snapshot): snapshot = update
        if row.category and row.category not in MARKET_CATEGORIES: add('invalid-category', f'expected known ISO 10383 category or blank vs found {row.category!r}')
        if row.lei and not is_valid_lei(row.lei): add('invalid-lei', f'expected valid ISO 17442 LEI or blank vs found {row.lei!r}')
        entry = Entry(row, mic_valid, op_valid, country_valid, creation, expiry)
        entries.append(entry)
        if mic_valid:
            if row.mic in by_mic: add('duplicate-mic', f'MIC {row.mic} already defined on row {by_mic[row.mic].row.row_num}')
            else: by_mic[row.mic] = entry
        if row.oprt_sgmt == 'OPRT' and mic_valid and op_valid and row.operating_mic != row.mic: add('oprt-operating-mic-mismatch', f'OPRT {row.mic} has OPERATING MIC {row.operating_mic}')
        if row.status == 'EXPIRED' and not row.expiry_raw: add('missing-expiry-date', 'EXPIRED row has blank EXPIRY DATE')
        if row.status in ('ACTIVE', 'UPDATED') and row.expiry_raw: add('unexpected-expiry-date', f'{row.status} row has non-blank EXPIRY DATE {row.expiry_raw!r}')
        if creation and update and update < creation: add('date-order', f'LAST UPDATE DATE {row.last_update_raw} precedes CREATION DATE {row.creation_raw}')
        if creation and expiry and expiry < creation: add('date-order', f'EXPIRY DATE {row.expiry_raw} precedes CREATION DATE {row.creation_raw}')
    for entry in entries:
        row = entry.row
        if row.oprt_sgmt != 'SGMT' or not entry.op_mic_valid: continue
        target = f'registry:row-{row.row_num}'
        display = row.mic if entry.mic_valid else repr(row.mic)
        parent = by_mic.get(row.operating_mic)
        if parent is None:
            findings.append(Finding(target, 'missing-parent', 'error', f'SGMT {display} operating MIC {row.operating_mic} not found in registry'))
            continue
        legacy = row.status == 'EXPIRED'
        if parent.row.oprt_sgmt != 'OPRT':
            message = f"SGMT {display} parent {row.operating_mic} has type {parent.row.oprt_sgmt!r}"
            findings.append(Finding(target, 'legacy-parent' if legacy else 'parent-not-oprt', 'info' if legacy else 'error', 'EXPIRED ' + message if legacy else message + ', expected OPRT'))
        if entry.country_valid and parent.country_valid and row.country != parent.row.country:
            message = f'SGMT {display} country {row.country} differs from parent {row.operating_mic} country {parent.row.country}'
            findings.append(Finding(target, 'legacy-parent' if legacy else 'parent-country-mismatch', 'info' if legacy else 'error', 'EXPIRED ' + message if legacy else message))
    # No representable trade date can reach a fourth Monday beyond date.max.
    last_fourth_monday = fourth_monday(date.max.year, date.max.month)
    superseded = next_fourth_monday(snapshot) if snapshot and snapshot < last_fourth_monday else None
    for trade in trades:
        target = f'trade:{trade.row_id}'
        def add(rule, message, severity='error'):
            findings.append(Finding(target, rule, severity, message))
        entry = by_mic.get(trade.mic)
        day = trade.trade_date
        if entry is None: add('unknown-mic', f'MIC {trade.mic!r} not found in registry')
        else:
            if entry.creation_date and day < entry.creation_date: add('not-yet-effective', f'trade_date {day} precedes CREATION DATE {entry.creation_date} for {trade.mic}')
            if entry.expiry_date and day > entry.expiry_date: add('expired-mic', f'trade_date {day} is after EXPIRY DATE {entry.expiry_date} for {trade.mic}')
            elif entry.expiry_date and day == entry.expiry_date: add('expiry-day', f'trade_date {day} equals EXPIRY DATE {entry.expiry_date} for {trade.mic}', 'warning')
            if entry.op_mic_valid and trade.operating_mic and trade.operating_mic != entry.row.operating_mic: add('operating-mic-mismatch', f'expected OPERATING MIC {entry.row.operating_mic} for {trade.mic} vs found {trade.operating_mic!r}')
            if entry.country_valid and trade.country and trade.country != entry.row.country: add('country-mismatch', f'expected country {entry.row.country} for {trade.mic} vs found {trade.country!r}')
        if superseded and day >= superseded: add('registry-may-be-superseded', f'trade_date {day} is on or after next fourth Monday {superseded} for snapshot {snapshot}', 'warning')
    return findings


def check_files(registry_path: Path, trades_path: Path, read_bytes: Callable[[Path], bytes] | None = None) -> list[Finding]:
    reader = read_bytes if read_bytes is not None else Path.read_bytes
    return check_bytes(reader(registry_path), reader(trades_path))
