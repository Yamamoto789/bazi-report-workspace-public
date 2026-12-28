"""Private, append-only review history. No chart, question or model dependency."""
from contextlib import contextmanager, closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3

from classical_reasoning import CHART, exception_parts, proposition
from private_library import home, normalize
from rule_graph import direction_claim
from source_review import Claim, METHODS, _chapter_frames, _verified_chapters

CATEGORIES = ("用神", "旺衰", "格局", "調候", "病藥", "合化", "其他")
GROUPS = dict(day="旺衰", season="旺衰", month="格局", climate="調候", balance="病藥", combination="合化")
STATES = dict(pending="待審", approved="已核准", rejected="已駁回", revoked="已撤回")
TRANSITIONS = {"pending": ("approve", "reject"), "approved": ("revoke",),
               "rejected": (), "revoked": ()}


def path():
    root = home().resolve()
    db = root / "rules-v1.sqlite3"
    if root.is_relative_to(Path(__file__).resolve().parent) or db.is_symlink():
        raise ValueError("規則庫須位於專案外，不能使用資料庫連結。")
    return db


def dump(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def digest(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def scan(library, book=None):
    """Extract propositions before any interpretation. Verify live texts even on reimport."""
    methods = [Claim(k, label, "通則", yes, no) for k,(label,yes,no) in METHODS.items()]
    rejected, entries = set(), {}
    for docs in _verified_chapters(library, book, rejected):
        for frame, p in _chapter_frames(docs):
            if frame.uncertain or re.search(CHART, normalize(frame.quote + frame.premise)):
                continue
            pairs = [(c, frame) for c in methods]
            if extra := direction_claim(frame, Claim):
                pairs.append(extra)
            for claim, statement in pairs:
                parsed = proposition(claim, statement)
                if not parsed:
                    continue
                prefix, polarity = parsed
                if not prefix and claim.code.startswith("preference-"):
                    continue
                unless, override = exception_parts(frame.exception)
                fields = dict(topic=claim.code, premise=prefix, direction=polarity,
                              exception=unless, override=override)
                key = digest({k:normalize(v) for k,v in fields.items()})
                entry = entries.setdefault(key, dict(**fields, label=claim.label, sources={}))
                source = dict(**p, offset=frame.offset, quote=frame.quote)
                entry["sources"][digest(source)] = source
    return entries, rejected


@contextmanager
def _db(write=False):
    db = path()
    if not write and not db.exists():
        yield None
        return
    db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(db, os.O_RDWR | (os.O_CREAT if write else 0) | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        if os.fstat(fd).st_nlink != 1:
            raise ValueError("請勿共用資料庫硬連結。")
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
    finally:
        os.close(fd)
    with closing(sqlite3.connect(db)) as con, con:
        con.row_factory = sqlite3.Row
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if write:
            con.execute("CREATE TABLE IF NOT EXISTS rules (id TEXT PRIMARY KEY, original TEXT)")
            con.execute("""CREATE TABLE IF NOT EXISTS sources
                         (rule TEXT, sid TEXT, source TEXT, PRIMARY KEY(rule,sid))""")
            con.execute("""CREATE TABLE IF NOT EXISTS versions
                         (rule TEXT, version INTEGER, at TEXT DEFAULT CURRENT_TIMESTAMP,
                          state TEXT, category TEXT, wording TEXT, actor TEXT, note TEXT,
                          verified TEXT, PRIMARY KEY(rule,version))""")
        yield con


def collect(library, book=None):
    entries, rejected = scan(library, book)
    added = refs = 0
    if entries:
        with _db(True) as db:
            for key, item in entries.items():
                sources = item.pop("sources")
                if db.execute("INSERT OR IGNORE INTO rules VALUES (?,?)", (key, dump(item))).rowcount:
                    added += 1
                    text = ("支持" if item["direction"] == "supports" else "反對") + "「" + item["label"] + "」"
                    db.execute("""INSERT INTO versions(rule,version,state,category,wording,actor,note,verified)
                                  VALUES (?,1,'pending',?,?,'extract','','[]')""",
                               (key, GROUPS.get(item["topic"], "用神"), text))
                for sid, source in sources.items():
                    refs += db.execute("INSERT OR IGNORE INTO sources VALUES (?,?,?)",
                                       (key, sid, dump(source))).rowcount
    return added, refs, len(rejected)


def catalog(live=None):
    with _db() as db:
        if db is None:
            return {}
        rows = {r["id"]:dict(original=json.loads(r["original"]), sources={}, history=[])
                for r in db.execute("SELECT * FROM rules ORDER BY rowid")}
        for r in db.execute("SELECT * FROM sources"):
            rows[r["rule"]]["sources"][r["sid"]] = json.loads(r["source"])
        for r in db.execute("SELECT * FROM versions ORDER BY version"):
            rows[r["rule"]]["history"].append(dict(r) | {"verified": json.loads(r["verified"])})
    for key, row in rows.items():
        last = row["history"][-1]
        current = (live or {}).get(key, {}).get("sources", {})
        matches = sorted(row["sources"].keys() & current.keys())
        row.update(last, matches=matches, active=last["state"] == "approved" and
                   bool(set(matches).intersection(last["verified"])))
    return rows


def decide(key, version, action, actor, note, *, category=None, wording=None, library=None, book=None):
    if not re.fullmatch(r"(maint|pro)-[0-9]{2,3}", actor) or not note.strip() or len(note) > 240:
        raise ValueError("請填覆核代號（如 pro-01）與 1 至 240 字的理由。")
    live = scan(library, book)[0] if action == "approve" and library is not None else {}
    with _db(True) as db:
        prior = db.execute("SELECT * FROM versions WHERE rule=? ORDER BY version DESC LIMIT 1", (key,)).fetchone()
        if not prior or prior["version"] != version:
            raise ValueError("規則版本已變更，請重新查看。")
        verified = []
        if action == "revise":
            if category not in CATEGORIES or not wording or not wording.strip() or len(wording) > 300:
                raise ValueError("請選分類並填寫修訂內容。")
            state = "pending"
        elif action in TRANSITIONS[prior["state"]]:
            category, wording = prior["category"], prior["wording"]
            state = dict(approve="approved", reject="rejected", revoke="revoked")[action]
            if action == "approve":
                verified = sorted(r[0] for r in db.execute("SELECT sid FROM sources WHERE rule=?", (key,))
                                  if r[0] in live.get(key, {}).get("sources", {}))
                if not verified:
                    raise ValueError("找不到已收錄且符合現有轉錄的原文，無法核准。")
        else:
            raise ValueError("請先修訂並重新送審。")
        db.execute("""INSERT INTO versions(rule,version,state,category,wording,actor,note,verified)
                      VALUES (?,?,?,?,?,?,?,?)""", (key, version+1, state, category, wording.strip(),
                                                  actor, note.strip(), dump(verified)))
