#!/usr/bin/env python3
import argparse
import collections
import datetime
import hashlib
import json
import os
import re
import sqlite3
import sys

HOME = os.path.expanduser("~")
DEFAULT_MEMORY_DB = os.path.join(HOME, ".local", "share", "opencode", "memory.db")
DEFAULT_SOURCE_DB = os.path.join(HOME, ".local", "share", "opencode", "opencode.db")

STOPWORDS = {
    "that", "this", "with", "from", "have", "will", "would", "could", "should",
    "about", "when", "where", "which", "what", "make", "like", "just", "please",
    "hello", "thanks", "okay", "your", "yours", "does", "then", "than", "them",
    "they", "been", "were", "into", "over", "under", "more", "most", "other",
    "some", "such", "only", "also", "well", "back", "even", "still", "there",
    "their", "because", "through", "before", "after", "between", "without",
    "within", "along", "being", "both", "each", "every", "first", "great",
    "hand", "know", "last", "long", "many", "much", "never", "only", "same",
    "take", "tell", "thing", "think", "three", "today", "very", "want", "year",
    "file", "files", "code", "data", "line", "lines", "page", "work", "works",
    "using", "used", "use", "get", "got", "add", "one", "two", "new", "now",
    "all", "any", "can", "had", "has", "her", "him", "his", "how", "its", "let",
    "not", "out", "own", "per", "run", "see", "set", "she", "too", "try", "way",
    "yes", "yet", "you", "are", "but", "for", "had", "may", "nor", "off", "our",
}
ALLCAPS_EXCLUDE = {"ID", "DM", "BOT", "OK", "AI", "URL", "API", "JSON", "SQL", "HTML", "CSS", "JS"}
FILE_RE = re.compile(r"[\w\-/\.]+\.(?:py|php|sql|txt|db|json|sh|html|css|js|ts|tsx|mjs|yaml|yml|toml|rs|go|md)\b", re.I)
QUOTED_RE = re.compile(r"""['"`]([^'"`\n\r]{3,80})['"`]""")
ALLCAPS_RE = re.compile(r"\b[A-Z]{2,}(?:-\d+)?\b")
TOKEN_RE = re.compile(r"\w[\w.\-/]*")
WORD_SPLIT_RE = re.compile(r"\W+")

CATEGORIES = [
    ("[BUGS, ERRORS & FIXES]", ("bug", "error", "traceback", "exception", "crash", "regression", "failing")),
    ("[TESTS & VERIFICATION]", ("test", "pytest", "lint", "typecheck", "coverage", "verify")),
    ("[ARCHITECTURE & DESIGN]", ("architecture", "refactor", "module", "interface", "schema", "design")),
    ("[TOOLING, BUILD & ENVIRONMENT]", ("npm", "pip", "python", "sqlite", "mysql", "mariadb", "termux", "build", "deploy", "server", "config", "cli", "shelby", "bot", "discord", "telegram")),
    ("[REQUIREMENTS & DECISIONS]", ("decided", "decision", "must", "todo", "preference", "requirement")),
]
DEFAULT_CATEGORY = "[SESSION NOTES & CONVENTIONS]"


def memory_db_path():
    return os.environ.get("OPENCODE_MEMORY_DB") or DEFAULT_MEMORY_DB


def source_db_path():
    return os.environ.get("OPENCODE_MEMORY_SOURCE_DB") or DEFAULT_SOURCE_DB


def connect_memory(path=None):
    p = path or memory_db_path()
    parent = os.path.dirname(os.path.abspath(p))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


def _fts_available(conn):
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='session_fts'").fetchone()
    if row:
        return True
    try:
        conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS session_fts USING fts5("
            "session_id UNINDEXED, title, category, topics_text, user_text)"
        )
        conn.commit()
        return True
    except sqlite3.Error:
        return False


