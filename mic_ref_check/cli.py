import argparse
from pathlib import Path
import sys
from typing import Callable, Sequence, TextIO

from .checker import check_files
from .models import InputError, format_finding


class Parser(argparse.ArgumentParser):
    def __init__(self, *, stdout: TextIO, stderr: TextIO):
        super().__init__(allow_abbrev=False)
        self.output, self.errors = stdout, stderr

    def _print_message(self, message, file=None):
        if message:
            (self.errors if file is sys.stderr else self.output).write(message)

    def error(self, message):
        self.errors.write(message.replace('\r', ' ').replace('\n', ' ') + '\n')
        self.exit(2)


def main(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None, stderr: TextIO | None = None, read_bytes: Callable[[Path], bytes] | None = None) -> int:
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    parser = Parser(stdout=out, stderr=err)
    parser.add_argument('--registry', required=True, type=Path)
    parser.add_argument('trades', type=Path)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code)
    try:
        findings = check_files(args.registry, args.trades, read_bytes)
    except (OSError, InputError) as exc:
        err.write(str(exc).replace('\r', ' ').replace('\n', ' ') + '\n')
        return 2
    for finding in findings:
        out.write(format_finding(finding) + '\n')
    return int(any(f.severity == 'error' for f in findings))
