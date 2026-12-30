"""data.cdb (CastleDB): nearly every number and rule of the game, as JSON.

dumps(loads(x)) gives the game's own file back byte for byte, so a changed value is the only difference in the file.
A row is named by its id. The few tables without ids get a name of their own (key_rows) that survives other rows
being added. A value is named by its path in the row: ["props", "bonuses", 2, "value"].
"""
import json
import re

FIX_COMMA, PUT_COMMA = 'take', 'put'
SKIP = {'done', 'iconeDone', 'icon', 'notes', '__ignoreLoc__', 'editor'}    # for the developers, or pictures


class Mistake(Exception):
    """A file that the game could not read: the line, what is wrong, and how to repair it when that is certain."""

    def __init__(self, kind, text, pos, fix=None):
        super().__init__(kind)
        self.kind, self.pos, self.fix = kind, pos, fix
        self.line = text.count('\n', 0, pos) + 1


def text_of(b):
    """The part of the file that the game reads: it stops at the first zero byte (QuickBMS fills up with them)."""
    i = b.find(b'\0')
    return (b if i < 0 else b[:i]).decode('utf-8-sig')


class _Odd(ValueError):
    """NaN, Infinity or a number too big: Python reads and writes them, the game and the window do not."""


def _odd(x):
    raise _Odd(x)


def _float(x):
    v = float(x)
    return v if abs(v) != float('inf') else _odd(x)


def parse(t):
    """The JSON of a text, or Mistake."""
    try:
        return json.loads(t, strict=False, parse_constant=_odd, parse_float=_float)      # the game accepts raw tabs and line breaks in a text
    except json.JSONDecodeError as e:
        raise _mistake(t, e) from e
    except _Odd as e:
        m = re.search(r'(?<![\w".-])%s(?![\w"])' % re.escape(str(e)), t)
        raise Mistake('value', t, m.start() if m else 0) from e
    except RecursionError as e:
        raise Mistake('deep', t, 0) from e
    except ValueError as e:                                  # a whole number with thousands of digits
        raise Mistake('value', t, 0) from e


def loads(b):
    try:
        t = text_of(b)
    except UnicodeDecodeError as e:
        raise Mistake('utf8', b[:e.start].decode('utf-8', 'replace'), e.start) from e
    d = parse(t)
    if not (isinstance(d, dict) and isinstance(d.get('sheets'), list)
            and all(isinstance(s, dict) and isinstance(s.get('name'), str) and isinstance(s.get('columns'), list)
                    and all(isinstance(r, dict) for r in s.get('lines') or []) for s in d['sheets'])):
        raise Mistake('shape', t, 0)
    return d


def _mistake(t, e):
    before = re.search(r',\s*$', t[:e.pos])
    if e.msg.startswith('Illegal trailing comma') or (before and t[e.pos:e.pos + 1] in (']', '}')):
        p = e.pos if t[e.pos:e.pos + 1] == ',' else before.start()
        return Mistake('comma more', t, p, FIX_COMMA)
    if e.pos >= len(t.rstrip()):
        return Mistake('end', t, len(t.rstrip()))
    if t[e.pos:e.pos + 1] == ',' and t[:e.pos].rstrip()[-1:] in ('{', '[', ','):
        return Mistake('comma more', t, e.pos, FIX_COMMA)
    if e.msg.startswith("Expecting ',' delimiter"):
        p = len(t[:e.pos].rstrip())
        # certain only when the next value starts on a line of its own
        return Mistake('comma less', t, p, PUT_COMMA if '\n' in t[p:e.pos] and re.match(r'["{\[\d-]', t[e.pos:]) else None)
    if e.msg.startswith(('Unterminated string', 'Invalid control')):
        return Mistake('quote', t, e.pos)
    if e.msg.startswith('Expecting property name'):
        return Mistake('name', t, e.pos)
    if e.msg.startswith('Extra data'):
        return Mistake('end', t, e.pos)
    return Mistake('value', t, e.pos)


