"""Extract the linked Win32 benchmark loop, excluding CRT and setup code."""
import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re
import subprocess

from suite import COMMON, TARGETS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--objdump", default="objdump")
    parser.add_argument("--binaries", type=Path, default=Path("build-32/bench"))
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    print("binary sha256 adc sbb shr rcr shrd mul imul div idiv cmov* jcc xmm-lines")
    for arch in (COMMON, *TARGETS):
        exe = args.binaries / (arch + ".exe")
        dump = subprocess.check_output(
            [args.objdump, "-d", "-M", "intel", "--no-show-raw-insn", str(exe)],
            text=True)
        if "file format pei-i386" not in dump:
            parser.error(f"Expected PE32 i386 for {exe}")
        match = re.search(r"^[0-9a-f]+ <_?benchmark_sweep(?:\.[^>]*)?>:\n(.+?)\n\n",
                          dump + "\n\n", re.M | re.S)
        if not match:
            parser.error(f"Cannot locate benchmark_sweep in {exe}. Check symbols.")
        body = match.group(1)
        (args.directory / (arch + ".asm")).write_text(match.group().strip() + "\n")
        counts = Counter(re.findall(r"^\s*[0-9a-f]+:\s+(\w+)", body, re.M))
        print(arch, hashlib.sha256(exe.read_bytes()).hexdigest(),
              *(counts[m] for m in "adc sbb shr rcr shrd mul imul div idiv".split()),
              sum(v for m, v in counts.items() if m.startswith("cmov")),
              sum(v for m, v in counts.items() if m.startswith("j") and m != "jmp"),
              sum("xmm" in line for line in body.splitlines()))


if __name__ == "__main__":
    main()
