#!/bin/bash
# =============================================================================
# block-dangerous.sh — PreToolUse(Bash) hook
#
# 役割: Claude Code が実行しようとしている Bash コマンドを検査し、
#       取り返しのつかない操作・プロジェクト規約(CLAUDE.md)違反を実行前に止める。
#
# 終了コードの意味(Claude Code の hook 仕様):
#   exit 0 … 許可(通常の権限判定へ進む)
#   exit 2 … ブロック。stderr の内容が Claude に返され、Claude は別の方法を考える
#   それ以外(1 や 126 等) … 「hook のエラー」扱いで、コマンドは *実行されてしまう*
#   → だから「判定できないときは exit 2」にしないと安全装置にならない。
#
# 限界: 文字列パターンによる検査なので、変数展開・eval・スクリプトファイル経由の
#       実行などは原理的に見抜けない。これは「うっかり」を防ぐ網であり、
#       最終防衛線は .gitignore / git pre-commit hook / 権限設定(settings.json)。
# =============================================================================

block() {
  echo "Blocked: $1" >&2
  exit 2
}

# jq が無いとコマンド文字列を取り出せない。素通しにすると全チェックが無効化されるため、
# fail-closed(安全側に倒してブロック)にする。jq は Dev Container のビルド時に入る。
if ! command -v jq >/dev/null 2>&1; then
  block "jq が見つからないため安全チェックができません。Dev Container を Rebuild して jq を導入してください"
fi

INPUT=$(cat)
COMMAND=$(printf '%s' "$INPUT" | jq -r '.tool_input.command // empty')
[ -z "$COMMAND" ] && exit 0

# --- コマンド全体に対するチェック -------------------------------------------

# pip による依存追加は pixi の lock(pixi.lock)を経由しないため、環境が再現できなくなる。
# `pip install` / `python -m pip install` / `uv pip install` / `pixi run pip install` を
# まとめて捕まえるため、「pip の直後に install」という形で判定する。
if printf '%s' "$COMMAND" | grep -qE '(^|[^[:alnum:]_.-])pip3?[[:space:]]+install'; then
  block "pip install は禁止です。依存追加は 'pixi add <pkg>'(開発用は 'pixi add --feature dev <pkg>')を使ってください"
fi

# results/(評価結果)・data/raw/(デモの rosbag)への
# '>' による上書きリダイレクトを禁止する。'>>' による追記は results/ の「追記のみ」規約に
# 合致するので許可する(先頭が '>' でない '>' だけを対象にしているのはそのため)。
if printf '%s' "$COMMAND" | grep -qE '(^|[^>])>[[:space:]]*([^>[:space:]][^[:space:]]*)?(results|data/raw)/'; then
  block "results/ ・ data/raw/ への '>' 上書きは禁止です。結果は新規ファイルとして書き出すか '>>' で追記してください"
fi

# --- サブコマンド単位のチェック ---------------------------------------------
# 'cd x && rm -rf y' のような連結コマンドでも各コマンドの先頭語で判定できるように、
# && || ; | $( ` の位置で分割してから 1 行ずつ調べる。
SEGMENTS=$(printf '%s\n' "$COMMAND" | sed -E 's/(&&|\|\||;|\||\$\(|`)/\n/g')

while IFS= read -r seg; do
  # 先頭の空白・'(' と、sudo / env 変数代入(FOO=bar cmd)を剥がして本体のコマンドを得る
  seg=$(printf '%s' "$seg" | sed -E 's/^[[:space:](]+//; s/^(sudo[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+)*//')
  [ -z "$seg" ] && continue

  case "$seg" in
    rm[[:space:]]*)
      # 再帰(-r/-R/--recursive)と強制(-f/--force)が両方付いた rm を止める。
      # 'rm -rf' だけを文字列一致で見ると 'rm -fr' 'rm -r -f' 'rm --recursive --force' を
      # 見逃すため、フラグを個別に判定する。
      if printf '%s' "$seg" | grep -qE '[[:space:]](-[a-zA-Z]*[rR][a-zA-Z]*|--recursive)([[:space:]]|$)' \
        && printf '%s' "$seg" | grep -qE '[[:space:]](-[a-zA-Z]*f[a-zA-Z]*|--force)([[:space:]]|$)'; then
        block "rm の再帰+強制削除(rm -rf 等)は禁止です。削除が必要なら対象を明示して人間に依頼してください"
      fi
      ;;
  esac

  # 過去の評価結果・デモの rosbag は「消さない」規約(CLAUDE.md 禁止事項)。
  # rm/mv/git rm/git mv/shred/truncate がこれらのディレクトリを対象にしていたら止める。
  if printf '%s' "$seg" | grep -qE '^(rm|mv|shred|truncate|git[[:space:]]+(rm|mv))[[:space:]]' \
    && printf '%s' "$seg" | grep -qE '(^|[[:space:]/])(results|data/raw)(/|[[:space:]]|$)'; then
    block "results/ ・ data/raw/ 配下の削除・移動は禁止です(過去の結果と生データは追記のみ)"
  fi

  case "$seg" in
    git[[:space:]]*)
      # git push --force / -f / --force-with-lease: リモートの履歴を書き換え、他者の作業や
      # レビュー済みコミットを消しうる。PoC では force push が必要な場面はないので一律禁止。
      if printf '%s' "$seg" | grep -qE '[[:space:]]push([[:space:]]|$)' \
        && printf '%s' "$seg" | grep -qE '[[:space:]](--force[a-z-]*|-[a-zA-Z]*f[a-zA-Z]*)([[:space:]]|=|$)'; then
        block "git push の force 系オプションは禁止です"
      fi
      # git reset --hard: コミットしていない変更が復元不能な形で消える。
      if printf '%s' "$seg" | grep -qE '[[:space:]]reset([[:space:]].*)?[[:space:]]--hard'; then
        block "git reset --hard は禁止です。退避したい場合は 'git stash' を使ってください"
      fi
      # git clean -f: 未追跡ファイルを削除する。-x/-X 付きだと .gitignore 対象の
      # data/raw/(収集に時間のかかるデモの rosbag)や models/ まで消えるため、一律で止める。
      if printf '%s' "$seg" | grep -qE '[[:space:]]clean([[:space:]]|$)'; then
        block "git clean は禁止です(data/raw/ や models/ の gitignore 対象ファイルまで消える恐れがあります)"
      fi
      # git add -f / --force: .gitignore を無視して追加できてしまい、rosbag(data/raw/)や
      # 中間生成物(data/interim/)がコミットされる経路になる。
      if printf '%s' "$seg" | grep -qE '[[:space:]]add([[:space:]]|$)' \
        && printf '%s' "$seg" | grep -qE '[[:space:]](-[a-zA-Z]*f[a-zA-Z]*|--force)([[:space:]]|$)'; then
        block "git add -f / --force は禁止です(.gitignore で除外した rosbag・動画・重みがコミットされる恐れがあります)"
      fi
      ;;
  esac
done <<<"$SEGMENTS"

exit 0
