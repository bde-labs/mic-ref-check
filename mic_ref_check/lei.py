import re

LEI_RE = re.compile(r'[A-Z0-9]{18}[0-9]{2}', re.ASCII)


def is_valid_lei(value: str) -> bool:
    if not LEI_RE.fullmatch(value) or not 2 <= int(value[-2:]) <= 98:
        return False
    return int(''.join(str(ord(c) - 55) if c.isalpha() else c for c in value)) % 97 == 1
