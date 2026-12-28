"""Rebuild the offline GeoNames extract. See data/README.md for source and attribution."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from opencc import OpenCC

from birthplace import CATALOG, normalize

# Additional common regional names and spellings, keyed by GeoNames ID.
ALIASES = {
    "1642911": "雅加達", "1835848": "首爾", "1806776": "惠州", "1848354": "橫濱",
    "2147714": "雪梨 悉尼", "1819729": "香港 HongKong", "1821274": "澳門 Macao",
    "1529102": "烏魯木齊 Urumqi", "5128581": "紐約 NYC", "5368361": "洛杉磯 LA",
    "1668341": "台北 臺北", "1880252": "新加坡", "1850147": "東京",
    "5391959": "舊金山 三藩市", "1673820": "高雄", "1795565": "深圳", "12908892": "新北",
}
PROVINCES = dict(zip("01 02 03 04 05 06 07 08 09 10 11 12 13 14 15 16 18 19 20 21 22 23 24 25 26 28 29 30 31 32 33".split(),
                     "安徽 浙江 江西 江蘇 吉林 青海 福建 黑龍江 河南 河北 湖南 湖北 新疆 西藏 甘肅 廣西 貴州 遼寧 內蒙古 寧夏 北京 上海 山西 山東 陝西 天津 雲南 廣東 海南 四川 重慶".split()))
traditional, simplified = OpenCC("s2t"), OpenCC("t2s")


def build(source):
    regions = dict(line.split("\t")[:2] for line in
                   (source / "admin1CodesASCII.txt").read_text(encoding="utf-8").splitlines())
    with ZipFile(source / "cities15000.zip") as z:
        cities = [line.split("\t") for line in z.read("cities15000.txt").decode().splitlines()]
    rows = []
    for r in sorted(cities, key=lambda r: -int(r[14])):
        gid, city, ascii_name, aliases = r[:4]
        country, region, zone = r[8], r[10], r[17]
        admin = regions.get(country + "." + region, "")
        province = PROVINCES.get(region, "") if country == "CN" else ""
        extra = ALIASES.get(gid, "").split()
        han = [s for s in extra + aliases.split(",") if re.fullmatch("[一-鿿]{2,15}", s)]
        # Prefer the standard 市 form to historical nicknames.
        preferred = next((s[:-1] for s in han if len(s) > 2 and s.endswith("市")), "")
        if extra or not preferred:
            preferred = next(iter(han), "")
        name = (traditional.convert(preferred) + " " if preferred else "") + city
        area = province or admin
        label = " · ".join(filter(None, [name, area if area not in (city, traditional.convert(preferred)) else "", country]))
        keys = [city, ascii_name, city + admin, city + country, *extra]
        for alias in dict.fromkeys(han):
            for form in {traditional.convert(alias), simplified.convert(alias), alias}:
                keys.extend([form, form.removesuffix("市")])
            if country == "TW":
                for prefix in ("台灣", "台湾", "臺灣"):
                    keys.extend([prefix + alias, prefix + alias.removesuffix("市")])
            if province and province != preferred:
                for convert in (traditional.convert, simplified.convert):
                    keys.append(convert(province + alias))
        names = "|" + "|".join(sorted(set(filter(None, map(normalize, keys))))) + "|"
        # A recorded Xinjiang time may use either clock. Offer both explicitly.
        clocks = [(" · 北京時間", "Asia/Shanghai"), (" · 新疆時間", "Asia/Urumqi")] if province == "新疆" else [("", zone)]
        for suffix, tz in clocks:
            ZoneInfo(tz)
            rows.append([label + suffix, tz, round(float(r[5]), 4), names])
    counts = Counter(row[0] for row in rows)
    for row in rows:
        if counts[row[0]] > 1:
            row[0] += f" · {row[2]}°"
    CATALOG.write_text("[\n" + ",\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                                         for row in rows) + "\n]\n", encoding="utf-8")
    print(len(cities), "cities,", len(rows), "choices")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
