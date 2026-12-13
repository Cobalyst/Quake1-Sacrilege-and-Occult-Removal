"""Make the release in ../release:

  github/                     the source as published: these are the files of
                              the GitHub repository
  <SLUG>-<ver>-source.zip     the same files in a zip
  <SLUG>-<ver>-windows.zip    "<NAME>.exe" (PyInstaller, one folder) + README,
                              LICENSE, the licenses of the libraries it
                              includes, and the source

usage: py -3.12 make_release.py [--log PATCH_LOG] [--no-exe]

--log reuses the patch_log.txt of a build of the tested game version (from
`mod_installer.py install --build-only DIR`); otherwise a build is run.
Nothing is uploaded anywhere.  The packages never contain game files, and
nothing that identifies the person making the release: every file (and every
file packed inside the program) is checked for game-data types and for their
user name, computer name, folder names and Windows and git account names,
plus anything listed in the PRIVATE_STRINGS environment variable (separated
by ;).
"""
import difflib, json, os, re, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.normpath(os.path.join(HERE, '..'))
REL = os.path.join(PROJECT, 'release')
DOCS = os.path.join(PROJECT, 'release_docs')
SRC = os.path.join(PROJECT, 'src')
UPSTREAM = os.path.join(PROJECT, 'qc-upstream')       # id's QuakeC release, for the diff
PROGS = next(d for d in (os.path.join(HERE, 'progs'), os.path.join(PROJECT, 'build', 'progs')) if os.path.isdir(d))
LICENSE = next(p for p in (os.path.join(PROJECT, 'LICENSE'), os.path.join(UPSTREAM, 'COPYING.txt'))
               if os.path.exists(p))
sys.path.insert(0, HERE)
from mod_installer import NAME, VERSION
SLUG = 'Quake1-Sacrilege-and-Occult-Removal'      # file names of the zips

APP_FILES = ['mod_installer.py', 'build.py', 'art.py', 'games.py', 'pak.py', 'quakefmt.py',
             'rune_model.py', 'seal_model.py', 'zombie_model.py', 'patch_q64.py', 'progsinfo.py',
             'targets.json']
TOOL_FILES = ['compile_progs.py', 'apply_qc.py', 'achievement_switch.py', 'make_release.py']
CODEBASES = ['quakec', 'quakec_hipnotic', 'quakec_rogue', 'quakec_mg1', 'quakec_mg3', 'quakec_ctf']
GAME_DATA = ('.pak', '.pk3', '.kpf', '.bsp', '.lit', '.wad', '.mdl', '.spr', '.lmp', '.dem', '.wav', '.ogg',
             '.mp3', '.png', '.jpg', '.jpeg', '.tga', '.pcx', '.md5mesh', '.md5anim', '.bik', '.lno')
LIBRARIES = [('numpy', 'NumPy'), ('opencv-python-headless', 'OpenCV'), ('pillow', 'Pillow')]
ZIP_DATE = (2021, 8, 19, 0, 0, 0)       # fixed, so the same source always zips to the same bytes
GITIGNORE = f'__pycache__/\n*.pyc\nbuild/\nrelease/\ntools/fteqcc/\n{NAME} log.txt\n'
GENERIC = {'user', 'users', 'admin', 'administrator', 'owner', 'guest', 'windows', 'windows user', 'microsoft',
           'desktop', 'documents', 'downloads', 'github', 'repos', 'source', 'projects', 'code', 'release',
           'tools', 'quake'}


def personal_strings():
    """Things that would identify the person making the release: their user
    name (also in its 8.3 short form), computer name, the folders this project
    sits in, the names and e-mail addresses of their Windows and git accounts,
    and whatever PRIVATE_STRINGS lists."""
    home = os.path.expanduser('~')
    out = {os.path.basename(home), os.environ.get('USERNAME', ''), os.environ.get('COMPUTERNAME', ''),
           os.path.basename(PROJECT), os.path.basename(os.path.dirname(PROJECT))}
    out.update(os.environ.get('PRIVATE_STRINGS', '').split(';'))
    for key in ('user.name', 'user.email'):
        try:
            out.add(subprocess.run(['git', 'config', '--global', key], capture_output=True, text=True,
                                   timeout=30).stdout)
        except (OSError, subprocess.SubprocessError):
            pass
    if os.name == 'nt':
        import ctypes, winreg
        buf = ctypes.create_unicode_buffer(520)
        if ctypes.windll.kernel32.GetShortPathNameW(home, buf, 520):
            out.add(os.path.basename(buf.value))
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion') as k:
                for v in ('RegisteredOwner', 'RegisteredOrganization'):
                    try:
                        out.add(str(winreg.QueryValueEx(k, v)[0]))
                    except OSError:
                        pass
        except OSError:
            pass
        try:            # Microsoft accounts signed in on this PC, listed by e-mail address
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\IdentityCRL\UserExtendedProperties') as k:
                i = 0
                while True:
                    try:
                        out.add(winreg.EnumKey(k, i))
                    except OSError:
                        break
                    i += 1
        except OSError:
            pass
    out = {s.strip() for s in out if s and s.strip()}
    for s in list(out):
        if ' ' in s:
            out.update(s.replace(' ', c) for c in ('', '_', '-', '.'))
        if '@' in s:
            out.add(s.split('@')[0])
    keep = []
    for s in out:
        flat = re.sub(r'[\s_.-]', '', s.lower())
        if len(s) >= 4 and s.lower() not in GENERIC and flat != re.sub(r'[\s_.-]', '', NAME.lower()):
            keep.append(s)
    return sorted(keep)



def copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)


def doc(name, dst):
    text = open(os.path.join(DOCS, name), encoding='utf-8').read().replace('{VERSION}', VERSION)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write(text)


def check_progs():
    """The shipped progs must be what the shipped source compiles to."""
    import compile_progs
    fq = compile_progs.find_fteqcc()
    if not fq:
        print('note: FTEQCC not found, shipped progs not re-checked against the source')
        return
    with tempfile.TemporaryDirectory() as tmp:
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            compile_progs.compile_all(tmp, fq)
        for cb in CODEBASES:
            a = open(os.path.join(PROGS, cb, 'progs.dat'), 'rb').read()
            b = open(os.path.join(tmp, cb, 'progs.dat'), 'rb').read()
            date = re.compile(rb'Compiled \[\d{4}/\d\d/\d\d\]')
            if date.sub(b'', a) != date.sub(b'', b):
                raise SystemExit(f'{cb}: shipped progs.dat does not match a fresh compile of the source')
    print('progs: all six match a fresh compile of the source')


def expected(log_path):
    if log_path:
        lines = open(log_path, encoding='utf-8').read().splitlines()
    else:
        import build
        with tempfile.TemporaryDirectory() as tmp:
            lines = build.build(tmp)['log']
    exp = {}
    for line in filter(None, lines):
        exp.setdefault(line.split(':', 1)[0], []).append(line)
    return {g: sorted(v) for g, v in exp.items()}


def source_files(tree):
    """(name in the zip, path) of every QuakeC source file under tree."""
    out = []
    for root, _, files in os.walk(tree):
        for f in files:
            if not f.lower().endswith(('.dat', '.lno')):
                p = os.path.join(root, f)
                out.append((os.path.relpath(p, tree).replace(os.sep, '/'), p))
    return sorted(out)


def quakec_diff(tree):
    out = []
    for rel, p in source_files(tree):
        q = os.path.join(UPSTREAM, rel)
        new = open(p, encoding='latin-1').read().splitlines()
        old = open(q, encoding='latin-1').read().splitlines() if os.path.exists(q) else []
        if new != old:
            out += difflib.unified_diff(old, new, f'a/{rel}' if old else '/dev/null', f'b/{rel}', lineterm='')
    return '\n'.join(out) + '\n'


