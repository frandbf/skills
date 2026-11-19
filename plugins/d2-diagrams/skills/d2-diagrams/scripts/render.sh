#!/usr/bin/env bash
# Render one .d2 file with a pinned, checksum-verified D2, and a PNG preview beside the SVG.
#
#   render.sh <in.d2> <out.svg> [--layout tala|elk|dagre] [--sketch] [--theme N] [--fonts DIR]
#
# --fonts DIR uses DIR/regular.ttf, DIR/bold.ttf and DIR/semibold.ttf when they exist (passed as
# D2_FONT_* variables: a string of flags is not split into words in zsh). The binary is cached in
# ${D2_CACHE:-$HOME/.cache/d2-diagrams}. The preview is made with rsvg-convert when it is installed,
# the same renderer as sharp, so it shows what a PNG pipeline will show (no embedded fonts, no
# Markdown labels).
set -euo pipefail

D2_VERSION=0.9.0
# From the release's SHA256SUMS. A case, not an associative array: macOS ships bash 3.2.
sum_for() {
  case $1 in
    linux-amd64) echo 5669ddc46b99e942cc96078f4a4e36d5e62103348f4c05179ede27802fdd87a9 ;;
    linux-arm64) echo ac2c028697199479acb321db1e3d68caee9f2ba492ed73caa3cd13f3829bf913 ;;
    macos-amd64) echo cad39576a480d6bb02ea142fef1726647914b0d2da51ccc9b30b660a2b1babf0 ;;
    macos-arm64) echo eaf6c0c143e56dd9fa97bfb6df25ea9c1ebce40245f056a0768cf1a6c15d3064 ;;
  esac
}

in=${1:?usage: render.sh <in.d2> <out.svg> [--layout L] [--sketch] [--theme N] [--fonts DIR]}
out=${2:?usage: render.sh <in.d2> <out.svg> [--layout L] [--sketch] [--theme N] [--fonts DIR]}
shift 2
layout=tala theme=0 sketch=() fonts=
while [ $# -gt 0 ]; do
  case $1 in
    --layout) layout=$2; shift 2 ;;
    --theme) theme=$2; shift 2 ;;
    --sketch) sketch=(--sketch); shift ;;
    --fonts) fonts=$2; shift 2 ;;
    *) echo "render.sh: unknown argument $1" >&2; exit 2 ;;
  esac
done

case "$(uname -s)" in Linux) os=linux ;; Darwin) os=macos ;; *) echo "render.sh: unsupported OS" >&2; exit 1 ;; esac
case "$(uname -m)" in x86_64|amd64) arch=amd64 ;; arm64|aarch64) arch=arm64 ;; *) echo "render.sh: unsupported CPU" >&2; exit 1 ;; esac
platform=$os-$arch
cache=${D2_CACHE:-$HOME/.cache/d2-diagrams}/v$D2_VERSION-$platform
d2=$cache/d2

if [ ! -x "$d2" ]; then
  mkdir -p "$cache"
  tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
  curl -fsSLo "$tmp/d2.tgz" "https://github.com/terrastruct/d2/releases/download/v$D2_VERSION/d2-v$D2_VERSION-$platform.tar.gz"
  if command -v sha256sum >/dev/null; then sum=$(sha256sum "$tmp/d2.tgz"); else sum=$(shasum -a 256 "$tmp/d2.tgz"); fi
  [ "${sum%% *}" = "$(sum_for "$platform")" ] || { echo "render.sh: checksum mismatch for $platform" >&2; exit 1; }
  tar -xzf "$tmp/d2.tgz" -C "$tmp"
  install -m 0755 "$tmp/d2-v$D2_VERSION/bin/d2" "$d2"
fi

if [ -n "$fonts" ]; then
  [ -f "$fonts/regular.ttf" ] && export D2_FONT_REGULAR=$fonts/regular.ttf D2_FONT_ITALIC=$fonts/regular.ttf
  [ -f "$fonts/bold.ttf" ] && export D2_FONT_BOLD=$fonts/bold.ttf
  [ -f "$fonts/semibold.ttf" ] && export D2_FONT_SEMIBOLD=$fonts/semibold.ttf
fi

"$d2" --layout "$layout" --theme "$theme" ${sketch[@]+"${sketch[@]}"} --pad 24 --scale 1 "$in" "$out"

if command -v rsvg-convert >/dev/null; then
  rsvg-convert -w 1280 "$out" -o "${out%.svg}.png"
  echo "preview: ${out%.svg}.png"
fi
viewbox=$(grep -o 'viewBox="[^"]*"' "$out" | head -1)
echo "size: $viewbox"
