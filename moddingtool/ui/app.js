'use strict';
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ic = n => `<svg class="i"><use href="#${n}"/></svg>`;
const N = s => s;
let TX = {}, LG = 'en';
function T(s, ...a) { let i = 0; return (TX[s] || s).replace(/%[sd]/g, () => a[i++]); }
const num = n => Number(n).toLocaleString(LG, { maximumFractionDigits: 6 });
const dec = v => v === null || v === undefined || v === '' ? '' : Number(v).toLocaleString(LG, { maximumFractionDigits: 6, useGrouping: false });
function read(t) {                               // what was typed, with a comma or a point; NaN when it is not a number
  t = t.trim().replace(/[\s\u00a0]/g, '').replace('−', '-'); const mark = dec(.5)[1], other = mark === ',' ? '.' : ',';
  if (RegExp('^-?[1-9]\\d{0,2}(\\' + other + '\\d{3})+(\\' + mark + '\\d+)?$').test(t)) t = t.split(other).join('');
  t = t.replace(',', '.'); return /^-?(\d+\.?\d*|\.\d+)$/.test(t) ? +t : NaN;
}
const size = b => b >= 1e9 ? num((b / 1e9).toFixed(1)) + ' GB' : b >= 1e6 ? num((b / 1e6).toFixed(1)) + ' MB' : num(Math.max(1, Math.round(b / 1e3))) + ' KB';
const CATS = [['item', N('Items'), 'sword'], ['skill', N('Skills'), 'bolt'], ['status', N('Statuses'), 'shield'], ['trait', N('Traits'), 'user'],
  ['unitClass', N('Classes'), 'helm'], ['groupType', N('Factions'), 'flag'], ['craft', N('Recipes'), 'scroll'], ['loot', N('Loot'), 'chest'], ['counter', N('Titles'), 'star'], ['constant', N('Game rules'), 'rule']];
const S = { st: null, lists: null, cat: 'item', sub: '', q: '', only: 0, all: 0, sel: null, d: null, view: 'quick', qk: null, qg: 0, qq: '', qo: 0, more: false,
  src: 'res.pak', file: 'data.cdb', open: {}, pick: new Set(), kids: {}, hits: null, fq: '', pv: null, conv: { s: 'drop' }, guide: 0, ch: null, chap: 0, done: {}, many: null };
const ICON = {};

// ---- talking to the program
async function api(name, ...args) {
  const r = window.pywebview ? await window.pywebview.api[name](...args)
    : await (await fetch('/api/' + name, { method: 'POST', body: JSON.stringify(args) })).json();
  if (!r.ok) throw new Error(r.error);
  return r;
}
let line = Promise.resolve();
function run(fn, text) {                         // one action at a time, in order; errors are shown
  return line = line.then(async () => {
    const t = setTimeout(() => { $('#busyT').textContent = text || T('One moment…'); $('#busy').classList.add('on'); }, 350);
    try { return await fn(); } catch (e) { toast(e.message || String(e), null, null, true); }
    finally { clearTimeout(t); $('#busy').classList.remove('on'); if (S.tie && !$('#ov').classList.contains('on')) toast(''); }
  });
}
let toastT;
function toast(text, btn, act, bad) {
  const t = $('#toast');
  const tie = S.tie && !bad; if (tie) S.tie = 0;  // the first time that a change ties saves to the mod
  t.innerHTML = ic(bad ? 'warn' : tie && !text ? 'save' : 'ok') + `<span>${esc(text)}${tie ? `${text ? '<br>' : ''}<span class="tie">${esc(T('From now on, saves played with this mod need it.'))}</span>` : ''}</span>` + (btn ? `<button class="s">${esc(btn)}</button>` : '') + (tie ? `<button class="s" data-ties>${esc(T('See why'))}</button>` : '');
  t.className = 'on' + (bad ? ' bad' : '');
  if (btn) t.querySelector('button').onclick = act;
  clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('on'), bad || tie ? 10000 : 6000);
}

// ---- windows
let from = null;
function win(html, cls = '') {
  if (!$('#ov').classList.contains('on')) from = document.activeElement;
  S.dirty = 0; $('#toast').classList.remove('on'); $('#win').className = 'win ' + cls; $('#win').innerHTML = html; $('#ov').classList.add('on');
  $$('header, nav, #news, #body, footer').forEach(e => { e.inert = true; });
  ($('#win [autofocus]') || $('#win .wf .p') || $('#win button')).focus();
}
function leave(then) {                               // Esc, or a click outside: not when it would lose what was done in the window
  if (S.must) return;
  S.then = then; if (!S.hold || !S.dirty) return left();
  if ($('#lv')) return $('#lvN').focus();
  $('#win').insertAdjacentHTML('beforeend', `<div class="errb lv" id="lv" role="alert">${ic('warn')}<span class="g">${esc(T('Close without saving what you did here?'))}</span><button id="lvN">${esc(T('Keep editing'))}</button><button id="lvY">${esc(T('Close without saving'))}</button></div>`);
  $('#lvN').focus();
}
function left() { const f = S.then; S.then = null; shut(); if (f) f(); }
function stay() { S.then = null; $('#lv').remove(); }
const SEARCH = '#pq, #fxQ, #mQ, #dq';
['input', 'change'].forEach(n => document.addEventListener(n, e => { if (S.hold && e.target.closest('#win') && !e.target.matches(SEARCH)) S.dirty = 1; }, true));
document.addEventListener('click', e => { if (S.hold && e.target.closest('#win .wb button, #win .stp button') && !e.target.closest('[data-gk], [data-fg], [data-xl], #fxB')) S.dirty = 1; }, true);
function shut() {
  S.hold = 0; S.dirty = 0; $('#win').onclick = null;
  $('#ov').classList.remove('on'); $$('header, nav, #news, #body, footer').forEach(e => { e.inert = false; });
  if (from && from.isConnected) from.focus();
  if (S.no) { const f = S.no; S.no = null; f(false); }
}
const head = t => `<div class="wh">${esc(t)}<span class="g"></span><button class="ib" data-close title="${esc(T('Close'))}">${ic('x')}</button></div>`;
function ask(title, text, yes) {
  return new Promise(r => {
    win(head(title) + `<div class="wb"><p>${esc(text)}</p></div><div class="wf"><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="yes">${esc(yes)}</button></div>`, 'one sm');
    S.no = r; $('#yes').onclick = () => { S.no = null; shut(); r(true); };
  });
}

// ---- names and numbers
const rowsOf = c => S.lists.cats[c] || (S.lists.rows || {})[c] || [];
const key = (s, k) => s + ':' + k;
const edited = () => new Set([...S.st.touched, ...S.st.new.map(x => [x.s, x.k])].map(x => key(...x)));
const say = v => v === null || v === undefined ? '–' : typeof v === 'number' ? num(v) : v;
const shown = (f, v) => v === null || v === undefined ? '–' : typeof v === 'boolean' ? (v ? T('Yes') : T('No')) : f.kind === 'model' ? f.models.find(m => m[0] === v)?.[1] ?? v : f.kind === 'ref' ? (v === f.v ? f.vn : f.on || v) : f.kind === 'flags' ? f.options.filter((x, i) => v >> i & 1).join(', ') || '–' : f.options ? f.options[v] ?? v : num(v);
function lab(f, vals) {                          // a field in words; its number is X, others in the same line show their value
  if (!f.line) return esc(f.label);
  return esc(f.line).replace(/([+-]?)«(\w+)»(%?)/g, (m, a, t, p) => t === f.tok ? `<i>${a}X${p}</i>` : a + esc(vals && vals[t] !== undefined ? num(vals[t]) : 'X') + p);
}
const plain = f => lab(f).replace(/<[^>]+>/g, '');
function tip(d) {
  const by = Object.fromEntries(d.fields.filter(f => f.tok).map(f => [f.tok, f]));
  return esc(d.d).split('\n').map(l => l.replace(/«(\w+)»/g, (m, t) => {
    const f = by[t]; if (!f) return '…';
    const a = v => num(d.abs || d.s === 'trait' && f.v < 0 && !/[+-]«/.test(l) ? Math.abs(v) : v);
    return f.o !== null && f.v !== f.o ? `<s>${a(f.o)}</s><em class="x">${a(f.v)}</em>` : `<em>${a(f.v)}</em>`;
  })).join('\n');
}
const flat = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();             // macarrao finds Macarrão
const hit = (r, q) => (r.f ??= flat(r.n + '\n' + (r.h || '')) + '\n' + r.k.toLowerCase()).includes(flat(q));

// ---- Edit values
function drawCats() {
  const q = S.q.toLowerCase(), ed = new Set([...edited()].map(x => x.split(':')[0])), other = !CATS.some(c => c[0] === S.cat);
  $('#cats').innerHTML = CATS.filter(c => S.lists.cats[c[0]]).map(([c, n, i]) => {
    const R = rowsOf(c), k = q ? R.filter(r => hit(r, q)).length : R.filter(r => !r.q).length;
    return `<button class="cat ${c === S.cat ? 'on' : ''}" data-c="${c}" title="${esc(T(n))}">${ic(i)}${esc(T(n))}${ed.has(c) ? '<span class="c"></span>' : ''}<span class="n num">${num(k)}</span></button>`;
  }).join('') + `<button class="cat ${other ? 'on' : 'dim'}" id="others" title="${esc(T('Other tables…'))}">${ic('box')}${esc(other ? S.cat : T('Other tables…'))}</button>`;
}
function drawSubs() {
  const subs = S.q ? [] : [...new Set(rowsOf(S.cat).filter(r => S.all || !r.q).map(r => r.sub))].filter(Boolean);
  if (S.sub && !subs.includes(S.sub) && !S.q) S.sub = '';
  $('#subs').innerHTML = subs.length < 2 ? '' : subs.length <= 8
    ? '<div class="seg">' + ['', ...subs].map(s => `<button data-s="${esc(s)}" class="${s === S.sub ? 'on' : ''}">${esc(s || T('All'))}</button>`).join('') + '</div>'
    : `<select id="subsel">${['', ...subs].map(s => `<option value="${esc(s)}" ${s === S.sub ? 'selected' : ''}>${esc(s || T('All groups'))}</option>`).join('')}</select>`;
}
let eye;
function shownRows() {                           // the rows of the list with the search and the filters on
  const q = S.q.toLowerCase(), all = rowsOf(S.cat);
  if (S.only) { const ch = new Set([...edited(), ...S.lists.changed.map(x => key(...x))]); return all.filter(r => ch.has(key(S.cat, r.k)) && (!q || hit(r, q)) && (!S.sub || q || r.sub === S.sub)); }
  return q ? all.filter(r => hit(r, q)) : all.filter(r => (S.all || !r.q) && (!S.sub || r.sub === S.sub));
}
function drawGrid() {
  const G = $('#grid'), q = S.q.toLowerCase(), ed = edited(), md = new Set(S.lists.changed.map(x => key(...x)));
  const all = rowsOf(S.cat), L = shownRows(); G.classList.remove('many');
  const tiles = all.filter(r => r.i).length > all.length * .5, hidden = q || S.only || S.sub ? 0 : all.length - L.length;
  G.className = 'pan' + (tiles && L.length ? '' : ' list') + (S.many ? ' many' : '');
  const cls = r => `${S.many ? S.many.keys.has(r.k) ? 'pk' : '' : r.k === S.sel ? 'on' : ''} ${ed.has(key(S.cat, r.k)) ? 'ch' : ''} ${md.has(key(S.cat, r.k)) ? 'mod' : ''}`;
  const icon = CATS.find(c => c[0] === S.cat)?.[2] || 'box', pic = r => ICON[key(S.cat, r.k)];
  G.innerHTML = !L.length ? `<div class="dim" style="padding:70px 20px;text-align:center">${esc(S.only ? T('Nothing changed here yet.') : q ? T('Nothing here with this name. Look at the numbers beside the other lists.') : T('Nothing here.'))}</div>`
    : L.map(r => tiles
      ? `<button class="tile ${cls(r)}" style="--rr:var(--r${+r.r || 0})" data-k="${esc(r.k)}" title="${esc(r.k)}">${r.tier ? `<span class="stars">${'★'.repeat(r.tier)}</span>` : ''}${pic(r) ? `<img src="${pic(r)}" alt="">` : `<span class="no" ${r.i ? 'data-ic' : ''}>${ic(icon)}</span>`}<span class="nm">${esc(r.n.split(' · ')[0])}</span>${r.h || r.n.includes(' · ') ? `<span class="vr" title="${esc(r.h || r.n.split(' · ')[1])}">${esc(r.h || r.n.split(' · ')[1])}</span>` : ''}</button>`
      : `<button class="lrow ${cls(r)}" data-k="${esc(r.k)}"><span class="g"><span class="t">${esc(r.n)}</span>${r.h ? ` <span class="sm vr">${esc(r.h)}</span>` : ''}<br><small class="dim">${esc(r.k)}${r.sub && !S.sub ? ' · ' + esc(r.sub) : ''}</small></span>${r.v !== undefined && r.v !== null ? `<span class="v num">${num(cv(r))}</span>` : ''}</button>`).join('')
    + (hidden > 0 && !S.all ? `<button class="more q" id="showall">${esc(T('Show %s more that have no name in the game', num(hidden)))}</button>` : '');
  stop();
  eye?.disconnect(); eye = new IntersectionObserver(see, { root: G, rootMargin: '300px' });
  $$('#grid [data-ic]').forEach(e => eye.observe(e));
}
const cv = r => S.cat === 'constant' ? S.st.vals[r.k] ?? r.v : r.v;
function stop() {                                // which row of the list the Tab key stops at
  const B = $$('#grid button'), f = (S.many ? null : B.find(e => e.dataset.k === S.sel)) || B[0];
  B.forEach(e => { e.tabIndex = e === f ? 0 : -1; });
}
$('#grid').addEventListener('keydown', e => {
  const b = e.target.closest('#grid button'), B = $$('#grid button'), i = B.indexOf(b); if (i < 0 || e.ctrlKey || e.altKey) return;
  const wide = Math.max(1, B.filter(x => x.offsetTop === B[0].offsetTop).length), page = Math.max(1, Math.floor($('#grid').clientHeight / (b.offsetHeight + 9))) * wide;
  const j = { ArrowRight: i + 1, ArrowLeft: i - 1, ArrowDown: i + wide, ArrowUp: i - wide, PageDown: Math.min(i + page, B.length - 1), PageUp: Math.max(i - page, 0), Home: 0, End: B.length - 1 }[e.key];
  if (j === undefined) return; e.preventDefault(); const t = B[j]; if (!t) return;
  b.tabIndex = -1; t.tabIndex = 0; t.focus();
});
document.addEventListener('keydown', e => {      // the arrows also change a number, as in any number field
  const t = e.target, d = { ArrowUp: 1, ArrowDown: -1 }[e.key]; if (!d || !t.dataset || !t.dataset.num) return;
  const v = read(t.value); if (isNaN(v)) return; e.preventDefault(); t.value = dec(Math.round((v + d * t.dataset.num) * 1e6) / 1e6); t.dataset.moved = 1;
});
document.addEventListener('focusout', e => { const t = e.target; if (t.dataset?.moved) { delete t.dataset.moved; t.dispatchEvent(new Event('change', { bubbles: true })); } });
let want = new Map(), wantT;
function see(es) {
  for (const e of es) if (e.isIntersecting) { eye.unobserve(e.target); want.set(key(S.cat, e.target.parentNode.dataset.k), 1); }
  clearTimeout(wantT);
  wantT = setTimeout(async () => {
    const ks = [...want.keys()]; want.clear();
    for (let i = 0; i < ks.length; i += 60) {
      let r; try { r = await api('icons', ks.slice(i, i + 60)); } catch { return; }
      Object.assign(ICON, r.icons);
      $$('#grid [data-ic]').forEach(e => { const u = ICON[key(S.cat, e.parentNode.dataset.k)]; if (u) { const m = new Image(); m.src = u; m.alt = ''; e.replaceWith(m); } });
    }
  }, 40);
}
function mark() {                                // selection and dots, without drawing the whole list again
  const ed = edited();
  $$('#grid [data-k]').forEach(e => {
    e.classList.toggle('on', !S.many && e.dataset.k === S.sel); e.classList.toggle('pk', !!S.many && S.many.keys.has(e.dataset.k)); e.classList.toggle('ch', ed.has(key(S.cat, e.dataset.k)));
    const v = e.querySelector('.v'); if (v) { const r = rowsOf(S.cat).find(r => r.k === e.dataset.k); if (r) v.textContent = num(cv(r)); }
  });
}
function field(d, f, vals, L, i, name) {         // L: the list it is in; i, name: its line, when the line is only this
  const ch = f.v !== f.b, dif = f.o !== null && f.v !== f.o, from = f.b ?? f.v, step = f.kind === 'scale' ? .05 : Math.abs(from) < 1 && from ? .05 : from % 1 ? .5 : Math.abs(from) >= 40 && f.kind !== 'enum' ? 5 : 1, a = esc(plain(f));
  const ctl = f.gone ? `<button class="s" data-r>${esc(T('Put back'))}</button>`
    : f.kind === 'bool' ? `<button class="sw ${f.v ? 'on' : ''}" data-sw role="switch" aria-checked="${f.v}" aria-label="${a}"></button>`
      : f.kind === 'ref' ? `<button class="rf" data-ref title="${esc(f.v)}">${esc(f.vn)}</button>`
        : f.kind === 'model' ? `<select data-mo aria-label="${a}">${f.models.map(m => `<option value="${esc(m[0])}" ${m[0] === f.v ? 'selected' : ''}>${esc(m[1])}</option>`).join('')}</select>`
        : f.kind === 'enum' ? `<select data-en aria-label="${a}">${f.options.map((o, i) => `<option value="${i}" ${i === f.v ? 'selected' : ''}>${esc(o)}</option>`).join('')}</select>`
          : `<span class="stp"><button data-d="-${step}" aria-label="${esc(T('Less'))}">−</button><input data-num="${step}" inputmode="decimal" value="${dec(f.v)}" aria-label="${a}"><button data-d="${step}" aria-label="${esc(T('More'))}">+</button></span>`;
  const o = f.inlist ? '' : f.gone ? T('Taken out. Original: %s', shown(f, f.o ?? f.b)) : f.o === null ? T('Not in the original game') : dif ? T('Original: %s', shown(f, f.o)) + (f.b !== f.o && ch ? ' · ' + T('in the mod: %s', shown(f, f.b)) : '') : L ? '' : T('Original');
  const short = f.line ? lab(f, vals) : name === undefined ? L ? esc(f.label.split(' · ').pop()) : lab(f, vals) : `${esc(name)} <span class="dim sm">${esc(f.label.split(' · ').pop())}</span>`;
  const bt = !f.gone && (ch || dif) ? `<button class="ib" data-r title="${esc(T('Back to the original'))}">${ic('undo')}</button>` : f.rm && !f.gone && !L ? `<button class="ib" data-rm title="${esc(T('Take it out: the game then uses its own default'))}">${ic('x')}</button>` : '';
  return `<div class="fl ${dif || ch ? 'ch' : ''} ${i !== undefined ? 'two' : ''}" data-f="${esc(JSON.stringify(f.p))}" data-tk="${f.tok || ''}"><span class="l">${short}</span>${ctl}<span class="bt">${bt}${i !== undefined ? cross(L, i) : ''}</span><span class="o">${esc(o)}</span></div>`
    + (f.calc ? `<div class="warn">${ic('warn')}<span>${esc(T("The skill's script works this number out too. Changing it here may have no effect in the game."))}</span></div>` : '')
    + (f.kind === 'model' ? `<p class="dim sm" style="margin:2px 0 6px">${esc(T('Only the look changes, for all of this class: yours and the enemies.'))}</p>` : f.kind === 'scale' ? `<p class="dim sm" style="margin:2px 0 6px">${esc(T('1 is the size the model was made for, and some were made bigger than others. The space it takes in battle stays the same.'))}</p>` : '');
}
const cross = (L, i) => `<button class="ib" data-lx="${i}" data-lp="${esc(JSON.stringify(L.p))}" title="${esc(T('Take this line out'))}">${ic('x')}</button>`;
const inside = (p, q) => q.length <= p.length && q.every((x, i) => x === p[i]);
function flags(f) {                              // the ones with words of their own and the ones in use; the rest is folded
  const dif = i => (f.v ^ (f.o ?? f.b ?? 0)) >> i & 1, all = f.options.map((o, i) => i).filter(i => f.options[i]), seen = all.some(i => f.known[i]) ? all.filter(i => f.known[i] || f.v >> i & 1 || dif(i)) : [], rest = all.filter(i => !seen.includes(i));
  const chip = i => `<button class="chip ${f.v >> i & 1 ? 'on' : ''} ${dif(i) ? 'ch' : ''}" data-fl="${i}" aria-pressed="${!!(f.v >> i & 1)}" title="${esc(f.help[i])}">${esc(f.options[i])}</button>`;
  return `<div class="fs" data-f="${esc(JSON.stringify(f.p))}"><div class="row"><span class="g dim sm">${esc(f.label)}</span>${f.v !== f.b ? `<button class="ib" data-r title="${esc(T('Back to the original'))}">${ic('undo')}</button>` : ''}</div>${seen.map(chip).join('')}${rest.length && seen.length ? `<details ${S.flags ? 'open' : ''} data-dfl><summary class="dim sm">${esc(T('Other marks of the developers (%s)', rest.length))}</summary><p class="dim sm">${esc(T('These have only the names of the developers. Leave them as they are, unless you know what they do.'))}</p>${rest.map(chip).join('')}</details>` : rest.map(chip).join('')}</div>`;
}
function listed(d, L, vals) {                    // a list of the row: one block a line, with what can be changed in it
  const n = L.p.length, body = L.lines.map((name, i) => {
    const F = d.fields.filter(f => inside(f.p, L.p) && f.p[n] === i && f.kind !== 'flags'), own = F.length === 1;
    return own ? field(d, F[0], vals, L, i, name) : `<div class="li"><div class="row"><b class="g">${esc(name)}</b>${cross(L, i)}</div>${F.map(f => field(d, f, vals, L)).join('')}</div>`;
  }).join('');
  if (!body && !L.ch) return `<div class="row lst0"><span class="g dim">${esc(L.label)}: ${esc(T('none'))}</span><button class="s" data-la="${esc(JSON.stringify(L.p))}">${ic('plus')}${esc(T('Add'))}</button></div>` + (L.p[0] === 'baseSkills' ? tied(d, ['tree', 'untree']) : L.p[0] === 'value' ? tied(d, ['cap']) : '');
  return `<div class="lst ${L.ch ? 'ch' : ''}"><div class="row"><span class="lab g">${esc(L.label)}</span>${L.ch ? `<button class="ib" data-lb="${esc(JSON.stringify(L.p))}" title="${esc(T('This list as it was'))}">${ic('undo')}</button>` : ''}<button class="s" data-la="${esc(JSON.stringify(L.p))}">${ic('plus')}${esc(T('Add'))}</button></div>${body || `<div class="dim sm" style="padding:6px 0">${esc(T('Nothing in this list.'))}</div>`}</div>`
    + (L.p[0] === 'baseSkills' ? tied(d, ['tree', 'untree']) : L.p[0] === 'value' ? tied(d, ['cap']) : '');
}
function drawInsp() {
  if (S.many) return drawMany();
  const d = S.d, I = $('#insp'), top = I.scrollTop, same = I.dataset.k === (d ? key(d.s, d.k) : '');
  I.dataset.k = d ? key(d.s, d.k) : '';
  if (!d) { I.innerHTML = `<div class="dim" style="margin:auto;padding:30px;text-align:center">${esc(T('Pick something on the left to change it.'))}</div>`; return; }
  const vals = Object.fromEntries(d.fields.filter(f => f.tok).map(f => [f.tok, f.v])), free = d.fields.filter(f => !d.lists.some(L => inside(f.p, L.p)) || f.gone), g = n => free.filter(f => f.group === n);
  const me = rowsOf(d.s).find(r => r.k === d.k), sib = d.tier && me ? rowsOf('item').filter(r => r.tier && r.n === me.n) : [], ed = edited();
  const lists = n => d.lists.filter(L => L.group === n && !(d.loot && L.p[0] === 'content')).map(L => listed(d, L, vals)).join('');
  const sec = (t, L, x = '') => L.length || x ? `<div class="sec"><span class="lab">${esc(t)}</span>${L.map(f => field(d, f, vals)).join('')}${x}</div>` : '';
  const more = g('more'), main = g('main'), fl = g('flags'), front = d.s === 'item' ? fl : [], back = d.s === 'item' ? [] : fl, text = tip(d), dif = d.lists.some(L => L.ch) || d.fields.some(f => f.gone || f.o !== null && f.v !== f.o || f.v !== f.b);
  const n = more.length + back.length + d.lists.filter(L => L.group === 'more').length;
  I.innerHTML = `<div class="ihead">${d.icon ? `<img src="${d.icon}" alt="">` : `<span class="no">${ic(CATS.find(c => c[0] === d.s)?.[2] || 'box')}</span>`}<div class="g"><b>${esc(d.n)}</b><span class="dim sm path">${esc(d.id)}${d.own ? ' · ' + esc(T('made by you')) : d.new ? ' · ' + esc(T('added by the mod')) : ''}</span></div></div>`
    + `<div class="acts">${d.texts ? `<button class="s" id="aText">${ic('pen')}${esc(T('Name and texts…'))}</button>` : ''}${d.copy ? `<button class="s" id="aCopy">${ic('copy')}${esc(T('Duplicate…'))}</button>` : ''}${d.vary ? `<button class="s" id="aVary">${ic('many')}${esc(T('Variations…'))}</button>` : ''}${d.own ? `<button class="s" id="aGone">${ic('x')}${esc(T('Take it out of the mod'))}</button>` : ''}${dif && !d.own ? `<button class="s" id="orig">${ic('undo')}${esc(T('Back to the original'))}</button>` : ''}</div>`
    + (sib.length > 1 ? `<div style="padding:0 16px 10px"><div class="seg">${sib.map(r => `<button data-go="${esc(r.k)}" class="${r.k === d.k ? 'on' : ''}">${esc(T('Tier %s', r.tier))}${ed.has(key('item', r.k)) ? ' •' : ''}</button>`).join('')}</div></div>` : '')
    + (d.own ? own(d) : '')
    + (text.trim() ? `<div class="tip"><span class="lab">${esc(T('In the game'))}</span>${text}</div>` : '')
    + (d.s === 'item' ? sec(T('General'), g('general')) : mapSec(d) + sec(T('Look'), g('look'))) + (d.loot ? lootSec(d) : sec(d.s === 'constant' ? T('Value') : T('What it does'), main, lists('main') + (XPS.includes(d.k) && d.s === 'constant' ? `<button data-xpt style="margin-top:8px">${ic('star')}${esc(T('XP table…'))}</button>` : ''))) + (d.s === 'item' ? mapSec(d) : sec(T('General'), g('general')))
    + (front.length ? `<div class="sec"><span class="lab">${esc(T('Yes or no'))}</span>${front.map(flags).join('')}</div>` : '')
    + (n ? `<div class="sec"><details id="more" ${S.more || !main.length && !g('general').length && !lists('main') ? 'open' : ''}><summary class="lab">${esc(T('Everything else'))} (${n})</summary>${back.map(flags).join('')}${more.map(f => field(d, f, vals)).join('')}${lists('more')}</details></div>` : '')
    + (d.fields.length || d.lists.length ? '' : `<div class="sec dim">${esc(d.locked ? T('This one switches parts of the game and its DLCs on and off. The tool leaves it as it is.') : T('There are no numbers to change here. The raw data can still be edited by hand.'))}</div>`)
    + `<div class="sec row" style="margin-top:auto;flex-wrap:wrap">${d.more || d.lists.length ? `<button class="s" id="addp">${ic('plus')}${esc(T('Add a property…'))}</button>` : ''}<button class="q s" id="raw">${ic('file')}${esc(T('Advanced: open the raw data'))}</button></div>`;
  I.scrollTop = same ? top : 0;
  const m = $('#more'); if (m) m.ontoggle = () => { S.more = m.open; }; $$('#insp [data-dfl]').forEach(e => { e.ontoggle = () => { S.flags = e.open; }; });
}
const HOW = {
  skill: N('To give it to somebody: add it to Skills of the class in Classes, or as the skill of an item.'),
  trait: N('To give it to somebody: use a save editor, or let new recruits have it when you create it.'),
};
const tied = (d, ids) => S.st.ties.filter(t => ids.includes(t.id) && t.rows.some(r => r[0] === d.s && r[1] === d.k)).map(t => `<div class="warn">${ic('save')}<span>${esc(t.why)} ${esc(t.how)}</span></div>`).join('');
function own(d) {                                // what to know about something of your own
  return d.s === 'craft' ? '' : d.s === 'loot' ? d.loot.used ? '' : `<div class="warn own">${ic('warn')}<span>${esc(T('Nothing uses this table yet. Press Use it somewhere…, further down.'))}</span></div>` : `<div class="warn own">${ic('save')}<div><span>${esc(T('A save that has this in it needs your mod.'))} ${esc(T('To free the save:'))} ${esc(S.st.ties.find(t => t.id === d.s)?.how || '')}</span>${d.bare ? `<br><span>${esc(T('This class has no weapon or armour yet, so it fights with bare hands.'))}</span><br><button class="s" id="pEq" style="margin-top:6px">${ic('sword')}${esc(T('Give it equipment…'))}</button>` : ''}${HOW[d.s] ? `<br><span>${esc(T(HOW[d.s]))}</span>` : ''}${d.s === 'item' && !d.made?.length && !d.map.length ? `<br><span>${esc(T('To let the player have it: make a recipe, sell it in a shop, or add it to something in Loot.'))}</span><br><button class="s" id="mkRec" style="margin-top:6px">${ic('scroll')}${esc(T('Make a recipe for it…'))}</button>` : ''}</div></div>`;
}

