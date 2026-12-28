"""Send only reviewable prose. Reassemble the report and its facts locally."""
from __future__ import annotations

import json
import re
from collections import Counter

from report_builder import build_draft

# Section 1 contains the birth data. Sections 9 onward contain dates, sources,
# and the disclaimer. Only 2–8 are narrative sections eligible for assistance.
_HEADING = re.compile(r"(?m)^## [^\n]+\n")
_FACT = re.compile(r"R-[A-Z]+-\d+|[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]|\d+")
_KEYS = ("personality", "wealth", "marriage", "family", "career", "children", "guidance")


def _parts(text):
    headings = list(_HEADING.finditer(text))
    if len(headings) != 11:
        raise ValueError("Keep the original report headings / 请保留原有章节标题")
    return headings, {key: text[h.end():n.start()].strip()
                      for key, h, n in zip(_KEYS, headings[1:8], headings[2:9])}


def _local(meta, lang):
    return build_draft(meta["client"], lang, meta["generated_at"], meta["chart"],
                       meta["audience"], meta["depth"], meta["classical_mode"])


def prepare(meta, text, lang, task, instructions):
    headings, fields = _parts(text)
    expected, local_fields = _parts(_local(meta, lang))
    if [h[0] for h in headings] != [h[0] for h in expected]:
        raise ValueError("Keep the original report headings / 请保留原有章节标题")
    target = ("English" if lang == "中文" else "中文") if task == "translate" else lang
    client = meta["client"]
    protected = [client[k] for k in ("name", "birthplace", "tz", "fact_notes",
                                     "consultation_focus", "review_notes")]
    protected += [client["birth_date"].isoformat(), client["birth_time"].strftime("%H:%M")]

    def redact(value):
        for item in protected:
            for line in str(item).splitlines():
                if line.strip():
                    value = value.replace(line.strip(), "[…]")
        return value

    # Generated narrative has no identity fields. Avoid replacing coincidental
    # one-character names like 金 inside untouched element names or pillars.
    clean = {key: value if value == local_fields[key] else redact(value)
             for key, value in fields.items()}
    return json.dumps(clean, ensure_ascii=False, indent=2), target, redact(instructions)


def assemble(meta, text, task, payload, target, result):
    # Translation regenerates the protected material from the original local snapshot.
    base = _local(meta, target) if task == "translate" else text
    headings, _ = _parts(base)
    if task == "summarize":
        if not result.strip() or _HEADING.search(result):
            raise ValueError("Invalid summary / 摘要格式无效")
        known = Counter(_FACT.findall(payload))
        if any(token not in known for token in _FACT.findall(result)):
            raise ValueError("New numbers or pillars / 摘要含新增数字或干支")
        label = "摘要" if target == "中文" else "Summary"
        output = base[:headings[1].start()] + f"### {label}\n{result.strip()}\n\n" + base[headings[1].start():]
    else:
        original = json.loads(payload)
        try:
            edited = json.loads(result)
        except ValueError:
            raise ValueError("Invalid AI response / AI 回应格式错误") from None
        if not isinstance(edited, dict) or set(edited) != set(original):
            raise ValueError("Incomplete response / AI 回应缺少章节")
        chunks = [base[:headings[1].start()]]
        for key, heading in zip(_KEYS, headings[1:8]):
            value = edited[key]
            if (not isinstance(value, str) or not value.strip() or _HEADING.search(value)
                    or Counter(_FACT.findall(value)) != Counter(_FACT.findall(original[key]))):
                raise ValueError(f"Check numbers, pillars and IDs / 请核对数字、干支与编号 ({key})")
            chunks.append(heading[0] + value.strip() + "\n\n")
        output = "".join(chunks) + base[headings[8].start():]
    output = output.replace("本地模板引擎(确定性生成,未使用 AI)", "本地排盘，AI 辅助文字")
    output = output.replace("local template engine (deterministic, no LLM)", "local chart, AI-assisted text")
    return output
