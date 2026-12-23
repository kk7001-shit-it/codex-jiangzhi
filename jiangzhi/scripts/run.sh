#!/bin/sh
# 找到能用的 Python（没有就下载一份免安装版），再运行 check.py。
dir=$(cd "$(dirname "$0")" && pwd)
base="$HOME/codex-jiangzhi"
export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1

usable() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; }

for name in "$base/python/bin/python3" python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 python; do
    py=$(command -v "$name") || continue
    # macOS 没装命令行工具时，/usr/bin/python3 会弹出安装窗口。
    if [ "$py" = /usr/bin/python3 ] && [ "$(uname)" = Darwin ]; then xcode-select -p >/dev/null 2>&1 || continue; fi
    usable "$py" && exec "$py" "$dir/check.py" "$@"
done

case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) t=aarch64-apple-darwin sha=608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255 ;;
    Darwin-x86_64) t=x86_64-apple-darwin sha=c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995 ;;
    Linux-x86_64) t=x86_64-unknown-linux-gnu sha=482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad ;;
    *) echo "未测成：没有可用的 Python 3.8+，请先安装"; exit 1 ;;
esac
mkdir -p "$base" && tgz="$base/python.tar.gz"
curl -fsSL --connect-timeout 20 -m 300 -o "$tgz" "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-$t-install_only_stripped.tar.gz"
got=$( (shasum -a 256 "$tgz" 2>/dev/null || sha256sum "$tgz" 2>/dev/null) | cut -d' ' -f1)
[ "$got" = "$sha" ] && tar xzf "$tgz" -C "$base"
rm -f "$tgz"
usable "$base/python/bin/python3" && exec "$base/python/bin/python3" "$dir/check.py" "$@"
echo "未测成：没有可用的 Python，自动下载也失败了，请检查网络后重试"
exit 1
