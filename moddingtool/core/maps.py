"""The map of the game: shops, chests and the groups that walk around. They are not in data.cdb but in the map files
(content/**/*.prefab and *.l3d), a tree of nodes written as HBSON; a node with props.$cdbtype is a thing of the game:
element (somebody, a shop, a chest), group (enemies or travellers), place.

A mod keeps what it does to the map as a short list (mods.Mod.maps), never as whole files, so the changes are put again on
the map that the game has after an update:
  {kind: shop,  path, id, n, item, count}      an item more in the shop of element id (the n-th with that id in the file)
  {kind: chest, where, loot}                   a loot table more in the chests; where: all, or the folder of a region
  {kind: group, id, path, near, foe | team, hard, does, says, woman, with, drops}
                                               a group of its own next to the group `near`: one class (foe) or a faction (team)"""
import math
import re
import struct

TRADE = 1                                                    # element@items.type
HUNTS = ('waits', 'walks', 'hunts')
RANGE = {'waits': 15, 'walks': 100, 'hunts': 20}             # the smallest and the widest of the game's own champions
MOST = 6                                                     # how many can fight at its side
KEY = re.compile(r'[A-Za-z_]\w{0,59}')

# waits hidden; at night, when the company is wanted, there is one chance in four, every six hours, that it comes for them
HUNT = '''function onInit() {
	show(vars.hunting);
	if( !vars.huntTimer ) {
		vars.huntTimer = true;
		delayEvent(6, "Hunt");
	}
}

function onDelayed(data) {
	if( data != "Hunt" || vars.defeated ) return;
	delayEvent(6, "Hunt");
	if( vars.hunting ) {
		if( !isWanted() || !isNight() ) {
			vars.hunting = false;
			hide();
		}
		return;
	}
	hide();
	if( isWanted() && isNight() && random(0.0,1.0) < 0.25 ) {
		vars.hunting = true;
		show();
		roamingGotoPlayer("Player");
		roamingSetSpeed(10);
		startAggro();
	}
}

function onTargetReached(data) {
	if( data == "Player" ) {
		displayView();
		talk();
	}
}

function onExitFight(won) {
	if( won ) vars.defeated = true;
}

function onLeave() {
	startFight({allowLeave : false});
}'''


# ---- HBSON. An untouched file is written back byte for byte.
class Tag6:
    def __eq__(self, o):
        return isinstance(o, Tag6)
    __hash__ = object.__hash__


class I32(int):
    """A small number that the file has in four bytes."""


class Bad(ValueError):
    """Not a map file."""


def loads(b):
    if b[:5] != b'HBSON':
        raise Bad('HBSON')
    i, tab = 6, []

    def u32():
        nonlocal i
        v, = struct.unpack_from('<I', b, i)
        i += 4
        return v

    def text():
        nonlocal i
        v = u32()
        if v & 0xC0000000:
            n = v & 0x3FFFFFFF
            t = b[i:i + n].decode('utf-8')
            i += n
            if v & 0x40000000:
                tab.append(t)
            return t
        return tab[v]

    def val(deep=0):
        nonlocal i
        if deep > 200:
            raise Bad('deep')
        t = b[i]
        i += 1
        if t == 10:
            return text()
        if t in (8, 9):
            n = b[i] if t == 8 else u32()
            i += t == 8
            out = {}
            for _ in range(n):
                k = text()
                out[k] = val(deep + 1)
            return out
        if t in (12, 13):
            n = b[i] if t == 12 else u32()
            i += t == 12
            return [val(deep + 1) for _ in range(n)]
        if t == 1:
            i += 1
            return b[i - 1]
        if t == 2:
            i += 4
            return I32(struct.unpack_from('<i', b, i - 4)[0])
        if t == 3:
            i += 8
            return struct.unpack_from('<d', b, i - 8)[0]
        if t == 6:
            return Tag6()
        if t in (7, 11):
            return {} if t == 7 else []
        if t in (0, 4, 5):
            return {0: None, 4: True, 5: False}[t]
        raise Bad('tag %d' % t)
    try:
        v = val()
    except (IndexError, struct.error, UnicodeDecodeError) as e:
        raise Bad(str(e)) from e
    if i != len(b) or not isinstance(v, dict):
        raise Bad('end')
    return v


