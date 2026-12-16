#!/usr/bin/env bash
# Phone/PC -> repo: copy the LIVE ~/.config/opencode into this repo, de-machine-ify it, commit+push.
# Run on the machine whose config is the source of truth (e.g. the phone in Termux):
#   ~/opencode-config/scripts/sync-from-config.sh [--push]
# Secrets are never copied: auth.json lives outside ~/.config/opencode and is not read here.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$HOME/.config/opencode"
DST="$REPO/opencode"
PUSH=0; [ "${1:-}" = "--push" ] && PUSH=1
mkdir -p "$DST/plugin" "$DST/memory" "$DST/command" "$DST/sleepytoken"
cp "$SRC/AGENTS.md"    "$DST/AGENTS.md"
cp "$SRC/package.json" "$DST/package.json"
cp "$SRC"/plugin/*.ts  "$DST/plugin/"
cp "$SRC"/memory/*.py  "$DST/memory/"
cp "$SRC"/command/*.md "$DST/command/"
cp "$SRC"/sleepytoken/*.mjs "$DST/sleepytoken/"

PYTHON="$(command -v python3 || command -v python)"
# 1) Re-apply portability patches if the live plugins regressed to Termux-absolute paths.
# 2) Render template back from the live opencode.jsonc by placeholder-substituting machine paths.
"$PYTHON" - "$DST" "$SRC/opencode.jsonc" "$HOME" "$(command -v node)" "$PYTHON" <<'PY'
import pathlib, sys
dst = pathlib.Path(sys.argv[1]); live_cfg, home, node, py = sys.argv[2:6]
p = dst / "opencode/plugin/memory-inject.ts"; s = p.read_text()
if "/data/data/com.termux/files/usr/bin/python3" in s and "os.homedir" not in s:
    s = s.replace('const PYTHON = "/data/data/com.termux/files/usr/bin/python3"\nconst MEMORY_PY = "/data/data/com.termux/files/home/.config/opencode/memory/memory.py"',
      'import fs from "node:fs"\nimport os from "node:os"\nimport path from "node:path"\nconst PYTHON = fs.existsSync("/data/data/com.termux/files/usr/bin/python3") ? "/data/data/com.termux/files/usr/bin/python3" : "python3"\nconst MEMORY_PY = path.join(os.homedir(), ".config/opencode/memory/memory.py")')
    p.write_text(s); print("re-patched memory-inject.ts")
tpl = pathlib.Path(live_cfg).read_text()
tpl = (tpl.replace(f"{home}/agy-fast/dist/mcp-server.mjs", "@@AGY_FAST_MCP@@")
          .replace(node, "@@NODE@@").replace(py, "@@PYTHON@@").replace(home, "@@HOME@@"))
# Normalize agy enabled flag back to a placeholder so renderers decide per-machine.
import re
tpl = re.sub(r'("agy-fast": \{[^}]*?"enabled": )(true|false)', r'\1@@AGY_ENABLED@@', tpl, flags=re.S)
(dst / "opencode.jsonc.template").write_text(tpl)
print("rendered opencode.jsonc.template from live config")
PY

# Secret scan before commit (paranoia): fail if anything key-like slipped in.
if grep -RInE '(sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16})' "$DST" ; then
  echo "REFUSING: secret-like string found in $DST"; exit 1
fi
cd "$REPO" && git add -A && git status --short
git -C "$REPO" diff --cached --quiet && { echo "no changes"; exit 0; }
git -C "$REPO" commit -m "sync opencode config from $(hostname) $(date +%Y-%m-%d)"
[ "$PUSH" = 1 ] && git -C "$REPO" push
echo "synced. On the other machine: git pull && scripts/install.sh (or install.ps1)"
