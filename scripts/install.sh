#!/usr/bin/env bash
# Install this repo's OpenCode config into ~/.config/opencode on Linux/macOS/Termux.
# Usage:
#   git clone https://github.com/BorgorNinja/opencode-config.git ~/opencode-config
#   ~/opencode-config/scripts/install.sh [--with-agy-fast]
# Never touches your login (~/.local/share/opencode/auth.json) - run `opencode auth login` yourself.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$REPO/opencode"
DEST="$HOME/.config/opencode"
WITH_AGY=0
[ "${1:-}" = "--with-agy-fast" ] && WITH_AGY=1

NODE="$(command -v node || true)"
PYTHON="$(command -v python3 || command -v python || true)"
[ -n "$NODE" ] || { echo "ERROR: node not found on PATH (need >=20 for agy-fast). Install Node first."; exit 1; }
[ -n "$PYTHON" ] || { echo "ERROR: python3 not found on PATH (memory MCP is stdlib-only). Install Python 3 first."; exit 1; }

# --- agy-fast (external MCP tools: batch_search, quick_outline, read_slices) ---
AGY_MCP="$HOME/agy-fast/dist/mcp-server.mjs"
AGY_ENABLED=true
if [ ! -f "$AGY_MCP" ]; then
  if [ "$WITH_AGY" = 1 ]; then
    echo "Cloning + building agy-fast (INK-Q/agy-fast) into ~/agy-fast ..."
    git clone --depth 1 https://github.com/INK-Q/agy-fast.git "$HOME/agy-fast"
    (cd "$HOME/agy-fast" && npm install --ignore-scripts && npm run build)
  else
    AGY_ENABLED=false
    echo "WARNING: ~/agy-fast/dist/mcp-server.mjs not found - agy-fast MCP rendered disabled."
    echo "         Re-run with --with-agy-fast to clone+build it, or clone it yourself to ~/agy-fast."
  fi
fi
[ -f "$AGY_MCP" ] && AGY_ENABLED=true

# --- backup existing config (never delete user data) ---
if [ -f "$DEST/opencode.jsonc" ]; then
  BACKUP="$DEST.backup-$(date +%Y%m%d-%H%M%S)"
  echo "Backing up existing $DEST -> $BACKUP"
  cp -a "$DEST" "$BACKUP"
fi

mkdir -p "$DEST/plugin" "$DEST/memory" "$DEST/command" "$DEST/sleepytoken" "$DEST/agent"
cp "$SRC/AGENTS.md"      "$DEST/AGENTS.md"
cp "$SRC/package.json"   "$DEST/package.json"
cp "$SRC"/plugin/*.ts    "$DEST/plugin/"
cp "$SRC"/memory/*.py    "$DEST/memory/"
cp "$SRC"/command/*.md   "$DEST/command/"
cp "$SRC"/sleepytoken/*.mjs "$DEST/sleepytoken/"

# --- render opencode.jsonc from template with THIS machine's paths ---
"$PYTHON" - "$SRC/opencode.jsonc.template" "$DEST/opencode.jsonc" "$NODE" "$PYTHON" "$HOME" "$AGY_MCP" "$AGY_ENABLED" <<'PY'
import sys
tpl, out, node, py, home, agy, agy_enabled = sys.argv[1:8]
s = open(tpl).read()
s = (s.replace("@@AGY_FAST_MCP@@", agy).replace("@@NODE@@", node)
      .replace("@@PYTHON@@", py).replace("@@HOME@@", home)
      .replace("@@AGY_ENABLED@@", agy_enabled))
open(out, "w").write(s)
print(f"rendered {out} (agy-fast enabled={agy_enabled})")
PY

# --- plugin deps (@opencode-ai/plugin for sleepytoken tool) ---
if command -v bun >/dev/null 2>&1; then (cd "$DEST" && bun install); else (cd "$DEST" && npm install --ignore-scripts); fi

# --- sleepytoken local state (queue/history; intentionally not synced) ---
"$NODE" "$DEST/sleepytoken/night.mjs" init || true
mkdir -p "$HOME/sleepytoken"

echo ""
echo "Done. Next:"
echo "  1. Login (once, per machine):  opencode auth login"
echo "  2. QUIT and restart opencode - config is loaded once at startup, not hot-reloaded."
echo "  3. Smoke test: /sleepytoken-status  and ask the agent to call memory_stats."
