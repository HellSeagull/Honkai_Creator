import {
  RES, SLOTS, loadDb, computeStats, buildFromEnka, blankBuild, promotionFor, relicId,
  mainAffixValue, subAffixInfo, fmtStat, fmtProp, skillLevels, traceNodes, treeIds, isEnhanced, buildFromHoyolab,
} from './calc.js';

const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const img = p => p ? RES + p : '';
// Card sizes in CSS pixels, per style; the PNG export scales them up.
const CARD_SIZES = { default: [1200, 600], showcase: [1500, 616] };
const SLOT_NAMES = { HEAD: 'Head', HAND: 'Hands', BODY: 'Body', FOOT: 'Feet', NECK: 'Planar Sphere', OBJECT: 'Link Rope' };

let db;
const state = {
  build: null,
  meta: { nickname: '', uid: '' },          // player shown on the card
  options: {
    showPlayer: true, zoom: 1, offX: 0, offY: 0, subtitle: '',
    style: localStorage.getItem('style') || 'showcase', rollCounts: true,
    exportWidth: localStorage.getItem('exportWidth') || '2560',
  },
  showcase: [],                             // characters of the last loaded HoYoLAB or saved profile
  showcaseIndex: 0,
};

// ---------- helpers ----------
function status(msg, kind = '') {
  const el = $('#status');
  el.textContent = msg;
  el.className = 'status ' + kind;
}
function getPath(obj, path) { return path.split('.').reduce((o, k) => o?.[k], obj); }
function setPath(obj, path, value) {
  const keys = path.split('.');
  const last = keys.pop();
  const target = keys.reduce((o, k) => o[k], obj);
  target[last] = value;
}
const sortedBy = (obj, key = 'name') => Object.values(obj).sort((a, b) => String(a[key]).localeCompare(String(b[key])));
const options = (list, selected, label = x => x.name, value = x => x.id) =>
  list.map(x => `<option value="${esc(value(x))}" ${String(value(x)) === String(selected) ? 'selected' : ''}>${esc(label(x))}</option>`).join('');
const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
const stars = n => '★'.repeat(n);

