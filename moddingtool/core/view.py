"""What a player sees of data.cdb: names, pictures, descriptions as the game writes them, and what each number means.

Names, texts and icons come from the Character Editor's reader (../chareditor/core/gamedata.py), pointed at the original
res.pak plus the files of the mod being edited, never at the mods installed in the game folder."""
import base64
import re
import xml.etree.ElementTree as ET

import cdb
import gamedata
import vary
from i18n import N, tr

# the lists on the left, in order; every other table is under "Other tables"
CATS = ('item', 'skill', 'status', 'trait', 'unitClass', 'groupType', 'craft', 'loot', 'counter', 'constant')
COLS = {
    'price': N('Price'), 'weight': N('Weight'), 'rarity': N('Rarity'), 'qty': N('Quantity'), 'min': N('At least'),
    'max': N('At most'), 'proba': N('Chance, compared with the others'), 'value': N('Value'), 'apCost': N('Valour Points cost'),
    'cooldown': N('Rounds to recharge'), 'capacity': N('Places for companions'), 'minLevel': N('From level'),
    'jobLevel': N('Profession level needed'), 'upValue': N('Growth (upValue)'), 'maxStacks': N('Most stacks'),
    'requireLevel': N('Level needed'), 'disableLoot': N('Kept out of random loot'), 'time': N('Time'), 'tier': N('Tier'), 'level': N('Level'), 'model': N('Model'),
    'isPercentage': N('In percent'), 'valueEasy': N('Value on easier difficulties'), 'valueHard': N('Value on harder difficulties'),
}
RARITY = {'C': N('Common'), 'U': N('Unusual'), 'R': N('Rare'), 'Legendary': N('Legendary')}
SUBS = {'Weapons': N('Weapons'), 'Helmets': N('Helmets'), 'Armour': N('Armour'), 'Accessories': N('Accessories'),
        'Consumables': N('Consumables'), 'Resources': N('Resources'), 'Misc': N('Miscellaneous'), 'Camp': N('Camp')}
TWINS = ('item', 'skill', 'status', 'trait', 'unitClass', 'groupType')      # lists with rows that have the same name
GENERAL = (('price',), ('weight',), ('rarity',), ('props', 'requireLevel'), ('props', 'disableLoot'))
LISTS = {
    'recipe': N('Ingredients'), 'content': N('What can come out'), 'baseSkills': N('Skills of the class'), 'baseBonus': N('Attributes'),
    'attributes': N('Attributes'), 'stats': N('Attributes'), 'bonuses': N('Bonuses'), 'learnCost': N('Cost to learn'),
    'loot': N('Loot'), 'types': N('Fighters'), 'passiveSkills': N('Skills of every fighter'), 'skills': N('Skills'), 'tooltipStatus': N('Statuses explained in the text'), 'equipment': N('Equipment'),
}
MAIN = {'item': ('baseBonus', 'bonuses'), 'skill': ('attributes', 'bonuses'), 'status': ('attributes', 'bonuses', 'skills'),
        'trait': ('attributes', 'bonuses'), 'unitClass': ('baseSkills', 'stats'), 'craft': ('recipe', 'learnCost'), 'loot': ('content',), 'groupType': ('loot',)}
FLAGS = {'Upgradable': N('Can be upgraded'), 'PrisonersOnly': N('Prisoners only'), 'IsUnique': N('Unique'), 'HideBeard': N('Hides the beard')}
FLAG_HELP = {'Upgradable': N('The upgrade at the forge accepts it (Upgradable)'), 'PrisonersOnly': N('Only prisoners can wear it (PrisonersOnly)'),
             'IsUnique': N('The mark of one-of-a-kind items (IsUnique)'), 'HideBeard': N('The beard does not show under it (HideBeard)')}


def spaced(s):
    """MaxPrisonerTrust -> Max Prisoner Trust"""
    return re.sub(r'(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', ' ', str(s).replace('_', ' ')).strip()


class _Paks:
    """The original files under the mod's own (bytes)."""

    def __init__(self, original, own):
        self.files = {k: (original.path, v[0], v[1]) for k, v in original.files.items()}
        self.own = own
        for k in own:
            self.files[k] = (None, 0, len(own[k]))

    def read(self, name):
        if name in self.own:
            return self.own[name]
        p, off, size = self.files[name]
        with open(p, 'rb') as f:
            f.seek(off)
            return f.read(size)

    def has(self, name):
        return name in self.files


