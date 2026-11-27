#!/bin/bash
set -euo pipefail

APP="/Applications/Cherry Studio.app"
STAGED="${1:-}"
BACKUP_ROOT="${2:-}"
SOURCE_ID="${3:-}"

fail() { echo "错误：$*" >&2; exit 1; }
[[ -n "$STAGED" && -n "$BACKUP_ROOT" ]] || fail "用法：install_app.sh /绝对路径/Cherry\ Studio.app /绝对路径/备份目录"
[[ "$STAGED" = /* && "$BACKUP_ROOT" = /* ]] || fail "暂存包和备份目录必须使用绝对路径。"
[[ -d "$STAGED" && "$STAGED" == *.app ]] || fail "暂存路径必须是 .app 应用包。"
[[ "$STAGED" != "$APP" ]] || fail "暂存包不能是当前安装包。"
[[ ! -e "$BACKUP_ROOT" || -d "$BACKUP_ROOT" ]] || fail "备份路径已存在且不是目录。"
[[ -d "$APP" ]] || fail "找不到当前 Cherry Studio。"
exec 9< /Applications
/usr/bin/lockf -s -t 0 9 || fail "另一个安装正在运行，或无法锁定应用目录。"

require_closed() {
  local processes command
  processes="$(/bin/ps -axo command)" || fail "无法确认 Cherry Studio 是否已退出。"
  while IFS= read -r command; do
    case "$command" in
      /*.app/Contents/MacOS/Cherry\ Studio|/*.app/Contents/MacOS/Cherry\ Studio\ *)
        fail "请先完全退出 Cherry Studio 及其测试副本。" ;;
    esac
  done <<< "$processes"
}
require_closed

version_of() { /usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$1/Contents/Info.plist" 2>/dev/null; }
[[ "$(version_of "$APP")" == "2.2.3" ]] || fail "当前安装版不是 2.2.3，未修改任何文件。"
[[ "$(version_of "$STAGED")" == "2.2.3" ]] || fail "暂存版不是 2.2.3，未修改任何文件。"
/usr/bin/codesign --verify --deep --strict "$STAGED" || fail "暂存应用签名校验失败。"

mkdir -p "$BACKUP_ROOT"
STAMP="$(/bin/date +%Y%m%d-%H%M%S)-$$"
BACKUP="$BACKUP_ROOT/Cherry Studio 2.2.3 before install $STAMP.app"
[[ ! -e "$BACKUP" ]] || fail "目标备份名称已存在。"
[[ "$(/usr/bin/stat -f %d /Applications)" == "$(/usr/bin/stat -f %d "$BACKUP_ROOT")" ]] || fail "备份目录需要和 /Applications 位于同一磁盘。"

NEXT_DIR="$(/usr/bin/mktemp -d /Applications/.cherry-orchestrator.XXXXXXXX)"
NEXT="$NEXT_DIR/Cherry Studio.app"
cleanup() {
  trap '' HUP INT TERM
  if [[ ! -e "$APP" && -d "$BACKUP" ]]; then
    /bin/mv "$BACKUP" "$APP" && echo "已恢复旧应用。" >&2 ||
      printf '无法恢复旧应用，请从此处恢复：%s\n' "$BACKUP" >&2
  fi
  /bin/rm -rf "$NEXT_DIR"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

/usr/bin/ditto "$STAGED" "$NEXT"
/usr/bin/codesign --verify --deep --strict "$NEXT" || fail "复制后的暂存应用签名校验失败。"
require_closed
[[ -z "$SOURCE_ID" || "$(/usr/bin/stat -f '%d:%i:%m:%c:%z' "$APP/Contents/Resources/app.asar")" == "$SOURCE_ID" ]] ||
  fail "暂存期间应用已变更，请重新运行安装器。"

# Move the complete original on the same volume to keep a single rollback copy.
/bin/mv "$APP" "$BACKUP"
/bin/mv "$NEXT" "$APP" || fail "切换失败。"
if ! /usr/bin/codesign --verify --deep --strict "$APP"; then
  /bin/mv "$APP" "$NEXT"
  fail "安装后签名核验失败。"
fi
echo "安装完成。完整旧版备份：$BACKUP"
