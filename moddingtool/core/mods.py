"""A mod being made, and the game folder.

Everything the tool keeps is in <Documents>/Wartales Modding Tool:
  Mods/<name>/mod.json     the changes, the texts, the new rows and the list of changed files
  Mods/<name>/files/<sha>  the changed files themselves
  Unpacked/                files taken out to be edited with other programs
  Backups/                 every res1.pak this tool took out or replaced of the game folder
  Removed/                 the mods that the player deleted
The game's own files are only read. In the game folder it writes res1.pak and nothing else: mods change the
same files, so a second one beside it would only undo the first (the user's rule, 2026-12-23).
"""
import concurrent.futures
import ctypes
import datetime
import hashlib
import json
import os
import re
import time
import uuid

import gear
import pak
import quick

FORMAT = 2                                                   # 1: only changed numbers
SHA = re.compile(r'[0-9a-f]{64}')


def documents():
    try:
        p = ctypes.c_wchar_p()
        g = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID('FDD39AD0-238F-46AF-ADB4-6C85480369C7').bytes_le)
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0 and p.value:
            r = p.value
            ctypes.windll.ole32.CoTaskMemFree(p)
            return r
    except (AttributeError, OSError):
        pass
    return os.path.join(os.path.expanduser('~'), 'Documents')


def put(path, data):
    """Writes a whole file or leaves the old one: a new file first, then swapped in."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.new'
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for i in range(8):                                   # an antivirus or OneDrive may hold the old one for a moment
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if i == 7:
                    raise
                time.sleep(.05 * (i + 1))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def clean_name(s):
    s = re.sub(r'[\x00-\x1f<>:"/\\|?*]', ' ', str(s))
    s = re.sub(r'\s+', ' ', s).strip(' .')[:60].strip(' .')
    return '' if pak.RESERVED.fullmatch(s) else s


def stamp():
    return datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')


def _path(p):
    return isinstance(p, list) and 0 < len(p) < 20 and all(type(x) in (str, int) for x in p)


def _strings(d, *names):
    return isinstance(d, dict) and all(isinstance(d.get(n), str) for n in names)


class Mod:
    """edits: [{s, k, p, o, v}] table, row, path, the original value, the new one. Without o the value was not there; without v it
           is taken out. No edit is inside another one.
    texts: [{s, k, f, l, v}] table, row, place of the text (langs.py), language, the text as the game's file has it.
    new:   [{s, k, src, row}] a row of your own, made as a copy of src; by: the quick setting that made it, if one did.
    maps:  what it does to the map (maps.py).   notice: {language: what the title screen says}, as the game's file has it.
    files: {path in the game: sha}.   easy: {quick setting: its value}, what the changes that it wrote stand for (quick.py)."""

    def __init__(self, home, name):
        self.name, self.dir = name, os.path.join(home, 'Mods', name)
        self.edits, self.texts, self.new, self.files, self.easy, self.maps, self.notice, self.game = [], [], [], {}, {}, [], {}, None

    @classmethod
    def load(cls, home, name):
        if clean_name(name) != name:
            raise ValueError(name)
        m = cls(home, name)
        with open(os.path.join(m.dir, 'mod.json'), encoding='utf-8') as f:
            d = json.load(f)
        # the file may come from someone else: nothing in it is trusted. What fits the game's tables is checked by api._replay
        E, X, W, Q, M, Z = d['edits'], d.get('texts', []), d.get('new', []), d.get('easy', {}), d.get('maps', []), d.get('notice', {})
        ok = (d['format'] in (1, FORMAT) and all(isinstance(x, list) for x in (E, X, W, M)) and all(isinstance(x, dict) for x in (d['files'], Q, Z))
              and all(_strings(e, 's', 'k') and _path(e.get('p')) and ('o' in e or 'v' in e) for e in E)
              and all(_strings(e, 's', 'k', 'f', 'l', 'v') for e in X)
              and all(_strings(e, 's', 'k', 'src') and isinstance(e.get('row'), dict) and isinstance(e.get('by', ''), str) for e in W)
              and all(isinstance(c, dict) for c in M) and all(isinstance(v, str) for v in Z.values())
              and all(pak.safe(p) and isinstance(h, str) and SHA.fullmatch(h) for p, h in d['files'].items()))
        if not ok:
            raise ValueError('mod.json')
        m.edits = [{x: e[x] for x in 'skpov' if x in e} for e in E]
        m.texts = [{x: e[x] for x in 'skflv'} for e in X]
        m.new = [dict({x: e[x] for x in ('s', 'k', 'src', 'row')}, **({'by': gear.MADE} if e.get('by') and e['s'] == 'craft' else {})) for e in W]
        m.easy = {i: v for i, v in Q.items() if quick.fits(i, v)}
        m.maps, m.notice = M, dict(Z)                       # what does not fit is taken out by api._replay
        m.files, m.game = dict(d['files']), d.get('game')
        return m

    def save(self):
        put(os.path.join(self.dir, 'mod.json'), json.dumps(dict(format=FORMAT, game=self.game, edits=self.edits, texts=self.texts,
                                                                new=self.new, files=self.files, easy=self.easy,
                                                                maps=self.maps, notice=self.notice), ensure_ascii=False, indent=1).encode())

    def state(self):
        return json.dumps([self.edits, self.texts, self.new, self.files, self.easy, self.maps, self.notice])

    def back_to(self, state):
        self.edits, self.texts, self.new, self.files, self.easy, self.maps, self.notice = (json.loads(state) + [[], {}])[:7]

    def empty(self):
        return not (self.edits or self.texts or self.new or self.files or self.maps or self.notice)

    def add(self, path, data):
        if not pak.safe(path):
            raise ValueError(path)
        h = hashlib.sha256(data).hexdigest()
        p = os.path.join(self.dir, 'files', h)
        if not os.path.exists(p):
            put(p, data)
        self.files[path] = h

    def add_all(self, files):
        """Many files: each one is made safe on the disk, which takes a moment, so they are written side by side."""
        first = {}
        for p, b in files.items():                           # the same content twice is one file
            first.setdefault(b, p)
        with concurrent.futures.ThreadPoolExecutor(8) as x:
            list(x.map(lambda f: self.add(f[1], f[0]), first.items()))
        for p, b in files.items():
            self.add(p, b)

    def rename(self, name):
        self.name, self.dir = name, os.path.join(os.path.dirname(self.dir), name)

    def read(self, path):
        with open(os.path.join(self.dir, 'files', self.files[path]), 'rb') as f:
            b = f.read()
        if hashlib.sha256(b).hexdigest() != self.files[path]:
            raise ValueError(path)
        return b

    def sweep(self):
        """Removes stored files no longer in the mod. Only at opening, when nothing can be undone any more."""
        d = os.path.join(self.dir, 'files')
        for n in os.listdir(d) if os.path.isdir(d) else ():
            if SHA.fullmatch(n) and n not in self.files.values():
                try:
                    os.remove(os.path.join(d, n))
                except OSError:
                    pass


def names(home):
    d, out = os.path.join(home, 'Mods'), []
    for n in os.listdir(d) if os.path.isdir(d) else ():
        p = os.path.join(d, n, 'mod.json')
        if os.path.isfile(p):
            out.append((os.path.getmtime(p), n))
    return [n for _, n in sorted(out, reverse=True)]


def free_name(home, name):
    have = {n.lower() for n in os.listdir(os.path.join(home, 'Mods'))} if os.path.isdir(os.path.join(home, 'Mods')) else set()
    name = clean_name(name) or 'Mod'
    n, i = name, 2
    while n.lower() in have:
        n, i = '%s %d' % (name, i), i + 1
    return n


def move(home, name, to):
    os.rename(os.path.join(home, 'Mods', name), os.path.join(home, 'Mods', to))


def remove(home, name):
    """The whole folder of a mod goes to Removed. Returns its name there."""
    d, at = os.path.join(home, 'Removed'), '%s %s' % (name, stamp())
    os.makedirs(d, exist_ok=True)
    os.rename(os.path.join(home, 'Mods', name), os.path.join(d, at))
    return at


def give_back(home, at):
    """A mod back from Removed. Returns its name now."""
    if at != os.path.basename(at) or not re.fullmatch(r'.+ \d{4}-\d\d-\d\d_\d\d-\d\d-\d\d', at):
        raise ValueError(at)
    to = free_name(home, at[:-20])
    os.rename(os.path.join(home, 'Removed', at), os.path.join(home, 'Mods', to))
    return to


# ---- the game folder
def res_path(game):
    return os.path.join(game, 'res1.pak')


def others(game):
    """[(number, path)] of res2.pak and up. They are not this tool's: the Character Editor keeps its icons in one."""
    return sorted((int(m[1]), os.path.join(game, n)) for n in os.listdir(game) if (m := re.fullmatch(r'res(\d+)\.pak', n, re.I)) and int(m[1]) > 1)


