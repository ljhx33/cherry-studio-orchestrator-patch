#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

APP='/Applications/Cherry Studio.app'
VERSION=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$APP/Contents/Info.plist" 2>/dev/null || true)
if [[ "$VERSION" != '2.2.3' && "$VERSION" != '2.2.5' && "$VERSION" != '2.2.6' ]]; then
  printf '%s\n' '此维护包支持 Cherry Studio 2.2.3、2.2.5 和 2.2.6。当前版本需要对应补丁，应用未改动。'
  exit 1
fi

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
SOURCE="$APP"
if [[ $# -gt 0 ]]; then
  if [[ $# -ne 2 || "$1" != '--without-orchestrator' || ! -d "$2" ]]; then
    printf '%s\n' '用法：install.command [--without-orchestrator 官方 Cherry Studio.app 路径]' >&2
    exit 1
  fi
  SOURCE="$2"
  set -- "$1"
  /usr/bin/codesign --verify --deep --strict "$SOURCE"
fi
SOURCE_ID=$(/usr/bin/stat -f '%d:%i:%m:%c:%z' "$APP/Contents/Resources/app.asar")
WORKDIR=$(/usr/bin/mktemp -d -t cherry-orchestrator)
trap '/bin/rm -rf "$WORKDIR"' EXIT
if ! python3 -B build_app.py "$@" "$SOURCE" "$WORKDIR/Cherry Studio.app"; then
  printf '%s\n' '识别不到兼容的 Cherry Studio 构建，安装未开始。'
  exit 1
fi
[[ -d "$WORKDIR/Cherry Studio.app" ]] || exit 0
/bin/bash install_app.sh "$WORKDIR/Cherry Studio.app" "$SOURCE_ID"
