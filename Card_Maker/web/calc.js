// Game data loading and stat calculation. Everything here works from the local
// copy of StarRailRes in data/StarRailRes, so no website is needed.

export const RES = '/data/StarRailRes/';
const FILES = [
  'characters', 'character_promotions', 'character_skill_trees', 'character_ranks', 'character_skills',
  'light_cones', 'light_cone_promotions', 'light_cone_ranks',
  'relics', 'relic_sets', 'relic_main_affixes', 'relic_sub_affixes',
  'properties', 'elements', 'paths',
];

const TRAILBLAZER = { en: 'Trailblazer', fr: 'Pionnier·e' };

export async function loadDb(lang = 'en') {
  const db = { lang };
  await Promise.all(FILES.map(async f => {
    const r = await fetch(`${RES}index_new/${lang}/${f}.json`);
    if (!r.ok) throw new Error(`Missing data file ${lang}/${f}.json`);
    db[f] = await r.json();
  }));
  // The game names the Trailblazer "{NICKNAME}" (the player's name): show "Trailblazer (Path)" instead.
  for (const ch of Object.values(db.characters)) {
    if (ch.name.includes('{NICKNAME}')) {
      // odd ids (8001, 8003…) are the male Trailblazer, even ids the female one
      const sex = Number(ch.id) % 2 ? '♂' : '♀';
      ch.name = `${ch.name.replace('{NICKNAME}', TRAILBLAZER[lang] || TRAILBLAZER.en)} ${sex} (${db.paths[ch.path]?.name ?? ch.path})`;
    }
  }
  return db;
}

// Slot order used everywhere: Enka's relic "type" 1..6 maps to these.
export const SLOTS = ['HEAD', 'HAND', 'BODY', 'FOOT', 'NECK', 'OBJECT'];

// Stat rows shown on the card, with the property type used for their name and icon.
const ROW_TYPES = {
  hp: 'MaxHP', atk: 'Attack', def: 'Defence', spd: 'Speed',
  crit_rate: 'CriticalChanceBase', crit_dmg: 'CriticalDamageBase',
  break_dmg: 'BreakDamageAddedRatioBase', heal_rate: 'HealRatioBase', sp_rate: 'SPRatioBase',
  effect_hit: 'StatusProbabilityBase', effect_res: 'StatusResistanceBase',
};
const ALWAYS = ['hp', 'atk', 'def', 'spd', 'crit_rate', 'crit_dmg', 'break_dmg', 'sp_rate', 'effect_hit', 'effect_res'];
const SCALED = ['hp', 'atk', 'def', 'spd'];

export const lvlValue = (v, level) => v.base + v.step * (level - 1);

// Ascension a level needs by default (a level-20 unit is assumed not ascended yet).
export function promotionFor(level) {
  return [20, 30, 40, 50, 60, 70].filter(cap => level > cap).length;
}

export function relicId(db, setId, slot) {
  const hit = Object.values(db.relics).find(r => r.set_id === String(setId) && r.type === slot && r.rarity === 5);
  return hit ? hit.id : null;
}

export function mainAffixValue(db, relic) {
  const info = db.relics[relic.id];
  const a = info && db.relic_main_affixes[info.main_affix_id]?.affixes[relic.mainAffixId];
  return a ? { type: a.property, value: a.base + a.step * relic.level } : null;
}

export function subAffixInfo(db, relic, sub) {
  const info = db.relics[relic.id];
  return info && db.relic_sub_affixes[info.sub_affix_id]?.affixes[sub.affixId];
}

// Value of a substat after `cnt` rolls with `step` extra steps (Enka's format).
export function subValueFromSteps(a, cnt, step = 0) {
  return a.base * cnt + a.step * step;
}

