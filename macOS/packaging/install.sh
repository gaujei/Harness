#!/bin/sh
# Harness² macOS offline installer (做法 A: 規格見 docs/安裝程式-規格與計畫-2026-12-27.md).
#
# Put this file at the top of the unpacked source archive (next to pyproject.toml, wheelhouse/
# and SHA256SUMS). It builds a virtual environment under a folder YOU choose and installs
# Harness² into it from the archive's own wheelhouse. Nothing else on the machine is touched:
# no sudo, no PATH or shell-profile edits, no launchd, no ports, no network.
#
# Usage:
#   sh install.sh --prefix /absolute/path/for/the/env [--python /absolute/path/to/python3] [--yes]
#
# Without --yes it only prints what it would do (dry run) and writes nothing.
# Exit status: 0 done (or dry run shown), 1 something the machine lacks or a check failed,
#              2 wrong use of this script.

set -u

PREFIX=""
PYTHON="${HARNESS2_PYTHON:-}"
YES=0
SRC=$(CDPATH= cd -- "$(dirname -- "$0")" && /bin/pwd -P)

VERSION=$(awk '/^\[/ { in_project = ($0 == "[project]"); next } in_project && /^version *=/ { gsub(/^version *= *"|".*$/, ""); print; exit }' "${SRC}/pyproject.toml" 2>/dev/null)
PHASE=check_failed

say() { printf '%s\n' "$*"; }
# 錯誤一律走 stderr：固定的 snake_case 代碼 + 一句人話；家目錄以 ~ 顯示，不印完整家目錄路徑。
# 遮蔽用純 shell 字串比對（不用 sed：HOME 含 # [ \ * 或非法位元組時 sed 會出錯或漏遮）；
# HOME 與它解開符號連結後的實體路徑都遮；後面緊接檔名字元時不換（避免 /home/plain 誤遮 /home/plainX）。
mask_home() {
    mh_rest=$1
    for mh_home in "${HOME:-}" "$(cd -P -- "${HOME:-/nonexistent-home}" 2>/dev/null && /bin/pwd -P)"; do
        mh_home=${mh_home%/}
        [ -n "$mh_home" ] || continue
        mh_out=""
        while :; do
            case "$mh_rest" in *"$mh_home"*) ;; *) break ;; esac
            mh_before=${mh_rest%%"$mh_home"*}
            mh_after=${mh_rest#*"$mh_home"}
            case "$mh_after" in
                [A-Za-z0-9._-]*) mh_out="${mh_out}${mh_before}${mh_home}" ;;
                *) mh_out="${mh_out}${mh_before}~" ;;
            esac
            mh_rest=$mh_after
        done
        mh_rest="${mh_out}${mh_rest}"
    done
    printf '%s' "$mh_rest"
}
err() {
    printf '%s: %s\n' "$1" "$(mask_home "$2")" >&2
}
fail() { err "$PHASE" "$*"; exit 1; }
print_usage() { say "用法：sh install.sh --prefix <絕對路徑> [--python <絕對路徑>] [--yes]"; }
usage_error() { err usage_error "$*"; print_usage >&2; exit 2; }
print_help() {
    say "harness2-install：把 Harness² 從解壓縮資料夾內的 wheelhouse 離線安裝到你指定的虛擬環境。"
    say ""
    print_usage
    say ""
    say "參數："
    say "  --prefix <絕對路徑>   必填。安裝資料夾，必須不存在或是空資料夾，且不可在系統目錄或來源資料夾內"
    say "  --python <絕對路徑>   Python 3.11 以上；也可用環境變數 HARNESS2_PYTHON"
    say "  --yes                 真的安裝；不加只預演、不寫任何東西（本腳本不 sudo、不連網、不改 PATH、不開埠、不開機自啟）"
    say "  --version             印出版本後結束"
    say "  -h, --help            印出這份說明後結束"
    say ""
    say "結束碼："
    say "  0  完成（或預演已顯示）"
    say "  1  已執行但失敗：機器缺條件、檔案核對不符、安裝步驟失敗"
    say "  2  用法錯誤，或無法確認狀態（參數不對、安裝資料夾不合格、讀不到版本）"
    say "  129、130、143  被 HUP、INT、TERM 中斷（暫存資料夾已清；不會刪安裝資料夾）"
    say ""
    say "環境變數："
    say "  HARNESS2_PYTHON  --python 的預設值"
    say "  其餘與 pip／Python 有關的變數在安裝時一律被忽略（用乾淨環境執行）"
}

while [ $# -gt 0 ]; do
    case "$1" in
        --prefix) [ $# -ge 2 ] || usage_error "--prefix 需要一個路徑"; PREFIX="$2"; shift 2 ;;
        --python) [ $# -ge 2 ] || usage_error "--python 需要一個路徑"; PYTHON="$2"; shift 2 ;;
        --yes) YES=1; shift ;;
        -h|--help) print_help; exit 0 ;;
        --version) [ -n "$VERSION" ] || { err version_unknown "讀不到版本（請在解壓縮資料夾內執行；找不到 pyproject.toml 的 [project] version）"; exit 2; }; say "harness2-install $VERSION"; exit 0 ;;
        *) usage_error "不認得的參數：$1" ;;
    esac
