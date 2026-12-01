#!/usr/bin/env bash
# wxpublish one-click installer
# Usage:
#   bash install.sh                  # auto-detect agent skills dir (WorkBuddy default)
#   bash install.sh --dir ~/.claude/skills   # install to a specific dir
# Environment:
#   INSTALL_DIR=/path bash install.sh   # same as --dir
set -euo pipefail

REPO_URL="https://github.com/joeyzxw/WeChat-OfficialAccount-Publisher"
SKILL_NAME="wxpublish"

# ---- parse args ----
INSTALL_DIR="${INSTALL_DIR:-}"
while [ $# -gt 0 ]; do
  case "$1" in
    --dir) INSTALL_DIR="$2"; shift 2 ;;
    --force) FORCE=1; shift ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

# ---- default target: WorkBuddy, fallback to existing agent dirs ----
if [ -z "$INSTALL_DIR" ]; then
  for d in "$HOME/.workbuddy/skills" "$HOME/.claude/skills" "$HOME/.cursor/skills" "$HOME/.codex/skills"; do
    if [ -d "$HOME" ] && [ -w "$(dirname "$d")" ]; then
      INSTALL_DIR="$d"; break
    fi
  done
  INSTALL_DIR="${INSTALL_DIR:-$HOME/.workbuddy/skills}"
fi

echo "==> Installing wxpublish skill to: $INSTALL_DIR"

if [ -d "$INSTALL_DIR/$SKILL_NAME" ] && [ "${FORCE:-0}" != "1" ]; then
  echo "    $SKILL_NAME already exists there. Use --force to reinstall."
  exit 0
fi

mkdir -p "$INSTALL_DIR"

# ---- download: prefer git clone, fallback to zip ----
TMPDIR_INSTALL="$(mktemp -d)"
trap 'rm -rf "$TMPDIR_INSTALL"' EXIT

if command -v git >/dev/null 2>&1; then
  echo "    Downloading via git ..."
  git clone --depth 1 --quiet "$REPO_URL" "$TMPDIR_INSTALL/pkg"
else
  echo "    Downloading via zip (git not found) ..."
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$REPO_URL/archive/refs/heads/main.zip" -o "$TMPDIR_INSTALL/main.zip"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "$TMPDIR_INSTALL/main.zip" "$REPO_URL/archive/refs/heads/main.zip"
  else
    echo "ERROR: need git, curl or wget" >&2; exit 1
  fi
  command -v unzip >/dev/null 2>&1 || { echo "ERROR: unzip required" >&2; exit 1; }
  unzip -q "$TMPDIR_INSTALL/main.zip" -d "$TMPDIR_INSTALL"
  mv "$TMPDIR_INSTALL"/WeChat-OfficialAccount-Publisher-main "$TMPDIR_INSTALL/pkg"
fi

# ---- copy skill files (keep repo layout: SKILL.md + scripts + references) ----
cp -R "$TMPDIR_INSTALL/pkg/." "$INSTALL_DIR/$SKILL_NAME/"
rm -rf "$INSTALL_DIR/$SKILL_NAME/.git" 2>/dev/null || true
rm -rf "$INSTALL_DIR/$SKILL_NAME/scripts/__pycache__" 2>/dev/null || true

# ---- optional: python markdown dep ----
if command -v python3 >/dev/null 2>&1; then
  python3 -c "import markdown" 2>/dev/null || {
    echo "    Installing python markdown lib ..."
    python3 -m pip install --quiet markdown || \
      echo "    WARN: pip install failed; run manually: pip3 install markdown"
  }
fi

echo
echo "==> Done. Next steps:"
echo "    1) python3 $INSTALL_DIR/$SKILL_NAME/scripts/wxpublish.py init"
echo "       (enter AppID/AppSecret in terminal, for your own WeChat OA)"
echo "    2) python3 $INSTALL_DIR/$SKILL_NAME/scripts/wxpublish.py preview article.md"
echo "       then draft ... then publish --latest"
