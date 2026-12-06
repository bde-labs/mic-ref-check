import csv
from datetime import date
import io
import re

from .models import InputError, RegistryRow, Trade

HEADER = ('MIC', 'OPERATING MIC', 'OPRT/SGMT', 'MARKET NAME-INSTITUTION DESCRIPTION', 'LEGAL ENTITY NAME', 'LEI', 'MARKET CATEGORY CODE', 'ACRONYM', 'ISO COUNTRY CODE (ISO 3166)', 'CITY', 'WEBSITE', 'STATUS', 'CREATION DATE', 'LAST UPDATE DATE', 'LAST VALIDATION DATE', 'EXPIRY DATE', 'COMMENTS')


def decode_strict_utf8(raw: bytes, label: str) -> str:
    if b'\x00' in raw:
        raise InputError(f'{label}: contains NUL byte')
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
    try:
        return raw.decode('utf-8', errors='strict')
    except UnicodeDecodeError as exc:
        raise InputError(f'{label}: invalid UTF-8 ({exc.reason})') from exc


def read_csv(raw: bytes, label: str) -> list[list[str]]:
    text = decode_strict_utf8(raw, label)
    try:
        return list(csv.reader(io.StringIO(text, newline=''), strict=True))
    except csv.Error as exc:
        raise InputError(f'{label}: CSV error: {str(exc).replace(chr(10), " ").replace(chr(13), " ")}') from exc


def parse_registry_bytes(raw: bytes) -> list[RegistryRow]:
    rows = read_csv(raw, 'registry')
    if not rows:
        raise InputError('registry: empty file')
    if tuple(rows[0]) != HEADER:
        raise InputError('registry: header does not match official 17-column ISO 10383 layout')
    if len(rows) == 1:
        raise InputError('registry: no data rows')
    result = []
    for idx, row in enumerate(rows[1:], 2):
        if len(row) != 17:
            raise InputError(f'registry: row {idx} has {len(row)} columns, expected 17')
        result.append(RegistryRow(idx, row))
    return result


def parse_trades_bytes(raw: bytes) -> list[Trade]:
    rows = read_csv(raw, 'trades')
    if not rows:
        raise InputError('trades: empty file')
    header = rows[0]
    if len(set(header)) != len(header):
        raise InputError('trades: duplicate column in header')
    required = {'row_id', 'trade_date', 'mic'}
    missing = sorted(required - set(header))
    if missing:
        raise InputError(f"trades: missing required column(s): {', '.join(missing)}")
    unknown = sorted(set(header) - required - {'operating_mic', 'country'})
    if unknown:
        raise InputError(f"trades: unknown column(s): {', '.join(unknown)}")
    result = []
    for idx, row in enumerate(rows[1:], 2):
        if len(row) != len(header):
            raise InputError(f'trades: row {idx} has {len(row)} columns, expected {len(header)}')
        if any(ord(ch) < 32 or ord(ch) == 127 for cell in row for ch in cell):
            raise InputError(f'trades: row {idx} contains control character')
        cells = dict(zip(header, row))
        row_id, raw_date = cells['row_id'], cells['trade_date']
        if not re.fullmatch(r'[A-Za-z0-9._:/-]+', row_id, re.ASCII):
            raise InputError(f'trades: row {idx} invalid row_id {row_id!r}')
        try:
            if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', raw_date, re.ASCII):
                raise ValueError
            trade_date = date(int(raw_date[:4]), int(raw_date[5:7]), int(raw_date[8:]))
        except ValueError:
            raise InputError(f'trades: row {idx} invalid trade_date {raw_date!r}') from None
        result.append(Trade(row_id, trade_date, cells['mic'], cells.get('operating_mic', ''), cells.get('country', '')))
    return result