// ---- loot tables: what can come out, with its real chance
const XPS = ['LevelXpValues', 'MaxLevelLock', 'JobXpLevels'];
const pct = x => (x && x < .01 ? '<' + num(.01) : num(+x.toFixed(x < 1 ? 2 : 1))) + '%';
const lootName = x => x.what === 'type' ? T('Any item of the kind %s', x.n) : x.what === 'loot' ? T('Table: %s', x.n) : x.n;
function lootSec(d) {
  const L = d.loot, li = d.lists.find(x => x.p[0] === 'content'), link = (s, k, t) => `<button class="rf" data-g="${esc(JSON.stringify([s, k]))}">${esc(t)}</button>`;
  const inp = (x, f, t) => `<label><span class="dim sm">${esc(t)}</span><input type="number" min="0" step="1" data-lf="${f}" value="${x[f] ?? ''}" placeholder="–"></label>`;
  const mine = L.lines.filter(x => !x.of), theirs = L.lines.filter(x => x.of);
  return `<div class="sec"><div class="row"><span class="lab g">${esc(T('What can come out'))}</span>${li?.ch && !d.own ? `<button class="ib" data-lb="[&quot;content&quot;]" title="${esc(T('This list as it was'))}">${ic('undo')}</button>` : ''}</div><p class="dim sm" style="margin:4px 0 8px">${esc(T('Each time, the game draws one of these lines. A bigger weight comes out more often.'))}</p>`
    + mine.map(x => `<div class="lt" data-lt="${x.i}"><div class="row"><b class="g">${x.what === 'loot' ? link('loot', x.to, lootName(x)) : esc(lootName(x))}</b><span class="pc num">${pct(x.pct)}</span><button class="ib" data-lx="${x.i}" data-lp="[&quot;content&quot;]" title="${esc(T('Take this line out'))}">${ic('x')}</button></div><div class="pb"><i style="width:${x.pct}%"></i></div><div class="l4">${inp(x, 'proba', T('Weight'))}${x.what ? inp(x, 'min', T('At least')) + inp(x, 'max', T('At most')) + (x.what === 'loot' ? '' : `<label><span class="dim sm">${esc(T('Quality'))}</span><select data-lf="rarity"><option value="">${esc(T('Any'))}</option>${L.quality.map((q, i) => `<option value="${i}" ${x.rarity === i ? 'selected' : ''}>${esc(q)}</option>`).join('')}</select></label>`) : ''}</div>${x.only ? `<span class="dim sm">${esc(T('This line has a condition of its own, so it does not always take part.'))}</span>` : ''}</div>`).join('')
    + `<div class="acts la"><span class="dim sm">${esc(T('Add:'))}</span>${[['item', T('An item')], ['type', T('A kind of item')], ['loot', T('Another table')], ['', T('Nothing')]].map(([k, t]) => `<button class="s" data-ln="${k}">${ic('plus')}${esc(t)}</button>`).join('')}</div>`
    + (L.chain.length ? `<div class="lst"><div class="row"><span class="g sm">${esc(T('Draws together with'))}</span>${link('loot', L.chain[0][0], L.chain[0][1])}<button class="ib" id="lInO" title="${esc(T('Take it out'))}">${ic('x')}</button></div>${theirs.map(x => `<div class="row sm dim" style="padding:3px 0"><span class="g">${esc(lootName(x))}</span><span class="num">${pct(x.pct)}</span></div>`).join('')}</div>` : `<button class="s q" id="lIn">${ic('plus')}${esc(T('Draw together with the lines of another table…'))}</button>`) + '</div>'
    + `<div class="sec"><span class="lab">${esc(T('Who uses it'))} (${num(L.used)})</span><div class="acts" style="padding:8px 0">${L.users.map(u => u.m !== undefined ? `<span class="chg">${ic('chest')}<span>${esc(u.n)}</span><button class="x" data-xm="${u.m}" title="${esc(T('Take it out'))}">×</button></span>` : `<button class="s" data-g="${esc(JSON.stringify([u.s, u.k]))}" title="${esc(u.k)}">${esc(u.n)} <span class="dim">${esc(u.t)}</span></button>`).join('') || `<span class="dim sm">${esc(T('Nothing in the data. Some places on the map may use it.'))}</span>`}</div><button class="s" id="lUse">${ic('plus')}${esc(T('Use it somewhere…'))}</button></div>`;
}
async function lootAdd(what) {
  const k = S.d.k; if (!what) return shownAgain(await api('loot_line', k, null));
  const r = await api('loot_choices', k, what);
  pickWin(what === 'item' ? T('Add an item') : what === 'type' ? T('Add a kind of item') : T('Add another table'), named(r), to => run(async () => shownAgain(await api('loot_line', k, what, to))), what === 'type' ? T('The game picks any item of this kind that fits the level of the place.') : '');
}
function lootUse() {
  const k = S.d.k, W = { human: [S.d.loot.human ? T('Human enemies: %s%', num(S.d.loot.human)) : T('Human enemies'), T('Every human enemy that you defeat, with a chance that you choose.')], group: [T('A group of enemies'), T('Drawn besides what the group already gives, for each enemy defeated.')], class: [T('A class'), T('In place of the table that the class has now.')], loot: [T('Another loot table'), T('As one more line of it.')], chest: [T('Chests on the map'), T('Drawn besides what the chest already gives, in every chest of the game or of one region.')] };
  win(head(T('Use it somewhere')) + `<div class="wb">${Object.entries(W).map(([w, [t, x]]) => `<button class="act" data-lw="${w}"><span class="em">${ic(w === 'group' || w === 'human' ? 'user' : w === 'class' ? 'helm' : 'chest')}</span><span><b>${esc(t)}</b><span class="dim sm">${esc(x)}</span></span></button>`).join('')}</div>`, 'one sm');
  $('#win').onclick = e => { const b = e.target.closest('[data-lw]'); if (!b) return; const w = b.dataset.lw; $('#win').onclick = null; if (w === 'human') return humanWin();
    run(async () => { const r = await api('loot_places', k, w); pickWin(W[w][0], r.rows.map(x => [x[0], x[1], w === 'chest' ? x[2] : x[0] + (x[2] ? ' · ' + T('now: %s', x[2]) : '')]), to => run(async () => shownAgain(await api('loot_use', k, w, to))), W[w][1]); }, w === 'chest' ? T('Reading the map of the game…') : ''); };
}
function lootNew() {
  win(head(T('New loot table')) + `<div class="wb"><p>${esc(T('It starts empty. Add what can come out, and then choose where the game uses it.'))}</p><label class="xf"><span class="dim sm">${esc(T('Name of the new one'))}</span><input type="text" id="cn" maxlength="80" autofocus></label><p class="dim sm">${esc(T('To start from a table of the game instead, pick it in Loot and press Duplicate….'))}</p></div><div class="wf"><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="cGo">${ic('plus')}${esc(T('Create'))}</button></div>`, 'one sm');
  const go = () => run(async () => { const r = await api('new_loot', $('#cn').value); shut(); took(r); S.view = 'edit'; S.only = 0; S.q = $('#q').value = ''; await pick(r.k, 'loot'); draw(); });
  $('#cGo').onclick = go; $('#cn').onkeydown = e => { if (e.key === 'Enter') go(); };
}

// ---- Quick settings
const qAll = () => S.qk.groups.flatMap(g => g.rows);
function drawQuick() {
  const K = S.qk; if (!K) return;
  const q = flat(S.qq), free = q || S.qo, L = $('#ql'), y = L.scrollTop, act = document.activeElement?.closest?.('#ql [data-q]') && [document.activeElement.closest('[data-q]').dataset.q, document.activeElement.dataset.qi];
  const has = x => (!q || flat(x.n + '\n' + x.d).includes(q)) && (!S.qo || x.st === 'on' || x.st === 'hand' || x.st === 'mod');
  $('#qc').innerHTML = K.groups.map((g, i) => { const c = g.rows.filter(x => x.st === 'on').length, m = g.rows.filter(has).length; return `<button class="cat ${!free && i === S.qg ? 'on' : ''}" data-qg="${i}" title="${esc(g.t)}">${ic(g.i)}${esc(g.t)}${c ? '<span class="c"></span>' : ''}<span class="n num">${num(free ? m : g.rows.length)}</span></button>`; }).join('')
    + `<div class="qt"><span class="lab">${esc(T('Tables'))}</span><button class="cat" data-xpt>${ic('star')}${esc(T('XP table…'))}</button><button class="cat" id="qLoot">${ic('chest')}${esc(T('Loot tables'))}</button><button class="cat" id="qLNew">${ic('plus')}${esc(T('New loot table…'))}</button><button class="cat" data-sg>${ic('user')}${esc(T('Starting groups…'))}</button><button class="cat" id="qNote">${ic('pen')}${esc(T('Title screen message…'))}</button></div>`;
  $('#qs').innerHTML = `<span class="lab">${esc(T('My sets'))}</span>${K.sets.map((s, i) => `<span class="qk ${s.on ? 'on' : ''}"><button data-qset="${i}" aria-pressed="${s.on}" title="${esc(s.d)}">${esc(s.n)}</button><button class="x" data-qoff="${i}" title="${esc(T('Delete this set'))}">×</button></span>`).join('') || `<span class="dim sm">${esc(T('Keep the settings you use most, to have them in another mod with one click.'))}</span>`}<span class="g"></span>${K.used ? `<button class="s" id="qKeep">${ic('plus')}${esc(T('Keep these settings…'))}</button>` : ''}${K.used ? `<button class="s" id="qNone">${ic('undo')}${esc(T('All as in the game'))}</button>` : ''}`;
  const G = free ? K.groups.filter(g => g.rows.some(has)) : [K.groups[S.qg]];
  L.innerHTML = G.map(g => `${free ? `<h3 class="lab">${esc(g.t)}</h3>` : ''}<div class="qg">${g.rows.filter(has).map(card).join('')}</div>`).join('') || `<div class="dim" style="padding:70px 20px;text-align:center">${esc(q ? T('No setting with this name. Every other number is in Edit values.') : T('Nothing changed here yet.'))}</div>`;
  if (G.length) L.insertAdjacentHTML('beforeend', `<p class="dim sm" style="margin:14px 4px">${esc(T('Settings with the mark Tried in the game were used in a real campaign. The others were read in the data and the code of the game, but not played with yet. Try a mod before you share it.'))}</p>`);
  $$('#qo button').forEach(b => b.classList.toggle('on', +b.dataset.qo === S.qo));
  L.scrollTop = y; if (act && act[1]) $(`#ql [data-q="${act[0]}"] [data-qi="${act[1]}"]`)?.focus({ preventScroll: true });
}
function card(x) {
  const on = x.st === 'on', a = esc(x.n), u = x.kind === 'x' ? '×' : x.unit || '';
  const ctl = x.kind === 'on' ? `<button class="sw ${x.v ? 'on' : ''}" data-qi="s" role="switch" aria-checked="${x.v}" aria-label="${a}"></button><span class="dim">${x.v ? esc(T('Yes')) : esc(T('No'))}</span>`
    : x.kind === 'pick' ? `<select data-qi="p" aria-label="${a}"><option value="">${esc(x.st === 'hand' ? '–' : T('As in the game'))}</option>${x.options.map((o, i) => `<option value="${i}" ${x.v === i ? 'selected' : ''}>${esc(o)}</option>`).join('')}</select>`
      : `<input type="range" data-qi="r" style="--p:${(x.v - x.lo) / (x.hi - x.lo) * 100}%" min="${x.lo}" max="${x.hi}" step="${x.step}" value="${x.v}" aria-label="${a}"><span class="qn"><input data-num="${x.step}" inputmode="decimal" data-qi="n" value="${x.st === 'hand' ? '' : dec(x.v)}" placeholder="–" aria-label="${a}"><span class="dim">${u}</span></span>`;
  const note = x.st === 'hand' ? T('Your mod changes some of its numbers one by one, so there is no single value to show. Moving it here replaces them.') : x.st === 'mod' ? T('The mod you opened already changes this. Here you start from what it has.') : '';
  return `<div class="qx pan ${on ? 'ch' : ''}" data-q="${x.id}"><div class="row"><b class="g">${a}</b>${x.tried ? `<span class="tag k">${esc(T('Tried in the game'))}</span>` : ''}${on || x.st === 'hand' ? `<button class="ib" data-qi="z" title="${esc(T('As in the game'))}">${ic('undo')}</button>` : ''}</div><p class="dim">${esc(x.d)}</p>${x.each ? `<p class="dim sm">${esc(T('In the game:'))} ${x.each.map(([d, w]) => `${esc(d)}: <b>${esc(w)}</b>`).join(' · ')}</p>` : ''}<div class="qr">${ctl}</div><div class="row sm qf"><span class="dim g">${x.kind === 'x' || x.kind === 'n' ? esc(T('In the game: %s', num(x.std) + u)) : ''}</span>${x.xp ? `<button class="s q" data-xpt>${esc(T('XP table…'))}</button>` : ''}<button class="s q" data-qsee="${x.id}">${esc(T('See the values'))}</button></div>${note ? `<div class="warn">${ic('warn')}<span>${esc(note)}</span></div>` : ''}${x.warn && on ? `<div class="warn">${ic('warn')}<span>${esc(x.warn)}</span></div>` : ''}</div>`;
}
async function setQuick(v) { const r = await api('quick_set', v); S.qk = r.quick; took(r); if (S.sel) S.stale = 1; draw(); return r; }
function keepWin() {                             // the settings in use, with a name
  const have = () => S.qk.sets.some(s => s.n === $('#kn').value.trim().replace(/\s+/g, ' '));
  win(head(T('Keep these settings')) + `<div class="wb"><p>${esc(T('They stay in the tool with a name. In any mod, one click on it brings them all.'))}</p><p class="gold sm">${S.st.easy.map(x => esc(x.n + ' ' + x.v)).join('<br>')}</p><label class="xf"><span class="dim sm">${esc(T('Name of the set'))}</span><input type="text" id="kn" maxlength="40" autofocus></label><p class="sm dim" id="kw"></p></div><div class="wf"><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="kg">${esc(T('Keep'))}</button></div>`, 'one sm');
  const go = () => { const n = $('#kn').value.trim(); if (!n) return $('#kn').focus(); run(async () => { S.qk = (await api('keep_set', n)).quick; shut(); drawQuick(); }); };
  $('#kn').oninput = () => { $('#kw').textContent = have() ? T('There is one with this name. It will be replaced.') : ''; };
  $('#kg').onclick = go; $('#kn').onkeydown = e => { if (e.key === 'Enter') go(); };
}
async function seeQuick(id) {
  const r = await api('quick_look', id), w = x => x === null || x === undefined ? '–' : typeof x === 'number' ? num(x) : x;
  win(head(r.n) + `<div class="wb"><p>${esc(r.total === 1 ? T('It changes one value.') : T('It changes %s values. Click one to open it in Edit values.', num(r.total)))}</p><table class="dt"><thead><tr class="dim sm"><td>${esc(T('Where'))}</td><td>${esc(T('What'))}</td><td>${esc(T('Original'))}</td><td>${esc(T('Now'))}</td></tr></thead><tbody>${r.rows.map(([s, k, n, t, o, v]) => `<tr><td><button class="rf" data-g="${esc(JSON.stringify([s, k]))}" title="${esc(k)}">${esc(n)}</button></td><td>${esc(t)}</td><td class="num">${esc(w(o))}</td><td class="num">${esc(w(v))}</td></tr>`).join('')}</tbody></table>${r.total > r.rows.length ? `<p class="dim">${esc(T('and %s more', num(r.total - r.rows.length)))}</p>` : ''}</div><div class="wf"><span class="g"></span><button class="p" data-close>${esc(T('Close'))}</button></div>`, 'one');
}