class Names(gamedata.GameData):
    def __init__(self, game, lang, original, own, doc):
        self.game_dir, self.paks = game, _Paks(original, own)
        self.sheets = doc.sheets                             # already read, and read the way the game does (cdb.loads)
        self.langs = sorted(m[1] for k in self.paks.files if (m := re.fullmatch(r'lang/export_(.+)\.xml', k)))
        self.set_lang(lang)
        self._assets, self._modded, self._atlas = None, None, {}
        self._build()


class View:
    def __init__(self, game, lang, original, own, doc):
        self.g = Names(game, lang, original, own, doc)
        self.doc, self._icons = doc, {}

    # ---- names
    def named(self, s, k):
        """The name the game shows, or None."""
        if s == 'craft':
            return self.named('item', self.doc.rows(s)[k].get('item'))
        if s == 'counter':                                   # a title: what the unit is called
            t = self.g.text(s, k, 'props.title')
            return re.sub(r'<[^>]+>', '', t) if t else None
        if s == 'unitPattern':                               # the companions of a starting group: called like the group
            s, k = 'startChoice', next((i for i, r in self.doc.rows('startChoice').items() if i != 'TroopDefault' and cdb.value(r, ['props', 'pattern']) == k), None) \
                if 'startChoice' in self.doc.sheets else None
        if s == 'startChoice':
            t = self.g.text(s, k, 'desc') if k else None
            return t.replace('\n', ' ').strip() if t else None
        try:
            n = self.g.name(s, k)
        except Exception:
            return None
        if s == 'item' and n and '_' in k and (d := vary.difference(self.doc, k)):      # the game shows the same name: here, what is different
            return '%s · %s' % (n, self.link(*d[1:]))
        return n if n and n != k or self.g.text(s, k) else None

    def name(self, s, k):
        if s == 'loot' and k.startswith(vary.VAR):
            return tr('Variations of %s', self.name('item', k[len(vary.VAR):]))
        return self.named(s, k) or spaced(k)

    def _icon_row(self, s, row):
        if s == 'craft':
            return self.doc.rows('item').get(row.get('item')) or {}
        return row

    def tier(self, row):
        r = row.get('rarity') or 0
        return r + 1 if row.get('type') in ('Tool', 'ToolProd') and r < 3 else 0

    def entry(self, s, k, row, sub):
        ic = self._icon_row(s, row)
        n = self.named(s, k)
        return dict(k=k, n=n or self.name(s, k), sub=sub, r=(ic.get('rarity') or 0) if s in ('item', 'craft') else 0,
                    tier=self.tier(row) if s == 'item' else 0, i=isinstance(ic.get('icon'), dict),
                    q=0 if n or s in ('loot', 'constant') or s not in CATS else 1)     # q: no name in the game

    def rows(self, s):
        """The list of a table, with its groups."""
        groups, now = {}, ''
        if s == 'constant':
            groups = {x.get('id'): x.get('title') for x in (self.doc.sheets[s].get('separators') or [])}
        out, off = [], self.doc.locked() if s == 'constant' else ()
        for k, row in self.doc.rows(s).items():
            now = groups.get(k) or now
            if s == 'item':
                sub = 'Camp' if row.get('type') in ('Tool', 'ToolProd') else gamedata.item_category(self.g.item_chain(k))
                sub = tr(SUBS[sub])
            elif s == 'craft':
                sub = self.name('item', row['tool']) if row.get('tool') else ''
            else:
                sub = spaced(now)
            if k in off:
                continue
            e = self.entry(s, k, row, sub)
            if s == 'constant':
                e['v'] = row.get('value')
            out.append(e)
        if s == 'item':                                      # what a player looks for first; money, influence and the like at the end
            last = tr(SUBS['Misc'])
            out.sort(key=lambda e: e['sub'] == last)
        if s in TWINS:
            self._tell_apart(s, out)
        return out

    def _tell_apart(self, s, L):
        """h: a few words for rows that have the same name in the game: what is different, or the name the developers use."""
        same = {}
        for e in L:
            if not e['q']:
                same.setdefault((e['n'], e['tier']), []).append(e)
        R = self.doc.rows(s)
        for E in same.values():
            if len(E) < 2:
                continue
            words = []
            if s == 'item':
                skill = lambda e: self.name('skill', x) if isinstance(x := (R[e['k']].get('props') or {}).get('skill'), str) and x in self.doc.rows('skill') else ''
                words = [skill, lambda e: tr(RARITY[('C', 'U', 'R', 'Legendary')[min(e['r'], 3)]]), lambda e: e['sub']]
            for i, w in enumerate(words + words[:1]):
                H = [w(e) for e in E]
                if i == len(words):                          # the skill, and the rarity where two have the same skill
                    H = [' · '.join(x for x in (h, words[1](e)) if x) if H.count(h) > 1 else h for e, h in zip(E, H)]
                if len(set(H)) == len(H):
                    break
            else:
                H = [spaced(e['k']) for e in E]
            for e, h in zip(E, H):
                if h and h != e['n']:
                    e['h'] = h

    def link(self, table, i):
        """The name of a row that a list line points to. A bonus has no name: what it does, with X for its number."""
        if table == 'bonus':
            x = self._words('bonus', i, self.g.text('bonus', i, 'desc'))
            return re.sub(r'«\w+»', 'X', x).split('\n')[0] if x else spaced(i)
        if table == 'attribute':
            return self._attr(i)
        return self.name(table, i)

    def choices(self, table, like=None):
        """Every row that a line can point to: [[key, name, how often the game does it in the same place]]."""
        n = {}
        if like:
            s, path, link = like
            for L in self.doc._lines(s, path):
                for x in L:
                    if isinstance(x, dict) and isinstance(x.get(link), str):
                        n[x[link]] = n.get(x[link], 0) + 1
        out = [[k, self.link(table, k), n.get(k, 0), 1 if table != 'item' or self.named(table, k) else 0] for k in self.doc.rows(table)]
        return sorted(out, key=lambda x: (-x[3], -min(x[2], 1), x[1].lower()))

    def put_texts(self, s, k, texts):
        """{place: text as in the file, or None for none}, in the language being shown."""
        ex = self.g._export
        sh = ex.get(s)
        if sh is None:
            sh = ex[s] = ET.Element('sheet', name=s)
        e = sh.find(k)
        if e is None:
            e = ET.SubElement(sh, k)
        for f, raw in texts.items():
            at, *way = [e] + f.split('/')
            for i, w in enumerate(way):
                c = next((c for c in at if c.tag == w), None)
                if i < len(way) - 1:
                    at = ET.SubElement(at, w) if c is None else c
                    continue
                if c is not None:
                    at.remove(c)
                if raw is not None:
                    at.append(ET.fromstring('<%s>%s</%s>' % (w, raw, w)))

    def icon(self, s, k):
        """Data URL of a row's picture, or None."""
        if (s, k) not in self._icons:
            row = self.doc.rows(s).get(k)
            ic = self._icon_row(s, row).get('icon') if row else None
            try:
                b = self.g.icon_png(ic, 72)
            except Exception:
                b = None
            self._icons[s, k] = 'data:image/png;base64,' + base64.b64encode(b).decode() if b else None
        return self._icons[s, k]

    # ---- descriptions: «id» stands for a number that can be changed
    def _words(self, s, k, text):
        """A text of the game without its codes, but with ::number:: kept as «number»."""
        if not text:
            return ''
        for c in ('ASSIGN', 'JOBASSIGN', 'RANKEDASSIGN'):
            text = text.replace('[%s]' % c, tr('Assigned Companion:'))
        text = re.sub(r'(::|\[)ATTR(?:_(\d))?(::|\])', lambda m: '«a%s»' % (m[2] or 0), text)
        text = re.sub(r'::(\w+)::', r'«\1»', text)
        def points(m):                                       # the game shows a number and a picture
            n = next((x for t in ('resource', 'item') if t in self.doc.sheets and (x := self.g.text(t, 'ActionPoint'))), '') or 'Valour Point'
            return m[1] if n.split()[0].lower() in text.lower() else '%s (%s)' % (m[1], n)
        text = re.sub(r'(?:<|&lt;)apt(?:>|&gt;)(.*?)(?:<|&lt;)/apt(?:>|&gt;)', points, text)
        try:
            text = self.g._describe(s, k, text=text)
        except Exception:
            text = re.sub(r'<[^>]+>|[\[\]]', '', text)
        return re.sub(r'\n{3,}', '\n\n', re.sub(r'</?\w+>', '', text)).strip()

    def _attr(self, a):
        n = self.g.text('attribute', a)
        return re.sub(r'<[^>]+>', '', n) if n else spaced(a)

    def detail(self, s, k):
        """{k, n, d: the description, fields: [{p, kind, options, v, line | label, tok, group, calc}]}. group: main (what it
        does), general, more. line holds «tok» where the number goes."""
        row = self.doc.rows(s)[k]
        lists = self.lists(s, k, row)
        P = row.get('props') if isinstance(row.get('props'), dict) else {}
        raw = self.g.text(s, k, 'desc') if s in CATS else None
        if not raw and P.get('copyDesc'):
            raw = self.g.text(s, P['copyDesc'], 'desc')
        d = self._words(s, k, raw)
        script = str(row.get('script') or '')
        attrs = 'attributes' if row.get('attributes') else 'props'
        A = row.get('attributes') or P.get('attributes') or []
        if A and '«a0»' not in d:
            pct = '%' if isinstance(A[0], dict) and A[0].get('isPercentage') else ''
            d = re.sub(r'«percent(?:_?value)?»', '«a0»%', d)
            if not isinstance(P.get('value'), (int, float)):
                d = d.replace('«value»', '«a0»' + pct if s == 'status' else '«a0»')
        if s == 'skill':                                     # the game itself puts the % after [ATTR] in the text of a skill
            for i, a in enumerate(A):
                if isinstance(a, dict) and (a.get('isPercentage') or (self.doc.rows('attribute').get(a.get('kind')) or {}).get('isPercent')):
                    d = re.sub(r'«a%d»(?!\s*%%)' % i, '«a%d»%%' % i, d)
        fs, extra = [], []
        for f in self.doc.fields(s, k):
            p, t = f['path'], None
            if s == 'unitClass' and p == cdb.SCALE:
                continue                                     # below, in every class
            e = dict(p=p, kind=f['kind'], v=f['v'], group='more', rm=f['rm'])
            if f['kind'] == 'flags':
                e.update(group='flags', v=f['v'] or 0, none=f['v'] is None, known=[o in FLAGS for o in f['options']], options=[self._flag(o) for o in f['options']],
                         help=[tr(FLAG_HELP[o]) if o in FLAG_HELP else o for o in f['options']])
            elif f['options']:
                e['options'] = [tr(RARITY[o]) if o in RARITY else spaced(o) for o in f['options']]
            if f['kind'] == 'model':
                e['group'] = 'look'
            if f['kind'] == 'ref':
                if any(p[:len(L['p'])] == L['p'] and len(p) == len(L['p']) + 2 and p[-1] == L['link'] for L in lists):
                    continue                                 # the name of the line itself
                e.update(table=f['table'], vn=self.link(f['table'], f['v']))
            if p == ['props', 'value']:
                t = 'value'
            elif p[:2] == ['props', 'vars'] and len(p) == 3:
                t = str(p[2])
                e['calc'] = bool(re.search(r'vars\.%s\s*[-+*/]?=[^=]' % re.escape(t), script))
            if t and '«%s»' % t in d:
                e.update(tok=t, group='main', line=next(l for l in d.split('\n') if '«%s»' % t in l))
            elif p[:2] == ['props', 'bonuses'] and p[-1] == 'value' and len(p) == 4:
                b = P['bonuses'][p[2]].get('bonus')
                x = self._words('bonus', b, self.g.text('bonus', b, 'desc')) if isinstance(b, str) else ''
                if '«value»' in x:
                    t = 'b%d' % p[2]
                    e.update(tok=t, group='main', line=x.replace('«value»', '«%s»' % t).split('\n')[0])
                    extra.append(e['line'])
            elif p[-1] == 'value' and p[:-2] == (['attributes'] if attrs == 'attributes' else ['props', 'attributes']):
                a = A[p[-2]]
                t = 'a%d' % p[-2]
                e.update(tok=t, group='main', line='%s «%s»%s' % (self._attr(a.get('kind')), t, '%' if a.get('isPercentage') else ''))
            elif f['kind'] == 'flags':
                pass
            elif p in (['props', 'apCost'], ['props', 'cooldown'], ['tool', 'capacity']) or s == 'constant' and p == ['value']:
                e['group'] = 'main'
            elif s == 'counter' and p == ['props', 'titleRequired']:
                e['group'] = 'main'
            elif tuple(p) in GENERAL and s == 'item':
                e['group'] = 'general'
            elif s in ('craft', 'loot', 'unitClass') and p[0] in ('recipe', 'content', 'stats', 'learnCost', 'jobLevel', 'baseSkills'):
                e['group'] = 'main'
            if 'line' not in e:
                e['label'] = self.label(s, row, f)
            fs.append(e)
        if s == 'unitClass' and isinstance(row.get('model'), str) and isinstance(row.get('props'), dict):
            fs.append(dict(p=list(cdb.SCALE), kind='scale', v=cdb.size(row), group='look', rm=False, label=tr('Model size')))
        shown = {e.get('tok') for e in fs}
        first = next((e['v'] for e in fs if e.get('tok') == 'a0'), None)
        # a number of the text that is not in this row (from another table, or worked out in the game)
        d = '\n'.join([d] + extra if d else extra)
        d = re.sub(r'«(\w+)»', lambda m: m[0] if m[1] in shown else self._other(s, k, m[1], first), d)
        return dict(s=s, k=k, n=self.name(s, k), id=str(row.get('id') or row.get('item') or k), d=d, fields=fs, lists=lists,
                    abs=s == 'status', tier=self.tier(row) if s == 'item' else 0)

    @staticmethod
    def word(n):
        return tr(COLS[n]) if n in COLS else spaced(n[:1].upper() + n[1:])

    @staticmethod
    def _flag(o):
        return tr(FLAGS[o]) if o in FLAGS else spaced(o)

    def lists(self, s, k, row):
        """[{p, label, group, there, link, table, lines: [the name of each]}]. Lists of the 'more' group only when there."""
        out = []
        for L in self.doc.lists(s, k):
            v, p = cdb.value(row, L['path']), L['path']
            v = [] if v is cdb.GONE or v is None else v
            main = p[-1] in MAIN.get(s, ()) and len(p) <= 2
            if main or v:
                out.append(dict(p=p, label=self.list_label(p), group='main' if main else 'more', there=L['there'], link=L['link'],
                                table=L['table'], lines=[self._line(L, x) for x in v]))
        return out

    @staticmethod
    def list_label(p):
        return tr(LISTS[p[-1]]) if p[-1] in LISTS else spaced(p[-1][:1].upper() + p[-1][1:])

    def _line(self, L, x):
        if not isinstance(x, dict):
            return str(x)
        i = x.get(L['link'])
        return self.link(L['table'], i) if isinstance(i, str) else self._tag(L['sheet'], x) or '–'

    def _other(self, s, k, t, first):
        try:
            v = self.g._describe(s, k, text='::%s::' % t)
        except Exception:
            v = '?'
        return '…' if v in ('?', '') else v

    def label(self, s, row, f):
        """A field in words: Recipe · Salt · Quantity. What has no words of its own keeps the name used in the data."""
        out, cur, cols, sheet, c = [], row, f['cols'], s, 0
        end = len(f['path']) - 1
        for i, p in enumerate(f['path']):
            if isinstance(p, int):
                out.append(self._tag(sheet, cur[p]) if isinstance(cur[p], dict) else str(p + 1))
            else:
                at = cols[c] if c < len(cols) else (None, p)
                c += 1
                if i == end:
                    out.append(tr(COLS[p]) if p in COLS else spaced(p[:1].upper() + p[1:]))
                elif p not in ('props', 'vars', 'content', 'stats', 'recipe', 'baseBonus'):
                    out.append(spaced(p[:1].upper() + p[1:]))
                sheet = '%s@%s' % (at[0], p) if at[0] else None
            if i < end:
                cur = cur[p]
        return ' · '.join(x for x in out if x)

    def _tag(self, sheet, x):
        for c in (self.doc.sheets.get(sheet) or {}).get('columns', ()):
            t, _, arg = str(c.get('typeStr', '')).partition(':')
            v = x.get(c.get('name'))
            if t == '6' and isinstance(v, str):
                return self._attr(v) if arg == 'attribute' else self.name(arg, v)
            if t == '5' and isinstance(v, int) and v < len(arg.split(',')):
                return spaced(arg.split(',')[v])
        return next((spaced(v) for v in x.values() if isinstance(v, str)), '')