def aside(home, path, move):
    """Keeps a copy of a res1.pak in Backups; returns its name there."""
    d = os.path.join(home, 'Backups')
    os.makedirs(d, exist_ok=True)
    base = '%s_%s' % (stamp(), os.path.basename(path))
    name, i = base, 2
    while os.path.exists(os.path.join(d, name)):
        name, i = '%s_%d_%s' % (stamp(), i, os.path.basename(path)), i + 1
    to = os.path.join(d, name)
    tmp = to + '.new'
    try:
        with open(path, 'rb') as f, open(tmp, 'wb') as g:
            for b in iter(lambda: f.read(pak.CHUNK), b''):
                g.write(b)
            g.flush()
            os.fsync(g.fileno())
        if os.path.getsize(tmp) != os.path.getsize(path):
            raise OSError('copy')
        os.replace(tmp, to)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    if move:
        try:
            os.remove(path)
        except OSError:                                      # it stays there: then there is nothing to put back either
            os.remove(to)
            raise
    return name


_BACK = re.compile(r'(\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d)_(?:\d+_)?(res\d+\.pak)')


def backups(home):
    d = os.path.join(home, 'Backups')
    return sorted(({'name': n, 'was': m[2], 'time': m[1], 'size': os.path.getsize(os.path.join(d, n))}
                   for n in (os.listdir(d) if os.path.isdir(d) else ()) if (m := _BACK.fullmatch(n))),
                  key=lambda r: r['name'], reverse=True)
