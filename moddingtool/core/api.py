"""What the interface can ask for. The game's own files are only read; every change goes into a res1.pak (mods.py)."""
import base64
import errno
import functools
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import threading
import unicodedata
import zlib
import xml.etree.ElementTree as ET

import cdb
from cdb import GONE, value
import editor
import effects
import gear
import i18n
import langs
import maps
import mods
import notice
import pak
import quick
import starts
import ties
import vary
from i18n import N, tr
from view import CATS, GENERAL, RARITY, View, spaced

TEXT = ('.cdb', '.xml', '.json', '.hx', '.txt', '.prefab', '.fx', '.shgraph', '.props', '.l3d', '.csv', '.js', '.html', '.css')
SHOWN = 200                  # changes listed at the bottom of the window
COPIES = ('item', 'skill', 'status', 'counter', 'craft', 'loot', 'unitClass', 'groupType')      # what can be duplicated
MINE = COPIES + ('trait', 'unitPattern')                     # what a mod can add; a trait only from effects, the fighters of a faction with it
MOD_PAK = re.compile(r'res\d+\.pak', re.I)
MANY = 3000                  # a data.cdb with up to this many changes is kept as changes, not as a file
CDB = 'data.cdb'
SMALLEST, BIGGEST = .1, 5      # of a model: times the size it was made for
TABLES = {'item': N('Items'), 'skill': N('Skills'), 'status': N('Statuses'), 'trait': N('Traits'), 'unitClass': N('Classes'),
          'craft': N('Recipes'), 'loot': N('Loot'), 'counter': N('Titles'), 'constant': N('Game rules'),
          'groupType': N('Factions'), 'unitPattern': N('Fighters of a faction'), 'startChoice': N('Starting groups')}
WHAT = {'data.cdb': N('Almost every number and rule: items, skills, classes, loot…'), 'lang': N('The texts of the game in each language'),
        'texts.xml': N('Interface texts')}
MISTAKES = {
    'comma more': N('there is a comma too many'), 'comma less': N('a comma is missing at the end'),
    'quote': N('a text is not closed: a " is missing'), 'name': N('a name in quotes was expected here'),
    'end': N('the file ends too early, or has something after its end'), 'value': N('this is not a number, a text, true or false'),
    'utf8': N('the file was not saved as UTF-8'), 'shape': N('this is not the data.cdb of Wartales'),
    'deep': N('there are too many lists inside each other'), 'xml': N('the XML is not right here'), 'picture': N('the picture cannot be read'),
}


TEXTED = ('item', 'skill', 'status', 'trait', 'unitClass', 'counter', 'groupType', 'startChoice')
BAD_NAME = N('This name cannot be used in a .pak file: it is too long, or has a sign that is not allowed. Give the file or the folder another name.')
ICONS = 'chareditor/banner_icons.json'                       # the mark that the Character Editor puts in its own file
ICON = re.compile(r'assets/(?:outdoor/camp/Banner_Camp/Logo/Logo_\d+_Albedo\.png|interior/furnitures/DLC_fief/Fief_Banners_Logo/Fief_Banner_Logo_\d+\.png|'
                  r'outdoor/belerion/boat/worldmap/player/sails_ship/sails_masks/\w+/\w+/\w+_Sails_Logo_\d+_Albedo\.jpg)')
ON_MAP = ('group', 'element')                                # texts of the things of the map: not rows of data.cdb
CHAMPION = ('CantMakePrisoner', 'IsChampion', 'NoEquipDrop', 'ForceDropWeapon')      # flags of the game's own champions
PLAYABLE = ('CanRecruit', 'IsSpecialized', 'IsLocked')       # with one of them a class is offered to companions
NOTICE = ('invalid_files', 'invalid_files_repair_files')     # what the title screen says when data.cdb is not the game's


def cdb_word(x):
    """An option of the data in words."""
    return tr(RARITY[x]) if x in RARITY else spaced(x)


def unaccent(s):
    return unicodedata.normalize('NFD', s).encode('ascii', 'ignore').decode()


def game_running():
    try:
        # the full path: a bare name would first look for a tasklist.exe next to this program (the Downloads folder)
        exe = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'tasklist.exe')
        return 'Wartales.exe' in subprocess.run([exe, '/FI', 'IMAGENAME eq Wartales.exe', '/NH'], capture_output=True, text=True,
                                                errors='replace', creationflags=0x08000000).stdout
    except Exception:
        return False


class Problem(Exception):
    """Something to tell the player, already translated."""


class Lost(Problem):
    """The window asked for something that is not there (any more)."""

    def __init__(self, what):
        super().__init__(tr('The tool could not find this: %s. Pick it again in the list.', what))


class Unsaved(Problem):
    """The mod could not be written. What was not saved was taken back, so the window and the disk say the same."""


def mistake_text(m):
    return tr(MISTAKES[m.kind])


def call(fn):
    @functools.wraps(fn)
    def run(self, *a):
        with self._lock:
            try:
                return dict(fn(self, *a) or {}, ok=True)
            except Problem as e:
                return {'ok': False, 'error': str(e)}
            except cdb.Mistake as e:
                return {'ok': False, 'error': tr('Line %s: %s.', format(e.line, ','), mistake_text(e))}
            except pak.PakError:
                return {'ok': False, 'error': tr('This .pak file is damaged or is not from Wartales.')}
            except PermissionError as e:
                return {'ok': False, 'error': tr('Windows did not allow writing to %s. Close the game and try again.', e.filename or '')}
            except OSError as e:
                full = e.errno == errno.ENOSPC or getattr(e, 'winerror', 0) == 112
                return {'ok': False, 'error': tr('The disk is full.') if full else str(e)}
            except Exception as e:
                return {'ok': False, 'error': tr('Something went wrong: %s', repr(e))}
    return run


def tidy(path, data):
    """A text file as the game reads it: without the zero bytes that QuickBMS leaves at the end."""
    if path.endswith('.cdb'):
        return cdb.dumps(cdb.loads(data))
    if path.lower().endswith(TEXT):
        return data.rstrip(b'\0')
    return data


def check_file(path, data):
    """Raises cdb.Mistake when the game could not read the file."""
    low = path.lower()
    if low.endswith('.cdb'):
        cdb.loads(data)
        return
    if low.endswith(('.xml', '.json')):
        try:
            t = data.rstrip(b'\0').decode('utf-8-sig')
        except UnicodeDecodeError as e:
            raise cdb.Mistake('utf8', data[:e.start].decode('utf-8', 'replace'), e.start) from e
        if low.endswith('.json'):
            cdb.parse(t)
        elif os.path.basename(low).startswith('export_'):            # the other texts of the game are not strict XML
            try:
                ET.fromstring(t.encode('utf-8'))
            except ET.ParseError as e:
                pos = sum(len(x) + 1 for x in t.split('\n')[:e.position[0] - 1])
                raise cdb.Mistake('xml', t, pos) from e
    elif low.endswith('.png'):
        from PIL import Image
        try:
            Image.open(io.BytesIO(data)).verify()
        except Exception as e:
            raise cdb.Mistake('picture', '', 0) from e


def other_version(ours, theirs):
    """Signs that a data.cdb was made for another version of the game: tables, columns or rows of ours it lacks."""
    d = [x for x in cdb.diff(ours, theirs) if x['what'] in ('table', 'removed')]
    return len(d)


def same(a, b):
    """Equal as the game's data: true is not 1, nothing is not null."""
    if a is GONE or b is GONE:
        return a is b
    return a == b and json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True) or \
        a == b and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b))


def old(e):
    return e.get('o', GONE)


def new(e):
    return e.get('v', GONE)


def edit(s, k, p, o, v):
    return dict(dict(s=s, k=k, p=p), **{n: x for n, x in (('o', o), ('v', v)) if x is not GONE})


def within(p, q):
    """Whether the path p is inside q (or is q)."""
    return p[:len(q)] == q