done

# ---- 使用條件（全部先檢查，才可能寫東西）-------------------------------------------------
[ -n "$PREFIX" ] || usage_error "必須用 --prefix 指定安裝資料夾（沒有預設值）"
case "$PREFIX" in /*) ;; *) usage_error "--prefix 必須是絕對路徑" ;; esac
case "$PREFIX" in *"/../"*|*"/.."|*"/./"*|*"/.") usage_error "--prefix 不可含 . 或 .. 段" ;; esac
case "$PREFIX" in *:*) usage_error "--prefix 不可含冒號" ;; esac
[ "$(printf '%s' "$PREFIX" | wc -l | tr -d ' ')" = "0" ] || usage_error "--prefix 不可含換行"

# 正規化：壓縮連續斜線、去尾斜線，再解開符號連結（對最近的已存在上層做 cd -P），
# 原字串與解析後的路徑都要通過系統目錄檢查（磁碟不分大小寫，所以轉小寫比對）。
PREFIX=$(printf '%s' "$PREFIX" | sed 's#//*#/#g; s#/$##')
[ -n "$PREFIX" ] || usage_error "--prefix 不可是根目錄"
ANCESTOR=$PREFIX
REST=""
while [ ! -e "$ANCESTOR" ]; do
    [ ! -L "$ANCESTOR" ] || usage_error "--prefix 路徑含失效的符號連結：$ANCESTOR"
    REST="/$(basename -- "$ANCESTOR")$REST"
    ANCESTOR=$(dirname -- "$ANCESTOR")
done
if [ -d "$ANCESTOR" ]; then
    RESOLVED=$(cd -P -- "$ANCESTOR" && /bin/pwd -P) || usage_error "無法解析 --prefix 的上層：$ANCESTOR"
    RESOLVED=$(printf '%s' "${RESOLVED}${REST}" | sed 's#//*#/#g; s#/$##')
    [ -n "$RESOLVED" ] || usage_error "--prefix 解析後是根目錄"
    case "$RESOLVED" in *:*) usage_error "--prefix 解析後含冒號" ;; esac
    [ "$(printf '%s' "$RESOLVED" | wc -l | tr -d ' ')" = "0" ] || usage_error "--prefix 解析後含換行"
else
    usage_error "--prefix 的上層不是資料夾：$ANCESTOR"
fi
for candidate in "$PREFIX" "$RESOLVED"; do
    lower=$(printf '%s' "$candidate" | tr 'A-Z' 'a-z')
    case "$lower" in
        /bin|/bin/*|/sbin|/sbin/*|/usr|/usr/*|/etc|/etc/*|/system|/system/*|/library|/library/*|\
        /private/etc|/private/etc/*|/private/var/db|/private/var/db/*|/var/db|/var/db/*|\
        /dev|/dev/*|/cores|/cores/*|/applications|/applications/*|\
        /opt/homebrew|/opt/homebrew/*|/opt/local|/opt/local/*|\
        /.nofollow|/.nofollow/*|/.resolve|/.resolve/*|/.vol|/.vol/*)
            usage_error "--prefix 不可在系統或 Homebrew 目錄：$candidate" ;;
    esac
done
PREFIX=$RESOLVED
case "${PREFIX}/" in "${SRC}/"*) usage_error "--prefix 不可在來源資料夾內" ;; esac

[ "$(id -u)" != "0" ] || usage_error "不要用 root 或 sudo 執行"

if [ -e "$PREFIX" ]; then
    if [ ! -d "$PREFIX" ] || ! LISTING=$(ls -A "$PREFIX" 2>/dev/null) || [ -n "$LISTING" ]; then
        usage_error "--prefix 已存在且不是空資料夾：${PREFIX}（本腳本不覆蓋、不升級）"
    fi
fi

[ -n "$PYTHON" ] || usage_error "請用 --python 或環境變數 HARNESS2_PYTHON 指定 Python（絕對路徑）"
case "$PYTHON" in /*) ;; *) usage_error "Python 必須是絕對路徑：$PYTHON" ;; esac
[ -x "$PYTHON" ] || fail "找不到可執行的 Python：$PYTHON"

[ -f "${SRC}/pyproject.toml" ] || fail "找不到 ${SRC}/pyproject.toml；請把本腳本放在解壓縮後的資料夾最上層"
[ -d "${SRC}/wheelhouse" ] || fail "找不到 ${SRC}/wheelhouse"
[ -f "${SRC}/SHA256SUMS" ] || fail "找不到 ${SRC}/SHA256SUMS，無法確認檔案完整，停止"

# ---- 完整性：SHA256SUMS 必須通過，且與資料夾內的檔案清單完全一致 --------------------------------
# （多出一個沒列入的檔案、少一行、夾一行垃圾、符號連結，都會停。限制：SHA256SUMS 與壓縮包同源，
#  可被一併替換，只能防損壞或誤改；要防惡意替換，請另行核對公布的壓縮包 sha256。）
( cd "$SRC" && shasum -a 256 -c SHA256SUMS >/dev/null 2>&1 ) || fail "SHA256SUMS 核對失敗：檔案被改過或不完整，停止"
[ -z "$(cd "$SRC" && find . -type l | head -n 1)" ] || fail "來源資料夾內有符號連結，停止"
grep -Ev '^[0-9a-f]{64}  \./' "${SRC}/SHA256SUMS" | grep -q . && fail "SHA256SUMS 有格式不符的行（每行必須是 64 位十六進位雜湊、兩個空白、./路徑），停止"
LISTED=$(sed 's/^[0-9a-f]\{64\}  //' "${SRC}/SHA256SUMS" | LC_ALL=C sort)
FOUND=$(cd "$SRC" && find . ! -type d ! -path ./SHA256SUMS) || fail "無法讀取來源資料夾內的所有檔案，停止"
PRESENT=$(printf '%s\n' "$FOUND" | LC_ALL=C sort)
[ "$LISTED" = "$PRESENT" ] || fail "資料夾內的檔案與 SHA256SUMS 不一致（多出或缺少檔案；Finder 留下的 .DS_Store 之類雜物也會，請刪除後重試），停止"
ls "$SRC"/wheelhouse/*.whl >/dev/null 2>&1 || fail "wheelhouse 內沒有任何 wheel"

# ---- 預演 -----------------------------------------------------------------------------
say "Harness² 離線安裝"
say "  來源資料夾：$SRC"
say "  安裝資料夾：${PREFIX}（虛擬環境）"
say "  使用 Python：$PYTHON"
say "  步驟：1 建立虛擬環境  2 用 wheelhouse 離線建置並安裝  3 執行 harness2 --help 驗證（來源檔案先與 SHA256SUMS 完全比對）"
say "  不會做：改 PATH 或 shell 設定、sudo、系統目錄、開埠、開機自啟、連網"
if [ "$YES" != "1" ]; then
    say "這是預演，沒有寫任何東西。確認後加上 --yes 才會安裝。"
    exit 0
fi

# ---- 安裝 -----------------------------------------------------------------------------
# 先設好 trap 再建暫存夾（收到訊號時不會留下半途的暫存夾）。
WORK=""
PHASE=install_failed
cleanup() { [ -n "$WORK" ] && [ -d "$WORK" ] && rm -rf "$WORK"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
WORK=$(mktemp -d "${TMPDIR:-/tmp}/harness2-install.XXXXXX") || fail "無法建立暫存資料夾"
mkdir "$WORK/home" "$WORK/tmp" || fail "無法建立暫存 HOME 或 TMPDIR"

# 之後每個子行程都用「乾淨環境」：env -i 只放行 PATH、語系，HOME 與 TMPDIR 指到暫存夾。
# 用白名單而不是清單掉 PIP_*：pip 認含 - 的名稱（PIP_FIND-LINKS）、Python 也認 PYTHONPYCACHEPREFIX、
# SETUPTOOLS_USE_DISTUTILS 等，黑名單一定漏；pip 另開的建置子行程也不吃 --isolated。
clean_env() {
    env -i PATH="$PATH" HOME="$WORK/home" TMPDIR="$WORK/tmp" \
        ${LANG:+LANG="$LANG"} ${LC_ALL:+LC_ALL="$LC_ALL"} ${LC_CTYPE:+LC_CTYPE="$LC_CTYPE"} "$@"
}

# 在暫存複本建置，讓解壓縮資料夾保持乾淨（build/、*.egg-info 不會留在來源）。
cp -R "$SRC" "$WORK/src" || fail "複製來源失敗"

clean_env "$PYTHON" -I -m venv "$PREFIX" || fail "建立虛擬環境失敗：${PREFIX}（已建立的部分請自行確認後處理）"

clean_env PIP_CONFIG_FILE=/dev/null "$PREFIX/bin/python" -I -m pip --isolated --disable-pip-version-check install \
    --no-cache-dir --no-deps --no-index --find-links "$WORK/src/wheelhouse" "$WORK/src" \
    || fail "離線建置安裝失敗（Python 版本不在支援範圍時 pip 會在上方說明原因）。${PREFIX} 已建立，請自行確認後處理，本腳本不會刪它"

[ -x "$PREFIX/bin/harness2" ] || fail "安裝後找不到 $PREFIX/bin/harness2"
clean_env "$PREFIX/bin/harness2" --help >/dev/null 2>&1 || fail "安裝後 harness2 --help 失敗"

say "安裝完成：$PREFIX"
say "下一步（自己決定要不要做；本腳本沒有改任何設定）："
say "  $PREFIX/bin/harness2 check --bench demo"
say "  $PREFIX/bin/harness2 demo --output <輸出資料夾> --k 2"
say "  想直接打 harness2：自行把 $PREFIX/bin 加進 PATH"
say "  移除：確認路徑後自行刪除 ${PREFIX}；harness2 uninstall --list 可列出執行期留下的位置"
exit 0
