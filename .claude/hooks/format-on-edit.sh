#!/bin/bash
# =============================================================================
# format-on-edit.sh — PostToolUse(Edit|Write) hook
#
# 役割: Claude が Python ファイルを編集した直後に ruff で整形・自動修正し、
#       自動修正できない lint エラーが残っていれば Claude に返して直させる。
#
# 終了コードの意味(PostToolUse):
#   exit 0 … 問題なし
#   exit 2 … stderr が Claude に返される(編集は既に済んでいるので「修正を促す」用途)
#   exit 1 … stderr はユーザーにのみ表示される(Claude には届かない)
# =============================================================================

# PostToolUse は編集が終わった後に動くので、ここで止めても編集は取り消せない。
# jq が無い場合はユーザーへの警告(exit 1)に留める。
if ! command -v jq >/dev/null 2>&1; then
  echo "format-on-edit: jq が見つからないため自動整形をスキップしました(Dev Container を Rebuild してください)" >&2
  exit 1
fi

INPUT=$(cat)
FILE_PATH=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty')
[ -z "$FILE_PATH" ] && exit 0

# このプロジェクトは Python のみ。以前あった go/ts/rs の分岐は使わないので削除した。
case "$FILE_PATH" in
  *.py) ;;
  *) exit 0 ;;
esac

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"

# ruff は pixi 環境(.pixi/envs/default)にしか入っていない。以前は 'ruff' を直接呼んでいたため
# 「command not found」で毎回失敗し、しかも exit 0 で終わるので失敗に気づけなかった。
# CLAUDE.md の「すべて pixi run 経由」の規約どおり pixi run で呼ぶ。
# --manifest-path を明示するのは、hook のカレントディレクトリに依存させないため。
run_ruff() {
  pixi run --manifest-path "$PROJECT_DIR/pixi.toml" ruff "$@"
}

# 整形は結果を Claude に伝える必要がないので出力を捨てる。
run_ruff format --quiet -- "$FILE_PATH" >/dev/null 2>&1

# --fix で直せるもの(import 順など)は自動で直し、残った違反だけを Claude に返す。
# 違反が残ると ruff は非 0 で終わり、内容を stdout に出す。
if ! LINT_OUTPUT=$(run_ruff check --fix --quiet -- "$FILE_PATH" 2>&1); then
  {
    echo "ruff check で自動修正できない問題が残っています。修正してください:"
    echo "$LINT_OUTPUT"
  } >&2
  exit 2
fi

exit 0