// ---------- card ----------
function renderCard() {
  const card = $('#card');
  const b = state.build;
  if (!b) { card.innerHTML = '<div class="empty">Click “My HoYoLAB”, open a saved showcase or build, or click “New build”.</div>'; return; }
  const ch = db.characters[b.charId];
  if (!ch) { card.innerHTML = `<div class="empty">Character ${esc(b.charId)} is not in the local data. Run update-data.bat.</div>`; return; }
  const st = computeStats(db, b);
  const el = db.elements[ch.element];
  const path = db.paths[ch.path];
  const o = state.options;
  const lc = b.lightCone && db.light_cones[b.lightCone.id];
  const maxLevel = [20, 30, 40, 50, 60, 70, 80][b.promotion] ?? 80;

  const eidolons = ch.ranks.map((rid, i) => {
    const r = db.character_ranks[rid];
    return `<div class="eido ${i < b.eidolon ? 'on' : ''}"><img src="${img(r?.icon)}" alt=""></div>`;
  }).join('');

  const skills = skillLevels(db, b).map(s =>
    `<div class="skill"><img src="${img(s.icon)}" alt=""><span class="${s.extra ? 'boosted' : ''}">${s.level + s.extra}</span></div>`).join('');
  const majors = traceNodes(db, b).filter(t => !t.levels[0]?.properties.length && t.icon && !t.icon.includes('technique'));
  const traces = majors.map(t => `<div class="trace ${b.traces?.[t.id] ? 'on' : ''}"><img src="${img(t.icon)}" alt=""></div>`).join('');

  const statRows = st.rows.map(r => `
    <div class="stat">
      <img src="${img(r.icon)}" alt=""><span class="sname">${esc(r.name)}</span>
      <span class="sval">${r.field === 'spd' ? (st.official ? String(Math.floor(r.value)) : (Math.floor(r.value * 100 + 1e-6) / 100).toFixed(2)) : fmtStat(r.value, r.percent)}
        ${r.base !== null && r.bonus >= 0.5 ? `<small>${Math.floor(r.base)} <b>+${Math.floor(r.bonus)}</b></small>` : ''}</span>
    </div>`).join('');

  const relics = b.relics.map((r, i) => {
    if (!r) return `<div class="relic empty-slot">${SLOT_NAMES[SLOTS[i]]}</div>`;
    const info = db.relics[r.id];
    const m = mainAffixValue(db, r);
    const subs = r.subs.map(s => {
      const a = subAffixInfo(db, r, s);
      if (!a) return '';
      const p = db.properties[a.property];
      return `<div class="sub"><img src="${img(p?.icon)}" alt=""><span>${fmtProp(db, a.property, s.value)}</span><i>${'•'.repeat(Math.max(0, s.cnt - 1))}</i></div>`;
    }).join('');
    return `<div class="relic">
      <div class="rtop"><img class="ricon" src="${img(info?.icon)}" alt="">
        <div class="rmain">${m ? `<img src="${img(db.properties[m.type]?.icon)}" alt=""><b>${fmtProp(db, m.type, m.value)}</b>` : ''}
        <span class="rlvl">+${r.level}</span></div></div>
      <div class="subs">${subs}</div></div>`;
  }).join('');

  const sets = st.sets.map(s => `<div class="set"><img src="${img(s.icon)}" alt=""><span>${esc(s.name)}</span><b>${s.pieces}</b></div>`).join('');

  card.style.setProperty('--el', el?.color || '#888');
  const [cw, chh] = CARD_SIZES[o.style] || CARD_SIZES.default;
  card.style.width = cw + 'px';
  card.style.height = chh + 'px';
  card.className = 'style-' + (CARD_SIZES[o.style] ? o.style : 'default');
  if (o.style === 'showcase') {
    card.innerHTML = renderShowcase({ b, ch, st, el, path, lc, maxLevel, o });
    fitCard();
    return;
  }
  card.innerHTML = `
    <div class="c-left">
      <img class="portrait" src="${img(ch.portrait)}" alt=""
        style="transform: translate(${o.offX}px, ${o.offY}px) scale(${o.zoom})">
      <div class="eidolons">${eidolons}</div>
      <div class="identity">
        <div class="cname">${esc(ch.name)}</div>
        <div class="cline"><img src="${img(el?.icon)}" alt=""><img src="${img(path?.icon)}" alt="">
          <span>Lv. ${b.level}<small>/${maxLevel}</small></span><span class="rar">${stars(ch.rarity)}</span></div>
        ${o.subtitle ? `<div class="subtitle">${esc(o.subtitle)}</div>` : ''}
      </div>
      ${o.showPlayer && (state.meta.nickname || state.meta.uid) ? `<div class="player">${esc(state.meta.nickname)} ${state.meta.uid ? '· UID ' + esc(state.meta.uid) : ''}</div>` : ''}
    </div>
    <div class="c-mid">
      <div class="skills">${skills}</div>
      <div class="traces">${traces}</div>
      ${lc ? `<div class="lc"><img src="${img(lc.portrait || lc.icon)}" alt="">
        <div><div class="lcname">${esc(lc.name)}</div><div class="rar">${stars(lc.rarity)}</div>
        <div class="lcline"><span class="sup">S${b.lightCone.rank}</span> Lv. ${b.lightCone.level}</div></div></div>`
        : '<div class="lc nolc">No light cone</div>'}
      <div class="stats">${statRows}</div>
    </div>
    <div class="c-right">
      <div class="relics">${relics}</div>
      <div class="sets">${sets}</div>
    </div>`;
  fitCard();
}

function fitCard() {
  const wrap = $('#card-wrap');
  const [w, h] = cardSize();
  const scale = Math.min(1, wrap.clientWidth / w);
  $('#card').style.transform = `scale(${scale})`;
  wrap.style.height = h * scale + 'px';
}
function cardSize() { return CARD_SIZES[state.options.style] || CARD_SIZES.default; }

// ---------- "Showcase" card style (layout in the spirit of Enka.Network's cards) ----------
const fmtRowValue = (r, st) => r.field === 'spd'
  ? (st.official ? String(Math.floor(r.value)) : (Math.floor(r.value * 100 + 1e-6) / 100).toFixed(2))
  : fmtStat(r.value, r.percent);

// Skill rows with their trace chains: row 1 = basic ATK + the free stat nodes,
// rows 2-4 = skill / ultimate / talent + one major trace and the nodes that follow it.
function traceRows(b) {
  const nodes = traceNodes(db, b);
  const children = {};
  for (const t of nodes) for (const p of t.pre_points || []) (children[p] ||= []).push(t);
  const chain = t => [t, ...(children[t.id] || []).flatMap(chain)];
  const isStat = t => (t.levels[0]?.properties || []).length > 0;
  const roots = nodes.filter(t => !(t.pre_points || []).length && t.anchor !== 'Point05');
  const majors = roots.filter(t => !isStat(t));
  const minorChains = roots.filter(isStat).flatMap(chain);
  const skills = skillLevels(db, b);
  const rows = skills.slice(0, 4).map((s, i) => ({ skill: s, chain: i === 0 ? minorChains : majors[i - 1] ? chain(majors[i - 1]) : [] }));
  const extra = skills.slice(4);   // e.g. memosprite skills
  return { rows, extra, isStat };
}