// Convert one character of an Enka.Network response into this app's build format.
export function buildFromEnka(db, av) {
  const relics = Array(6).fill(null);
  for (const r of av.relicList || []) {
    const relic = { id: String(r.tid), level: r.level ?? 0, mainAffixId: String(r.mainAffixId), subs: [] };
    for (const s of r.subAffixList || []) {
      const a = subAffixInfo(db, relic, { affixId: String(s.affixId) });
      relic.subs.push({
        affixId: String(s.affixId), cnt: s.cnt, step: s.step ?? 0,
        value: a ? subValueFromSteps(a, s.cnt, s.step ?? 0) : 0,
      });
    }
    relics[(r.type ?? 1) - 1] = relic;
  }
  const traces = {};
  for (const t of av.skillTreeList || []) traces[t.pointId] = t.level;
  const eq = av.equipment;
  return {
    charId: String(av.avatarId), level: av.level ?? 1, promotion: av.promotion ?? promotionFor(av.level ?? 1),
    eidolon: av.rank ?? 0, traces,
    lightCone: eq ? { id: String(eq.tid), level: eq.level ?? 1, promotion: eq.promotion ?? promotionFor(eq.level ?? 1), rank: eq.rank ?? 1 } : null,
    relics,
  };
}

// ---------- HoYoLAB Battle Chronicle ----------
// HoYoLAB's numeric stat codes -> StarRailRes property types (relic stats).
const HOYO_PROP = {
  27: 'HPDelta', 29: 'AttackDelta', 31: 'DefenceDelta', 32: 'HPAddedRatio', 33: 'AttackAddedRatio',
  34: 'DefenceAddedRatio', 51: 'SpeedDelta', 52: 'CriticalChanceBase', 53: 'CriticalDamageBase',
  54: 'SPRatioBase', 55: 'HealRatioBase', 56: 'StatusProbabilityBase', 57: 'StatusResistanceBase',
  59: 'BreakDamageAddedRatioBase', 12: 'PhysicalAddedRatio', 14: 'FireAddedRatio', 16: 'IceAddedRatio',
  18: 'ThunderAddedRatio', 20: 'WindAddedRatio', 22: 'QuantumAddedRatio', 24: 'ImaginaryAddedRatio',
};
// HoYoLAB's codes for the character's final stats -> calc.js fields (used to check our results).
export const HOYO_FINAL = {
  1: 'hp', 2: 'atk', 3: 'def', 4: 'spd', 5: 'crit_rate', 6: 'crit_dmg', 7: 'heal_rate', 9: 'sp_rate',
  10: 'effect_hit', 11: 'effect_res', 12: 'physical_dmg', 14: 'fire_dmg', 16: 'ice_dmg', 18: 'thunder_dmg',
  20: 'wind_dmg', 22: 'quantum_dmg', 24: 'imaginary_dmg', 58: 'break_dmg', 71: 'elation_dmg',
};

const parseShown = s => parseFloat(String(s).replace('%', ''));

// Eidolon bonus levels for one skill tree point.
function eidolonBonus(db, charId, eidolon, pointId) {
  const ch = db.characters[charId];
  const t = db.character_skill_trees[pointId];
  if (!ch || !t?.level_up_skills?.length) return 0;
  let best = 0;
  for (const s of t.level_up_skills) {
    let n = 0;
    for (const rid of ch.ranks.slice(0, eidolon)) {
      for (const u of db.character_ranks[rid]?.level_up_skills || []) if (u.id === s.id) n += u.num;
    }
    best = Math.max(best, n);
  }
  return best;
}

// HoYoLAB shows rounded text ("7.7%") and the roll count: find the extra steps that give that text.
// The game truncates: keep the steps whose truncated value equals the text, then take the middle one.
function subFromShown(a, percent, cnt, shown) {
  const target = parseShown(shown);
  const decimals = (String(shown).split('.')[1] || '').replace('%', '').length;
  const f = 10 ** decimals;
  const all = range(0, cnt * 2).map(step => ({ step, v: subValueFromSteps(a, cnt, step) * (percent ? 100 : 1) }));
  const exact = all.filter(c => Math.abs(Math.floor(c.v * f + 1e-6) / f - target) < 1e-9);
  if (exact.length) return exact[Math.floor((exact.length - 1) / 2)].step;
  return all.reduce((b, c) => (Math.abs(c.v - target) < Math.abs(b.v - target) ? c : b)).step;
}
const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);