// ---- the XP table
async function xpWin() {
  const r = await api('levels'), X = r.xp, J = r.jobs;
  win(head(T('XP table')) + `<div class="wb xp"><div class="xl"><table><thead><tr class="dim sm"><td>${esc(T('Level'))}</td><td>${esc(T('XP to reach it'))}</td><td>${esc(T('Original'))}</td><td>${esc(T('In all'))}</td></tr></thead><tbody id="xb"></tbody></table></div><div><span class="lab">${esc(T('Highest level'))}</span><div class="row" style="margin:8px 0 14px"><span class="stp"><button id="xm" aria-label="${esc(T('Less'))}">−</button><input type="number" id="xc" min="${r.least}" max="${r.most}" step="1" aria-label="${esc(T('Highest level'))}"><button id="xp" aria-label="${esc(T('More'))}">+</button></span><span class="dim sm">${esc(T('from %s to %s', r.least, r.most))}</span></div>
<span class="lab">${esc(T('Change all of them'))}</span><div class="row" style="margin:8px 0 14px"><input data-num="5" inputmode="decimal" id="xk" value="100" style="width:80px" aria-label="${esc(T('Change all of them'))}"><span>%</span><button id="xa">${esc(T('Apply'))}</button><button class="q" id="xo">${esc(T('As in the game'))}</button></div>
<span class="lab">${esc(T('Professions'))}</span><p class="dim sm" style="margin:4px 0 6px">${esc(T('XP that a profession asks for at each of its levels.'))}</p><div class="l4" id="xj">${J.map((v, i) => `<label><span class="dim sm">${esc(T('Level %s', i + 2))}</span><input type="number" min="1" step="1" data-xj="${i}" value="${v}"></label>`).join('')}</div>
<div class="warn" style="margin-top:16px">${ic('warn')}<span>${esc(T('Classes gain no new skills above level 15, only attributes. A save with a companion above level 15 may not open without the mod. Not tried in long games yet: use a copy of your save.'))}</span></div></div></div><div class="wf"><span class="dim sm g">${esc(T('The game adds the scale of each class to these numbers.'))}</span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="xs">${esc(T('Save'))}</button></div>`); S.hold = 1;
  const orig = i => i < r.base.length ? r.base[i] : null, sums = () => { let t = 0; $$('#xb .xt').forEach((e, i) => { t += +X[i + 1] || 0; e.textContent = num(t); }); };
  const put = () => { $('#xc').value = X.length; $('#xb').innerHTML = X.map((v, i) => i ? `<tr class="${v !== orig(i) ? 'ch' : ''}"><td><b>${i + 1}</b></td><td><input type="number" min="1" step="1" data-xi="${i}" value="${v}" aria-label="${esc(T('Level %s', i + 1))}"></td><td class="dim num">${orig(i) === null ? esc(T('new')) : num(orig(i))}</td><td class="num xt"></td></tr>` : '').join(''); sums(); };
  const cap = n => { n = Math.max(r.least, Math.min(r.most, Math.round(n) || X.length)); const st = Math.max(0, X.at(-1) - X.at(-2)); while (X.length < n) X.push(Math.min(1e6, X.at(-1) + st)); X.length = n; put(); };
  put();
  $('#xm').onclick = () => cap(X.length - 1); $('#xp').onclick = () => { cap(X.length + 1); $('.xl').scrollTop = 1e6; }; $('#xc').onchange = e => cap(+e.target.value);
  $('#xa').onclick = () => { const k = read($('#xk').value); if (!(k > 0)) return $('#xk').focus(); X.forEach((v, i) => { if (i) X[i] = Math.min(1e6, Math.max(1, Math.round(v * k / 100))); }); $('#xk').value = 100; put(); };
  $('#xo').onclick = () => { X.length = 0; X.push(...r.base); r.jobs0.forEach((v, i) => { J[i] = v; $(`[data-xj="${i}"]`).value = v; }); put(); };
  $('#xb').oninput = e => { const i = +e.target.dataset.xi; X[i] = +e.target.value; e.target.closest('tr').classList.toggle('ch', X[i] !== orig(i)); sums(); }; $('#xj').oninput = e => { J[+e.target.dataset.xj] = +e.target.value; };
  $('#xs').onclick = () => run(async () => { const x = await api('set_levels', X, J); shut(); S.qk = x.quick; took(x); await same(); draw(); });
}

// ---- the starting groups
async function startWin(k, keep) {                // keep: {group: its team, items and open}, what was changed here and not saved yet
  const r = await api('starts'), G = r.groups, D = keep || {}, by = Object.fromEntries(G.map(g => [g.k, g])), copy = x => JSON.parse(JSON.stringify(x));
  const part = g => copy({ team: g.team, items: g.items, open: g.open }), same = (a, b) => JSON.stringify(a) === JSON.stringify(b), names = Object.assign(S.sgn = S.sgn || {}, r.names);
  k = by[k] ? k : G[0].k; let bad = {}, seq = 0;
  const now = () => D[k] || part(by[k]), set = f => { const x = D[k] = D[k] || part(by[k]); f(x); if (same(x, part(by[k]))) delete D[k]; }, changed = g => !same(D[g.k] || part(g), part(g.was)) || g.texts;
  win(head(T('Starting groups')) + `<div class="wb"><div class="pan" id="gL"></div><div class="col" id="gR"></div></div><div class="wf"><span class="dim sm g">${esc(T('Only new campaigns use this. The ones that you have already begun do not change.'))}</span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="gS">${esc(T('Save'))}</button></div>`, 'sg'); S.hold = 1; S.dirty = Object.keys(D).length;
  const left = () => { $('#gL').innerHTML = G.map(g => `<button class="cat ${g.k === k ? 'on' : ''}" data-gk="${esc(g.k)}"><span class="g">${esc(g.n)}${g.dlc ? ` <span class="tag">${esc('DLC ' + g.dlc)}</span>` : ''}${(D[g.k] || g).open ? '' : ` <span class="tag">${esc(T('Locked'))}</span>`}</span>${changed(g) ? '<span class="c"></span>' : ''}</button>`).join(''); $('#gS').disabled = !Object.keys(D).length || !!Object.keys(D).some(x => bad[x]); };
  const warn = () => { const b = bad[k] ?? (D[k] ? '' : by[k].trouble); $('#gW').innerHTML = b ? `<div class="warn bad">${ic('warn')}<span>${esc(b)}</span></div>` : ''; };
  const check = async () => { const n = ++seq, at = k, x = await api('start_check', now().team); if (n !== seq || at !== k || !$('#gW')) return; bad[k] = x.trouble || ''; warn(); left(); };
  const opt = (L, v, none) => (none ? `<option value="">${esc(none)}</option>` : '') + L.map(([i, n]) => `<option value="${esc(i)}" ${i === v ? 'selected' : ''}>${esc(n)}</option>`).join('');
  const right = () => {
    const g = by[k], x = now(), y = $('#gR').scrollTop;
    $('#gR').innerHTML = `<div class="row"><b class="g gn">${esc(g.n)}</b>${changed(g) ? `<button class="s" id="gB">${ic('undo')}${esc(T('As in the game'))}</button>` : ''}<button class="s" id="gT">${ic('pen')}${esc(T('Name, story and company names…'))}</button></div>`
      + (g.dlc ? `<p class="dim sm">${esc(T('This group belongs to a DLC: only who owns it can choose it.'))}</p>` : '')
      + (g.was.open ? '' : `<div class="row gl"><button class="sw ${x.open ? 'on' : ''}" id="gO" role="switch" aria-checked="${x.open}" aria-label="${esc(T('Open from the start'))}"></button><div class="g"><b>${esc(T('Open from the start'))}</b><div class="dim sm">${esc(T('In the game it has to be unlocked first. This adds the text files of every language to the mod, about 50 MB.'))}</div></div></div>`)
      + `<span class="lab">${esc(T('Companions'))}</span><div class="gt">${x.team.map((c, i) => `<div class="gc" data-gi="${i}"><span class="no num">${i + 1}</span><select data-gc aria-label="${esc(T('Class of companion %s', i + 1))}">${opt(r.classes, c.cls)}</select>${c.cls === r.horse ? `<span class="dim sm g2">${esc(T('The Horse of the Horseman.'))}</span>` : `<select data-gj aria-label="${esc(T('Profession of companion %s', i + 1))}">${opt(r.jobs, c.trait, T('No profession'))}</select><label class="row sm"><input type="checkbox" data-gh ${c.rider ? 'checked' : ''}>${esc(r.rider)}</label>`}</div>`).join('')}</div><div id="gW"></div>
<p class="dim sm">${esc(T('Their looks, names and traits are drawn when the campaign begins. One of the four is always a woman.'))}</p>
<span class="lab">${esc(T('What they begin with'))}</span><p class="dim sm">${esc(T('Added to what every company gets. A number below 0 takes away.'))}</p><div class="gi">${x.items.map((t, i) => `<div class="gx" data-gx="${i}"><div class="g"><b>${esc(names[t.item] || t.item)}</b>${r.notes[t.item] ? `<div class="dim sm">${esc(r.notes[t.item])}</div>` : ''}</div><input type="number" step="1" value="${t.count}" data-gn aria-label="${esc(T('How many'))}"><label class="row sm"><input type="checkbox" data-gf="stolen" ${t.stolen ? 'checked' : ''}>${esc(T('Stolen'))}</label><label class="row sm" title="${esc(T('The screen of a new campaign does not show it.'))}"><input type="checkbox" data-gf="hidden" ${t.hidden ? 'checked' : ''}>${esc(T('Surprise'))}</label><button class="ib" data-gz title="${esc(T('Take it out'))}">${ic('x')}</button></div>`).join('') || `<p class="dim">${esc(T('Nothing more.'))}</p>`}</div><button class="s" id="gA" style="align-self:flex-start">${ic('plus')}${esc(T('Add an item'))}</button>`;
    warn(); $('#gR').scrollTop = y;
  };
  const again = () => { right(); left(); }, back = () => startWin(k, D);
  again(); for (const x of Object.keys(D)) bad[x] = (await api('start_check', D[x].team)).trouble || ''; warn(); left();
  $('#gL').onclick = e => { const b = e.target.closest('[data-gk]'); if (b) { k = b.dataset.gk; again(); $('#gR').scrollTop = 0; } };
  const save = async () => { const x = await api('set_starts', D); S.qk = (await api('quick')); took(x); };
  $('#gR').onclick = e => {
    const q = s => e.target.closest(s);
    if (q('#gO')) { set(x => { x.open = !x.open; }); again(); $('#gO').focus(); }
    else if (q('[data-gz]')) { const i = +q('[data-gx]').dataset.gx; set(x => x.items.splice(i, 1)); again(); }
    else if (q('#gB')) run(async () => { delete D[k]; delete bad[k]; const x = await api('set_starts', { [k]: null }); took(x); draw(); await back(); });
    else if (q('#gT')) run(async () => { if (Object.keys(D).length) { await save(); for (const x in D) delete D[x]; draw(); } await textWin({ s: 'startChoice', k }, back); S.no = () => setTimeout(() => run(back)); });
    else if (q('#gA')) run(async () => {
      const L = await api('start_items'), have = new Set(now().items.map(t => t.item)); let to = null;
      pickWin(T('Add an item'), L.rows.filter(t => !have.has(t[0])), i => { to = i; });
      S.no = () => setTimeout(() => { if (to) { names[to] = L.rows.find(t => t[0] === to)[1]; set(x => x.items.push({ item: to, count: to === 'StartTire' ? -50 : 1, stolen: false, hidden: false })); } run(back); });
    });
  };
  $('#gR').onchange = e => {
    const t = e.target, c = t.closest('[data-gi]'), g = t.closest('[data-gx]');
    if (c) {
      const i = +c.dataset.gi;
      set(x => { const m = x.team[i];
        if (t.matches('[data-gc]')) { m.cls = t.value; if (m.cls === r.horse) { m.trait = null; m.rider = false; } }
        if (t.matches('[data-gj]')) m.trait = t.value || null;
        if (t.matches('[data-gh]')) m.rider = t.checked; });
      const f = [...t.attributes].find(a => a.name.startsWith('data-g')).name; again(); $(`[data-gi="${i}"] [${f}]`)?.focus(); check();
    } else if (g) {
      const i = +g.dataset.gx;
      if (t.matches('[data-gn]')) { const n = Math.round(+t.value); if (!n || Math.abs(n) > 100000) { t.value = now().items[i].count; toast(T('A whole number that is not 0 works here.')); return; } t.value = n; set(x => { x.items[i].count = n; }); }
      else set(x => { x.items[i][t.dataset.gf] = t.checked; });
      left(); if (changed(by[k]) !== !!$('#gB')) right();
    }
  };
  $('#gS').onclick = () => run(async () => { await save(); shut(); await same(); draw(); toast(T('Saved. Begin a new campaign to see it.'), T('Undo'), undo); });
}

// ---- many at once
function drawMany() {
  const M = S.many, I = $('#insp'), L = M.look, n = M.keys.size; I.dataset.k = '';
  const F = L ? L.fields : [], nums = F.filter(f => f.kind !== 'flags'), f = nums.find(f => JSON.stringify(f.p) === M.p) || nums[0];
  if (f) M.p = JSON.stringify(f.p);
  const isN = f && (f.kind === 'int' || f.kind === 'float'), op = !f ? '' : (isN ? M.op : M.op === 'remove' ? 'remove' : 'set') === 'remove' && !f.rm ? 'set' : isN ? M.op : M.op === 'remove' ? 'remove' : 'set';
  const now = f && f.min !== undefined ? f.min === f.max ? T('now: %s', shown(f, f.min)) : T('now: from %s to %s', num(f.min), num(f.max)) : '';
  I.innerHTML = `<div class="ihead"><span class="no">${ic('many')}</span><div class="g"><b>${esc(n === 1 ? T('1 selected') : T('%s selected', num(n)))}</b><span class="dim sm">${esc(T('Click on the list to add or take out.'))}</span></div><button class="ib" id="mOff" title="${esc(T('Close'))}">${ic('x')}</button></div>
<div class="acts"><button class="s" id="mAll">${esc(T('Select all shown (%s)', num(shownRows().length)))}</button><button class="s" id="mNone" ${n ? '' : 'disabled'}>${esc(T('Select none'))}</button>${n && S.cat === 'item' ? `<button class="s" id="mVary">${ic('many')}${esc(T('Variations…'))}</button><button class="s" id="mRec">${ic('anvil')}${esc(T('Recipes…'))}</button><button class="s" id="mTab">${ic('chest')}${esc(T('Loot table…'))}</button>` : ''}</div>`
    + (!n ? `<div class="dim" style="margin:auto;padding:30px;text-align:center">${esc(T('Search or pick a group first, then select all shown. One change goes to all of them.'))}</div>`
      : !L ? '' : (f ? `<div class="sec"><span class="lab">${esc(T('Change a value in all of them'))}</span><div class="mf"><select id="mP" aria-label="${esc(T('What to change'))}">${nums.map(x => `<option value="${esc(JSON.stringify(x.p))}" ${x === f ? 'selected' : ''}>${esc(x.label)} (${num(x.have)})</option>`).join('')}</select>
<span class="dim sm">${esc(T('%s of %s have it', num(f.have), num(L.count)))}${now ? ' · ' + esc(now) : ''}</span>
<select id="mO" aria-label="${esc(T('How'))}">${[['set', T('Set to')], ...(isN ? [['add', T('Add (or take off, with -)')], ['percent', T('Change by %')]] : []), ...(f.rm ? [['remove', T('Take it out')]] : [])].map(([v, x]) => `<option value="${v}" ${v === op ? 'selected' : ''}>${esc(x)}</option>`).join('')}</select>
${op === 'remove' ? `<span class="dim sm">${esc(T('The game then uses its own default.'))}</span>` : f.kind === 'bool' ? `<select id="mV"><option value="1">${esc(T('Yes'))}</option><option value="0">${esc(T('No'))}</option></select>` : f.kind === 'enum' ? `<select id="mV">${f.options.map((o, i) => `<option value="${i}">${esc(o)}</option>`).join('')}</select>` : `<input data-num="1" inputmode="decimal" id="mV" aria-label="${esc(T('Value'))}" placeholder="${esc(op === 'percent' ? T('for example 20 or -20') : '')}">`}
${op === 'set' && f.rm && f.have < L.count ? `<label class="row sm"><input type="checkbox" id="mAlso" ${M.also ? 'checked' : ''}>${esc(T('Also give it to the %s without it', num(L.count - f.have)))}</label>` : ''}<button class="p" id="mGo">${esc(T('Apply to %s', num(op === 'set' && f.rm && M.also ? L.count : f.have)))}</button></div></div>` : '')
      + F.filter(f => f.kind === 'flags').map(f => `<div class="sec" data-mf="${esc(JSON.stringify(f.p))}"><span class="lab">${esc(T('Yes or no'))} · ${esc(f.label)}</span><p class="dim sm" style="margin:4px 0 6px">${esc(T('The number says how many have it. Click to give it to all, or to take it from all.'))}</p>${f.options.map((o, i) => o ? `<button class="chip ${f.on[i] === L.count ? 'on' : f.on[i] ? 'some' : ''}" data-mb="${i}" data-to="${f.on[i] === L.count ? 'off' : 'on'}">${esc(o)} <span class="num dim">${num(f.on[i])}</span></button>` : '').join('')}</div>`).join(''));
}
async function lookMany() { const M = S.many; M.look = M.keys.size ? await api('bulk_look', S.cat, [...M.keys]) : null; drawInsp(); }
async function doMany(p, op, arg) {
  const r = await api('bulk', S.cat, [...S.many.keys], p, op, arg); took(r); drawTop(); drawCats(); mark(); await lookMany();
  toast(r.count ? r.count === 1 ? T('1 changed.') : T('%s changed.', num(r.count)) : T('Nothing to change: they are like that already.'), r.count ? T('Undo') : null, undo);
}
function manyOff() { S.many = null; $('#bMany').classList.remove('on'); }