def repair(b, m):
    t = text_of(b)
    t = t[:m.pos] + t[m.pos + 1:] if m.fix == FIX_COMMA else t[:m.pos] + ',' + t[m.pos:]
    return t.encode('utf-8')


def dumps(d):
    return json.dumps(d, indent='\t', ensure_ascii=False).encode('utf-8')


def key_rows(name, lines):
    """[(key, row)] of a table. craft has no ids: its key is what is made, where, and which one of those."""
    out, seen = [], {}
    for i, r in enumerate(lines or []):
        k = r.get('id')
        if not isinstance(k, str):
            k = '%s~%s' % (r.get('item'), r.get('tool') or '') if name == 'craft' else '#%d' % i
        n = seen[k] = seen.get(k, 0) + 1
        out.append((k if n == 1 else '%s~%d' % (k, n), r))
    return out


def get(row, path):
    """The value at a path; KeyError when it is not there."""
    v = row
    for p in path:
        try:
            v = v[p]
        except (KeyError, IndexError, TypeError):
            raise KeyError(path) from None
    return v


class Doc:
    """One data.cdb, with its tables by name and its rows by key."""

    def __init__(self, d):
        self.d = d
        self.sheets = {s['name']: s for s in d['sheets']}
        self._rows = {}

    def rows(self, sheet):
        r = self._rows.get(sheet)
        if r is None:
            r = self._rows[sheet] = dict(key_rows(sheet, (self.sheets.get(sheet) or {}).get('lines')))
        return r

    def tables(self):
        return [n for n, s in self.sheets.items() if '@' not in n and s.get('lines')]

    def column(self, sheet, name):
        return next((c for c in (self.sheets.get(sheet) or {}).get('columns', ()) if c.get('name') == name), None)

    def at(self, sheet, path):
        """(column, sheet of the column) at a path. The column is None inside a list row and for free-form data (vars)."""
        c, sh = None, sheet
        here = sheet
        for p in path:
            if isinstance(p, int):
                c = None
                continue
            here = sh
            c = self.column(here, p) if here else None
            sh = '%s@%s' % (here, p) if here and '%s@%s' % (here, p) in self.sheets else None
        return c, here

    def fields(self, sheet, key):
        """Every number, yes/no, choice, set of flags and link of a row that can be changed:
        [{path, kind: int | float | bool | enum | flags | ref, options, table, v, cols: the columns on the way, rm: can go}]
        Flags that the row does not have yet are listed with v None."""
        out = []

        def leaf(path, v, c, cols):
            t, arg = kind_of(c)
            f = dict(path=path, v=v, cols=cols, options=None, rm=bool(c and c.get('opt')) and path[-1] not in KEEP)
            if c is None and t is None:
                t = 'bool' if isinstance(v, bool) else 'float' if isinstance(v, (int, float)) else None
            if sheet == 'unitClass' and path == MODEL:
                if not body(v):
                    return
                t = 'model'
            elif t == 'ref':
                if not isinstance(v, str) or len(path) < 2 or path[-1] in KEEP or arg not in self.sheets:
                    return
                f['table'] = arg
            elif t in ('enum', 'flags'):
                if isinstance(v, bool) or not isinstance(v, int):
                    return
                f['options'] = arg.split(',')
            elif t == 'bool':
                if not isinstance(v, bool):
                    return
            elif t in ('int', 'float'):
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    return
            else:
                return                                       # texts, pictures, files, colours: not here
            out.append(dict(f, kind=t))

        def walk(sh, d, path, cols, listed):
            for n, v in d.items():
                c = self.column(sh, n) if sh else None
                if n in SKIP and not path or n in ('__ignoreLoc__',):
                    continue
                p, sub, cc = path + [n], '%s@%s' % (sh, n) if sh else None, cols + [(sh, n)]
                sub = sub if sub in self.sheets else None
                if isinstance(v, dict):
                    if c is None or col_type(c) in ('8', '16', '17'):
                        walk(sub, v, p, cc, listed)
                elif isinstance(v, list):
                    for i, x in enumerate(v):
                        if isinstance(x, dict):
                            walk(sub, x, p + [i], cc, True)
                        elif sub is None:
                            leaf(p + [i], x, None, cc)
                else:
                    leaf(p, v, c, cc)
            if not listed:
                for c in (self.sheets.get(sh) or {}).get('columns', ()) if sh else ():
                    if col_type(c) == '10' and c['name'] not in d and len(path) < 2:
                        out.append(dict(path=path + [c['name']], kind='flags', v=None, cols=cols + [(sh, c['name'])],
                                        options=kind_of(c)[1].split(','), rm=False))
        walk(sheet, self.rows(sheet)[key], [], [], False)
        return out

    def lists(self, sheet, key):
        """The lists of a row that can get and lose lines: [{path, sheet: of its lines, link: the column that names a line,
        table, there}]. A list that the row does not have yet is given when its place (props...) exists."""
        out = []

        def walk(sh, d, path):
            for c in (self.sheets.get(sh) or {}).get('columns', ()):
                n = c.get('name')
                if n in SKIP and not path or n in KEEP:
                    continue
                sub, v = '%s@%s' % (sh, n), d.get(n)
                if col_type(c) == '17' and isinstance(v, dict):
                    walk(sub, v, path + [n])
                elif col_type(c) == '8' and sub in self.sheets and (v is None or isinstance(v, list)):
                    link = next((x for x in self.sheets[sub]['columns'] if kind_of(x)[0] == 'ref' and not x.get('opt')), None) \
                        or next((x for x in self.sheets[sub]['columns'] if kind_of(x)[0] == 'ref' and x['name'] not in KEEP), None)
                    if link and kind_of(link)[1] in self.sheets:
                        out.append(dict(path=path + [n], sheet=sub, link=link['name'], table=kind_of(link)[1], there=n in d))
        walk(sheet, self.rows(sheet)[key], [])
        return out

    def _lines(self, sheet, path):
        """Every list at a path (without numbers) of a table."""
        for r in self.rows(sheet).values():
            try:
                v = get(r, path)
            except KeyError:
                continue
            if isinstance(v, list):
                yield v

    def new_line(self, sheet, path, link, to):
        """A line for a list as the game itself writes it: the most common one for the same thing, with the columns that lines
        usually have (not the ones with a value per difficulty); else one with the columns that every line has."""
        same, shapes, sub, sample = {}, {}, '%s@%s' % (sheet, '@'.join(path)), None
        for L in self._lines(sheet, path):
            for x in L:
                if isinstance(x, dict):
                    sample = sample or x
                    shapes[frozenset(x)] = shapes.get(frozenset(x), 0) + 1
                    if x.get(link) == to:
                        k = json.dumps(x, sort_keys=True)
                        same.setdefault(k, [0, x])[0] += 1
        if same:
            return json.loads(json.dumps(max(same.values(), key=lambda v: (shapes[frozenset(v[1])], v[0]))[1]))
        out = {}
        for c in self.sheets[sub]['columns']:
            n, (t, _) = c['name'], kind_of(c)
            if n == link:
                out[n] = to
            elif not c.get('opt'):
                v = {'int': 1, 'float': 1, 'bool': False, 'enum': 0, 'flags': 0}.get(t)
                if v is None:
                    v = {'8': [], '17': {}, '16': {}}.get(col_type(c))
                if v is None and sample is not None and n in sample:
                    v = json.loads(json.dumps(sample[n]))
                if v is None:
                    raise ValueError(n)
                out[n] = v
        return out

    def addable(self, sheet, key):
        """Optional numbers, yes/no, choices and links that other rows of the table have and this one does not:
        [{path, kind, options, table, used: by how many rows}]"""
        out, row = [], self.rows(sheet)[key]
        for path in [[]] + [[c['name']] for c in self.sheets[sheet]['columns'] if col_type(c) == '17']:
            try:
                d = get(row, path)
            except KeyError:
                continue
            sh = '@'.join([sheet] + path)
            if not isinstance(d, dict) or sh not in self.sheets:
                continue
            for c in self.sheets[sh]['columns']:
                n, (t, arg) = c['name'], kind_of(c)
                if not c.get('opt') or n in d or n in KEEP or n in SKIP and not path or t not in ('int', 'float', 'bool', 'enum', 'ref'):
                    continue
                used = 0
                for r in self.rows(sheet).values():
                    try:
                        used += n in get(r, path)
                    except (KeyError, TypeError):
                        pass
                if used:
                    out.append(dict(path=path + [n], kind=t, options=arg.split(',') if t == 'enum' else None,
                                    table=arg if t == 'ref' else None, used=used))
        return sorted(out, key=lambda x: -x['used'])

    def fit(self, sheet, path, v):
        """v as the game expects it at a path, or ValueError. The rules come from the table's own columns."""
        c, sh = self.at(sheet, path)
        if c is None:
            if isinstance(path[-1], int) or self.at(sheet, path[:-1])[0] is None and len(path) < 2:
                raise ValueError(path)
            return v if isinstance(v, bool) else number(v, False)          # vars: free-form numbers
        return self._fit(sh, c, v)

    def _fit(self, sh, c, v):
        t, arg = kind_of(c)
        n = c['name']
        if sh == 'unitClass' and [n] == MODEL:
            if not isinstance(v, str):                       # which models fit is asked in api._put
                raise ValueError(v)
            return v
        if t == 'bool':
            if not isinstance(v, bool):
                raise ValueError(v)
            return v
        if t in ('int', 'float'):
            return number(v, t == 'int')
        if t in ('enum', 'flags'):
            v, m = number(v, True), len(arg.split(','))
            if not 0 <= v < (m if t == 'enum' else 1 << m):
                raise ValueError(v)
            return v
        if t == 'ref':
            if not isinstance(v, str) or v not in self.rows(arg):
                raise ValueError(v)
            return v
        k, sub = col_type(c), '%s@%s' % (sh, n)
        if k == '8' and isinstance(v, list) and sub in self.sheets:
            return [self._fit_row(sub, x) for x in v]
        if k == '17' and isinstance(v, dict) and sub in self.sheets:
            return self._fit_row(sub, v)
        if k in ('0', '1', '13', '9', '11', '14', '16') and isinstance(v, (str, int, float, dict, list)):
            return v                                         # inside a line of a list: what the game's own line had
        raise ValueError(n)

    def _fit_row(self, sh, x):
        """A few of the game's own rows lack a column, have an empty one or one that the table no longer knows: left alone."""
        if not isinstance(x, dict):
            raise ValueError(x)
        cols = {c['name']: c for c in self.sheets[sh]['columns']}
        return {n: self._fit(sh, cols[n], v) if n in cols and v is not None else v for n, v in x.items()}

    def copy(self):
        return Doc(json.loads(json.dumps(self.d)))

    def twin(self):
        """The same tables with rows of their own (only one level deep): set_row changes one without touching this Doc."""
        return Doc(dict(self.d, sheets=[dict(s, lines=[dict(r) for r in s['lines']]) if s.get('lines') else s for s in self.d['sheets']]))

    def set_row(self, sheet, key, row):
        """New contents for a row, in place: everything that already holds the row sees them."""
        r = self.rows(sheet)[key]
        r.clear()
        r.update(row)

    def insert(self, sheet, row, after):
        """A new row after another one; returns its key. Only for a Doc of one's own (twin, copy)."""
        L = self.sheets[sheet]['lines']
        i = next((i for i, (k, _) in enumerate(key_rows(sheet, L)) if k == after), len(L) - 1)
        if sheet == 'craft':                                 # keys of rows with the same item and place are counted in order
            same = [j for j, r in enumerate(L) if (r.get('item'), r.get('tool')) == (row.get('item'), row.get('tool'))]
            i = same[-1] if same else i
        L.insert(i + 1, row)
        self._rows.pop(sheet, None)
        return next(k for k, r in key_rows(sheet, L) if r is row)

    def put_in(self, news):
        """Many new rows of tables with ids at once: [(table, row, after which)], each as insert does it. They may point to each other.
        Returns the ones that do not fit; those stay out. Only for a Doc of one's own."""
        good, bad = [], []
        for x in news:
            s, r, _ = x
            if s in self.sheets and isinstance(r.get('id'), str) and r['id'] not in self.rows(s):
                self.rows(s)[r['id']] = r
                good.append(x)
            else:
                bad.append(x)
        while True:                                          # one that is left out may be what another points to
            out = [x for x in good if not self.fits_row(x[0], x[1])]
            if not out:
                break
            for x in out:
                del self.rows(x[0])[x[1]['id']]
            bad += out
            good = [x for x in good if not any(x is y for y in out)]
        for s in dict.fromkeys(x[0] for x in good):
            mine = {x[1]['id'] for x in good if x[0] == s}
            L, after, seen, tail = self.sheets[s]['lines'], {}, {k for k in self.rows(s) if k not in mine}, []
            for _, r, a in (x for x in good if x[0] == s):
                (after.setdefault(a, []) if a in seen else tail).append(r)
                seen.add(r['id'])
            ids, out = {id(r): k for k, r in key_rows(s, L)}, []
            todo = [(r, ids.get(id(r), r.get('id'))) for r in (L + tail)[::-1]]
            while todo:
                r, k = todo.pop()
                out.append(r)
                todo += [(n, n['id']) for n in after.pop(k, ())]
            self.sheets[s]['lines'] = out
            self._rows.pop(s, None)
        return bad

    def append(self, sheet, rows):
        """Many new rows at the end of a table; returns their keys. Only for a Doc of one's own."""
        self.sheets[sheet]['lines'] += rows
        self._rows.pop(sheet, None)
        mine = {id(r) for r in rows}
        return [k for k, r in key_rows(sheet, self.sheets[sheet]['lines']) if id(r) in mine]

    def locked(self):
        """The game rules that switch content and DLCs on and off: the first group of the table. Not for this tool."""
        L = self.sheets['constant'].get('separators') or [] if 'constant' in self.sheets else []
        i = next((i for i, x in enumerate(L) if x.get('title') == 'Features'), None)
        if i is None:
            return ()
        keys, end = list(self.rows('constant')), L[i + 1].get('id') if i + 1 < len(L) else None
        a = keys.index(L[i]['id']) if L[i].get('id') in keys else 0
        return set(keys[a:keys.index(end) if end in keys else a])

    def fits_row(self, sheet, row):
        """Whether a whole row has only what the table knows."""
        try:
            self._fit_row(sheet, row)
            return True
        except (ValueError, KeyError, TypeError):
            return False


