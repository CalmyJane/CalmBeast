import sys,dnfile
from dncil.cil.body import CilMethodBody
from dncil.cil.body.reader import CilMethodBodyReaderBase
from dncil.clr.token import Token,StringToken
class R(CilMethodBodyReaderBase):
    def __init__(s,pe,row): s.pe=pe; s.offset=pe.get_offset_from_rva(row.Rva)
    def read(s,n): d=s.pe.get_data(s.pe.get_rva_from_offset(s.offset),n); s.offset+=n; return d
    def tell(s): return s.offset
    def seek(s,o): s.offset=o; return o
pe=dnfile.dnPE(sys.argv[1]); t=pe.net.mdtables
def tok(x):
    if isinstance(x,StringToken):
        try: return repr(pe.net.user_strings.get(x.rid).value)
        except Exception: return hex(x.value)
    if isinstance(x,Token):
        try:
            tb=pe.net.mdtables.tables[x.table]; r=tb.rows[x.rid-1]
            n=str(getattr(r,'Name',None) or getattr(r,'TypeName',None))
            c=getattr(r,'Class',None)
            try: n=str(getattr(c.row,'TypeName',''))+'::'+n
            except Exception: pass
            return n
        except Exception: return hex(x.value)
    return '' if x is None else str(x)
for ty in t.TypeDef:
    print('### TYPE',ty.TypeNamespace,ty.TypeName)
    for f in ty.FieldList: print('  field',f.row.Name)
    for m in ty.MethodList:
        r=m.row
        print('  ## METHOD',r.Name)
        if not r.Rva: continue
        try:
            for i in CilMethodBody(R(pe,r)).instructions: print(f'    {i.offset:06x} {i.opcode.name:14} {tok(i.operand)}')
        except Exception as e: print('    ERR',e)
