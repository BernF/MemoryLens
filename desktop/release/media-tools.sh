#!/bin/bash
# Run on Apple Silicon with Xcode CLI tools, pkgconf, and (for Windows)
# LLVM-MinGW UCRT and NASM on PATH. Use a new output directory per build.
set -euo pipefail
target=${1:?Specify a target}
out=${2:?Specify a fresh directory}
jobs=${JOBS:-4}
x264=b35605ace3ddf7c1a5d67a2eb553f034aef41d55
ffmpeg=9.0.3
dopts=()
xopts=()
fopts=()
suffix=
case "$target" in
  macos-arm64) export MACOSX_DEPLOYMENT_TARGET=12.0 ;;
  windows-arm64|windows-x64)
    arch=aarch64
    if [[ $target = windows-x64 ]]; then arch=x86_64; fi
    triple=$arch-w64-mingw32
    dopts=(--cross-file="dav1d-1.5.2/package/crossfiles/$triple.meson")
    xopts=(--host="$triple" --cross-prefix="$triple-")
    fopts=(--enable-cross-compile --arch="$arch" --target-os=mingw32 --cross-prefix="$triple-")
    suffix=.exe ;;
  *) exit 2 ;;
esac
here=$(cd "$(dirname "$0")" && pwd)
mkdir "$out"
cd "$out"
root=$PWD
mkdir source tools prefix
cp "$here/media-tools.sh" source/
fetch() {
  if [[ -f $here/$1 ]]; then cp "$here/$1" "source/$1"
  else curl -fsSL --retry 3 "$2" -o "source/$1"; fi
  echo "$3  source/$1" | shasum -a 256 -c -
  tar xf "source/$1"
}
fetch "x264-$x264.tar.gz" "https://code.videolan.org/videolan/x264/-/archive/$x264/x264-$x264.tar.gz" cd71a7515b0e9a012e1ac9b1f8415bebcaf6fc97d4db32286642ac4c0fbe24f9
fetch "ffmpeg-$ffmpeg.tar.xz" "https://ffmpeg.org/releases/ffmpeg-$ffmpeg.tar.xz" ca9648b3add91f598ae8fecdddc18d8e58adc210efff22fd14a3ed39664aa7da
export PKG_CONFIG_PATH= PKG_CONFIG_LIBDIR="$root/prefix/lib/pkgconfig"
fetch zlib-1.3.2.tar.gz https://zlib.net/fossils/zlib-1.3.2.tar.gz bb329a0a2cd0274d05519d61c667c062e06990d72e125ee2dfa8de64f0119d16
fetch dav1d-1.5.2.tar.xz https://downloads.videolan.org/pub/videolan/dav1d/1.5.2/dav1d-1.5.2.tar.xz cce88ebcffd3f790bde49caa75f97b9cc2dd54ca8f57e38c62707266ec71bc4e
cp zlib-1.3.2/LICENSE source/zlib-LICENSE
cp dav1d-1.5.2/COPYING source/dav1d-COPYING
meson setup decoder dav1d-1.5.2 --prefix="$root/prefix" --libdir=lib --buildtype=release \
  --default-library=static -Denable_tools=false -Denable_tests=false ${dopts[@]+"${dopts[@]}"}
ninja -C decoder -j"$jobs" install
cd zlib-1.3.2
if [[ -n "$suffix" ]]; then
  make -j"$jobs" -f win32/Makefile.gcc PREFIX="$triple-" libz.a
  cp libz.a ../prefix/lib/
  cp zconf.h zlib.h ../prefix/include/
else
  ./configure --static --prefix="$root/prefix"
  make -j"$jobs" install
fi
cd "../x264-$x264"
./configure --prefix="$root/prefix" --disable-cli --enable-static --enable-pic ${xopts[@]+"${xopts[@]}"}
make -j"$jobs" install
cp COPYING ../source/x264-COPYING
cd "../ffmpeg-$ffmpeg"
./configure --disable-autodetect --enable-gpl --enable-libx264 --enable-libdav1d --enable-zlib --enable-static \
  --disable-shared --disable-debug --disable-doc --disable-ffplay --disable-network \
  --extra-cflags=-I../prefix/include --extra-ldflags=-L../prefix/lib \
  --pkg-config=pkgconf --pkg-config-flags=--static ${fopts[@]+"${fopts[@]}"}
for decoder in PNG H264 HEVC LIBDAV1D; do
  grep -q "^#define CONFIG_${decoder}_DECODER 1" config_components.h
done
make -j"$jobs" "ffmpeg$suffix" "ffprobe$suffix"
cp "ffmpeg$suffix" "ffprobe$suffix" ../tools/
cp COPYING.GPLv2 LICENSE.md ../source/
cd ..
echo "bash media-tools.sh $target output" >source/BUILD.txt
shasum -a 256 tools/* source/* >SHA256SUMS