def dumps(v, head):
    out, idx = bytearray(head), {}

    def text(t):
        if t in idx:
            out.extend(struct.pack('<I', idx[t]))
            return
        x = t.encode('utf-8')
        short = len(x) <= 16 and t.isascii()                 # what the game's own writer keeps to use again
        if short:
            idx[t] = len(idx)
        out.extend(struct.pack('<I', (0x40000000 if short else 0x80000000) | len(x)) + x)

    def many(n, tag):
        out.extend(bytes((tag, n)) if n < 256 else bytes((tag + 1,)) + struct.pack('<I', n))

    def val(x):
        if x is None or isinstance(x, bool):
            out.append(0 if x is None else 4 if x else 5)
        elif isinstance(x, Tag6):
            out.append(6)
        elif isinstance(x, int):
            if isinstance(x, I32) or not 0 <= x <= 255:
                out.append(2)
                out.extend(struct.pack('<i', x))
            else:
                out.extend((1, x))
        elif isinstance(x, float):
            out.append(3)
            out.extend(struct.pack('<d', x))
        elif isinstance(x, str):
            out.append(10)
            text(x)
        elif isinstance(x, dict):
            if not x:
                return out.append(7)
            many(len(x), 8)
            for k, y in x.items():
                text(k)
                val(y)
        elif not x:
            out.append(11)
        else:
            many(len(x), 12)
            for y in x:
                val(y)
    val(v)
    return bytes(out)


# ---- what is on it
def is_map(path):
    return path.startswith('content/') and path.endswith(('.prefab', '.l3d'))


def walk(n, up=(), x=0.0, y=0.0):
    """(node, the nodes above it, where it is)"""
    x, y = x + (n.get('x') or 0), y + (n.get('y') or 0)
    yield n, up, x, y
    for c in n.get('children') or ():
        if isinstance(c, dict):
            yield from walk(c, up + (n,), x, y)


def kind(n):
    p = n.get('props')
    return p.get('$cdbtype') if isinstance(p, dict) else None


def items_of(n):
    i = n['props'].get('items') if kind(n) == 'element' else None
    return i if isinstance(i, dict) else None


def is_shop(n):
    i = items_of(n)
    return bool(i) and i.get('type') == TRADE and bool(n['props'].get('id'))


def is_chest(n):
    """A chest to search or a treasure, with something random in it already. Not the company's own chest, a shop or a theft."""
    i = items_of(n)
    return bool(i) and i.get('type') in (None, 0, 10, 11) \
        and (i.get('container') == 1 or i.get('type') == 11 or 'chest' in str(n.get('name')).lower()) \
        and any(isinstance(x, dict) and x.get('loot') for x in i.get('content') or ())


def region(path):
    m = re.match(r'content/regions/([^/]+)/', path)
    return m[1] if m else None


def shops_in(tree):
    """[(element id, how many before it have the same id, the node)]"""
    seen, out = {}, []
    for n, *_ in walk(tree):
        if is_shop(n):
            i = n['props']['id']
            out.append((i, seen.get(i, 0), n))
            seen[i] = seen.get(i, 0) + 1
    return out


class Index:
    """Where everything is, read once: {shops, chests, spots, places, ids}. read: path -> bytes."""

    def __init__(self, paths, read):
        self.shops, self.spots, self.chests, self.places, self.ids, self.maps, self.with_chests = [], [], {}, {}, set(), 0, set()
        for p in filter(is_map, paths):
            try:
                t = loads(read(p))
            except Bad:
                continue
            self.maps += 1
            here, spots = [], []
            for n, up, x, y in walk(t):
                k = kind(n)
                if not k:
                    continue
                q = n['props']
                if q.get('id'):
                    self.ids.add(str(q['id']).lower())
                if k == 'place' and isinstance(q.get('world'), dict) and q.get('id'):
                    if q['world'].get('prefab'):
                        self.places.setdefault(q['world']['prefab'], q['id'])
                    if n.get('x') is not None and '/POI/Region' in p and q['world'].get('name'):
                        here.append((x, y, q['id']))
                elif k == 'group' and '/POI/Region' in p and any(u.get('name') == 'Roaming' for u in up) and q.get('id') \
                        and isinstance(q.get('movement'), dict) and (q['movement'].get('range') or 0) >= 10 and n.get('x') is not None:
                    spots.append((x, y, q['id'], (q.get('props') or {}).get('type')))
                elif is_chest(n):
                    self.chests[region(p)] = self.chests.get(region(p), 0) + 1
                    self.with_chests.add(p)
            self.shops += [dict(path=p, id=i, n=c, unit=(n['props'].get('npc') or {}).get('unit'), sells=[x.get('item') for x in n['props']['items'].get('content') or () if isinstance(x, dict) and x.get('item')])
                           for i, c, n in shops_in(t)]
            for x, y, i, team in spots:
                by = min(here, key=lambda a: math.dist(a[:2], (x, y)), default=None)
                self.spots.append(dict(path=p, id=i, team=team, by=by and by[2], far=by and round(math.dist(by[:2], (x, y)))))

    def place_of(self, path):
        """(the place that a file is, the town it is in)"""
        way, town = path.split('/'), None
        for i in range(len(way) - 1, 3, -1):
            town = town or next((self.places[q] for e in ('.prefab', '.l3d') if (q := '/'.join(way[:i]) + e) in self.places), None)
        return self.places.get(path), town


