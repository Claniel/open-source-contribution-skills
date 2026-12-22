#!/usr/bin/env bash
# Install the skills with Claude Code, the skills CLI and Gemini CLI, each in an
# empty home folder. Needs Node.js 22 or newer and internet access.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/../.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
COUNT=$(find "$REPO/skills" -mindepth 2 -maxdepth 2 -name SKILL.md | wc -l)

echo "== Claude Code plugin marketplace"
npm install --silent --no-audit --no-fund --prefix "$WORK/claude" @anthropic-ai/claude-code
export HOME="$WORK/home-claude" && mkdir -p "$HOME"
CLAUDE="$WORK/claude/node_modules/.bin/claude"
"$CLAUDE" --version
"$CLAUDE" plugin validate "$REPO"
"$CLAUDE" plugin marketplace add "$REPO"
"$CLAUDE" plugin install open-source-contribution@open-source-contribution-skills
"$CLAUDE" plugin list | grep "open-source-contribution@open-source-contribution-skills"
test "$(find "$HOME/.claude/plugins/cache/open-source-contribution-skills" -path '*/skills/*' -name SKILL.md | wc -l)" -eq "$COUNT"

echo "== skills CLI for Codex, Cursor, Gemini CLI, Antigravity CLI and Claude Code"
export HOME="$WORK/home-skills" && mkdir -p "$HOME" "$WORK/project" && cd "$WORK/project"
npx -y skills --version
npx -y skills add "$REPO" --list > list.txt
for name in $(ls "$REPO/skills"); do grep -q "$name" list.txt || { echo "not listed: $name"; cat list.txt; exit 1; }; done
npx -y skills add "$REPO" --skill '*' -a codex cursor gemini-cli antigravity-cli claude-code -y > add.txt || { cat add.txt; exit 1; }
test "$(ls .agents/skills/*/SKILL.md | wc -l)" -eq "$COUNT"
test "$(ls .claude/skills/*/SKILL.md | wc -l)" -eq "$COUNT"
echo "installed $COUNT skills in .agents/skills and .claude/skills"

echo "== an installed copy works on its own"
python3 .agents/skills/write-pull-request/scripts/check_pr.py "$REPO/practice/solution/pull-request.md"
python3 .agents/skills/check-contribution-rules/scripts/check_rules.py --help > /dev/null
python3 .agents/skills/check-duplicate-work/scripts/check_duplicates.py --help > /dev/null

echo "== Gemini CLI"
export HOME="$WORK/home-gemini" && mkdir -p "$HOME"
npx -y @google/gemini-cli --version
npx -y @google/gemini-cli skills install "$REPO" --path skills --consent
npx -y @google/gemini-cli skills list > gemini.txt 2>&1
for name in $(ls "$REPO/skills"); do grep -q "$name" gemini.txt || { echo "not listed: $name"; cat gemini.txt; exit 1; }; done
echo "all install commands work, $COUNT skills each"
