from dataclasses import dataclass
from datetime import date
from typing import Literal


@dataclass(frozen=True)
class Finding:
    target: str
    rule: str
    severity: Literal['error', 'warning', 'info']
    message: str


def format_finding(finding: Finding) -> str:
    return f'{finding.target} {finding.rule} {finding.severity}: {finding.message}'


class InputError(Exception):
    pass


@dataclass(frozen=True)
class RegistryRow:
    row_num: int
    cells: list[str]

    @property
    def mic(self): return self.cells[0]
    @property
    def operating_mic(self): return self.cells[1]
    @property
    def oprt_sgmt(self): return self.cells[2]
    @property
    def lei(self): return self.cells[5]
    @property
    def category(self): return self.cells[6]
    @property
    def country(self): return self.cells[8]
    @property
    def status(self): return self.cells[11]
    @property
    def creation_raw(self): return self.cells[12]
    @property
    def last_update_raw(self): return self.cells[13]
    @property
    def last_validation_raw(self): return self.cells[14]
    @property
    def expiry_raw(self): return self.cells[15]


@dataclass(frozen=True)
class Trade:
    row_id: str
    trade_date: date
    mic: str
    operating_mic: str
    country: str
