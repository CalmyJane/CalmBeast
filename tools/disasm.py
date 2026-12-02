"""Recursive-descent Thumb-2 disassembler for the East Beast app image. usage: disasm.py app.bin out.lst"""
import sys,struct,collections
from capstone import *
from capstone.arm import *
b=open(sys.argv[1],'rb').read(); B=0x08003000
md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS); md.detail=True
u32=lambda a:struct.unpack_from('<I',b,a-B)[0]
inr=lambda a:B<=a<B+len(b)
ins={};funcs={};calls=collections.defaultdict(set);lits={}
work=[]
vec=[u32(B+4*i) for i in range(59)]
names={1:'Reset',2:'NMI',3:'HardFault',11:'SVC',14:'PendSV',15:'SysTick'}
for i,v in enumerate(vec[1:],1):
    if v and inr(v&~1): work.append(v&~1); funcs.setdefault(v&~1,names.get(i,f'IRQ{i-16}' if i>15 else f'exc{i}'))
def run(start):
    todo=[start]
    while todo:
        a=todo.pop()
        while inr(a) and a not in ins:
            x=next(md.disasm(b[a-B:a-B+4],a,1),None)
            if not x: break
            ins[a]=x; n=a+x.size; m=x.mnemonic; o=x.op_str
            if m.startswith('ldr') and 'pc' in o and not m.startswith('ldrd'):
                op=x.operands[-1]
                if op.type==ARM_OP_MEM and op.mem.base==ARM_REG_PC and op.mem.index==0:
                    la=((a+4)&~3)+op.mem.disp
                    if inr(la) and inr(la+3):
                        lits[a]=u32(la); v=lits[a]
                        if v&1 and inr(v&~1) and (v&~1)>=B+0xec: cand.add(v&~1)
            if m in('tbb','tbh'):
                # table size from preceding cmp/bhs
                k=None
                for p in sorted(y for y in ins if a-16<=y<a)[::-1]:
                    if ins[p].mnemonic=='cmp' and ins[p].operands[1].type==ARM_OP_IMM: k=ins[p].operands[1].imm;break
                k=(k if k is not None else 0)+1
                for t in range(k):
                    off=b[n-B+t] if m=='tbb' else struct.unpack_from('<H',b,n-B+2*t)[0]
                    todo.append(n+2*off)
                break
            g=x.groups
            if m=='bl' or m=='blx':
                if x.operands[0].type==ARM_OP_IMM:
                    t=x.operands[0].imm; calls[t].add(a); funcs.setdefault(t,f'sub_{t:08x}'); todo.append(t)
            elif m in('cbz','cbnz'): todo.append(x.operands[1].imm)
            elif m.startswith('b') and x.operands and x.operands[0].type==ARM_OP_IMM and m.split('.')[0] in('b','beq','bne','blt','bgt','ble','bge','blo','bhs','bhi','bls','bmi','bpl','bvs','bvc','bcc','bcs'):
                todo.append(x.operands[0].imm)
                if m.split('.')[0]=='b': break
            elif (m.startswith('bx')) or (m.startswith('pop') and 'pc' in o) or (m.startswith('ldm') and 'pc' in o) or (m.startswith('ldr') and o.startswith('pc')) :
                if x.cc in(ARM_CC_AL,ARM_CC_INVALID): break
            a=n
cand=set()
for w in list(work): run(w)
done=set()
while cand-done:
    c=(cand-done).pop(); done.add(c); funcs.setdefault(c,f'ptr_{c:08x}'); run(c)
with open(sys.argv[2],'w') as f:
    for a in sorted(ins):
        if a in funcs: f.write(f'\n== {funcs[a]} callers:{" ".join(hex(c) for c in sorted(calls[a]))}\n')
        x=ins[a]; f.write(f'{a:08x} {x.mnemonic:8}{x.op_str}'+(f'   ; ={lits[a]:#x}' if a in lits else '')+'\n')
cov=sum(x.size for x in ins.values()); print('funcs',len(funcs),'covered',cov,'of',len(b))
print({funcs[v&~1]:hex(v) for v in vec[1:] if v and v!=0x8003223})
mm=collections.Counter(v&~0x3ff for v in lits.values() if 0x40000000<=v<0xe0100000)
print('mmio',{hex(k):v for k,v in sorted(mm.items())})
rm=collections.Counter(v for v in lits.values() if 0x20000000<=v<0x20010000)
print('ram',[(hex(k),v) for k,v in rm.most_common(40)])
