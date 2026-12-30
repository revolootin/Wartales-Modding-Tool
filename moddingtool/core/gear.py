"""What can be made for many items at once: a recipe for each, and a loot table with all of them that human enemies can give too."""
import json

import vary

HUMANS = 'HumanBase HumanBaseEdoran HumanBaseGosenberg HumanBaseHarag HumanBaseAlazar HumanBaseBelerion HumanBaseSkelmar PrisonersSkelmar Plagueridden'.split()
FINE = 100                                                   # for a small chance the weights of the other lines grow by this, once or more
MADE = 'recipes'                                             # the mark of the recipes made here (`by` in mod.json)


def rare(r):
    return r.get('rarity') or 0


def recipes(now, keys):
    """(new recipes, items that have one already, items of a kind that nobody makes). Each is like the recipe of the same kind of item
    that is closest in rarity, and costs nothing to learn: the game knows it from the start only at jobLevel 0 or 1, the others are learnt in the
    Compendium."""
    I, C, models = now.rows('item'), now.rows('craft'), {}
    group = {r['item']: r.get('group') for r in C.values()}
    made = {r['item'] for r in C.values()}
    for r in C.values():
        i = I.get(r['item'])
        if i and r.get('recipe') and r.get('tool'):
            models.setdefault(i.get('type'), []).append((rare(i), r))
    new, have, none = [], [], []
    for k in keys:
        r = I[k]
        if k in made:
            have.append(k)
            continue
        if not models.get(r.get('type')):
            none.append(k)
            continue
        m = min(models[r['type']], key=lambda x: (abs(x[0] - rare(r)), x[0]))[1]
        P = {'feature': r['props']['feature']} if (r.get('props') or {}).get('feature') else {}
        row = dict(item=k, tool=m['tool'], recipe=json.loads(json.dumps(m['recipe'])), props=P, learnCost=[], jobLevel=m.get('jobLevel') or 0)
        g = m.get('group') or group.get((m.get('props') or {}).get('bundle'))
        if g:
            row['group'] = g
        new.append(dict(s='craft', k='%s~%s' % (k, m['tool']), src=list(C)[-1], row=row, by=MADE))
    return new, have, none


def lines(now, keys):
    """The lines of a loot table with the items, all as likely; one that has variations comes together with them."""
    return [dict(dict(loot=vary.VAR + k) if vary.VAR + k in now.rows('loot') else dict(item=k), proba=1, min=1, max=1) for k in keys]


def _groups(now):
    """[(table of what human enemies leave, the tables that bring it with them)]"""
    T = now.rows('loot')
    return [(h, [t for t, r in T.items() if r.get('includes') == h and t not in HUMANS]) for h in HUMANS if h in T]


def human_now(now, k):
    """The chance in % of the table k in what human enemies leave; 0: it is not there."""
    out = []
    for h, _ in _groups(now):
        L = now.rows('loot')[h].get('content') or []
        out.append(100 * sum(x['proba'] for x in L if x.get('loot') == k) / (sum(x['proba'] for x in L) or 1))
    return max(out, default=0)


def humans(base, now, k, percent):
    """[(table, its lines)] so that every human enemy gives one thing of the table k with that chance. 0 takes it out."""
    T, out, p = now.rows('loot'), [], percent / 100
    copy = lambda t: [x for x in json.loads(json.dumps(T[t].get('content') or [])) if x.get('loot') != k]
    for h, more in _groups(now):
        L = {t: copy(t) for t in [h] + more}
        was = {t: (base.rows('loot').get(t) or {}).get('content') or [] for t in L}
        if any(all(c == [dict(x, proba=x['proba'] * FINE ** n) for x in was[t]] for t, c in L.items()) for n in (1, 2, 3, 4)):   # as this made them: from the start again
            L = json.loads(json.dumps(was))
        total = sum(x['proba'] for x in L[h])
        if p:
            while p * total / (1 - p) < FINE:                # too coarse for this chance
                for c in L.values():
                    for x in c:
                        x['proba'] *= FINE
                total *= FINE
            L[h].append(dict(proba=max(1, int(p * total / (1 - p) + .5)), loot=k, min=1, max=1))
        out += [(t, c) for t, c in L.items() if c != (T[t].get('content') or [])]
    return out
