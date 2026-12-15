"""CPU checks and synthetic log tests. No Windows hardware measurements."""
import csv
import io
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
sys.dont_write_bytecode = True
import suite


class Retro(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.work = Path(tmp.name)
        cls.cfg = cls.work / "train.cfg"
        cls.exe = cls.work / "retro.exe"
        cc = shlex.split(os.environ.get("CC", "gcc"))
        flags = shlex.split(os.environ.get("CFLAGS", "-O3 -Wall -Wextra"))
        cls.build = cc + flags
        subprocess.run(cc + flags + ["-DRETRO", str(ROOT / "cc.c"), "-o", str(cls.exe)],
                       check=True)

    def cli(self, *args, success=True):
        run = subprocess.run([str(self.exe), *args], cwd=self.work, capture_output=True,
                             text=True, timeout=120)
        self.assertEqual(run.returncode, 0 if success else 1, run.stdout + run.stderr)
        return run.stdout

    def test_inventory(self):
        helper = self.work / "cpu.exe"
        subprocess.run(self.build + ["-UNDEBUG", str(ROOT / "tests/test_cpu.c"),
                                     "-o", str(helper)], check=True)
        inventory = subprocess.check_output([str(helper)], text=True)
        self.assertEqual(inventory, self.cli("-cpu"))
        self.assertEqual(tuple(word.split("=")[0] for word in inventory.split()[1:]),
                         suite.CPU_FIELDS)
        subprocess.run(self.build + ["-DRETRO", "-DRETRO_NO_CPUID", str(ROOT / "cc.c"),
                                     "-o", str(helper)], check=True)
        fallback = subprocess.check_output([str(helper), "-cpu"], text=True)
        self.assertIn("vendor=unknown", fallback)
        self.assertIn("L1D_KiB=-1 L2_KiB=-1", fallback)

    def test_full_sweep(self):
        # Ascending dynamic program independent of the production cache.
        lengths = [0] * (1 << 21)
        for seed in range(2, len(lengths)):
            n, steps = seed, 0
            while n >= seed:
                n = n//2 if n % 2 == 0 else 3*n+1
                steps += 1
            lengths[seed] = steps + lengths[n]
        peak = max(lengths)
        self.assertEqual((peak, lengths.index(peak), lengths.count(peak)), (556, 1723519, 1))
        for limit in suite.LIMITS:
            self.cfg.write_bytes(f"{limit}\r\n".encode())
            result = self.cli("-bench", "2").splitlines()
            self.assertEqual(len(result), 2)
            fields = dict(item.split("=") for item in result[1].split()[1:])
            self.assertEqual([fields[k] for k in ("limit", "passes", "seeds", "length", "n")],
                             [str(limit), "2", "2097150", "556", "1723519"])
            self.assertIn(fields["timer"], ("QPC", "monotonic", "clock-cpu"))
            self.assertGreater(int(fields["ticks"]), 0)
            self.assertGreater(int(fields["hz"]), 0)
            self.assertAlmostEqual(float(fields["seconds"]),
                                   int(fields["ticks"])/int(fields["hz"]), delta=1e-9)
            self.assertEqual(self.cfg.read_bytes(), f"{limit}\r\n".encode())
        self.assertFalse((self.work / "cc.log").exists())

    def test_reject_invalid(self):
        self.cfg.unlink(missing_ok=True)
        self.cli("-bench", "1", success=False)
        self.assertFalse(self.cfg.exists())
        for bad in ("", "-1", "768", "4097", "2097152", "4294971392", "4096\n8192", "4096x"):
            self.cfg.write_text(bad)
            self.cli("-bench", "1", success=False)
            self.assertEqual(self.cfg.read_text(), bad)
        self.cfg.write_text("4096")
        for bad in ([], ["0"], ["-1"], ["1x"], ["10001"], ["1", "-log"], ["1", "-nostep"]):
            self.cli("-bench", *bad, success=False)

    def test_legacy(self):
        self.cfg.unlink(missing_ok=True)
        args = ("-start", "1", "-end", "12")
        out = self.cli(*args, "-ustep")
        self.assertIn("Longest length=261 at n=6171", out)
        self.assertIn("Runtime ", out)
        self.assertIn(int(self.cfg.read_text()), suite.LIMITS)
        self.assertIn("Loaded LIMIT=", self.cli(*args, "-stepsize", "37"))
        self.cli("-end", "21", success=False)


class Kits(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in (suite.COMMON, *suite.TARGETS):
            (self.root / (name + ".exe")).write_bytes(name.encode())

    def synthetic(self, name, target):
        folder = self.root / name
        suite.prepare(folder, target, 5, self.root)
        commands = (folder / "run.bat").read_bytes()
        self.assertEqual(commands.count(b" -bench 5 >>raw.txt\r\n"), 340)
        self.assertIn(b"i686.exe -cpu >raw.txt", commands)
        lines = ["CPU vendor=GenuineIntel family=6 model=5 stepping=1 L1D_KiB=16 "
                 "L2_KiB=0 MMX=1 3DNow=0 SSE=0 SSE2=0 SSE3=0"]
        for phase, r, arch, n in suite.schedule(target):
            # Pilot and test minima deliberately differ.
            best = 4096 if phase == "pilot" else 8192
            ticks = (100 if n == best else 200) * (2 if arch == "i686" else 1)
            lines += [f"{phase} {r} {arch} {n}", f"[retro] Loaded LIMIT={n} from train.cfg",
                      f"BENCH v=1 timer=QPC hz=100 ticks={ticks} seconds={ticks/100:.9f} "
                      f"limit={n} passes=5 seeds=2097150 length=556 n=1723519"]
        (folder / "data").mkdir()
        (folder / "data/raw.txt").write_bytes(("\r\n".join(lines) + "\r\nDONE\r\n").encode())
        return folder

    def test_profiles(self):
        for name, target in suite.PROFILES.items():
            folder = self.root / name
            suite.prepare(folder, name, 5, self.root)
            self.assertEqual((folder / (target + ".exe")).read_bytes(), target.encode())
            self.assertEqual((folder / "run.bat").read_bytes(), suite.batch(target, 5))
        self.assertEqual(suite.PROFILES["duron-spitfire"], "athlon-tbird")
        self.assertEqual(suite.PROFILES["barton"], "athlon-xp")
        self.assertEqual(suite.PROFILES["celeron-mendocino"], "pentium2")
        self.assertEqual(suite.PROFILES["celeron-d-prescott"], "prescott")

    def test_selection_and_pairing(self):
        kits = [self.synthetic(t, t) for t in suite.TARGETS]
        result = io.StringIO()
        suite.report(kits, result)
        self.assertEqual(result.getvalue().splitlines()[0],
                         (ROOT / "bench/results.csv").read_text().strip())
        rows = list(csv.DictReader(io.StringIO(result.getvalue())))
        self.assertEqual(len(rows), 34 * len(suite.TARGETS))
        for row in rows:
            self.assertEqual(row["L2_KiB"], "0")
            self.assertEqual(row["pilot_choice_KiB"], "16")
            self.assertEqual(row["selected"] == "1", row["entries"] == "4096")
            self.assertEqual(row["fixed"] == "1", row["entries"] == "65536")
            self.assertEqual(float(row["paired_speedup_vs_common"]),
                             1 if row["binary"] == "i686" else 2)
            if row["entries"] == "4096" and row["binary"] == "i686":
                self.assertEqual(float(row["median_s"]), 0.8)
                self.assertEqual(float(row["pilot_median_s"]), 0.4)

    def test_integrity(self):
        folder = self.synthetic("xp", "athlon-xp")
        path = folder / "data/raw.txt"
        original = path.read_text()
        for token in ("L2_KiB=0", "length=556", "DONE", "timer=QPC", "hz=100", "LIMIT=", "passes=5"):
            path.write_text(original.replace(token, "bad", 1))
            with self.assertRaises(ValueError):
                suite.read_kit(folder)
        path.write_text(original)
        (self.root / "i686.exe").write_bytes(b"different")
        other = self.synthetic("p4", "pentium4")
        with self.assertRaisesRegex(ValueError, "Common executable"):
            suite.report([folder, other], io.StringIO())
        (folder / "i686.exe").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Changed binary"):
            suite.read_kit(folder)


if __name__ == "__main__":
    unittest.main(verbosity=2)
