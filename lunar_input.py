"""Strict lunar and Gregorian calendar date conversion for birth input.

Calendar dates only. The conversion never applies a time zone or clock offset.
"""
from __future__ import annotations

import datetime as dt

from lunar_python import LunarYear, Solar

MIN_YEAR, MAX_YEAR = 1900, 2100


class LunarDateError(ValueError):
    """Invalid input with one message per interface language."""

    def __init__(self, zh: str, en: str):
        super().__init__(f"{zh} / {en}")
        self.zh, self.en = zh, en


def _check_year(year: int) -> None:
    if not MIN_YEAR <= year <= MAX_YEAR:
        raise LunarDateError(f"农历年应在 {MIN_YEAR} 至 {MAX_YEAR} 之间",
                             f"The lunar year must be between {MIN_YEAR} and {MAX_YEAR}")


def leap_month(year: int) -> int:
    """Return the leap month number of a lunar year, or 0 if it has none."""
    _check_year(year)
    return LunarYear.fromYear(year).getLeapMonth()


def to_solar(year: int, month: int, day: int, leap: bool = False) -> dt.date:
    """Return the Gregorian date of a lunar date. Raise ValueError if it does not exist."""
    if any(type(v) is not int for v in (year, month, day)) or type(leap) is not bool:
        raise LunarDateError("农历年月日应为整数，闰月应为布尔值",
                             "Lunar year, month and day must be integers and leap must be a boolean")
    _check_year(year)
    if not 1 <= month <= 12:
        raise LunarDateError("农历月应在 1 至 12 之间", "The lunar month must be between 1 and 12")
    if leap and month != (actual := leap_month(year)):
        raise LunarDateError(
            f"农历 {year} 年没有闰 {month} 月" + (f"，该年闰 {actual} 月" if actual else "，该年无闰月"),
            f"Lunar year {year} has no leap month {month}. "
            + (f"Its leap month is {actual}" if actual else "It has no leap month"))
    # The backend marks a leap month with a negative number.
    lunar_month = LunarYear.fromYear(year).getMonth(-month if leap else month)
    days = lunar_month.getDayCount()
    if not 1 <= day <= days:
        raise LunarDateError(f"农历 {year} 年{'闰' if leap else ''} {month} 月只有 {days} 天",
                             f"{'Leap month' if leap else 'Month'} {month} of lunar year {year} has {days} days")
    first = Solar.fromJulianDay(lunar_month.getFirstJulianDay())
    return dt.date(first.getYear(), first.getMonth(), first.getDay()) + dt.timedelta(days=day - 1)


def from_solar(date: dt.date) -> tuple[int, int, int, bool]:
    """Return (year, month, day, leap) for a Gregorian date in the supported lunar years."""
    lunar = Solar.fromYmd(date.year, date.month, date.day).getLunar()
    _check_year(lunar.getYear())
    return lunar.getYear(), abs(lunar.getMonth()), lunar.getDay(), lunar.getMonth() < 0
