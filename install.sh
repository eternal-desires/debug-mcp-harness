#!/usr/bin/env sh
# Install the debug-mcp-harness skill without the plugin system.
#
#   curl -fsSL https://raw.githubusercontent.com/eternal-desires/debug-mcp-harness/main/install.sh | sh
#   curl -fsSL .../install.sh | sh -s -- --project     # into ./.claude/skills of the current project
#
# Env: DMH_REF (branch/tag, default main), DMH_SOURCE (install from a local checkout instead).
set -eu

REPO="eternal-desires/debug-mcp-harness"
REF="${DMH_REF:-main}"
NAME="debug-mcp-harness"
DEST="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills"

for arg in "$@"; do
  case "$arg" in
    --project) DEST="$(pwd)/.claude/skills" ;;
    -h|--help) sed -n '2,8p' "$0" 2>/dev/null || true; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

if [ -n "${DMH_SOURCE:-}" ]; then
  SRC="$DMH_SOURCE/skills/$NAME"
else
  echo "Downloading $REPO@$REF ..."
  curl -fsSL "https://codeload.github.com/$REPO/tar.gz/$REF" | tar -xz -C "$TMP"
  SRC="$(find "$TMP" -mindepth 3 -maxdepth 3 -type d -path "*/skills/$NAME" | head -n 1)"
fi
[ -f "$SRC/SKILL.md" ] || { echo "SKILL.md not found in download" >&2; exit 1; }

mkdir -p "$DEST"
rm -rf "${DEST:?}/$NAME"
cp -R "$SRC" "$DEST/$NAME"
echo "Installed $NAME -> $DEST/$NAME"
echo "Start a new Claude Code session to load it."
