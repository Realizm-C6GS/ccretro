/* RETRO CPU inventory. No OS APIs or external libraries required. */
#ifndef RETRO_CPU_H
#define RETRO_CPU_H

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#if !defined(RETRO_NO_CPUID) && (defined(__i386__) || defined(__x86_64__))
# if defined(__has_include)
#  if __has_include(<cpuid.h>)
#   define RETRO_CPUID 1
#  endif
# elif defined(__GNUC__) && __GNUC__ >= 5
#  define RETRO_CPUID 1
# endif
#endif

typedef struct {
    char vendor[13];
    int family, model, stepping, l1d, l2;
    int mmx, now3d, sse, sse2, sse3;
} RetroCPU;

typedef struct { unsigned a, b, c, d; } CpuRegs;
typedef CpuRegs (*CpuQuery)(unsigned leaf, unsigned subleaf);

/* Legacy Intel leaf 2 cache descriptors. Ignore TLBs, trace cache and L3.
   0x40 means no L2, or no L3 if a separate descriptor identifies L2. */
static void intel_descriptor(RetroCPU *cpu, unsigned id){
    switch(id){
    case 0x0a: case 0x66: cpu->l1d=8; break;
    case 0x0c: case 0x0d: case 0x67: cpu->l1d=16; break;
    case 0x0e: cpu->l1d=24; break;
    case 0x2c: case 0x60: case 0x68: cpu->l1d=32; break;
    case 0x40: if(cpu->l2<0) cpu->l2=0; break;
    case 0x39: case 0x3b: case 0x41: case 0x79: cpu->l2=128; break;
    case 0x3a: cpu->l2=192; break;
    case 0x21: case 0x3c: case 0x42: case 0x7a: case 0x82: cpu->l2=256; break;
    case 0x3d: cpu->l2=384; break;
    case 0x3e: case 0x43: case 0x7b: case 0x7f: case 0x80: case 0x83:
        cpu->l2=512; break;
    case 0x44: case 0x78: case 0x7c: case 0x84: cpu->l2=1024; break;
    case 0x45: case 0x7d: case 0x85: cpu->l2=2048; break;
    }
}

static void intel_caches(RetroCPU *cpu, CpuQuery query){
    unsigned count=1;
    for(unsigned i=0;i<count;i++){
        CpuRegs r=query(2,0);
        unsigned words[]={r.a,r.b,r.c,r.d};
        if(i==0) count=r.a&255;
        for(unsigned w=0;w<4;w++){
            if(words[w] & 0x80000000u) continue;
            /* AL is a count, not a descriptor. */
            for(unsigned j=(w==0);j<4;j++)
                intel_descriptor(cpu,(words[w]>>(8*j))&255);
        }
    }
}

static void deterministic_caches(RetroCPU *cpu, CpuQuery query, unsigned leaf){
    for(unsigned i=0;i<32;i++){
        CpuRegs r=query(leaf,i);
        unsigned type=r.a&31, level=(r.a>>5)&7;
        if(!type) break;
        if((type!=1 && type!=3) || level>2) continue;
        uint64_t bytes=((uint64_t)r.c+1)*((r.b>>22)+1)*
                       (((r.b>>12)&1023)+1)*((r.b&4095)+1);
        if(bytes<1024 || bytes>(1ULL<<32)) continue;
        if(level==1) cpu->l1d=(int)(bytes/1024);
        if(level==2) cpu->l2=(int)(bytes/1024);
    }
}

/* A null query is the portable fallback. Unknown sizes are distinct from zero. */
static RetroCPU detect_cpu(CpuQuery query){
    RetroCPU cpu={"unknown",-1,-1,-1,-1,-1,-1,-1,-1,-1,-1};
    if(!query) return cpu;
    CpuRegs root=query(0,0);
    if(!root.a) return cpu;
    memcpy(cpu.vendor,&root.b,4);
    memcpy(cpu.vendor+4,&root.d,4);
    memcpy(cpu.vendor+8,&root.c,4);
    for(int i=0;i<12;i++){
        char ch=cpu.vendor[i];
        if(!((ch>='a' && ch<='z') || (ch>='A' && ch<='Z') ||
             (ch>='0' && ch<='9'))) cpu.vendor[i]='_';
    }
    CpuRegs id=query(1,0);
    unsigned family=(id.a>>8)&15;
    cpu.family=family;
    if(family==15) cpu.family+=(id.a>>20)&255;
    cpu.model=(id.a>>4)&15;
    if(family==6 || family==15) cpu.model|=(id.a>>12)&240;
    cpu.stepping=id.a&15;
    cpu.mmx=(id.d>>23)&1;
    cpu.sse=(id.d>>25)&1;
    cpu.sse2=(id.d>>26)&1;
    cpu.sse3=id.c&1;
    unsigned ext=query(0x80000000u,0).a;
    cpu.now3d=ext>=0x80000001u ? (int)(query(0x80000001u,0).d>>31) : 0;
    if(!strcmp(cpu.vendor,"AuthenticAMD")){
        if(ext>=0x80000005u) cpu.l1d=query(0x80000005u,0).c>>24;
        if(ext>=0x80000006u) cpu.l2=query(0x80000006u,0).c>>16;
        if(ext>=0x8000001du) deterministic_caches(&cpu,query,0x8000001du);
    } else if(!strcmp(cpu.vendor,"GenuineIntel")){
        if(root.a>=2) intel_caches(&cpu,query);
        if(root.a>=4) deterministic_caches(&cpu,query,4);
        if(cpu.l2<0 && ext>=0x80000006u){
            unsigned size=query(0x80000006u,0).c>>16;
            if(size) cpu.l2=(int)size;
        }
    }
    return cpu;
}

#ifdef RETRO_CPUID
#include <cpuid.h>
static CpuRegs read_cpu(unsigned leaf, unsigned subleaf){
    CpuRegs r;
    __cpuid_count(leaf,subleaf,r.a,r.b,r.c,r.d);
    return r;
}
#endif

static void print_cpu(void){
    CpuQuery query=NULL;
#ifdef RETRO_CPUID
    /* GCC checks whether the EFLAGS ID bit can be toggled on 32-bit x86. */
    if(__get_cpuid_max(0,NULL)) query=read_cpu;
#endif
    RetroCPU cpu=detect_cpu(query);
    printf("CPU vendor=%s family=%d model=%d stepping=%d L1D_KiB=%d L2_KiB=%d "
           "MMX=%d 3DNow=%d SSE=%d SSE2=%d SSE3=%d\n",
           cpu.vendor,cpu.family,cpu.model,cpu.stepping,cpu.l1d,cpu.l2,
           cpu.mmx,cpu.now3d,cpu.sse,cpu.sse2,cpu.sse3);
}
#endif