KEEP = {'feature'}                                           # which DLC a row belongs to: not for this tool
KINDS = {'2': 'bool', '3': 'int', '4': 'float', '5': 'enum', '6': 'ref', '10': 'flags'}


MODEL = ['model']                                            # of a class: what its fighters look like
# The game takes the movements of a model from its folder, so a class can only look like others with the same movements. People are
# not here: their model is the weapon that they hold.
BODIES = {'Bear', 'Beastspawn', 'Boar', 'Mosquito', 'Plagued', 'Rats', 'Saurian', 'Smilodon', 'Wolf'}


def body(model):
    """Models with the same body can take each other's place. None: the tool does not change this one."""
    d = model.split('/') if isinstance(model, str) else ()
    if len(d) != 3 or d[0] != 'chars' or d[1] not in BODIES or d[2] == 'Nest.prefab':
        return None
    return d[1], next((x for x in ('Crawler', 'Molerat') if x in d[2]), '')


def models(doc, model):
    """{model: the first class that has it} of every class that this one can look like."""
    out, b = {}, body(model)
    for k, r in doc.rows('unitClass').items() if b else ():
        if body(r.get('model')) == b:
            out.setdefault(r['model'], k)
    return out


SCALE = ['props', 'modelScale']                              # how much bigger a class is drawn than its model
MADE = {'chars/Mosquito/Model.prefab': .1}                   # this model was made ten times too big: the game's own scale puts it right