function renderShowcase({ b, ch, st, el, path, lc, maxLevel, o }) {
  const skillHtml = s => `<div class="sc-skill"><img src="${img(s.icon)}" alt=""><span class="${s.extra ? 'boosted' : ''}">${s.level + s.extra}</span></div>`;
  const { rows, extra, isStat } = traceRows(b);
  const tree = rows.map(r => `<div class="sc-trow">${skillHtml(r.skill)}${r.chain.map(t => {
      const p = t.levels[0]?.properties?.[0];
      const icon = isStat(t) ? db.properties[p.type]?.icon : t.icon;
      return `<i class="sc-link"></i><div class="sc-node ${isStat(t) ? 'minor' : 'major'} ${b.traces?.[t.id] ? 'on' : ''}"><img src="${img(icon)}" alt=""></div>`;
    }).join('')}</div>`).join('')
    + (extra.length ? `<div class="sc-trow">${extra.map(skillHtml).join('')}</div>` : '');

  const eidolons = ch.ranks.map((rid, i) =>
    `<div class="sc-eido ${i < b.eidolon ? 'on' : ''}"><img src="${img(db.character_ranks[rid]?.icon)}" alt=""></div>`).join('');

  let lcHtml = '<div class="sc-lc nolc">No light cone</div>';
  if (lc) {
    const lp = db.light_cone_promotions[lc.id]?.values[b.lightCone.promotion];
    const lv = k => lp ? Math.floor(lp[k].base + lp[k].step * (b.lightCone.level - 1)) : 0;
    const prop = t => img(db.properties[t]?.icon);
    lcHtml = `<div class="sc-lc">
      <div class="sc-lcart"><img src="${img(lc.portrait || lc.icon)}" alt=""><span class="rar">${stars(lc.rarity)}</span></div>
      <div class="sc-lcinfo"><div class="sc-lcname">${esc(lc.name)}</div>
        <div class="sc-lcline"><span class="sup">${['I', 'II', 'III', 'IV', 'V'][b.lightCone.rank - 1] ?? b.lightCone.rank}</span>
          Lv. ${b.lightCone.level}<small>/${[20, 30, 40, 50, 60, 70, 80][b.lightCone.promotion] ?? 80}</small></div>
        <div class="sc-lcstats"><span><img src="${prop('MaxHP')}" alt="">${lv('hp')}</span><span><img src="${prop('Attack')}" alt="">${lv('atk')}</span>
          <span><img src="${prop('Defence')}" alt="">${lv('def')}</span></div></div></div>`;
  }

  const statRows = st.rows.map(r => {
    let small = '';
    const split = st.official && b.officialSplit?.[r.field];
    if (split && split[1] > 0) small = `${split[0]} + ${split[1]}`;
    else if (r.base !== null && r.bonus >= 0.5) small = `${Math.floor(r.base)} + ${Math.floor(r.bonus)}`;
    else if (r.field in st.critBase && r.value - st.critBase[r.field] > 1e-6) small = '+' + fmtStat(r.value - st.critBase[r.field], true);
    return `<div class="sc-stat"><img src="${img(r.icon)}" alt=""><span class="sname">${esc(r.name)}</span>
      <span class="sval">${fmtRowValue(r, st)}${small ? `<small>${small}</small>` : ''}</span></div>`;
  }).join('');

  const relicRow = (r, i) => {
    if (!r) return `<div class="sc-relic empty">${SLOT_NAMES[SLOTS[i]]}</div>`;
    const m = mainAffixValue(db, r);
    const subs = r.subs.map(s => {
      const a = subAffixInfo(db, r, s);
      if (!a) return '';
      return `<div class="sc-sub"><img src="${img(db.properties[a.property]?.icon)}" alt="">+${fmtProp(db, a.property, s.value)}${o.rollCounts && s.cnt > 1 ? `<i>${'•'.repeat(s.cnt - 1)}</i>` : ''}</div>`;
    }).join('');
    return `<div class="sc-relic">
      <div class="sc-ricon"><img class="pic" src="${img(db.relics[r.id]?.icon)}" alt="">
        <span class="lvl">+${r.level}</span>${m ? `<img class="mi" src="${img(db.properties[m.type]?.icon)}" alt=""><b>${fmtProp(db, m.type, m.value)}</b>` : ''}</div>
      <div class="sc-subs">${subs}</div></div>`;
  };
  const setLine = s => `<div class="sc-set"><b>${s.pieces}</b><span>${esc(s.name)}</span></div>`;
  const cavern = st.sets.filter(s => Number(s.id) < 300).map(setLine).join('');
  const planar = st.sets.filter(s => Number(s.id) >= 300).map(setLine).join('');

  return `
    <img class="sc-bg" src="${img(ch.portrait)}" alt="">
    <div class="sc-art">
      <img class="portrait" src="${img(ch.portrait)}" alt=""
        style="transform: translate(calc(-50% + ${o.offX}px), ${o.offY}px) scale(${o.zoom})">
      ${o.showPlayer && (state.meta.nickname || state.meta.uid) ? `<div class="sc-player">${state.meta.nickname ? `<div>${esc(state.meta.nickname)}</div>` : ''}${state.meta.uid ? `<div>${esc(state.meta.uid)}</div>` : ''}</div>` : ''}
    </div>
    <div class="sc-eidos">${eidolons}</div>
    <div class="sc-mid">
      <div class="sc-name">${esc(ch.name)}</div>
      <div class="sc-line">Lv. ${b.level}<small>/${maxLevel}</small><img src="${img(el?.icon)}" alt=""><img src="${img(path?.icon)}" alt=""></div>
      ${o.subtitle ? `<div class="sc-subtitle">${esc(o.subtitle)}</div>` : ''}
      <div class="sc-tree">${tree}</div>
      ${lcHtml}
    </div>
    <div class="sc-stats">${statRows}</div>
    <div class="sc-relics">
      ${b.relics.slice(0, 4).map((r, i) => relicRow(r, i)).join('')}
      <div class="sc-sets">${cavern}${planar}</div>
      ${b.relics.slice(4).map((r, i) => relicRow(r, i + 4)).join('')}
    </div>`;
}
window.addEventListener('resize', fitCard);

