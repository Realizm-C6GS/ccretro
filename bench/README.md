# CCRetro on K7 and Pentium 4

This experiment measures one thread scanning the **same 2,097,150 seeds** on each computer. Keep the software lookup table size distinct from the physical L1/L2 cache. Changing the table also changes the number of Collatz steps computed before a lookup hits.

## Build once on a modern machine

Use the same source and compiler for every machine. Run from the repository root. This checkout uses `cc.c` and `retro_cpu.h`. The historical Makefile instructions in the root README do not apply here. No GMP or OpenMP is needed for RETRO.

On Windows with a 32-bit MinGW-w64 GCC and binutils in PATH, use cmd.exe.

```bat
set CC=gcc
gcc -v
build-32.bat bench
python -B bench\assembly.py assembly
```

On Linux with the i686 MinGW-w64 toolchain, use the equivalent commands below. On Debian the relevant packages are gcc-mingw-w64-i686-win32 and binutils-mingw-w64-i686. Use the Win32 thread model with MSVCRT for these builds.

```sh
CC=i686-w64-mingw32-gcc-win32 sh bench/build.sh >build.log 2>&1
python3 -B bench/assembly.py assembly --objdump i686-w64-mingw32-objdump
```

Stop on any build error. Keep the compiler version, commands, source revision, patch hash and binary hashes. All seven files go under `build-32/bench/`. The benchmark builds use `-m32 -DRETRO -O3 -fomit-frame-pointer -funroll-loops -ftree-vectorize -flto -Wl,--no-insert-timestamp`. The linker flag removes PE timestamps. The normal batch build retains its original flags and targets plus both K7 targets. Its generic tuning fallback is disabled in the strict benchmark subset. Avoid mixing output directories or using `-march=native`.

| Executable | -march | -mtune | Where to run |
|---|---|---|---|
| i686.exe | i686 | generic | All listed hosts, same file and SHA-256 |
| athlon-tbird.exe | athlon-tbird | athlon-tbird | Thunderbird and Duron Spitfire, no SSE assumed |
| athlon-xp.exe | athlon-xp | athlon-xp | Athlon XP including Barton, Duron Morgan and Applebred, SSE allowed |
| pentium2.exe | pentium2 | pentium2 | Celeron Covington and Mendocino, MMX |
| pentium3.exe | pentium3 | pentium3 | Celeron Coppermine and Tualatin, SSE |
| pentium4.exe | pentium4 | pentium4 | Willamette and Northwood including Celeron, SSE2 |
| prescott.exe | prescott | prescott | Pentium 4 Prescott and Celeron D Prescott, SSE3 |

Do not use Prescott/SSE3 flags on a Willamette or Northwood. Do not substitute XP code on Thunderbird, even if one compiler happens to produce identical bytes. Compiler runtimes and OS imports can impose additional requirements. Check the exact files on each target before measuring.

## Identify the processor

Run `i686.exe -cpu` before trying a tuned executable. Each kit also records that output once, outside all measured intervals. The CSV repeats vendor, display family, model, stepping, L1 data and L2 sizes in KiB and the CPUID feature bits. A value of -1 means unknown. A reported 0 KiB L2 can indicate a processor such as Covington with no L2. It still uses a software table.

The probe reads AMD extended cache leaves, legacy Intel leaf 2 descriptors and deterministic cache information when available. Firmware, virtualization and undocumented descriptors can limit accuracy. Cross-check against your hardware. A CPU flag alone does not verify OS support. Choose the kit by CPU core, since branding and cache capacity alone cannot identify the instruction set.

The common benchmark binary requires i686. For earlier processors use a compatible legacy build and runtime. The GCC probe checks for CPUID support on 32-bit x86 before issuing the instruction. Builds without the requisite header or with `-DRETRO_NO_CPUID` report unknown values. The benchmark does not need successful CPU identification.

## Run the tests on a modern developer machine

Use Python 3.8+ and native GCC. The existing suite also needs GMP development files and OpenMP. The second command only needs native C and Python. Its report fixtures use synthetic numbers.

```sh
CC=gcc python3 tests/run_tests.py
CC=gcc python3 tests/test_benchmark.py
```

## Prepare and run the experiment

Use Python on the **build machine only**. On Windows substitute `python` for `python3`. Use a new directory per kit and distinct machine names. If using the supplied kits, skip preparation. Keep each kit together. Use this version of the reporter for the 17-size schedule.

The first preparation argument can be any architecture name from the table except `i686`, or a profile below. Profiles share a real GCC target where the compiler offers no separate tuning option.

| Profiles | GCC target |
|---|---|
| `duron-spitfire` | athlon-tbird |
| `duron-morgan`, `duron-applebred`, `barton` | athlon-xp |
| `celeron-covington`, `celeron-mendocino` | pentium2 |
| `celeron-coppermine`, `celeron-tualatin` | pentium3 |
| `celeron-willamette`, `celeron-northwood` | pentium4 |
| `celeron-d-prescott` | prescott |

```sh
python3 bench/suite.py prepare athlon-tbird TBIRD --passes 5
python3 bench/suite.py prepare athlon-xp XP --passes 5
python3 bench/suite.py prepare pentium4 P4 --passes 5
python3 bench/suite.py prepare duron-spitfire DURON --passes 5
python3 bench/suite.py prepare barton BARTON --passes 5
python3 bench/suite.py prepare celeron-northwood CELNW --passes 5
python3 bench/suite.py prepare prescott PRESCOTT --passes 5
```

