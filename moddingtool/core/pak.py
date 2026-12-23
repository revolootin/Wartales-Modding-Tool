"""The game's .pak files (Heaps hxd.fmt.pak): list, read and write. Format notes: ../chareditor/core/pakfile.py.

The game loads res.pak, then res1.pak, res2.pak... until a number is missing; a file in a later one replaces the whole
file with the same path. Mods come from strangers: every path is checked before it is used as a file name."""
import os
import re
import struct
import zlib

CHUNK = 1 << 22
RESERVED = re.compile(r'(con|prn|aux|nul|com\d|lpt\d)(\..*)?', re.I)


class PakError(Exception):
    """A .pak that cannot be read."""


def safe(name):
    """Whether a path inside a pak can be written below a folder (no '..', drive, absolute path or odd Windows name)."""
    parts = name.split('/')
    try:
        if any(len(p.encode()) > 255 for p in parts):        # the length of a name is one byte in the file
            return False
    except UnicodeEncodeError:
        return False
    return all(p and p not in ('.', '..') and not re.search(r'[\x00-\x1f<>:"\\|?*]', p) and p[-1] not in ' .'
               and not RESERVED.fullmatch(p) for p in parts)


class Pak:
    """files: {path with '/': (offset in the file, size, Adler-32 written by whoever made it)}"""

    def __init__(self, path):
        self.path, self.files = path, {}
        self.size = os.path.getsize(path)
        with open(path, 'rb') as f:
            b = f.read(12)
            if len(b) < 12 or b[:4] != b'PAK\0':
                raise PakError('not a pak')
            self.head, self.data = struct.unpack_from('<ii', b, 4)
            if not 16 <= self.head <= self.size:
                raise PakError('header')
            b += f.read(self.head - 12)
        if b[-4:] != b'DATA':
            raise PakError('header')
        try:
            self._entry(b, 12, '', 0)
        except (struct.error, IndexError, UnicodeDecodeError, OverflowError, ValueError) as e:
            raise PakError(str(e)) from e
        if sum(v[1] for v in self.files.values()) > self.size:   # many names for the same bytes: a small file that fills the memory
            raise PakError('overlap')

    def _entry(self, b, p, folder, depth):
        if depth > 60:
            raise PakError('too deep')
        n = b[p]
        name = b[p + 1:p + 1 + n].decode('utf-8')
        p += 1 + n
        flags = b[p]
        p += 1
        full = folder + '/' + name if folder else name
        if flags & 1:
            count, = struct.unpack_from('<i', b, p)
            p += 4
            for _ in range(count):
                p = self._entry(b, p, full, depth + 1)
            return p
        pos, = struct.unpack_from('<d' if flags & 2 else '<i', b, p)
        p += 8 if flags & 2 else 4
        size, crc = struct.unpack_from('<iI', b, p)
        off = self.head + int(pos)
        if not safe(full) or size < 0 or pos < 0 or off + size > self.size:
            raise PakError(full[:80])
        self.files[full] = (off, size, crc)
        return p + 8

    def read(self, name):
        off, size, _ = self.files[name]
        with open(self.path, 'rb') as f:
            f.seek(off)
            b = f.read(size)
        if len(b) != size:
            raise PakError(name)
        return b

    def sums_ok(self, step=None):
        """Whether every checksum and the total size are right, as in the game's own file. A res.pak that a tool wrote
        into (QuickBMS) keeps the old sums."""
        if sum(v[1] for v in self.files.values()) != self.data or self.head + self.data != self.size:
            return False
        done = 0
        with open(self.path, 'rb') as f:
            for off, size, crc in sorted(self.files.values()):
                f.seek(off)
                a, left = 1, size
                while left:
                    b = f.read(min(CHUNK, left))
                    if not b:
                        return False
                    a = zlib.adler32(b, a)
                    left -= len(b)
                if a != crc:
                    return False
                done += size
                if step:
                    step(done / max(1, self.data))
        return True


def same(a, na, b, nb):
    """Whether two files in two paks hold the same bytes (read, never trusting the checksums)."""
    (oa, size, _), (ob, sb, _) = a.files[na], b.files[nb]
    if size != sb:
        return False
    with open(a.path, 'rb') as f, open(b.path, 'rb') as g:
        f.seek(oa)
        g.seek(ob)
        while size:
            x, y = f.read(min(CHUNK, size)), g.read(min(CHUNK, size))
            if x != y or not x:
                return False
            size -= len(x)
    return True


def write(path, files):
    """files: {path with '/': bytes, or (Pak, name)}. Big ones are copied piece by piece."""
    tree = {}
    for rel, src in files.items():
        if not safe(rel):
            raise PakError(rel)
        node = tree
        *dirs, name = rel.split('/')
        for d in dirs:
            node = node.setdefault(d, {})
        node[name] = src
    order, pos = [], 0

    def size_sum(src):
        if isinstance(src, bytes):
            return len(src), zlib.adler32(src)
        a = 1
        for b in _pieces(src):
            a = zlib.adler32(b, a)
        return src[0].files[src[1]][1], a

    def entry(name, node):
        nonlocal pos
        n = name.encode('utf-8')
        h = bytes([len(n)]) + n
        if isinstance(node, dict):
            h += b'\1' + struct.pack('<i', len(node))
            return h + b''.join(entry(k, node[k]) for k in sorted(node))
        size, crc = size_sum(node)
        h += b'\0' + struct.pack('<iiI', pos, size, crc)
        order.append(node)
        pos += size
        return h
    head = entry('', tree)
    if pos >= 2 ** 31:
        raise PakError('more than 2 GB')
    with open(path, 'wb') as f:
        f.write(b'PAK\0' + struct.pack('<ii', 16 + len(head), pos) + head + b'DATA')
        for src in order:
            for b in ([src] if isinstance(src, bytes) else _pieces(src)):
                f.write(b)
        f.flush()
        os.fsync(f.fileno())


def _pieces(src):
    p, name = src
    off, size, _ = p.files[name]
    with open(p.path, 'rb') as f:
        f.seek(off)
        while size:
            b = f.read(min(CHUNK, size))
            if not b:
                raise PakError(name)
            yield b
            size -= len(b)