def ensure_schema(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS sessions ("
        "session_id TEXT PRIMARY KEY, title TEXT, slug TEXT, directory TEXT, "
        "parent_id TEXT, agent TEXT, model_id TEXT, provider_id TEXT, category TEXT, "
        "created_ms INTEGER, updated_at_ms INTEGER, message_count INTEGER, "
        "source_stamp TEXT, first_prompt TEXT)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS messages ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, "
        "source_message_id TEXT, time_ms INTEGER, text TEXT, "
        "UNIQUE(session_id, source_message_id))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS topics ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, topic TEXT, "
        "weight REAL, kind TEXT, UNIQUE(session_id, topic))"
    )
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_topics_topic ON topics(topic)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_updated ON sessions(updated_at_ms DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session_time ON messages(session_id, time_ms)")
    fts = 1 if _fts_available(conn) else 0
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('fts', ?)", (str(fts),))
    conn.commit()
    return bool(fts)


def _classify_category(text_lower):
    for name, keywords in CATEGORIES:
        for kw in keywords:
            if kw in text_lower:
                return name
    return DEFAULT_CATEGORY


def _extract_topics(title, texts):
    title = title or ""
    joined = "\n".join(texts)
    weighted = {}
    kinds = {}

    def add(topic, kind, weight):
        topic = topic.strip().strip(".,:;()[]{}<>\"'`")
        if not topic:
            return
        key = topic.lower()
        weighted[key] = weighted.get(key, 0.0) + float(weight)
        rank = {"file": 3, "entity": 2, "keyword": 1}
        if rank.get(kind, 0) > rank.get(kinds.get(key, "keyword"), 0):
            kinds[key] = kind

    for tok in WORD_SPLIT_RE.split(title.lower()):
        if len(tok) >= 4 and tok.isalpha() and tok not in STOPWORDS:
            add(tok, "keyword", 3.0)
    for tok in WORD_SPLIT_RE.split(joined.lower()):
        if len(tok) >= 4 and tok.isalpha() and tok not in STOPWORDS:
            add(tok, "keyword", 1.0)
    for text, mult in ((title, 3.0), (joined, 1.0)):
        for m in FILE_RE.findall(text):
            add(m, "file", mult)
        for m in QUOTED_RE.findall(text):
            q = " ".join(m.split())
            if len(q) >= 3:
                add(q, "entity", mult)
        for m in ALLCAPS_RE.findall(text):
            if m not in ALLCAPS_EXCLUDE and len(m) >= 3:
                add(m, "entity", mult)
    items = sorted(weighted.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
    return [(topic, weight, kinds.get(topic, "keyword")) for topic, weight in items]


def _load_source():
    src = source_db_path()
    if not os.path.exists(src):
        return {}
    uri = "file:" + src + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    sessions = {}
    order = []
    try:
        q = (
            "SELECT s.id,s.title,s.slug,s.directory,s.parent_id,s.agent,s.time_created,"
            "s.time_updated,s.model,m.id AS mid,m.time_created AS mtime,p.id AS pid,"
            "p.time_created AS ptime,json_extract(p.data,'$.text') AS text "
            "FROM session s "
            "JOIN message m ON m.session_id=s.id "
            "JOIN part p ON p.message_id=m.id AND p.session_id=s.id "
            "WHERE json_extract(m.data,'$.role')='user' "
            "AND json_extract(p.data,'$.type')='text' "
            "ORDER BY s.time_created,s.id,m.time_created,m.id,p.time_created,p.id"
        )
        for r in conn.execute(q):
            sid = r["id"]
            if sid not in sessions:
                sessions[sid] = {
                    "session_id": sid,
                    "title": r["title"] or "",
                    "slug": r["slug"] or "",
                    "directory": r["directory"] or "",
                    "parent_id": r["parent_id"],
                    "agent": r["agent"] or "",
                    "created_ms": r["time_created"] or 0,
                    "updated_at_ms": r["time_updated"] or 0,
                    "model_raw": r["model"],
                    "messages": {},
                    "message_order": [],
                }
                order.append(sid)
            sess = sessions[sid]
            if r["time_updated"] and r["time_updated"] > sess["updated_at_ms"]:
                sess["updated_at_ms"] = r["time_updated"]
            mid = r["mid"]
            if mid not in sess["messages"]:
                sess["messages"][mid] = {"time_ms": r["mtime"] or 0, "parts": []}
                sess["message_order"].append(mid)
            if r["text"] is not None:
                sess["messages"][mid]["parts"].append(r["text"])
    finally:
        conn.close()
    out = {}
    for sid in order:
        sess = sessions[sid]
        msgs = []
        for mid in sess["message_order"]:
            m = sess["messages"][mid]
            text = "\n".join(m["parts"])
            if text.strip():
                msgs.append({"source_message_id": mid, "time_ms": m["time_ms"], "text": text})
        if msgs:
            sess["user_messages"] = msgs
            out[sid] = sess
    return out


def _stamp(sess):
    h = hashlib.sha256()
    meta = (sess["session_id"], sess["title"], sess["slug"], sess["directory"],
            sess["parent_id"] or "", sess["agent"], str(sess["updated_at_ms"]),
            str(sess["model_raw"] or ""))
    h.update("\0".join(meta).encode("utf-8", "ignore"))
    for m in sess["user_messages"]:
        h.update(b"\0")
        h.update(str(m["source_message_id"]).encode("utf-8", "ignore"))
        h.update(b"\0")
        h.update(str(m["time_ms"]).encode("utf-8", "ignore"))
        h.update(b"\0")
        h.update(m["text"].encode("utf-8", "ignore"))
    return h.hexdigest()


def _model_fields(raw):
    if not raw:
        return "", ""
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return str(data.get("id") or ""), str(data.get("providerID") or "")
    except Exception:
        pass
    return "", ""


def _delete_session(conn, session_id, has_fts):
    conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
    conn.execute("DELETE FROM topics WHERE session_id=?", (session_id,))
    conn.execute("DELETE FROM sessions WHERE session_id=?", (session_id,))
    if has_fts:
        try:
            conn.execute("DELETE FROM session_fts WHERE session_id=?", (session_id,))
        except sqlite3.Error:
            pass


def ingest(force=False):
    conn = connect_memory()
    try:
        has_fts = ensure_schema(conn)
        source = _load_source()
        if not source:
            row = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()
            return {"sessions": int(row[0]), "messages": int(conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]),
                    "topics": int(conn.execute("SELECT COUNT(*) FROM topics").fetchone()[0]),
                    "ingested_sessions": 0, "skipped_sessions": 0}
        existing = {}
        for r in conn.execute("SELECT session_id, source_stamp FROM sessions"):
            existing[r["session_id"]] = r["source_stamp"]
        ingested = 0
        skipped = 0
        for sid, sess in source.items():
            stamp = _stamp(sess)
            if not force and existing.get(sid) == stamp:
                skipped += 1
                continue
            _delete_session(conn, sid, has_fts)
            texts = [m["text"] for m in sess["user_messages"]]
            joined = "\n".join(texts)
            category = _classify_category((sess["title"] + "\n" + joined).lower())
            topics = _extract_topics(sess["title"], texts)
            model_id, provider_id = _model_fields(sess["model_raw"])
            conn.execute(
                "INSERT INTO sessions(session_id,title,slug,directory,parent_id,agent,"
                "model_id,provider_id,category,created_ms,updated_at_ms,message_count,"
                "source_stamp,first_prompt) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (sid, sess["title"], sess["slug"], sess["directory"], sess["parent_id"],
                 sess["agent"], model_id, provider_id, category, sess["created_ms"],
                 sess["updated_at_ms"], len(texts), stamp, texts[0] if texts else ""),
            )
            conn.executemany(
                "INSERT OR IGNORE INTO messages(session_id,source_message_id,time_ms,text) VALUES(?,?,?,?)",
                [(sid, m["source_message_id"], m["time_ms"], m["text"]) for m in sess["user_messages"]],
            )
            conn.executemany(
                "INSERT OR REPLACE INTO topics(session_id,topic,weight,kind) VALUES(?,?,?,?)",
                [(sid, t, w, k) for t, w, k in topics],
            )
            if has_fts:
                try:
                    conn.execute(
                        "INSERT INTO session_fts(session_id,title,category,topics_text,user_text) VALUES(?,?,?,?,?)",
                        (sid, sess["title"], category, ", ".join(t for t, _, _ in topics), joined),
                    )
                except sqlite3.Error:
                    has_fts = False
            ingested += 1
        for sid in list(existing.keys()):
            if sid not in source:
                _delete_session(conn, sid, has_fts)
        conn.commit()
        return {
            "sessions": int(conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]),
            "messages": int(conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]),
            "topics": int(conn.execute("SELECT COUNT(*) FROM topics").fetchone()[0]),
            "ingested_sessions": ingested,
            "skipped_sessions": skipped,
        }
    finally:
        conn.close()