def stage_source(dst, exp):
    """The source as published. The GitHub folder, the source zip and the
    Windows zip's "source" folder all hold exactly this."""
    import compile_progs
    for f in APP_FILES + TOOL_FILES:
        copy(os.path.join(HERE, f), os.path.join(dst, 'tools', f))
    with open(os.path.join(dst, 'tools', 'expected.json'), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(exp, fh, indent=0, ensure_ascii=False)
    for cb in CODEBASES:
        copy(os.path.join(PROGS, cb, 'progs.dat'), os.path.join(dst, 'tools', 'progs', cb, 'progs.dat'))
    copy(os.path.join(SRC, 'invuln.qc'), os.path.join(dst, 'src', 'invuln.qc'))
    with tempfile.TemporaryDirectory() as tmp:
        for cb in CODEBASES:
            compile_progs.copy_codebase(cb, os.path.join(tmp, cb))
        with zipfile.ZipFile(os.path.join(dst, 'src', 'quakec_source.zip'), 'w', zipfile.ZIP_DEFLATED,
                             compresslevel=9) as z:
            for arc, p in source_files(tmp):
                zi = zipfile.ZipInfo(arc, ZIP_DATE)
                zi.compress_type, zi.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
                z.writestr(zi, open(p, 'rb').read())
        diff = os.path.join(dst, 'src', 'quakec_changes.diff')
        if os.path.isdir(UPSTREAM):
            with open(diff, 'w', encoding='latin-1', newline='\n') as fh:
                fh.write(quakec_diff(tmp))
        else:
            copy(os.path.join(SRC, 'quakec_changes.diff'), diff)
    copy(os.path.join(PROJECT, 'README.md'), os.path.join(dst, 'README.md'))
    copy(LICENSE, os.path.join(dst, 'LICENSE'))
    with open(os.path.join(dst, '.gitignore'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(GITIGNORE)
    copy(os.path.join(DOCS, 'README.txt'), os.path.join(dst, 'release_docs', 'README.txt'))


def stage_app(app, exp):
    """What PyInstaller packs into the program."""
    for f in APP_FILES:
        copy(os.path.join(HERE, f), os.path.join(app, f))
    with open(os.path.join(app, 'expected.json'), 'w', encoding='utf-8') as fh:
        json.dump(exp, fh, indent=0, ensure_ascii=False)
    for cb in CODEBASES:
        copy(os.path.join(PROGS, cb, 'progs.dat'), os.path.join(app, 'progs', cb, 'progs.dat'))


def third_party_licenses(dest):
    """The licenses of what PyInstaller puts in the program: Python itself and
    the libraries the mod uses (their own license files, as installed)."""
    import importlib.metadata as md
    lines = [f'{NAME}.exe includes the following, each under its own license:', '']
    copy(os.path.join(sys.base_prefix, 'LICENSE.txt'), os.path.join(dest, 'Python', 'LICENSE.txt'))
    lines.append(f'  Python {sys.version.split()[0]:10}  Python\\LICENSE.txt (also covers the libraries'
                 ' Python for Windows comes with)')
    for dist, label in LIBRARIES:
        d = md.distribution(dist)
        found = []
        for f in d.files or []:
            parts = str(f).replace('\\', '/').split('/')
            if parts[0].endswith('.dist-info') and re.search(r'licen[cs]e|copying|notice', '/'.join(parts[1:]), re.I):
                copy(str(f.locate()), os.path.join(dest, label, *parts[1:]))
                found.append('\\'.join(parts[1:]))
        if not found:
            raise SystemExit(f'no license file found for {dist}')
        lines.append(f'  {label + " " + d.version:17}  {label}\\ ({", ".join(sorted(found)[:2])}'
                     f'{", ..." if len(found) > 2 else ""})')
    lines += ['', 'The program is packaged with PyInstaller; its bootloader license lets programs',
              'built with it be shared under any terms.']
    with open(os.path.join(dest, 'README.txt'), 'w', encoding='utf-8', newline='\r\n') as fh:
        fh.write('\n'.join(lines) + '\n')


def blobs(path):
    """A file's bytes, then the unpacked bytes of everything packed inside it
    (zip members, including zips inside zips; a PyInstaller program's embedded
    files and, inside its compressed module archive, every module), which a
    plain search can't see."""
    data = open(path, 'rb').read()
    yield path, data
    yield from _inside(path, data)


def _inside(where, data):
    import io
    if data[:4] == b'PK\x03\x04':
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            return
        for n in z.namelist():
            member = z.read(n)
            yield f'{where} > {n}', member
            yield from _inside(f'{where} > {n}', member)
    elif where.lower().endswith('.exe') and os.path.exists(where):
        from PyInstaller.archive.readers import CArchiveReader
        try:
            pkg = CArchiveReader(where)
        except Exception:
            return                                  # not a PyInstaller program
        for name, entry in pkg.toc.items():
            if entry[-1] == 'z':                    # the module archive (PYZ)
                pyz = pkg.open_embedded_archive(name)
                for mod in pyz.toc:
                    mdata = pyz.extract(mod, raw=True)
                    if mdata:
                        yield f'{where} > {name} > {mod}', mdata
            else:
                yield f'{where} > {name}', pkg.extract(name)


def scan(paths, binary=False):
    """Refuse game data and anything personal. paths: folders and/or files.
    Returns how many files (and packed files) were searched."""
    bad, count = [], 0
    encs = ('utf-8', 'utf-16-le') if binary else ('utf-8',)
    needles = {s: {v.encode(e) for v in (s, s.lower(), s.upper()) for e in encs} for s in personal_strings()}
    files = []
    for path in paths:
        if os.path.isdir(path):
            files += [os.path.join(r, f) for r, _, fs in os.walk(path) for f in fs]
        else:
            files.append(path)
    for p in files:
        for where, data in (blobs(p) if binary else [(p, open(p, 'rb').read())]):
            count += 1
            if where.lower().endswith(GAME_DATA):
                bad.append(f'game-data type: {where}')
            for s, ns in needles.items():
                if any(n in data for n in ns):
                    bad.append(f'"{s}" in {where}')
    if bad:
        raise SystemExit('release check failed:\n  ' + '\n  '.join(sorted(set(bad))[:40]))
    return count


def zip_tree(path, items, top):
    """items: [(source path, name inside the top folder)]"""
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for src, arc in items:
            if os.path.isdir(src):
                for root, _, files in os.walk(src):
                    for f in sorted(files):
                        p = os.path.join(root, f)
                        z.write(p, f'{top}/{arc}/{os.path.relpath(p, src)}'.replace(os.sep, '/'))
            else:
                z.write(src, f'{top}/{arc}')
    print(f'{os.path.basename(path)}: {os.path.getsize(path) / 1e6:.1f} MB')


def pyinstaller(app, out):
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        return None
    work = os.path.join(REL, 'work')
    sep = os.pathsep
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--console',
           '--name', NAME, '--distpath', out, '--workpath', work, '--specpath', work,
           '--paths', app,
           '--add-data', f'{os.path.join(app, "targets.json")}{sep}.',
           '--add-data', f'{os.path.join(app, "expected.json")}{sep}.',
           '--add-data', f'{os.path.join(app, "progs")}{sep}progs',
           '--hidden-import', 'build', '--hidden-import', 'cv2', '--hidden-import', 'numpy']
    for m in ('scipy', 'tkinter', 'matplotlib', 'pillow_heif', 'IPython', 'pytest', 'pandas', 'PIL._avif'):
        cmd += ['--exclude-module', m]
    subprocess.run(cmd + [os.path.join(app, 'mod_installer.py')], check=True)
    shutil.rmtree(work, ignore_errors=True)
    dist = os.path.join(out, NAME)
    # OpenCV's video plug-in (~30 MB) is only loaded for video files: not needed
    for root, _, files in os.walk(dist):
        for f in files:
            if f.lower().startswith('opencv_videoio_ffmpeg') and f.lower().endswith('.dll'):
                os.remove(os.path.join(root, f))
    return dist


def main(argv):
    log = argv[argv.index('--log') + 1] if '--log' in argv else None
    check_progs()
    exp = expected(log)
    print('expected.json:', {g: len(v) for g, v in exp.items()})
    # release/ holds only what this script makes: start empty, so nothing left
    # from an earlier run (or an earlier name of the mod) gets uploaded by mistake
    shutil.rmtree(REL, ignore_errors=True)
    os.makedirs(REL)
    stage = os.path.join(REL, 'stage')
    shutil.rmtree(stage, ignore_errors=True)
    app, srcdir = os.path.join(stage, 'app'), os.path.join(stage, 'source')
    stage_app(app, exp)
    stage_source(srcdir, exp)
    doc('README.txt', os.path.join(stage, 'README.txt'))
    copy(LICENSE, os.path.join(stage, 'LICENSE.txt'))
    scan([stage])
    print('staged files checked: no game data, nothing personal')

    github = os.path.join(REL, 'github')
    shutil.rmtree(github, ignore_errors=True)
    shutil.copytree(srcdir, github)
    n = sum(len(fs) for _, _, fs in os.walk(github))
    if n > 100:
        print(f'note: release/github has {n} files; GitHub takes at most 100 per upload in the browser')
    base = f'{SLUG}-{VERSION}'
    src_zip = os.path.join(REL, f'{base}-source.zip')
    zip_tree(src_zip, [(os.path.join(srcdir, n), n) for n in sorted(os.listdir(srcdir))],
             f'{NAME} {VERSION} source')
    scan([github, src_zip], binary=True)
    print(f'release/github ({n} files) and the source zip checked')
    if '--no-exe' in argv:
        return
    dist = pyinstaller(app, os.path.join(REL, 'dist'))
    if not dist:
        print('PyInstaller is not installed: no Windows .exe this time (py -3.12 -m pip install pyinstaller)')
        return
    for f in ('README.txt', 'LICENSE.txt'):
        shutil.copyfile(os.path.join(stage, f), os.path.join(dist, f))
    shutil.copytree(srcdir, os.path.join(dist, 'source'), dirs_exist_ok=True)
    third_party_licenses(os.path.join(dist, 'third_party_licenses'))
    win_zip = os.path.join(REL, f'{base}-windows.zip')
    zip_tree(win_zip, [(os.path.join(dist, n), n) for n in sorted(os.listdir(dist))], NAME)
    n = scan([dist, win_zip], binary=True)
    print(f'Windows build checked ({n} files and packed files): no game data, nothing personal')


if __name__ == '__main__':
    main(sys.argv[1:])