# ---- the changes
def fits(c, rows):
    """Whether a change of a mod.json can be what it says; rows: the tables of data.cdb by name. Where it goes on the map is
    checked by put()."""
    if not isinstance(c, dict):
        return False
    k, s = c.get('kind'), lambda n: isinstance(c.get(n), str)
    if k == 'shop':
        return s('path') and is_map(c['path']) and s('id') and type(c.get('n')) is int and c.get('item') in rows('item') \
            and type(c.get('count')) is int and 1 <= c['count'] <= 99
    if k == 'chest':
        return s('where') and c.get('loot') in rows('loot')
    if k == 'group':
        L = lambda n, t, most: isinstance(c.get(n), list) and len(c[n]) <= most and all(isinstance(x, str) and x in rows(t) for x in c[n])
        return s('id') and bool(KEY.fullmatch(c['id'])) and s('path') and is_map(c['path']) and s('near') and c.get('does') in HUNTS \
            and c.get('hard') in (0, 1, 2) and type(c['hard']) is int and isinstance(c.get('woman'), bool) \
            and L('with', 'unitClass', MOST) and L('drops', 'item', 20) \
            and ((s('foe') and c['foe'] in rows('unitClass')) != (s('team') and c['team'] in rows('groupType'))) \
            and (s('foe') or c['does'] != 'hunts' and not c['with'])
    return False


def files_of(c, paths, chests):
    """The map files that a change can touch. chests: the ones that have some."""
    if c['kind'] != 'chest':
        return [c['path']] if c['path'] in paths else []
    return [p for p in sorted(chests) if (c['where'] == 'all' or region(p) == c['where'])]


def group(c, texts, spot):
    """The node of a group of its own. texts: {bounty, name, says}, in French, the language of the map files."""
    q = {'id': c['id'], 'props': {'type': c.get('team') or 'Champions'}, 'units': {'fixedDifficulty': c['hard'], 'difficulty': c['hard']},
         '$cdbtype': 'group', 'movement': {'range': RANGE[c['does']]}}
    if c['drops']:
        q['props']['extraLoot'] = [{'item': i, 'count': 1} for i in c['drops']]
    n = {'type': 'instance', 'name': c['id'], 'props': q, 'x': float(spot.get('x') or 0) + 6, 'y': float(spot.get('y') or 0) + 6}
    if spot.get('z') is not None:
        n['z'] = spot['z']
    if not c.get('foe'):
        q['movement'] = {'range': RANGE['walks'] / 2 if c['does'] == 'walks' else RANGE['waits'], 'aggroRange': 30}
        return n
    if c['does'] == 'hunts':
        q['props']['preventMission'] = True                  # hidden most of the time: no tavern sends anybody after it
    else:
        q['props']['bountyDesc'] = texts['bounty']
    if c['with']:
        q['units']['classes'] = [{'c': x} for x in [c['foe'], *c['with']]]
    q['movement']['aggroRange'] = None
    q['battleRules'] = {'modifiers': 4, 'mode': [None]}
    hunts = c['does'] == 'hunts'
    e = {'id': c['id'] + 'Npc', '$cdbtype': 'element', 'npc': {'unit': c['foe'], 'name': texts['name'], 'flags': 65536},
         'dialog': [{'text': texts['says'], 'choices': [] if hunts else [{'verb': 'DlgAttack', 'props': {}}], 'props': {}, 'id': 'Start', 'notes': ''}],
         'script': HUNT if hunts else ''}
    if hunts:
        e['props'] = {'hidden': True, 'vars': {'huntTimer': True, 'hunting': True, 'defeated': True}}     # what the script may use
    n['children'] = [{'type': 'npc', 'name': 'Champion', 'props': e, 'skin': {'pose': 'IdleEngaged', **({'woman': True} if c['woman'] else {})}}]
    return n


def put(tree, path, changes, texts):
    """Makes the changes that belong in a file. texts: change -> its texts. Returns the ones that found their place."""
    done = []
    shops = None
    for c in changes:
        if c['kind'] == 'shop':
            shops = shops_in(tree) if shops is None else shops
            n = next((n for i, z, n in shops if i == c['id'] and z == c['n']), None)
            if n:
                n['props']['items']['content'] = (n['props']['items'].get('content') or []) + [{'item': c['item'], 'count': c['count']}]
                done.append(c)
        elif c['kind'] == 'chest':
            L = [n for n, *_ in walk(tree) if is_chest(n)]
            for n in L:
                n['props']['items']['content'].append({'loot': c['loot'], 'count': 1})
            if L:
                done.append(c)
        else:
            for n, up, *_ in walk(tree):
                if kind(n) == 'group' and n['props'].get('id') == c['near'] and up:
                    up[-1]['children'].append(group(c, texts(c), n))
                    done.append(c)
                    break
    return done


def groups_in(b):
    """The ids of the groups in a map file."""
    try:
        return {n['props']['id'] for n, *_ in walk(loads(b)) if kind(n) == 'group' and n['props'].get('id')}
    except Bad:
        return set()
