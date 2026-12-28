"""Lunar conversion against published dates, and the lunar entry path in the real UI."""
import datetime as dt

import pytest
import streamlit as st

from lunar_input import from_solar, leap_month, to_solar
from test_app_ui import _app, _click_button

DEFAULT = dt.date(1990, 6, 15)


@pytest.mark.parametrize("lunar, solar", [
    ((1900, 1, 1), dt.date(1900, 1, 31)),
    ((1990, 5, 23), DEFAULT),
    ((2024, 1, 1), dt.date(2024, 2, 10)),
    ((2020, 4, 1), dt.date(2020, 4, 23)),
    ((2020, 4, 1, True), dt.date(2020, 5, 23)),
    ((2023, 2, 1, True), dt.date(2023, 3, 22)),
    ((2025, 6, 1, True), dt.date(2025, 7, 25)),
    ((2033, 11, 1, True), dt.date(2033, 12, 22)),
    ((2023, 12, 30), dt.date(2024, 2, 9)),
    ((2100, 12, 29), dt.date(2101, 1, 28)),
])
def test_known_dates_and_round_trip(lunar, solar):
    assert to_solar(*lunar) == solar
    assert from_solar(solar) == (*lunar[:3], len(lunar) == 4)


@pytest.mark.parametrize("args", [
    (1899, 12, 1), (2101, 1, 1), (2024, 0, 1), (2024, 13, 1), (2024, -4, 1),
    (2024, 1, 0), (2024, 1, -1), (2024, 1, 30), (2024, 2, 31),
    (2024, 4, 1, True),          # no leap month that year
    (2020, 5, 1, True),          # leap month is 4
    (2020, 4, 30, True),         # leap month 4 has 29 days
    (True, 1, 1), (2024, 1.0, 1), ("2024", 1, 1), (2024, 1, None), (2024, 1, 1, 1),
])
def test_invalid_dates_raise_value_error(args):
    with pytest.raises(ValueError):
        to_solar(*args)


def test_months_are_contiguous_over_the_full_range():
    expected = dt.date(1900, 1, 31)
    for year in range(1900, 2101):
        leap = leap_month(year)
        for month in range(1, 13):
            for is_leap in (False, True) if month == leap else (False,):
                assert to_solar(year, month, 1, is_leap) == expected
                try:
                    last = to_solar(year, month, 30, is_leap)
                except ValueError:
                    last = to_solar(year, month, 29, is_leap)
                expected = last + dt.timedelta(days=1)
    assert expected == dt.date(2101, 1, 29)


@pytest.mark.parametrize("day", [dt.date(1900, 1, 30), dt.date(2101, 1, 29)])
def test_reverse_conversion_rejects_unsupported_years(day):
    with pytest.raises(ValueError):
        from_solar(day)


def _calendar(a, value):
    a.radio(key="client_calendar").set_value(value).run()
    assert not a.exception


def _lunar(a, year, month, day, leap=False):
    a.number_input(key="client_lunar_year").set_value(year)
    a.selectbox(key="client_lunar_month").set_value(month)
    a.selectbox(key="client_lunar_day").set_value(day)
    a.checkbox(key="client_lunar_leap").set_value(leap).run()
    assert not a.exception


def _fields(a):
    return (a.number_input(key="client_lunar_year").value, a.selectbox(key="client_lunar_month").value,
            a.selectbox(key="client_lunar_day").value, a.checkbox(key="client_lunar_leap").value)


def _start(name="Synthetic_A"):
    a = _app()
    a.text_input(key="client_name").set_value(name).run()
    return a


def _generate(a):
    a.button(key="generate").click().run()
    assert not a.exception


def _captions(a):
    return " ".join(c.value for c in a.caption)


def test_switching_keeps_birth_day_draft_and_approval():
    a = _start()
    _generate(a)
    _click_button(a, "✅ 审批报告")
    approved = a.session_state["approved_hash"]
    assert approved
    for _ in range(2):
        _calendar(a, "lunar")
        assert _fields(a) == (1990, 5, 23, False)
        a.run()  # The hidden Gregorian value must survive further reruns.
        assert "换算公历：1990-06-15" in _captions(a)
        assert a.session_state["approved_hash"] == approved
        _calendar(a, "solar")
        assert a.date_input(key="client_birth_date").value == DEFAULT
        assert a.session_state["approved_hash"] == approved
    assert not a.sidebar.warning