class Api:
    def __init__(self, game, home=None):
        self._lock = threading.RLock()
        self._home = home or os.path.join(mods.documents(), 'Wartales Modding Tool')
        self._game = game
        self._orig = self._van = self._base = self._now = self._view = self._mod = None
        self._undo, self._redo, self._lines, self._paks, self._rev, self._spots, self._found = [], [], {}, {}, 0, None, {}
        self._clean, self._news, self._fine, self._checking = None, [], set(), threading.Lock()
        self._told = self._warned = self._lost = self._kept = self._chosen = None
        self._tongues, self._seen, self._codes, self._texted, self._built = {}, {}, None, set(), None
        self._places_index, self._groups, self._asked, self._astray, self._made = None, {}, None, 0, None
        self._langs = i18n.languages()
        try:
            with open(os.path.join(self._home, 'settings.json'), encoding='utf-8') as f:
                self._set = json.load(f)
        except (OSError, ValueError, RecursionError):
            self._set = {}
        kinds = dict(lang=str, mod=str, game=str, sets=dict)     # a damaged file must never keep the tool from opening
        self._set = {k: v for k, v in self._set.items() if isinstance(v, kinds.get(k, object))} if isinstance(self._set, dict) else {}
        i18n.use(self._set.get('lang') or 'en', self._langs)
        if not os.path.isfile(os.path.join(self._game or '', 'res.pak')) and isinstance(self._set.get('game'), str):
            self._game = self._set['game']

    # ---- start
    def _setting(self, **k):
        self._set.update(k)
        mods.put(os.path.join(self._home, 'settings.json'), json.dumps(self._set, ensure_ascii=False).encode())

    @call
    def init(self):
        out = dict(langs=i18n.public(self._langs), lang=i18n.current(), texts=i18n.texts(), game=self._game, home=self._home)
        if not os.path.isfile(os.path.join(self._game or '', 'res.pak')):
            return dict(out, need='folder')
        if self._orig is None:
            try:
                self._load_game()
            except (pak.PakError, cdb.Mistake, KeyError, OSError, ET.ParseError) as e:
                self._orig = None
                return dict(out, need='unreadable', why='%s: %s' % (type(e).__name__, e))
        return dict(out, need=None, clean=self._clean, state=self._state(), lists=self._lists())

    def _load_game(self):
        o = pak.Pak(os.path.join(self._game, 'res.pak'))
        raw = o.read(CDB)
        self._van = cdb.Doc(cdb.loads(raw))
        self._sig = hashlib.sha256(raw).hexdigest()
        self._orig, self._clean, self._places_index, self._groups, self._made = o, o.sums_ok(), None, {}, None
        self._paks = {'res.pak': o}
        self._first_mod()

    def _first_mod(self):
        """Opens the last mod, or another one, or begins one."""
        names = mods.names(self._home)
        last = self._set.get('mod')
        for n in ([last] if last in names else []) + names:
            try:
                return self._open(n)
            except Exception:                                # damaged in any way: the next one, never a tool that does not open
                continue
        self._mod = mods.Mod(self._home, mods.free_name(self._home, tr('My first mod')))
        self._mod.game = self._sig
        self._undo, self._redo = [], []
        self._rebuild()
        self._saved_now()

    def _open(self, name):
        m = mods.Mod.load(self._home, name)
        old = self._mod
        self._mod = m
        try:
            m.sweep()
            self._undo, self._redo, self._news = [], [], []
            newer = m.game != self._sig
            own = CDB in m.files
            gone, moved = self._replay()
            if newer and (gone or moved or own):
                if own:
                    self._news.append(tr('The game was updated since this mod was made, and the mod brings a whole data.cdb of its '
                                         'own. It could take back what the update changed. Compare it before you use it.'))
                if gone:
                    self._news.append(tr('Changes taken out, because what they changed is no longer in the game: %s.', gone))
                if moved:
                    self._news.append(tr('Values that you changed and the game update changed too: %s. Yours are kept.', moved))
            if newer and not own:
                m.game = self._sig
                m.save()
        except Exception:
            self._mod = old
            if old:
                self._rebuild()
            raise
        self._saved_now()
        self._setting(mod=name)

    def _rebuild(self):
        """After the files or the new rows of the mod changed. _base: what the changes are made on (the game's data.cdb or the
        mod's own, plus the new rows). _now: the same with every change in it; what the player sees."""
        m = self._mod
        self._base = cdb.Doc(cdb.loads(m.read(CDB))) if CDB in m.files else self._van
        if m.new:
            self._base = self._base.twin()
            keep, many = [], {}
            for w in m.new:
                if w.get('by') and w['s'] == 'craft' and w['row'].get('item') in self._base.rows('item') \
                        and self._base.fits_row('craft', w['row']):
                    many.setdefault(w['k'], w)
            made = [dict(w['row']) for w in many.values()]   # hundreds of recipes: all at once
            if made:
                n = len(self._base.sheets['craft']['lines'])
                if self._base.append('craft', made) == list(many):
                    keep = list(many.values())
                else:
                    del self._base.sheets['craft']['lines'][n:]
                    self._base._rows.pop('craft', None)
            plain = [w for w in m.new if w['s'] != 'craft' and w['s'] in MINE and w['row'].get('id') == w['k'] and langs.TAG.fullmatch(w['k'])]
            put = [(w['s'], json.loads(json.dumps(w['row'])), w['src']) for w in plain]
            out = {id(x[1]) for x in self._base.put_in(put)}
            keep += [w for w, x in zip(plain, put) if id(x[1]) not in out]
            for w in m.new:
                s, k = w['s'], w['k']
                if w.get('by') and s == 'craft' or s != 'craft':
                    continue
                if s in MINE and s in self._base.sheets and k not in self._base.rows(s) and self._base.fits_row(s, w['row']) \
                        and w['row'].get('item') in self._base.rows('item'):
                    if self._base.insert(s, json.loads(json.dumps(w['row'])), w['src']) == k:
                        keep.append(w)
                        continue
                    self._base.sheets[s]['lines'] = [r for r in self._base.sheets[s]['lines'] if r != w['row']]
                    self._base._rows.pop(s, None)
            at = {id(w): i for i, w in enumerate(m.new)}
            m.new = sorted(keep, key=lambda w: at[id(w)])
        self._now, self._seen = self._base.twin(), {}
        own = {p: m.read(p) for p in m.files if p == CDB or p.startswith('lang/') or p == 'texts.xml' or p.startswith('ui/')}
        self._tongues, self._texted, self._codes, self._built = {}, set(), None, None
        self._view = View(self._game, i18n.current(), self._orig, own, self._now)
        self._apply_all({(e['s'], e['k']) for e in m.edits + m.texts})
        self._fresh()
        self._changed = self._spots = None

    def _replay(self):
        """Puts every change again on what the game (or the mod's own data.cdb) has now. Returns how many no longer fit, and how
        many change something that is different from before."""
        m = self._mod
        E, X, news = m.edits, m.texts, len(m.new)
        m.edits, m.texts = [], []
        self._rebuild()
        gone, moved = news - len(m.new), 0
        bad = {id(x) for x in self._puts([(e['s'], e['k'], e['p'], new(e), e) for e in E], False)}
        gone += len(bad)
        for e in E:
            if id(e) not in bad:
                moved += not same(value(self._base.rows(e['s'])[e['k']], e['p']), old(e))
        m.texts = [x for x in X if self._text_fits(x)]
        gone += len(X) - len(m.texts)
        for s, k in {(x['s'], x['k']) for x in m.texts}:
            self._apply(s, k)
        n = len(m.maps)
        self._fit_maps()
        gone += n - len(m.maps)
        m.notice = {l: v for l, v in m.notice.items() if l in self._tongue_codes() and langs.sound(v)}
        return gone, moved

    def _apply_all(self, rows):
        """_apply for many rows: each one looks only at its own changes."""
        by = {}
        for e in self._mod.edits:
            by.setdefault((e['s'], e['k']), []).append(e)
        for q in rows:
            self._apply(*q, by.get(q, []))

    def _apply(self, s, k, E=None):
        """The row in _now from the row in _base and the changes; its texts in the window's language."""
        self._seen.pop((s, k), None)
        row = self._base.rows(s).get(k) if s in self._base.sheets else None
        if row is None:
            return
        row = json.loads(json.dumps(row))
        for e in self._mod.edits if E is None else E:
            if e['s'] == s and e['k'] == k:
                try:
                    v = new(e)
                    cdb.put_at(row, e['p'], v if v is GONE else json.loads(json.dumps(v)))
                except (KeyError, IndexError, TypeError):
                    pass                                     # taken out by _replay
        mine = [x for x in self._mod.texts if x['s'] == s and x['k'] == k]
        for x in mine:
            if x['l'] == langs.BASE and (d := langs.in_row(row, x['f'])) and (x['f'] != '.'.join(starts.LOCK) or d[1] in d[0]):
                d[0][d[1]] = langs.in_data(x['v'])
        self._now.set_row(s, k, row)
        l = self._view.g.lang
        if mine or (s, k) in self._texted:
            self._texted.add((s, k))
            base = self._tongue(l).texts(s, k)
            self._view.put_texts(s, k, {**dict.fromkeys(self._places(s, k)), **base, **{x['f']: x['v'] for x in mine if x['l'] == l}})

    def _fresh(self):
        self._rev += 1
        self._lines = {}

    @call
    def set_lang(self, code):
        i18n.use(str(code), self._langs)
        self._setting(lang=i18n.current())
        if self._orig:
            self._view.g.set_lang(i18n.current())
            self._seen, self._codes, self._texted = {}, None, set()
            for s, k in {(x['s'], x['k']) for x in self._mod.texts}:
                self._apply(s, k)
            return dict(lang=i18n.current(), texts=i18n.texts(), state=self._state(), lists=self._lists())
        return dict(lang=i18n.current(), texts=i18n.texts())

    @call
    def choose_game(self):
        p = self._dialog('folder', self._game or '')
        if not p:
            return dict(path=None)
        for q in (p, os.path.join(p, 'Wartales'), os.path.dirname(p)):
            if os.path.isfile(os.path.join(q, 'res.pak')) and os.path.isfile(os.path.join(q, 'Wartales.exe')):
                self._game, self._orig = q, None
                self._setting(game=q)
                return dict(path=q)
        raise Problem(tr('Wartales is not in this folder: %s. Pick the folder that has Wartales.exe and res.pak in it.', p))

    def _dialog(self, kind, where='', name=''):
        import webview
        w, T = webview.windows[0], webview.FileDialog
        if kind == 'folder':
            r = w.create_file_dialog(T.FOLDER, directory=where)
        elif kind == 'save':
            r = w.create_file_dialog(T.SAVE, directory=where, save_filename=name, file_types=('Wartales (*.pak)',))
        else:
            r = w.create_file_dialog(T.OPEN, directory=where, file_types=(
                'Wartales (*.pak)', tr('All files') + ' (*.*)'))
        return (r if isinstance(r, str) else r[0]) if r else None

    # ---- the state shown
    def _state(self):
        m = self._mod
        texts = {}
        for x in m.texts:
            texts.setdefault((x['s'], x['k']), []).append(x['l'])
        mine = {(w['s'], w['k']) for w in m.new}
        on, under = self._quick_on()
        E = [e for e in m.edits if (e['s'], e['k'], tuple(e['p'])) not in under] if under else m.edits
        return dict(mod=m.name, mods=[n for n in mods.names(self._home) if n != m.name], undo=bool(self._undo), redo=bool(self._redo), news=self._news,
                    edits=[self._edit_row(e) for e in E[-SHOWN:]], total=len(E),
                    easy=[dict(id=i, n=tr(quick.ALL[i]['n']), v=self._quick_word(i, v)) for i, v in on.items()],
                    texts=[dict(s=s, k=k, n=self._view.name(s, k), langs=sorted(set(l))) for (s, k), l in texts.items() if (s, k) not in mine and s not in ON_MAP][:SHOWN],
                    new=[dict(s=w['s'], k=w['k'], n=self._view.name(w['s'], w['k'])) for w in m.new if not self._hidden(w)],
                    touched=[list(x) for x in dict.fromkeys((e['s'], e['k']) for e in m.edits + m.texts if e['s'] not in ON_MAP)],
                    vals={e['k']: new(e) for e in m.edits if e['s'] == 'constant' and e['p'] == ['value'] and 'v' in e},
                    files=sorted(m.files), rev=self._rev, own=CDB in m.files, ingame=self._ingame(),
                    maps=[dict(self._map_words(c), i=i) for i, c in enumerate(m.maps)], notice=sorted(m.notice), ties=self._ties())

    def _look(self, s, k):
        """The row in words, as it is now; kept until it changes."""
        d = self._seen.get((s, k))
        if d is None:
            d = self._seen[s, k] = self._view.detail(s, k)
        return d

    def _edit_row(self, e):
        s, k, p = e['s'], e['k'], e['p']
        d = self._look(s, k)
        f = next((f for f in d['fields'] if f['p'] == p), None) or self._gone_field(e) or {}
        L = next((L for L in d['lists'] if L['p'] == p), None)
        label = f.get('label') or (L or {}).get('label') or self._view.list_label([x for x in p if isinstance(x, str)])
        if s == starts.S and p == starts.LOCK:
            return dict(s=s, k=k, p=p, n=d['n'], tier=0, line=None, tok=None, label=tr('Open from the start'), o=tr('No'), v=tr('Yes'))
        if f.get('kind') == 'scale':
            return dict(s=s, k=k, p=p, n=d['n'], tier=0, line=None, tok=None, label=label, o=cdb.size(self._base.rows(s)[k]), v=f['v'])
        return dict(s=s, k=k, p=p, n=d['n'], tier=d['tier'], line=f.get('line'), tok=f.get('tok'), label=label,
                    o=self._shown(f, old(e)), v=tr('changed') if isinstance(old(e), list) and isinstance(new(e), list) and len(old(e)) == len(new(e)) else self._shown(f, new(e)))

    def _gone_field(self, e):
        """A value that was taken out, as it was."""
        s, k, p = e['s'], e['k'], e['p']
        if s == 'unitClass' and p == cdb.SCALE:
            return None                                      # every class has a size
        f = next((f for f in self._base.fields(s, k) if f['path'] == p and f['v'] is not None), None) if k in self._base.rows(s) else None
        if not f:
            return None
        o = f['options']
        return dict(p=p, kind=f['kind'], v=None, gone=True, group='general' if s == 'item' and tuple(p) in GENERAL else 'more', rm=True, options=[cdb_word(x) for x in o] if o else None,
                    label=self._view.label(s, self._base.rows(s)[k], f), **({'table': f['table']} if f['kind'] == 'ref' else {}))

    def _shown(self, f, v):
        if v is GONE:
            return None
        if isinstance(v, bool):
            return tr('Yes') if v else tr('No')
        if isinstance(v, list):
            return tr('1 line') if len(v) == 1 else tr('%s lines', len(v))
        o = f.get('options')
        if f.get('kind') == 'model':
            return self._model(v)
        if f.get('kind') == 'flags' and o and isinstance(v, int):
            return ', '.join(x for i, x in enumerate(o) if v >> i & 1) or '–'
        if f.get('table') and isinstance(v, str):
            return self._view.link(f['table'], v)
        return o[v] if o and isinstance(v, int) and 0 <= v < len(o) else v

    def _model(self, v):
        """A model by the class of the original game that has it."""
        k = cdb.models(self._van, v).get(v)
        return self._view.link('unitClass', k) if k else str(v).split('/')[-1].partition('.')[0]

    def _lists(self):
        t = [n for n in self._now.tables() if n not in CATS]
        if self._changed is None:
            mine = {(w['s'], w['k']) for w in self._mod.new}
            self._changed = sorted({(d['s'], d['k']) for d in cdb.diff(self._van, self._base) if d['k'] and d['what'] != 'removed'} - mine) \
                if self._base is not self._van else []
        return dict(cats={c: self._view.rows(c) for c in CATS if c in self._now.sheets}, other=[[n, len(self._now.rows(n))] for n in t],
                    changed=self._changed)

    @call
    def rows(self, table):
        if table not in self._now.tables():
            raise Lost(table)
        return dict(rows=self._view.rows(table))

    @call
    def icons(self, keys):
        return dict(icons={k: self._view.icon(*k.split(':', 1)) for k in keys[:300]})

    # ---- values
    @call
    def detail(self, s, k):
        return self._detail(s, k)

    def _detail(self, s, k):
        """What the row is now, with what it was: f.b before your change, f.o in the original game. A row of your own is compared
        with the one it was copied from."""
        if s not in self._now.tables() or k not in self._now.rows(s):
            raise Lost(k)
        d = json.loads(json.dumps(self._look(s, k)))
        mine = [e for e in self._mod.edits if e['s'] == s and e['k'] == k]
        base, own = self._base.rows(s)[k], any(w['s'] == s and w['k'] == k for w in self._mod.new)
        van = base if own else self._van.rows(s).get(k) if s in self._van.sheets else None
        whole = [e['p'] for e in mine if isinstance(e.get('v', e.get('o')), list)]
        d['fields'] += [f for e in mine if 'v' not in e and (f := self._gone_field(e))]

        def was(row, f):
            if f['kind'] == 'scale':
                return None if row is None else cdb.size(row)
            v = value(row, f['p']) if row is not None else GONE
            if v is GONE and f['kind'] == 'flags' and row is not None:
                return 0
            return None if v is GONE or isinstance(v, (dict, list)) else v
        if s == 'constant' and k in self._now.locked():
            d.update(fields=[], lists=[], locked=True)
        for f in d['fields']:
            f['inlist'] = any(within(f['p'], p) for p in whole)      # its line may have been another one before
            f['b'], f['o'] = (f['v'], f['v']) if f['inlist'] else (was(base, f), was(van, f))
            if f['kind'] == 'ref':
                f['on'] = self._view.link(f['table'], f['o']) if isinstance(f['o'], str) else None
            if f['kind'] == 'model':
                f['models'] = [[m, self._model(m)] for m in dict.fromkeys([*cdb.models(self._van, f['v']), *(x for x in (f['o'], f['b'], f['v']) if x)])]
        d['fields'] = [f for f in d['fields'] if f['kind'] != 'model' or len(f['models']) > 1]
        for L in d['lists']:
            o = value(van, L['p']) if van is not None else GONE
            L['ch'] = L['p'] in whole
            L['o'] = len(o) if isinstance(o, list) else 0
        d['new'], d['own'] = van is None, own
        d['copy'] = s in COPIES
        d['vary'] = s == 'item' and vary.fits(self._now.rows(s)[k])
        if s == 'loot':
            d['loot'] = self._loot(k)
        d['icon'] = self._view.icon(s, k)
        d['more'] = len(self._now.addable(s, k))
        d['texts'] = s in TEXTED
        d['map'] = self._on_map(s, k)
        if s == 'unitClass':
            d['bare'] = own and not self._now.rows(s)[k].get('equipment')
            who = {}
            for g, r in self._now.rows('groupType').items():
                who.setdefault((r.get('props') or {}).get('pattern'), []).append(self._view.name('groupType', g))
            d['joins'] = [[p, ', '.join(dict.fromkeys(who.get(p) or [self._view.name('unitPattern', p)]))] for p, r in self._now.rows('unitPattern').items() if any(x.get('unitClass') == k for x in r.get('types') or ())][:8]
        if s == 'groupType' and (p := (self._now.rows(s)[k].get('props') or {}).get('pattern')) in self._now.rows('unitPattern'):
            d['fighters'] = p
        if s == 'item' and own:
            d['made'] = [x for x, r in self._now.rows('craft').items() if r.get('item') == k][:5]
        return d

    def _keep(self, was=None):
        """One more step to undo: what the mod was before it."""
        self._undo.append(was or self._mod.state())
        del self._undo[:-100]
        self._redo = []

    def _saved_now(self):
        self._kept = self._mod, self._mod.state(), self._undo[:], self._redo[:], self._news

    def _save(self):
        try:
            self._mod.save()
        except OSError as e:
            if self._kept:
                self._mod, state, undo, redo, self._news = self._kept
                self._undo, self._redo = undo[:], redo[:]
                self._mod.back_to(state)
                self._rebuild()
                if self._mod.maps:
                    self._fit_maps()
            full = e.errno == errno.ENOSPC or getattr(e, 'winerror', 0) == 112
            raise Unsaved(tr('This change was not saved, so it was taken back. %s', tr('The disk is full.') if full else
                             tr('Windows did not allow writing to %s. Close other programs that use this folder and try again.', self._mod.dir))) from e
        self._saved_now()

    def _done(self, detail=None):
        self._save()
        self._fresh()
        if self._set.get('mod') != self._mod.name:
            try:
                self._setting(mod=self._mod.name)
            except OSError:                                  # only which mod opens first next time
                pass
        return dict(state=self._state(), **({'detail': detail} if detail else {}))

    def _put(self, s, k, p, v, quiet=False):
        """The value at a place becomes v, or goes away with GONE. Raises Problem or ValueError when it cannot be so."""
        if s not in self._base.sheets or k not in self._base.rows(s) or not p or not isinstance(p[-1], str) and len(p) < 2:
            raise Lost(k)
        base, row = self._base.rows(s)[k], self._now.rows(s)[k]
        c, _ = self._now.at(s, p)
        kind, _ = cdb.kind_of(c)
        there = value(row, p)
        if s == 'unitClass' and p == cdb.MODEL:
            if not cdb.body(v) or v not in cdb.models(self._van, there) and v != value(base, p):
                raise Lost(k)
            kind = 'model'
        if p[0] in cdb.SKIP or any(x in cdb.KEEP for x in p) or not isinstance(value(row, p[:-1]) if len(p) > 1 else row, (dict, list)) \
                or c is None and there is GONE or not (s == starts.S and p == starts.LOCK and v is GONE) and c is not None and not kind and cdb.col_type(c) != '8' or kind == 'ref' and len(p) < 2 and p != ['includes'] \
                or isinstance(p[-1], int):
            raise Lost(k)
        if v is GONE:
            if c is None or not c.get('opt'):
                raise Lost(k)
        else:
            v = self._now.fit(s, p, v)
            if c is None and isinstance(there, bool) != isinstance(v, bool):
                raise ValueError(v)
        o = value(base, p)
        if kind == 'flags' and v == 0 and o is GONE or isinstance(v, list) and not v and o is GONE:
            v = GONE
        E = self._mod.edits
        over = next((e for e in E if e['s'] == s and e['k'] == k and len(e['p']) < len(p) and within(p, e['p'])), None)
        if over:                                             # inside a list that is already a change of its own
            if 'v' not in over:
                raise Lost(k)
            w = json.loads(json.dumps(over['v']))
            cdb.put_at(w, p[len(over['p']):], v)
            if same(w, old(over)):
                E.remove(over)
            else:
                over['v'] = w
        else:
            at = next((i for i, e in enumerate(E) if e['s'] == s and e['k'] == k and within(e['p'], p)), len(E))
            E[:] = [e for e in E if not (e['s'] == s and e['k'] == k and within(e['p'], p))]
            if not same(o, v):
                E.insert(at, edit(s, k, p, o, v))
        if not quiet:
            self._apply(s, k)

    def _puts(self, L, strict=True):
        """Many values at once: [(table, row, path, value, whatever)]. Returns the last part of those that do not fit; strict:
        an error instead. Each row looks only at its own changes, so thousands of rows take a moment, not minutes."""
        m, E, by, bad = self._mod, self._mod.edits, {}, []
        place = lambda e: (e['s'], e['k'], tuple(e['p']))
        order = {place(e): i for i, e in enumerate(E)}
        for x in L:
            by.setdefault((x[0], x[1]), []).append(x)
            order.setdefault((x[0], x[1], tuple(x[2])), len(order))
        have, done = {}, []
        for e in E:
            (have.setdefault((e['s'], e['k']), []) if (e['s'], e['k']) in by else done).append(e)
        try:
            for q, xs in by.items():
                m.edits = have.get(q, [])
                have.pop(q, None)
                for s, k, p, v, *what in xs:
                    try:
                        self._put(s, k, p, v)
                    except (Problem, ValueError, KeyError, TypeError, IndexError):
                        if strict:
                            raise
                        bad += what
                done += m.edits
        finally:
            m.edits = sorted(done + [e for x in have.values() for e in x], key=lambda e: order.get(place(e), len(order)))
        return bad

    def _change(self, s, k, fn):
        """One step of the player on a row, with its undo."""
        before = self._mod.state()
        try:
            fn()
        except Exception:
            self._mod.back_to(before)
            self._apply(s, k)
            for q in self._same_number(s, k, None):
                self._apply(*q)
            raise
        if self._mod.state() != before:
            self._keep(before)
        return self._done(self._detail(s, k))

    def _hidden(self, w):
        """The skill without a name that a trait of the mod works with: it comes and goes with the trait. The same for the
        fighters of a faction."""
        if w['s'] == 'unitPattern':
            return any(x['s'] == 'groupType' and x['k'] == w['k'] for x in self._mod.new)
        return w['s'] == 'skill' and not w['row'].get('name') and bool(self._same_number('skill', w['k'], None))

    def _same_number(self, s, k, p):
        """A trait made from effects (compose) tells the numbers of its skill, and of its attributes after the first, with
        numbers of its own. Where else a number at p is, as [(table, row, path)]; without p, [(table, row)] of the other half."""
        own = {(w['s'], w['k']) for w in self._mod.new}
        if s not in ('trait', 'skill') or (s, k) not in own:
            return []
        rows, tr_ = self._now.rows, self._now.rows('trait')
        half = [('skill', x)] if s == 'trait' and ('skill', x := value(rows('trait')[k], ['props', 'skill'])) in own else \
            [('trait', t) for z, t in own if s == 'skill' and z == 'trait' and value(tr_.get(t) or {}, ['props', 'skill']) == k]
        if p is None:
            return half
        out = []
        if len(p) == 3 and p[:2] == ['props', 'vars']:
            out = [(z, i, p) for z, i in half if value(rows(z)[i], p) is not GONE]
        if s == 'trait' and len(p) == 4 and p[:2] == ['props', 'attributes'] and p[3] == 'value':
            q = ['props', 'vars', 'a%d' % (p[2] + 1)]
            out += [(s, k, q)] if value(tr_[k], q) is not GONE else []
        if s == 'trait' and len(p) == 3 and p[:2] == ['props', 'vars'] and (m := re.fullmatch(r'a([2-9])', p[2])):
            q = ['props', 'attributes', int(m[1]) - 1, 'value']
            out += [(s, k, q)] if value(tr_[k], q) is not GONE else []
        return out

    @call
    def set_value(self, s, k, p, v):
        if s == 'constant' and k in self._now.locked():
            raise Problem(tr('This one switches parts of the game and its DLCs on and off. The tool leaves it as it is.'))

        def go():
            try:
                if s == 'unitClass' and p in (cdb.MODEL, cdb.SCALE):
                    return self._figure(k, p, v)
                self._put(s, k, p, v)
                for q in self._same_number(s, k, p):
                    if p[-1] == 'value':                     # the text says "reduced by 5": without its sign
                        self._put(*q, abs(v))
                    elif q[2][-1] == 'value':
                        self._put(*q, -abs(v) if value(self._now.rows(q[0])[q[1]], q[2]) < 0 else v)
                    else:
                        self._put(*q, v)
            except ValueError:
                c, _ = self._now.at(s, p)
                raise Problem(tr('Only whole numbers work here.') if cdb.kind_of(c)[0] == 'int' else tr('This number does not work here.')) from None
        return self._change(s, k, go)

    def _figure(self, k, p, v):
        """The model of a class, or its size. Another model keeps the size that the class has."""
        s, row = 'unitClass', lambda: self._now.rows('unitClass')[k]
        if k not in self._now.rows(s):
            raise Lost(k)
        big, was = v, row().get('model')
        if p == cdb.MODEL:
            big = cdb.size(row())
            self._put(s, k, p, v)
            if cdb.MADE.get(was, 1) == cdb.MADE.get(v, 1):
                return
        elif not cdb.NUMBER(v) or not SMALLEST <= v <= BIGGEST:
            raise Problem(tr('The size goes from %s to %s.', SMALLEST, BIGGEST))
        plain = value(self._base.rows(s)[k], cdb.SCALE) is GONE and big == cdb.usual(row()) and cdb.MADE.get(row().get('model'), 1) == 1
        self._put(s, k, cdb.SCALE, GONE if plain else round(big * cdb.MADE.get(row().get('model'), 1), 4))

    @call
    def take_value(self, s, k, p):
        """Takes an optional value out of the row: the game then uses its own default."""
        return self._change(s, k, lambda: self._put(s, k, p, GONE))

    def _list(self, s, k, p):
        L = next((L for L in self._now.lists(s, k) if L['path'] == p), None) if s in self._now.sheets and k in self._now.rows(s) else None
        if not L:
            raise Lost(k)
        v = value(self._now.rows(s)[k], p)
        return L, json.loads(json.dumps(v)) if isinstance(v, list) else []

    @call
    def line_choices(self, s, k, p):
        L, _ = self._list(s, k, p)
        return dict(rows=self._view.choices(L['table'], (s, p, L['link'])), table=L['table'])

    @call
    def add_line(self, s, k, p, to):
        """A new line in a list, as the game itself usually writes it for the same thing."""
        L, v = self._list(s, k, p)
        if to not in self._now.rows(L['table']):
            raise Lost(to)
        return self._change(s, k, lambda: self._put(s, k, p, v + [self._now.new_line(s, p, L['link'], to)]))

    @call
    def take_line(self, s, k, p, i):
        _, v = self._list(s, k, p)
        if not 0 <= i < len(v):
            raise Lost(k)
        return self._change(s, k, lambda: self._put(s, k, p, v[:i] + v[i + 1:]))

    @call
    def list_back(self, s, k, p):
        """A list as it was before your changes."""
        def go():
            self._mod.edits = [e for e in self._mod.edits if not (e['s'] == s and e['k'] == k and within(e['p'], p))]
            self._apply(s, k)
        return self._change(s, k, go)

    @call
    def addable(self, s, k):
        """What the row could have and does not: values and lists that other rows of the table have."""
        if s not in self._now.tables() or k not in self._now.rows(s):
            raise Lost(k)
        shown = [L['p'] for L in self._look(s, k)['lists']]
        out = []
        for a in self._now.addable(s, k):
            if s == 'unitClass' and a['path'] == cdb.SCALE:
                continue                                     # Model size, always there
            n = a['path'][-1]
            out.append(dict(p=a['path'], n=self._view.word(n), id=n, used=a['used'], kind=a['kind'], table=a['table']))
        for L in self._now.lists(s, k):
            if L['path'] not in shown and (n := sum(1 for v in self._now._lines(s, L['path']) if v)):
                out.append(dict(p=L['path'], n=self._view.list_label(L['path']), id=L['path'][-1], used=n, kind='list', table=L['table']))
        return dict(rows=sorted(out, key=lambda x: -x['used']), all=len(self._now.rows(s)))

    @call
    def refs(self, table, s=None, p=None):
        """What a link can point to."""
        if table not in self._now.tables():
            raise Lost(table)
        return dict(rows=self._view.choices(table), table=table)

    @call
    def add_value(self, s, k, p, to=None):
        """An optional value the row does not have, with the value the game uses most; a link needs its row (to)."""
        a = next((a for a in self._now.addable(s, k) if a['path'] == p), None) if s in self._now.tables() and k in self._now.rows(s) else None
        if not a:
            raise Lost(k)
        v = to
        if a['kind'] != 'ref':
            n = {}
            for r in self._now.rows(s).values():
                x = value(r, p)
                if x is not GONE and x is not None:
                    n[x] = n.get(x, 0) + 1
            v = max(n, key=n.get)
        return self._change(s, k, lambda: self._put(s, k, p, v))

    @call
    def original(self, s, k):
        """Every value of a row back to what the game has (also what a mod you opened had changed)."""
        if s not in self._now.tables() or k not in self._now.rows(s):
            raise Lost(k)

        def go():
            self._mod.edits = [e for e in self._mod.edits if not (e['s'] == s and e['k'] == k)]
            self._apply(s, k)
            if any(w['s'] == s and w['k'] == k for w in self._mod.new):
                return
            for f in self._detail(s, k)['fields']:
                if f['o'] is not None and f['v'] != f['o']:
                    self._put(s, k, f['p'], f['o'])
        return self._change(s, k, go)

    @call
    def drop(self, s, k, p):
        """Takes one change out of the mod. p: the path of a value, 'texts' or 'new'."""
        m = self._mod
        if p == 'new':
            return self._drop_new(s, k)
        self._keep()
        if p == 'texts':
            m.texts = [x for x in m.texts if not (x['s'] == s and x['k'] == k)]
        else:
            out = [(s, k, p)] + self._same_number(s, k, p)
            m.edits = [e for e in m.edits if (e['s'], e['k'], e['p']) not in out]
            for q in out[1:]:
                self._apply(*q[:2])
        self._apply(s, k)
        return dict(self._done(), lists=self._lists()) if p == 'texts' else self._done()

    def _still(self, by):
        return tr('%s still uses it. Change that first, then take this out.', ', '.join(
            '%s (%s)' % (self._view.name(*x), tr(TABLES[x[0]]) if x[0] in TABLES else x[0]) for x in by[:4]))

    def _drop_new(self, s, k):
        m = self._mod
        if not any(w['s'] == s and w['k'] == k for w in m.new):
            raise Lost(k)
        by = cdb.users(self._now, s, k) if s != 'craft' else []
        small = s == 'item' and len(by) == 1 and by[0][1].startswith(vary.VAR) and vary.props(self._now.rows(s)[k]).get('refItemLoca') and by[0][1] != vary.VAR + k
        if by and not small:
            raise Problem(self._still(by))
        gone = {(s, k)}
        if s == 'trait':                                     # with the skill that was made for it
            gone |= {q for q in self._same_number(s, k, None) if cdb.users(self._now, *q) == [(s, k)]
                     and not self._now.rows('skill')[q[1]].get('name')}
        if s == 'groupType':
            p = ('unitPattern', k)
            gone |= {p} if any((w['s'], w['k']) == p for w in m.new) and cdb.users(self._now, *p) == [(s, k)] else set()
        self._keep()
        if small:                                            # a variation: out of the small table that draws it
            self._loot_lines(lambda L: [x for x in L if x.get('item') != k], lambda t: t == by[0][1])
        other = lambda e: (e['s'], e['k']) not in gone
        m.new, m.edits, m.texts = [[e for e in L if other(e)] for L in (m.new, m.edits, m.texts)]
        self._rebuild()
        self._fit_maps()
        return dict(self._done(), lists=self._lists())

    @call
    def drop_file(self, path):
        if path in self._mod.files:
            self._keep()
            del self._mod.files[path]
            self._replay() if path == CDB else self._rebuild()
        return dict(self._done(), lists=self._lists())

    @call
    def undo(self):
        return self._step(self._undo, self._redo)

    @call
    def redo(self):
        return self._step(self._redo, self._undo)

    def _step(self, back, forth):
        if not back:
            return dict(state=self._state())
        m = self._mod
        forth.append(m.state())
        was, rows = (dict(m.files), m.new), {(e['s'], e['k']) for e in m.edits + m.texts}
        texts = m.texts
        m.back_to(back.pop())
        if was != (m.files, m.new):
            self._rebuild()
            return dict(self._done(), lists=self._lists())
        self._apply_all(rows | {(e['s'], e['k']) for e in m.edits + m.texts})
        return dict(self._done(), lists=self._lists()) if texts != m.texts else self._done()

    @call
    def discard(self):
        self._keep()
        m = self._mod
        m.edits, m.texts, m.new, m.files, m.easy, m.maps, m.notice = [], [], [], {}, {}, [], {}
        self._rebuild()
        return dict(self._done(), lists=self._lists())

    # ---- many rows at once
    def _many(self, s, keys):
        if s not in self._now.tables() or not isinstance(keys, list) or not keys:
            raise Lost(s)
        have = self._now.rows(s)
        off = self._now.locked() if s == 'constant' else ()
        keys = [k for k in dict.fromkeys(keys) if k in have and k not in off]
        if not keys:
            raise Lost(s)
        return keys

    @call
    def bulk_look(self, s, keys):
        """What the picked rows have in common places (not inside lists): [{p, label, kind, options, have, min, max, on, rm}]"""
        keys, out = self._many(s, keys), {}
        for k in keys:
            row = self._now.rows(s)[k]
            for f in self._now.fields(s, k):
                p = f['path']
                if any(isinstance(x, int) for x in p) or f['kind'] in ('ref', 'model') or s == 'unitClass' and p == cdb.SCALE:
                    continue
                e = out.get(tuple(p))
                if e is None:
                    o = f['options']
                    e = out[tuple(p)] = dict(p=p, kind=f['kind'], label=self._view.label(s, row, f), have=0, rm=f['rm'], options=None, vals=set())
                    if o:
                        e['options'] = [cdb_word(x) if f['kind'] == 'enum' else self._view._flag(x) for x in o]
                    if f['kind'] == 'flags':
                        e['on'] = [0] * len(o)
                if f['v'] is None:
                    continue
                e['have'] += 1
                if f['kind'] == 'flags':
                    e['on'] = [n + (f['v'] >> i & 1) for i, n in enumerate(e['on'])]
                else:
                    e['vals'].add(f['v'])
        for e in out.values():
            v = e.pop('vals')
            if v and e['kind'] in ('int', 'float'):
                e['min'], e['max'] = min(v), max(v)
            elif len(v) == 1:
                e['min'] = e['max'] = next(iter(v))
        first = lambda e: (e['kind'] != 'flags', e['p'] not in (['price'], ['weight'], ['props', 'requireLevel']), -e['have'])
        return dict(count=len(keys), fields=sorted(out.values(), key=first))

    @call
    def bulk(self, s, keys, p, op, arg=None):
        """The same change in every picked row that has the value. op: set | give (also to the rows
        without it) | add | percent | remove | on | off (arg: which flag)."""
        keys, before, L = self._many(s, keys), self._mod.state(), []
        num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
        c, _ = self._now.at(s, p)
        kind, names = cdb.kind_of(c)
        if op not in ('set', 'give', 'add', 'percent', 'remove', 'on', 'off') or any(isinstance(x, int) or x in cdb.KEEP for x in p):
            raise Lost(op)
        if op in ('add', 'percent') and (not num(arg) or kind == 'enum' or kind == 'flags'):
            raise Problem(tr('This number does not work here.'))
        if op in ('on', 'off') and (kind != 'flags' or type(arg) is not int or not 0 <= arg < len(names.split(','))):
            raise Lost(op)
        try:
            for k in keys:
                v = value(self._now.rows(s)[k], p)
                if op in ('on', 'off'):
                    x = 0 if v is GONE or v is None else v
                    x = x | 1 << arg if op == 'on' else x & ~(1 << arg)
                    if v is GONE and not x:
                        continue
                elif op == 'give' and v is GONE and c is not None and c.get('opt') and isinstance(value(self._now.rows(s)[k], p[:-1]) if len(p) > 1 else {}, dict):
                    x = arg
                elif v is GONE or v is None:
                    continue
                elif op == 'remove':
                    x = GONE
                elif op in ('set', 'give'):
                    x = arg
                else:
                    x = v + arg if op == 'add' else v * (1 + arg / 100)
                    x = max(x, 0) if v >= 0 else x           # a price or a weight never goes below nothing
                    x = int(x + .5) if kind == 'int' or isinstance(v, int) and kind is None else round(x, 4)
                if same(v, x):
                    continue
                L.append((s, k, p, x))
            self._puts(L)
        except (Problem, ValueError) as e:
            self._mod.back_to(before)
            self._apply_all([(s, k) for k in keys])
            if isinstance(e, ValueError):
                raise Problem(tr('Only whole numbers work here.') if kind == 'int' else tr('This number does not work here.')) from None
            raise
        if L:
            self._keep(before)
        return dict(self._done(), count=len(L))

    # ---- quick settings: one control for what is in many places (quick.py)
    def _quick_on(self):
        """({setting: value} whose changes are all there, the places of those changes): the ones used here, and the ones that give exactly
        what somebody else wrote number by number (a res1.pak that was opened, or Edit values)."""
        m, on, under = self._mod, {}, set()
        for i, v in m.easy.items():
            try:
                P = quick.plan(i, self._base, self._now, v)
            except (KeyError, ValueError, IndexError, TypeError):
                continue                                     # another version of the game, or a mod that took a line out
            if all(same(value(self._now.rows(s).get(k) or {}, p), x) for s, k, p, x in P):
                on[i] = v
                under |= {(s, k, tuple(p)) for s, k, p, _ in P}
        for i, L in self._quick_hand(on).items():
            if all((s, k, tuple(p)) in under for s, k, p in L):
                continue                                     # another setting explains them already
            key = i, json.dumps([[s, k, p, self._now.rows(s).get(k)] for s, k, p in L], default=str)
            if key not in self._found:
                try:
                    self._found[key] = quick.found(i, self._base, self._now)
                except (KeyError, ValueError, IndexError, TypeError):
                    self._found[key] = None
            if self._found[key] is not None:
                on[i] = self._found[key]
                under |= {(s, k, tuple(p)) for s, k, p, _ in quick.plan(i, self._base, self._now, on[i])}
        return on, under

    def _quick_hand(self, on):
        """{setting: its places that are not as before}, of the settings that are not in use."""
        at, _ = self._quick_spots()
        hand = {i for e in self._mod.edits for p, i in at.get((e['s'], e['k']), ()) if within(e['p'], p) or within(p, e['p'])} - set(on)
        # two settings can share a place: what counts is whether this one finds its own as it was
        out = {i: [(s, k, p) for s, k, p, x in quick.back(i, self._base, self._now) if not same(value(self._now.rows(s).get(k) or {}, p), x)] for i in quick.ALL if i in hand}
        return {i: L for i, L in out.items() if L}

    def _quick_spots(self):
        """{(table, row): [(path, setting)]}: every place that some setting changes; and the settings of the mod's own data.cdb."""
        if self._spots is None:
            at, mod = {}, set()
            for i, x in quick.ALL.items():
                try:
                    P = quick.plan(i, self._base, self._base, quick.other(i))
                except (KeyError, ValueError, IndexError, TypeError):
                    continue
                for s, k, p, _ in P:
                    at.setdefault((s, k), []).append((p, i))
                    if self._base is not self._van and i not in mod and s in self._van.sheets \
                            and not same(value(self._base.rows(s)[k], p), value(self._van.rows(s).get(k) or {}, p)):
                        mod.add(i)
            self._spots = at, mod
        return self._spots

    def _quick_word(self, i, v):
        s = quick.ALL[i]
        if s['kind'] == 'on':
            return tr('Yes') if v else tr('No')
        if s['kind'] == 'pick':
            return tr(s['options'][v])
        return '%s%s' % (self._view_num(v), '×' if s['kind'] == 'x' else s.get('unit', ''))

    @staticmethod
    def _view_num(v):
        t = '%g' % v
        return t.replace('.', ',') if i18n.current() != 'en' else t

    def _quick(self):
        on, _ = self._quick_on()
        _, mod = self._quick_spots()
        hand = self._quick_hand(on)
        out = []
        for t, icon, L in quick.GROUPS:
            rows = []
            for s in L:
                i, std = s['id'], s['std']
                if hasattr(s['plan'], 'std') and self._base is not self._van:
                    x = s['plan'].std(self._base)
                    std = x if x is not None else std
                r = {x: s[x] for x in ('id', 'kind', 'lo', 'hi', 'step', 'unit', 'xp', 'tried') if x in s}
                r.update(n=tr(s['n']), d=tr(s['d']), std=std, v=on.get(i, std),
                         st='on' if i in on else 'hand' if i in hand else 'mod' if i in mod else '')
                if s.get('warn'):
                    r['warn'] = tr(s['warn'])
                if s.get('options'):
                    r['options'] = [tr(x) for x in s['options']]
                    r.update(self._quick_each(s, on.get(i)))
                rows.append(r)
            if icon == quick.AUTO['group']:
                v = all(on.get(i) == x for i, x in quick.AUTO['v'].items())
                rows.insert(0, dict(id=quick.AUTO['id'], kind='on', n=tr(quick.AUTO['n']), d=tr(quick.AUTO['d']), std=False, v=v, st='on' if v else ''))
            out.append(dict(t=tr(t), i=icon, rows=rows))
        sets = [dict(n=n, v=v, d=', '.join('%s %s' % (tr(quick.ALL[i]['n']), self._quick_word(i, x)) for i, x in v.items()),
                     on=all(on.get(i) == x for i, x in v.items())) for n, v in self._sets().items()]
        return dict(groups=out, sets=sets, used=len(on))

    def _quick_each(self, s, v):
        """What an option is in the game in each Combat Difficulty, and a warning when the choice makes one of them easier."""
        L = s['each'](self._base)
        if len(L) != len(quick.DIFFICULTIES) or not all(x in range(len(quick.AI)) for x in L):
            return {}
        r = dict(each=[[tr(quick.DIFFICULTIES[j]), tr(quick.AI[x])] for j, x in enumerate(L)])
        less = [tr(quick.DIFFICULTIES[j]) for j, x in enumerate(L) if v is not None and quick.CLEVER[v] < quick.CLEVER[x]]
        if less:
            r['warn'] = tr('Fewer enemies do this than in the game, so battles get easier in: %s.', ', '.join(less))
        return r

    def _sets(self):
        """{name: {setting: value}}: the sets of settings that the player kept, for any mod. The file can be edited by hand."""
        S = self._set.get('sets')
        S = {n: {i: x for i, x in v.items() if quick.fits(i, x) and x is not None} for n, v in S.items() if isinstance(v, dict)} if isinstance(S, dict) else {}
        return {n: v for n, v in S.items() if v}

    @call
    def keep_set(self, name):
        """The settings in use now, kept with a name."""
        on, _ = self._quick_on()
        name = ' '.join(str(name).split())[:40]
        if not name:
            raise Problem(tr('Give the set a name.'))
        if not on:
            raise Problem(tr('No setting is in use yet: there is nothing to keep.'))
        self._setting(sets=dict(self._sets(), **{name: dict(on)}))
        return dict(quick=self._quick())

    @call
    def forget_set(self, name):
        self._setting(sets={n: v for n, v in self._sets().items() if n != name})
        return dict(quick=self._quick())

    @call
    def quick(self):
        return self._quick()

    @call
    def quick_set(self, values):
        """{setting: its value; None: as before}, as one step."""
        if isinstance(values, dict) and quick.AUTO['id'] in values:
            values = dict(values)
            to = values.pop(quick.AUTO['id'])
            values.update({i: v if to else None for i, v in quick.AUTO['v'].items()})
        if not isinstance(values, dict) or not values or any(i not in quick.ALL or v is not None and not quick.fits(i, v) for i, v in values.items()):
            raise Problem(tr('This number does not work here.'))
        m, before = self._mod, self._mod.state()
        on, _ = self._quick_on()
        try:
            for i, v in values.items():
                s = quick.ALL[i]
                if v is None or v == s['std'] and v is not None and self._base is self._van or v is False:
                    self._quick_off(i)
                    continue
                self._puts(quick.plan(i, self._base, self._now, v))
                m.easy[i] = v
            if 'cap' in values and 'xp' in on and 'xp' not in values:     # the new levels cost as much more as the others
                self._puts(quick.plan('xp', self._base, self._now, on['xp']))
                m.easy['xp'] = on['xp']
        except Exception as e:
            m.back_to(before)
            self._rebuild()
            if isinstance(e, Problem):
                raise
            raise Problem(tr('This setting cannot be used with this version of the game.')) from None
        if m.state() != before:
            self._keep(before)
        return dict(self._done(), quick=self._quick())

    def _quick_off(self, i):
        m = self._mod
        self._puts(quick.back(i, self._base, self._now))
        m.easy.pop(i, None)

    @call
    def quick_look(self, i):
        """What a setting changes, value by value: [[table, row, name, what, before, now]]"""
        auto = i == quick.AUTO['id']
        if i not in quick.ALL and not auto:
            raise Lost(i)
        P = [x for j, v in quick.AUTO['v'].items() for x in quick.plan(j, self._base, self._now, v)] if auto \
            else quick.plan(i, self._base, self._now, self._quick_on()[0].get(i, quick.other(i)))
        out = []
        for s, k, p, _ in P[:SHOWN]:
            b, v = (value(D.rows(s).get(k) or {}, p) for D in (self._base, self._now))
            word = lambda x: None if x is GONE else self._shown({}, x) if not isinstance(x, dict) else None
            what = self._path_words(self._view, dict(s=s, k=k, p=p)) if p and k in self._now.rows(s) else ''
            f = next((f for f in self._look(s, k)['fields'] if f['p'] == p), {}) if p and k in self._now.rows(s) else {}
            if f.get('kind') == 'flags':
                n = f['options']
                word = lambda x: ', '.join(n[j] for j in range(len(n)) if (0 if x is GONE else x) >> j & 1) or '–'
            out.append([s, k, self._view.name(s, k), what, word(b), word(v)])
        return dict(rows=out, total=len(P), n=tr((quick.AUTO if auto else quick.ALL[i])['n']))

    # ---- the XP table
    @call
    def levels(self):
        """XP needed to reach each level (the first is level 1, which needs none), and for the levels of professions."""
        get = lambda D, k: [x['value'] for x in (D.rows('constant').get(k) or {}).get('values') or []]
        cap = lambda D: int(D.rows('constant')['MaxLevelLock']['value'])
        v, o = get(self._now, 'LevelXpValues'), get(self._base, 'LevelXpValues')
        return dict(xp=quick.more_levels(v, cap(self._now))[:cap(self._now)], base=o[:cap(self._base)], least=min(len(o), cap(self._base)),
                    most=quick.MOST_LEVEL, jobs=get(self._now, 'JobXpLevels'), jobs0=get(self._base, 'JobXpLevels'))

    @call
    def set_levels(self, xp, jobs):
        """The whole table. Its length is the highest level that a companion can reach."""
        m, before, B = self._mod, self._mod.state(), self._base.rows('constant')
        o, j = B['LevelXpValues']['values'], B['JobXpLevels']['values']
        least = min(len(o), int(B['MaxLevelLock']['value']))
        whole = lambda L: isinstance(L, list) and all(type(x) is int and 0 < x <= 1000000 for x in L)
        if not (whole(xp[1:]) and whole(jobs) and least <= len(xp) <= quick.MOST_LEVEL and len(jobs) == len(j)):
            raise Problem(tr('Only whole numbers from 1 to 1,000,000 work here.'))
        xp = [o[0]['value']] + xp[1:]
        V = [dict(value=x) for x in xp + [x['value'] for x in o[len(xp):]]]
        try:
            self._puts([(*quick.CAP, ['value'], len(xp)), (*quick.XP, ['values'], V)]
                       + [('constant', 'JobXpLevels', ['values', i, 'value'], x) for i, x in enumerate(jobs)])
        except (ValueError, KeyError):
            m.back_to(before)
            self._apply_all([quick.CAP, quick.XP, ('constant', 'JobXpLevels')])
            raise Problem(tr('This number does not work here.')) from None
        m.easy.pop('cap', None)
        if len(xp) != int(B['MaxLevelLock']['value']):
            m.easy['cap'] = len(xp)
        if m.state() != before:
            self._keep(before)
        return dict(self._done(), quick=self._quick())

    # ---- the starting groups
    def _start_name(self, k):
        x = self._now_texts(self._view.g.lang, starts.S, k).get('desc')
        return langs.shown(x) if x else self._now.rows(starts.S)[k].get('desc') or spaced(k)

    def _start_trouble(self, doc, T):
        x = starts.trouble(doc, T)
        return x and (tr(x[0], ', '.join(self._view.name('unitClass', c) for c in starts.shields(doc))) if x[1] else tr(x[0]))

    @call
    def starts(self):
        """Every starting group as it is now, and as it was before the changes."""
        D, B, out = self._now, self._base, []
        G = starts.groups(D)
        if not G:
            raise Problem(tr('This data has no starting groups.'))
        for k in G:
            P = D.rows(starts.S)[k].get('props') or {}
            now, was = [dict(team=starts.team(d, k), items=starts.items(d, k), open=not starts.locked(d, k)) for d in (D, B)]
            out.append(dict(now, k=k, n=self._start_name(k), was=was, dlc=spaced(P['feature']) if P.get('feature') else None,
                            texts=any(x['s'] == starts.S and x['k'] == k for x in self._mod.texts), trouble=self._start_trouble(D, now['team'])))
        name = lambda s: lambda i: [i, self._view.name(s, i)]
        T = [x for g in out for d in (g, g['was']) for x in d['team']]
        I = {x['item'] for g in out for d in (g, g['was']) for x in d['items']}
        cl = starts.classes(D)
        return dict(groups=out, classes=[*map(name('unitClass'), dict.fromkeys(cl + [x['cls'] for x in T]))], shields=starts.shields(D),
                    jobs=[*map(name('trait'), dict.fromkeys(starts.jobs(D) + [x['trait'] for x in T if x['trait']]))], horse=starts.HORSE, rider=self._view.name('unitClass', starts.RIDER),
                    names={i: self._start_item(i) for i in I}, notes={i: tr(x) for i, x in starts.NOTES.items()})

    def _start_item(self, k):
        n = self._view.name('item', k)
        return spaced(k) if '::' in n else n                 # some recipes: the game puts the name of the dish there

    @call
    def start_items(self):
        """What a group can begin with."""
        R = [[k, self._start_item(k)] for k, r in self._now.rows('item').items() 
             if k in starts.NOTES or (r.get('name') or isinstance(value(r, ['props', 'refItem']), str)) and value(r, ['props', 'hideInCheatMenu']) is not True]
        return dict(rows=sorted(R, key=lambda x: x[1].lower()))

    @call
    def start_check(self, team):
        return dict(trouble=self._start_trouble(self._now, self._start_team(team)))

    def _start_team(self, T):
        D = self._now
        ok = isinstance(T, list) and all(isinstance(x, dict) and x.get('cls') in D.rows('unitClass') and (x.get('trait') is None or x['trait'] in D.rows('trait')) for x in T)
        if not ok:
            raise Problem(tr('It takes four companions.'))
        return [dict(cls=x['cls'], trait=x.get('trait'), rider=x.get('rider') is True) if x['cls'] != starts.HORSE else dict(cls=x['cls'], trait=None, rider=False) for x in T]

    @call
    def set_starts(self, new):
        """new: {group: {team, items, open}}, or None for a group: everything of it as it was, its texts too. One step of the player."""
        m, before, D, G = self._mod, self._mod.state(), self._now, starts.groups(self._now)
        if not isinstance(new, dict) or not set(new) <= set(G):
            raise Problem(str(new))
        rows = {(s, i) for k in new for s, i in ((starts.S, k), (starts.P, G[k]))}
        try:
            for k, x in new.items():
                if x is None:
                    m.edits = [e for e in m.edits if (e['s'], e['k']) not in ((starts.S, k), (starts.P, G[k]))]
                    m.texts = [t for t in m.texts if (t['s'], t['k']) != (starts.S, k)]
                    self._apply_all({(starts.S, k), (starts.P, G[k])})
                    continue
                T = self._start_team(x['team'])
                if T != starts.team(D, k):
                    if bad := self._start_trouble(D, T):
                        raise Problem('%s: %s' % (self._start_name(k), bad))
                    self._put(starts.P, G[k], ['types'], starts.new_team(D, k, T))
                I = [dict(item=i['item'], count=i['count'], stolen=i.get('stolen') is True, hidden=i.get('hidden') is True) for i in x['items']]
                if any(i['item'] not in D.rows('item') or type(i['count']) is not int or not i['count'] or abs(i['count']) > starts.MOST for i in I):
                    raise Problem(tr('%s: give each thing a whole number that is not 0.', self._start_name(k)))
                if len({i['item'] for i in I}) != len(I):
                    raise Problem(tr('%s: the same thing is there twice.', self._start_name(k)))
                if I != starts.items(D, k):
                    old_ = {i['item']: i for i in starts.lines(D.rows(starts.S)[k], 'props', 'items')}
                    self._put(starts.S, k, ['props', 'items'], [dict(old_.get(i['item'], {}), **i) for i in I])
                if x['open'] is True and starts.locked(D, k):
                    self._put(starts.S, k, starts.LOCK, GONE)
                    m.texts = [t for t in m.texts if (t['s'], t['k'], t['f']) != (starts.S, k, '.'.join(starts.LOCK))]
                elif x['open'] is False and not starts.locked(D, k) and starts.locked(self._base, k):
                    m.edits = [e for e in m.edits if (e['s'], e['k'], e['p']) != (starts.S, k, starts.LOCK)]
                self._apply(starts.S, k)
        except (Problem, ValueError, KeyError, TypeError) as e:
            m.back_to(before)
            self._apply_all(rows)
            raise e if isinstance(e, Problem) else Problem(tr('This number does not work here.')) from None
        if m.state() != before:
            self._keep(before)
        return dict(self._done(), lists=self._lists())

    # ---- loot tables
    def _loot(self, k):
        """A loot table as the game draws from it: one line each time, by weight, together with the lines of the table it brings."""
        T, seen, all_ = self._now.rows('loot'), [], []
        t = k
        while t in T and t not in seen:
            seen.append(t)
            all_ += [(t, i, x) for i, x in enumerate(T[t].get('content') or [])]
            t = T[t].get('includes')
        total = sum(x.get('proba') or 0 for _, _, x in all_)
        out = []
        for t, i, x in all_:
            what = next((n for n in ('item', 'type', 'loot') if isinstance(x.get(n), str)), None)
            n = {'item': lambda: self._view.name('item', x['item']), 'loot': lambda: self._view.name('loot', x['loot']),
                 'type': lambda: self._view.name('itemType', x['type'])}[what]() if what else tr('Nothing')
            r = dict(i=i, what=what, to=x.get(what) if what else None, n=n, proba=x.get('proba') or 0,
                     pct=round(100 * (x.get('proba') or 0) / total, 3) if total else 0, min=x.get('min'), max=x.get('max'), rarity=x.get('rarity'),
                     only=bool(x.get('conds') or x.get('level')))
            out.append(dict(r, of=t) if t != k else r)
        users = [dict(m=i, n=self._map_words(c)['where'], t=tr('Chests')) for i, c in enumerate(self._mod.maps) if c['kind'] == 'chest' and c['loot'] == k]
        users += [dict(s=s, k=i, n=self._view.name(s, i), t=tr(TABLES[s]) if s in TABLES else tr('A group of enemies') if s == 'groupType' else spaced(s)) for s, i in cdb.users(self._now, 'loot', k)]
        c = self._now.column('loot@content', 'rarity')
        return dict(human=round(gear.human_now(self._now, k), 2), lines=out, chain=[[t, self._view.name('loot', t)] for t in seen[1:]], users=users[:40], used=len(users),
                    quality=[spaced(x) for x in cdb.kind_of(c)[1].split(',')])

    def _reach(self, k):
        """Every loot table that a loot table can end up drawing from, itself included."""
        T, out, todo = self._now.rows('loot'), set(), [k]
        while todo:
            t = todo.pop()
            if t in T and t not in out:
                out.add(t)
                todo += [x['loot'] for x in T[t].get('content') or [] if x.get('loot')] + ([T[t]['includes']] if T[t].get('includes') else [])
        return out

    @call
    def new_loot(self, name):
        """An empty loot table: for now it gives nothing."""
        k, _ = self._new_name('loot', name)
        self._add_new([dict(s='loot', k=k, src=list(self._now.rows('loot'))[-1], row=dict(id=k, content=[dict(proba=1)]))], [])
        return dict(self._done(self._detail('loot', k)), lists=self._lists(), k=k)

    @call
    def loot_choices(self, k, what):
        """What a new line of a loot table can give. loot: only tables that do not lead back to this one."""
        if k not in self._now.rows('loot') or what not in ('item', 'type', 'loot'):
            raise Lost(k)
        t = dict(item='item', type='itemType', loot='loot')[what]
        L = self._view.choices(t, ('loot', ['content'], what))
        return dict(rows=[r for r in L if what != 'loot' or k not in self._reach(r[0])], table=t)

    @call
    def loot_line(self, k, what, to=None):
        """A new line in a loot table: what: item | type | loot, or None for a line that gives nothing."""
        if k not in self._now.rows('loot') or what not in (None, 'item', 'type', 'loot'):
            raise Lost(k)
        if what and to not in self._now.rows(dict(item='item', type='itemType', loot='loot')[what]) or what == 'loot' and k in self._reach(to):
            raise Problem(tr('This table would end up drawing from itself.') if what == 'loot' else to)
        L = json.loads(json.dumps(self._now.rows('loot')[k].get('content') or []))
        if what and L == [{'proba': 1}] and any(n['s'] == 'loot' and n['k'] == k for n in self._mod.new):      # a table that was still empty
            L = []
        w = sorted(x['proba'] for x in L if x.get('proba'))
        L.append(dict(dict(proba=w[len(w) // 2] if w else 1), **({what: to, 'min': 1, 'max': 1} if what else {})))
        return self._change('loot', k, lambda: self._put('loot', k, ['content'], L))

    @call
    def loot_set(self, k, i, f, v):
        """A number of a line: proba, min, max or rarity. None takes it out."""
        L = self._now.rows('loot').get(k, {}).get('content') or []
        if f not in ('proba', 'min', 'max', 'rarity') or type(i) is not int or not 0 <= i < len(L) or f == 'proba' and v is None:
            raise Lost(k)
        if v is not None and (type(v) is not int or not 0 <= v <= 1000000):
            raise Problem(tr('Only whole numbers work here.'))
        x = dict(L[i], **{f: v})
        if f in ('min', 'max') and None not in (x.get('min'), x.get('max')) and x['min'] > x['max']:      # the other one follows
            x['min' if f == 'max' else 'max'] = v

        def go():
            for n in ('proba', 'min', 'max', 'rarity'):
                if x.get(n) != L[i].get(n):
                    try:
                        self._put('loot', k, ['content', i, n], GONE if x[n] is None else x[n])
                    except ValueError:
                        raise Problem(tr('This number does not work here.')) from None
        return self._change('loot', k, go)

    @call
    def loot_includes(self, k, to=None):
        """The table whose lines are drawn together with the ones of this table."""
        if k not in self._now.rows('loot') or to is not None and k in self._reach(to):
            raise Problem(tr('This table would end up drawing from itself.'))
        return self._change('loot', k, lambda: self._put('loot', k, ['includes'], GONE if to is None else to))

    @call
    def loot_places(self, k, where):
        """Where a loot table can be put: [[row, name, what it has now]]. Only what already has loot, so that nothing loses its own."""
        if where == 'class':
            R = [[c, self._view.name('unitClass', c), self._view.name('loot', r['props']['loot'])] for c, r in self._now.rows('unitClass').items()
                 if (r.get('props') or {}).get('loot') and r['props']['loot'] != k]
        elif where == 'group':
            R = [[g, self._view.name('groupType', g), ', '.join(self._view.name('loot', x['t']) for x in r['props']['loot'])]
                 for g, r in self._now.rows('groupType').items() if (r.get('props') or {}).get('loot') and all(x['t'] != k for x in r['props']['loot'])]
        elif where == 'chest':
            have = {c['where'] for c in self._mod.maps if c['kind'] == 'chest' and c['loot'] == k}
            n = self._index().chests
            R = [[r, self._view.name('region', r), tr('Chests: %s', x)] for r, x in n.items() if r and r not in have and 'all' not in have]
            R = ([] if 'all' in have else [['all', tr('Every chest of the game'), tr('Chests: %s', sum(n.values()))]]) + sorted(R, key=lambda x: x[1].lower())
            return dict(rows=R)
        elif where == 'loot':
            R = [[t, self._view.name('loot', t), ''] for t in self._now.rows('loot') if t not in self._reach(k)]
        else:
            raise Lost(where)
        return dict(rows=sorted(R, key=lambda x: x[1].lower()))

    @call
    def loot_use(self, k, where, to):
        """Puts a loot table in a group of enemies (drawn besides the ones it has), in a class (instead of its own) or in another table."""
        if where == 'chest':
            if k not in self._now.rows('loot') or to != 'all' and to not in self._index().chests:
                raise Lost(k)
            self._keep()
            self._mod.maps = [c for c in self._mod.maps if not (c['kind'] == 'chest' and c['loot'] == k and 'all' in (to, c['where']))]
            self._mod.maps.append(dict(kind='chest', where=to, loot=k))
            return self._done(self._detail('loot', k))
        if where == 'human':
            self._chance(to)
            if k not in self._now.rows('loot') or k in gear.HUMANS or any(h in self._reach(k) for h in gear.HUMANS):
                raise Problem(tr('This table would end up drawing from itself.'))
            before = self._mod.state()
            self._puts([('loot', t, ['content'], L) for t, L in gear.humans(self._base, self._now, k, to)])
            if self._mod.state() != before:
                self._keep(before)
            self._seen.pop(('loot', k), None)
            return self._done(self._detail('loot', k))
        if k not in self._now.rows('loot') or to not in self._now.rows(dict(group='groupType', loot='loot')[where] if where != 'class' else 'unitClass'):
            raise Lost(k)
        before = self._mod.state()
        s = {'class': 'unitClass', 'group': 'groupType', 'loot': 'loot'}[where]
        row = json.loads(json.dumps(self._now.rows(s)[to]))
        if where == 'loot' and to in self._reach(k):
            raise Problem(tr('This table would end up drawing from itself.'))
        if where != 'loot' and not (row.get('props') or {}).get('loot'):
            raise Lost(to)
        if where == 'loot':
            L = row.get('content') or []
            w = sorted(x['proba'] for x in L if x.get('proba'))
            self._put('loot', to, ['content'], L + [dict(proba=w[len(w) // 2] if w else 1, loot=k, min=1, max=1)])
        elif where == 'group':
            self._put('groupType', to, ['props', 'loot'], row['props']['loot'] + [dict(t=k)])
        else:
            self._put('unitClass', to, ['props', 'loot'], k)
        self._keep(before)
        self._seen.pop(('loot', k), None)
        return self._done(self._detail('loot', k))

    # ---- texts
    def _tongue(self, l):
        """The texts of a language as they are before your changes."""
        if l not in self._tongues:
            p = langs.path(l)
            self._tongues[l] = langs.Lang(self._mod.read(p) if p in self._mod.files else self._orig.read(p))
        return self._tongues[l]

    def _tongue_codes(self):
        return [l for l in langs.NAMES if langs.path(l) in self._orig.files]

    def _places(self, s, k):
        """The texts that a row has in some language."""
        out = dict.fromkeys(f for l in ('en', langs.BASE) if langs.path(l) in self._orig.files for f in self._tongue(l).texts(s, k))
        out.update(dict.fromkeys(x['f'] for x in self._mod.texts if x['s'] == s and x['k'] == k))
        if s == starts.S and not starts.locked(self._now, k):
            out.pop('.'.join(starts.LOCK), None)
        return list(out)

    def _text_fits(self, x):
        try:
            if x['s'] in ON_MAP:
                return x['l'] in self._tongue_codes() and any(c.get('kind') == 'group' and x['k'] in (c.get('id'), '%sNpc' % c.get('id')) for c in self._mod.maps) \
                    and all(langs.TAG.fullmatch(w) for w in x['f'].split('/')) and langs.sound(x['v'])
            return (x['s'] in TEXTED and x['l'] in self._tongue_codes() and x['k'] in self._base.rows(x['s'])
                    and all(langs.TAG.fullmatch(w) for w in x['f'].split('/')) and langs.sound(x['v']))
        except ValueError:
            return False

    def _borrowed(self, s, k):
        """The row whose texts the game shows for this one: some rows have none of their own."""
        P = self._now.rows(s)[k].get('props')
        i = P.get({'item': 'refItemLoca', 'skill': 'copyName', 'status': 'copyName'}.get(s)) if isinstance(P, dict) else None
        return i if isinstance(i, str) and i != k and i in self._now.rows(s) else None

    @call
    def texts(self, s, k):
        """Every text of a row in every language: v as it is now, b before your change."""
        if s not in TEXTED or k not in self._now.rows(s):
            raise Lost(k)
        places = self._places(s, k)
        have = {f for f in ('name', 'desc') if self._now.column(s, f)} if not self._borrowed(s, k) else set()
        places = [f for f in ('name', 'props.title', 'props.titleWoman', 'desc') if f in places or f in have] + \
                 [f for f in places if f not in ('name', 'props.title', 'props.titleWoman', 'desc')]
        mine = {(x['l'], x['f']): x['v'] for x in self._mod.texts if x['s'] == s and x['k'] == k}
        b, v = {}, {}
        for l in self._tongue_codes():
            t = self._tongue(l).texts(s, k)
            b[l] = {f: langs.shown(t.get(f, '')) for f in places}
            v[l] = {f: langs.shown(mine.get((l, f), t.get(f, ''))) for f in places}
        words = {'name': tr('Name'), 'desc': tr('Description'), 'props.title': tr('Title (men)'), 'props.titleWoman': tr('Title (women)'),
                 'levels/line0/desc': tr('Description of the upgraded skill')}
        if s == starts.S:
            words = {'desc': tr('Name of the group'), 'introText': tr('Story at the beginning'), '.'.join(starts.LOCK): tr('What it takes to unlock it')}
            words.update(('props.troopNames/line%d/name' % i, tr('Name of the company, idea %s', i + 1)) for i in range(20))
        r = self._borrowed(s, k)
        return dict(langs=[[l, langs.NAMES[l]] for l in b], fields=[dict(f=f, n=words.get(f) or spaced(f.split('.')[-1])) for f in places],
                    b=b, v=v, now=self._view.g.lang, like=dict(k=r, n=self._view.name(s, r)) if r else None)

    @call
    def set_texts(self, s, k, new):
        """new: {language: {place: text}}, only what the player changed."""
        if s not in TEXTED or k not in self._now.rows(s):
            raise Lost(k)
        places, before, odd = set(self._places(s, k)) | {'name', 'desc'}, self._mod.state(), set()
        X = self._mod.texts
        for l, d in new.items():
            if l not in self._tongue_codes():
                raise Lost(l)
            base = self._tongue(l).texts(s, k)
            for f, text in d.items():
                if f not in places:
                    raise Lost(f)
                if '/' in f and f not in base and not any(w['k'] == k and w['s'] == s for w in self._mod.new):
                    continue                                 # this language has no such text to change
                try:
                    raw = langs.written(text)
                except ValueError:
                    self._mod.back_to(before)
                    raise Problem(tr('%s: a code between < and > is not closed.', langs.NAMES[l])) from None
                X[:] = [x for x in X if not (x['s'] == s and x['k'] == k and x['f'] == f and x['l'] == l)]
                if langs.shown(raw) != langs.shown(base.get(f, '')):
                    X.append(dict(s=s, k=k, f=f, l=l, v=raw))
                    odd |= self._odd(s, k, raw, base.get(f, ''))
        if self._mod.state() != before:
            self._keep(before)
        self._apply(s, k)
        return dict(self._done(self._detail(s, k)), lists=self._lists(), odd=sorted(odd))

    def _odd(self, s, k, raw, was):
        """Codes in a text that the game does not know: it would show them as they are."""
        code = re.compile(r'\[\w+\]|::\w+::')
        if self._codes is None:
            self._codes = set(re.findall(r'\[\w+\]', self._tongue('en').t))
        row = self._now.rows(s)[k]
        P = row.get('props') if isinstance(row.get('props'), dict) else {}
        ok = self._codes | set(code.findall(was)) | {'::%s::' % x for x in list(P) + list(P.get('vars') or {})}
        for f in self._places(s, k):
            ok |= set(code.findall(self._tongue('en').texts(s, k).get(f, '')))
            ok |= {c for x in self._mod.new if x['s'] == s and x['k'] == k and x['src'] for c in code.findall(self._tongue('en').texts(s, x['src']).get(f, ''))}
        return set(code.findall(raw)) - ok

    # ---- a row of your own
    @call
    def copy_look(self, s, k):
        """What to tell before a row is duplicated."""
        if s not in COPIES or k not in self._now.rows(s):
            raise Lost(k)
        row, warn = self._now.rows(s)[k], []
        P = row.get('props') if isinstance(row.get('props'), dict) else {}
        plain = not (str(row.get('script') or '').strip() or row.get('attributes') or row.get('minDmg') or row.get('maxDmg')
                     or any(P.get(x) for x in ('bonuses', 'attributes', 'skills', 'copyScript', 'tooltipStatus')))
        if s in ('skill', 'status') and plain:
            warn.append(tr('What this one does is not in the data: the game knows it by its own name. A copy may have the text and do nothing.'))
        if s == 'counter':
            warn.append(tr('The game does not count anything for a new title, so nobody earns it by playing: only a save editor can give it.'))
        if s == 'unitClass' and self._playable(row):
            warn.append(tr('Companions can have this class. The copy is an enemy: it knows every skill of the class from the start, and is not offered to your company.'))
        if s == 'unitClass' and not row.get('equipment'):
            warn.append(tr('This class has no weapon or armour of its own: companions choose theirs. Give the copy some after you create it, or it fights with bare hands.'))
        if s == 'groupType':
            warn.append(tr('The new faction gets a list of fighters of its own. It does not walk the map until you put it there.'))
        return dict(n=self._view.name(s, k), warn=warn, champion=s == 'unitClass' and not self._flag_of(row, 'IsChampion'))

    @call
    def copy(self, s, k, name, item=None, champion=False):
        """A new row made from another one, with its texts in every language. craft: item is what the new recipe makes. A class
        becomes an enemy, or one of the game's champions; a faction gets its own list of fighters."""
        if s not in COPIES or k not in self._now.rows(s):
            raise Lost(k)
        row = json.loads(json.dumps(self._now.rows(s)[k]))
        m = self._mod
        texts, more = [], []
        if s == 'craft':
            if item not in self._now.rows('item'):
                raise Problem(tr('Pick what the recipe makes.'))
            row['item'] = item
            base, i = '%s~%s' % (item, row.get('tool') or ''), 2
            i_k = base
            while i_k in self._now.rows('craft'):
                i_k, i = '%s~%d' % (base, i), i + 1
        else:
            i_k, raw = self._new_name(s, name)
            src = self._borrowed(s, k) or k
            P = row.get('props') if isinstance(row.get('props'), dict) else {}
            for x in ('refItemLoca', 'copyName'):            # it would show the name of the other one
                if x in P and not (x == 'copyName' and s == 'item'):
                    del P[x]
            desc = P.pop('copyDesc', None) if isinstance(P.get('copyDesc'), str) else None
            row['id'] = i_k
            if s == 'unitClass':
                self._enemy(row, champion)
            elif s == 'groupType':
                for x in ('tavern', 'hunt', 'huntTracks', 'regions'):      # guests, hunts and places of the other one
                    P.pop(x, None)
                if P.get('pattern') in self._now.rows('unitPattern') and i_k not in self._now.rows('unitPattern'):
                    more.append(dict(s='unitPattern', k=i_k, src=P['pattern'], row=dict(json.loads(json.dumps(self._now.rows('unitPattern')[P['pattern']])), id=i_k)))
                    P['pattern'] = i_k
            for l in self._tongue_codes() if s in TEXTED else ():
                t = self._now_texts(l, s, src)
                if desc and 'desc' not in t:
                    t.update({f: x for f, x in self._now_texts(l, s, desc).items() if f == 'desc'})
                t['name'] = raw
                for f in ('namePlural', 'props.title', 'props.titleWoman'):
                    if f in t:
                        t[f] = raw
                texts += [dict(s=s, k=i_k, f=f, l=l, v=x) for f, x in t.items()]
        self._add_new(more + [dict(s=s, k=i_k, src=k, row=row)], texts)
        return dict(self._done(self._detail(s, i_k)), lists=self._lists(), k=i_k)

    def _free_key(self, s, base):
        k, i, taken = base, 2, {x.lower() for x in self._now.rows(s)}
        while k.lower() in taken:
            k, i = '%s%d' % (base, i), i + 1
        return k

    def _new_name(self, s, name):
        """(the key, the name as the files have it) of a new row."""
        name = re.sub(r'\s+', ' ', str(name or '')).strip()
        if not name or len(name) > 80:
            raise Problem(tr('Give it a name.'))
        try:
            raw = langs.written(name)
        except ValueError:
            raise Problem(tr('Give it a name.')) from None
        base = ''.join(w[:1].upper() + w[1:] for w in re.findall(r'[A-Za-z0-9]+', unaccent(name)))[:40]
        return self._free_key(s, base if re.match(r'[A-Za-z]', base) else 'My%s%s' % (s[:1].upper() + s[1:], base)), raw

    def _add_new(self, rows, texts):
        """New rows with their texts, as one step; none of them when one does not fit the tables of the game."""
        m = self._mod
        before = m.state()
        m.new += rows
        m.texts += texts
        self._rebuild()
        have = {(w['s'], w['k']) for w in m.new}
        if any((w['s'], w['k']) not in have for w in rows):
            m.back_to(before)
            self._rebuild()
            raise Problem(tr('This one cannot be duplicated.'))
        self._keep(before)

    # ---- variations of weapons and armour
    def _own(self):
        return [w['k'] for w in self._mod.new if w['s'] == 'item']

    @call
    def vary_look(self, keys):
        """What the picked items can still get, and how many variations each choice makes: the interface counts them."""
        keys, now, V = self._many('item', keys), self._now, self._view
        P, own = vary.pools(self._van), self._own()
        items, attrs, skills = [], {}, {}
        for k in keys:
            A, S = vary.choices(now, self._van, P, k)
            for a in A:
                attrs.setdefault(a, V.link('attribute', a))
            for p, s in S:
                skills.setdefault(s, dict(k=s, n=V.name('skill', s), of=', '.join(dict.fromkeys(V.name('item', i) for i in P[vary.FAMILY[now.rows('item')[k]['type']]][1][p, s][:3])), mine=False))
            if vary.fits(now.rows('item')[k]):
                items.append(dict(k=k, a=A, s=[s for _, s in S]))
        mine = {vary.props(now.rows('item')[k]).get(p) for k in keys for p in ('skill', 'passiveSkill')}
        for s in skills.values():
            s['mine'] = s['k'] in mine
        return dict(items=items, attrs=sorted(attrs.items(), key=lambda x: x[1].lower()), skills=sorted(skills.values(), key=lambda s: (not s['mine'], s['n'].lower())),
                    no=[V.name('item', k) for k in keys if not vary.fits(now.rows('item')[k])], n=V.name('item', keys[0]) if len(keys) == 1 else '',
                    have=sum(len(vary.of(now, k, own)) for k in keys), used=vary.givers(now, {i['k'] for i in items}), most=vary.MOST)

    @call
    def vary(self, keys, attrs, skills, random=False, table=None):
        """Makes the variations. Every loot table that gives one of the items by name then draws between it and its variations.
        random: they are also in what the game draws by kind; table: the name of a new loot table with all of them."""
        keys = self._many('item', keys)
        if not isinstance(attrs, list) or not isinstance(skills, list):
            raise Problem('vary')
        made = vary.rows(self._now, self._van, keys, attrs, skills, bool(random))
        total = sum(len(L) for _, L in made)
        if not total:
            raise Problem(tr('Pick at least one attribute or skill.'))
        if total > vary.MOST:
            raise Problem(tr('That is too many at once: up to %s.', vary.MOST))
        now, m, before = self._now, self._mod, self._mod.state()
        T, last = now.rows('loot'), [t for t in now.rows('loot') if not t.startswith(vary.VAR)][-1]
        rows, small = [], {}
        for k, L in made:
            rows += [dict(s='item', k=r['id'], src=k, row=r) for r in L[::-1]]
            line = lambda i: dict(proba=1, item=i, min=1, max=1)
            t = vary.VAR + k
            if t in T:                                       # more of them for one that has some
                small[t] = (T[t].get('content') or []) + [line(r['id']) for r in L]
            else:
                rows.append(dict(s='loot', k=t, src=last, row=dict(id=t, content=[line(i) for i in [k] + [r['id'] for r in L]])))
        key = None
        if table is not None:
            key, _ = self._new_name('loot', table)
            rows.append(dict(s='loot', k=key, src=last, row=dict(id=key, content=[dict(proba=1, loot=vary.VAR + k, min=1, max=1) for k, _ in made])))
        self._add_new(rows, [])
        try:
            K = {k for k, _ in made}
            self._puts([('loot', t, ['content'], L) for t, L in small.items()]
                       + [('loot', t, ['content'], vary.swap(self._now.rows('loot')[t]['content'], K, True)) for t in vary.tables(self._now, K)])
        except Exception:
            self._undo.pop()
            m.back_to(before)
            self._rebuild()
            raise Problem(tr('This one cannot be duplicated.')) from None
        return dict(self._done(self._detail('loot', key) if key else None), lists=self._lists(), count=total, k=key)

    def _loot_lines(self, fn, which=lambda t: True):
        """The lines of loot tables go through fn, also in the tables that the mod brings."""
        for w in self._mod.new:
            if w['s'] == 'loot' and which(w['k']):
                w['row']['content'] = fn(w['row'].get('content') or [])
        L = [(t, r.get('content') or []) for t, r in self._now.rows('loot').items() if which(t)]
        self._puts([('loot', t, ['content'], fn(x)) for t, x in L if fn(x) != x])

    @call
    def vary_off(self, keys):
        """Takes the variations of the picked items out again; the loot tables give the items themselves, as before."""
        keys, m, own = self._many('item', keys), self._mod, self._own()
        gone = {('item', i) for k in keys for i in vary.of(self._now, k, own)}
        gone |= {('loot', w['k']) for w in m.new if w['s'] == 'loot' and w['k'] in {vary.VAR + k for k in keys + [i for _, i in gone]}}
        if not gone:
            raise Problem(tr('Nothing to take out.'))
        before = m.state()
        at = next((c for c in m.maps if any(isinstance(v, str) and (s, v) in gone for v in c.values() for s in ('item', 'loot'))), None)
        if at:
            raise Problem(tr('%s still uses it. Change that first, then take this out.', self._map_words(at)['where']))
        try:
            self._loot_lines(lambda L: vary.swap(L, set(keys), False), lambda t: ('loot', t) not in gone)
            m.new, m.edits, m.texts = [[e for e in L if (e['s'], e['k']) not in gone] for L in (m.new, m.edits, m.texts)]
            left = len(m.new)
            self._rebuild()
            lost = cdb.lost_refs(self._now) & gone
            if lost or len(m.new) != left:
                m.back_to(before)
                self._rebuild()
                raise Problem(self._still([q for q in cdb.users(self._now, *next(iter(lost or gone))) if q not in gone]))
            self._puts([(e['s'], e['k'], e['p'], new(e)) for e in list(m.edits) if e['s'] == 'loot'])       # what is as in the game again
        except (ValueError, KeyError, TypeError, IndexError):
            m.back_to(before)
            self._rebuild()
            raise Problem(tr('This one cannot be taken out.')) from None
        self._keep(before)
        return dict(self._done(), lists=self._lists(), count=sum(s == 'item' for s, _ in gone))

    # ---- recipes and a loot table for many items
    @call
    def recipes_look(self, keys):
        """How many of the items would get a recipe, which ones cannot, and how many made here are there."""
        keys = self._many('item', keys)
        new, have, none = gear.recipes(self._now, keys)
        mine = [w for w in self._mod.new if w.get('by') == gear.MADE and w['row'].get('item') in keys]
        return dict(new=len(new), have=len(have) - len(mine), mine=len(mine), none=len(none), no=[self._view.name('item', k) for k in none[:5]])

    @call
    def recipes(self, keys, on=True):
        """A recipe for every one of the items that has none; on=False: takes out the ones made here."""
        keys, m, before = self._many('item', keys), self._mod, self._mod.state()
        if on:
            new, _, _ = gear.recipes(self._now, keys)
            m.new += new
        else:
            gone = {w['k'] for w in m.new if w.get('by') == gear.MADE and w['row'].get('item') in keys}
            new, m.new = gone, [w for w in m.new if not (w['s'] == 'craft' and w['k'] in gone)]
            m.edits = [e for e in m.edits if not (e['s'] == 'craft' and e['k'] in gone)]
        if not new:
            raise Problem(tr('Nothing to change.'))
        was = len(m.new)
        self._rebuild()
        if len(m.new) != was:
            m.back_to(before)
            self._rebuild()
            raise Problem(tr('This one cannot be duplicated.'))
        self._keep(before)
        return dict(self._done(), lists=self._lists(), count=len(new))

    @call
    def gear_table(self, keys, name, chance=0):
        """A new loot table with the items. chance: how often, in %, human enemies give one of them."""
        keys = self._many('item', keys)
        self._chance(chance)
        k, _ = self._new_name('loot', name)
        self._add_new([dict(s='loot', k=k, src=[t for t in self._now.rows('loot') if not t.startswith(vary.VAR)][-1], row=dict(id=k, content=gear.lines(self._now, keys)))], [])
        if chance:
            self._puts([('loot', t, ['content'], L) for t, L in gear.humans(self._base, self._now, k, chance)])
        return dict(self._done(self._detail('loot', k)), lists=self._lists(), k=k)

    @staticmethod
    def _chance(x):
        if not isinstance(x, (int, float)) or isinstance(x, bool) or not 0 <= x <= 50 or 0 < x < .01:
            raise Problem(tr('The chance goes from 0.01% to 50%.'))

    # ---- something new from effects
    @call
    def effects(self):
        """What a skill or a trait can be put together from: [{t: when, rows: [{s, k, n, d, up}]}]. up: the text of the upgraded one."""
        out = []
        for i, (t, ks) in enumerate(effects.MOMENTS + [effects.ATTRIBUTES]):
            s, rows = 'trait' if i == len(effects.MOMENTS) else 'skill', []
            for k in ks.split():
                if effects.load(self._van, s, k):
                    d = self._look_text(s, k, 'desc')
                    up = self._look_text(s, k, 'levels/line0/desc') if effects.load(self._van, s, k, 2) else ''
                    if d:
                        rows.append(dict(s=s, k=k, n=self._orig_text(s, k, 'name'), d=d, up=up))
            if rows:
                out.append(dict(t=tr(t), rows=rows))
        pics = {}                                            # every picture once, with the names of the skills that have it
        for r in self._lists()['cats']['skill']:
            i = (self._van.rows('skill').get(r['k']) or {}).get('icon')
            if i and r.get('i') and not r.get('q'):
                n = pics.setdefault((i.get('file'), i.get('x'), i.get('y'), i.get('size')), [r['k'], []])[1]
                if r['n'] not in n:
                    n.append(r['n'])
        return dict(groups=out, most=effects.MOST, pics=[[k, ' · '.join(n)] for k, n in pics.values()])

    def _orig_text(self, s, k, f):
        return langs.shown(self._tongue(self._view.g.lang).texts(s, k).get(f, '') or self._tongue('en').texts(s, k).get(f, ''))

    def _look_text(self, s, k, f):
        """A text of an effect in words, with its numbers in it."""
        row = self._van.rows(s)[k]
        up = f.startswith('levels')
        P = row.get('props') or {}
        V = {**(P.get('vars') or {}), **(((row['levels'][0].get('props') or {}).get('vars') or {}) if up else {})}
        t = self._orig_text(s, k, f)
        for a in P.get('attributes') or [] if s == 'trait' else []:
            t = effects.CODE.sub(lambda m: '%g%s' % (abs(a['value']), '%' if 'percent' in m[1] else ''), t)
        t = effects.CODE.sub(lambda m: str(V.get(m[1], V.get(m[1][8:], m[0]))) + ('%' if m[1] not in V and m[1][8:] in V else ''), t)
        return self._view._words(s, k, t)

    @call
    def compose(self, s, name, picks, icon=None, born=False):
        """A new passive skill or a new trait that does everything in picks: [[table, row, level]]. icon: the skill whose picture it
        gets. born: new recruits can have the trait. A trait with scripts gets a skill of its own, without a name, as in the game."""
        picks = [tuple(x) for x in picks]
        known = {('trait' if L is effects.ATTRIBUTES else 'skill', k) for L in effects.MOMENTS + [effects.ATTRIBUTES] for k in L[1].split()}
        if s not in ('skill', 'trait') or not picks or len(picks) > effects.MOST or len({x[:2] for x in picks}) < len(picks) \
                or any(len(x) != 3 or x[:2] not in known for x in picks):
            raise Problem(tr('Pick at least one effect, and up to %s.', effects.MOST))
        parts = [effects.load(self._van, *x) for x in picks]
        if None in parts:
            raise Problem(tr('This effect cannot be used with this version of the game.'))
        if c := effects.clash(parts):
            raise Problem(tr('%s and %s give the same status and would take it away from each other. Use only one of them.',
                             *[self._orig_text(*picks[i][:2], 'name') for i in sorted(c)]))
        i_k, raw = self._new_name(s, name)
        made, names, at = effects.join(parts)
        P, told, texts, rows = made['props'], {}, [], []
        for l in self._tongue_codes():
            L = []
            for (t, k, level), new, i, part in zip(picks, names, at, parts):
                f = 'levels/line0/desc' if level == 2 else 'desc'
                x = self._tongue(l).texts(t, k).get(f) or self._tongue('en').texts(t, k).get(f, '')
                x = effects.text_of_attribute(x, i, s == 'trait') if t == 'trait' else effects.text(x, new)
                L.append(effects.for_trait(x) if s == 'trait' and t == 'skill' else x)
            told[l] = '<br/><br/>'.join(re.sub(r'^(?:\s|<br\s*/>)+|(?:\s|<br\s*/>)+$', '', x) for x in L)
            texts += [dict(s=s, k=i_k, f='name', l=l, v=raw), dict(s=s, k=i_k, f='desc', l=l, v=told[l])]
        fr = dict(name=langs.in_data(raw), desc=langs.in_data(told[langs.BASE]))
        skills = self._van.rows('skill')

        def skill(key, name, desc, props):
            row = dict(id=key, name=name, desc=desc, mode=2, range={}, props=props, script=made['script'], notes='', done=1, iconeDone=True)
            look = next((x for x in [icon, *[k for t, k, _ in picks if t == 'skill'], 'Cannibalism'] if x in skills and skills[x].get('icon')), None)
            if look:
                row['icon'] = json.loads(json.dumps(skills[look]['icon']))
            return dict(s='skill', k=key, src='CannibalismGhost' if 'CannibalismGhost' in skills else list(skills)[-1], row=row)
        if s == 'skill':
            rows.append(skill(i_k, fr['name'], fr['desc'], P))
        else:
            A, V = P.pop('attributes', []), dict(P.get('vars') or {})
            V.update({'a%d' % (i + 1): abs(a['value']) for i, a in enumerate(A) if i})
            T = {}
            if made['script']:
                rows.append(skill(self._free_key('skill', 'Trait' + i_k), '', '', P))
                T['skill'] = rows[0]['k']
            T.update({**({'attributes': A} if A else {}), **({'vars': V} if V else {}), **({'personality': 0} if born else {})})
            keys = list(self._van.rows('trait'))
            marks = [x.get('id') for x in self._van.sheets['trait'].get('separators') or [] if not x.get('level')]
            # recruits draw from the first group of the table; the group of GreatVitality is only given by something
            first = keys[keys.index(marks[1]) - 1] if len(marks) > 1 and marks[1] in keys else None
            if born and not first:
                raise Problem(tr('This effect cannot be used with this version of the game.'))
            rows.append(dict(s='trait', k=i_k, src=first if born else 'GreatVitality' if 'GreatVitality' in keys else keys[-1],
                             row=dict(id=i_k, name=fr['name'], desc=fr['desc'], props=T, done=True)))
        self._add_new(rows, texts)
        return dict(self._done(self._detail(s, i_k)), lists=self._lists(), k=i_k)

    def _now_texts(self, l, s, k):
        t = dict(self._tongue(l).texts(s, k))
        t.update({x['f']: x['v'] for x in self._mod.texts if x['s'] == s and x['k'] == k and x['l'] == l})
        return t

    # ---- mods
    @call
    def new_mod(self, name):
        if not mods.clean_name(name):
            raise Problem(tr('Give the mod a name.'))
        self._mod = mods.Mod(self._home, mods.free_name(self._home, name))
        self._mod.game, self._undo, self._redo, self._news = self._sig, [], [], []
        self._rebuild()
        return dict(self._done(), lists=self._lists())

    @call
    def open_mod(self, name):
        if name not in mods.names(self._home):
            raise Problem(tr('This mod is no longer there.'))
        try:
            self._open(name)
        except OSError:
            raise
        except Exception:
            raise Problem(tr('The files of this mod are damaged.')) from None
        return dict(state=self._state(), lists=self._lists())

    def _named(self, name):
        if name != self._mod.name and name not in mods.names(self._home):
            raise Problem(tr('This mod is no longer there.'))
        if name == self._mod.name:
            self._mod.save()                                 # a mod that nothing was done in yet has no folder

    @call
    def rename_mod(self, name, to):
        self._named(name)
        to = mods.clean_name(to)
        if not to:
            raise Problem(tr('Give the mod a name.'))
        if to != name:
            if to.lower() != name.lower() and mods.free_name(self._home, to) != to:
                raise Problem(tr('There is a mod with this name already.'))
            mods.move(self._home, name, to)
            if name == self._mod.name:
                self._mod.rename(to)
                self._setting(mod=to)
        return dict(state=self._state(), name=to)

    @call
    def copy_mod(self, name):
        self._named(name)
        to = mods.free_name(self._home, name)
        shutil.copytree(os.path.join(self._home, 'Mods', name), os.path.join(self._home, 'Mods', to))
        return dict(state=self._state(), name=to)

    @call
    def remove_mod(self, name):
        """The mod goes to the Removed folder. When it is the open one, the next one opens, or a new one."""
        self._named(name)
        at, here = mods.remove(self._home, name), name == self._mod.name
        if here:
            self._first_mod()
        return dict(state=self._state(), at=at, **({'lists': self._lists()} if here else {}))

    @call
    def return_mod(self, at):
        return dict(name=mods.give_back(self._home, at), state=self._state())

    @call
    def import_pak(self, path=None):
        """A res1.pak as a new mod of yours, with every change on its own. 1: the one in the game folder.
        It has to be whole and for this version of the game; anything else is turned down, always with the same words."""
        if path == 1:
            path = mods.res_path(self._game)
        path = path or self._dialog('pak', self._game)
        if not path:
            return dict(path=None)
        kept = self._mod, self._undo, self._redo, self._news
        try:
            p = pak.Pak(path)
            if not p.files or len(p.files) > len(self._orig.files) * .5:                   # a whole res.pak
                raise ValueError(path)
            files = {n: tidy(n, p.read(n)) for n in p.files}
            for n, b in files.items():
                self._check(n, b)
            doc = cdb.Doc(cdb.loads(files.pop(CDB))) if CDB in files else None
            if doc and (other_version(self._van, doc) or cdb.lost_refs(doc) - self._van_lost() or cdb.wrong(self._van, doc)):
                raise ValueError(CDB)
            name = os.path.splitext(os.path.basename(path))[0]
            if re.fullmatch(r'res\d*', name) and os.path.normcase(os.path.dirname(path)) != os.path.normcase(self._game):
                name = os.path.basename(os.path.dirname(path)) or name
            m = mods.Mod(self._home, mods.free_name(self._home, name))
            fresh = not os.path.exists(m.dir)
            m.game, self._mod, self._undo, self._redo, self._news = self._sig, m, [], [], []
            m.add_all(files)
            self._rebuild()
            if doc and cdb.diff(self._van, doc) and not self._absorb_all(doc):              # too much, or too unusual, for single changes
                m.add(CDB, cdb.dumps(doc.d))
                self._rebuild()
            out = dict(self._done(), lists=self._lists(), path=path)
        except Unsaved:
            if fresh:
                shutil.rmtree(m.dir, ignore_errors=True)
            raise
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, struct.error, zlib.error, pak.PakError, cdb.Mistake, Problem, RecursionError, MemoryError):
            if self._mod is not kept[0]:
                if fresh:                                    # what it had already copied
                    shutil.rmtree(m.dir, ignore_errors=True)
                self._mod, self._undo, self._redo, self._news = kept
                self._rebuild()
            raise Problem(tr('This file is not compatible with the Wartales Modding Tool, or it is damaged. The tool only opens a res1.pak '
                             'made for the version of the game that you have.')) from None
        return out

    def _take_cdb(self, b):
        """A data.cdb becomes the one of the mod. Returns whether it went in as single changes."""
        doc, m = cdb.Doc(cdb.loads(b)), self._mod
        m.files.pop(CDB, None)
        m.edits, m.new, m.easy = [], [], {}
        self._rebuild()
        ok = self._absorb_all(doc)
        if not ok:
            m.edits = []
            m.add(CDB, cdb.dumps(doc.d))
        if other_version(self._van, doc):
            self._news.append(tr('This mod looks like it was made for another version of Wartales. It could bring old data back.'))
        return ok

    def _absorb_all(self, doc):
        """A whole data.cdb as changes and new rows of the mod. What the tool cannot change by itself stays in a data.cdb of the mod,
        with the changes on top of it. Only when all of it together gives the very same data."""
        d, m = cdb.diff(self._van, doc), self._mod
        if len(d) > MANY or any(x['what'] == 'table' for x in d):
            return False
        before, new, place = m.state(), {(x['s'], x['k']) for x in d if x['what'] == 'added' and x['s'] in MINE and x['s'] != 'craft'}, {}
        for s in dict.fromkeys(s for s, _ in new):
            last = ''
            for k in doc.rows(s):
                place[s, k], last = last, k
        L = [(x['s'], x['k'], x['p'], GONE if x['n'] is None else x['n'], x) for x in d if x['what'] not in ('added', 'removed')]

        def go(L, strict):
            m.new = [dict(s=s, k=k, src=at, row=json.loads(json.dumps(doc.rows(s)[k]))) for (s, k), at in place.items() if (s, k) in new]
            m.edits = []
            self._rebuild()
            return {id(x) for x in self._puts(L, strict)}
        try:
            bad = go(L, False)
            new = {(w['s'], w['k']) for w in m.new}
            if bad or len(new) < sum(x['what'] in ('added', 'removed') for x in d):
                rest = doc.copy()
                L = [x for x in L if id(x[4]) not in bad]
                for s, k, p, _, x in L:
                    o = value(self._van.rows(s)[k], p)
                    cdb.put_at(rest.rows(s)[k], p, o if o is GONE else json.loads(json.dumps(o)))
                for s in {s for s, _ in new}:
                    out = {id(rest.rows(s)[k]) for z, k in new if z == s}
                    rest.sheets[s]['lines'] = [r for r in rest.sheets[s]['lines'] if id(r) not in out]
                    rest._rows.pop(s, None)
                m.add(CDB, cdb.dumps(rest.d))
                go(L, True)
            if len(m.new) == len(new) and (m.new or m.edits) and not cdb.diff(self._now, doc):
                return True
        except (Problem, ValueError, KeyError, TypeError, IndexError):
            pass
        m.back_to(before)
        self._rebuild()
        return False

    def _absorb(self, d):
        """Takes differences in as changes of the mod: all of them or none."""
        before = self._mod.state()
        if all(x['p'] and (x['what'] in ('value', 'list') or x['s'] == 'unitClass' and x['p'] == cdb.MODEL) for x in d):
            try:
                for x in d:
                    v = GONE if x['n'] is None else x['n']
                    self._put(x['s'], x['k'], x['p'], v)
                    if not same(value(self._now.rows(x['s'])[x['k']], x['p']), v):
                        raise ValueError(x)
                return True
            except (Problem, ValueError, KeyError, TypeError, IndexError):
                self._mod.back_to(before)
                for s, k in {(x['s'], x['k']) for x in d}:
                    if s in self._base.sheets and k in self._base.rows(s):
                        self._apply(s, k)
        return False

    def _cdb_now(self):
        """The data.cdb with every change in it, or None when nothing changed."""
        m = self._mod
        if m.edits or m.new or CDB in m.files or any(x['l'] == langs.BASE and x['s'] not in ON_MAP for x in m.texts):
            return cdb.dumps(self._now.d)
        return None

    def _lang_files(self):
        """{path: bytes} of the text files with your texts in them. A starting group that is open from the start loses the text of its
        condition there too: the game would put it back in the data, and with it the group would be locked again."""
        free = [e['k'] for e in self._mod.edits if e['s'] == starts.S and e['p'] == starts.LOCK and 'v' not in e]
        key = json.dumps([self._mod.texts, [[w['s'], w['k'], w['src']] for w in self._mod.new], free])
        if self._built and self._built[0] == key:
            return self._built[1]
        out, src = {}, {(w['s'], w['k']): w['src'] for w in self._mod.new}
        for l in self._tongue_codes() if free else dict.fromkeys(x['l'] for x in self._mod.texts):
            f, tables = langs.Lang(self._tongue(l).bytes()), {}
            for x in self._mod.texts:
                if x['l'] == l:
                    tables.setdefault(x['s'], {}).setdefault(x['k'], ({}, src.get((x['s'], x['k']))))[0][x['f']] = x['v']
            for s, rows in tables.items():
                f.set(s, rows)
            for k in free:
                f.drop(starts.S, k, '.'.join(starts.LOCK))
            b = f.bytes()
            self._check(langs.path(l), b)
            out[langs.path(l)] = b
        self._built = key, out
        return out

    def _check(self, path, data):
        """check_file, once for the same content."""
        key = path.lower(), hashlib.sha256(data).digest() if isinstance(data, bytes) else None
        if key[1] is None or key not in self._fine:
            check_file(path, data)
            self._fine.add(key)

    def _build(self):
        """{path: bytes} that goes into the pak: only what differs from the game. Kept until the mod changes."""
        key = self._mod.name, self._mod.state()
        if self._made and self._made[0] == key:
            return dict(self._made[1])
        out = {p: self._mod.read(p) for p in self._mod.files if p != CDB}
        b = self._cdb_now()
        if b:
            out[CDB] = b
        out.update(self._lang_files())
        out.update(self._notice_files())
        out.update(self._map_files(out))
        out = {p: b for p, b in out.items() if p not in self._orig.files or self._orig.files[p][1] != len(b) or self._orig.read(p) != b}
        self._made = key, out
        return dict(out)

    # ---- create, install
    @staticmethod
    def _only_icons(names):
        return ICONS in names and all(n == ICONS or ICON.fullmatch(n) for n in names)

    def _back(self):
        """Whether res2.pak is the only other mod file and has nothing but the Character Editor's icons: without a res1.pak it can take its place."""
        o = mods.others(self._game)
        try:
            return len(o) == 1 and o[0][0] == 2 and self._only_icons(pak.Pak(o[0][1]).files)
        except (pak.PakError, OSError):
            return False

    def _ingame(self):
        """The res1.pak in the game folder, or None, and what can be put back. icons: it is the Character Editor's own file.
        others: res2.pak and up, which the game only reads when there is a res1.pak. back: they are just those icons."""
        p, one = mods.res_path(self._game), None
        if os.path.isfile(p):
            try:
                k = pak.Pak(p)
                one = dict(name='res1.pak', files=len(k.files), cdb=CDB in k.files, size=k.size, icons=self._only_icons(k.files))
            except (pak.PakError, OSError):
                one = dict(name='res1.pak', files=None, cdb=False, size=0, icons=False)
            one['moves'] = one['icons'] and not mods.others(self._game)          # it can make room without anything being lost
        return dict(one=one, others=[os.path.basename(p) for _, p in mods.others(self._game)], back=self._back(), backups=mods.backups(self._home)[:20])

    def _swap_in(self, tmp, path, here=True):
        """A finished file takes its place. What was in the game folder goes to Backups; the Character Editor's icons, when they are
        all that res1.pak has, become res2.pak, where the game and the editor find them too. Returns (name in Backups, new name)."""
        if not here or not os.path.exists(path):
            os.replace(tmp, path)
            return None, None
        if os.path.normcase(os.path.basename(path)) == 'res1.pak' and self._ingame()['one']['moves']:
            to = os.path.join(self._game, 'res2.pak')
            os.rename(path, to)
            try:
                os.replace(tmp, path)
            except OSError:
                os.rename(to, path)
                raise
            return None, 'res2.pak'
        kept = mods.aside(self._home, path, False)
        os.replace(tmp, path)
        return kept, None

    def _asks(self, path):
        """Whether something would be lost from the game folder."""
        return os.path.exists(path) and not (os.path.normcase(os.path.basename(path)) == 'res1.pak' and self._ingame()['one']['moves'])

    def _van_lost(self):
        """What the game's own data points to and does not have."""
        if not self._lost or self._lost[0] is not self._van:
            self._lost = self._van, cdb.lost_refs(self._van)
        return self._lost[1]

    def _review(self, files):
        key = self._made[0], i18n.current(), self._astray
        if not self._warned or self._warned[0] != key:
            self._warned = key, self._warnings(files)
        return dict(warn=self._warned[1], files=[[n, len(b) if isinstance(b, bytes) else b[0].files[b[1]][1]] for n, b in sorted(files.items())],
                    clash=[os.path.basename(p) for _, p in mods.others(self._game) if self._shares(p, files)], ingame=self._ingame())

    def _warnings(self, files):
        warn = []
        if CDB in files:
            doc = cdb.Doc(cdb.loads(files[CDB]))
            if other_version(self._van, doc):
                warn.append(tr('The data.cdb looks like it is from another version of Wartales. It could bring old data back and break your game.'))
            lost = cdb.lost_refs(doc) - self._van_lost()
            if lost:
                warn.append(tr('The data points to something that does not exist: %s', ', '.join('%s %s' % x for x in sorted(lost)[:5])))
            if starts.P in doc.sheets:
                for k in starts.groups(doc):
                    if (x := self._start_trouble(doc, starts.team(doc, k))):
                        warn.append(tr('The starting group %s: %s', self._start_name(k) if k in self._now.rows(starts.S) else spaced(k), x))
        if self._astray:
            warn.append(tr('The map of the game changed: %s of your changes to it found no place any more. Make them again.', self._astray))
        return warn

    def _shares(self, p, files):
        try:
            return bool(set(pak.Pak(p).files) & set(files))
        except (pak.PakError, OSError):
            return False

    @call
    def review(self):
        files = self._build()
        for n, b in files.items():
            self._check(n, b)
        return self._review(files)

    @call
    def make(self, where, over=False):
        """where: file (the player says where) | game (res1.pak of the game folder, the only one that this tool puts there).
        A file that is there already is written over only with over; without it: {exists: its path}."""
        files = self._build()
        if not files:
            raise Problem(tr('There is nothing to put in the mod yet.'))
        if where not in ('file', 'game'):
            raise Lost(where)
        self._closed()
        if where == 'game':
            path = mods.res_path(self._game)
        elif over and self._chosen:
            path = self._chosen
        else:
            path = self._dialog('save', self._home, 'res1.pak')
            if not path:
                return dict(path=None)
            typed, path = path, path if path.lower().endswith('.pak') else path + '.pak'
        here = os.path.normcase(os.path.abspath(os.path.dirname(path))) == os.path.normcase(os.path.abspath(self._game))
        if os.path.exists(path) and (re.fullmatch(r'(res|assets|content|map)\.pak', os.path.basename(path), re.I)
                                     or here and not MOD_PAK.fullmatch(os.path.basename(path))):
            raise Problem(tr('This is a file of the game itself. Pick another name or folder.'))
        if not over and (self._asks(path) if here else os.path.exists(path) and typed != path):      # elsewhere, the window of Windows has just asked
            self._chosen = path if where == 'file' else None
            return dict(exists=path, here=here)
        self._chosen = None
        self._closed()                                       # the player may have started it meanwhile
        tmp = path + '.new'
        try:
            pak.write(tmp, files)
            back = pak.Pak(tmp)
            if set(back.files) != set(files) or not back.sums_ok():
                raise Problem(tr('The file was not written correctly. Try again.'))
            if CDB in files:
                cdb.loads(back.read(CDB))
            kept, moved = self._swap_in(tmp, path, here)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return dict(path=path, name=os.path.basename(path), size=os.path.getsize(path), kept=kept, moved=moved, state=self._state(), editor=self._editor(files))

    @staticmethod
    def _closed():
        if game_running():
            raise Problem(tr('Close Wartales first.'))

    @call
    def take_out(self):
        """Moves the res1.pak of the game folder to Backups. The game reads no res2.pak without a res1.pak, so the Character
        Editor's icons take its place when they are all that is left (back). Nothing else is touched; left: what the game then does not read."""
        self._closed()
        if not os.path.isfile(mods.res_path(self._game)):
            raise Problem(tr('This mod is no longer there.'))
        kept = mods.aside(self._home, mods.res_path(self._game), True)
        back = self._back()
        if back:
            try:
                os.rename(os.path.join(self._game, 'res2.pak'), mods.res_path(self._game))
            except OSError:                                  # in use: it stays, and the window says what that means
                back = False
        return dict(kept=kept, back=back, left=[] if back else [os.path.basename(p) for _, p in mods.others(self._game)], state=self._state())

    @call
    def put_back(self, name, over=False):
        """A pak from Backups back in the game folder, as res1.pak; what is there now goes to Backups, and only with over."""
        self._closed()
        b = next((b for b in mods.backups(self._home) if b['name'] == name), None)
        if not b:
            raise Problem(tr('This mod is no longer there.'))
        if not over and self._asks(mods.res_path(self._game)):
            return dict(exists=mods.res_path(self._game), here=True)
        src, path = os.path.join(self._home, 'Backups', name), mods.res_path(self._game)
        pak.Pak(src)
        tmp = path + '.new'
        try:
            shutil.copyfile(src, tmp)
            _, moved = self._swap_in(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        os.remove(src)
        return dict(name=os.path.basename(path), moved=moved, state=self._state())

    @call
    def show(self, what, path=None):
        """Opens a folder of the tool in Windows Explorer."""
        d = {'home': self._home, 'unpacked': os.path.join(self._home, 'Unpacked'), 'game': self._game,
             'mod': self._mod.dir if self._mod else self._home}.get(what)
        if what == 'file' and isinstance(path, str) and os.path.isfile(path):
            subprocess.Popen([os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'explorer.exe'), '/select,', os.path.normpath(path)])
            return
        if d:
            os.makedirs(d, exist_ok=True)
            os.startfile(d)

    # ---- files
    @call
    def paks(self):
        out = []
        for n in sorted(os.listdir(self._game)):
            if n.lower().endswith('.pak') and not MOD_PAK.fullmatch(n) and os.path.isfile(os.path.join(self._game, n)):
                out.append([n, os.path.getsize(os.path.join(self._game, n))])
        out.sort(key=lambda x: (x[0] != 'res.pak', x[0]))
        return dict(paks=out)

    def _pak(self, name):
        if name not in self._paks or name != 'res.pak' and self._paks[name].size != os.path.getsize(self._paks[name].path):
            if os.path.basename(name) != name or not name.lower().endswith('.pak') or MOD_PAK.fullmatch(name):
                raise Lost(name)
            self._paks[name] = pak.Pak(os.path.join(self._game, name))
        return self._paks[name]

    @call
    def tree(self, src, folder='', q=''):
        """One level of a pak: folders [name, files, size], files [name, size]. With q: up to 500 files with it in the path."""
        F, pre = self._pak(src).files, folder + '/' if folder else ''
        if q:
            hit = [n for n in F if q.lower() in n.lower()]
            return dict(folders=[], files=[[n, F[n][1], self._mark(src, n)] for n in sorted(hit)[:500]], more=max(0, len(hit) - 500))
        dirs, files = {}, []
        for n, v in F.items():
            if n.startswith(pre):
                a, sep, _ = n[len(pre):].partition('/')
                if sep:
                    d = dirs.setdefault(a, [0, 0])
                    d[0] += 1
                    d[1] += v[1]
                else:
                    files.append([n, v[1], self._mark(src, n)])
        return dict(folders=[[pre + d, *v, self._what(pre + d)] for d, v in sorted(dirs.items())],
                    files=[[*f, self._what(f[0])] for f in sorted(files)], more=0)

    def _mark(self, src, n):
        m = self._mod
        return src == 'res.pak' and (n in m.files or n == CDB and bool(m.edits or m.new) or any(langs.path(x['l']) == n for x in m.texts))

    def _what(self, n):
        return tr(WHAT[n]) if n in WHAT else ''

    def _bytes(self, src, path):
        """A file as it is in the mod being made; from a mod's pak, as it is there. src 'unpacked': the copy outside."""
        if src == 'unpacked':
            if not pak.safe(path):
                raise Lost(path)
            with open(os.path.join(self._home, 'Unpacked', *path.split('/')), 'rb') as f:
                return f.read()
        if src == 'res.pak' and path == CDB:
            return self._cdb_now() or self._orig.read(CDB)
        if src == 'res.pak' and any(langs.path(x['l']) == path for x in self._mod.texts):
            return self._lang_files()[path]
        if path in self._mod.files and not re.fullmatch(r'res\d+\.pak', src):
            return self._mod.read(path)
        return self._pak(src).read(path)

    @call
    def peek(self, src, path, start=0, count=200):
        """What is in a file: lines of a text, or a picture."""
        low = path.lower()
        if low.endswith('.png'):
            from PIL import Image
            im = Image.open(io.BytesIO(self._bytes(src, path)))
            size = im.size
            im.thumbnail((900, 900))
            b = io.BytesIO()
            im.convert('RGBA').save(b, 'PNG')
            return dict(kind='picture', data='data:image/png;base64,' + base64.b64encode(b.getvalue()).decode(), size=size)
        key = src, path
        if key not in self._lines:
            b = self._bytes(src, path)
            if len(b) > 60 << 20 or b'\0' in b[:4000] or not low.endswith(TEXT) and not b[:2000].isascii():
                return dict(kind='other', bytes=len(b))
            t, marks, bad = b.rstrip(b'\0').decode('utf-8', 'replace').split('\n'), {}, None
            if src == 'res.pak' and path == CDB:
                m = cdb.line_numbers(self._now, [(e['s'], e['k'], tuple(e['p'])) for e in self._mod.edits] + [(w['s'], w['k'], ()) for w in self._mod.new])
                marks = {n: 1 for n in m.values()}
            if src == 'unpacked':
                try:
                    check_file(path, b)
                except cdb.Mistake as e:
                    bad = dict(line=e.line, text=mistake_text(e), fix=e.fix)
            self._lines = {key: (t, marks, bad)}                                         # one file at a time
        t, marks, bad = self._lines[key]
        start = max(0, int(start))
        end = start + min(int(count), 1000)
        return dict(kind='text', total=len(t), start=start, lines=[x[:600].rstrip('\r') for x in t[start:end]],
                    marks=[n for n in marks if start < n <= end], first=min(marks) if marks else None, bad=bad)

    @call
    def find(self, src, path, q, line=0):
        """The next line (from 1) after `line` with the text, going round; None when there is none."""
        t = self._lines.get((src, path), ([],))[0]
        q = q.lower()
        for i in list(range(line, len(t))) + list(range(0, min(line, len(t)))):
            if q in t[i].lower():
                return dict(line=i + 1)
        return dict(line=None)

    @call
    def line_of(self, s, k):
        r = cdb.line_numbers(self._now, [(s, k, ())])
        return dict(line=next(iter(r.values()), 1))

    def _manifest(self):
        try:
            with open(os.path.join(self._home, 'Unpacked', '.unpacked.json'), encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    @call
    def unpack(self, src, paths, over=False):
        """Files and whole folders out to Unpacked/. Copies the player changed and did not bring back are not overwritten
        without asking (over)."""
        P, man = self._pak(src), self._manifest()
        names = [n for n in P.files if any(n == p or n.startswith(p + '/') for p in paths)]
        root = os.path.join(self._home, 'Unpacked')
        os.makedirs(root, exist_ok=True)
        need = sum(P.files[n][1] for n in names)
        if shutil.disk_usage(root).free < need + (200 << 20):
            raise Problem(tr('The disk is full.'))
        if not over:
            touched = []
            for n in names:
                f = os.path.join(root, *n.split('/'))
                if os.path.isfile(f) and not self._untouched(f, man.get(n)):
                    touched.append(n)
            if touched:
                return dict(touched=touched)
        for n in names:
            b = self._bytes(src, n)
            f = os.path.join(root, *n.split('/'))
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, 'wb') as g:
                g.write(b)
            st = os.stat(f)
            man[n] = dict(sha=hashlib.sha256(b).hexdigest(), size=st.st_size, time=st.st_mtime_ns)
            if n == CDB:
                man[n]['state'] = self._mod.state()
        mods.put(os.path.join(root, '.unpacked.json'), json.dumps(man).encode())
        self._fresh()
        return dict(count=len(names), folder=root)

    def _untouched(self, f, m):
        if not m:
            return False
        st = os.stat(f)
        if st.st_size == m['size'] and st.st_mtime_ns == m['time']:
            return True
        with open(f, 'rb') as g:
            return hashlib.sha256(g.read()).hexdigest() == m['sha']

    def _home_of(self, n):
        """Whether the game has a file with this path."""
        if n in self._orig.files:
            return True
        for p in ('assets.pak', 'content.pak', 'map.pak'):
            try:
                if n in self._pak(p).files:
                    return True
            except (OSError, pak.PakError):
                continue
        return False

    @call
    def scan(self):
        """What changed in Unpacked/: [{path, size, new, bad}]."""
        root, man, out = os.path.join(self._home, 'Unpacked'), self._manifest(), []
        for d, _, fs in os.walk(root):
            for fn in fs:
                f = os.path.join(d, fn)
                n = os.path.relpath(f, root).replace(os.sep, '/')
                if n in ('.unpacked.json', '.unpacked.json.new') or self._untouched(f, man.get(n)):
                    continue
                if not pak.safe(n):
                    out.append(dict(path=n, size=os.path.getsize(f), new=True, bad=dict(line=None, text=tr(BAD_NAME), fix=None)))
                    continue
                size = os.path.getsize(f)
                if size > 512 << 20:
                    continue
                with open(f, 'rb') as g:
                    b = g.read()
                if n != CDB and self._mod.files.get(n) == hashlib.sha256(tidy(n, b)).hexdigest():
                    continue
                bad = None
                try:
                    check_file(n, b)
                except cdb.Mistake as e:
                    bad = dict(line=e.line, text=mistake_text(e), fix=e.fix)
                out.append(dict(path=n, size=size, new=n not in man and not self._home_of(n), bad=bad))
        self._lines = {}
        return dict(files=sorted(out, key=lambda x: (x['new'], x['path'])))

    @call
    def bring(self, paths):
        """Takes edited files from Unpacked/ into the mod."""
        root, man, got = os.path.join(self._home, 'Unpacked'), self._manifest(), {}
        for n in paths:
            if not pak.safe(n):
                raise Problem(tr(BAD_NAME))
            f = os.path.join(root, *n.split('/'))
            with open(f, 'rb') as g:
                got[n] = g.read()
            check_file(n, got[n])
        if CDB in got and (W := cdb.wrong(self._van, cdb.Doc(cdb.loads(got[CDB])))):
            raise Problem(tr('data.cdb, table %s, row %s: this is not the right kind of value for "%s": %s', *W[0][:3], json.dumps(W[0][3], ensure_ascii=False)[:60]))
        before = self._mod.state()
        try:
            single = None
            for n, b in got.items():
                if n != CDB:
                    self._mod.add(n, tidy(n, b))
            if CDB in got:
                single = self._bring_cdb(got[CDB], (man.get(CDB) or {}).get('state'))
            self._rebuild()
        except Exception:
            self._mod.back_to(before)
            self._rebuild()
            raise
        self._keep(before)
        for n, b in got.items():
            st = os.stat(os.path.join(root, *n.split('/')))
            man[n] = dict(sha=hashlib.sha256(b).hexdigest(), size=st.st_size, time=st.st_mtime_ns)
            if n == CDB:
                man[n]['state'] = self._mod.state()
        mods.put(os.path.join(root, '.unpacked.json'), json.dumps(man).encode())
        return dict(self._done(), lists=self._lists(), count=len(got), single=single)

    def _bring_cdb(self, b, then):
        """An unpacked data.cdb that was edited by hand. Only what was edited is taken in, on top of the changes made here; when
        it is more than values and lists, the file becomes the data.cdb of the mod. Returns whether it went in as changes."""
        m, now, hand = self._mod, self._mod.state(), None
        if then:
            try:
                m.back_to(then)
                self._rebuild()
                hand = cdb.diff(self._now, cdb.Doc(cdb.loads(b)))
            except (ValueError, KeyError, TypeError, OSError):
                pass
            m.back_to(now)
            self._rebuild()
            if hand is not None and self._absorb(hand):
                return True
        known = json.loads(then)[0] if then else []
        late = [e for e in m.edits if e not in known]
        single = self._take_cdb(b)
        self._rebuild()
        for e in late:                                       # made here after the file was unpacked: they stay on top of it
            try:
                self._put(e['s'], e['k'], e['p'], new(e))
            except (Problem, ValueError, KeyError, TypeError, IndexError):
                pass
        return single

    @call
    def repair(self, path):
        """Takes out or puts in the one comma that is certainly wrong in an unpacked file."""
        b = self._bytes('unpacked', path)
        try:
            check_file(path, b)
        except cdb.Mistake as e:
            if not e.fix:
                raise
            mods.put(os.path.join(self._home, 'Unpacked', *path.split('/')), cdb.repair(b, e))
        self._lines = {}

    # ---- every change in words
    @call
    def differences(self, start=0, q=''):
        """Every change of a mod in words, 200 at a time: against the original game."""
        key = self._rev, i18n.current(), self._mod.name
        if not self._told or self._told[0] != key:
            self._told = key, self._differences()
        rows = self._told[1]
        if q:
            rows = [r for r in rows if q.lower() in ' '.join(str(x) for x in r.values()).lower()]
        return dict(rows=rows[start:start + 200], total=len(rows))

    def _differences(self):
        b = self._cdb_now()
        tongues = self._lang_files()
        doc, others = cdb.Doc(cdb.loads(b)) if b else None, sorted({n for n in self._mod.files if n != CDB} | set(tongues))
        own = {n: x for n, x in tongues.items() if n == langs.path(self._view.g.lang)}
        rows = [dict(where=n, what=self._what(n.split('/')[0]) or tr('File'), o='', n=tr('changed') if n in self._orig.files else tr('new'))
                for n in sorted(others)]
        for c in self._mod.maps:
            w = self._map_words(c)
            rows.append(dict(where='%s · %s' % (tr('Map'), w['where']), id=c.get('id', ''), what=w['what'], o='', n=w['n']))
        if self._mod.notice:
            rows.append(dict(where=tr('Title screen'), id='', what=tr('What it says when the mod is on'), o='', n=tr('changed')))
        if doc:
            v = View(self._game, i18n.current(), self._orig, own, doc)
            words = {'table': tr('the table itself is different'), 'removed': tr('taken out'), 'added': tr('new')}
            for d in cdb.diff(self._van, doc):
                table = tr(TABLES[d['s']]) if d['s'] in TABLES else d['s']
                own = d['s'] in doc.sheets and d['k'] in doc.rows(d['s'])
                where = '%s · %s' % (table, (v.name(d['s'], d['k']) if own else d['k']) if d['k'] else '')
                r = dict(where=where.rstrip(' ·'), id=d['k'] or '', what='', o='', n=words.get(d['what'], ''))
                if d['p']:
                    r.update(what=self._path_words(v, d), **self._both(d))
                rows.append(r)
        return rows

    def _path_words(self, v, d):
        key = d['s'], d['k']
        if getattr(v, 'last', None) != key:
            v.last = key
            try:
                t = v.detail(*key)
                v.lines = {json.dumps(f['p']): self._line(f) if f['kind'] != 'flags' else f['label'] for f in t['fields']}
                v.lines.update({json.dumps(L['p']): L['label'] for L in t['lists']})
            except (KeyError, TypeError):
                v.lines = {}
        return v.lines.get(json.dumps(d['p'])) or ' · '.join(str(p + 1) if isinstance(p, int) else v.word(p) for p in d['p'] if p != 'props')

    def _both(self, d):
        """The two sides of a difference, flags by their names."""
        c, _ = self._van.at(d['s'], d['p']) if d['s'] in self._van.sheets else (None, None)
        k, names = cdb.kind_of(c)
        if k == 'flags':
            names = names.split(',')
            on = lambda v: ', '.join(View._flag(n) for i, n in enumerate(names) if (v or 0) >> i & 1) or '–'
            return dict(o=on(d['o']), n=on(d['n']))
        if d['s'] == 'unitClass' and d['p'] == cdb.SCALE:
            return dict(o=str(cdb.size(self._van.rows(d['s'])[d['k']])), n=str(cdb.size(self._now.rows(d['s'])[d['k']])))
        if d['s'] == 'unitClass' and d['p'] == cdb.MODEL and cdb.body(d['o']) and cdb.body(d['n']):
            return dict(o=self._model(d['o']), n=self._model(d['n']))
        return dict(o=self._short(d['o']), n=self._short(d['n']))

    @staticmethod
    def _line(f):
        return f['label'] if 'label' in f else re.sub(r'«(\w+)»', 'X', f['line'])

    @staticmethod
    def _short(x):
        if x is None:
            return '–'
        s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
        return s if len(s) < 160 else s[:157] + '…'

    @call
    def guide(self):
        """The chapters of the guide, in the chosen language."""
        for c in (i18n.current(), 'en'):
            p = os.path.join(i18n.HERE, 'guide_%s.json' % c)
            if os.path.isfile(p):
                with open(p, encoding='utf-8') as f:
                    return dict(chapters=json.load(f))
        return dict(chapters=[])

    # ---- the map: shops, chests, groups of your own (maps.py)
    def _index(self):
        """Where everything is on the map of the game. Read the first time that it is needed: a few seconds."""
        if self._places_index is None:
            self._places_index = maps.Index(list(self._orig.files), self._orig.read)
        return self._places_index

    def _fit_maps(self):
        """Takes out what no longer fits: a shop that sells something that is not in the mod any more, and so on."""
        m, rows = self._mod, lambda s: self._now.rows(s) if s in self._now.sheets else {}
        for c in m.maps:
            if c.get('kind') == 'group' and all(isinstance(c.get(n), list) for n in ('with', 'drops')):
                c['with'], c['drops'] = [x for x in c['with'] if x in rows('unitClass')], [x for x in c['drops'] if x in rows('item')]
        keep, ids = [], set()
        for c in m.maps:
            if maps.fits(c, rows) and (c['kind'] == 'chest' or c['path'] in self._orig.files) and c.get('near') not in ids and (c['kind'] != 'group' or c['id'] not in ids):
                keep.append(c)
                ids |= {c['id']} if c['kind'] == 'group' else set()
        m.maps = keep
        m.texts = [x for x in m.texts if x['s'] not in ON_MAP or x['k'] in ids or x['k'][-3:] == 'Npc' and x['k'][:-3] in ids]

    def _said(self, s, k, f):
        """A text of the map in the window's language, without its codes, or None."""
        t = self._tongue(self._view.g.lang).texts(s, k).get(f) if k else None
        t = re.sub(r'<[^>]*>|&lt;.*?&gt;|\$\w+', '', t or '')
        return re.sub(r'\s+', ' ', langs.shown(t)).strip() or None

    def _place(self, k):
        return self._said('place', k, 'world.name')

    def _shop_words(self, x):
        """(who or what sells, where)"""
        at, town = self._index().place_of(x['path'])
        who, at = self._said('element', x['id'], 'npc.name'), self._place(at) or spaced(os.path.basename(x['path']).split('.')[0])
        r = maps.region(x['path'])
        where = [w for w in (self._place(town), self._view.name('region', r) if r else None) if w and w != at]
        return ('%s, %s' % (at, who) if who else at), ' · '.join(where)

    def _map_words(self, c):
        """A change of the map in words: {kind, n, what, where}"""
        if c['kind'] == 'shop':
            x = next((x for x in self._index().shops if (x['path'], x['id'], x['n']) == (c['path'], c['id'], c['n'])), None)
            return dict(kind='shop', n='%s × %s' % (self._view.name('item', c['item']), c['count']), s='item', k=c['item'], what=tr('Sold in a shop'),
                        where=' · '.join(w for w in (self._shop_words(x) if x else (spaced(c['id']),)) if w))
        if c['kind'] == 'chest':
            return dict(kind='chest', n=self._view.name('loot', c['loot']), s='loot', k=c['loot'], what=tr('Found in chests'),
                        where=tr('Every chest of the game') if c['where'] == 'all' else self._view.name('region', c['where']))
        s, k = ('unitClass', c['foe']) if c.get('foe') else ('groupType', c['team'])
        x = next((x for x in self._index().spots if x['id'] == c['near'] and x['path'] == c['path']), None)
        return dict(kind='group', n=self._view.name(s, k), s=s, k=k, what=tr('On the map'), where=self._spot_words(x) if x else spaced(c['near']))

    def _spot_words(self, x):
        r = maps.region(x['path'])
        by = self._place(x['by'])
        return ' · '.join(w for w in (tr('Near %s', by) if by else None, self._view.name('region', r) if r else None) if w)

    def _on_map(self, s, k):
        """What the mod does on the map with a row."""
        by = {'item': 'item', 'loot': 'loot', 'unitClass': 'foe', 'groupType': 'team'}.get(s)
        return [dict(self._map_words(c), i=i, count=c.get('count')) for i, c in enumerate(self._mod.maps) if by and c.get(by) == k and c['kind'] != 'chest']

    @call
    def shops(self, k):
        """Every shop of the map: [[number, name, where, what else it sells]]."""
        if k not in self._now.rows('item'):
            raise Lost(k)
        mine = {(c['path'], c['id'], c['n']) for c in self._mod.maps if c['kind'] == 'shop' and c['item'] == k}
        out = []
        for i, x in enumerate(self._index().shops):
            if (x['path'], x['id'], x['n']) not in mine and k not in x['sells']:
                n, where = self._shop_words(x)
                sells = [self._view.name('item', y) for y in x['sells'] if y in self._now.rows('item')]
                out.append([i, n, where, ', '.join(dict.fromkeys(sells[:4]))])
        return dict(rows=sorted(out, key=lambda x: (x[1].lower(), x[2].lower())))

    @call
    def sell(self, k, shops, count=1):
        """Puts an item in shops, by their numbers."""
        S = self._index().shops
        if k not in self._now.rows('item') or not shops or type(count) is not int or not 1 <= count <= 99 or any(type(i) is not int or not 0 <= i < len(S) for i in shops):
            raise Problem(tr('Only whole numbers work here.') if type(count) is not int or not 1 <= count <= 99 else k)
        self._keep()
        self._mod.maps += [dict(kind='shop', path=S[i]['path'], id=S[i]['id'], n=S[i]['n'], item=k, count=count) for i in dict.fromkeys(shops)]
        return self._done(self._detail('item', k))

    @call
    def off_map(self, i, s=None, k=None):
        """Takes out one of the changes to the map."""
        m = self._mod
        if type(i) is not int or not 0 <= i < len(m.maps):
            raise Problem(str(i))
        self._keep()
        m.maps = m.maps[:i] + m.maps[i + 1:]
        self._fit_maps()
        for x in list(self._seen):
            if x[0] == 'loot':
                del self._seen[x]
        return self._done(self._detail(s, k) if s in self._now.sheets and k in self._now.rows(s) else None)

    @call
    def spots(self):
        """Where a group of your own can be put: next to one that already walks there."""
        out = [[i, self._spot_words(x), tr('where these walk: %s', self._view.name('groupType', x['team'])) if x['team'] in self._now.rows('groupType') and x['team'] != 'None' else '']
               for i, x in enumerate(self._index().spots) if x['by'] and self._place(x['by'])]
        return dict(rows=sorted(out, key=lambda x: x[1].lower()))

    @call
    def to_map(self, s, k, o):
        """A class, as a champion with a name, or a faction on the map. o: {near: number of the spot, hard, does, woman, with, drops,
        says, bounty}. The two texts are the same in every language."""
        X = self._index()
        if s not in ('unitClass', 'groupType') or k not in self._now.rows(s) or type(o.get('near')) is not int or not 0 <= o['near'] < len(X.spots):
            raise Problem(tr('Pick a place on the map first.'))
        at, taken = X.spots[o['near']], X.ids | {x for c in self._mod.maps if c['kind'] == 'group' for x in (c['id'].lower(), c['id'].lower() + 'npc')}
        base, i = re.sub(r'\W', '', k)[:40], 1
        base = base if maps.KEY.fullmatch(base) else 'Group' + base
        key = base + 'Group'
        while key.lower() in taken or key.lower() + 'npc' in taken:
            i += 1
            key = '%sGroup%d' % (base, i)
        foe = s == 'unitClass'
        c = {'kind': 'group', 'id': key, 'path': at['path'], 'near': at['id'], 'foe' if foe else 'team': k, 'hard': o.get('hard'), 'does': o.get('does'),
             'woman': bool(o.get('woman')), 'with': list(o.get('with') or []) if foe else [], 'drops': list(o.get('drops') or [])}
        if not maps.fits(c, lambda t: self._now.rows(t)):
            raise Problem(tr('This cannot be put on the map.'))
        T = []
        if foe:
            try:
                says, bounty = [langs.written(str(o.get(n) or '').strip() or '…') for n in ('says', 'bounty')]
            except ValueError:
                raise Problem(tr('A code between < and > is not closed.')) from None
            for l in self._tongue_codes():
                name = self._now_texts(l, s, k).get('name') or langs.written(self._view.name(s, k))
                T += [dict(s='element', k=key + 'Npc', f='npc.name', l=l, v=name), dict(s='element', k=key + 'Npc', f='dialog/Start/text', l=l, v=says)]
                if c['does'] != 'hunts':
                    T.append(dict(s='group', k=key, f='props.bountyDesc', l=l, v=bounty))
        self._keep()
        self._mod.maps.append(c)
        self._mod.texts += T
        return self._done(self._detail(s, k))

    def _map_files(self, out):
        """{path: bytes} of the map files that the mod changes, made from the ones of the game."""
        M, by, found = self._mod.maps, {}, set()
        for c in M:
            for p in maps.files_of(c, self._orig.files, self._index().with_chests if c['kind'] == 'chest' else ()):
                by.setdefault(p, []).append(c)

        def texts(c):
            t = {x['f']: langs.in_data(x['v']) for x in self._mod.texts if x['l'] == langs.BASE and x['s'] in ON_MAP and x['k'] in (c['id'], c['id'] + 'Npc')}
            return dict(name=t.get('npc.name', ''), says=t.get('dialog/Start/text', ''), bounty=t.get('props.bountyDesc', ''))
        made = {}
        for p, L in by.items():
            b = out.get(p) or self._orig.read(p)
            try:
                tree = maps.loads(b)
            except maps.Bad:
                continue
            done = maps.put(tree, p, L, texts)
            found |= {id(c) for c in done}
            if done:
                made[p] = maps.dumps(tree, b[:6])
        self._astray = sum(1 for c in M if id(c) not in found)
        return made

    # ---- classes and factions
    def _flag_of(self, row, name):
        c = self._now.column('unitClass@props', 'flags')
        names = cdb.kind_of(c)[1].split(',')
        return bool((row.get('props') or {}).get('flags', 0) >> names.index(name) & 1) if name in names else False

    def _playable(self, row):
        return any(self._flag_of(row, f) for f in PLAYABLE)

    def _enemy(self, row, champion):
        """A class of your own fights against the company. A class that companions can have loses what offers it to them, and the levels
        of its skills: the game builds the tree of a companion from every class with the same weapon."""
        names = cdb.kind_of(self._now.column('unitClass@props', 'flags'))[1].split(',')
        P = row.setdefault('props', {})
        f = P.get('flags') or 0
        if self._playable(row):
            for x in PLAYABLE:
                f &= ~(1 << names.index(x)) if x in names else -1
            for x in row.get('baseSkills') or ():
                x.pop('minLevel', None)
        if champion:
            for x in CHAMPION:
                f |= 1 << names.index(x) if x in names else 0
            row['rarity'], row['tier'] = 3, 1
        if f:
            P['flags'] = f
        else:
            P.pop('flags', None)

    @call
    def fights(self, k):
        """The factions that a class can fight for: [[list of fighters, factions, its classes]]."""
        if k not in self._now.rows('unitClass'):
            raise Lost(k)
        who = {}
        for g, r in self._now.rows('groupType').items():
            if p := (r.get('props') or {}).get('pattern'):
                who.setdefault(p, []).append(self._view.name('groupType', g))
        out = []
        for p, r in self._now.rows('unitPattern').items():
            T = [x for x in r.get('types') or () if x.get('unitClass') in self._now.rows('unitClass')]
            if p in who and T and all(x['unitClass'] != k for x in T):
                n = {x['unitClass']: self._view.name('unitClass', x['unitClass']) for x in T}
                out.append([p, ', '.join(dict.fromkeys(who[p])), ', '.join(dict.fromkeys(n.values())), list(n.items())])
        return dict(rows=sorted(out, key=lambda x: x[1].lower()))

    @call
    def fight_for(self, k, p, like):
        """A class joins the fighters of a faction, and comes as often as another one of them."""
        T = json.loads(json.dumps((self._now.rows('unitPattern').get(p) or {}).get('types') or []))
        x = next((x for x in T if x.get('unitClass') == like), None)
        if k not in self._now.rows('unitClass') or not x or any(y.get('unitClass') == k for y in T):
            raise Lost(k)
        y = {n: v for n, v in x.items() if n not in ('trait', 'traitLevel', 'subClass')}
        y.update(unitClass=k, slot=max(z.get('slot') or 0 for z in T) + 1)
        self._keep()
        try:
            self._put('unitPattern', p, ['types'], T + [y])
        except (Problem, ValueError):
            self._mod.back_to(self._undo.pop())
            self._apply('unitPattern', p)
            raise Problem(tr('This class cannot join them.')) from None
        return self._done(self._detail('unitClass', k))

    # ---- what the title screen says
    @staticmethod
    def _notice_path(l):
        return 'texts.xml' if l == langs.BASE else 'lang/texts_%s.xml' % l

    @call
    def notice(self):
        """What the title screen says when a mod is on, in every language: b as in the game, v as in the mod."""
        b = {}
        for l in self._tongue_codes():
            p = self._notice_path(l)
            if p in self._orig.files:
                t = (self._mod.read(p) if p in self._mod.files else self._orig.read(p)).decode('utf-8', 'replace')
                b[l] = '\n'.join(langs.shown(m[1]) if (m := re.search(r'<t id="%s">(.*?)</t>' % i, t, re.S)) else '' for i in NOTICE).strip()
        return dict(langs=[[l, langs.NAMES[l]] for l in b], b=b, v={l: langs.shown(self._mod.notice[l]) if l in self._mod.notice else b[l] for l in b},
                    now=self._view.g.lang, ready={l: notice.text(l, self._mod.name) for l in b})

    @call
    def set_notice(self, new):
        """new: {language: text}. An empty text, or the one of the game, goes back to what the game says."""
        b = self.notice()['b']
        out = dict(self._mod.notice)
        for l, x in new.items():
            if l not in b:
                raise Lost(l)
            out.pop(l, None)
            if str(x).strip() and str(x).strip() != b[l]:
                try:
                    out[l] = langs.written(x)
                except ValueError:
                    raise Problem(tr('%s: a code between < and > is not closed.', langs.NAMES[l])) from None
        if out != self._mod.notice:
            self._keep()
            self._mod.notice = out
        return self._done()

    def _notice_files(self):
        """These files are not strict XML: only the two texts are changed, the rest stays byte for byte. The first line of yours
        goes in the first one."""
        out = {}
        for l, x in self._mod.notice.items():
            p = self._notice_path(l)
            t = (self._mod.read(p) if p in self._mod.files else self._orig.read(p)).decode('utf-8')
            first, _, rest = x.partition('<br/>')
            for i, y in zip(NOTICE, (first, rest)):
                t = re.sub(r'(<t id="%s">).*?(</t>)' % i, lambda m: m[1] + y + m[2], t, count=1, flags=re.S)
            out[p] = t.encode('utf-8')
        return out

    # ---- what a save keeps, and the Character Editor
    def _new_groups(self, files):
        """The groups that map files of the mod bring to the map of the game."""
        out = set()
        for p, b in files.items():
            if maps.is_map(p):
                b = b if isinstance(b, bytes) else b[0].read(b[1])
                h = hashlib.sha256(b).hexdigest()
                if h not in self._groups:
                    self._groups[h] = maps.groups_in(b) - (maps.groups_in(self._orig.read(p)) if p in self._orig.files else set())
                out |= self._groups[h]
        return out

    def _ties_of(self, doc, files, view=None):
        name = (view or View(self._game, i18n.current(), self._orig, {p: b if isinstance(b, bytes) else b[0].read(b[1]) for p, b in files.items() if p.startswith('lang/export_')}, doc)).name
        return ties.find(self._van, doc, name, files=[f for f in files if f not in self._orig.files or ties.BANNER.fullmatch(f)], groups=self._new_groups(files))

    def _ties(self):
        m = self._mod
        F = {p: m.read(p) for p in m.files if maps.is_map(p)}
        return ties.find(self._van, self._now, self._view.name, m.maps, m.files, self._new_groups(F))

    @call
    def pak_ties(self):
        """The same for the mod that is in the game folder, before it is taken out."""
        if not os.path.isfile(mods.res_path(self._game)):
            raise Problem(tr('This mod is no longer there.'))
        p = pak.Pak(mods.res_path(self._game))
        files = {f: (p, f) for f in p.files}
        return dict(ties=self._ties_of(cdb.Doc(cdb.loads(p.read(CDB))) if CDB in files else self._van, files))

    def _ask(self, files):
        """What to ask the Character Editor, or its answer when it is known. Whether the Character Editor opens with these files, and what it offers of what is new; None when it is not here to ask."""
        if not editor.there():
            return None
        h = hashlib.sha256(json.dumps([i18n.current()]).encode())
        for p, b in sorted(files.items()):
            h.update(p.encode() + (hashlib.sha256(b).digest() if isinstance(b, bytes) else str(b[0].files[b[1]]).encode()))
        key = h.hexdigest()
        if not self._asked or self._asked[0] != key:
            more, _ = ties.added(self._van, self._now)
            more['skill'] = [k for k in more.get('skill', ()) if self._now.rows('skill')[k].get('name')]
            names = {(s, k): self._view.name(s, k) for s, L in more.items() for k in L if s in self._now.sheets}
            return key, (self._game, self._orig, files, more), names
        return self._asked[1]

    def _editor(self, files):
        x = self._ask(files)
        if not isinstance(x, tuple):
            return x
        with self._checking:
            r = editor.check(*x[1])
        self._asked = x[0], editor.words(r, lambda s, k: x[2].get((s, k), k))
        return self._asked[1]

    def ask_editor(self):
        """The same, for the window. The check takes a second or so, and nothing else waits for it."""
        r = self._asking()
        if not r['ok'] or not isinstance(r['x'], tuple):
            return r if not r['ok'] else dict(ok=True, editor=r['x'])
        try:
            with self._checking:                             # never takes self._lock while it has this one: make() takes them the other way
                found = editor.check(*r['x'][1])
        except Exception as e:
            return dict(ok=False, error=tr('Something went wrong: %s', repr(e)))
        return self._asked_now(r['x'], found)

    @call
    def _asking(self):
        return dict(x=self._ask(self._build()))

    @call
    def _asked_now(self, x, found):
        w = editor.words(found, lambda s, k: x[2].get((s, k), k))
        self._asked = x[0], w
        return dict(editor=w)
