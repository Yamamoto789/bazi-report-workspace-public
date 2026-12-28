"""Build the static, client-side web demo. No access to workstation client state."""
import json
from pathlib import Path
from shutil import copyfile
from importlib.metadata import distribution
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from bazi_engine import ENGINE_VERSION, calculate_bazi
from birthplace import CATALOG
from lunar_input import MIN_YEAR, MAX_YEAR, to_solar
from lunar_python import LunarYear
from web_chart import view, sample_input

ROOT = Path(__file__).resolve().parent
DEST = ROOT / "tmp" / "bazi-demo" / "dist"
SAMPLES = [(2, 2, 1), (26, 2, 1), (34, 2, 2), (1, 2, 10), (36, 3, 2), (13, 2, 1), (32, 2, 1)]


def chart_for(index):
    return calculate_bazi(*sample_input(index))


# Only the public rules and the view adapter may enter the browser package.
MODULES = """lunar_input bazi_agent bazi_arbitration bazi_climate bazi_command bazi_conclusion bazi_core bazi_decision bazi_engine bazi_exceptional
bazi_flow bazi_forces bazi_interactions bazi_pattern bazi_peer bazi_period bazi_remedy
bazi_period_schools bazi_roles bazi_schools bazi_strength bazi_structure bazi_transform bazi_yongshen solar_clock web_chart""".split()


def package_runtime(dest):
    runtime = dest / "runtime"
    runtime.mkdir(exist_ok=True)
    pyodide = ROOT / "demo" / "node_modules" / "pyodide"
    if not pyodide.is_dir():
        raise SystemExit("Run npm ci --prefix demo --ignore-scripts before building the demo.")
    for filename in ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm",
                     "pyodide-lock.json", "python_stdlib.zip"):
        copyfile(pyodide / filename, runtime / filename)

    notices = ["Pyodide 0.29.3 (MPL-2.0) – source and license at "
               "https://github.com/pyodide/pyodide/tree/0.29.3",
               "CPython 3.13.2 – https://github.com/python/cpython/blob/v3.13.2/LICENSE"]
    zones = []
    with ZipFile(runtime / "engine.zip", "w") as archive:
        def add(name, data):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)

        for module in MODULES:
            add(module + ".py", (ROOT / (module + ".py")).read_bytes())
        for name in ("lunar_python", "tzdata"):
            package = distribution(name)
            for entry in sorted(package.files, key=str):
                path = str(entry)
                if ".dist-info/licenses/" in path:
                    notices.append(f"{name} {package.version}\n{entry.read_text()}")
                elif path.startswith(name + "/") and path.endswith(".py"):
                    add(path, entry.read_binary())
                elif path.startswith("tzdata/zoneinfo/") and "__pycache__" not in path:
                    data = entry.read_binary()
                    if data.startswith(b"TZif"):
                        zones.append(path.removeprefix("tzdata/zoneinfo/"))
                        add(path, data)
    notices.append((CATALOG.parent / "README.md").read_text(encoding="utf-8"))
    (dest / "licenses.txt").write_text("\n\n".join(notices), encoding="utf-8")
    return zones


def lunar_months():
    # Small local preview table. The worker independently validates the submitted date.
    return {year: [[m.getMonth(), m.getDayCount(),
                    to_solar(year, abs(m.getMonth()), 1, m.getMonth() < 0).isoformat()]
                   for m in LunarYear.fromYear(year).getMonthsInYear()]
            for year in range(MIN_YEAR, MAX_YEAR + 1)}


def build(dest):
    dest.mkdir(exist_ok=True, parents=True)
    zones = package_runtime(dest)
    for name in ("index.html", "style.css", "app.js", "intake.js", "input.js", "worker.js"):
        copyfile(ROOT / "demo" / name, dest / name)
    copyfile(CATALOG, dest / "cities.json")
    data = dict(version=ENGINE_VERSION, zones=zones, lunar=lunar_months(), samples=[i for i, _, _ in SAMPLES],
                cases=[view(chart_for(i), di, yi) for i, di, yi in SAMPLES])
    (dest / "cases.js").write_text("const DATA=" + json.dumps(data, ensure_ascii=False,
                                    separators=(",", ":")) + ";\n", encoding="utf-8")


if __name__ == "__main__":
    build(DEST)
