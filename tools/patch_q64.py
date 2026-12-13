"""Binary-patch Quake 64's progs.dat (its QuakeC source was never released)
to match the invulnerability changes made to the other games' source.
The add-ons Honey and Terra have the same code shape and get the same patch.

usage: py -3.12 patch_q64.py OUT.dat

  * item_artifact_invulnerability no longer puts IT_INVULNERABILITY in the
    item (so the engine never draws 666 / the pentagram icon), and
    CheckPowerups no longer subtracts that bit on expiry.
  * Hooks, by trampolines (a GOTO to code appended after the last statement):
      PlayerPreThink start   real armor back (InvulnDisplayOff self)
      SetChangeParms start   real armor back
      T_Damage start         real armor back on the target
      T_Damage invulnerable  show 999 again before returning
      PlayerPostThink end    show 999 while invulnerable (InvulnDisplayOn)
  * Two new entity fields, with fielddefs so savegames keep them.
  * Achievements off (the other games' source has them behind a switch, see
    achievement_switch.py): each
    WriteByte (MSG_x, SVC_ACHIEVEMENT); WriteString (MSG_x, "ACH_...");
    has both calls turned into "go to the next statement", unless
    build(..., achievements=True) is asked for.
"""
import struct, sys
from progsinfo import Progs, OPS
from games import pak_path
from pak import Pak

OP = {n: i for i, n in enumerate(OPS)}


SVC_ACHIEVEMENT = 52.0                             # defs.qc
OFS_PARM0, OFS_PARM1 = 4, 7