def _query_tokens(query):
    raw = TOKEN_RE.findall(query or "")
    seen = []
    for tok in raw:
        t = tok.strip(".-/")
        if len(t) >= 3 and t.lower() not in seen:
            seen.append(t.lower())
    return seen


def _has_token(haystack_lower, token):
    if not haystack_lower:
        return False
    if re.fullmatch(r"[a-z0-9_]+", token):
        return token in WORD_SPLIT_RE.split(haystack_lower)
    return token in haystack_lower


def _snippet(messages_with_text, tokens):
    chosen = ""
    for text in messages_with_text:
        low = text.lower()
        if any(_has_token(low, tok) or tok in low for tok in tokens):
            chosen = text
            break
    if not chosen and messages_with_text:
        chosen = messages_with_text[0]
    return " ".join(chosen.split())[:240]


def _topics_for(conn, session_id):
    rows = conn.execute(
        "SELECT topic, weight FROM topics WHERE session_id=? ORDER BY weight DESC, topic ASC",
        (session_id,),
    ).fetchall()
    return [(r["topic"], float(r["weight"] or 0)) for r in rows]


def _result(conn, row, score):
    topics = _topics_for(conn, row["session_id"])
    return {
        "session_id": row["session_id"],
        "title": row["title"] or "",
        "directory": row["directory"] or "",
        "slug": row["slug"] or "",
        "category": row["category"] or "",
        "topics": [t for t, _ in topics],
        "snippet": "",
        "score": round(float(score), 3),
        "updated_at_ms": int(row["updated_at_ms"] or 0),
        "created_at_ms": int(row["created_ms"] or 0),
        "message_count": int(row["message_count"] or 0),
    }


