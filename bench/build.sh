#!/bin/sh
# Run from the repository root with an i686 MinGW-w64 toolchain.
set -eu
cc=${CC:-i686-w64-mingw32-gcc}
out=build-32/bench
mkdir -p "$out"
"$cc" -v
for arch in i686 athlon-tbird athlon-xp pentium2 pentium3 pentium4 prescott; do
    tune=$arch
    if [ "$arch" = i686 ]; then tune=generic; fi
    set -x
    "$cc" -m32 -DRETRO -O3 -fomit-frame-pointer -funroll-loops -ftree-vectorize -flto -Wl,--no-insert-timestamp -march="$arch" -mtune="$tune" cc.c -o "$out/$arch.exe"
    set +x
done
