/* Synthetic CPUID leaves for processors unavailable to the test host. */
#include "../retro_cpu.h"
#include <assert.h>

static CpuRegs root, signature, desc[2], extended, caches[3];
static unsigned desc_calls;
static int amd;

static CpuRegs fake(unsigned leaf, unsigned index){
    switch(leaf){
    case 0: return root;
    case 1: return signature;
    case 2: assert(desc_calls<2); return desc[desc_calls++];
    case 4: assert(index<3); return caches[index];
    case 0x80000000u: return (CpuRegs){.a=amd ? 0x80000006u : 0};
    case 0x80000001u: assert(amd); return (CpuRegs){.d=1u<<31};
    case 0x80000005u: assert(amd); return (CpuRegs){.c=64u<<24};
    case 0x80000006u: assert(amd); return extended;
    default: assert(0); return (CpuRegs){0};
    }
}

static RetroCPU intel(unsigned descriptors){
    desc_calls=0;
    desc[0]=(CpuRegs){.a=descriptors,.b=0x80000045u};
    return detect_cpu(fake);
}

int main(void){
    RetroCPU cpu=detect_cpu(NULL);
    assert(cpu.l2==-1 && cpu.sse==-1 && cpu.family==-1);
    root=(CpuRegs){2,0x756e6547,0x6c65746e,0x49656e69}; /* GenuineIntel */
    signature=(CpuRegs){.a=0xf34,.c=1,.d=0x06800000};
    assert(intel(0x000c01).l2==-1); /* bit 31 invalidates EBX */
    assert(intel(0x400c01).l2==0);
    assert(intel(0x410c01).l2==128);
    assert(intel(0x420c01).l2==256);
    assert(intel(0x796601).l2==128);
    assert(intel(0x7a6601).l2==256);
    assert(intel(0x7b6601).l2==512);
    assert(intel(0x7b6601).l1d==8);
    assert(intel(0x7c6701).l2==1024);
    desc[1].d=0x4078;
    cpu=intel(0x6702);
    assert(desc_calls==2 && cpu.l1d==16 && cpu.l2==1024);
    assert(cpu.family==15 && cpu.model==3 && cpu.stepping==4);
    assert(cpu.mmx && cpu.sse && cpu.sse2 && cpu.sse3 && !cpu.now3d);
    root.a=4;
    signature.a=0x306a9;
    caches[0]=(CpuRegs){0x21,(7u<<22)|63,63,0}; /* 8 ways x 64 B x 64 sets */
    caches[1]=(CpuRegs){0x43,(7u<<22)|63,511,0};
    cpu=intel(0xff01);
    assert(cpu.family==6 && cpu.model==58 && cpu.l1d==32 && cpu.l2==256);

    amd=1;
    root=(CpuRegs){1,0x68747541,0x444d4163,0x69746e65}; /* AuthenticAMD */
    signature=(CpuRegs){.a=0x644,.d=1u<<23};
    const unsigned sizes[]={64,256,512};
    for(unsigned i=0;i<3;i++){
        extended.c=sizes[i]<<16;
        cpu=detect_cpu(fake);
        assert(cpu.l1d==64 && cpu.l2==(int)sizes[i]);
        assert(cpu.mmx && cpu.now3d && !cpu.sse2 && !cpu.sse3);
        assert(cpu.sse==(i==2));
        if(i==1) signature.d|=1u<<25;
    }
    print_cpu(); /* also exercise the native query */
    return 0;
}
