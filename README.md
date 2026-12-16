# opencode-config

BorgorNinja's global [OpenCode](https://opencode.ai) config, synced phone → GitHub → PC.
One source of truth so the agent on every machine has the same tools, memory, and overnight runner.

## For the PC agent (paste this prompt on the PC)

```
Set up my OpenCode exactly like my phone using https://github.com/BorgorNinja/opencode-config
1. git clone https://github.com/BorgorNinja/opencode-config.git ~/opencode-config   (Windows: $HOME\opencode-config)
2. Run ~/opencode-config/scripts/install.sh --with-agy-fast        (Windows: .\opencode-config\scripts\install.ps1 -WithAgyFast)
   It backs up any existing ~/.config/opencode, copies this repo's opencode/ tree in,
   and renders opencode.jsonc with THIS machine's node/python/home paths (never edit the template by hand).
3. I will then run `opencode auth login` myself (never put API keys in this repo).
4. Tell me to quit + restart opencode (config loads once at startup), then smoke-test:
   `/sleepytoken-status` in the TUI and call the memory_stats MCP tool.
```

## What syncs (and what deliberately doesn't)

| Synced (`opencode/` → `~/.config/opencode/`) | Not synced (per-machine, secret/local) |
|---|---|
| `opencode.jsonc.template` (rendered per machine by install scripts) | `auth.json` / API keys — run `opencode auth login` on each machine |
| `AGENTS.md` (latency protocol + memory rules) | `opencode.db`, `memory.db` — session history; memory re-ingests locally |
| `plugin/memory-inject.ts`, `plugin/sleepytoken.ts` | `~/.sleepytoken/` queue/history + run logs — initialized empty per machine |
| `memory/memory.py`, `memory/memory_mcp.py` (cross-session memory MCP, stdlib-only) | `node_modules/` — reinstalled from `package.json` (`@opencode-ai/plugin`) |
| `sleepytoken/night.mjs` + `command/sleepytoken-*.md` (5 slash commands) | agy-fast itself — cloned+built separately from [INK-Q/agy-fast](https://github.com/INK-Q/agy-fast) (`--with-agy-fast`) |

## Phone → PC flow

```bash
# On the phone (Termux) after changing anything in ~/.config/opencode:
~/opencode-config/scripts/sync-from-config.sh --push
# On the PC:
cd ~/opencode-config && git pull && ./scripts/install.sh --with-agy-fast   # first time only needs --with-agy-fast
# Windows instead: git pull; .\scripts\install.ps1
# Quit + restart opencode on the PC to load the new config.
```

Requirements: Node ≥ 20, Python 3 (stdlib only, no pip), git, bun or npm.
Full audit of where every piece came from: [SESSIONS.md](SESSIONS.md).
