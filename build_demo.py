"""Build the offline, synthetic-only web demo. No access to workstation client state."""
import datetime as dt
import json
from pathlib import Path
from shutil import copyfile

from bazi_engine import ENGINE_VERSION, calculate_bazi, derive_column
from bazi_core import analyze_core
from bazi_period import analyze_period

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "tmp" / "bazi-demo" / "dist"
SAMPLES = [(2, 2, 1), (26, 2, 1), (34, 2, 2), (1, 2, 10), (36, 3, 2)]


def chart_for(index):
    return calculate_bazi(dt.date(1980, 1, 1) + dt.timedelta(days=109 * index),
                          dt.time(index % 24, 32), "Asia/Shanghai", "Female" if index % 2 else "Male")


def column(p):
    return [p["ganzhi"], p["ten_god"], p["stem_element"], p["branch_element"],
            "".join(h["stem"] for h in p["hidden"])]


def events(t):
    return [[e["kind"], e["chars"], e["state"], e["element"], e["reasons"], e["positions"]]
            for e in t["events"]]


def pack(c, a, di, yi):
    rows = []
    r = analyze_period(c, a, di, yi)
    annual = c["luck"]["da_yun"][di]["liu_nian"][yi] if yi is not None else None
    for x in r["changes"]:
        p = x["after"]
        rows.append([p["elements"], x["before"], p["grade"], p["positions"]])
    return dict(adverse=(r["remedy"] or {}).get("adverse", []), status=r["status"], primary=r["primary"], start=r["start"], end=r["end"],
                year=annual and annual["year"], changes=rows, events=events(r["transform"]),
                pressures=[[p["path"], p["grade"], p["element"], p["actor"]]
                           for p in (r["remedy"] or {}).get("pressures", [])],
                pillar=column(derive_column(list(r["columns"].values())[-1], c["day_master"]["stem"])))


def build_sample(i, di, yi):
    c = chart_for(i)
    a = analyze_core(c)
    y = a["yongshen"]
    cycles = []
    for n, d in enumerate(c["luck"]["da_yun"]):
        cycles.append(dict(**pack(c, a, n, None), years=[
            pack(c, a, n, j) for j in range(len(d["liu_nian"]))]))
    return dict(default=[di, yi], pillars=[column(p) for p in c["pillars"].values()],
                strength=a["strength"]["status"], pattern=y.get("pattern_god"),
                primary=y["decision"]["primary"], tier=y["decision"]["tier"],
                cycles=cycles, events=events(a["transform"]))


if __name__ == "__main__":
    DEST.mkdir(exist_ok=True, parents=True)
    for name in ("index.html", "style.css", "app.js"):
        copyfile(ROOT / "demo" / name, DEST / name)
    data = dict(version=ENGINE_VERSION, cases=[build_sample(*args) for args in SAMPLES])
    (DEST / "cases.js").write_text("const DATA=" + json.dumps(data, ensure_ascii=False,
                                    separators=(",", ":")) + ";\n", encoding="utf-8")