// ---------- editor ----------
function num(path, value, min, max, step = 1, extra = '') {
  return `<input type="number" data-path="${path}" value="${value}" min="${min}" max="${max}" step="${step}" ${extra}>`;
}
function sel(path, html, extra = '') { return `<select data-path="${path}" ${extra}>${html}</select>`; }

function renderEditor() {
  const ed = $('#editor');
  const b = state.build;
  if (!b || !db.characters[b.charId]) { ed.innerHTML = ''; return; }
  const ch = db.characters[b.charId];
  const chars = sortedBy(db.characters);
  const lcs = sortedBy(db.light_cones).filter(l => l.rarity >= 3);
  const skillTrees = treeIds(db, b).map(id => db.character_skill_trees[id]).filter(t => t && t.max_level > 1 && t.level_up_skills.length);
  const nodes = traceNodes(db, b);

  const relicCols = SLOTS.map((slot, i) => {
    const r = b.relics[i];
    const planar = slot === 'NECK' || slot === 'OBJECT';
    const sets = sortedBy(db.relic_sets).filter(s => (Number(s.id) >= 300) === planar && relicId(db, s.id, slot));
    const setId = r ? db.relics[r.id]?.set_id : '';
    let body = '';
    if (r) {
      const info = db.relics[r.id];
      const mains = Object.values(db.relic_main_affixes[info.main_affix_id]?.affixes || {});
      const subsAvail = Object.values(db.relic_sub_affixes[info.sub_affix_id]?.affixes || {});
      const subRows = range(0, 3).map(k => {
        const s = r.subs[k];
        const a = s && subAffixInfo(db, r, s);
        const pctProp = a && db.properties[a.property]?.percent;
        return `<div class="subrow">
          ${sel(`relics.${i}.subs.${k}.affixId`, `<option value="">—</option>` + options(subsAvail, s?.affixId, x => db.properties[x.property]?.name ?? x.property, x => x.affix_id), `data-kind="sub" data-slot="${i}" data-k="${k}"`)}
          ${s ? `${num(`relics.${i}.subs.${k}.cnt`, s.cnt, 1, 6, 1, `data-kind="cnt" data-slot="${i}" data-k="${k}" title="Rolls"`)}
                 <input type="number" step="${pctProp ? 0.1 : 1}" data-path="relics.${i}.subs.${k}.value" ${pctProp ? 'data-pct="1"' : ''}
                   value="${pctProp ? +(s.value * 100).toFixed(2) : +s.value.toFixed(2)}" title="Value">` : ''}
        </div>`;
      }).join('');
      body = `
        <label>Main ${sel(`relics.${i}.mainAffixId`, options(mains, r.mainAffixId, x => db.properties[x.property]?.name ?? x.property, x => x.affix_id))}</label>
        <label>Level ${num(`relics.${i}.level`, r.level, 0, 15)}</label>
        <div class="subhead"><span>Substat</span><span>Rolls</span><span>Value</span></div>${subRows}`;
    }
    return `<div class="slot"><h4>${SLOT_NAMES[slot]}</h4>
      <select data-kind="set" data-slot="${i}"><option value="">— empty —</option>${options(sets, setId)}</select>${body}</div>`;
  }).join('');

  ed.innerHTML = `
    <div class="panel">
      <h3>Character</h3>
      <label>Character <select data-kind="char">${options(chars, b.charId)}</select></label>
      <label>Level ${num('level', b.level, 1, 80)}</label>
      <label>Ascension ${sel('promotion', options(range(0, 6).map(n => ({ id: n, name: n })), b.promotion))}</label>
      <label>Eidolon ${sel('eidolon', options(range(0, 6).map(n => ({ id: n, name: 'E' + n })), b.eidolon))}</label>
      ${ch.skill_trees.some(id => id.length === 8) ? `<label class="check"><input type="checkbox" data-kind="enhanced" ${isEnhanced(b) ? 'checked' : ''}> Enhanced version</label>` : ''}
      <h3>Skills</h3>
      <div class="skillgrid">${skillTrees.map(t => `<label><img src="${img(t.icon)}" alt="" title="${esc(t.name)}">${num(`traces.${t.id}`, b.traces?.[t.id] || 1, 1, t.max_level)}</label>`).join('')}</div>
      <h3>Traces <button class="small" data-kind="alltraces">All</button> <button class="small" data-kind="notraces">None</button></h3>
      <div class="tracegrid">${nodes.map(t => {
        const p = t.levels[0]?.properties[0];
        const label = p ? `${db.properties[p.type]?.name} +${fmtProp(db, p.type, p.value)}` : t.name;
        return `<button class="trace-toggle ${b.traces?.[t.id] ? 'on' : ''}" data-kind="trace" data-id="${t.id}" title="${esc(label)}"><img src="${img(t.icon)}" alt=""></button>`;
      }).join('')}</div>
    </div>
    <div class="panel">
      <h3>Light cone</h3>
      <label>Light cone <select data-kind="lc"><option value="">— none —</option>${options(lcs, b.lightCone?.id, x => `${x.name} (${x.rarity}★)`)}</select></label>
      ${b.lightCone ? `
        <label>Level ${num('lightCone.level', b.lightCone.level, 1, 80)}</label>
        <label>Ascension ${sel('lightCone.promotion', options(range(0, 6).map(n => ({ id: n, name: n })), b.lightCone.promotion))}</label>
        <label>Superimposition ${sel('lightCone.rank', options(range(1, 5).map(n => ({ id: n, name: 'S' + n })), b.lightCone.rank))}</label>` : ''}
      <h3>Card</h3>
      <label>Style <select data-opt="options.style">
        <option value="showcase" ${state.options.style === 'showcase' ? 'selected' : ''}>Showcase (Enka-like)</option>
        <option value="default" ${state.options.style !== 'showcase' ? 'selected' : ''}>Default</option></select></label>
      <label>PNG size <select data-opt="options.exportWidth">${[['2', '2× the card size'], ['2560', '1440p (2560 px wide)'], ['3840', '4K (3840 px wide)']]
        .map(([v, t]) => `<option value="${v}" ${String(state.options.exportWidth) === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
      <label class="check"><input type="checkbox" data-opt="options.rollCounts" ${state.options.rollCounts ? 'checked' : ''}> Show substat roll counts</label>
      <label>Player name <input type="text" data-opt="meta.nickname" value="${esc(state.meta.nickname)}"></label>
      <label>UID <input type="text" data-opt="meta.uid" value="${esc(state.meta.uid)}"></label>
      <label>Subtitle <input type="text" data-opt="options.subtitle" value="${esc(state.options.subtitle)}" placeholder="optional"></label>
      <label class="check"><input type="checkbox" data-opt="options.showPlayer" ${state.options.showPlayer ? 'checked' : ''}> Show player and UID</label>
      <label>Art zoom <input type="range" min="0.6" max="2.5" step="0.05" data-opt="options.zoom" value="${state.options.zoom}"></label>
      <label>Art X <input type="range" min="-400" max="400" step="5" data-opt="options.offX" value="${state.options.offX}"></label>
      <label>Art Y <input type="range" min="-400" max="400" step="5" data-opt="options.offY" value="${state.options.offY}"></label>
    </div>
    <div class="panel wide"><h3>Relics</h3><div class="slots">${relicCols}</div></div>`;
}

// Generic input handling: data-path edits the build, data-opt edits meta/options.
$('#editor').addEventListener('input', e => {
  const t = e.target;
  if (t.dataset.path && t.tagName === 'INPUT') {
    let v = t.type === 'number' ? Number(t.value) : t.value;
    if (t.dataset.pct) v /= 100;
    setPath(state.build, t.dataset.path, v);
    delete state.build.official;   // edited: recompute instead of using the game's numbers
    if (t.dataset.kind === 'cnt') resetSubValue(+t.dataset.slot, +t.dataset.k);
    if (t.dataset.path === 'level') state.build.promotion = promotionFor(v);
    if (t.dataset.path === 'lightCone.level') state.build.lightCone.promotion = promotionFor(v);
    renderCard();
  } else if (t.dataset.opt) {
    const v = t.type === 'checkbox' ? t.checked : t.type === 'range' ? Number(t.value) : t.value;
    setPath(state, t.dataset.opt, v);
    // remember the style and PNG size for next time
    if (t.dataset.opt === 'options.style') localStorage.setItem('style', v);
    if (t.dataset.opt === 'options.exportWidth') localStorage.setItem('exportWidth', v);
    renderCard();
  }
});
$('#editor').addEventListener('change', e => {
  const t = e.target;
  const b = state.build;
  const kind = t.dataset.kind;
  if (kind === 'char') {
    const old = b;
    state.build = blankBuild(db, t.value);
    state.build.lightCone = old.lightCone;
    state.build.relics = old.relics;
  } else if (kind === 'lc') {
    b.lightCone = t.value ? { id: t.value, level: 80, promotion: 6, rank: 1 } : null;
  } else if (kind === 'set') {
    const i = +t.dataset.slot;
    if (!t.value) b.relics[i] = null;
    else {
      const id = relicId(db, t.value, SLOTS[i]);
      const prev = b.relics[i];
      const info = db.relics[id];
      const mains = db.relic_main_affixes[info.main_affix_id]?.affixes || {};
      b.relics[i] = {
        id, level: prev?.level ?? 15,
        mainAffixId: prev && mains[prev.mainAffixId] ? prev.mainAffixId : Object.keys(mains)[0],
        subs: prev?.subs ?? [],
      };
    }
  } else if (kind === 'sub') {
    const i = +t.dataset.slot, k = +t.dataset.k;
    const subs = b.relics[i].subs;
    if (!t.value) subs.splice(k, 1);
    else if (subs[k]) { subs[k] = { affixId: t.value, cnt: subs[k].cnt, step: 0, value: 0 }; resetSubValue(i, k); }
    else { subs.push({ affixId: t.value, cnt: 1, step: 0, value: 0 }); resetSubValue(i, subs.length - 1); }
  } else if (t.tagName === 'INPUT' && /(^|\.)level$/.test(t.dataset.path || '')) {
    // ascension follows the level: redraw so its select shows the new value
  } else if (kind === 'enhanced') {
    // switch the trace tree: normal ids (1004001) <-> enhanced ids (11004001)
    const traces = {};
    for (const [id, lvl] of Object.entries(b.traces)) traces[t.checked ? '1' + id : id.slice(1)] = lvl;
    b.traces = traces;
    b.enhanced = t.checked;
  } else if (t.dataset.path && t.tagName === 'SELECT') {
    setPath(b, t.dataset.path, t.dataset.path.endsWith('affixId') ? t.value : Number(t.value));
  } else return;
  delete state.build.official;
  renderEditor();
  renderCard();
});
$('#editor').addEventListener('click', e => {
  const t = e.target.closest('button');
  if (!t) return;
  const b = state.build;
  if (t.dataset.kind === 'trace') b.traces[t.dataset.id] = b.traces[t.dataset.id] ? 0 : 1;
  else if (t.dataset.kind === 'alltraces' || t.dataset.kind === 'notraces') {
    for (const n of traceNodes(db, b)) b.traces[n.id] = t.dataset.kind === 'alltraces' ? 1 : 0;
  } else return;
  delete b.official;
  renderEditor();
  renderCard();
});

// A typical value for `cnt` rolls (each roll at its middle value).
function resetSubValue(i, k) {
  const r = state.build.relics[i];
  const s = r.subs[k];
  const a = s && subAffixInfo(db, r, s);
  if (!a) return;
  s.step = s.cnt;
  s.value = s.cnt * (a.base + a.step);
  const box = document.querySelector(`[data-path="relics.${i}.subs.${k}.value"]`);
  if (box) box.value = box.dataset.pct ? +(s.value * 100).toFixed(2) : +s.value.toFixed(2);
}

// ---------- roster (characters of a loaded showcase) ----------
function renderRoster() {
  $('#roster').innerHTML = state.showcase.map((av, i) => {
    const ch = db.characters[String(av.avatarId ?? av.id)];
    return `<button class="${i === state.showcaseIndex ? 'on' : ''}" data-i="${i}" title="${esc(ch?.name ?? av.avatarId)}">
      <img src="${img(ch?.icon)}" alt="${esc(ch?.name ?? av.avatarId)}"></button>`;
  }).join('');
}
$('#roster').addEventListener('click', e => {
  const t = e.target.closest('button');
  if (!t) return;
  pickShowcase(+t.dataset.i);
});
function pickShowcase(i) {
  state.showcaseIndex = i;
  const av = state.showcase[i];
  state.build = av.avatarId !== undefined ? buildFromEnka(db, av) : buildFromHoyolab(db, av);
  state.options = { ...state.options, zoom: 1, offX: 0, offY: 0 };
  renderRoster(); renderEditor(); renderCard();
}

function loadEnkaJson(j, source) {
  const d = j.detailInfo;
  if (!d) throw new Error(j.error || 'This file has no detailInfo');
  // assist character first, then the showcase list, without duplicates
  const list = [...(d.avatarDetailList || [])];
  state.showcase = list;
  state.meta = { nickname: d.nickname || '', uid: String(d.uid || j.uid || '') };
  pickShowcase(0);
  status(`${d.nickname} (UID ${state.meta.uid}): ${list.length} characters — ${source}`, 'ok');
}

function loadHoyoJson(j, uid, source, nickname = '') {
  const list = j.data?.avatar_list;
  if (!list) throw new Error(j.error || j.message || 'This file has no avatar_list');
  state.showcase = list;
  const keepName = state.meta.uid === String(uid) ? state.meta.nickname : '';
  state.meta = { nickname: nickname || keepName, uid: String(uid || state.meta.uid || '') };
  pickShowcase(0);
  status(`HoYoLAB${uid ? ` (UID ${uid})` : ''}: ${list.length} characters — ${source}. Stats shown are the game's own until you edit a build.`, 'ok');
}

// ---------- top bar ----------
async function refreshLists() {
  const [enka, builds, hoyo] = await Promise.all([
    fetch('/api/enka').then(r => r.json()), fetch('/api/builds').then(r => r.json()),
    fetch('/api/hoyolab/status').then(r => r.json()),
  ]);
  $('#cached').innerHTML = '<option value="">Saved showcases…</option>'
    + [].concat(hoyo.saved || []).filter(Boolean).map(x => `<option value="hoyolab:${esc(x.name)}">HoYoLAB ${esc(x.name)} (${esc(x.date)})</option>`).join('')
    + [].concat(enka).filter(Boolean).map(x => `<option value="enka:${esc(x.name)}">Enka ${esc(x.name)} (${esc(x.date)})</option>`).join('');
  $('#builds').innerHTML = '<option value="">Saved builds…</option>' + [].concat(builds).filter(Boolean).map(x => `<option value="${esc(x.name)}">${esc(x.name)}</option>`).join('');
}

$('#uid').addEventListener('keydown', e => { if (e.key === 'Enter') $('#hoyolab').click(); });

// HoYoLAB Battle Chronicle: all characters of your own account.
$('#hoyolab').addEventListener('click', async () => {
  try {
    const st = await fetch('/api/hoyolab/status').then(r => r.json());
    if (!st.login) return status('No HoYoLAB login saved yet: run set-hoyolab-login.bat, then try again.', 'err');
    // The account linked to the login (gives its UID and in-game nickname)
    let uid = $('#uid').value.trim();
    let nickname = '';
    try {
      status('Looking up your Star Rail account on HoYoLAB…');
      const roles = await fetch('/api/hoyolab/roles').then(r => r.json());
      const list = roles.data?.list || [];
      const acc = list.find(x => x.game_uid === uid) || (!uid && list[0]);
      if (acc) { uid = acc.game_uid; nickname = acc.nickname || ''; }
    } catch { /* offline: use the UID typed, and the saved copy */ }
    if (!uid) throw new Error('no Star Rail account found for this login; type your UID and retry');
    $('#uid').value = uid;
    status('Fetching your characters from HoYoLAB…');
    const r = await fetch(`/api/hoyolab/${uid}`);
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    const cached = r.headers.get('X-Source') === 'cache';
    loadHoyoJson(j, uid, cached ? `saved copy (HoYoLAB unavailable: ${r.headers.get('X-Source-Note')})` : 'fetched and saved on this PC', nickname);
    refreshLists();
  } catch (err) { status('HoYoLAB failed: ' + err.message, 'err'); }
});

$('#cached').addEventListener('change', async e => {
  if (!e.target.value) return;
  const [kind, uid] = e.target.value.split(':');
  const j = await fetch(`/saves/${kind}/${encodeURIComponent(uid)}.json`).then(r => r.json());
  $('#uid').value = uid;
  if (kind === 'hoyolab') loadHoyoJson(j, uid, 'saved copy');
  else loadEnkaJson(j, 'saved copy');
  e.target.value = '';
});

$('#new').addEventListener('click', () => {
  const first = sortedBy(db.characters)[0];
  state.build = blankBuild(db, state.build?.charId || first.id);
  state.showcase = [];
  renderRoster(); renderEditor(); renderCard();
  status('New build: pick a character, light cone and relics below.');
});

function snapshot() {
  return { app: 'card-maker-hsr', version: 1, build: state.build, meta: state.meta, options: state.options };
}
function applySnapshot(s) {
  state.build = s.build;
  state.meta = s.meta || state.meta;
  state.options = { ...state.options, ...(s.options || {}) };
  state.showcase = [];
  renderRoster(); renderEditor(); renderCard();
}

$('#save').addEventListener('click', async () => {
  if (!state.build) return;
  const suggested = `${db.characters[state.build.charId]?.name ?? state.build.charId} ${state.meta.nickname}`.trim().replace(/[^\w\- ]/g, '');
  const name = prompt('Build name (letters, digits, spaces, - and _):', suggested);
  if (!name) return;
  if (!/^[\w\- ]{1,60}$/.test(name)) return status('Invalid name.', 'err');
  const r = await fetch(`/api/builds/${encodeURIComponent(name)}`, { method: 'POST', body: JSON.stringify(snapshot()) });
  status(r.ok ? `Saved “${name}” in saves/builds.` : 'Save failed.', r.ok ? 'ok' : 'err');
  refreshLists();
});
$('#builds').addEventListener('change', async e => {
  if (!e.target.value) return;
  applySnapshot(await fetch(`/saves/builds/${encodeURIComponent(e.target.value)}.json`).then(r => r.json()));
  status(`Opened “${e.target.value}”.`, 'ok');
});
$('#delete').addEventListener('click', async () => {
  const name = $('#builds').value;
  if (!name) return status('Pick a saved build in the list first.', 'err');
  if (!confirm(`Delete the saved build “${name}”?`)) return;
  await fetch(`/api/builds/${encodeURIComponent(name)}`, { method: 'DELETE' });
  status(`Deleted “${name}”.`, 'ok');
  refreshLists();
});

$('#export-json').addEventListener('click', () => {
  if (!state.build) return;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(snapshot(), null, 2)], { type: 'application/json' }));
  a.download = `${db.characters[state.build.charId]?.tag ?? 'build'}.json`;
  a.click();
});
$('#import-json').addEventListener('change', async e => {
  const f = e.target.files[0];
  if (!f) return;
  try {
    const j = JSON.parse(await f.text());
    if (j.detailInfo) loadEnkaJson(j, 'file ' + f.name);
    else if (j.data?.avatar_list) loadHoyoJson(j, '', 'file ' + f.name);
    else if (j.build) { applySnapshot(j); status(`Opened ${f.name}.`, 'ok'); }
    else throw new Error('not a build or Enka file');
  } catch (err) { status('Could not read the file: ' + err.message, 'err'); }
  e.target.value = '';
});

