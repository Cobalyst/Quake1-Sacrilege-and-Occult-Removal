"""Inspect a compiled progs.dat (version 6)."""
import struct

LUMPS = ['statements', 'globaldefs', 'fielddefs', 'functions', 'strings', 'globals']


class Progs:
    def __init__(self, data):
        self.data = bytearray(data)
        h = struct.unpack_from('<2i12i2i', data)
        self.version, self.crc = h[0], h[1]
        self.ofs = {}
        for i, n in enumerate(LUMPS):
            self.ofs[n] = (h[2 + i * 2], h[3 + i * 2])
        self.entityfields = h[14]

    def string(self, o):
        so, sl = self.ofs['strings']
        e = self.data.index(b'\0', so + o)
        return self.data[so + o:e].decode('latin-1')

    def functions(self):
        fo, n = self.ofs['functions']
        out = []
        for i in range(n):
            first, parm_start, locals_, profile, s_name, s_file, numparms = struct.unpack_from('<7i', self.data, fo + i * 36)
            out.append(dict(i=i, first=first, parm_start=parm_start, locals=locals_, name=self.string(s_name),
                            file=self.string(s_file), numparms=numparms, sizes=self.data[fo + i * 36 + 28:fo + i * 36 + 36]))
        return out

    def globaldefs(self):
        go, n = self.ofs['globaldefs']
        return [dict(type=t, ofs=o, name=self.string(s)) for t, o, s in
                (struct.unpack_from('<HHi', self.data, go + i * 8) for i in range(n))]

    def fielddefs(self):
        go, n = self.ofs['fielddefs']
        return [dict(type=t, ofs=o, name=self.string(s)) for t, o, s in
                (struct.unpack_from('<HHi', self.data, go + i * 8) for i in range(n))]

    def statements(self):
        so, n = self.ofs['statements']
        return [list(struct.unpack_from('<Hhhh', self.data, so + i * 8)) for i in range(n)]

    def gfloat(self, ofs):
        go, _ = self.ofs['globals']
        return struct.unpack_from('<f', self.data, go + ofs * 4)[0]

OPS = ('DONE MUL_F MUL_V MUL_FV MUL_VF DIV_F ADD_F ADD_V SUB_F SUB_V EQ_F EQ_V EQ_S EQ_E EQ_FNC '
       'NE_F NE_V NE_S NE_E NE_FNC LE GE LT GT LOAD_F LOAD_V LOAD_S LOAD_ENT LOAD_FLD LOAD_FNC ADDRESS '
       'STORE_F STORE_V STORE_S STORE_ENT STORE_FLD STORE_FNC STOREP_F STOREP_V STOREP_S STOREP_ENT '
       'STOREP_FLD STOREP_FNC RETURN NOT_F NOT_V NOT_S NOT_ENT NOT_FNC IF IFNOT CALL0 CALL1 CALL2 CALL3 '
       'CALL4 CALL5 CALL6 CALL7 CALL8 STATE GOTO AND OR BITAND BITOR').split()


def disasm(p, fname, count=None, tail=None):
    fn = {f['name']: f for f in p.functions()}[fname]
    names = {}
    for g in p.globaldefs():
        names.setdefault(g['ofs'], g['name'])
    st = p.statements()
    i = fn['first']
    end = i
    while st[end][0] != 0:      # function body ends at DONE
        end += 1
    rng = range(i, end + 1)
    if count: rng = range(i, min(end + 1, i + count))
    if tail: rng = range(max(i, end + 1 - tail), end + 1)
    for k in rng:
        op, a, b, c = st[k]
        nm = lambda x: names.get(x, str(x)) if x >= 0 else str(x)
        print(f'{k:6} {OPS[op]:10} {nm(a):24} {nm(b):24} {nm(c)}')
    return fn, end