// Enhanced characters have a second trace tree (8-digit ids like 11004001); a build uses one of the two.
export function isEnhanced(b) {
  return b.enhanced ?? Object.keys(b.traces || {}).some(id => id.length === 8);
}
export function treeIds(db, b) {
  const enh = isEnhanced(b);
  return db.characters[b.charId].skill_trees.filter(id => (id.length === 8) === enh);
}

export function buildFromHoyolab(db, av) {
  const charId = String(av.id);
  const eidolon = av.rank ?? 0;
  const traces = {};
  // memosprite skills (Remembrance characters) are listed separately, in servant_detail
  for (const s of [...(av.skills || []), ...(av.servant_detail?.servant_skills || [])]) {
    if (!s.is_activated) continue;   // locked traces are listed too, at level 1
    // HoYoLAB's skill levels already include the eidolon bonus: store the base level.
    traces[s.point_id] = Math.max(1, s.level - eidolonBonus(db, charId, eidolon, s.point_id));
  }
  const relics = Array(6).fill(null);
  for (const r of [...(av.relics || []), ...(av.ornaments || [])]) {
    const info = db.relics[String(r.id)];
    if (!info) continue;
    const relic = { id: String(r.id), level: r.level ?? 0, mainAffixId: null, subs: [] };
    const mainType = HOYO_PROP[r.main_property?.property_type];
    const mains = db.relic_main_affixes[info.main_affix_id]?.affixes || {};
    relic.mainAffixId = Object.values(mains).find(m => m.property === mainType)?.affix_id ?? Object.keys(mains)[0];
    const subsAvail = Object.values(db.relic_sub_affixes[info.sub_affix_id]?.affixes || {});
    for (const p of r.properties || []) {
      const a = subsAvail.find(x => x.property === HOYO_PROP[p.property_type]);
      if (!a) continue;
      const cnt = p.times || 1;
      const step = subFromShown(a, db.properties[a.property]?.percent, cnt, p.value);
      relic.subs.push({ affixId: a.affix_id, cnt, step, value: subValueFromSteps(a, cnt, step) });
    }
    relics[(r.pos ?? 1) - 1] = relic;
  }
  const eq = av.equip;
  const b = {
    charId, level: av.level ?? 1, promotion: promotionFor(av.level ?? 1), eidolon, traces,
    enhanced: Object.keys(traces).some(id => id.length === 8),
    lightCone: eq ? { id: String(eq.id), level: eq.level ?? 1, promotion: promotionFor(eq.level ?? 1), rank: eq.rank ?? 1 } : null,
    relics,
  };
  // HoYoLAB doesn't give the ascension. At a level cap (20, 30…) it can be either: pick the one
  // whose base HP/ATK matches the base stats HoYoLAB shows.
  const want = {};
  for (const p of av.properties || []) {
    const f = HOYO_FINAL[p.property_type];
    if (f === 'hp' || f === 'atk') want[f] = parseShown(p.base);
  }
  if (want.hp) {
    const opts = lvl => [promotionFor(lvl), ...(promotionFor(lvl + 1) > promotionFor(lvl) ? [promotionFor(lvl + 1)] : [])];
    let best = Infinity;
    for (const cp of opts(b.level)) for (const lp of b.lightCone ? opts(b.lightCone.level) : [0]) {
      const t = { ...b, promotion: cp, lightCone: b.lightCone && { ...b.lightCone, promotion: lp } };
      const s = computeStats(db, t);
      const d = Math.abs(Math.floor(s.base.hp) - want.hp) + Math.abs(Math.floor(s.base.atk) - (want.atk ?? 0));
      if (d < best) { best = d; b.promotion = cp; if (b.lightCone) b.lightCone.promotion = lp; }
    }
  }
  // The game's own final stats: exact, so the card shows them until the build is edited.
  b.official = {};
  b.officialSplit = {};   // the game's "base + bonus" for HP/ATK/DEF/SPD
  for (const p of av.properties || []) {
    const f = HOYO_FINAL[p.property_type];
    if (!f) continue;
    const pct = String(p.final).includes('%');
    b.official[f] = parseShown(p.final) / (pct ? 100 : 1);
    if (!pct && p.base !== undefined) b.officialSplit[f] = [parseShown(p.base), parseShown(p.add)];
  }
  return b;
}