// ---- pick a row by its name
function pickWin(title, rows, then, note) {      // rows: [key, name, small text]
  win(head(title) + `<div class="tb"><input type="text" id="pq" placeholder="${esc(T('Search'))}" autofocus></div>${note ? `<div class="pn dim sm">${esc(note)}</div>` : ''}<div class="wb" id="pl"></div>`, 'one sm');
  const put = () => { const q = flat($('#pq').value.trim()), L = rows.filter(r => !q || flat(r[1] + '\n' + r[0]).includes(q)); $('#pl').innerHTML = L.slice(0, 150).map(r => `<button class="lrow" data-pw="${esc(r[0])}"><span class="g">${esc(r[1])}<br><small class="dim">${esc(r[2] ?? r[0])}</small></span></button>`).join('') + (L.length > 150 ? `<div class="dim sm" style="padding:10px">${esc(T('and %s more', num(L.length - 150)))}</div>` : !L.length ? `<div class="dim" style="padding:30px;text-align:center">${esc(T('Nothing here.'))}</div>` : ''); };
  put(); $('#pq').oninput = put; S.pw = k => { shut(); then(k); };
}
const named = r => r.rows.map(([k, n, c]) => [k, n, k + (c ? ' · ' + T('in the game: %s×', num(c)) : '')]);
async function addLine(p) {
  const d = S.d, r = await api('line_choices', d.s, d.k, p);
  pickWin(T('Add to the list'), named(r), k => run(async () => shownAgain(await api('add_line', d.s, d.k, p, k))));
}
async function addProp() {
  const d = S.d, r = await api('addable', d.s, d.k), by = Object.fromEntries(r.rows.map(x => [JSON.stringify(x.p), x]));
  pickWin(T('Add a property'), r.rows.map(x => [JSON.stringify(x.p), x.n, x.id + ' · ' + T('%s of %s have it', num(x.used), num(r.all))]), j => run(async () => {
    const x = by[j]; S.more = true;
    if (x.kind === 'list') return addLine(x.p);
    if (x.kind !== 'ref') return shownAgain(await api('add_value', d.s, d.k, x.p));
    pickWin(x.n, named(await api('refs', x.table)), k => run(async () => shownAgain(await api('add_value', d.s, d.k, x.p, k))));
  }), T('What other rows of this list have and this one does not. It starts with the value the game uses most.'));
}
function shownAgain(r) { took(r); if (r.detail) S.d = r.detail; if (r.lists) { drawSubs(); drawGrid(); } drawInsp(); mark(); drawTop(); drawCats(); drawGuide(); }

// ---- names and texts, in every language
async function textWin(d = S.d, then) {
  const r = await api('texts', d.s, d.k), v = r.v; let l = r.now in v ? r.now : r.langs[0][0];
  const was = JSON.parse(JSON.stringify(v));
  win(head(T('Name and texts')) + `<div class="tabs" id="xl"></div><div class="wb" id="xf"></div><div class="wf"><button id="xAll">${esc(T('Use these in every language'))}</button><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="xOk">${esc(T('Save'))}</button></div>`, 'one'); S.hold = 1;
  const put = () => {
    $('#xl').innerHTML = r.langs.map(([c, n]) => `<button data-xl="${c}" class="${c === l ? 'on' : ''}">${esc(n)}${JSON.stringify(v[c]) !== JSON.stringify(r.b[c]) ? '<span class="c"></span>' : ''}</button>`).join('');
    $('#xf').innerHTML = (r.like ? `<div class="warn">${ic('warn')}<span>${esc(T('The game takes some texts of this one from %s. Change them there.', r.like.n))}</span></div>` : '')
      + r.fields.map(f => `<label class="xf"><span class="dim sm">${esc(f.n)}</span>${/desc|Desc|Remove|introText|unlockCond/.test(f.f) && !(d.s === 'startChoice' && f.f === 'desc') ? `<textarea data-xt="${esc(f.f)}" rows="${Math.min(9, Math.max(3, v[l][f.f].split('\n').length + 1))}">${esc(v[l][f.f])}</textarea>` : `<input type="text" data-xt="${esc(f.f)}" value="${esc(v[l][f.f])}">`}${v[l][f.f] !== r.b[l][f.f] ? `<span class="sm dim">${esc(T('Original: %s', r.b[l][f.f] || '–'))}</span>` : ''}</label>`).join('')
      + (r.fields.length ? `<p class="dim sm">${esc(T('Keep the codes, such as ::value:: or [Willpower]: the game puts a number or a picture there.'))}</p>` : `<p class="dim">${esc(T('This one has no text of its own.'))}</p>`);
  };
  put();
  $('#xf').oninput = e => { if (e.target.dataset.xt) { v[l][e.target.dataset.xt] = e.target.value; const b = $(`[data-xl="${l}"]`), c = JSON.stringify(v[l]) !== JSON.stringify(r.b[l]); if (!!b.querySelector('.c') !== c) c ? b.insertAdjacentHTML('beforeend', '<span class="c"></span>') : b.querySelector('.c').remove(); } };
  $('#xl').onclick = e => { const b = e.target.closest('[data-xl]'); if (b) { l = b.dataset.xl; put(); } };
  $('#xAll').onclick = () => { for (const c in v) for (const f of r.fields) if (v[l][f.f] !== r.b[l][f.f]) v[c][f.f] = v[l][f.f]; put(); toast(T('What you changed here is now the same in all of them.')); };
  $('#xOk').onclick = () => run(async () => {
    const out = {}; for (const c in v) for (const f in v[c]) if (v[c][f] !== was[c][f]) (out[c] = out[c] || {})[f] = v[c][f];
    if (!Object.keys(out).length) return shut();
    const x = await api('set_texts', d.s, d.k, out); if (then) S.no = null; shut(); if (then) { took(x); draw(); then(); } else shownAgain(x);
    if (x.odd.length) toast(T('Saved, but the game does not know these codes and would show them as they are: %s', x.odd.join(' ')), null, null, true);
  });
}

// ---- something new, put together from effects of the game
const FXS = ['skill', 'trait'];
let FX;                                          // the groups of effects, in the window's language
async function fxWin(kind) {
  FX = await api('effects');
  const all = {}; FX.groups.forEach((g, i) => g.rows.forEach(r => { r.g = i; r.id = key(r.s, r.k); r.f = flat(r.n + '\n' + r.d + '\n' + r.up); all[r.id] = r; }));
  const sk = kind === 'skill', P = []; let g = -1, icon = null, own = false, pics = 0;
  win(head(sk ? T('A new skill from effects') : T('A new trait from effects')) + `<div class="wb"><div class="col"><input type="text" id="fxQ"><div class="row wrap" id="fxG"></div><div class="pan" id="fxL"></div></div>
<div class="col"><label class="xf"><span class="dim sm">${esc(sk ? T('Name of the new skill') : T('Name of the new trait'))}</span><input type="text" id="fxN" maxlength="80" autofocus></label><div class="pan g" id="fxP"></div></div></div>
<div class="wf"><span class="g dim sm" id="fxW"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="fxGo">${ic('plus')}${esc(T('Create'))}</button></div>`, 'fx'); S.hold = 1;
  const look = () => icon || P.find(x => x.r.s === 'skill')?.r.k || 'Cannibalism';
  const left = () => {
    const q = flat($('#fxQ').value.trim()); $('#fxQ').placeholder = pics ? T('Search a skill by its name') : T('Search what it does, for example Poison'); $('#fxQ').ariaLabel = $('#fxQ').placeholder;
    $('#fxG').innerHTML = pics ? `<span class="g dim sm">${esc(T('Pick the picture of a skill of the game.'))}</span><button class="s" id="fxB">${esc(T('Back to the effects'))}</button>` : [T('All'), ...FX.groups.map(x => x.t)].map((t, i) => `<button class="chip ${g === i - 1 ? 'on' : ''}" data-fg="${i - 1}" aria-pressed="${g === i - 1}">${esc(t)}</button>`).join('');
    $('#fxL').classList.toggle('pics', !!pics);
    if (pics) {
      const L = FX.pics.filter(x => !q || flat(x[1]).includes(q)), pic = x => ICON[key('skill', x[0])];
      $('#fxL').innerHTML = L.map(x => `<button data-fi="${esc(x[0])}" title="${esc(x[1])}" class="${x[0] === look() ? 'on' : ''}">${pic(x) ? `<img src="${pic(x)}" alt="${esc(x[1])}">` : ''}</button>`).join('') || `<div class="dim sm">${esc(T('Nothing here.'))}</div>`;
      return seen();
    }
    const L = Object.values(all).filter(r => (g < 0 || r.g === g) && (!q || r.f.includes(q))), on = new Set(P.map(x => x.r.id));
    $('#fxL').innerHTML = L.map(r => `<button class="lrow ${on.has(r.id) ? 'pk' : ''}" data-fa="${esc(r.id)}" aria-pressed="${on.has(r.id)}">${ICON[r.id] ? `<img src="${ICON[r.id]}" alt="">` : `<span class="no">${ic(on.has(r.id) ? 'ok' : r.s === 'trait' ? 'user' : 'bolt')}</span>`}<span class="g"><b>${esc(r.n)}</b><small>${esc(r.d)}</small></span>${on.has(r.id) ? ic('ok') : ''}</button>`).join('') || `<div class="dim" style="padding:30px;text-align:center">${esc(T('No effect with these words. Try another word, or another moment.'))}</div>`;
    load(L.filter(r => r.s === 'skill').map(r => r.id));
  };
  const seen = () => {                           // only the pictures in view: there are more than a thousand
    if (!pics || !$('#fxL')) return; const box = $('#fxL').getBoundingClientRect();
    load($$('#fxL [data-fi]').filter(b => { const r = b.getBoundingClientRect(); return r.bottom > box.top - 200 && r.top < box.bottom + 400; }).map(b => key('skill', b.dataset.fi)));
  };
  let busy = 0;
  const load = async ks => {
    ks = ks.filter(k => !(k in ICON)); if (!ks.length || busy) return; busy = 1;
    try { for (let i = 0; i < ks.length; i += 60) { const r = await api('icons', ks.slice(i, i + 60)); for (const k of ks.slice(i, i + 60)) ICON[k] = r.icons[k] || ''; } } finally { busy = 0; }
    if (pics) { $$('#fxL [data-fi]').forEach(b => { const u = ICON[key('skill', b.dataset.fi)]; if (u && !b.firstChild) { const m = new Image(); m.src = u; m.alt = b.title; b.append(m); } }); right(); return seen(); }
    if ($('#fxL')) { const y = $('#fxL').scrollTop; left(); $('#fxL').scrollTop = y; right(); }
  };
  const right = () => {
    const pic = ICON[key('skill', look())];
    $('#fxP').innerHTML = (P.length ? P.map((x, i) => `<div class="li"><div class="row"><b class="g">${esc(x.r.n)}</b>${x.r.up ? `<div class="seg">${[1, 2].map(l => `<button data-fv="${i},${l}" class="${x.l === l ? 'on' : ''}" title="${esc(l === 1 ? T('As it comes') : T('As it is after the skill is upgraded'))}">${esc(T('Level %s', l))}</button>`).join('')}</div>` : ''}<button class="ib" data-fu="${i}" ${i ? '' : 'disabled'} title="${esc(T('Move up'))}">↑</button><button class="ib" data-fx="${i}" title="${esc(T('Take it out'))}">${ic('x')}</button></div></div>`).join('')
        + `<div class="tip"><span class="lab">${esc(T('In the game'))}</span>${P.map(x => esc(x.l === 2 ? x.r.up : x.r.d)).join('\n\n')}</div>` + `<p class="dim sm">${esc(T('The numbers can be changed right after you create it.'))}</p>`
      : `<div class="dim" style="padding:26px 10px;text-align:center">${esc(T('Pick one or more effects on the left. They all go into the same skill or trait.'))}</div>`)
      + (sk ? `<div class="row pic">${pic ? `<img src="${pic}" alt="">` : `<span class="no">${ic('bolt')}</span>`}<button class="s" id="fxC">${esc(T('Choose the picture…'))}</button></div>`
        : `<label class="op"><input type="checkbox" id="fxO" ${own ? 'checked' : ''}><span><b>${esc(T('New recruits can have it'))}</b><br><span class="dim sm">${esc(T('It joins the traits that the game draws for new people. If you leave it off, only a save editor or another part of your mod can give it.'))}</span></span></label>`)
      + `<div class="warn">${ic('warn')}<span>${esc(T('A save that has this in it needs your mod. Before you stop using the mod, take it off everybody in that save.'))}</span></div>`;
    $('#fxW').textContent = T('%s of %s effects', P.length, FX.most);
  };
  left(); right();
  $('#fxL').onscroll = seen; $('#fxQ').oninput = () => { left(); $('#fxL').scrollTop = 0; };
  const go = () => {
    const n = $('#fxN').value.trim(); if (!n) { toast(T('Give it a name.')); return $('#fxN').focus(); }
    if (!P.length) return toast(T('Pick at least one effect, and up to %s.', FX.most));
    run(async () => {
      const r = await api('compose', kind, n, P.map(x => [x.r.s, x.r.k, x.l]), sk ? look() : null, own); shut();
      took(r); S.view = 'edit'; S.only = 0; S.q = $('#q').value = ''; await pick(r.k, kind); draw();
      toast(T('Made. Its numbers are on the right, to change as you like.'), T('Undo'), undo);
    });
  };
  $('#fxGo').onclick = go; $('#fxN').onkeydown = e => { if (e.key === 'Enter') go(); };
  $('#fxP').onchange = e => { if (e.target.id === 'fxO') own = e.target.checked; };
  $('#win').onclick = e => {
    const q = s => e.target.closest(s); let b;
    if (b = q('[data-fg]')) { g = +b.dataset.fg; left(); $('#fxL').scrollTop = 0; $(`[data-fg="${g}"]`).focus(); }
    else if (b = q('[data-fa]')) {
      const id = b.dataset.fa, i = P.findIndex(x => x.r.id === id);
      if (i >= 0) P.splice(i, 1); else if (P.length >= FX.most) return toast(T('Pick at least one effect, and up to %s.', FX.most)); else P.push({ r: all[id], l: 1 });
      const y = $('#fxL').scrollTop; left(); right(); $('#fxL').scrollTop = y; $(`[data-fa="${id}"]`).focus({ preventScroll: true });
    } else if (b = q('[data-fv]')) { const [i, l] = b.dataset.fv.split(',').map(Number); P[i].l = l; right(); $(`[data-fv="${i},${l}"]`).focus(); }
    else if (b = q('[data-fu]')) { const i = +b.dataset.fu; [P[i - 1], P[i]] = [P[i], P[i - 1]]; right(); }
    else if (b = q('[data-fx]')) { P.splice(+b.dataset.fx, 1); left(); right(); }
    else if (q('#fxC') || q('#fxB')) { pics = !pics; $('#fxQ').value = ''; left(); $('#fxL').scrollTop = 0; $('#fxQ').focus(); }
    else if (b = q('[data-fi]')) { icon = b.dataset.fi; pics = 0; $('#fxQ').value = ''; left(); right(); $('#fxC').focus(); }
  };
}

