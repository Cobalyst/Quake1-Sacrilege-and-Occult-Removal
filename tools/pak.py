"""Minimal reader/writer for Quake PAK archives."""
import struct

class Pak:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            magic, diroff, dirlen = struct.unpack('<4sii', f.read(12))
            if magic != b'PACK':
                raise ValueError(f'{path}: not a PAK file')
            f.seek(diroff)
            d = f.read(dirlen)
        self.entries = []
        for i in range(dirlen // 64):
            name, off, size = struct.unpack_from('<56sii', d, i * 64)
            self.entries.append((name.split(b'\0')[0].decode('latin-1'), off, size))

    def names(self):
        return [e[0] for e in self.entries]

    def read(self, name):
        for n, off, size in self.entries:
            if n.lower() == name.lower():
                with open(self.path, 'rb') as f:
                    f.seek(off)
                    return f.read(size)
        raise KeyError(name)

    def iter_files(self):
        with open(self.path, 'rb') as f:
            for n, off, size in self.entries:
                f.seek(off)
                yield n, f.read(size)


def write_pak(path, files):
    """files: list of (name, bytes)."""
    with open(path, 'wb') as f:
        f.write(b'\0' * 12)
        dir_entries = []
        for name, data in files:
            enc = name.encode('latin-1')
            if len(enc) > 55:
                raise ValueError(f'name too long for PAK: {name}')
            dir_entries.append((enc, f.tell(), len(data)))
            f.write(data)
        diroff = f.tell()
        for enc, off, size in dir_entries:
            f.write(struct.pack('<56sii', enc, off, size))
        f.seek(0)
        f.write(struct.pack('<4sii', b'PACK', diroff, len(dir_entries) * 64))
