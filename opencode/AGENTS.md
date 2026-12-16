# Latency protocol (no feature/accuracy sacrifice)
- Batch all independent tool calls in one turn; each extra tool round costs a full model stream.
- No subagents for simple or sequential tasks; subagents only for parallelizable large searches.
- Targeted reads first (grep, ranged reads, head limits); fetch remainders on demand; never re-read unchanged files.
- Plan before acting to minimize backtracking rounds.
- Keep model/agent stable within a task for prompt-cache hits; use a fresh session for a new task instead of carrying bloated context.
- Prefer the persistent TUI over repeated `opencode run` one-offs (startup + cold cache each time).
- Launch from the project directory, not home, so snapshot/watcher scope stays small.

# Cross-session memory
- `opencode-memory` MCP tools (`memory_search`, `memory_related`, `memory_topics`, `memory_ingest`, `memory_stats`) search previous OpenCode sessions stored locally in SQLite (`~/.local/share/opencode/memory.db`, ingested from `opencode.db` user prompts only).
- Use `memory_search` when a task may continue prior work (named repo, topic, or config); it freshness-ingests before searching. Cite/check the referenced session before relying on details.
- The `memory-inject` plugin auto-injects up to 3 related past sessions on a session's first message as background memory — don't redundantly re-search when it already covers the topic.