// A new build with every trace unlocked and skills at max, for manual entry.
export function blankBuild(db, charId) {
  const ch = db.characters[charId];
  const b = { charId, level: 80, promotion: 6, eidolon: 0, enhanced: false, traces: {}, lightCone: null, relics: Array(6).fill(null) };
  for (const id of treeIds(db, b)) b.traces[id] = db.character_skill_trees[id]?.max_level ?? 1;
  return b;
}

export function computeStats(db, b) {
  const ch = db.characters[b.charId];
  if (!ch) throw new Error(`Unknown character ${b.charId}`);
  const flat = {}, pct = {};
  const sources = [];   // [type, value] list, kept for the breakdown
  const base = { hp: 0, atk: 0, def: 0, spd: 0 };
  const add = (type, value) => {
    const p = db.properties[type];
    if (!p || !p.field || !value) return;
    // "BaseSpeed" etc. raise the base value, so % bonuses multiply them too
    const bag = type.startsWith('Base') && p.field in base ? base : p.ratio ? pct : flat;
    bag[p.field] = (bag[p.field] || 0) + value;
    sources.push([type, value]);
  };

  // Base stats: character + light cone
  const cp = db.character_promotions[b.charId]?.values[b.promotion];
  if (cp) {
    for (const k of ['hp', 'atk', 'def']) base[k] += lvlValue(cp[k], b.level);
    base.spd += cp.spd.base;
    flat.crit_rate = cp.crit_rate.base;
    flat.crit_dmg = cp.crit_dmg.base;
  }
  flat.sp_rate = 1;
  const lc = b.lightCone && db.light_cones[b.lightCone.id];
  if (lc) {
    const lp = db.light_cone_promotions[lc.id]?.values[b.lightCone.promotion];
    if (lp) for (const k of ['hp', 'atk', 'def']) base[k] += lvlValue(lp[k], b.lightCone.level);
  }
  // The base shown on the card (character + light cone levels), before "Base SPD" type bonuses.
  const shownBase = { ...base };
  if (lc) {
    // The passive only applies when the light cone matches the character's path.
    if (lc.path === ch.path) {
      for (const p of db.light_cone_ranks[lc.id]?.properties[b.lightCone.rank - 1] || []) add(p.type, p.value);
    }
  }

  // Traces
  for (const [id, level] of Object.entries(b.traces || {})) {
    const t = db.character_skill_trees[id];
    if (!t || !level) continue;
    for (const p of t.levels[level - 1]?.properties || []) add(p.type, p.value);
  }

  // Relics and set bonuses
  const setCount = {};
  for (const r of b.relics) {
    if (!r) continue;
    const m = mainAffixValue(db, r);
    if (m) add(m.type, m.value);
    for (const s of r.subs) {
      const a = subAffixInfo(db, r, s);
      if (a) add(a.property, s.value);
    }
    const set = db.relics[r.id]?.set_id;
    if (set) setCount[set] = (setCount[set] || 0) + 1;
  }
  const sets = [];
  for (const [id, n] of Object.entries(setCount)) {
    const s = db.relic_sets[id];
    if (!s || n < 2) continue;
    const pieces = n >= 4 && s.desc.length > 1 ? 4 : 2;
    sets.push({ id, name: s.name, icon: s.icon, pieces });
    s.properties[0]?.forEach(p => add(p.type, p.value));
    if (pieces === 4) s.properties[1]?.forEach(p => add(p.type, p.value));
  }

  // Final values
  const final = {};
  for (const k of SCALED) final[k] = base[k] * (1 + (pct[k] || 0)) + (flat[k] || 0);
  for (const [k, v] of Object.entries(flat)) if (!SCALED.includes(k)) final[k] = v;
  // Imported from HoYoLAB and not edited since: use the game's exact numbers.
  const official = !!b.official;
  if (official) for (const [k, v] of Object.entries(b.official)) final[k] = v;

  const elemField = `${ch.element.toLowerCase()}_dmg`;
  const rows = [];
  const pushRow = (field, type) => {
    const p = db.properties[type];
    rows.push({
      field, name: p?.name ?? field, icon: p?.icon, percent: !SCALED.includes(field),
      value: final[field] || 0,
      base: SCALED.includes(field) ? shownBase[field] : null,
      bonus: SCALED.includes(field) ? final[field] - shownBase[field] : null,
    });
  };
  // Core rows always show; the others only when the build has some (as Enka does).
  // Other elements' DMG bonuses don't apply to this character, so they are not shown.
  const optional = [
    ['break_dmg', ROW_TYPES.break_dmg], ['heal_rate', ROW_TYPES.heal_rate],
    ['effect_hit', ROW_TYPES.effect_hit], ['effect_res', ROW_TYPES.effect_res],
    [elemField, `${ch.element}AddedRatio`], ['all_dmg', 'AllDamageTypeAddedRatio'],
    ['elation_dmg', 'ElationDamageAddedRatioBase'],
  ];
  for (const f of ALWAYS) if (!optional.some(o => o[0] === f)) pushRow(f, ROW_TYPES[f]);
  for (const [f, type] of optional) if (final[f] > 1e-9) pushRow(f, type);
  const order = ['hp', 'atk', 'def', 'spd', 'crit_rate', 'crit_dmg', 'break_dmg', 'heal_rate', 'sp_rate', 'effect_hit', 'effect_res'];
  const rank = f => (order.includes(f) ? order.indexOf(f) : order.length);
  rows.sort((a, c) => rank(a.field) - rank(c.field));
  // the character's own CRIT (5% / 50% for everyone), for the "+bonus" line of the showcase card
  const critBase = { crit_rate: cp?.crit_rate.base ?? 0.05, crit_dmg: cp?.crit_dmg.base ?? 0.5 };
  return { base, final, rows, sets, sources, official, critBase };
}