def usual(row):
    """The size the game gives a class that has no scale of its own."""
    f = value(row, ['props', 'flags'])
    f = f if isinstance(f, int) else 0
    return 1.3 if f >> 3 & 1 else 1.2 if f >> 23 & 1 else 1  # IsChampion, IsBoss


def size(row):
    """How big a class is in the game, 1 being the size its model was made for."""
    v = value(row, SCALE)
    return round(v / MADE.get(row.get('model'), 1), 4) if NUMBER(v) else usual(row)


def col_type(c):
    return str(c.get('typeStr', '16')).partition(':')[0]


def kind_of(c):
    """(kind, its options or table) of a column; (None, '') when the tool does not change it."""
    if c is None:
        return None, ''
    t, _, arg = str(c.get('typeStr', '16')).partition(':')
    return KINDS.get(t), arg


def number(v, whole):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or abs(v) > 2147483647 or whole and v != int(v):
        raise ValueError(v)
    return int(v) if v == int(v) else round(float(v), 6)


GONE = object()                                              # there is nothing at a path


def value(row, path):
    try:
        return get(row, path)
    except KeyError:
        return GONE


def put_at(row, path, v):
    """Sets, or with GONE takes out, the value at a path of a row."""
    d = get(row, path[:-1])
    if v is GONE:
        d.pop(path[-1], None)
    else:
        d[path[-1]] = v


