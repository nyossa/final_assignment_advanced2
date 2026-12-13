#!/bin/bash
# =============================================================================
# protect-files.sh — PreToolUse(Edit|Write) hook
#
# 役割: Claude Code によるファイル編集・作成のうち、データ保全の規約(CLAUDE.md 禁止事項)に
#       反するものを実行前に止める。判定は 3 段階:
#         ブロック(exit 2) … 絶対に Claude に触らせないもの
#         確認(ask)        … 正当な理由もありうるので人間に判断させるもの
#         許可(exit 0)     … それ以外
#
# 注意: Bash 経由の書き込み(リダイレクト・mv 等)はこの hook の対象外。
#       そちらは block-dangerous.sh が見張っている。
# =============================================================================

block() {
  echo "Blocked: $1" >&2
  exit 2
}

# 人間に確認を求める。exit 2 と違い、承認されれば編集を続行できる。
# PreToolUse hook は stdout に JSON を返すと permissionDecision で許可/確認/拒否を指定できる。
ask() {
  jq -n --arg reason "$1" '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "ask",
      permissionDecisionReason: $reason
    }
  }'
  exit 0
}

# jq が無いとパスを取り出せず、保護対象への書き込みを素通ししてしまう。
# 安全側に倒してブロックする(jq は Dev Container のビルド時に入る)。
if ! command -v jq >/dev/null 2>&1; then
  block "jq が見つからないため保護チェックができません。Dev Container を Rebuild して jq を導入してください"
fi

INPUT=$(cat)
FILE_PATH=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty')
[ -z "$FILE_PATH" ] && exit 0

# 絶対パス・相対パス・'..' 混じりのどれで来ても同じ判定になるよう、
# プロジェクトルートからの相対パスに正規化してから比較する。
# (-m: ファイルが未作成でもパスを解決できるようにする。新規作成の判定に必要)
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
ABS_PATH=$(realpath -m -- "$FILE_PATH")
REL_PATH="${ABS_PATH#"$(realpath -m -- "$PROJECT_DIR")"/}"
BASENAME=$(basename -- "$ABS_PATH")

# --- ブロック ---------------------------------------------------------------

# 秘密情報(API キー・トークン等)を含むファイル。以前は「パスに .env を含むか」で
# 判定していたが、'.environment' 等も巻き込むのでファイル名で厳密に見る。
case "$BASENAME" in
  .env | .env.* | credentials.json)
    block "$REL_PATH は秘密情報を含むファイルのため編集できません"
    ;;
esac

# data/raw/ は Gazebo で収集したデモの rosbag(生データ)。
# 加工すると「元データ」が失われ再現性が崩れるため、書き込みは一切させない。
# 変換結果(LeRobotDataset 等)は data/interim/ に書く。
case "$REL_PATH" in
  data/raw/*)
    block "data/raw/ は生データ置き場のため書き込み禁止です。加工結果は data/interim/ に出力してください"
    ;;
esac

# reference/ は講座の配布資料(参考ノートブック・講義PDF)。読むだけで書き換えない。
case "$REL_PATH" in
  reference/*)
    block "reference/ は配布資料のため編集できません。流用する場合は自分のディレクトリにコピーしてください"
    ;;
esac

# results/ は実験結果の台帳。過去結果を書き換えると比較の前提が崩れるため「追記のみ」。
# Edit は既存ファイルの変更なので常にブロック、Write は既存ファイルの上書きのみブロックし、
# 新規ファイルの作成は許可する。
case "$REL_PATH" in
  results/*)
    if [ -e "$ABS_PATH" ]; then
      block "results/ の既存ファイル($REL_PATH)は上書きできません。新しいファイル名で結果を保存してください"
    fi
    ;;
esac

# --- 確認 -------------------------------------------------------------------

# ros2_ws/src/crane_plus/ は公式リポジトリ(rt-net/crane_plus)をそのまま取得したもの。
# 直接書き換えると取得し直したときに変更が消え、どこを変えたかも追えなくなる。
# 原則は自作パッケージ側で上書き(launch・world の複製)するが、やむを得ない場合もあるので確認にする。
case "$REL_PATH" in
  ros2_ws/src/crane_plus/*)
    ask "公式 crane_plus($REL_PATH)の直接編集です。自作パッケージ側で対応できないか確認してください"
    ;;
esac

# configs/ は学習設定で「1実験=1ファイル」。実行済みの設定を書き換えると results/ の結果と
# 設定の対応が壊れる。実行前の下書き修正はありうるので、既存ファイルの変更は確認にする。
case "$REL_PATH" in
  configs/*)
    if [ -e "$ABS_PATH" ] && [ "$BASENAME" != ".gitkeep" ]; then
      ask "既存の実験設定($REL_PATH)の変更です。実行済みなら新しい設定ファイルとして作成してください"
    fi
    ;;
esac

exit 0
