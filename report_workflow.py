"""Session-local, self-contained report snapshots. No disk or shared cache."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import uuid
from copy import deepcopy


def digest(*parts) -> str:
    data = json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()


def make_meta(client, chart, audience, mode, generated_at):
    return {"id": uuid.uuid4().hex, "client": deepcopy(client), "chart": deepcopy(chart),
            "generated_at": generated_at, "audience": audience, "depth": "detailed",
            "classical_mode": mode, "ai_used": False}


def fingerprint(state):
    return digest(state.draft_meta, state.draft_lang, state.draft_text)


def matches(state, client, lang, audience, mode):
    meta = state.draft_meta
    return bool(meta and meta.get("chart") and meta["client"] == client
                and state.draft_lang == lang and meta["audience"] == audience
                and meta["classical_mode"] == mode)


def snapshot(meta, lang, text, approved=False):
    return dict(meta=deepcopy(meta), lang=lang, text=text, approved=approved,
                audience=meta["audience"], depth=meta["depth"],
                classical_mode=meta["classical_mode"],
                saved_at=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


def invalidate(state):
    state.edited_after = False
    state.approved_hash = None
    state.ai_result = None
    state.pdf_cache = None
    state.pop("confirmed_time", None)


def preserve_edits(state):
    if (state.draft_meta and state.draft_text.strip()
            and fingerprint(state) != state.get("saved_fingerprint")):
        state.versions.append(snapshot(state.draft_meta, state.draft_lang, state.draft_text))
        state.saved_fingerprint = fingerprint(state)


def load_draft(state, version):
    invalidate(state)
    state.draft_meta = deepcopy(version["meta"])
    state.draft_lang = version["lang"]
    state.draft_text = version["text"]
    state.saved_fingerprint = fingerprint(state)


def filename(meta, lang, approval):
    name = re.sub(r"[^\w-]+", "_", meta["client"]["name"].strip())[:60] or "client"
    audience = "INTERNAL" if meta["audience"] == "internal" else "CLIENT"
    return f"bazi_report_{name}_{audience}_{'zh' if lang == '中文' else 'en'}_{approval[:10]}"
