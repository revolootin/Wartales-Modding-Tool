"""The texts of data.cdb in the game's languages: lang/export_<code>.xml.

A text is named by its table, its row and its place in the row: name, desc, props.title, levels/line0/desc. It is changed in
the file as it is written, so everything else stays byte for byte. For the player a <br/> is a new line and &amp; is &; the
game's codes ([Health], ::value1::, <skill>Aim</skill>) stay as they are. French is also in data.cdb itself (Row.put)."""
import bisect
import re
import xml.etree.ElementTree as ET

NAMES = {'en': 'English', 'fr': 'Français', 'pt-BR': 'Português (BR)', 'es': 'Español', 'de': 'Deutsch', 'pl': 'Polski',
         'ru': 'Русский', 'ko': '한국어', 'zh': '中文'}
BASE = 'fr'                                                  # the language of data.cdb
TAG = re.compile(r'[A-Za-z_][\w.-]*')
MARKUP = {'br', 'b', 'i', 'u', 'font', 'img', 'skill', 'iskill', 'item'}


def path(code):
    return 'lang/export_%s.xml' % code


def shown(raw):
    """A text of the file as the player edits it."""
    return re.sub(r'<br\s*/>', '\n', raw).replace('&amp;', '&').strip()


def in_data(raw):
    """A text of the file as data.cdb has it (French)."""
    return re.sub(r'<br\s*/>', '\n', raw).replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&').strip()


def written(text):
    """The way back. ValueError when a tag is not closed: the game could not read the file."""
    t = str(text).replace('\r\n', '\n').strip()
    if len(t) > 5000 or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', t):
        raise ValueError(text)
    t = re.sub(r'&(?!(?:lt|gt);)', '&amp;', t)               # the game writes some of its tags as &lt;b&gt;
    # a < that does not open a tag of the game is a plain sign
    t = re.sub(r'<(?!/?(?:%s)\b[^<>]*>)' % '|'.join(sorted(MARKUP)), '&lt;', t)
    t = t.replace('\n', '<br/>')
    try:
        ET.fromstring('<t>%s</t>' % t)
    except ET.ParseError as e:
        raise ValueError(text) from e
    return t


def sound(raw):
    """Whether a text can go into the file as it is."""
    try:
        ET.fromstring('<t>%s</t>' % raw)
        return written(shown(raw)) is not None
    except (ET.ParseError, ValueError):
        return False


