# Linked 32-bit code inspection

Examined the seven PE32 x86 executables from `bench/build.sh` using Debian gcc-mingw-w64-i686-win32 package 14.2.0-19+27+b1 (compiler ID 14-win32), MinGW-w64 headers 12.0.0 and GNU objdump 2.44. Inspect the linked code because an LTO compile with `-S` can emit intermediate representation. Reproduce the counts with `python3 -B bench/assembly.py assembly`. For individual instructions and imports use, for example,

```sh
objdump -d -M intel --disassemble=_benchmark_sweep build-32/bench/athlon-tbird.exe
objdump -d -M intel --disassemble=_main build-32/bench/pentium4.exe
objdump -p build-32/bench/i686.exe
```

Static instruction sites in `_benchmark_sweep`, including the inlined `collatz64`, excluding separate functions, startup and CRT code.

| -march | ADC | SBB | SHR | RCR | SHRD | conditional jumps | XMM lines |
|---|---:|---:|---:|---:|---:|---:|---:|
| i686 | 9 | 5 | 2 | 0 | 2 | 12 | 0 |
| athlon-tbird | 9 | 5 | 2 | 2 | 0 | 12 | 0 |
| athlon-xp | 9 | 5 | 2 | 2 | 0 | 12 | 0 |
| pentium2 | 9 | 5 | 2 | 0 | 2 | 12 | 0 |
| pentium3 | 9 | 5 | 2 | 0 | 2 | 12 | 0 |
| pentium4 | 9 | 5 | 2 | 0 | 2 | 12 | 0 |
| prescott | 9 | 5 | 2 | 0 | 2 | 13 | 0 |

The K7 executables differ, but their extracted sweep listings match exactly. No MUL, IMUL, DIV, IDIV or CMOV appeared in these seven sweep bodies. This finding is specific to these files. The P4 executable uses XMM operations elsewhere in `_main`, including MOVD and PUNPCKLDQ. The common executable imports KERNEL32 and MSVCRT. Check OS/runtime compatibility on each PC.

### What carries do

For the K7 odd step the value is in EDI:ESI (high:low). EDX:EBP starts as a copy. Relevant instructions from the linked code follow.

```asm
401cdc  add ebp,esi
401cde  adc edx,edi
401ce0  add esi,ebp
401ce2  adc edi,edx
401ce4  add esi,1
401ce7  mov edx,DWORD PTR [esp+0x1c]
401ceb  adc edi,0
```

Each low-word ADD sets carry for the high-word ADC. The intervening MOV preserves flags. Together the three pairs compute 2n, 3n and 3n+1. Other ADC sites account for counters and cached lengths. CMP/SBB sequences compare 64-bit values, including the overflow guard. The K7 right shift uses SHR EDI,1 then RCR ESI,1 to carry the high word's bottom bit across. P4 uses SHRD ESI,EDI,1 then SHR EDI,1. The P4 build updates a step counter in memory at [ESP+0x18] and [ESP+0x1c] where the K7 build uses ECX and EBX. All use a scaled table load and data-dependent branches.

Instruction sites do not measure executed frequencies, latency, branch misses, cache misses or cycles. A larger table can bypass much of this code. Attributing a performance difference to ADC alone would require separate controlled measurements.