def diff(a, b):
    """What changed from a to b: [{s, k, p, o, n, what}], what: value | list | text | added | removed | table."""
    out = []

    def go(s, k, p, x, y):
        if x == y and type(x) is type(y) or x == y and not isinstance(x, bool) and not isinstance(y, bool):
            return
        if isinstance(x, dict) and isinstance(y, dict):
            for n in list(x) + [n for n in y if n not in x]:
                if n in x and n in y:
                    go(s, k, p + [n], x[n], y[n])
                else:
                    out.append(dict(s=s, k=k, p=p + [n], o=x.get(n), n=y.get(n), what='list'))
        elif isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
            for i, (u, w) in enumerate(zip(x, y)):
                go(s, k, p + [i], u, w)
        else:
            num = all(isinstance(v, (int, float)) for v in (x, y))
            out.append(dict(s=s, k=k, p=p, o=x, n=y, what='value' if num else 'text' if isinstance(x, str) and isinstance(y, str) else 'list'))
    for s in list(a.sheets) + [n for n in b.sheets if n not in a.sheets]:
        if s not in a.sheets or s not in b.sheets or a.sheets[s].get('columns') != b.sheets[s].get('columns'):
            out.append(dict(s=s, k=None, p=[], o=None, n=None, what='table'))
        x, y = a.rows(s), b.rows(s)
        for k in x:
            if k not in y:
                out.append(dict(s=s, k=k, p=[], o=None, n=None, what='removed'))
            elif x[k] != y[k]:
                go(s, k, [], x[k], y[k])
        out += [dict(s=s, k=k, p=[], o=None, n=None, what='added') for k in y if k not in x]
    return out


