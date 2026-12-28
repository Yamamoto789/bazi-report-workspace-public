"""Translate one closed-vocabulary model ballot into a validation sheet."""
import argparse
import json
from pathlib import Path

from expert_ledger import ROOT
from validate_cases import read_json, blind_sheet, read_sheet

STRENGTH = dict(zip("強弱中待", ("strong", "weak", "balanced", "review")))
PATTERN = dict(zip("正官 七殺 正財 偏財 食神 傷官 正印 偏印 建祿 陽刃 月劫 月比 未定 受阻 外格".split(),
                   "正官 七杀 正财 偏财 食神 伤官 正印 偏印 建禄 阳刃 月劫 月比 unresolved blocked exceptional".split(), strict=True))
METHOD = dict(zip("扶抑 格局 調候 病藥 暫緩".split(), ("balance", "pattern", "climate", "remedy", "defer")))
CHOICE = dict(zip("木火土金水", ("wood", "fire", "earth", "metal", "water")), 暫緩=None)


def cases():
    return read_json(ROOT / "docs/pilot-cases.json")


def questions():
    return "".join(f"{i:02d}{p.replace(' ', '')}\n" for i,p in enumerate(cases(), 1))


def convert(text, reviewer):
    lines = [line.split() for line in text.splitlines() if line.strip()]
    sheet = blind_sheet([dict(pillars=p) for p in cases()])
    sheet["reviewer"] = dict(id=reviewer, kind="model")
    if len(lines) != len(sheet["cases"]):
        raise ValueError("Expected exactly 84 responses")
    for i, (fields, row) in enumerate(zip(lines, sheet["cases"], strict=True), 1):
        if len(fields) != 6 or fields[0] != f"{i:02d}":
            raise ValueError(f"Expected six fields in order at row {i}")
        _, strength, pattern, stem, school, choice = fields
        try:
            row.update(decision="defer" if choice == "暫緩" else "select", primary=CHOICE[choice],
                       layers=dict(strength=STRENGTH[strength], pattern=PATTERN[pattern],
                                   climate="review" if stem == "待" else stem, school=METHOD[school]))
        except KeyError as exc:
            raise ValueError(f"Unknown label on row {i}") from exc
    read_sheet(sheet)
    return sheet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewer")
    parser.add_argument("ballot", type=Path, nargs="?")
    parser.add_argument("-o", type=Path, required=True)
    args = parser.parse_args()
    if bool(args.reviewer) != bool(args.ballot):
        parser.error("Supply both reviewer ID and ballot, or neither to export questions")
    try:
        result = (json.dumps(convert(args.ballot.read_text(encoding="utf-8-sig"), args.reviewer),
                             ensure_ascii=False, indent=2) + "\n" if args.ballot else questions())
        with args.o.open("x", encoding="utf-8") as f:
            f.write(result)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