def search(query, limit=5, exclude_session_id=None):
    ingest()
    tokens = _query_tokens(query)
    if not tokens:
        return []
    try:
        limit = max(1, min(20, int(limit)))
    except Exception:
        limit = 5
    conn = connect_memory()
    try:
        has_fts = ensure_schema(conn)
        candidates = set()
        if has_fts:
            expr = " OR ".join('"' + tok.replace('"', '""') + '"' for tok in tokens)
            try:
                for r in conn.execute("SELECT session_id FROM session_fts WHERE session_fts MATCH ?", (expr,)):
                    candidates.add(r[0])
            except sqlite3.Error:
                pass
        for tok in tokens:
            for r in conn.execute(
                "SELECT session_id FROM sessions WHERE instr(lower(title),?)>0 "
                "OR instr(lower(category),?)>0 OR instr(lower(first_prompt),?)>0",
                (tok, tok, tok),
            ):
                candidates.add(r[0])
            for r in conn.execute(
                "SELECT session_id FROM topics WHERE instr(lower(topic),?)>0", (tok,)
            ):
                candidates.add(r[0])
            for r in conn.execute(
                "SELECT DISTINCT session_id FROM messages WHERE instr(lower(text),?)>0", (tok,)
            ):
                candidates.add(r[0])
        if exclude_session_id:
            candidates.discard(exclude_session_id)
        results = []
        for sid in candidates:
            row = conn.execute("SELECT * FROM sessions WHERE session_id=?", (sid,)).fetchone()
            if not row:
                continue
            topics = _topics_for(conn, row["session_id"])
            topic_words = set()
            for t, _w in topics:
                topic_words.add(t.lower())
                for piece in WORD_SPLIT_RE.split(t.lower()):
                    if piece:
                        topic_words.add(piece)
            title_words = set(WORD_SPLIT_RE.split((row["title"] or "").lower()))
            category_low = (row["category"] or "").lower()
            title_low = (row["title"] or "").lower()
            score = 0.0
            for tok in tokens:
                if tok in topic_words:
                    score += 4.0
                if tok in title_words or _has_token(title_low, tok):
                    score += 3.0
                if _has_token(category_low, tok) or tok in category_low:
                    score += 1.0
            msg_rows = conn.execute(
                "SELECT text FROM messages WHERE session_id=? ORDER BY time_ms, id", (sid,)
            ).fetchall()
            texts = [r["text"] or "" for r in msg_rows]
            joined_low = "\n".join(texts).lower()
            prompt_hits = 0
            for tok in tokens:
                prompt_hits += joined_low.count(tok)
            score += min(3.0, prompt_hits * 0.5)
            if score <= 0:
                continue
            res = _result(conn, row, score)
            res["snippet"] = _snippet(texts, tokens)
            results.append(res)
        results.sort(key=lambda r: (-r["score"], -r["updated_at_ms"], r["session_id"]))
        return results[:limit]
    finally:
        conn.close()