// ---- something new, from something that exists
async function copyWin() {
  const d = S.d;
  if (d.s === 'craft') return pickItem(T('What does the new recipe make?'), i => run(() => made('craft', d.k, null, i)));
  const r = await api('copy_look', d.s, d.k);
  win(head(T('Duplicate %s', r.n)) + `<div class="wb"><p>${esc(T('You get a new one, equal to this, to change as you like. This one stays as it is.'))}</p><label class="xf"><span class="dim sm">${esc(T('Name of the new one'))}</span><input type="text" id="cn" maxlength="80" autofocus></label>${r.champion ? `<label class="op"><input type="checkbox" id="cc"><span><b>${esc(T('Make it a champion'))}</b><br><span class="dim sm">${esc(T('As the bosses that walk the map: it cannot be taken prisoner, and it drops its weapon.'))}</span></span></label>` : ''}${[...r.warn, ...(d.s === 'loot' ? [] : [T('A save that has this in it needs your mod.')])].map(w => `<div class="warn">${ic('warn')}<span>${esc(w)}</span></div>`).join('')}</div><div class="wf"><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="cGo">${ic('copy')}${esc(T('Duplicate'))}</button></div>`, 'one sm');
  const go = () => { const n = $('#cn').value.trim(); if (!n) return $('#cn').focus(); const c = !!$('#cc')?.checked; run(() => made(d.s, d.k, n, null, c)); };
  $('#cGo').onclick = go; $('#cn').onkeydown = e => { if (e.key === 'Enter') go(); };
}
const CHANCES = [.05, .1, .25, .5, 1, 2, 5, 10], chanceBox = (id, v) => `<label class="xf"><span class="dim sm">${esc(T('Chance for each enemy, in %'))}</span><input type="number" id="${id}" min="0.01" max="50" step="0.01" value="${v}" list="chances"></label><datalist id="chances">${CHANCES.map(c => `<option value="${c}">`).join('')}</datalist>`;
async function recWin(keys) {                   // a recipe for each of the selected items
  const L = await api('recipes_look', keys);
  win(head(T('Recipes for %s items', num(keys.length))) + `<div class="wb"><p>${esc(T('Each one gets a recipe like the one of the closest item of the same kind. Those of profession level 0 or 1 are known from the start; the others are learnt in the Compendium, at no cost. You can change them one by one in Recipes.'))}</p>${[[L.new, 'ok', T('Will get a recipe: %s', num(L.new))], [L.have, 'ok', T('Have one already: %s', num(L.have))], [L.mine, 'ok', T('Have one that you made here: %s', num(L.mine))], [L.none, 'warn', T('Stay without one, because the game has no recipe for anything of their kind: %s', num(L.none)) + (L.no.length ? ' (' + L.no.join(', ') + (L.none > L.no.length ? '…' : '') + ')' : '')]].filter(x => x[0]).map(x => `<div class="dif">${ic(x[1])}<span class="g">${esc(x[2])}</span></div>`).join('')}</div><div class="wf">${L.mine ? `<button class="q" id="rX">${ic('x')}${esc(T('Take out the %s made here', num(L.mine)))}</button>` : ''}<span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="rG" ${L.new ? '' : 'disabled'}>${ic('plus')}${esc(T('Create'))}</button></div>`, 'one sm');
  const go = on => run(async () => { const r = await api('recipes', keys, on); shut(); took(r); await lookMany(); draw(); toast(on ? T('Recipes made: %s', num(r.count)) : T('Recipes taken out: %s', num(r.count)), T('Undo'), undo); });
  $('#rG').onclick = () => go(true); if ($('#rX')) $('#rX').onclick = () => go(false);
}
function tabWin(keys) {                         // one loot table with all of the selected items
  win(head(T('Loot table with %s items', num(keys.length))) + `<div class="wb"><p>${esc(T('Each time, the game draws one of them, all with the same chance. In Loot you can change the weights and choose more places for it.'))}</p><label class="xf"><span class="dim sm">${esc(T('Name of the table'))}</span><input type="text" id="tN" maxlength="80" autofocus></label><label class="op"><input type="checkbox" id="tH"><span><b>${esc(T('Human enemies leave them'))}</b><br><span class="dim sm">${esc(T('Every human enemy that you defeat can leave one of them.'))}</span></span></label><div id="tC" hidden>${chanceBox('tP', .5)}</div></div><div class="wf"><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="tG">${ic('plus')}${esc(T('Create'))}</button></div>`, 'one sm');
  $('#tH').onchange = () => { $('#tC').hidden = !$('#tH').checked; };
  const go = () => { const n = $('#tN').value.trim(); if (!n) return $('#tN').focus(); run(async () => { const r = await api('gear_table', keys, n, $('#tH').checked ? +$('#tP').value : 0); shut(); took(r); manyOff(); S.view = 'edit'; S.only = 0; S.q = $('#q').value = ''; await pick(r.k, 'loot'); draw(); }); };
  $('#tG').onclick = go; $('#tN').onkeydown = e => { if (e.key === 'Enter') go(); };
}
function humanWin() {
  const k = S.d.k, h = S.d.loot.human;
  win(head(T('Human enemies')) + `<div class="wb"><p>${esc(T('Every human enemy that you defeat can leave one thing from this table.'))}</p>${chanceBox('hP', h || .5)}</div><div class="wf">${h ? `<button class="q" id="hX">${ic('x')}${esc(T('Take it out'))}</button>` : ''}<span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="hG">${esc(T('OK'))}</button></div>`, 'one sm');
  const go = v => run(async () => { const r = await api('loot_use', k, 'human', v); shut(); shownAgain(r); });
  $('#hG').onclick = () => go(+$('#hP').value); if ($('#hX')) $('#hX').onclick = () => go(0); $('#hP').onkeydown = e => { if (e.key === 'Enter') go(+$('#hP').value); };
}
async function varyWin(keys) {                  // the same weapon or armour with one more attribute, or with another skill
  const L = await api('vary_look', keys), A = new Set(), K = new Set(); let all = !L.skills.some(s => s.mine);
  if (!L.items.length) return toast(T('Only weapons, shields, armour, helmets and accessories have variations.'));
  const count = () => L.items.reduce((n, i) => n + i.a.filter(a => A.has(a)).length + i.s.filter(s => K.has(s)).length, 0);
  win(head(L.n ? T('Variations of %s', L.n) : T('Variations of %s items', num(L.items.length))) + `<div class="wb"><p>${esc(T('A variation is the same item with one thing different. It keeps the name, the picture and the text, and the item itself stays as it is.'))}</p>
${L.no.length ? `<p class="dim sm">${esc(T('Left out, because they are not gear: %s', L.no.slice(0, 5).join(', ') + (L.no.length > 5 ? '…' : '')))}</p>` : ''}
<div class="row"><span class="lab g">${esc(T('One more attribute'))}</span>${L.attrs.length ? `<button class="s q" data-va="a">${esc(T('All'))}</button>` : ''}</div><p class="dim sm">${esc(T('With the highest value that gear of the same kind has in the game. Each one makes a variation of its own.'))}</p><div id="vA"></div>
<div class="row"><span class="lab g">${esc(T('Another skill'))}</span><button class="s q" data-va="s">${esc(T('All'))}</button></div><p class="dim sm">${esc(T('The skill of another weapon, shield or helmet of the same kind, in the place of its own.'))}</p><div class="row" id="vT"></div><div id="vS"></div>
<span class="lab">${esc(T('Where they come out'))}</span><p class="dim sm">${esc(L.used ? L.used === 1 ? T('One loot table gives these items by name. There, the game now draws the item or one of its variations, with the same chance as before.') : T('%s loot tables give these items by name. There, the game now draws the item or one of its variations, with the same chance as before.', num(L.used)) : T('No loot table gives these items by name yet, so pick one of these, or add them in Loot afterwards.'))}</p>
<label class="op"><input type="checkbox" id="vR"><span><b>${esc(T('Also in random loot'))}</b><br><span class="dim sm">${esc(T('Where the game draws any gear of a kind. The more variations, the more often one of them comes.'))}</span></span></label>
<label class="op"><input type="checkbox" id="vL"><span><b>${esc(T('Make a loot table with all of them'))}</b><br><span class="dim sm">${esc(T('To use where you want: enemies, chests, contracts.'))}</span></span></label><label class="xf" id="vN" hidden><span class="dim sm">${esc(T('Name of the table'))}</span><input type="text" id="vM" maxlength="60"></label>
<div class="warn">${ic('save')}<span>${esc(T('A save that has one of them needs your mod. Without it, they vanish from the save.'))}</span></div></div>
<div class="wf">${L.have ? `<button class="q" id="vX">${ic('x')}${esc(L.have === 1 ? T('Take out the one there is') : T('Take out the %s there are', num(L.have)))}</button>` : ''}<span class="g dim sm" id="vW"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="vGo">${ic('plus')}<span></span></button></div>`, 'one vy'); S.hold = 1;
  const shown = () => L.skills.filter(s => all || s.mine), chip = (d, k, on, t, w) => `<button class="chip ${on ? 'on' : ''}" ${d}="${esc(k)}" aria-pressed="${on}" ${w ? `title="${esc(w)}"` : ''}>${esc(t)}</button>`;
  const show = () => {
    $('#vA').innerHTML = L.attrs.map(([k, t]) => chip('data-vk', k, A.has(k), t)).join('') || `<span class="dim sm">${esc(T('There is none that it does not have already.'))}</span>`;
    $('#vT').innerHTML = L.skills.some(s => s.mine) && L.skills.some(s => !s.mine) ? `<div class="seg">${[[0, T('Of the selected ones')], [1, T('Of the whole game')]].map(([v, t]) => `<button data-vt="${v}" class="${+all === v ? 'on' : ''}">${esc(t)}</button>`).join('')}</div>` : '';
    $('#vS').innerHTML = shown().map(s => chip('data-vs', s.k, K.has(s.k), s.n, s.of)).join('') || `<span class="dim sm">${esc(T('None: these items have no skill that can be changed for another.'))}</span>`;
    const n = count(); $('#vGo').disabled = !n || n > L.most; $('#vGo span').textContent = n ? n === 1 ? T('Create 1 variation') : T('Create %s variations', num(n)) : T('Create');
    $('#vW').textContent = n > L.most ? T('That is too many at once: up to %s.', num(L.most)) : '';
  };
  $('#vL').onchange = () => { $('#vN').hidden = !$('#vL').checked; if ($('#vL').checked) $('#vM').focus(); };
  $('#win').onclick = e => {
    const b = e.target.closest('button'); if (!b) return; const D = b.dataset, flip = (S, k) => S.has(k) ? S.delete(k) : S.add(k);
    if (D.vk) flip(A, D.vk); else if (D.vs) flip(K, D.vs);
    else if (D.vt) { all = D.vt === '1'; if (!all) L.skills.forEach(s => s.mine || K.delete(s.k)); }
    else if (D.va) { const [Z, k] = D.va === 'a' ? [A, L.attrs.map(x => x[0])] : [K, shown().map(s => s.k)], full = k.every(x => Z.has(x)); k.forEach(x => full ? Z.delete(x) : Z.add(x)); }
    else return; show();
  };
  const done = async (r, t) => { shut(); took(r); if (S.many) { S.many.keys.forEach(k => rowsOf('item').some(x => x.k === k) || S.many.keys.delete(k)); await lookMany(); } else if (S.d) S.d = rowsOf(S.cat).some(x => x.k === S.d.k) ? await api('detail', S.cat, S.d.k) : null; draw(); toast(t, T('Undo'), undo); };
  $('#vGo').onclick = () => run(async () => {
    const tab = $('#vL').checked, name = $('#vM').value.trim(); if (tab && !name) return $('#vM').focus();
    const r = await api('vary', keys, [...A], [...K], $('#vR').checked, tab ? name : null); await done(r, r.count === 1 ? T('1 variation made.') : T('%s variations made.', num(r.count)));
  });
  if ($('#vX')) $('#vX').onclick = () => run(async () => { const r = await api('vary_off', keys); await done(r, T('Taken out. The loot tables give the items themselves again.')); });
  show();
}
const full = r => r.n + (r.tier ? ' ' + '★'.repeat(r.tier) : '') + (r.h ? ' · ' + r.h : '');
const pickItem = (t, then) => pickWin(t, rowsOf('item').filter(r => !r.q).map(r => [r.k, full(r)]), then);
async function made(s, k, name, item, champion) {
  const r = await api('copy', s, k, name, item ?? null, !!champion); if ($('#ov').classList.contains('on')) shut();
  took(r); S.view = 'edit'; S.only = 0; S.q = $('#q').value = ''; await pick(r.k, s); draw();
  toast(T('Made. Now change what you want in it.'), T('Undo'), undo);
}
function recipeFor() {
  const i = S.d.k;
  pickWin(T('Which recipe should it start from?'), rowsOf('craft').map(r => [r.k, r.n]), k => run(() => made('craft', k, null, i)), T('The new recipe has the same place and ingredients. You can change them afterwards.'));
}
async function pick(k, s) {
  if (s && s !== S.cat) { S.cat = s; S.sub = ''; S.only = 0; S.q = $('#q').value = ''; if (!rowsOf(s).length) await loadTable(s); }
  const r = rowsOf(S.cat).find(r => r.k === k);
  if (r && r.q && !S.q) S.all = 1;
  if (r && s && S.sub && r.sub !== S.sub) S.sub = '';
  S.sel = k; if (S.many) manyOff(); S.d = await api('detail', S.cat, k);
}
async function loadTable(s) { S.lists.rows = S.lists.rows || {}; S.lists.rows[s] = (await api('rows', s)).rows; }
function first() { const L = shownRows(); return L.length ? L[0].k : null; }
async function change(p, v) { const d = S.d; shownAgain(v === null || v === undefined ? await api('take_value', d.s, d.k, p) : await api('set_value', d.s, d.k, p, v)); }

// ---- top, tray, news
function took(r) { if (r.state) { const was = S.st; S.st = r.state; if (was && was.mod === S.st.mod && S.st.ties.some(t => !was.ties.some(o => o.id === t.id))) S.tie = 1; else if (!S.st.ties.length || was?.mod !== S.st.mod) S.tie = 0; S.kids = {}; } if (r.lists) { S.lists = r.lists; } }
function drawTop() {
  const st = S.st, conv = S.view === 'conv', n = st.total + st.easy.length + st.texts.length + st.new.length + st.files.length + st.maps.length + st.notice.length;
  ['footer', '#bUndo', '#bRedo', '#bMake', '#mods'].forEach(x => $(x).classList.toggle('hid', conv));
  $('#mods').innerHTML = [st.mod, ...st.mods].map((m, i) => `<option value="${i}">${esc(m)}</option>`).join('');
  $('#bMake').disabled = $('#bDisc').disabled = $('#bDiff').disabled = !n; $('#bUndo').disabled = !st.undo; $('#bRedo').disabled = !st.redo; $('#mn').textContent = n ? num(n) : '';
  const tag = (x, w, t, why) => { const u = ICON[key(x.s, x.k)]; return `<button class="chg" data-g="${esc(JSON.stringify([x.s, x.k]))}" title="${esc(why || x.k)}">${u ? `<img src="${u}" alt="">` : ''}<span>${esc(x.n)}</span><b>${esc(t)}</b><span class="x" data-x="${esc(JSON.stringify([x.s, x.k, w]))}" title="${esc(T('Undo this change'))}">×</span></button>`; };
  const T0 = $('#tray'), at = T0.scrollLeft;
  T0.innerHTML = !n ? `<span class="dim">${esc(T('Nothing changed yet. Move a setting above, or change a number in Edit values.'))}</span>`
    : st.easy.map(x => `<button class="chg ez" data-ez="${x.id}" title="${esc(T('Quick settings'))}">${ic('tune')}<span>${esc(x.n)}</span><b>${esc(x.v)}</b><span class="x" data-ex="${x.id}" title="${esc(T('Undo this change'))}">×</span></button>`).join('') + st.new.map(x => tag(x, 'new', T('new'))).join('') + st.texts.map(x => tag(x, 'texts', T('texts'), x.langs.join(', '))).join('') + st.files.map(f => `<button class="chg" data-gf="${esc(f)}" title="${esc(f)}">${ic('file')}<span>${esc(f.split('/').pop())}</span><span class="x" data-xf="${esc(f)}" title="${esc(T('Take this file out of the mod'))}">×</span></button>`).join('')
    + st.maps.map(x => { const u = ICON[key(x.s, x.k)]; return `<button class="chg" data-g="${esc(JSON.stringify([x.s, x.k]))}" title="${esc(x.where)}">${u ? `<img src="${u}" alt="">` : ic(x.kind === 'shop' ? 'shop' : x.kind === 'chest' ? 'chest' : 'map')}<span>${esc(x.n)}</span><b>${esc(x.what)}</b><span class="x" data-xm="${x.i}" title="${esc(T('Undo this change'))}">×</span></button>`; }).join('')
    + (st.notice.length ? `<button class="chg" data-note>${ic('pen')}<span>${esc(T('Title screen'))}</span><b>${esc(T('texts'))}</b><span class="x" data-xn title="${esc(T('Undo this change'))}">×</span></button>` : '')
    + st.edits.map(e => { const u = ICON[key(e.s, e.k)]; return `<button class="chg" data-g="${esc(JSON.stringify([e.s, e.k]))}" title="${esc(plain(e))}">${u ? `<img src="${u}" alt="">` : ''}<span>${esc(e.n)}${e.tier ? ` <span class="dim">${'★'.repeat(e.tier)}</span>` : ''}</span><span class="dim cl">${esc(say(e.o))} →</span><b class="cl">${esc(say(e.v))}</b><span class="x" data-x="${esc(JSON.stringify([e.s, e.k, e.p]))}" title="${esc(T('Undo this change'))}">×</span></button>`; }).reverse().join('')
    + (st.total > st.edits.length ? `<span class="dim" style="white-space:nowrap;align-self:center">${esc(T('and %s more', num(st.total - st.edits.length)))}</span>` : '');
  T0.scrollLeft = at;
  const tn = st.ties.length, tb = $('#bTies'); tb.classList.toggle('hid', !tn || conv); tb.classList.toggle('bad', st.ties.some(t => t.bad)); tb.lastElementChild.textContent = T('Saves will need the mod'); tb.title = st.ties.map(t => t.n).join(', ');
  const miss = [...st.new, ...st.texts, ...st.maps, ...st.edits].map(e => key(e.s, e.k)).filter(k => !(k in ICON));
  if (miss.length) api('icons', [...new Set(miss)].slice(0, 200)).then(r => { Object.assign(ICON, r.icons); drawTop(); }).catch(() => {});
  $('#clean').classList.toggle('hid', !S.clean);
  $('#news').innerHTML = (S.clean ? [] : [T('The res.pak in your game folder was changed by a mod, so "original" may not be the real original here. Use Verify integrity of game files in Steam, then open the tool again.')]).concat(st.news)
    .filter(t => !(S.read || []).includes(t)).map(t => `<div>${ic('warn')}<span>${esc(t)}</span><button class="s" data-news="${esc(t)}">${esc(T('OK'))}</button></div>`).join('');
}

// ---- Files
const kid = f => S.src + '|' + f;
async function kids(f) { if (!S.kids[kid(f)]) S.kids[kid(f)] = await api('tree', S.src, f); return S.kids[kid(f)]; }
async function drawTree() {
  const out = [], pickd = p => S.pick.has(p) || [...S.pick].some(x => p.startsWith(x + '/'));
  const leaf = ([p, z, mine, what], n, full) => out.push(`<div class="tr ${p === S.file ? 'on' : ''}" data-file="${esc(p)}" style="padding-left:${9 + n * 18}px" title="${esc(what || p)}"><span class="ar"></span><input type="checkbox" data-pk="${esc(p)}" ${pickd(p) ? 'checked' : ''} aria-label="${esc(p)}">${ic('file')}<span class="nm">${esc(full ? p : p.split('/').pop())}</span>${mine ? `<span class="tag y">${esc(T('in your mod'))}</span>` : ''}<span class="z num c">${size(z)}</span></div>`);
  async function level(f, n) {
    const k = await kids(f);
    for (const [p, c, z, what] of k.folders) {
      out.push(`<div class="tr" data-dir="${esc(p)}" style="padding-left:${9 + n * 18}px" title="${esc(what || p)}"><button class="ar ${S.open[kid(p)] ? 'o' : ''}" aria-label="${esc(T('Open or close'))}"></button><input type="checkbox" data-pk="${esc(p)}" ${pickd(p) ? 'checked' : ''} aria-label="${esc(p)}">${ic('folder')}<span class="nm">${esc(p.split('/').pop())}</span><span class="dim sm c">${esc(count(c))}</span><span class="z num c">${size(z)}</span></div>`);
      if (S.open[kid(p)]) await level(p, n + 1);
    }
    k.files.forEach(x => leaf(x, n));
  }
  if (S.fq) { const r = await api('tree', S.src, '', S.fq); r.files.forEach(x => leaf(x, 0, true)); if (r.more) out.push(`<div class="dim sm" style="padding:8px">${esc(T('and %s more', num(r.more)))}</div>`); if (!out.length) out.push(`<div class="dim" style="padding:30px;text-align:center">${esc(T('No file with this name.'))}</div>`); }
  else await level('', 0);
  const y = $('#trs').scrollTop; $('#trs').innerHTML = out.join(''); $('#trs').scrollTop = y;
  $('#pick').textContent = S.pick.size ? T('Picked: %s', S.pick.size) : T('Nothing picked'); $('#bUnp').disabled = !S.pick.size;
}
const hl = l => esc(l).replace(/(&quot;(?:(?!&quot;|\\).|\\(?:&quot;|.))*&quot;)(\s*:)?|(-?\b\d+\.?\d*\b)/g, (m, s, c, n) => s ? (c ? `<span class="k">${s}</span>${c}` : `<span class="str">${s}</span>`) : `<span class="nu">${n}</span>`);
const LH = 19, MAXH = 12e6;
async function openFile(path, at, src) {
  S.file = path; const real = src || S.src, f = await api('peek', real, path, 0, 200), P = S.pv = { src: real, path, f, hit: 0, bad: f.bad, cache: {} };
  const out = real === 'unpacked', a = [[`<b class="path">${esc(path)}</b>`], out ? `<span class="tag">${esc(T('your unpacked copy'))}</span>` : ''].join('');
  $('#prev').innerHTML = `<div class="tb">${ic('file')}${a}<span class="g"></span>${f.kind === 'text' ? `<input id="fnd" style="width:170px" placeholder="${esc(T('Find in this file'))}" aria-label="${esc(T('Find in this file'))}">` : ''}<button id="bFold">${ic('folder')}${esc(T('Open the unpacked folder'))}</button><button id="bBack">${ic('in')}${esc(T('Bring my edited files back…'))}</button></div>`
    + (f.bad ? `<div class="errb">${ic('warn')}<span class="g"><b>${esc(T('Line %s:', num(f.bad.line)))}</b> ${esc(f.bad.text)}. ${esc(T('The game could not read this file.'))}</span><button class="s" id="bBad">${esc(T('Show me'))}</button>${f.bad.fix ? `<button class="s p" id="bFix">${esc(f.bad.fix === 'take' ? T('Take it out') : T('Put it in'))}</button>` : ''}</div>` : '')
    + (f.kind === 'text' ? '<div class="code" id="code" tabindex="0"><div class="sp"></div></div>'
      : f.kind === 'picture' ? `<div style="margin:auto;text-align:center;padding:14px;min-height:0;overflow:auto"><img src="${f.data}" alt="" style="max-width:100%;background:#0a0a0b"><br><span class="dim">${f.size.join(' × ')}</span></div>`
        : `<div class="dim" style="margin:auto;text-align:center">${esc(T('This kind of file cannot be shown here. You can still unpack it.'))}</div>`);
  if (f.kind !== 'text') return;
  const C = $('#code'), sp = C.firstChild; P.h = Math.min(MAXH, f.total * LH); sp.style.height = P.h + 'px';
  C.onscroll = () => paint(); P.top = l => { C.scrollTop = Math.max(0, (l - 6) / f.total * P.h); paint(); };
  $('#fnd').onkeydown = e => { if (e.key === 'Enter' && e.target.value) run(async () => { const r = await api('find', P.src, P.path, e.target.value, P.hit); if (!r.line) return toast(T('Not found in this file.'), null, null, true); P.hit = r.line; P.top(r.line); }); };
  P.top(at || f.first || 1); if (at) P.hit = at;
  await paint();
}
let painting = 0;
async function paint() {
  const P = S.pv, C = $('#code'); if (!C || !P) return;
  const me = ++painting, view = Math.ceil(C.clientHeight / LH) + 2, l0 = Math.min(Math.max(0, P.f.total - view + 2), Math.floor(C.scrollTop / P.h * P.f.total)), b0 = Math.floor(l0 / 200), b1 = Math.floor((l0 + view) / 200);
  for (let b = b0; b <= b1; b++) if (!P.cache[b] && b * 200 < P.f.total) { try { P.cache[b] = await api('peek', P.src, P.path, b * 200, 200); } catch { return; } if (me !== painting || P !== S.pv) return; }
  const out = [];
  for (let i = l0; i < Math.min(P.f.total, l0 + view); i++) {
    const c = P.cache[Math.floor(i / 200)]; if (!c || !c.lines) continue;
    const y = P.h === MAXH ? C.scrollTop + (i - l0) * LH : i * LH;
    out.push(`<div class="row0 ${P.bad && P.bad.line === i + 1 ? 'bad' : c.marks.includes(i + 1) ? 'mod' : ''} ${P.hit === i + 1 ? 'hit' : ''}" style="top:${y}px"><span class="ln">${num(i + 1)}</span>${hl((c.lines[i - c.start] || '').replace(/\t/g, '  '))}</div>`);
  }
  C.firstChild.innerHTML = out.join('');
}
async function unpack(over) {
  const r = await api('unpack', S.src, [...S.pick], !!over);
  if (r.touched) {
    ask(T('Unpack over your edited files?'), T('You changed these unpacked files and did not bring them back yet: %s. Unpacking now would lose what you did.', r.touched.slice(0, 6).join(', ') + (r.touched.length > 6 ? '…' : '')), T('Unpack anyway'))
      .then(y => y && run(() => unpack(true), T('Unpacking…')));
    return;
  }
  toast(T('Files unpacked: %s', num(r.count)), T('Open the folder'), () => run(() => api('show', 'unpacked')));
}
async function back() {
  const r = await api('scan');
  if (!r.files.length) return win(head(T('Bring my edited files back')) + `<div class="wb"><p>${esc(T('No unpacked file has changed yet.'))}</p><p class="dim">${esc(T('Unpack a file, edit it with any program, save it in the same place, and come back here.'))}</p></div><div class="wf"><span class="g"></span><button id="bFold2">${esc(T('Open the unpacked folder'))}</button><button class="p" data-close>${esc(T('OK'))}</button></div>`, 'one sm');
  win(head(T('Bring my edited files back')) + `<div class="wb">${r.files.map(f => `<div class="dif"><input type="checkbox" data-br="${esc(f.path)}" ${f.bad ? 'disabled' : f.new ? '' : 'checked'} aria-label="${esc(f.path)}"><span class="g"><b class="path">${esc(f.path)}</b><br><span class="sm ${f.bad ? '' : 'dim'}">${f.bad ? `<span style="color:#ff9d95">${f.bad.line ? esc(T('Line %s:', num(f.bad.line))) + ' ' : ''}${esc(f.bad.text)}</span>` : f.new ? esc(T('The game has no file with this name. Pick it only if you added it on purpose.')) : esc(T('Checked: the game can read it.'))}</span></span>${f.bad && f.bad.line ? `<button class="s" data-see="${esc(f.path)}" data-l="${f.bad.line}">${esc(T('Show me'))}</button>` : ''}<span class="dim sm num">${size(f.size)}</span></div>`).join('')}</div><div class="wf"><span class="g dim sm">${esc(T('They go into your mod. The game itself does not change yet.'))}</span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="bBring">${ic('in')}${esc(T('Bring back'))}</button></div>`, 'one');
}

