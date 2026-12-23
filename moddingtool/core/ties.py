"""What ties a save to a mod: after playing with it, the game would look in the save for something that is only in the mod.

A changed number leaves nothing behind: the save takes the game's own number again. What does stay in a save is the name of
a thing (an item in the chest, a skill somebody learned, a trait, a status, a title, who a companion is) and what the map
had when it was visited."""
import re

from i18n import N, tr

# table: what of it a save remembers, and how to free the save
KEPT = {
    'item': N('Items that somebody carries or that are in the chest. Without the mod, the game does not know them.'),
    'skill': N('Skills that somebody has learned. Without the mod, the game does not know them.'),
    'trait': N('Traits that somebody has. Without the mod, the game does not know them.'),
    'status': N('Statuses that somebody has at the moment of saving. Without the mod, the game does not know them.'),
    'counter': N('Titles that somebody carries. Without the mod, the game does not know them.'),
    'unitClass': N('Who somebody is: a companion, a prisoner, or an enemy already on the map. Without the mod, the game turns them into a plain civilian.'),
    'groupType': N('Groups of this faction that are already on the map, and gear that belongs to it.'),
}
FREE = {
    'item': N('Sell or destroy them.'), 'skill': N('Respecialise them at the Training Grounds, or take it off with a save editor.'),
    'trait': N('Take it off with a save editor.'), 'status': N('Wait until it ends, or take it off with a save editor.'),
    'counter': N('Pick another title for them.'), 'unitClass': N('Dismiss them or let them go.'), 'groupType': N('Defeat them before you take the mod out. A save from before the mod is the sure way.'),
}
BANNER = re.compile(r'.*/Logo/Logo_\d+_Albedo\.png')


def added(van, doc):
    """{table: rows of doc that the game does not have}, and the ones of the game that doc lacks."""
    more, less = {}, {}
    for s in KEPT:
        a, b = van.rows(s) if s in van.sheets else {}, doc.rows(s) if s in doc.sheets else {}
        if a.keys() != b.keys():
            more[s], less[s] = [k for k in b if k not in a], [k for k in a if k not in b]
    return more, less


def trees(van, doc):
    """{class: skills} that a class can learn (they have a level) and in the game cannot."""
    a, b, out = van.rows('unitClass'), doc.rows('unitClass'), {}
    L = lambda r: {x['skill'] for x in r.get('baseSkills') or () if isinstance(x, dict) and x.get('skill') and x.get('minLevel') is not None}
    for k, r in b.items():
        o = a.get(k)
        if o is not None and o is not r and o.get('baseSkills') != r.get('baseSkills') and (n := L(r) - L(o)):
            out[k] = sorted(n)
    return out


def lost(van, doc):
    """{class: skills} that a class could learn and no longer can."""
    return trees(doc, van)


def cap(doc):
    v = (doc.rows('constant').get('MaxLevelLock') or {}).get('value')
    return v if isinstance(v, (int, float)) else None


def find(van, doc, name, changes=(), files=(), groups=()):
    """[{id, n: what, why, how, list: names, rows: [[table, row]], bad}]. bad: it can break a save even with the mod in use.
    changes: Mod.maps. groups: ids of groups that map files of the mod bring."""
    out = []

    def add(i, n, why, how, rows=(), names=None, bad=False):
        names = names if names is not None else [name(s, k) for s, k in rows]
        out.append(dict(id=i, n=n, why=why, how=how, list=names[:40], more=max(0, len(names) - 40), rows=[list(r) for r in rows][:40], bad=bad))
    more, less = added(van, doc)
    names = {'item': N('New items'), 'skill': N('New skills'), 'trait': N('New traits'), 'status': N('New statuses'), 'counter': N('New titles'),
             'unitClass': N('New classes'), 'groupType': N('New factions')}
    for s in KEPT:
        if more.get(s):
            L = [k for k in more[s] if s != 'skill' or doc.rows(s)[k].get('name')]      # the hidden half of a trait goes with it
            if L:
                add(s, tr(names[s]), tr(KEPT[s]), tr(FREE[s]), [(s, k) for k in L])
    T = trees(van, doc)
    if T:
        L = [(c, k) for c, x in T.items() for k in x if k in van.rows('skill')]
        if L:
            add('tree', tr('Skills added to a class'), tr('Somebody who learns one keeps it in the save, and without the mod it is no longer in the tree of the class. The game may then refuse to open the save.'),
                tr('Before you take the mod out, respecialise them at the Training Grounds.'), [('unitClass', c) for c in dict.fromkeys(c for c, _ in L)],
                ['%s: %s' % (name('unitClass', c), name('skill', k)) for c, k in L])
    a, b = cap(van), cap(doc)
    if a and b and b > a:
        add('cap', tr('Levels above the ones of the game'), tr('Somebody above the last level of the game may stop the save from opening without the mod.'),
            tr('Lower their level with a save editor before you take the mod out.'), [('constant', 'LevelXpValues')], [])
    if len(groups) or any(c['kind'] == 'group' for c in changes):
        L = [c['id'] for c in changes if c['kind'] == 'group'] + sorted(groups)
        who = {c['id']: name('unitClass', c['foe']) if c.get('foe') else name('groupType', c['team']) for c in changes if c['kind'] == 'group'}
        add('map', tr('New groups on the map'), tr('Once your company has been near one, the save keeps a copy of it: every save played with this mod has it.'),
            tr('Defeat them before you take the mod out. A save from before the mod is the sure way.'), [], [who.get(x, x) for x in L])
    if any(BANNER.fullmatch(f) for f in files):
        add('banner', tr('Pictures for the banner'), tr('A banner that uses one of them shows another picture without the mod.'), tr('Pick another picture for the banner in the game.'), [], [])
    L = [(s, k) for s in KEPT for k in less.get(s, ())]
    if L:
        add('gone', tr('Things taken out of the game'), tr('A save that has one of these can break while the mod is in use.'), tr('Use the mod only with a new game.'), [], ['%s (%s)' % (k, s) for s, k in L], True)
    T = lost(van, doc)
    if T:
        add('untree', tr('Skills taken out of a class'), tr('A save where somebody has already learned one can stop working while the mod is in use.'), tr('Respecialise them at the Training Grounds before you start using the mod.'),
            [('unitClass', c) for c in T], ['%s: %s' % (name('unitClass', c), name('skill', k)) for c, x in T.items() for k in x], True)
    return out