BIG = 2147483647
NUMBER = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
WHOLE = lambda v: NUMBER(v) and abs(v) <= BIG
TEXT = lambda v: isinstance(v, str)
RIGHT = {'0': TEXT, '1': TEXT, '6': TEXT, '2': lambda v: isinstance(v, bool), '3': WHOLE, '4': NUMBER, '10': WHOLE,
         '8': lambda v: isinstance(v, list), '17': lambda v: isinstance(v, dict)}


def wrong(van, doc):
    """[(table, row, column, value)] of values that are not of the kind of their column, such as a text for a price. Only in rows that are not the game's own."""
    cols = {n: [(c['name'], *str(c.get('typeStr', '16')).partition(':')[::2]) for c in s['columns'] if 'name' in c] for n, s in doc.sheets.items()}
    out = []

    def look(sh, d, s, k):
        for n, t, arg in cols.get(sh, ()):
            v = d.get(n)
            if v is None:
                continue
            if not (WHOLE(v) and v == int(v) and 0 <= v < len(arg.split(',')) if t == '5' else RIGHT.get(t, lambda _: True)(v)):
                out.append((s, k, n, v))
            elif t == '17':
                look('%s@%s' % (sh, n), v, s, k)
            elif t == '8':
                for x in v:
                    if isinstance(x, dict):
                        look('%s@%s' % (sh, n), x, s, k)
                    elif '%s@%s' % (sh, n) in cols:
                        out.append((s, k, n, x))
    for s in doc.sheets:
        if '@' not in s:
            own = van.rows(s) if s in van.sheets else {}
            for k, r in doc.rows(s).items():
                if own.get(k) != r:
                    look(s, r, s, k)
    return out