// ---- windows with content
const count = n => n === 1 ? T('1 file') : T('%s files', num(n));
const files1 = p => (p.files === null ? T('cannot be read') : count(p.files)) + (p.cdb ? ' · ' + T('changes the game data') : '');
function openWin() {
  const G = S.st.ingame;
  win(head(T('What would you like to do?')) + `<div class="wb"><div>${[['quick', 'tune', T('Adjust the game in a few clicks'), T('Settings for enemies, money, travel, levels and minigames, already explained.')], ['new', 'sword', T('Make a small change'), T('Pick an item, a skill or a rule of the game and change its numbers.')], ['imp', 'box', T('Open a res1.pak'), T('See everything it changes, and adjust it. It has to be made for the version of the game that you have.')], ['files', 'file', T('Work with the files'), T('Unpack, edit with your own programs, and pack again.')]].map(a => `<button class="act" data-w="${a[0]}"><span class="em">${ic(a[1])}</span><span><b>${esc(a[2])}</b><span class="dim sm">${esc(a[3])}</span></span></button>`).join('')}</div><div>
<div class="row"><span class="lab g">${esc(T('Your mods'))}</span><button class="s" data-w="folder">${esc(T('Open the folder'))}</button></div><div style="max-height:190px;overflow:auto">${[S.st.mod, ...S.st.mods].map((m, i) => `<div class="dif"><span class="g path"><b>${esc(m)}</b></span>${i ? `<button class="s" data-mod="${esc(m)}">${esc(T('Open'))}</button>` : `<span class="tag">${esc(T('open now'))}</span>`}${[['mn', 'pen', T('Rename')], ['mc', 'copy', T('Duplicate')], ['md', 'bin', T('Delete')]].map(([a, i, t]) => `<button class="ib" data-${a}="${esc(m)}" title="${esc(t)}" aria-label="${esc(t + ': ' + m)}">${ic(i)}</button>`).join('')}</div>`).join('')}</div>
<span class="lab" style="display:block;margin-top:14px">${esc(T('In the game folder'))}</span>${G.one ? `<div class="dif"><span class="g"><b>res1.pak</b><br><span class="dim sm">${esc(G.one.icons ? T('The custom icons of the Character Editor') : files1(G.one))}</span></span>${G.one.icons ? '' : `<button class="s" data-imp="1" ${G.one.files === null ? 'disabled' : ''}>${esc(T('Open'))}</button>`}<button class="s" data-out>${esc(T('Take out'))}</button></div>` : `<p class="dim">${esc(T('There is no res1.pak in the game folder.'))}</p>${G.others.length ? `<div class="warn">${ic('warn')}<span>${esc(unread(G))}</span></div>` : ''}`}
${G.backups.length ? `<details style="margin-top:14px"><summary class="lab">${esc(T('Taken out or replaced'))} (${G.backups.length})</summary>${G.backups.map(b => `<div class="dif"><span class="g"><b>${esc(b.was)}</b> <span class="dim sm">${esc(b.time.replace(/_(\d\d)-(\d\d)-\d\d/, ' $1:$2'))} · ${size(b.size)}</span></span><button class="s" data-put="${esc(b.name)}">${esc(T('Put back'))}</button></div>`).join('')}</details>` : ''}</div></div>
<div class="warn">${ic('warn')}<span><b>${esc(T('Open beta test (%s).', BETA))}</b> ${esc(T('It was checked on copies of the game files, but it has hardly been tried in real campaigns, so you may find mistakes. Copy the save folder of the game before you play with a mod, and try it in a new campaign first.'))}</span></div>
<div class="wf"><span class="dim g">${esc(T('The game\'s own files are never changed. Everything you make goes into a file of its own.'))}</span><button data-w="guide">${ic('book')}${esc(T('First time? Your first mod in five steps'))}</button></div>`);
}
async function makeWin() {
  const r = await api('review'), one = r.ingame.one;
  if (!r.files.length) return toast(T('There is nothing to put in the mod yet.'), null, null, true);
  const op = (v, t, d, on) => `<label class="op"><input type="radio" name="w" value="${v}" ${on ? 'checked' : ''}><span><b>${esc(t)}</b><br><span class="dim sm">${esc(d)}</span></span></label>`;
  const list = S.st.easy.map(x => `<div class="dif">${ic('tune')}<span class="g"><b>${esc(x.n)}</b></span><span class="v"><b>${esc(x.v)}</b></span></div>`).join('') + [...S.st.new.map(x => [x, T('new')]), ...S.st.texts.map(x => [x, T('texts')])].map(([x, t]) => `<div class="dif">${ICON[key(x.s, x.k)] ? `<img src="${ICON[key(x.s, x.k)]}" alt="">` : ''}<span class="g"><b>${esc(x.n)}</b></span><span class="v"><b>${esc(t)}</b></span></div>`).join('') + S.st.maps.map(x => `<div class="dif">${ICON[key(x.s, x.k)] ? `<img src="${ICON[key(x.s, x.k)]}" alt="">` : ic('map')}<span class="g"><b>${esc(x.n)}</b><br><span class="dim sm">${esc(x.where)}</span></span><span class="v"><b>${esc(x.what)}</b></span></div>`).join('') + S.st.edits.slice(-100).map(e => `<div class="dif">${ICON[key(e.s, e.k)] ? `<img src="${ICON[key(e.s, e.k)]}" alt="">` : ''}<span class="g"><b>${esc(e.n)}${e.tier ? ', ' + esc(T('tier %s', e.tier)) : ''}</b><br><span class="dim sm">${esc(plain(e))}</span></span><span class="v num"><span class="dim">${esc(say(e.o))} →</span> <b>${esc(say(e.v))}</b></span></div>`).join('') + (S.st.total > 100 ? `<div class="dim sm">${esc(T('and %s more', num(S.st.total - 100)))}</div>` : '');
  win(head(T('Create res1.pak')) + `<div class="wb"><div><div class="row"><span class="lab g">${esc(T('What your mod changes'))}</span><button class="s" id="mkList">${esc(T('See every change'))}</button></div>${list}${r.files.filter(f => f[0] !== 'data.cdb' || S.st.own).map(([n, z]) => `<div class="dif">${ic('file')}<span class="g path">${esc(n)}</span><span class="dim sm num">${size(z)}</span></div>`).join('')}</div>
<div><span class="lab" style="display:block;margin-bottom:8px">${esc(T('Where should it go?'))}</span>${op('file', T('Save it somewhere else'), T('To share it, or to install it later.'), one && !one.moves)}${one && !one.moves ? op('game', T('Replace the res1.pak in the game'), T('The one there now is kept as a backup, and you can put it back.')) : op('game', T('Install it in the game'), T('As res1.pak. You can take it out at any time.') + (one ? ' ' + T('Your custom icons from the Character Editor move to res2.pak and stay in the game.') : ''), true)}
<span class="lab" style="display:block;margin:14px 0 6px">${esc(T('Saves'))}</span>${tieBox(S.st.ties)}<span class="lab" style="display:block;margin:14px 0 6px">Character Editor</span><div id="mkEd" class="dim sm">${esc(T('Checking…'))}</div><div class="warn" style="margin-top:14px">${ic('warn')}<span>${esc(T('Test version: copy your saves first, and try this mod in a new campaign.'))}</span></div></div></div>
${[...r.warn, ...r.clash.map(n => T('%s is in the game folder too, with some of the same files. The game reads it after your res1.pak, so those changes of yours would not show. Take that file out of the folder.', n))].map(w => `<div class="errb">${ic('warn')}<span>${esc(w)}</span></div>`).join('')}<div class="wf"><span class="cks g sm">${r.warn.length ? '' : `<span>${ic('ok')}${esc(T('Every file can be read'))}</span><span>${ic('ok')}${esc(T('Nothing points to something that does not exist'))}</span>`}</span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="mk">${ic('anvil')}${esc(T('Create'))}</button></div>`);
  if (S.where) $(`input[name=w][value=${S.where}]`).checked = true;      // trying a mod again and again: the same place
  $('#mkList').onclick = () => run(diffWin);
  const box = $('#mkEd');                        // it takes a few seconds: the window does not wait for it
  api('ask_editor').then(x => { box.className = ''; box.innerHTML = edBox(x.editor); }).catch(e => { box.textContent = e.message; });
  const put = (w, over) => run(async () => {
    const x = await api('make', w, !!over);
    if (x.exists) { overwrite(x, one).then(y => y ? put(w, true) : run(makeWin)); return; }
    if (!x.path) return;
    shut(); took(x); S.done.m = 1; drawTop(); drawGuide();
    if (x.editor && !x.editor.ok) return toast(T('%s was created, but the Character Editor would not open with it.', x.name), null, null, true);
    toast((w === 'file' ? T('%s created', x.name) : T('%s is in the game. Start Wartales to see it.', x.name)) + iconsTo(x), T('Show in folder'), () => run(() => api('show', 'file', x.path)));
  }, T('Writing the file…'));
  $('#mk').onclick = () => { S.where = $('input[name=w]:checked').value; put(S.where); };
}
const iconsTo = x => x.moved ? ' ' + T('The custom icons of the Character Editor are now in %s.', x.moved) : '';
const overwrite = (x, one) => ask(T('Do you want to overwrite the file?'), T('It is there already: %s.', x.exists) + (x.here ? ' ' + T('A copy of it goes to Backups first, and you can put it back in the Open… window.') : '')
  + (one && one.icons && /res1\.pak$/i.test(x.exists) ? ' ' + T('It holds the custom icons that you made with the Character Editor, and they would no longer be in the game.') : ''), T('Overwrite'));
// ---- what ties a save to the mod, and the Character Editor
const tieRow = t => `<div class="dif tw">${ic(t.bad ? 'warn' : 'save')}<span class="g"><b>${esc(t.n)}</b>${t.list.length ? ` <span class="gold sm">${esc(t.list.join(', '))}${t.more ? ' ' + esc(T('and %s more', num(t.more))) : ''}</span>` : ''}<br><span class="sm">${esc(t.why)}</span><br><span class="dim sm">${esc(T('To free the save:'))} ${esc(t.how)}</span></span></div>`;
const tieBox = L => L.length ? `<details class="warn tb1"><summary>${esc(L.some(t => t.bad) ? T('This mod can harm saves that exist already.') : T('Saves played with this mod will need it.'))}</summary>${L.map(tieRow).join('')}</details>` : `<div class="cks sm"><span>${ic('ok')}${esc(T('Safe: a save goes back to the numbers of the game when you take the mod out.'))}</span></div>`;
const edBox = r => !r ? `<span class="dim sm">${esc(T('The check could not be made here.'))}</span>` : r.ok ? `<div class="cks sm"><span>${ic('ok')}${esc(r.title)}</span></div>${r.notes.map(n => `<div class="dim sm">${esc(n)}</div>`).join('')}` : `<div class="warn bad">${ic('warn')}<div><b>${esc(r.title)}</b><br><span class="sm path">${esc(r.text)}</span>${r.notes.map(n => `<br><span class="dim sm">${esc(n)}</span>`).join('')}</div></div>`;
function tiesWin() {
  win(head(T('Saves will need the mod')) + `<div class="wb"><p>${esc(T('A changed number leaves nothing in a save. What is listed here does: once it is in a save, that save needs your mod to open or to look right. Keep a copy of the save from before.'))}</p>${S.st.ties.map(tieRow).join('')}</div><div class="wf"><span class="g"></span><button class="p" data-close>${esc(T('OK'))}</button></div>`, 'one');
}
const putBack = (name, over) => run(async () => {
  const r = await api('put_back', name, !!over);
  if (r.exists) { overwrite(r, S.st.ingame.one).then(y => y ? putBack(name, true) : openWin()); return; }
  took(r); S.paks = null; drawTop(); openWin(); toast(T('%s is in the game. Start Wartales to see it.', r.name) + iconsTo(r));
});
// the game stops at the first number that is missing: also when somebody deletes res1.pak by hand
const unread = G => T('The game does not read %s, because there is no res1.pak: it only reads a res2.pak when there is a res1.pak too.', G.others.join(', '))
  + (G.back ? ' ' + T('That file holds your custom icons from the Character Editor. To see them in the game again, install a mod, or close Wartales and rename res2.pak to res1.pak.') : '');
async function outWin() {
  const r = await api('pak_ties'), G = S.st.ingame;
  win(head(T('Take it out of the game?')) + `<div class="wb"><p>${esc(T('res1.pak goes to the Backups folder, and you can put it back from here.'))}</p>${r.ties.length ? `<p><b>${esc(T('Before that, free your saves from what the mod added:'))}</b></p>${r.ties.filter(t => !t.bad).map(tieRow).join('')}` : `<p class="dim">${esc(T('It leaves nothing in your saves: they go back to the numbers of the game.'))}</p>`}${G.others.length ? `<div class="warn">${ic('warn')}<span>${esc(G.back ? T('The game only reads a res2.pak when there is a res1.pak too. So your custom icons from the Character Editor, now in res2.pak, go back to res1.pak and stay in the game. If you ever delete res1.pak by hand, rename res2.pak to res1.pak yourself.') : T('The game only reads a res2.pak, or a higher number, when there is a res1.pak too. Without it, this stays in the folder but is not read: %s.', G.others.join(', ')))}</span></div>` : ''}</div><div class="wf"><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="yes">${esc(T('Take out'))}</button></div>`, r.ties.length ? 'one' : 'one sm');
  $('#yes').onclick = () => { shut(); run(async () => { const x = await api('take_out'); took(x); S.paks = null; drawTop(); openWin();
    if (x.back) toast(iconsTo({moved: 'res1.pak'}).trim()); }); };
}

