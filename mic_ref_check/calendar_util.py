from datetime import date


def fourth_monday(year: int, month: int) -> date:
    return date(year, month, 1 + (-date(year, month, 1).weekday() % 7) + 21)


def next_fourth_monday(snapshot_date: date) -> date:
    year, month = snapshot_date.year, snapshot_date.month
    current = fourth_monday(year, month)
    if current > snapshot_date:
        return current
    return fourth_monday(year + 1, 1) if month == 12 else fourth_monday(year, month + 1)
