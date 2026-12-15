"""Prepare offline Win32 kits and validate returned runs on a modern machine."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
from statistics import median
import sys

TARGETS = ("athlon-tbird", "athlon-xp", "pentium2", "pentium3", "pentium4", "prescott")
# GCC has no separate -march for each marketed model.
PROFILES = {
    **{target: target for target in TARGETS},
    "duron-spitfire": "athlon-tbird",
    "duron-morgan": "athlon-xp",
    "duron-applebred": "athlon-xp",
    "barton": "athlon-xp",
    "celeron-covington": "pentium2",
    "celeron-mendocino": "pentium2",
    "celeron-coppermine": "pentium3",
    "celeron-tualatin": "pentium3",
    "celeron-willamette": "pentium4",
    "celeron-northwood": "pentium4",
    "celeron-d-prescott": "prescott",
}
CPU_FIELDS = ("vendor", "family", "model", "stepping", "L1D_KiB", "L2_KiB",
              "MMX", "3DNow", "SSE", "SSE2", "SSE3")
LIMITS = tuple(kib * 256 for kib in (4, 8, 16, 32, 48, 64, 96, 128, 192, 256,
                                     384, 512, 768, 1024, 1536, 2048, 4096))
FIXED = 65536
COMMON = "i686"
ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def schedule(target):
    # Rotate cache order and alternate executable order within matched pairs.
    for phase, rounds in (("pilot", 3), ("test", 7)):
        for r in range(rounds):
            for i in range(len(LIMITS)):
                index = (i + 4*r) % len(LIMITS)
                limit = LIMITS[index]
                pair = (COMMON, target)
                for arch in (pair if (r + index) % 2 else pair[::-1]):
                    yield phase, r + 1, arch, limit


def batch(target, passes):
    lines = ["@echo off", "setlocal", 'pushd "%~dp0" || exit /b 1',
             "if exist data goto fail", "mkdir data || goto fail",
             "cd data || goto fail", r"..\i686.exe -cpu >raw.txt",
             "if errorlevel 1 goto fail"]
    for phase, r, arch, limit in schedule(target):
        tag = f"{phase} {r} {arch} {limit}"
        lines += [f"echo {tag}", f">>raw.txt echo {tag}",
                  f">train.cfg echo {limit}", "if errorlevel 1 goto fail",
                  f"..\\{arch}.exe -bench {passes} >>raw.txt",
                  "if errorlevel 1 goto fail"]
    lines += [">>raw.txt echo DONE", "popd", "exit /b 0", ":fail",
              "echo Failed or data already exists. Keep this kit and use a fresh copy.",
              "popd", "exit /b 1"]
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def prepare(folder, profile, passes, binaries):
    if profile not in PROFILES or not 1 <= passes <= 10000:
        raise ValueError("Unsupported CPU or pass count")
    target = PROFILES[profile]
    folder.mkdir()
    hashes = {}
    for arch in (COMMON, target):
        name = arch + ".exe"
        shutil.copyfile(binaries / name, folder / name)
        hashes[arch] = digest(folder / name)
    (folder / "run.bat").write_bytes(batch(target, passes))
    manifest = dict(profile=profile, target=target, passes=passes, sha256=hashes)
    (folder / "kit.json").write_text(json.dumps(manifest, indent=2) + "\n")


def read_kit(folder):
    kit = json.loads((folder / "kit.json").read_text())
    target, passes = kit["target"], kit["passes"]
    if PROFILES.get(kit["profile"]) != target or target not in TARGETS or type(passes) is not int or not 1 <= passes <= 10000:
        raise ValueError("Invalid kit")
    if (folder / "run.bat").read_bytes() != batch(target, passes):
        raise ValueError("Changed schedule")
    for arch in (COMMON, target):
        if digest(folder / (arch + ".exe")) != kit["sha256"][arch]:
            raise ValueError(f"Changed binary {arch}")
    lines = (folder / "data/raw.txt").read_text(encoding="ascii").splitlines()
    if not lines:
        raise ValueError("Missing CPU inventory")
    patterns = [r"([a-zA-Z0-9_]{1,12})"] + [r"(-1|[0-9]+)"]*5 + [r"(-1|[01])"]*5
    pattern = "CPU " + " ".join(f"{key}={pat}" for key, pat in zip(CPU_FIELDS, patterns))
    inventory = re.fullmatch(pattern, lines.pop(0))
    if not inventory:
        raise ValueError("Invalid CPU inventory")
    groups = {}
    hz = None
    for phase, r, arch, limit in schedule(target):
        tag = f"{phase} {r} {arch} {limit}"
        if len(lines) < 3 or lines[:2] != [tag, f"[retro] Loaded LIMIT={limit} from train.cfg"]:
            raise ValueError(f"Missing or mismatched run at {tag}")
        match = re.fullmatch(
            r"BENCH v=1 timer=QPC hz=([1-9]\d*) ticks=([1-9]\d*) seconds=(\d+\.\d{9}) "
            rf"limit={limit} passes={passes} seeds=2097150 length=556 n=1723519", lines[2])
        if not match:
            raise ValueError(f"Invalid result at {tag}")
        frequency, ticks, seconds = match.groups()
        if hz is not None and int(frequency) != hz:
            raise ValueError("QPC frequency changed")
        hz = int(frequency)
        elapsed = int(ticks) / hz
        if abs(elapsed - float(seconds)) > 1e-9:
            raise ValueError(f"Inconsistent time at {tag}")
        groups.setdefault((phase, arch, limit), []).append(elapsed / passes)
        del lines[:3]
    if lines != ["DONE"]:
        raise ValueError("Incomplete run or trailing data")
    return kit, inventory.groups(), groups


def report(folders, output):
    rows = []
    common = None
    for folder in folders:
        kit, cpu, groups = read_kit(folder)
        signature = kit["sha256"][COMMON], kit["passes"]
        if common and common != signature:
            raise ValueError("Common executable or pass count differs across machines")
        common = signature
        for arch in (COMMON, kit["target"]):
            # Select using pilot data only. Resolve exact ties toward less memory.
            best = min(LIMITS, key=lambda n: median(groups["pilot", arch, n]))
            for limit in LIMITS:
                values = groups["test", arch, limit]
                mid = median(values)
                base = groups["test", COMMON, limit]
                speedup = median(a/b for a, b in zip(base, values))
                rows.append([folder.name, kit["profile"], *cpu, kit["target"], arch,
                             kit["sha256"][arch], best//256,
                             kit["passes"], limit, limit//256, int(limit == FIXED),
                             int(limit == best), median(groups["pilot", arch, limit]),
                             *values, mid, median(abs(v-mid) for v in values),
                             2097150/mid, speedup])
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["machine", "profile", *CPU_FIELDS, "target", "binary", "sha256",
                     "pilot_choice_KiB", "passes", "entries",
                     "KiB", "fixed", "selected", "pilot_median_s",
                     *[f"test_{r}_s" for r in range(1, 8)], "median_s", "MAD_s",
                     "seeds_per_s", "paired_speedup_vs_common"])
    writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("prepare")
    make.add_argument("profile", choices=PROFILES)
    make.add_argument("folder", type=Path)
    make.add_argument("--passes", type=int, default=5)
    make.add_argument("--binaries", type=Path, default=ROOT / "build-32/bench")
    analyze = commands.add_parser("report")
    analyze.add_argument("folders", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare(args.folder, args.profile, args.passes, args.binaries)
        else:
            report(args.folders, sys.stdout)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