def lost_refs(doc):
    """{(table, id)} that some row points to and that does not exist."""
    ids = {n: {r.get('id') for r in (s.get('lines') or [])} for n, s in doc.sheets.items() if '@' not in n}
    refs = {n: [(c['name'], str(c.get('typeStr', '')).partition(':')) for c in s['columns'] if 'name' in c]
            for n, s in doc.sheets.items()}
    out = set()

    def look(sh, d):
        for n, (t, _, arg) in refs.get(sh, ()):
            v = d.get(n)
            if t == '6':
                if isinstance(v, str) and v and v not in ids.get(arg, ()):
                    out.add((arg, v))
            elif isinstance(v, dict):
                look('%s@%s' % (sh, n), v)
            elif isinstance(v, list):
                for x in v:
                    if isinstance(x, dict):
                        look('%s@%s' % (sh, n), x)
    for n in ids:
        for r in doc.sheets[n].get('lines') or []:
            look(n, r)
    return out


MARK = '\x01%d\x01'


def line_numbers(doc, places):
    """{place: line in dumps(doc)} for places (sheet, key, path as a tuple); an empty path is the row's first line."""
    c, want = doc.copy(), {}
    for i, (s, k, p) in enumerate(places):
        try:
            row = c.rows(s)[k]
            p = tuple(p) or (next(iter(row)),)
            get(row, p)
        except (KeyError, StopIteration):
            continue
        get(row, p[:-1])[p[-1]] = MARK % i
        want[i] = places[i]
    out = {}
    for n, l in enumerate(json.dumps(c.d, indent='\t').split('\n'), 1):
        if '\\u0001' in l:
            m = re.search(r'\\u0001(\d+)\\u0001', l)
            if m and int(m[1]) in want:
                out[want[int(m[1])]] = n
    return out


def users(doc, table, i):
    """[(table, key)] of the rows that point to a row, but not the row itself."""
    refs = {n: [(c['name'], kind_of(c)) for c in s['columns'] if 'name' in c] for n, s in doc.sheets.items()}
    subs = {n: [c for c, (t, _) in r if '%s@%s' % (n, c) in doc.sheets] for n, r in refs.items()}

    def has(sh, d):
        if any(t == 'ref' and arg == table and d.get(c) == i for c, (t, arg) in refs[sh]):
            return True
        for c in subs[sh]:
            v = d.get(c)
            for x in v if isinstance(v, list) else [v]:
                if isinstance(x, dict) and has('%s@%s' % (sh, c), x):
                    return True
        return False
    return [(n, k) for n in doc.tables() for k, r in doc.rows(n).items() if not (n == table and k == i) and has(n, r)]