def related(session_id, limit=5):
    try:
        limit = max(1, min(20, int(limit)))
    except Exception:
        limit = 5
    conn = connect_memory()
    try:
        ensure_schema(conn)
        target = conn.execute("SELECT * FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        if not target:
            return []
        target_topics = {t.lower(): w for t, w in _topics_for(conn, session_id)}
        if not target_topics:
            return []
        cand_ids = set()
        for topic_low in target_topics.keys():
            for r in conn.execute(
                "SELECT session_id FROM topics WHERE lower(topic)=? OR instr(lower(topic),?)>0",
                (topic_low, topic_low),
            ):
                if r[0] != session_id:
                    cand_ids.add(r[0])
        results = []
        for sid in cand_ids:
            row = conn.execute("SELECT * FROM sessions WHERE session_id=?", (sid,)).fetchone()
            if not row:
                continue
            cand_topics = _topics_for(conn, sid)
            shared = 0.0
            for t, w in cand_topics:
                if t.lower() in target_topics:
                    shared += float(w)
            score = shared
            if (row["directory"] or "") and row["directory"] == target["directory"]:
                score += 2.0
            if score <= 0:
                continue
            msg_rows = conn.execute(
                "SELECT text FROM messages WHERE session_id=? ORDER BY time_ms, id", (sid,)
            ).fetchall()
            texts = [r["text"] or "" for r in msg_rows]
            res = _result(conn, row, score)
            res["snippet"] = _snippet(texts, list(target_topics.keys()))
            results.append(res)
        results.sort(key=lambda r: (-r["score"], -r["updated_at_ms"], r["session_id"]))
        return results[:limit]
    finally:
        conn.close()


def top_topics(limit=20):
    try:
        limit = max(1, min(100, int(limit)))
    except Exception:
        limit = 20
    conn = connect_memory()
    try:
        ensure_schema(conn)
        rows = conn.execute(
            "SELECT t.topic AS topic, COUNT(DISTINCT t.session_id) AS count, "
            "MAX(s.updated_at_ms) AS last_seen_ms "
            "FROM topics t JOIN sessions s ON s.session_id=t.session_id "
            "GROUP BY t.topic ORDER BY count DESC, last_seen_ms DESC, t.topic ASC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {"topic": r["topic"], "count": int(r["count"] or 0), "last_seen_ms": int(r["last_seen_ms"] or 0)}
            for r in rows
        ]
    finally:
        conn.close()


def stats():
    conn = connect_memory()
    try:
        has_fts = ensure_schema(conn)
        return {
            "sessions": int(conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]),
            "messages": int(conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]),
            "topics": int(conn.execute("SELECT COUNT(*) FROM topics").fetchone()[0]),
            "fts": 1 if has_fts else 0,
            "db_path": memory_db_path(),
            "source_db_path": source_db_path(),
        }
    finally:
        conn.close()