class Lang:
    """One export_<code>.xml. rows are found once per table; set() is only for a copy that is about to be written."""

    def __init__(self, data):
        self.t = data.decode('utf-8')                        # a BOM at the start stays where it is
        self.nl = '\r\n' if '\r\n' in self.t else '\n'
        self._at = {}

    def _rows(self, sheet):
        """{row: (start of its line, end after its last line break, indent)}"""
        if sheet not in self._at:
            out, m = {}, re.search(r'<sheet name="%s">' % re.escape(sheet), self.t)
            if m:
                part, shut, p = self.t[m.end():self.t.index('</sheet>', m.end())], {}, 0
                for r in re.finditer(r'(?<=\n)([ \t]*)</(%s)>\r?\n' % TAG.pattern, part):
                    shut.setdefault((r[1], r[2]), []).append((r.start(), r.end()))
                for r in re.finditer(r'(?<=\n)([ \t]*)<(%s)>\r?\n' % TAG.pattern, part):
                    ends = shut.get((r[1], r[2]), ())        # each one is found once: looking for the end again from every row takes minutes in a file made for it
                    i = bisect.bisect_right(ends, (r.end(), len(part)))
                    if r.start() >= p and i < len(ends):
                        p = ends[i][1]
                        out.setdefault(r[2], (m.end() + r.start(), m.end() + p, r[1]))
            self._at[sheet] = out
        return self._at[sheet]

    def block(self, sheet, k):
        a = self._rows(sheet).get(k)
        return self.t[a[0]:a[1]] if a else None

    @staticmethod
    def _leaves(b):
        """{place: (start, end)} of the texts in a block."""
        out, stack = {}, []
        p = b.index('\n') + 1
        while p < len(b):
            e = b.index('\n', p)
            line, s = b[p:e].rstrip('\r'), p
            p = e + 1
            x = line.strip()
            m = re.match(r'<(%s)>' % TAG.pattern, x)
            if not m:
                if stack and x == '</%s>' % stack[-1]:
                    stack.pop()
                continue
            close = '</%s>' % m[1]
            z = re.match(r'\s*(?:</|<(%s)[\s>])' % TAG.pattern, b[p:p + 200])
            if x == m[0] and z and z[1] not in MARKUP:       # opens a group; if not, a text that begins on the next line
                stack.append(m[1])
                continue
            i = b.index(m[0], s) + len(m[0])
            j = b.index(close, i)                            # a text may run over several lines
            out['/'.join(stack + [m[1]])] = (i, j)
            p = b.index('\n', j) + 1
        return out

    def texts(self, sheet, k):
        """{place: raw text} of a row."""
        b = self.block(sheet, k)
        return {f: b[i:j] for f, (i, j) in self._leaves(b).items()} if b else {}

    def set(self, sheet, rows):
        """Writes the texts of rows of a table: {row: ({place: raw text}, after)}. A row that is not in the file yet goes after
        another one, or at the end of the table."""
        have, head, cuts = self._rows(sheet), self.t.find('<sheet name="%s">' % sheet), []
        if head < 0:
            return
        margin = self.t[self.t.rindex('\n', 0, head) + 1:head]
        unit = '\t' if '\t' in margin else '    '
        for n, (k, (new, after)) in enumerate(rows.items()):
            a = have.get(k)
            if a:
                b = self.t[a[0]:a[1]]
                at = self._leaves(b)
                for f, x in sorted(((f, x) for f, x in new.items() if f in at), key=lambda z: -at[z[0]][0]):
                    b = b[:at[f][0]] + x + b[at[f][1]:]
                miss = {f: x for f, x in new.items() if f not in at and '/' not in f}
                if miss:
                    end = b.rindex(a[2] + '</')
                    b = b[:end] + ''.join('%s%s<%s>%s</%s>%s' % (a[2], unit, f, x, f, self.nl) for f, x in miss.items()) + b[end:]
                cuts.append((a[0], a[1], n, b))
                continue
            seen = set()
            while after not in have and after in rows and after not in seen:       # a copy of a copy
                seen.add(after)
                after = rows[after][1]
            at = have[after][1] if after in have else self.t.rindex('\n', 0, self.t.index('</sheet>', head)) + 1
            cuts.append((at, at, n, self._block(k, new, margin + unit, unit)))
        out, p = [], 0
        for a, z, _, b in sorted(cuts):
            out += [self.t[p:a], b]
            p = z
        self.t = ''.join(out) + self.t[p:]
        self._at = {}

    def drop(self, sheet, k, place):
        """Takes a text out of a row, with its lines."""
        a = self._rows(sheet).get(k)
        at = self._leaves(self.t[a[0]:a[1]]).get(place) if a else None
        if at:
            s, e = self.t.rindex('\n', 0, a[0] + at[0] - len(place.split('/')[-1]) - 1) + 1, self.t.index('\n', a[0] + at[1]) + 1
            self.t = self.t[:s] + self.t[e:]
            self._at = {}

    def _block(self, k, new, indent, unit):
        tree = {}
        for f, x in new.items():
            d = tree
            *way, last = f.split('/')
            for w in way:
                d = d.setdefault(w, {})
            d[last] = x

        def write(tag, x, i):
            if isinstance(x, dict):
                return '%s<%s>%s%s%s</%s>%s' % (i, tag, self.nl, ''.join(write(a, b, i + unit) for a, b in x.items()), i, tag, self.nl)
            return '%s<%s>%s</%s>%s' % (i, tag, x, tag, self.nl)
        return write(k, tree, indent)

    def bytes(self):
        return self.t.encode('utf-8')


def in_row(row, f):
    """The part of a data.cdb row and the key where the French text at a place is, or None."""
    d = row
    *way, last = f.split('/')
    try:
        for w in way:
            for p in w.split('.'):
                d = d[int(p[4:])] if re.fullmatch(r'line\d+', p) else d[p]
        *deep, last = last.split('.')
        for p in deep:
            d = d[p]
    except (KeyError, IndexError, TypeError):
        return None
    return (d, last) if isinstance(d, dict) else None
