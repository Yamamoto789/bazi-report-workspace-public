"""Optional local apparent solar clock, with east-positive longitude.

NOAA Global Monitoring Division, General Solar Position Calculations:
https://www.gml.noaa.gov/grad/solcalc/solareqns.PDF
Apply the fractional-year approximation at the UTC instant. Keep the civil
instant unchanged for solar terms and the luck schedule.
"""
import calendar
import datetime as dt
import math


def apparent_clock(instant: dt.datetime, longitude: float) -> tuple[dt.datetime, dict]:
    """Return a naive solar reading and audit data, including day rollover."""
    if instant.utcoffset() is None:
        raise ValueError("An aware birth instant is required.")
    if (isinstance(longitude, bool) or not isinstance(longitude, (float, int))
            or not -180 <= longitude <= 180):
        raise ValueError("经度应在 -180 至 180 之间 / Longitude must be between -180 and 180.")
    utc = instant.astimezone(dt.timezone.utc).replace(tzinfo=None)
    days = 366 if calendar.isleap(utc.year) else 365
    elapsed = (utc - dt.datetime(utc.year, 1, 1, 12)).total_seconds()
    angle = math.tau * elapsed / (days * 86400)
    equation = 229.18 * (0.000075 + 0.001868 * math.cos(angle)
                         - 0.032077 * math.sin(angle) - 0.014615 * math.cos(2 * angle)
                         - 0.040849 * math.sin(2 * angle))
    solar = utc + dt.timedelta(minutes=4 * longitude + equation)
    offset = (solar - instant.replace(tzinfo=None)).total_seconds() / 60
    # A visible review flag, not an error bound on the equation or input data.
    boundaries = [0, *range(1, 24, 2), 24]
    clock_minutes = (solar - dt.datetime.combine(solar.date(), dt.time())).total_seconds() / 60
    near = min(abs(clock_minutes - 60 * h) for h in boundaries) <= 2
    return solar, {
        "longitude": longitude, "solar_time": solar.strftime("%Y-%m-%d %H:%M:%S"),
        "equation_minutes": round(equation, 3), "correction_minutes": round(offset, 3),
        "near_boundary": near,
    }