def format_results(results):
    if not results:
        return ""
    blocks = []
    for r in results:
        ms = int(r.get("updated_at_ms") or r.get("created_at_ms") or 0)
        date = datetime.datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d") if ms else "unknown-date"
        directory = r.get("directory") or ""
        base = os.path.basename(directory.rstrip("/")) if directory else ""
        topics = ", ".join(r.get("topics") or [])
        blocks.append(
            "- {title} ({base}, {date})\n  topics: {topics}\n  snippet: {snippet}\n  session: {sid}".format(
                title=r.get("title") or "(untitled)",
                base=base,
                date=date,
                topics=topics,
                snippet=r.get("snippet") or "",
                sid=r.get("session_id") or "",
            )
        )
    return "\n".join(blocks)


def format_hint(query, limit=3, exclude_session_id=None):
    results = search(query, limit=limit, exclude_session_id=exclude_session_id)
    return format_results(results)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="memory.py")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest")
    p_ingest.add_argument("--force", action="store_true")

    p_search = sub.add_parser("search")
    p_search.add_argument("--limit", type=int, default=5)
    p_search.add_argument("--exclude-session", default=None)
    p_search.add_argument("--json", action="store_true")
    p_search.add_argument("query", nargs="*")

    p_hint = sub.add_parser("hint")
    p_hint.add_argument("--limit", type=int, default=3)
    p_hint.add_argument("--exclude-session", default=None)
    p_hint.add_argument("query", nargs="*")

    p_related = sub.add_parser("related")
    p_related.add_argument("--limit", type=int, default=5)
    p_related.add_argument("--json", action="store_true")
    p_related.add_argument("session_id")

    p_topics = sub.add_parser("topics")
    p_topics.add_argument("--limit", type=int, default=20)
    p_topics.add_argument("--json", action="store_true")

    p_stats = sub.add_parser("stats")
    p_stats.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "ingest":
        print(json.dumps(ingest(force=bool(args.force)), indent=2))
        return 0
    if args.command == "search":
        results = search(" ".join(args.query), limit=args.limit, exclude_session_id=args.exclude_session)
        if args.json:
            print(json.dumps(results, indent=2))
        else:
            text = format_results(results)
            print(text if text else "(no related past sessions)")
        return 0
    if args.command == "hint":
        text = format_hint(" ".join(args.query), limit=args.limit, exclude_session_id=args.exclude_session)
        if text:
            sys.stdout.write(text + "\n")
        return 0
    if args.command == "related":
        results = related(args.session_id, limit=args.limit)
        if args.json:
            print(json.dumps(results, indent=2))
        else:
            text = format_results(results)
            print(text if text else "(no related past sessions)")
        return 0
    if args.command == "topics":
        rows = top_topics(limit=args.limit)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for row in rows:
                date = datetime.datetime.fromtimestamp(row["last_seen_ms"] / 1000).strftime("%Y-%m-%d") if row["last_seen_ms"] else "unknown-date"
                print("- {topic} ({count} sessions, last {date})".format(topic=row["topic"], count=row["count"], date=date))
        return 0
    if args.command == "stats":
        data = stats()
        if args.json:
            print(json.dumps(data, indent=2))
        else:
            for key in ("sessions", "messages", "topics", "fts", "db_path", "source_db_path"):
                print("{}: {}".format(key, data.get(key)))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
