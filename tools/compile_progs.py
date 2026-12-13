"""Compile the modified game code (QuakeC, in ../src) with FTEQCC.

usage: py -3.12 compile_progs.py [OUTDIR] [--fteqcc PATH]

Writes OUTDIR/<codebase>/progs.dat (default OUTDIR: ../build/progs) for each
codebase.  The codebases are the folders ../src/quakec, ../src/quakec_rogue
and so on, or, where a folder is missing, the same folder inside
../src/quakec_source.zip (the form they are published in).  FTEQCC comes
from https://www.fteqcc.org; it is looked for in ./fteqcc/ and on PATH unless
--fteqcc is given.

Scourge of Armagon (quakec_hipnotic), Dissolution of Eternity (quakec_rogue)
and Capture the Flag (quakec_ctf) are compiled WITHOUT -Fautoproto; the
others with it.  FTEQCC stamps the date into some outputs, so a rebuild can
differ from the release's progs.dat in that one string only.
Each codebase is compiled in a scratch copy, so the source tree stays clean.
"""
import glob, os, re, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, '..', 'src'))
SOURCE_ZIP = os.path.join(SRC, 'quakec_source.zip')
CODEBASES = ['quakec', 'quakec_hipnotic', 'quakec_rogue', 'quakec_mg1', 'quakec_mg3', 'quakec_ctf']
NO_AUTOPROTO = {'quakec_hipnotic', 'quakec_rogue', 'quakec_ctf'}


def find_fteqcc(given=None):
    if given:
        return given
    local = sorted(glob.glob(os.path.join(HERE, 'fteqcc', '**', 'fteqcc64*'), recursive=True))
    local = [p for p in local if p.lower().endswith(('fteqcc64.exe', 'fteqcc64'))]
    return local[0] if local else (shutil.which('fteqcc64') or shutil.which('fteqcc'))


def output_name(progs_src):
    """progs.src names its output first (after comments), or with #output."""
    text = open(progs_src, encoding='latin-1').read()
    text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
    m = re.search(r'^\s*#output\s+"([^"]+)"', text, re.M)
    if m:
        return m.group(1)
    for line in text.splitlines():
        line = line.split('//')[0].strip()
        if line and not line.startswith('#'):
            return line.split()[0].strip('"')
    raise ValueError(f'{progs_src}: no output name')


def copy_codebase(cb, dest):
    """Copy one codebase's source into dest (a new folder): from its folder in
    ../src if there is one, otherwise from quakec_source.zip."""
    if os.path.isdir(os.path.join(SRC, cb)):
        shutil.copytree(os.path.join(SRC, cb), dest)
        return
    if not os.path.exists(SOURCE_ZIP):
        raise SystemExit(f'no source for {cb}: neither src/{cb} nor src/quakec_source.zip exists')
    with zipfile.ZipFile(SOURCE_ZIP) as z:
        names = [n for n in z.namelist() if n.startswith(cb + '/') and not n.endswith('/')]
        if not names:
            raise SystemExit(f'src/quakec_source.zip has no {cb}/ folder')
        for n in names:
            p = os.path.join(dest, *n[len(cb) + 1:].split('/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(z.read(n))


def compile_all(outdir, fteqcc):
    for cb in CODEBASES:
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, 'src', cb)
            copy_codebase(cb, work)
            args = [fteqcc] + ([] if cb in NO_AUTOPROTO else ['-Fautoproto']) + ['-srcfile', 'progs.src']
            out = os.path.normpath(os.path.join(work, output_name(os.path.join(work, 'progs.src'))))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            r = subprocess.run(args, cwd=work, capture_output=True, text=True, errors='replace')
            errors = [l for l in r.stdout.splitlines() + r.stderr.splitlines() if re.search(r'\berror\b', l, re.I)]
            if r.returncode or errors or not os.path.exists(out):
                print(r.stdout[-3000:], r.stderr[-2000:])
                raise SystemExit(f'{cb}: compile failed')
            dest = os.path.join(outdir, cb)
            os.makedirs(dest, exist_ok=True)
            shutil.copyfile(out, os.path.join(dest, 'progs.dat'))
            print(f'{cb:16} ok  {os.path.getsize(out):8} bytes')


if __name__ == '__main__':
    a = sys.argv[1:]
    fq = None
    if '--fteqcc' in a:
        i = a.index('--fteqcc')
        fq = a[i + 1]
        del a[i:i + 2]
    fq = find_fteqcc(fq)
    if not fq:
        raise SystemExit('FTEQCC not found: download it from https://www.fteqcc.org and pass --fteqcc PATH')
    compile_all(a[0] if a else os.path.join(HERE, '..', 'build', 'progs'), fq)