def build(src, info=None, achievements=False):
    p = Progs(src)
    st = p.statements()
    fns = {f['name']: f for f in p.functions()}
    G = {}
    for g in p.globaldefs():
        G.setdefault(g['name'], g['ofs'])
    go, ng = p.ofs['globals']
    globals_ = bytearray(p.data[go:go + ng * 4])
    so, sl = p.ofs['strings']
    strings = bytearray(p.data[so:so + sl])
    fo, nf = p.ofs['fielddefs']
    fielddefs = bytearray(p.data[fo:fo + nf * 8])

    def new_global(value=0.0, as_int=False):
        idx = len(globals_) // 4
        globals_.extend(struct.pack('<i' if as_int else '<f', value))
        return idx

    def new_string(s):
        o = len(strings)
        strings.extend(s.encode() + b'\0')
        return o

    # GetNetname's fallback item name: shorten it in place (NUL padded, so
    # no other offset moves). Only safe if nothing points inside it.
    # (other progs built from the rerelease code look the name up by key)
    old_name, new_name = b'Pentagram of Protection\0', b'Invulnerability\0'
    if old_name in strings:
        at = strings.index(old_name)
        refs = [struct.unpack_from('<i', globals_, d['ofs'] * 4)[0]
                for d in p.globaldefs() if d['type'] & 0x7fff == 1]
        assert not any(at < r < at + len(old_name) for r in refs), 'string shared'
        strings[at:at + len(old_name)] = new_name.ljust(len(old_name), b'\0')

    entityfields = p.entityfields
    f_display, f_real = entityfields, entityfields + 1
    entityfields += 2
    for name, ofs in (('invuln_display', f_display), ('invuln_real_armor', f_real)):
        fielddefs.extend(struct.pack('<HHi', 2, ofs, new_string(name)))
    g_display = new_global(f_display, True)
    g_real = new_global(f_real, True)
    ZERO, ONE, C999 = new_global(0.0), new_global(1.0), new_global(999.0)
    t1, t2, t3 = new_global(), new_global(), new_global()
    SELF, TIME = G['self'], G['time']
    ARMOR, INVFIN = G['armorvalue'], G['invincible_finished']
    IT_INV = G['IT_INVULNERABILITY']
    TARG = fns['T_Damage']['parm_start']          # first parameter: targ

    code = []

    def emit(op, a=0, b=0, c=0):
        code.append([OP[op], a, b, c])
        return len(code) - 1

    def display_off(ent):
        emit('LOAD_F', ent, g_display, t1)
        j = emit('IFNOT', t1, 0)
        emit('LOAD_F', ent, g_real, t2)
        emit('ADDRESS', ent, ARMOR, t3)
        emit('STOREP_F', t2, t3)
        emit('ADDRESS', ent, g_display, t3)
        emit('STOREP_F', ZERO, t3)
        code[j][2] = len(code) - j

    def display_on(ent):
        emit('LOAD_F', ent, g_display, t1)
        j1 = emit('IF', t1, 0)
        emit('LOAD_F', ent, INVFIN, t1)
        emit('GT', t1, TIME, t1)
        j2 = emit('IFNOT', t1, 0)
        emit('LOAD_F', ent, ARMOR, t2)
        emit('ADDRESS', ent, g_real, t3)
        emit('STOREP_F', t2, t3)
        emit('ADDRESS', ent, ARMOR, t3)
        emit('STOREP_F', C999, t3)
        emit('ADDRESS', ent, g_display, t3)
        emit('STOREP_F', ONE, t3)
        code[j1][2] = len(code) - j1
        code[j2][2] = len(code) - j2

    base = len(st)
    patches = {}                                   # statement index -> new statement

    def hook_start(fname, body):
        first = fns[fname]['first']
        start = len(code)
        body()
        code.append(list(st[first]))               # the displaced statement
        emit('GOTO', 0)
        code[-1][1] = (first + 1) - (base + len(code) - 1)
        patches[first] = [OP['GOTO'], base + start - first, 0, 0]

    def hook_replace(idx, body, tail_op):
        start = len(code)
        body()
        emit(tail_op)
        patches[idx] = [OP['GOTO'], base + start - idx, 0, 0]

    def check(idx, opname):
        if OPS[st[idx][0]] != opname:
            raise SystemExit(f'unexpected statement at {idx}: {OPS[st[idx][0]]}, wanted {opname}')

    hook_start('PlayerPreThink', lambda: display_off(SELF))
    hook_start('SetChangeParms', lambda: display_off(SELF))
    hook_start('T_Damage', lambda: display_off(TARG))

    # T_Damage: "if (targ.invincible_finished >= time) { ... return; }"
    td = fns['T_Damage']['first']
    i = td
    while not (OPS[st[i][0]] == 'LOAD_F' and st[i][0:3] == [OP['LOAD_F'], TARG, INVFIN]):
        i += 1
    check(i + 1, 'GE'); check(i + 2, 'IFNOT')
    ret = i + 2 + st[i + 2][2] - 1                 # last statement inside the block
    check(ret, 'RETURN')
    hook_replace(ret, lambda: display_on(TARG), 'RETURN')

    # PlayerPostThink: final DONE
    i = fns['PlayerPostThink']['first']
    while st[i][0] != OP['DONE']:
        i += 1
    hook_replace(i, lambda: display_on(SELF), 'DONE')

    # never give / take the engine's invulnerability bit
    for k, (op, a, b, c) in enumerate(st):
        if IT_INV in (a, b, c):
            name = OPS[op]
            if name == 'STOREP_F' and a == IT_INV:
                patches[k] = [op, ZERO, b, c]      # self.items = IT_INVULNERABILITY
            elif name == 'SUB_F' and b == IT_INV:
                patches[k] = [op, a, ZERO, c]      # self.items - IT_INVULNERABILITY

    # achievements (off unless asked for): the compiler shares the constant 52
    # with frame numbers, so the calls are skipped instead of the value changed
    gf = lambda g: struct.unpack_from('<f', globals_, g * 4)[0]
    gi = lambda g: struct.unpack_from('<i', globals_, g * 4)[0]
    wb, ws = G.get('WriteByte'), G.get('WriteString')
    found = 0
    for k in range(len(st) - 4):
        op, a, b, c = st[k]
        if not (op == OP['STORE_F'] and b == OFS_PARM1 and st[k + 1][0] == OP['CALL2']
                and st[k + 1][1] == wb and gf(a) == SVC_ACHIEVEMENT):
            continue
        s2, s3, s4 = st[k + 2], st[k + 3], st[k + 4]
        ok = (OPS[s2[0]] == 'STORE_F' and s2[2] == OFS_PARM0 and OPS[s3[0]] in ('STORE_F', 'STORE_S')
              and s3[2] == OFS_PARM1 and s4[0] == OP['CALL2'] and s4[1] == ws)
        name = p.string(gi(s3[1])) if ok else ''
        if not name.startswith('ACH_'):
            raise SystemExit(f'unexpected achievement code at statement {k}')
        if not achievements:
            patches[k + 1] = [OP['GOTO'], 1, 0, 0]
            patches[k + 4] = [OP['GOTO'], 1, 0, 0]
        found += 1
    if info is not None:
        info['achievements'] = found

    for k, s in patches.items():
        st[k] = s
    for s in code:
        for v in s[1:]:
            if not -32768 <= v <= 32767:
                raise SystemExit('jump/global out of 16-bit range')
    st.extend(code)

    # reassemble
    lumps = {
        'strings': bytes(strings),
        'statements': b''.join(struct.pack('<Hhhh', *s) for s in st),
        'functions': bytes(p.data[p.ofs['functions'][0]:p.ofs['functions'][0] + p.ofs['functions'][1] * 36]),
        'globaldefs': bytes(p.data[p.ofs['globaldefs'][0]:p.ofs['globaldefs'][0] + p.ofs['globaldefs'][1] * 8]),
        'fielddefs': bytes(fielddefs),
        'globals': bytes(globals_),
    }
    counts = {'strings': len(strings), 'statements': len(st), 'functions': p.ofs['functions'][1],
              'globaldefs': p.ofs['globaldefs'][1], 'fielddefs': len(fielddefs) // 8,
              'globals': len(globals_) // 4}
    out = bytearray(60)
    ofs = {}
    for n in ('strings', 'statements', 'functions', 'globaldefs', 'fielddefs', 'globals'):
        ofs[n] = len(out)
        out.extend(lumps[n])
    struct.pack_into('<15i', out, 0, p.version, p.crc,
                     ofs['statements'], counts['statements'], ofs['globaldefs'], counts['globaldefs'],
                     ofs['fielddefs'], counts['fielddefs'], ofs['functions'], counts['functions'],
                     ofs['strings'], counts['strings'], ofs['globals'], counts['globals'],
                     entityfields)
    print(f'patched {len(patches)} statements, appended {len(code)}; fields {p.entityfields}->{entityfields}')
    return bytes(out)


if __name__ == '__main__':
    data = Pak(pak_path('q64')).read('progs.dat')
    open(sys.argv[1], 'wb').write(build(data))