1. Save a pristine copy of each kit including `kit.json`. Copy only the matching folder to a writable local drive on each test PC. The generated `run.bat` requires Windows NT-style cmd.exe with extensions. No network, Python, GMP, OpenMP or compiler is needed there.
2. Fill in `machines.csv`. Record actual clock under load, cache sizes, FSB, RAM, chipset, OS and cooling. Keep power settings, background activity, service packs and memory configurations as comparable as possible. Stabilize temperatures. Disable HT if possible or leave the sibling idle. Pin to one logical CPU where supported, especially for old QPC implementations. Check for drift or throttling. Use real MHz, never the Athlon XP model number. Report stock systems separately from any matched-clock experiment.
3. Smoke-test both files in a separate scratch directory. Example for an XP kit with the working directory initially at its root, using cmd.exe.

```bat
mkdir smoke
cd smoke
>train.cfg echo 65536
..\i686.exe -bench 5
..\athlon-xp.exe -bench 5
cd ..
```

   Check the timer, positive elapsed time, maximum length 556 and seed 1723519. Try 1048576 entries as well. Aim for at least one second per timed sample on the fastest configuration. If needed, regenerate **all** kits with the same higher pass count before collecting data. Check long intervals against an external clock allowing for untimed startup, cache construction and warm-up. Discard a session with clock jumps or unstable frequencies and retain its logs with the reason.
4. In each clean kit, run `run.bat` once. It creates a private `data` directory, refuses to overwrite prior runs and writes `data/raw.txt`. Expect 340 timed invocations per machine and a final DONE marker. Use a fresh copy for repeats. Copy the whole kit back without editing the log or replacing binaries. Compare returned manifests with the pristine copies.
5. On the build machine, combine the returned kits in one command so the common hash and pass count are checked across hosts.

```sh
python3 bench/suite.py report TBIRD XP P4 > measured.csv
```

The report checks schedule, completeness, executable hashes, loaded limits, QPC frequency within each host, times and answers. Check the command exit status before using the CSV. The folder basename identifies the host. Preserve raw logs and the hardware sheet with the CSV. The supplied templates contain no measured data.

### Workload and timing

Each process loads a strict decimal `train.cfg` from its current directory, builds the table and runs one untimed full sweep. It then measures N sweeps of integers 2 through 2,097,151 inclusive, equivalent to `-start 1 -end 20 -nostep`, using the production `collatz64`. Each sweep checks the unique maximum. The interval includes the sweep loop, record comparison and result check. It excludes process startup, training, allocation, table construction, initial warm-up, output and teardown. There is no per-seed printing or logging. A volatile seed read and separate sweep function keep repeated work in the linked code.

Win32 uses QueryPerformanceCounter and QueryPerformanceFrequency. The result keeps integer ticks and frequency, with elapsed seconds computed after subtraction. Linux uses CLOCK_MONOTONIC. Legacy targets without that timer use labeled clock() CPU time. The Windows report accepts only QPC. Decimal places describe formatting, not clock accuracy. A nonpositive benchmark interval is an error.

Ordinary RETRO runs retain auto-training and logging and now print scan time including any progress and log writes during the loop. For an optional check of the buffer trainer, run `i686.exe -start 1 -end 20 -nostep` once in a new empty directory per system and binary. Save its generated `train.cfg`, then use that value with `-bench` to measure a frozen choice. Keep these separate from the pilot-selected results. Auto-training times buffer operations and may choose a different limit each launch without a valid file. On DOS or Windows 9x use a compatible compiler/runtime and manual fixed-file runs if available. The supplied PE files are Windows console binaries and the automated runner assumes cmd.exe.

### Read the results

The suite and buffer trainer use 17 table sizes in KiB. The intermediate points help locate changes near cache boundaries.

```text
4  8  16  32  48  64  96  128  192  256  384  512  768  1024  1536  2048  4096
```

A manual `train.cfg` holds the **entry count**. Multiply KiB by 256 for four-byte entries. Any whole KiB from 4 through 4096 is accepted. For example, 48 KiB uses 12288 entries. A 64 KiB Duron, 256 KiB Thunderbird, 512 KiB Barton and 1 MiB Prescott have matching table sizes of 16384, 65536, 131072 and 262144 entries. Actual hit rates also depend on code, stack, other data, cache associativity and the L1/L2 relationship.

`L1D_KiB` and `L2_KiB` describe hardware. `KiB` is the tested software table and `pilot_choice_KiB` is the empirically selected table. No detected cache size overrides the experiment.
Every round rotates cache order and alternates common and CPU-specific runs within pairs. The lowest median of three pilot rounds selects the limit **per host and binary**. Exact ties favor smaller tables. Seven subsequent rounds at every limit supply the reported results. Do not select again from those seven.

- **Primary hardware comparison.** Use `binary=i686` and `fixed=1` (65,536 entries, 256 KiB) on every machine. Check all other common limits for sensitivity. This compares systems including memory, chipset and clock.
- **Compiler effect.** At each identical limit on one machine, use the median of seven paired common seconds divided by target seconds. A ratio above 1 favors the target build. Compare the dedicated builds across machines at the fixed limit as a separate result.
- **Cache effect.** For each binary compare its fixed median with its `selected=1` median. Use the selected common rows to compare individually tuned caches with the same code. Selected target rows combine code and cache tuning.
- **Across systems.** For each comparison in `comparison.csv`, divide P4 median seconds by K7 median seconds. Above 1 favors K7. Report median absolute deviation (MAD) alongside each median. For context, seeds per million cycles equals seeds per second divided by measured MHz at a stable frequency. This estimate is sensitive to memory and OS effects. Small differences within run-to-run scatter warrant more independent sessions.

All report times are seconds per sweep, calculated as ticks / frequency / passes. Throughput is 2,097,150 divided by median seconds. Keep all seven observations. Flag interruptions before rerunning an entire session.

## Linked assembly

See [assembly notes](ASSEMBLY.md) for observed GCC output and interpretation. Regenerate after any compiler or source change.