// ---- the map: shops, groups of your own, the fighters of a faction
function mapSec(d) {
  const B = (id, i, t) => `<button class="s" id="${id}">${ic(i)}${esc(t)}</button>`, c = d.s === 'unitClass';
  const act = d.s === 'item' ? B('pShop', 'shop', T('Sell it in shops…')) : c ? B('pMap', 'map', T('Put it on the map…')) + B('pFight', 'flag', T('Make it fight for a faction…')) : d.s === 'groupType' ? B('pMap', 'map', T('Put it on the map…')) + (d.fighters ? `<button class="s" data-g="${esc(JSON.stringify(['unitPattern', d.fighters]))}">${ic('user')}${esc(T('See its fighters'))}</button>` : '') : '';
  return !act ? '' : `<div class="sec"><span class="lab">${esc(d.s === 'item' ? T('In shops') : T('On the map'))}</span>${d.map.map(x => `<div class="fl ch"><span class="l">${esc(x.where)}${x.count ? ` <span class="gold num">× ${num(x.count)}</span>` : ''}</span><span></span><button class="ib" data-xm="${x.i}" title="${esc(T('Take it out'))}">${ic('x')}</button></div>`).join('')}${c && d.joins.length ? `<div class="sm dim" style="padding:5px 0">${esc(T('Fights for: %s', [...new Set(d.joins.map(x => x[1]))].join('; ')))}</div>` : ''}<div class="acts" style="padding:8px 0 0">${act}</div></div>`;
}
async function shopWin() {
  const k = S.d.k, r = await api('shops', k), R = r.rows, on = new Set(); let L = [];
  win(head(T('Sell %s in shops', S.d.n)) + `<div class="tb"><input type="text" id="pq" placeholder="${esc(T('Search a shop, a place, a region or what it sells'))}" autofocus></div><div class="wb" id="pl"></div><div class="wf"><button id="sAll"></button><span class="g"></span><label class="row sm">${esc(T('How many of it'))}<input type="number" id="sN" min="1" max="99" step="1" value="1" style="width:66px"></label><button data-close>${esc(T('Cancel'))}</button><button class="p" id="sGo"></button></div>`, 'one'); S.hold = 1;
  const bar = () => { $('#sGo').textContent = on.size === 1 ? T('Sell in 1 shop') : T('Sell in %s shops', num(on.size)); $('#sGo').disabled = !on.size; const all = L.length && L.every(x => on.has(x[0])); $('#sAll').textContent = all ? T('Select none') : T('Select all shown (%s)', num(L.length)); $('#sAll').disabled = !L.length; };
  const put = () => { const q = flat($('#pq').value.trim()); L = R.filter(x => !q || flat(x[1] + '\n' + x[2] + '\n' + x[3]).includes(q)); $('#pl').innerHTML = L.map(x => `<label class="dif"><input type="checkbox" data-sh="${x[0]}" ${on.has(x[0]) ? 'checked' : ''}><span class="g"><b>${esc(x[1])}</b> <span class="dim sm">${esc(x[2])}</span>${x[3] ? `<br><span class="dim sm">${esc(T('Sells: %s', x[3]))}</span>` : ''}</span></label>`).join('') || `<div class="dim" style="padding:30px;text-align:center">${esc(T('Nothing here.'))}</div>`; bar(); };
  put(); $('#pq').oninput = put;
  $('#pl').onchange = e => { const i = +e.target.dataset.sh; e.target.checked ? on.add(i) : on.delete(i); bar(); };
  $('#sAll').onclick = () => { const all = L.every(x => on.has(x[0])); L.forEach(x => all ? on.delete(x[0]) : on.add(x[0])); put(); };
  $('#sGo').onclick = () => run(async () => { const x = await api('sell', k, [...on], +$('#sN').value); shut(); shownAgain(x); toast(T('Done. Shops that you have already visited should get it too.'), T('Undo'), undo); });
}
async function fightWin() {
  const k = S.d.k, n = S.d.n, r = await api('fights', k);
  pickWin(T('Who should it fight for?'), r.rows.map(x => [x[0], x[1], x[2]]), p => { const x = r.rows.find(y => y[0] === p);
    pickWin(T('It comes as often as…'), x[3], like => run(async () => { shownAgain(await api('fight_for', k, p, like)); toast(T('%s can now be in the groups of %s.', n, x[1]), T('Undo'), undo); }), T('Pick one of the fighters that they have now.')); }, T('It joins their groups everywhere: on the roads, in camps and in the fights of the story that use them.'));
}
async function mapWin(o) {                       // o: what was picked so far, kept while another window is open
  const d = S.d, foe = d.s === 'unitClass', again = !!o; o = o || { near: null, hard: 1, does: 'walks', woman: false, with: [], drops: [], says: '', bounty: '', q: '', spots: (await api('spots')).rows };
  const nm = (s, k) => rowsOf(s).find(r => r.k === k)?.n || k;
  const seg = (f, L) => `<div class="seg">${L.map(([v, t]) => `<button data-mo="${f}" data-mv="${v}" class="${String(o[f]) === String(v) ? 'on' : ''}">${esc(t)}</button>`).join('')}</div>`;
  const list = (f, s, most, t) => `<div class="xf"><span class="dim sm">${esc(t)}</span><div>${o[f].map((k, i) => `<span class="chg">${esc(nm(s, k))}<button class="x" data-mx="${f},${i}" title="${esc(T('Take it out'))}">×</button></span>`).join('')}${o[f].length < most ? `<button class="s" data-ma="${f}">${ic('plus')}${esc(T('Add'))}</button>` : ''}</div></div>`;
  const keep = () => { ['says', 'bounty'].forEach(f => { const e = $('#m_' + f); if (e) o[f] = e.value; }); if ($('#mW')) o.woman = $('#mW').checked; };
  const left = () => { const q = flat(o.q), L = o.spots.filter(x => !q || flat(x[1] + '\n' + x[2]).includes(q)); $('#mL').innerHTML = L.map(x => `<button class="lrow ${x[0] === o.near ? 'on' : ''}" data-mn="${x[0]}"><span class="g">${esc(x[1])}<br><small class="dim">${esc(x[2])}</small></span></button>`).join('') || `<div class="dim" style="padding:30px;text-align:center">${esc(T('Nothing here.'))}</div>`; };
  const right = () => { $('#mR').innerHTML = `<div class="xf"><span class="dim sm">${esc(T('What does it do?'))}</span>${seg('does', [['waits', T('Waits there')], ['walks', T('Walks around')], ...(foe ? [['hunts', T('Hunts your company')]] : [])])}${o.does === 'hunts' ? `<span class="dim sm">${esc(T('It stays hidden, and comes for you on some nights while your company is wanted.'))}</span>` : ''}</div><div class="xf"><span class="dim sm">${esc(T('How strong, for the region?'))}</span>${seg('hard', [[0, T('Easy')], [1, T('Normal')], [2, T('Hard')]])}</div>`
    + (foe ? `<label class="xf"><span class="dim sm">${esc(T('What it says when you meet'))}</span><textarea id="m_says" rows="2" maxlength="400">${esc(o.says)}</textarea></label>` + (o.does === 'hunts' ? '' : `<label class="xf"><span class="dim sm">${esc(T('What the notice about it says'))}</span><textarea id="m_bounty" rows="2" maxlength="400">${esc(o.bounty)}</textarea></label>`) + `<label class="row sm" style="margin-bottom:12px"><input type="checkbox" id="mW" ${o.woman ? 'checked' : ''}>${esc(T('It is a woman'))}</label>` + list('with', 'unitClass', 6, T('Who comes along (up to %s)', 6)) : '')
    + list('drops', 'item', 20, T('What it always gives when defeated')) + `<div class="warn">${ic('save')}<span>${esc(T('Once your company has been near it, the save keeps a copy: what you change here later no longer reaches that save.'))}</span></div>`; $('#mGoes').disabled = o.near === null; };
  win(head(T('Put %s on the map', d.n)) + `<div class="wb"><div class="col"><input type="text" id="mQ" value="${esc(o.q)}" placeholder="${esc(T('Search a place or a region'))}" aria-label="${esc(T('Search a place or a region'))}" autofocus><div class="pan" id="mL"></div></div><div class="col" id="mR"></div></div><div class="wf"><span class="g dim sm">${esc(foe ? T('It stands beside a group that already walks there.') : T('The members of the faction are drawn by the game.'))}</span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="mGoes">${ic('map')}${esc(T('Put it there'))}</button></div>`, 'fx mp'); S.hold = 1; S.dirty = again;
  left(); right(); $('#mL .on')?.scrollIntoView({ block: 'center' });
  $('#mQ').oninput = e => { o.q = e.target.value.trim(); left(); };
  $('#mGoes').onclick = () => { keep(); const { spots, q, ...x } = o; run(async () => { const r = await api('to_map', d.s, d.k, x); shut(); shownAgain(r); toast(T('It is on the map.'), T('Undo'), undo); }); };
  $('#win').onclick = e => {
    const q = s => e.target.closest(s); let b;
    if (b = q('[data-mn]')) { o.near = +b.dataset.mn; $$('#mL .on').forEach(x => x.classList.remove('on')); b.classList.add('on'); $('#mGoes').disabled = false; }
    else if (b = q('[data-mo]')) { keep(); o[b.dataset.mo] = b.dataset.mo === 'hard' ? +b.dataset.mv : b.dataset.mv; right(); $(`[data-mo="${b.dataset.mo}"].on`).focus(); }
    else if (b = q('[data-mx]')) { keep(); const [f, i] = b.dataset.mx.split(','); o[f].splice(+i, 1); right(); }
    else if (b = q('[data-ma]')) { keep(); const f = b.dataset.ma, s = f === 'with' ? 'unitClass' : 'item'; e.stopPropagation(); $('#win').onclick = null;
      pickWin(f === 'with' ? T('Who comes along?') : T('What does it give?'), rowsOf(s).filter(r => !r.q).map(r => [r.k, full(r)]), k => { o[f].push(k); mapWin(o); }); S.no = () => mapWin(o); }
  };
}
async function noteWin() {
  const r = await api('notice'), v = { ...r.v }; let l = r.now in v ? r.now : 'en';
  win(head(T('Title screen message')) + `<div class="tabs" id="xl"></div><div class="wb"><p>${esc(T('When a mod changes the game data, the title screen says that some files are damaged. Your mod can say something better there. The first line is the title.'))}</p><textarea id="nT" rows="8" aria-label="${esc(T('Title screen message'))}"></textarea><p class="dim sm" id="nO" style="margin-top:8px"></p></div><div class="wf"><button id="nR">${esc(T('Write one for me, in every language'))}</button><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="xOk">${esc(T('Save'))}</button></div>`, 'one'); S.hold = 1;
  const put = () => { $('#xl').innerHTML = r.langs.map(([c, n]) => `<button data-xl="${c}" class="${c === l ? 'on' : ''}">${esc(n)}${v[c] !== r.b[c] ? '<span class="c"></span>' : ''}</button>`).join(''); $('#nT').value = v[l]; $('#nO').textContent = T('In the game: %s', r.b[l]); };
  put(); $('#nT').oninput = e => { v[l] = e.target.value; };
  $('#xl').onclick = e => { const b = e.target.closest('[data-xl]'); if (b) { l = b.dataset.xl; put(); } };
  $('#nR').onclick = () => { Object.assign(v, r.ready); put(); };
  $('#xOk').onclick = () => run(async () => { const out = {}; for (const c in v) if (v[c] !== r.v[c]) out[c] = v[c]; if (Object.keys(out).length) { took(await api('set_notice', out)); drawTop(); toast(T('Saved.'), T('Undo'), undo); } shut(); });
}
async function diffWin() {
  let r = await api('differences', 0, ''), n = 0, q = '';
  const rows = L => L.map(x => `<tr><td><b>${esc(x.where)}</b>${x.id ? `<br><span class="dim sm">${esc(x.id)}</span>` : ''}</td><td>${esc(x.what)}</td><td class="num">${esc(x.o)}</td><td class="num">${esc(x.n)}</td></tr>`).join('');
  win(head(T('Every change, against the original game')) + `<div class="tb"><input type="text" id="dq" placeholder="${esc(T('Search'))}" autofocus><span class="dim" id="dn" style="white-space:nowrap"></span></div><div class="wb"><table class="dt"><thead><tr class="dim sm"><td>${esc(T('Where'))}</td><td>${esc(T('What'))}</td><td>${esc(T('Original'))}</td><td>${esc(T('In the mod'))}</td></tr></thead><tbody id="db"></tbody></table><button id="dm" style="margin:12px auto;display:flex">${esc(T('Show more'))}</button></div><div class="wf"><span class="g"></span><button id="dc">${esc(T('Copy as a list'))}</button><button class="p" data-close>${esc(T('Close'))}</button></div>`, 'one');
  const put = add => { if (!add) $('#db').innerHTML = ''; $('#db').insertAdjacentHTML('beforeend', rows(r.rows)); n = add ? n + r.rows.length : r.rows.length; $('#dn').textContent = num(r.total); $('#dm').classList.toggle('hid', n >= r.total); };
  put();
  $('#dm').onclick = () => run(async () => { r = await api('differences', n, q); put(true); });
  let t; $('#dq').oninput = e => { clearTimeout(t); t = setTimeout(() => run(async () => { q = e.target.value; r = await api('differences', 0, q); if ($('#db')) put(); }), 250); };
  $('#dc').onclick = () => run(async () => {
    let all = [], x; do { x = await api('differences', all.length, q); all = all.concat(x.rows); } while (all.length < x.total && x.rows.length);
    const text = all.map(x => `- ${x.where}: ${x.what ? x.what + ' ' : ''}${x.o !== '' ? x.o + ' → ' : ''}${x.n}`).join('\n');
    try { await navigator.clipboard.writeText(text); } catch { const a = document.createElement('textarea'); a.value = text; $('#win').append(a); a.select(); document.execCommand('copy'); a.remove(); }
    toast(T('Copied. You can paste it on a mod page.'));
  });
}
function nameWin(then) {
  win(head(T('A new mod')) + `<div class="wb"><p>${esc(T('Give it a name. Only you see it.'))}</p><input type="text" id="nm" maxlength="60" autofocus></div><div class="wf"><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="nok">${esc(T('Start'))}</button></div>`, 'one sm');
  const go = () => { const v = $('#nm').value.trim(); if (!v) return $('#nm').focus(); run(async () => { const r = await api('new_mod', v); shut(); then(r); }); };
  $('#nok').onclick = go; $('#nm').onkeydown = e => { if (e.key === 'Enter') go(); };
}
function renameWin(m) {
  win(head(T('Rename the mod')) + `<div class="wb"><input type="text" id="nm" maxlength="60" value="${esc(m)}" aria-label="${esc(T('Name'))}" autofocus></div><div class="wf"><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" id="nok">${esc(T('Rename'))}</button></div>`, 'one sm');
  const go = () => { const v = $('#nm').value.trim(); if (!v) return $('#nm').focus(); run(async () => { const r = await api('rename_mod', m, v); took(r); drawTop(); openWin(); }); };
  $('#nm').select(); $('#nok').onclick = go; $('#nm').onkeydown = e => { if (e.key === 'Enter') go(); };
}
async function swap(r) {                         // another mod is open now
  took(r); S.lists.rows = {}; if (S.many) manyOff(); S.sel = S.d = null; S.q = $('#q').value = ''; S.pv = null; S.only = 0; S.sub = ''; for (const k in ICON) delete ICON[k];
  if (!CATS.some(c => c[0] === S.cat)) S.cat = 'item';
  const e = S.st.new[0] || S.st.edits.at(-1) || S.st.texts[0], c = S.lists.changed[0];
  if (e) await pick(e.k, e.s); else if (c && S.lists.cats[c[0]]) await pick(c[1], c[0]); else await pick(first());
  if (c && !e) S.only = 1;
  if (S.view === 'quick') S.qk = await api('quick');
  draw();
}

// ---- Guide: the chapters; the second one follows what the player does
const BETA = 'OBT2';                            // the version, and that it is one for testing: header, start window, make window
const STEPS = () => { const e = S.st.edits.find(e => e.k === 'TentT3' && e.p[2] === 2); return [
  [T('Open **Edit values** and pick **Items**.'), S.view === 'edit' && S.cat === 'item', '[data-c=item]'],
  [T('Type **%s** in the search.', S.tent), S.done.t, '.srch'],
  [T('Pick the tent of **tier 3**, the one with three stars.'), S.done.t && S.cat === 'item' && S.sel === 'TentT3', '[data-k=TentT3]'],
  [T('Set **Maximum Valour Points** to 5. The game has 3.'), e && e.v === 5, '[data-tk=b2] .stp'],
  [T('Press **Create res1.pak** and choose where it goes.'), S.done.m, '#bMake']]; };
const md = t => esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`(.+?)`/g, '<code>$1</code>');
function drawGuide() {
  $$('.spot').forEach(x => x.classList.remove('spot')); $('#guide').classList.toggle('on', !!S.guide);
  if (!S.guide || !S.ch) return;
  if (S.tent && flat(S.q).includes(flat(S.tent))) S.done.t = 1;
  const c = S.ch[S.chap], G = $('#gd'), y = G.dataset.at === String(S.chap) ? G.scrollTop : 0; G.dataset.at = S.chap;
  let body = '', spot;
  for (const b of c.body) {
    if (b.do) {
      const st = STEPS(); let i = 0; while (i < 5 && st[i][1]) i++;
      body += `<div class="bar"><i style="width:${i * 20}%"></i></div><div>${st.map((s, j) => `<div class="step ${j < i ? 'ok' : j === i ? 'now' : ''}"><span class="n">${j < i ? '✓' : j + 1}</span><span>${md(s[0])}</span></div>`).join('')}</div>` + (i === 5 ? `<div class="warn">${ic('ok')}<span>${md(T('**That is it: you have made a mod.** The game reads its own res.pak first, and then your res1.pak on top of it.'))}</span></div>` : '');
      spot = i < 5 && st[i][2];
    } else body += b.h ? `<h3>${md(b.h)}</h3>` : b.p ? `<p>${md(b.p)}</p>` : b.ul ? `<ul>${b.ul.map(x => `<li>${md(x)}</li>`).join('')}</ul>` : b.ol ? `<ol>${b.ol.map(x => `<li>${md(x)}</li>`).join('')}</ol>` : b.note ? `<div class="warn">${ic('warn')}<span>${md(b.note)}</span></div>` : '';
  }
  G.innerHTML = `<div class="row"><select class="g" id="chs" aria-label="${esc(T('Chapter'))}">${S.ch.map((x, j) => `<option value="${j}" ${j === S.chap ? 'selected' : ''}>${esc(x.t)}</option>`).join('')}</select><button class="ib" id="gx" title="${esc(T('Close'))}">${ic('x')}</button></div><b style="font:700 20px var(--serif)">${esc(c.t.replace(/^\d+\. /, ''))}</b>${body}<span class="g"></span><div class="row">${S.chap ? `<button class="s" data-ch="${S.chap - 1}">${esc(T('Previous'))}</button>` : ''}<span class="g"></span>${S.chap < S.ch.length - 1 ? `<button class="s" data-ch="${S.chap + 1}">${esc(T('Next'))}</button>` : ''}</div>`;
  G.scrollTop = y; if (spot) $(spot)?.classList.add('spot');
}
async function guide(ch) {
  if (!S.ch) S.ch = (await api('guide')).chapters;
  if (ch !== undefined) S.chap = ch;
  S.tent = rowsOf('item').find(r => r.k === 'TentT3')?.n || 'tent'; S.guide = 1; drawGuide();
}

// ---- drawing it all
function words() {
  $$('[data-t]').forEach(e => { e.textContent = T(e.dataset.t); });
  $$('[data-t-title]').forEach(e => { e.title = T(e.dataset.tTitle); e.setAttribute('aria-label', e.title); }); $$('[data-t-ph]').forEach(e => { e.placeholder = T(e.dataset.tPh); });
  $('#langs').innerHTML = S.langs.map(l => `<button class="lang ${l.code === LG ? 'on' : ''}" data-l="${esc(l.code)}" title="${esc(l.name)}">${l.flag ? `<img src="${l.flag}" alt="${esc(l.name)}">` : esc(l.code)}</button>`).join('');
  document.documentElement.lang = LG;
}
function draw() {
  $$('nav>button').forEach(b => b.classList.toggle('on', b.dataset.v === S.view)); $$('.view').forEach(v => v.classList.toggle('on', v.id === S.view));
  $$('#only button').forEach(b => b.classList.toggle('on', +b.dataset.o === S.only));
  drawTop(); if (S.view === 'quick') drawQuick();
  $('#bLoot').classList.toggle('hid', S.cat !== 'loot'); $('#bFx').classList.toggle('hid', !FXS.includes(S.cat)); if (S.view === 'edit') { drawCats(); drawSubs(); drawGrid(); drawInsp(); $('#grid .on')?.scrollIntoView({ block: 'nearest' }); }
  drawGuide();
}
async function view(v) {
  if (v === 'edit' && S.stale) { S.stale = 0; await same(); }
  S.view = v; if (v === 'quick') S.qk = await api('quick'); draw();
  if (v === 'files') {
    if (!S.paks) S.paks = (await api('paks')).paks;
    $('#paks').innerHTML = S.paks.map(([n, z]) => `<option ${n === S.src ? 'selected' : ''} value="${esc(n)}">${esc(n)}${n === 'res.pak' ? ' (' + esc(T("the game's data")) + ')' : ''} · ${size(z)}</option>`).join('');
    await drawTree(); if (!S.pv || S.pv.rev !== S.st.rev) { await openFile(S.pv?.path || S.file, null, S.pv?.src); S.pv.rev = S.st.rev; }
  }
}
async function goFile(path, at, src) { S.pv = { path, rev: -1, src }; if (!src) S.src = 'res.pak'; S.view = 'files'; S.fq = $('#fq').value = ''; S.paks = null; S.pv = { rev: S.st.rev }; await view('files'); await openFile(path, at, src); S.pv.rev = S.st.rev; await drawTree(); }

function folderWin(r, bad) {
  win(`<div class="wh">${esc(bad ? T('Wartales was found, but not read') : T('Where is Wartales?'))}</div><div class="wb"><p>${esc(bad ? T('The data in this folder cannot be read. If a mod replaced res.pak, use Verify integrity of game files in Steam to get the original back, and try again.') : T('Pick the folder that has Wartales.exe and res.pak in it.'))}</p>${r.game ? `<p class="dim path">${esc(r.game)}</p>` : ''}${bad ? `<p class="dim sm path">${esc(r.why)}</p>` : ''}</div><div class="wf"><span class="g"></span>${bad ? `<button id="fTry">${esc(T('Try again'))}</button>` : ''}<button class="p" id="fGo">${esc(T('Choose another folder…'))}</button></div>`, 'one sm');
  S.must = 1; $('#fGo').onclick = () => run(async () => { const x = await api('choose_game'); if (x.path) await start(); }); if (bad) $('#fTry').onclick = () => run(start);
}
async function start() {
  $('#beta').textContent = BETA;
  const r = await api('init'); TX = r.texts; LG = r.lang; S.langs = r.langs; words(); $('#load').classList.add('hid');
  if (r.need) return folderWin(r, r.need === 'unreadable');
  if (S.must) { S.must = 0; shut(); }
  S.clean = r.clean; S.paks = S.pv = null; const firstTime = !r.state.total && !r.state.easy.length && !r.state.new.length && !r.state.texts.length && !r.state.files.length && !r.state.maps.length && !r.state.notice.length && !r.state.mods.length;
  const G = r.state.ingame;
  await swap(r); if (firstTime || !G.one && G.back) openWin();      // the icons of the player are not in the game: say it at once
}
const openPak = path => run(async () => { const r = await api('import_pak', path); if (r.path) { shut(); S.view = 'edit'; await swap(r); toast(T('Opened as a copy. The file itself does not change until you create a new one.')); } }, T('Reading the mod…'));
function dropped(path) { if (S.st && !S.must) S.hold && S.dirty ? leave(() => openPak(path)) : openPak(path); }     // called by main.py

// ---- what the player does
const G1 = { quick: () => { shut(); run(() => view('quick')); }, new: () => { shut(); nameWin(r => { S.view = 'edit'; return swap(r); }); }, imp: () => openPak(), files: () => { shut(); run(() => view('files')); },
  guide: () => { shut(); run(async () => { await view('edit'); await guide(1); }); }, folder: () => run(() => api('show', 'home')) };
