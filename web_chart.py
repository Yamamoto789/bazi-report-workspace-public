"""Compact view shared by precomputed examples and the browser worker."""
import datetime as dt
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from bazi_engine import calculate_bazi, current_luck_index, derive_column, local_time_status
from bazi_core import analyze_core
from bazi_arbitration import arbitrate
from bazi_conclusion import TIERS, comparison, conclude, period_assessment
from bazi_schools import analyze_schools


def column(p):
    return [p["ganzhi"], p["ten_god"], p["stem_element"], p["branch_element"],
            "".join(h["stem"] for h in p["hidden"])]


def events(t):
    return [[e["kind"], e["chars"], e["state"], e["element"], e["reasons"], e["positions"]]
            for e in (t or {}).get("events", [])]


def pack(c, a, di, yi):
    rows = []
    r, methods, final = period_assessment(c, a, (di, yi))
    dynamic = {k:methods[k] for k in ("summary","changes","conditions","counter")}
    dynamic["methods"] = [[m["name"],m["summary"]] for m in methods["methods"]]
    annual = c["luck"]["da_yun"][di]["liu_nian"][yi] if yi is not None else None
    for x in r["changes"]:
        p = x["after"]
        rows.append([p["elements"], x["before"], p["grade"], p["positions"]])
    return dict(dynamic=dynamic, adverse=(r["remedy"] or {}).get("adverse", []), baseline_status=r["status"],
                status=final["status"], primary=final["primary"], conclusion=final, comparison=comparison(final),
                start=r["start"], end=r["end"],
                year=annual and annual["year"], changes=rows, events=events(r["transform"]),
                pressures=[[p["path"], p["grade"], p["element"], p["actor"]]
                           for p in (r["remedy"] or {}).get("pressures", [])],
                pillar=column(derive_column(list(r["columns"].values())[-1], c["day_master"]["stem"])))


def view(c, di, yi):
    a = analyze_core(c)
    y = a["yongshen"]
    cycles = []
    for n, d in enumerate(c["luck"]["da_yun"]):
        cycles.append(dict(**pack(c, a, n, None), years=[
            pack(c, a, n, j) for j in range(len(d["liu_nian"]))]))
    methods = analyze_schools(c, a)
    ruling = arbitrate(c, a, methods)
    final = conclude(ruling)
    return dict(schools=methods, arbitration=ruling, conclusion=final,
                default=[di, yi], pillars=[column(p) for p in c["pillars"].values()],
                strength=a["strength"]["status"], pattern=y.get("pattern_god"),
                primary=final["primary"], tier=TIERS[final["status"]],
                cycles=cycles, events=events(a["transform"]))


def select_period(chart, today):
    cycles = chart["luck"]["da_yun"]
    index = current_luck_index(chart, today)
    day = today.isoformat()
    if index < 0:
        if day < cycles[0]["start_date"]:
            return 0, None, "尚未起運，先顯示第一步大運。"
        return len(cycles) - 1, None, "今日已超出八步大運，先顯示最後一步。"
    annual = next(i for i, year in enumerate(cycles[index]["liu_nian"])
                  if year["start_date"] <= day < year["end_date"])
    return index, annual, ""


def sample_input(index):
    return (dt.date(1980, 1, 1) + dt.timedelta(days=109 * index),
            dt.time(index % 24, 32), "Asia/Shanghai", "Female" if index % 2 else "Male")


def cast(raw):
    """Accept data only. Never reflect untrusted input into the HTML renderer."""
    try:
        data = json.loads(raw)
        question = data.get("question")
        if question is not None and (not isinstance(question, str) or not question.strip() or len(question) > 400):
            return '{"error":"question"}'
        if question and "sample" in data:
            day, clock, zone, gender = sample_input(data["sample"])
            data.update(date=day.isoformat(), time=clock.isoformat(), zone=zone, gender=gender, sect=2)
        if "lunar" in data:
            from lunar_input import to_solar
            lunar = data["lunar"]
            if not isinstance(lunar, list) or len(lunar) != 4:
                return '{"error":"lunar"}'
            try:
                day = to_solar(*lunar)
            except ValueError:
                return '{"error":"lunar"}'
            if day.isoformat() != data["date"]:
                return '{"error":"lunar"}'
        else:
            day = dt.date.fromisoformat(data["date"])
        clock = dt.time.fromisoformat(data["time"])
        zone = data["zone"]
        if day.year < 1900 or clock.tzinfo is not None:
            return '{"error":"invalid"}'
        status = local_time_status(day, clock, zone)
        fold = data.get("fold")
        if status == "gap" or (status == "ambiguous" and fold is None):
            return json.dumps(dict(error=status))
        instant = dt.datetime.combine(day, clock, ZoneInfo(zone)).replace(fold=fold or 0)
        now = dt.datetime.now(dt.timezone.utc)
        if instant > now:
            return '{"error":"future"}'
        chart = calculate_bazi(day, clock, zone, data["gender"], data["sect"], fold,
                               longitude=data.get("longitude"))
    except (TypeError, ValueError, KeyError, ZoneInfoNotFoundError, OverflowError):
        return '{"error":"invalid"}'
    today = now.astimezone(dt.timezone(dt.timedelta(hours=8))).date()
    if question:
        from bazi_agent import ask
        turn = ask(chart, question, data.get("history", [])[-12:], today=today)
        return json.dumps(turn, ensure_ascii=False)
    di, yi, note = select_period(chart, today)
    result = view(chart, di, yi)
    result.update(direction=chart["luck"]["direction"], start=chart["luck"]["start_solar_date"],
                  dst=chart["meta"]["dst_minutes"], solar=chart["meta"].get("solar"), note=note)
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
