#!/bin/sh
set -eu

CLIENT=${1:-both}
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
case "$CLIENT" in
  claude) DESTS=${CLAUDE_SKILLS_HOME:-"$HOME/.claude/skills"} ;;
  codex) DESTS=${CODEX_SKILLS_HOME:-"$HOME/.agents/skills"} ;;
  both) DESTS="${CLAUDE_SKILLS_HOME:-$HOME/.claude/skills}
${CODEX_SKILLS_HOME:-$HOME/.agents/skills}" ;;
  *) echo "usage: ./install.sh [claude|codex|both]" >&2; exit 2 ;;
esac

python3 -m pip install "$ROOT"

for dest in $DESTS; do
  mkdir -p "$dest"
  for source in "$ROOT"/skills/*; do
    name=$(basename "$source")
    if [ -e "$dest/$name" ]; then
      echo "refusing to replace existing skill: $dest/$name" >&2
      exit 3
    fi
  done
done

for dest in $DESTS; do
  for source in "$ROOT"/skills/*; do
    name=$(basename "$source")
    temp="$dest/.${name}.wiki-engine.$$"
    cp -R "$source" "$temp"
    mv "$temp" "$dest/$name"
  done
done

echo "Wiki Engine installed for: $CLIENT"
echo "Initialize a vault explicitly: wiki-engine --vault /path/to/vault init"