document.addEventListener('click', ev => {
  const q = s => ev.target.closest(s); let b;
  if (q('#lvN')) return stay();
  if (q('#lvY')) return left();
  if (q('[data-close]')) { if (!S.must) shut(); return; }
  if (ev.target.id === 'ov') return leave();
  if (!S.st && !(b = q('[data-l]'))) return;
  if (q('[data-ties]') || q('#bTies')) { $('#toast').classList.remove('on'); return tiesWin(); }
  if (b = q('[data-xm]')) return run(async () => { took(await api('off_map', +b.dataset.xm)); await again(); });
  if (q('[data-xn]')) return run(async () => { took(await api('set_notice', Object.fromEntries(S.st.notice.map(l => [l, ''])))); await again(); });
  if (q('[data-note]') || q('#qNote')) return run(noteWin);
  if (q('#pEq')) return run(() => addLine(['equipment']));
  if (q('#pShop')) return run(shopWin, T('Reading the map of the game…'));
  if (q('#pMap')) return run(() => mapWin(), T('Reading the map of the game…'));
  if (q('#pFight')) return run(fightWin);
  if (b = q('[data-x]')) return run(async () => { took(await api('drop', ...JSON.parse(b.dataset.x))); await again(); });
  if (b = q('[data-ex]')) return run(() => setQuick({ [b.dataset.ex]: null }).then(again));
  if (b = q('[data-ez]')) return run(async () => { const id = b.dataset.ez; S.qq = $('#qq').value = ''; S.qo = 0; await view('quick'); S.qg = Math.max(0, S.qk.groups.findIndex(g => g.rows.some(x => x.id === id))); draw(); const e = $(`#ql [data-q="${id}"]`); e?.scrollIntoView({ block: 'center' }); e?.querySelector('[data-qi]')?.focus({ preventScroll: true }); });
  if (b = q('[data-qg]')) { S.qg = +b.dataset.qg; S.qq = $('#qq').value = ''; S.qo = 0; $('#ql').scrollTop = 0; return drawQuick(); }
  if (b = q('[data-qo]')) { S.qo = +b.dataset.qo; $('#ql').scrollTop = 0; return drawQuick(); }
  if (b = q('[data-qset]')) { const s = S.qk.sets[+b.dataset.qset], v = s.on ? Object.fromEntries(Object.keys(s.v).map(k => [k, null])) : s.v; return run(async () => { await setQuick(v); toast(s.on ? T('%s: taken out.', s.n) : s.n + ': ' + s.d + '.', T('Undo'), undo); }); }
  if (b = q('[data-qoff]')) { const s = S.qk.sets[+b.dataset.qoff]; return win(head(T('Delete this set?')) + `<div class="wb"><p><b>${esc(s.n)}</b></p><p class="dim sm">${esc(s.d)}</p><p>${esc(T('Your mods stay as they are: only the shortcut goes away.'))}</p></div><div class="wf"><span class="g"></span><button data-close>${esc(T('Cancel'))}</button><button class="p" data-qdel="${esc(s.n)}">${esc(T('Delete'))}</button></div>`, 'one sm'); }
  if (b = q('[data-qdel]')) return run(async () => { S.qk = (await api('forget_set', b.dataset.qdel)).quick; shut(); drawQuick(); });
  if (q('#qKeep')) return keepWin();
  if (q('#qNone')) return run(async () => { await setQuick(Object.fromEntries(qAll().filter(x => x.st === 'on').map(x => [x.id, null]))); toast(T('The settings are as in the game again.'), T('Undo'), undo); });
  if (b = q('[data-qsee]')) return run(() => seeQuick(b.dataset.qsee));
  if (q('[data-xpt]')) return run(xpWin);
  if (q('[data-sg]')) return run(() => startWin());
  if (q('#qLoot')) return run(async () => { S.view = 'edit'; if (S.many) manyOff(); S.cat = 'loot'; S.only = 0; S.sub = S.q = $('#q').value = ''; S.stale = 0; await pick(rowsOf('loot').some(r => r.k === 'HumanBase') ? 'HumanBase' : first()); draw(); });
  if (q('#qLNew') || q('#bLoot')) return lootNew();
  if ((b = q('#ql [data-q]')) && q('[data-qi=s],[data-qi=z]')) { const x = qAll().find(x => x.id === b.dataset.q); return run(() => setQuick({ [x.id]: q('[data-qi=z]') ? null : !x.v })); }
  if (q('#lUse')) return lootUse();
  if (b = q('[data-ln]')) { const w = b.dataset.ln; return run(() => lootAdd(w || null)); }
  if (q('#lInO')) return run(async () => shownAgain(await api('loot_includes', S.d.k, null)));
  if (q('#lIn')) return run(async () => pickWin(T('Draw together with'), named(await api('loot_choices', S.d.k, 'loot')), k => run(async () => shownAgain(await api('loot_includes', S.d.k, k))), T('The lines of both tables are put together, and one of them is drawn.')));
  if (b = q('[data-xf]')) return run(async () => { took(await api('drop_file', b.dataset.xf)); await again(); });
  if (b = q('[data-gf]')) return run(() => goFile(b.dataset.gf));
  if (b = q('[data-g]')) { const [s, k] = JSON.parse(b.dataset.g); if ($('#ov').classList.contains('on')) shut(); return run(async () => { if (S.lists.rows && !CATS.some(c => c[0] === s) && !rowsOf(s).length) await loadTable(s); S.view = 'edit'; S.q = $('#q').value = ''; S.only = 0; S.sub = ''; await pick(k, s); draw(); }); }
  if (b = q('[data-news]')) { (S.read = S.read || []).push(b.dataset.news); return drawTop(); }
  if (b = q('nav [data-v]')) return run(() => view(b.dataset.v));
  if (b = q('[data-c]')) return run(async () => { if (S.many) manyOff(); S.cat = b.dataset.c; S.sub = ''; S.all = 0; const k = first(); if (k) await pick(k); else S.sel = S.d = null; draw(); $('#grid').scrollTop = 0; });
  if (q('#others')) { return win(head(T('Other tables')) + `<div class="wb"><p class="dim">${esc(T('Everything else in data.cdb, with the names the developers use.'))}</p>${S.lists.other.map(([n, c]) => `<button data-tb="${esc(n)}" style="margin:0 6px 8px 0">${esc(n)} <span class="dim num">${num(c)}</span></button>`).join('')}</div>`, 'one'); }
  if (b = q('[data-tb]')) return run(async () => { shut(); if (!rowsOf(b.dataset.tb).length) await loadTable(b.dataset.tb); S.cat = b.dataset.tb; S.sub = S.q = $('#q').value = ''; S.all = 1; const k = first(); if (k) await pick(k); draw(); });
  if (b = q('[data-s]')) { S.sub = b.dataset.s; drawSubs(); drawGrid(); if (S.many) drawInsp(); return; }
  if (b = q('[data-o]')) { S.only = +b.dataset.o; return draw(); }
  if (q('#showall')) { S.all = 1; const y = $('#grid').scrollTop; drawSubs(); drawGrid(); $('#grid').scrollTop = y; return; }
  if (q('#bMany')) { if (S.many) { manyOff(); drawInsp(); return mark(); } S.many = { keys: new Set(), look: null, op: 'set' }; $('#bMany').classList.add('on'); drawGrid(); return drawInsp(); }
  if (q('#bFx')) return run(() => fxWin(S.cat));
  if (q('#mOff')) { manyOff(); drawGrid(); return drawInsp(); }
  if (S.many && (b = q('#grid [data-k]'))) { const K = S.many.keys, k = b.dataset.k, L = shownRows().map(r => r.k), a = L.indexOf(S.many.at), z = L.indexOf(k); if (ev.shiftKey && a >= 0) L.slice(Math.min(a, z), Math.max(a, z) + 1).forEach(x => K.add(x)); else K.has(k) ? K.delete(k) : K.add(k); S.many.at = k; mark(); return run(lookMany); }
  if (q('#mAll')) { shownRows().forEach(r => S.many.keys.add(r.k)); mark(); return run(lookMany); }
  if (q('#mNone')) { S.many.keys.clear(); mark(); return run(lookMany); }
  if (q('#mGo')) { const v = $('#mV'), x = v && (v.dataset.num ? read(v.value) : +v.value), f = S.many.look.fields.find(f => JSON.stringify(f.p) === S.many.p), op = $('#mO').value; if (op !== 'remove' && isNaN(x)) return v.focus(); return run(() => doMany(f.p, op === 'set' && f.rm && S.many.also ? 'give' : op, op === 'remove' ? null : f.kind === 'bool' ? !!x : x)); }
  if (b = q('[data-mb]')) { const p = JSON.parse(q('[data-mf]').dataset.mf), i = +b.dataset.mb, to = b.dataset.to; return run(() => doMany(p, to, i)); }
  if (b = q('[data-pw]')) return S.pw(b.dataset.pw);
  if (b = q('[data-la]')) { const p = JSON.parse(b.dataset.la); return run(() => addLine(p)); }
  if (b = q('[data-lb]')) { const p = JSON.parse(b.dataset.lb); return run(async () => shownAgain(await api('list_back', S.d.s, S.d.k, p))); }
  if (b = q('[data-lx]')) { const p = JSON.parse(b.dataset.lp), i = +b.dataset.lx; return run(async () => shownAgain(await api('take_line', S.d.s, S.d.k, p, i))); }
  if (q('#addp')) return run(addProp);
  if (q('#aText')) return run(textWin);
  if (q('#aCopy')) return run(copyWin);
  if (q('#aVary')) return run(() => varyWin([S.d.k]));
  if (q('#mVary')) return run(() => varyWin([...S.many.keys]));
  if (q('#mRec')) return run(() => recWin([...S.many.keys]));
  if (q('#mTab')) return tabWin([...S.many.keys]);
  if (q('#mkRec')) return recipeFor();
  if (q('#aGone')) return run(async () => { took(await api('drop', S.d.s, S.d.k, 'new')); const k = first(); if (k) await pick(k); else S.sel = S.d = null; draw(); toast(T('Taken out of the mod.'), T('Undo'), undo); });
  if (b = q('#grid [data-k]') || q('[data-go]')) return run(async () => { const k = b.dataset.k || b.dataset.go; await pick(k); mark(); drawInsp(); drawGuide(); stop(); });
  if (b = q('[data-f]')) {
    const f = S.d.fields.find(f => JSON.stringify(f.p) === b.dataset.f), d = q('[data-d]');
    if (d) return run(async () => { const now = S.d.fields.find(x => JSON.stringify(x.p) === b.dataset.f); await change(f.p, Math.round((now.v + +d.dataset.d) * 1e6) / 1e6); drawGuide(); });
    if (q('[data-sw]')) return run(() => change(f.p, !f.v));
    if (b = q('[data-fl]')) { const i = 1 << +b.dataset.fl; return run(() => change(f.p, S.d.fields.find(x => x.kind === 'flags' && JSON.stringify(x.p) === JSON.stringify(f.p)).v ^ i)); }
    if (q('[data-rm]')) return run(() => change(f.p, null));
    if (q('[data-ref]')) return run(async () => pickWin(plain(f), named(await api('refs', f.table)), k => run(() => change(f.p, k))));
    if (q('[data-r]')) return run(() => change(f.p, f.o ?? f.b));
    return;
  }
  if (q('#orig')) return run(async () => { const r = await api('original', S.d.s, S.d.k); took(r); S.d = r.detail; drawInsp(); mark(); drawTop(); drawCats(); drawGuide(); });
  if (q('#raw')) return run(async () => { const r = await api('line_of', S.d.s, S.d.k); await goFile('data.cdb', r.line); });
  if (q('#bUndo')) return undo();
  if (q('#bRedo')) return step('redo');
  if (q('#bDisc')) return run(async () => { took(await api('discard')); await again(); toast(T('Every change was taken out.'), T('Undo'), undo); });
  if (q('#bMake')) return run(makeWin);
  if (q('#bDiff')) return run(diffWin, T('Comparing…'));
  if (q('#bOpen')) return openWin();
  if (q('#bGame')) return run(async () => { const r = await api('choose_game'); if (r.path) await start(); });
  if (q('#bGuide')) { if (S.guide) { S.guide = 0; return drawGuide(); } return run(() => guide()); }
  if (q('#gx')) { S.guide = 0; return drawGuide(); }
  if (b = q('[data-ch]')) { S.chap = +b.dataset.ch; $('#gd').scrollTop = 0; return drawGuide(); }
  if (b = q('[data-l].lang')) return run(async () => { const r = await api('set_lang', b.dataset.l); LG = r.lang; TX = r.texts; took(r); S.ch = null; S.lists && (S.lists.rows = {}); words(); if (!S.st) return; await same(); S.pv = null; S.sub = ''; draw(); if (S.guide) await guide(); if (S.view === 'files' || S.view === 'quick') await view(S.view); });
  if (b = q('[data-w]')) return G1[b.dataset.w]();
  if (b = q('[data-mod]')) return run(async () => { const r = await api('open_mod', b.dataset.mod); shut(); S.view = 'edit'; await swap(r); });
  if (b = q('[data-mn]')) return renameWin(b.dataset.mn);
  if (b = q('[data-mc]')) return run(async () => { const r = await api('copy_mod', b.dataset.mc); took(r); drawTop(); openWin(); toast(T('Copied, with the name %s.', r.name)); });
  if (b = q('[data-md]')) { const m = b.dataset.md; return ask(T('Delete this mod?'), T('%s goes to the Removed folder, beside your other mods. A res1.pak that you made from it stays where it is.', m), T('Delete')).then(y => !y ? openWin() : run(async () => {
    const r = await api('remove_mod', m); if (r.lists) await swap(r); else { took(r); drawTop(); } openWin();
    toast(T('%s was deleted.', m), T('Undo'), () => run(async () => { const x = await api('return_mod', r.at); took(x); drawTop(); openWin(); }));
  })); }
  if (b = q('[data-imp]')) return openPak(+b.dataset.imp);
  if (b = q('[data-out]')) return run(outWin);
  if (b = q('[data-put]')) return putBack(b.dataset.put);
  // files
  if (b = q('[data-pk]')) { const p = b.dataset.pk; if (b.checked) { [...S.pick].forEach(x => x.startsWith(p + '/') && S.pick.delete(x)); S.pick.add(p); } else S.pick.delete(p); return run(drawTree); }
  if (b = q('[data-dir]')) { const k = kid(b.dataset.dir); S.open[k] = !S.open[k]; return run(drawTree); }
  if (b = q('#trs [data-file]')) return run(async () => { await openFile(b.dataset.file); S.pv.rev = S.st.rev; await drawTree(); });
  if (q('#bUnp')) return run(() => unpack(), T('Unpacking…'));
  if (q('#bFold') || q('#bFold2')) return run(() => api('show', 'unpacked'));
  if (q('#bBack')) return run(back, T('Looking at your files…'));
  if (q('#bBad')) return S.pv.top(S.pv.bad.line);
  if (q('#bFix')) return run(async () => { const l = S.pv.bad.line; await api('repair', S.pv.path); await openFile(S.pv.path, l, 'unpacked'); if (!S.pv.bad) toast(T('Repaired. Now bring it back into your mod.')); });
  if (b = q('[data-see]')) { shut(); return run(() => goFile(b.dataset.see, +b.dataset.l, 'unpacked')); }
  if (q('#bBring')) { const L = $$('[data-br]:checked').map(e => e.dataset.br); if (!L.length) return; return run(async () => { const r = await api('bring', L); shut(); took(r); for (const k in ICON) delete ICON[k]; S.pv = null; await again(); toast(T('Your edited files are in the mod now.')); }); }
});
const step = what => run(async () => { took(await api(what)); await again(); });
function undo() { return step('undo'); }
async function same() {                          // what the right side shows, read again; another one when it is gone
  if (!S.d) return;
  const { s, k } = S.d; if (!rowsOf(s).length) await loadTable(s);
  if (rowsOf(s).some(r => r.k === k) || S.d.locked) S.d = await api('detail', s, k);
  else { S.sel = first(); S.d = S.sel ? await api('detail', S.cat, S.sel) : null; }
}
async function again() {                         // the same place, after something changed
  if (!S.lists.cats[S.cat] && !rowsOf(S.cat).length) await loadTable(S.cat);
  if (S.many) { S.many.keys = new Set([...S.many.keys].filter(k => rowsOf(S.cat).some(r => r.k === k))); S.many.look = S.many.keys.size ? await api('bulk_look', S.cat, [...S.many.keys]) : null; }
  await same();
  if (S.view === 'files') { S.pv && (S.pv.rev = -1); await view('files'); } else { if (S.view === 'quick') S.qk = await api('quick'); draw(); }
}
document.addEventListener('change', ev => {
  const t = ev.target, F = t.closest('[data-f]');
  if (F && t.dataset.mo !== undefined) return run(() => change(JSON.parse(F.dataset.f), t.value));
  if (F && (t.dataset.num !== undefined || t.dataset.en !== undefined)) { const p = JSON.parse(F.dataset.f), v = t.dataset.num !== undefined ? read(t.value) : +t.value; return run(async () => { try { if (isNaN(v)) throw new Error(T('This number does not work here.')); await change(p, v); } catch (e) { drawInsp(); throw e; } drawGuide(); }); }
  if (t.dataset.qi && t.closest('#ql')) { const x = qAll().find(x => x.id === t.closest('[data-q]').dataset.q), n = t.dataset.num ? read(t.value) : +t.value, v = t.value === '' || isNaN(n) ? null : x.kind === 'pick' ? +t.value : Math.round(Math.max(x.lo, Math.min(x.hi, n)) / (x.step === 1 ? 1 : .01)) * (x.step === 1 ? 1 : .01); if (t.value !== '' && isNaN(n)) { t.value = dec(x.v); return toast(T('This number does not work here.'), null, null, true); } return run(async () => { try { await setQuick({ [x.id]: v === null ? null : +v.toFixed(4) }); } catch (e) { drawQuick(); throw e; } }); }
  if (t.dataset.lf) { const i = +t.closest('[data-lt]').dataset.lt, v = t.value === '' ? null : +t.value, f = t.dataset.lf; return run(async () => { try { shownAgain(await api('loot_set', S.d.k, i, f, v)); } catch (e) { drawInsp(); throw e; } }); }
  if (t.id === 'mAlso') { S.many.also = t.checked; drawInsp(); }
  if (t.id === 'subsel') { S.sub = t.value; drawGrid(); if (S.many) drawInsp(); }
  if (t.id === 'mP') { S.many.p = t.value; drawInsp(); }
  if (t.id === 'mO') { S.many.op = t.value; drawInsp(); }
  if (t.id === 'mods') { const m = [S.st.mod, ...S.st.mods][+t.value]; if (m !== S.st.mod) run(async () => { try { await swap(await api('open_mod', m)); if (S.view === 'files') await view('files'); } catch (e) { drawTop(); throw e; } }); }
  if (t.id === 'paks') { S.src = t.value; S.pick.clear(); S.pv = null; run(async () => { const k = await kids(''); S.file = k.files[0]?.[0] || S.file; $('#prev').innerHTML = ''; if (k.files[0]) { await openFile(S.src === 'res.pak' ? 'data.cdb' : k.files[0][0]); S.pv.rev = S.st.rev; } await drawTree(); }); }
  if (t.id === 'chs') { S.chap = +t.value; $('#gd').scrollTop = 0; drawGuide(); }
});
let qT, fT;
$('#q').addEventListener('input', e => { clearTimeout(qT); qT = setTimeout(() => {
  S.q = e.target.value.trim(); S.only = 0; const q = S.q.toLowerCase();
  if (q && !rowsOf(S.cat).some(r => hit(r, q))) { const c = CATS.find(c => rowsOf(c[0]).some(r => hit(r, q))); if (c) S.cat = c[0]; }
  $$('#only button').forEach((b, i) => b.classList.toggle('on', !i)); drawCats(); drawSubs(); drawGrid(); $('#grid').scrollTop = 0; if (S.many) { if (S.many.cat !== S.cat && ![...S.many.keys].every(k => rowsOf(S.cat).some(r => r.k === k))) { S.many.keys.clear(); S.many.look = null; mark(); } drawInsp(); } drawGuide();
}, 130); });
$('#qq').addEventListener('input', e => { clearTimeout(qT); qT = setTimeout(() => { S.qq = e.target.value.trim(); $('#ql').scrollTop = 0; drawQuick(); }, 130); });
$('#ql').addEventListener('input', e => { const t = e.target; if (t.type === 'range') { t.parentNode.querySelector('[data-num]').value = dec(t.value); t.style.setProperty('--p', (t.value - t.min) / (t.max - t.min) * 100 + '%'); } });
$('#fq').addEventListener('input', e => { clearTimeout(fT); fT = setTimeout(() => { S.fq = e.target.value.trim(); run(drawTree); }, 200); });
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && $('#ov').classList.contains('on')) { if ($('#lv')) return stay(); return leave(); }
  if ($('#ov').classList.contains('on') || !S.st || !e.ctrlKey) return;
  const kk = e.key.toLowerCase();
  if (kk === 'f') { e.preventDefault(); if (S.view === 'files') $('#fnd')?.focus(); else if (S.view === 'quick') { $('#qq').focus(); $('#qq').select(); } else run(async () => { if (S.view !== 'edit') await view('edit'); $('#q').focus(); $('#q').select(); }); }
  if ((kk === 'z' || kk === 'y') && !/INPUT|TEXTAREA/.test(e.target.tagName)) { e.preventDefault(); const f = kk === 'y' || e.shiftKey; if (S.st[f ? 'redo' : 'undo']) step(f ? 'redo' : 'undo'); }
});
document.addEventListener('dragover', e => { e.preventDefault(); document.body.classList.add('drag'); });
['dragleave', 'drop'].forEach(n => document.addEventListener(n, e => { e.preventDefault(); document.body.classList.remove('drag'); }));
window.addEventListener('resize', () => { if (S.view === 'files') paint(); });
const boot = () => run(async () => { try { await start(); } catch (e) { $('#load').textContent = e.message; } });
if (location.protocol.startsWith('http')) boot(); else if (window.pywebview?.api) boot(); else window.addEventListener('pywebviewready', boot, { once: true });