$('#lang').addEventListener('change', async e => {
  db = await loadDb(e.target.value);
  localStorage.setItem('lang', e.target.value);
  renderRoster(); renderEditor(); renderCard();
});

$('#png').addEventListener('click', async () => {
  if (!state.build) return;
  status('Rendering PNG…');
  const card = $('#card');
  const saved = card.style.transform;
  card.style.transform = 'none';
  try {
    const [w, h] = cardSize();
    const ew = Number(state.options.exportWidth) || 2;
    const pixelRatio = ew <= 4 ? ew : ew / w;   // "2" = 2x, otherwise a target width in pixels
    const url = await htmlToImage.toPng(card, { pixelRatio, width: w, height: h, cacheBust: false });
    const a = document.createElement('a');
    a.href = url;
    a.download = `${db.characters[state.build.charId]?.tag ?? 'card'}-card.png`;
    a.click();
    status('PNG exported.', 'ok');
  } catch (err) { status('PNG export failed: ' + err.message, 'err'); }
  finally { card.style.transform = saved; }
});

$('#quit').addEventListener('click', async () => {
  if (!confirm('Stop Card Maker HSR?')) return;
  try { await fetch('/api/quit', { method: 'POST' }); } catch { /* already stopped */ }
  window.close();   // works in the app window opened by the Start menu shortcut
  status('Server stopped. You can close this tab.');
});

// ---------- start ----------
(async () => {
  const lang = localStorage.getItem('lang') || 'en';
  $('#lang').value = lang;
  try { db = await loadDb(lang); }
  catch (err) { status('Could not load the game data: ' + err.message + '. Is data/StarRailRes there?', 'err'); return; }
  renderCard();
  refreshLists().catch(() => {});
})();
