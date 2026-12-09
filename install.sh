#!/usr/bin/env bash
set -euo pipefail

SKILL_NAME="project-memory"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$REPO_DIR/skills/$SKILL_NAME"

DRY_RUN=0
UNINSTALL=0
ALL_TARGETS=0
EXPLICIT_TARGETS=""

usage() {
  cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Install or uninstall the project-memory skill via symlinks across AI harnesses.

Options:
  --target LIST   Comma-separated subset: antigravity,claude,hermes,agents
  --all           Link into all supported harnesses (creates missing dirs)
  --dry-run       Preview planned symlink changes without modifying disk
  --uninstall     Remove symlinks pointing to this repository
  -h, --help      Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      [[ $# -ge 2 ]] || { echo "ERROR: --target requires a value" >&2; exit 1; }
      EXPLICIT_TARGETS="$2"
      shift 2
      ;;
    --all)
      ALL_TARGETS=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ ! -f "$SRC_DIR/SKILL.md" ]]; then
  echo "ERROR: source skill not found at $SRC_DIR/SKILL.md" >&2
  exit 1
fi

target_dest() {
  case "$1" in
    antigravity) echo "$HOME/.gemini/config/skills/$SKILL_NAME" ;;
    claude)      echo "$HOME/.claude/skills/$SKILL_NAME" ;;
    hermes)      echo "$HOME/.hermes/skills/$SKILL_NAME" ;;
    agents)      echo "$HOME/.agents/skills/$SKILL_NAME" ;;
    *)
      echo "ERROR: unknown target '$1' (expected: antigravity, claude, hermes, agents)" >&2
      exit 1
      ;;
  esac
}

TARGETS=()
if [[ -n "$EXPLICIT_TARGETS" ]]; then
  IFS=',' read -r -a TARGETS <<< "$EXPLICIT_TARGETS"
elif [[ "$ALL_TARGETS" -eq 1 || "$UNINSTALL" -eq 1 ]]; then
  TARGETS=(antigravity claude hermes agents)
else
  [[ -d "$HOME/.gemini/config" ]] && TARGETS+=(antigravity)
  [[ -d "$HOME/.claude" ]]        && TARGETS+=(claude)
  [[ -d "$HOME/.hermes" ]]        && TARGETS+=(hermes)
  TARGETS+=(agents)
fi

status=0
for t in "${TARGETS[@]}"; do
  dest="$(target_dest "$t")"
  if [[ "$UNINSTALL" -eq 1 ]]; then
    if [[ -L "$dest" ]]; then
      current="$(readlink "$dest")"
      if [[ "$current" == "$SRC_DIR" ]]; then
        if [[ "$DRY_RUN" -eq 1 ]]; then
          echo "[dry-run] rm $dest"
        else
          rm "$dest"
          echo "REMOVED  [$t] $dest"
        fi
      else
        echo "SKIP     [$t] $dest points elsewhere ($current)"
      fi
    elif [[ -e "$dest" ]]; then
      echo "SKIP     [$t] $dest is not a symlink (left untouched)"
    else
      echo "SKIP     [$t] $dest not installed"
    fi
    continue
  fi

  if [[ -L "$dest" ]]; then
    current="$(readlink "$dest")"
    if [[ "$current" == "$SRC_DIR" ]]; then
      echo "OK       [$t] already linked: $dest -> $SRC_DIR"
    else
      echo "ERROR    [$t] $dest already links to $current (refusing to overwrite)" >&2
      status=1
    fi
  elif [[ -e "$dest" ]]; then
    echo "ERROR    [$t] $dest exists and is not a symlink (refusing to overwrite)" >&2
    status=1
  else
    parent="$(dirname "$dest")"
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[dry-run] mkdir -p $parent && ln -s $SRC_DIR $dest"
    else
      mkdir -p "$parent"
      ln -s "$SRC_DIR" "$dest"
      echo "LINKED   [$t] $dest -> $SRC_DIR"
    fi
  fi
done

exit "$status"