// Number formatting, truncated like the game does.
export function fmtStat(value, percent, decimals = 1) {
  if (percent) {
    const f = 10 ** decimals;
    return (Math.floor(value * 100 * f + 1e-6) / f).toFixed(decimals) + '%';
  }
  return String(Math.floor(value + 1e-6));
}
export function fmtProp(db, type, value) {
  const p = db.properties[type];
  if (type === 'SpeedDelta') return (Math.floor(value * 10 + 1e-6) / 10).toString().replace(/\.0$/, '');
  return fmtStat(value, p?.percent ?? false);
}

// Skill levels including the bonus levels given by eidolons.
export function skillLevels(db, b) {
  const ch = db.characters[b.charId];
  const bonus = {};
  for (const rid of ch.ranks.slice(0, b.eidolon)) {
    for (const s of db.character_ranks[rid]?.level_up_skills || []) bonus[s.id] = (bonus[s.id] || 0) + s.num;
  }
  return treeIds(db, b)
    .map(id => db.character_skill_trees[id])
    .filter(t => t && t.max_level > 1 && t.level_up_skills.length && (b.traces?.[t.id] || 0) > 0)
    .map(t => {
      const lvl = b.traces?.[t.id] || 0;
      const extra = Math.max(0, ...t.level_up_skills.map(s => bonus[s.id] || 0));
      return { id: t.id, icon: t.icon, level: lvl, extra, anchor: t.anchor };
    })
    .sort((a, b2) => a.anchor.localeCompare(b2.anchor));
}

// Major traces (the three named passives) and minor stat nodes, in tree order.
export function traceNodes(db, b) {
  return treeIds(db, b).map(id => db.character_skill_trees[id]).filter(t => t && t.max_level === 1);
}
