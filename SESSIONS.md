# Session audit — how this config was built (115 sessions mined, 2026-12-16)

Analysis of all prior OpenCode sessions (via the `opencode-memory` MCP itself) plus the live
files in `~/.config/opencode`. This repo ports the phone (Termux/Android, OpenCode 1.17.9) setup to PC.

## Customizations found in sessions and on disk

1. **agy-fast MCP integration** (2026-12-15, sessions incl. *Profile agy-fast internals*,
   *OpenCode integration feasibility*) — [INK-Q/agy-fast](https://github.com/INK-Q/agy-fast) cloned to
   `~/agy-fast`; registered in `opencode.jsonc` as MCP `agy-fast` limited to
   `batch_search,quick_outline,read_slices` with `AGY_FAST_SEARCH_ENGINE=auto`.
   → Ported: template wires it if `~/agy-fast/dist/mcp-server.mjs` exists; install scripts clone+build it on request, else render `enabled: false`.

2. **Cross-session memory** (2026-12-15, *Build memory inject plugin*, *Verify MCP stdio protocol*) —
   `memory/memory.py`: ingests user prompts from local `opencode.db` into `memory.db`
   (SQLite FTS, topic extraction, ranking). `memory/memory_mcp.py`: stdlib-only MCP stdio server
   exposing `memory_search / memory_related / memory_topics / memory_ingest / memory_stats`,
   registered as MCP `opencode-memory`. Already portable (uses `~`).

3. **memory-inject plugin** (`plugin/memory-inject.ts`, 2026-12-15) — on a session's first message,
   runs `memory.py hint` (4s timeout, plain-JS shell fallback) and auto-injects up to 3 related past
   sessions as synthetic context. Was Termux-absolute (`/data/data/com.termux/.../python3`, home path).
   → Ported: resolves python3 from Termux if present else PATH; memory path via `os.homedir()`.

4. **sleepytoken overnight runner** (2026-12-16, *Integrating sleepytoken repo into OpenCode*) —
   mirror of erkamyaman/sleepytoken (upstream glibc binary can't run on Android):
   `plugin/sleepytoken.ts` exposes a `sleepytoken` tool (status/ideas/pin/run/report);
   `sleepytoken/night.mjs` mines ideas from `opencode.db` + todos + markdown notes + pinned queue,
   then drives headless `opencode run` pick → grill (SPEC.md) → build with git checkpoints and a
   morning REPORT.md; 5 slash commands in `command/sleepytoken-*.md`. State in `~/.sleepytoken/`
   (not synced — initialized per machine). PATH prepending was already conditional; kept as-is.

5. **Global `AGENTS.md`** — latency protocol (batch tool calls, no subagents for simple tasks,
   targeted reads, TUI over `opencode run`) + cross-session memory usage rules. Synced verbatim.

6. **`opencode.jsonc`** — `$schema`, `autoupdate: notify`, `share: manual`, `snapshot: true`,
   `formatter/lsp: true`, `compaction {auto, tail_turns: 15}`, the two MCP servers above.
   No custom agents (`agent/` was empty), no pinned model — login is via `opencode auth login`
   (provider `opencode-go`; key refresh discussed 2026-12-16). `auth.json` is **never** synced.
   → Ported as `opencode.jsonc.template` with `@@NODE@@/@@PYTHON@@/@@HOME@@/@@AGY_FAST_MCP@@/@@AGY_ENABLED@@`
   placeholders rendered by `scripts/install.sh` / `install.ps1`, because the phone version hardcodes
   `/data/data/com.termux/files/usr/bin/{node,python3}` and `~/agy-fast/...`.

## Related session work deliberately NOT in this repo (separate projects)

- **OpenDroid redesign** (2026-12-13/14, `BorgorNinja/OpenDroid`) — Android app borrowing opencode-cli's
  design/model picker. Separate repo; this config only references it via AGENTS/memory habits.
- **OpenCode CLI Rust translation via GitHub Actions** (2026-12-16, `~/opencode-rust`) — translating
  upstream opencode to Rust and building in CI. Separate repo; do not merge into config sync.
- Wallpaper-loop, HeliBoard, FOSSBoard etc. in `$HOME` are unrelated phone projects.

## Portability fixes applied for PC

- `plugin/memory-inject.ts`: Termux python → PATH python3 fallback; home via `os.homedir()`.
- `plugin/sleepytoken.ts`: Termux PATH prepend only when the Termux bin dir exists.
- `opencode.jsonc`: absolute Termux paths → per-machine rendered template (Linux/macOS/Termux + Windows).
- Everything else (`memory.py`, `memory_mcp.py`, `night.mjs`, commands, `AGENTS.md`) was already `~`-based.
