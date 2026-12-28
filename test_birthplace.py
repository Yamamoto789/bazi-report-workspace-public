import datetime as dt
import zoneinfo

import pytest

from birthplace import places, search
from bazi_engine import local_time_status
from test_app_ui import _app


@pytest.mark.parametrize("query,zone", [
    ("四川省成都市", "Asia/Shanghai"), ("Chengdu", "Asia/Shanghai"),
    ("臺北", "Asia/Taipei"), ("台北", "Asia/Taipei"),
    ("香港", "Asia/Hong_Kong"), ("澳门", "Asia/Macau"),
    ("雪梨", "Australia/Sydney"), ("Sydney", "Australia/Sydney"),
    ("紐約", "America/New_York"), ("洛杉矶", "America/Los_Angeles"),
    ("Xi'an", "Asia/Shanghai"), ("新加坡", "Asia/Singapore"),
])
def test_lookup(query, zone):
    assert search(query)[0].zone == zone


def test_city_choices_and_historical_time():
    cities = places()
    assert len(cities) > 30000 and len({c.label for c in cities}) == len(cities)
    assert {c.zone for c in cities} <= zoneinfo.available_timezones()
    assert all(-180 <= c.longitude <= 180 for c in cities)
    assert not search("  ") and not search("no-such-synthetic-city")
    assert {"America/Toronto", "Europe/London"} <= {p.zone for p in search("London")}
    assert {p.zone for p in search("烏魯木齊")} == {"Asia/Urumqi", "Asia/Shanghai"}
    zone = search("New York")[0].zone
    assert local_time_status(dt.date(2021, 11, 7), dt.time(1, 30), zone) == "ambiguous"
    assert local_time_status(dt.date(2021, 3, 14), dt.time(2, 30), zone) == "gap"


def test_city_apply_override_and_reset():
    a = _app()
    a.text_input(key="client_city_query").set_value("悉尼").run()
    city = search("悉尼")[0]
    assert a.text_input(key="client_birthplace").value == ""
    a.selectbox(key="client_city_choice").set_value(city.label).run()
    assert not a.exception
    assert a.text_input(key="client_birthplace").value == city.label
    assert a.selectbox(key="client_tz").value == city.zone
    assert a.number_input(key="client_longitude").value is None
    a.button(key="client_apply_longitude").click().run()
    assert a.number_input(key="client_longitude").value == city.longitude
    a.selectbox(key="client_tz").set_value("UTC").run()
    assert a.selectbox(key="client_tz").value == "UTC"
    a.text_input(key="client_city_query").set_value("London").run()
    a.selectbox(key="client_city_choice").set_value(search("London")[1].label).run()
    assert a.selectbox(key="client_tz").value == "America/Toronto"
    assert a.number_input(key="client_longitude").value is None
    a.button(key="new_client").click().run()
    assert not a.exception and not a.text_input(key="client_birthplace").value
    assert not a.text_input(key="client_city_query").value
    assert "client_selected_city" not in a.session_state


def test_lunar_birth_city_handles_dst_and_restores_zone():
    a = _app()
    a.text_input(key="client_name").set_value("Synthetic").run()
    a.radio(key="client_calendar").set_value("lunar").run()
    a.number_input(key="client_lunar_year").set_value(2021)
    a.selectbox(key="client_lunar_month").set_value(10)
    a.selectbox(key="client_lunar_day").set_value(3)
    a.time_input(key="client_birth_time").set_value(dt.time(1, 30))
    a.text_input(key="client_city_query").set_value("纽约").run()
    ny = search("纽约")[0]
    a.selectbox(key="client_city_choice").set_value(ny.label).run()
    assert a.selectbox(key="client_fold").value is None
    a.selectbox(key="client_fold").set_value(1).run()
    a.button(key="generate").click().run()
    saved = a.session_state["draft_meta"]["client"]
    assert saved["birth_date"] == dt.date(2021, 11, 7)
    assert saved["tz"] == ny.zone and saved["fold"] == 1
    a.text_input(key="client_city_query").set_value("香港").run()
    a.selectbox(key="client_city_choice").set_value(search("香港")[0].label).run()
    assert a.session_state["client_fold"] is None
    assert not a.session_state["approved_hash"]
    a.button(key="restore_0").click().run()
    assert not a.exception
    assert a.selectbox(key="client_tz").value == ny.zone
    assert a.selectbox(key="client_fold").value == 1
    assert a.text_input(key="client_birthplace").value == ny.label
    assert a.radio(key="client_calendar").value == "lunar"
    assert a.session_state["client_selected_city"] == ny