def test_lunar_leap_entry_drives_chart_and_report_in_both_languages(monkeypatch):
    a = _start()
    _calendar(a, "lunar")
    _lunar(a, 2020, 4, 1, True)
    assert "换算公历：2020-05-23" in _captions(a)
    _generate(a)
    assert "2020-05-23" in a.session_state["draft_text"]
    a.radio(key="ui_lang").set_value("English").run()
    # AppTest formats widget options outside the script, where tr() needs the language too.
    monkeypatch.setitem(st.session_state, "ui_lang", "English")
    a.run()
    assert not a.exception
    assert _fields(a) == (2020, 4, 1, True)
    assert a.number_input(key="client_lunar_year").label == "Lunar year"
    assert "Gregorian date: 2020-05-23" in _captions(a)
    _lunar(a, 2020, 5, 1, True)
    assert any("no leap month 5" in e.value for e in a.error)
    _calendar(a, "solar")
    assert a.date_input(key="client_birth_date").value == dt.date(2020, 5, 23)
    assert any("last valid date" in w.value for w in a.warning)


@pytest.mark.parametrize("bad", [(2024, 4, 1, True), (2024, 1, 30, False)])
def test_invalid_lunar_date_never_reuses_the_old_chart(bad):
    a = _start()
    _calendar(a, "lunar")
    _generate(a)
    _click_button(a, "✅ 审批报告")
    assert a.get("download_button")
    _lunar(a, *bad)
    assert a.error and not a.session_state["approved_hash"]
    assert not a.get("download_button")
    assert not any("pillar-card" in m.value and "<style>" not in m.value for m in a.markdown)
    saved = len(a.session_state["versions"])
    _generate(a)
    _click_button(a, "🧩 生成安全版本矩阵(3 版)")
    assert not a.exception and len(a.session_state["versions"]) == saved
    _lunar(a, 2024, 1, 1)
    assert not a.error
    _generate(a)
    assert "2024-02-10" in a.session_state["draft_text"]


def test_submitting_a_bad_edit_together_with_generate_creates_no_draft():
    a = _start()
    _calendar(a, "lunar")
    a.selectbox(key="client_lunar_day").set_value(30)
    a.checkbox(key="client_lunar_leap").set_value(True)
    _generate(a)
    assert a.error and not a.session_state["versions"] and not a.session_state["draft_meta"]


def test_future_lunar_date_is_rejected():
    a = _start()
    _calendar(a, "lunar")
    # The last lunar month of the current year always ends in the next Gregorian year.
    year = dt.date.today().year
    a.number_input(key="client_lunar_year").set_value(year)
    a.selectbox(key="client_lunar_month").set_value(12)
    a.selectbox(key="client_lunar_day").set_value(29).run()
    assert any("晚于今天" in e.value for e in a.error)


def test_new_client_and_restore_reset_calendar_state():
    a = _start()
    _calendar(a, "lunar")
    _lunar(a, 2023, 2, 1, True)
    _generate(a)
    a.button(key="new_client").click().run()
    assert not a.exception
    assert a.radio(key="client_calendar").value == "solar"
    assert a.date_input(key="client_birth_date").value == DEFAULT
    a.text_input(key="client_name").set_value("Synthetic_B").run()
    _generate(a)

    a.button(key="restore_0").click().run()
    assert not a.exception and a.session_state["client_name"] == "Synthetic_A"
    assert a.radio(key="client_calendar").value == "lunar"
    assert _fields(a) == (2023, 2, 1, True)
    assert "2023-03-22" in _captions(a)
    _lunar(a, 2024, 4, 1, True)
    assert a.error

    # A Gregorian version must replace the invalid lunar entry.
    a.button(key="restore_1").click().run()
    assert not a.exception and not a.error
    assert a.session_state["client_name"] == "Synthetic_B"
    assert a.radio(key="client_calendar").value == "solar"
    assert a.date_input(key="client_birth_date").value == DEFAULT
    assert next(b for b in a.button if b.label == "✅ 审批报告").disabled is False


def test_gregorian_date_before_supported_lunar_years_stays_unchanged():
    a = _start()
    a.date_input(key="client_birth_date").set_value(dt.date(1900, 1, 15)).run()
    _calendar(a, "lunar")
    assert a.radio(key="client_calendar").value == "solar"
    assert a.date_input(key="client_birth_date").value == dt.date(1900, 1, 15)
    assert any("无法用农历输入" in w.value for w in a.warning)
