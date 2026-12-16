#!/usr/bin/env python3
import datetime
import json
import sys

import memory

PROTOCOL_VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18")
SERVER_INFO = {"name": "opencode-memory", "version": "0.1.0"}

TOOLS = [
    {
        "name": "memory_search",
        "description": "Search PREVIOUS OpenCode sessions (stored locally in SQLite) for topics related to a query. Returns matching past sessions with topics and snippets. Runs a freshness ingest first.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query terms"},
                "limit": {"type": "integer", "description": "Max results, 1-20 (default 5)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memory_related",
        "description": "Find PREVIOUS OpenCode sessions related to a given session_id by shared topics (and same directory).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "Session ID to find relatives for"},
                "limit": {"type": "integer", "description": "Max results, 1-20 (default 5)"},
            },
            "required": ["session_id"],
        },
    },
    {
        "name": "memory_topics",
        "description": "List the most common topics across PREVIOUS stored OpenCode sessions, with session counts and last-seen dates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max topics, 1-20 (default 20)"},
            },
        },
    },
    {
        "name": "memory_ingest",
        "description": "Ingest (store) PREVIOUS OpenCode sessions from the local opencode database into the memory store. Incremental by default; force=true re-ingests everything.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "force": {"type": "boolean", "description": "Re-ingest all sessions (default false)"},
            },
        },
    },
    {
        "name": "memory_stats",
        "description": "Return statistics about the stored PREVIOUS OpenCode sessions memory store (session/message/topic counts).",
        "inputSchema": {"type": "object", "properties": {}},
    },
]
TOOL_NAMES = {t["name"] for t in TOOLS}


def _limit(args, default):
    try:
        value = int(args.get("limit", default))
    except Exception:
        value = default
    return max(1, min(20, value))


def _text_result(text, is_error=False):
    return {"content": [{"type": "text", "text": text}], "isError": bool(is_error)}


def _call_tool(name, args):
    if not isinstance(args, dict):
        args = {}
    if name == "memory_search":
        memory.ingest()
        results = memory.search(str(args.get("query") or ""), limit=_limit(args, 5))
        text = memory.format_results(results) or "(no related past sessions found)"
        return _text_result(text)
    if name == "memory_related":
        results = memory.related(str(args.get("session_id") or ""), limit=_limit(args, 5))
        text = memory.format_results(results) or "(no related past sessions found)"
        return _text_result(text)
    if name == "memory_topics":
        rows = memory.top_topics(limit=_limit(args, 20))
        if not rows:
            return _text_result("(no topics found)")
        lines = []
        for row in rows:
            ms = int(row.get("last_seen_ms") or 0)
            date = datetime.datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d") if ms else "unknown-date"
            lines.append("- {} ({} sessions, last {})".format(row.get("topic", ""), row.get("count", 0), date))
        return _text_result("\n".join(lines))
    if name == "memory_ingest":
        force = args.get("force") is True
        return _text_result(json.dumps(memory.ingest(force=force), separators=(",", ":")))
    if name == "memory_stats":
        return _text_result(json.dumps(memory.stats(), separators=(",", ":")))
    raise ValueError("Unknown tool: " + str(name))


def _send(payload):
    sys.stdout.write(json.dumps(payload, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle(request):
    req_id = request.get("id")
    method = request.get("method") or ""
    params = request.get("params") if isinstance(request.get("params"), dict) else {}
    if method == "initialize":
        version = params.get("protocolVersion")
        if version not in PROTOCOL_VERSIONS:
            version = "2024-11-05"
        return _result(req_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": dict(SERVER_INFO),
        })
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name") or ""
        if name not in TOOL_NAMES:
            return _error(req_id, -32602, "Unknown tool: " + str(name))
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        try:
            return _result(req_id, _call_tool(name, args))
        except Exception as exc:
            return _result(req_id, _text_result(str(exc), is_error=True))
    return _error(req_id, -32601, "Method not found: " + str(method))


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except Exception:
            _send(_error(None, -32700, "Parse error"))
            continue
        if not isinstance(request, dict):
            _send(_error(None, -32700, "Parse error"))
            continue
        if "id" not in request:
            continue
        try:
            _send(handle(request))
        except Exception as exc:
            print("opencode-memory error: {}".format(exc), file=sys.stderr, flush=True)
            _send(_error(request.get("id"), -32603, str(exc)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
