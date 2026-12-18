"""HI3 picture names from the game's encrypted data cache, in one pass, in memory.

  python -I bh3_names.py <cache dir> <png root or -> <out dir>

<cache dir>: ...\\LocalLow\\miHoYo\\Honkai Impact 3rd\\Data\\data (read only).
<png root>: folder holding stigmataicons / weaponicons / avatarcardfigures (searched recursively), or '-'.
Writes <out dir>/bh3_names.json. Fails loudly (exit 2) when a self-check fails.

Scheme (found by analysis, see FINDINGS.md):
- each <crc>_<sha1>.unity3d cache file is XORed with a per-file 512-byte key repeating from offset 0;
  the key is rebuilt per column from byte statistics (plaintext is mostly 0x00 / ASCII).
- tables are found by content, never by file name; text ids are signed i32 stored as [0x01][i32].
"""
import os, re, sys, json, time, math, struct, collections

# ---------- decryption ----------
def _model():
    p = [1.0] * 256
    p[0] += 400
    for c in range(0x20, 0x7f): p[c] += 30
    p[0x20] += 120
    for c in b'etaoinsrhl': p[c] += 40
    for c in range(1, 16): p[c] += 40
    p[0xff] += 40; p[0x80] += 20
    t = sum(p); return [math.log(x / t) for x in p]
LP = _model()

def recover_key(sample):
    key = bytearray(512)
    for j in range(512):
        cnt = collections.Counter(sample[j::512])
        if not cnt: continue
        cand = {c ^ t for c, _ in cnt.most_common(8) for t in (0, 0x20, 1, 0xff, 0x65)}
        key[j] = max(cand, key=lambda k: sum(v * LP[c ^ k] for c, v in cnt.items()))
    return bytes(key)

def decrypt(b, key):
    k = (key * (len(b) // 512 + 1))[:len(b)]
    return (int.from_bytes(b, 'little') ^ int.from_bytes(k, 'little')).to_bytes(len(b), 'little')

def load(path, sample_size=2 << 20):
    b = open(path, 'rb').read()
    if len(b) <= sample_size: return decrypt(b, recover_key(b))
    # 512-aligned chunks spread over the whole file (a prefix alone can be an index with odd statistics)
    ch = 64 << 10; n = sample_size // ch; step = (len(b) - ch) // (n - 1) // 512 * 512
    sample = b''.join(b[i * step:i * step + ch] for i in range(n))
    return decrypt(b, recover_key(sample))

class CheckFailed(Exception): pass
def check(cond, msg):
    if not cond: raise CheckFailed(msg)

# ---------- text map ----------
def textmap_index(d, scan=4096, min_run=2000):
    """(start, n) of the sorted [0x01][i32 id] entry array, or None"""
    for p in range(0, min(scan, len(d) - 5 * min_run)):
        if d[p] != 1: continue
        if all(d[p + 5 * k] == 1 for k in range(1, 64)):
            n = 0
            while p + 5 * n < len(d) and d[p + 5 * n] == 1: n += 1
            if n >= min_run: return p, n
    return None

class TextMap:
    def __init__(self, d, idx):
        p, n = idx
        ids = struct.unpack_from('<' + 'xi' * n, d, p)            # [01][i32] entries
        offs = struct.unpack_from('<%dI' % n, d, p + 5 * n)
        rec0 = p + 9 * n                                           # strings follow the offsets
        base = rec0 - min(offs)                                    # record i sits at offs[i] + base
        delta = struct.unpack_from('<I', d, rec0)[0] - min(offs)   # each record starts with u32 off+delta
        self.m = {}; bad = 0
        for i, o in zip(ids, offs):
            q = o + base
            v, L = struct.unpack_from('<IH', d, q)
            if v != o + delta: bad += 1; continue
            self.m[i] = d[q + 6:q + 6 + L].decode('utf-8', 'replace')
        check(n > 100000 and bad <= n // 1000, f'text map: {bad} of {n} records failed the self-check')
        check(all(ids[k] < ids[k + 1] for k in range(0, n - 1, 97)), 'text map: ids not sorted')
    def text(self, tid):
        return self.m.get(tid - (1 << 32) if tid >= 1 << 31 else tid)

# ---------- row helpers ----------
def ref(d, k, T):
    """text at a [0x01][u32] slot, or None"""
    if 0 <= k < len(d) - 5 and d[k] == 1: return T.text(struct.unpack_from('<I', d, k + 1)[0])
    return None

def pair(d, k, T):
    """[01][name][01][desc] at k with both resolving to non-empty text"""
    if d[k] == 1 and k + 10 <= len(d) and d[k + 5] == 1:
        a, b = ref(d, k, T), ref(d, k + 5, T)
        if a and b: return a, b
    return None

def strings(d, marker):
    """(start, end, text) of u16-length-prefixed strings containing marker"""
    for m in re.finditer(re.escape(marker), d):              # paths start with the marker
        st = m.start()
        if st < 2: continue
        L = struct.unpack_from('<H', d, st - 2)[0]
        if len(marker) <= L < 300:
            yield st, st + L, d[st:st + L].decode('utf-8', 'replace')

def icon_rows(d, kind, T):
    """icon name -> name for '<kind>Icons/<icon>' paths preceded by [01][name][01][desc];
    plus model paths 'Entities/<kind>/../<icon>' followed by the same pair (weapons)."""
    out, seen = {}, set()
    for st, en, s in strings(d, b'SpriteOutput/' + kind.encode() + b'Icons/'):
        if not s.startswith('SpriteOutput/'): continue
        seen.add(s.rsplit('/', 1)[1])
        pr = pair(d, st - 12, T)
        if pr: out.setdefault(s.rsplit('/', 1)[1], pr[0])
    models = {}
    for st, en, s in strings(d, b'Entities/' + kind.encode() + b'/'):
        pr = pair(d, en, T)
        if pr: models.setdefault(s.rsplit('/', 1)[1], pr[0])
    return out, len(seen), models

SUFFIX = re.compile(r'[ /](Character Card|Rank-[Uu]p Stamp|Card/Stamp|Card/Soul).*$')

def figure_paths(d):
    for st, en, s in strings(d, b'SpriteOutput/AvatarCardFigures/'):
        if s.startswith('SpriteOutput/'): yield st, en, s.rsplit('/', 1)[1]

def card_rows(d, T):
    out = {}
    for st, en, icon in figure_paths(d):
        for k in range(st - 12, max(0, st - 320), -1):
            pr = pair(d, k, T)
            if pr: out.setdefault(icon, SUFFIX.sub('', pr[0])); break
    return out

COLOR = re.compile(r'<color=[^>]*>(.*?)</color>')
def costume_rows(d, T):
    """costume rows: the figure path is followed by [01][outfit][01][desc '<color=..>Battlesuit</color>..']"""
    out = {}
    for st, en, icon in figure_paths(d):
        for k in range(en, min(len(d) - 10, en + 420)):
            pr = pair(d, k, T)
            if pr:
                m = COLOR.match(pr[1])
                if m: out.setdefault(icon, (pr[0], m.group(1)))
                break
    return out

def avatar_rows(d, T):
    """battlesuit table rows: [01 name][01 name][01 jp][01 '<color=white>Features..'] ... then 4 slots
    [01 first][01 last][01][01]; character = non-empty parts of first/last."""
    rows = {}
    for k in range(len(d) - 20):
        if d[k] != 1 or d[k + 5] != 1 or d[k + 15] != 1: continue
        a = ref(d, k, T)
        if not a or ref(d, k + 5, T) != a: continue
        f = ref(d, k + 15, T) or ''
        if not f.startswith('<color'): continue
        ch = None
        for j in range(k + 20, min(len(d) - 20, k + 260)):
            if d[j] == d[j + 5] == d[j + 10] == d[j + 15] == 1:
                parts = [ref(d, j, T), ref(d, j + 5, T)]
                if any(x is not None for x in parts):
                    ch = ' '.join(x for x in parts if x) or None
                    break
        m = re.search(rb'([A-Za-z]+)_C\d+_[A-Z]{2}', d[k:k + 600])
        rows.setdefault(a.lower(), (a, ch, m.group(1).decode() if m else None))
    return rows

# ---------- main ----------
def pick(cands, score, what, minimum):
    best = max(cands, key=lambda c: c[1], default=None) if cands else None
    check(best is not None and best[1] >= minimum, f'{what}: no table found (best score {best[1] if best else 0}, need {minimum})')
    return best[0]

def main(cache, pngroot, out):
    t0 = time.time()
    files = sorted(f for f in os.listdir(cache) if f[0].isdigit() and f.endswith('.unity3d'))
    check(len(files) > 100, f'only {len(files)} cache files in {cache}')
    markers = [b'SpriteOutput/WeaponIcons/', b'SpriteOutput/StigmataIcons/', b'SpriteOutput/AvatarCardFigures/', b'VO_M_']
    texts, kept = [], {}
    for f in files:
        path = os.path.join(cache, f)
        size = os.path.getsize(path)
        if size < 1024: continue
        d = load(path)
        if size > (8 << 20):
            idx = textmap_index(d)
            if idx: texts.append((f, d, idx))
            continue
        if any(m in d for m in markers): kept[f] = d
    t_dec = time.time() - t0
    check(texts, 'no text map found')
    # English text map: most ' the ' in its string area
    f_txt, d_txt, idx = max(texts, key=lambda t: t[1].count(b' the '))
    T = TextMap(d_txt, idx); del texts, d_txt
    chosen = {'text_map': f_txt.split('_')[0]}

    # weapons / stigmata
    res = {}
    for kind in ('Weapon', 'Stigmata'):
        scored = []
        for f, d in kept.items():
            if ('SpriteOutput/' + kind + 'Icons/').encode() not in d: continue
            names, total, models = icon_rows(d, kind, T)
            scored.append(((f, names, total, models), len(names)))
        f, names, total, models = pick(scored, None, kind + ' table', 100)
        check(len(names) >= 0.9 * total, f'{kind}: only {len(names)}/{total} distinct icons resolved (<90%)')
        chosen[kind.lower()] = f.split('_')[0]
        res[kind] = (names, models, total)

    # battlesuits: avatar table -> names + characters; card + costume tables
    av = pick([((f, r), len(r)) for f, d in kept.items() if b'VO_M_' in d for r in [avatar_rows(d, T)]],
              None, 'battlesuit table', 30)
    f_av, AV = av; chosen['battlesuit'] = f_av.split('_')[0]
    with_char = sum(1 for _, c, _ in AV.values() if c)
    check(with_char >= 0.8 * len(AV), f'battlesuit table: only {with_char}/{len(AV)} rows have a character')
    figs = {f: d for f, d in kept.items() if b'AvatarCardFigures/' in d}
    card = pick([((f, r), sum(v.lower() in AV for v in r.values())) for f, d in figs.items() for r in [card_rows(d, T)]],
                None, 'card table', 20)
    cost = pick([((f, r), sum(v[1].lower() in AV for v in r.values())) for f, d in figs.items() for r in [costume_rows(d, T)]],
                None, 'costume table', 50)
    chosen['card'], chosen['costume'] = card[0].split('_')[0], cost[0].split('_')[0]
    CARD, COST = card[1], cost[1]
    ok = sum(v[1].lower() in AV for v in COST.values())
    check(ok >= 0.8 * len(COST), f'costume table: only {ok}/{len(COST)} battlesuits match the battlesuit table')

    suit = {}
    for icon, n in CARD.items(): suit.setdefault(icon.split('_')[0], n)
    for icon, (o, s) in COST.items(): suit.setdefault(icon.split('_')[0], s)
    def char_of(sname):
        r = AV.get((sname or '').lower()); return r[1] if r else None
    fam = collections.defaultdict(collections.Counter)            # 6CCSS -> character by family 6CC
    for b, s in suit.items():
        c = char_of(s)
        if c and len(b) == 5: fam[b[:3]][c] += 1
    def char_for(base, sname):
        return char_of(sname) or (fam[base[:3]].most_common(1)[0][0] if len(base) == 5 and fam[base[:3]] else None)

    pics = {}
    W_names, W_models, _ = res['Weapon']
    for src, how in ((W_models, 'model'), (W_names, 'icon')):
        for icon, n in src.items():
            m = re.search(r'_([^_]+)$', icon)
            pics[icon.lower()] = {'picture': icon, 'type': 'weapon', 'name': n,
                                  'variant': m.group(1) if m else None, 'pri': bool(m and m.group(1) == '6')}
    S_names, _, _ = res['Stigmata']
    for icon, n in S_names.items():
        m = re.match(r'^(.*?) \(([TMB])\)$', n)
        sfx = re.search(r'_([123])$', icon)
        piece = m.group(2) if m else ({'1': 'T', '2': 'M', '3': 'B'}[sfx.group(1)] if sfx else None)
        pics[icon.lower()] = {'picture': icon, 'type': 'stigmata', 'name': n,
                              'set': m.group(1) if m else n, 'piece': piece}
    def fig_entry(icon):
        base = icon.split('_')[0]
        c = COST.get(icon) or COST.get(icon + '_truecolor')
        s = (c[1] if c else None) or suit.get(base)
        if not s: return None
        o = c[0] if c else None
        return {'picture': icon, 'type': 'battlesuit', 'name': f'{s} - {o}' if o else s,
                'battlesuit': s, 'character': char_for(base, s), 'outfit': o}
    for icon in set(CARD) | set(COST) | set(suit):
        e = fig_entry(icon)
        if e: pics.setdefault(icon.lower(), e)

    # coverage against the extracted pictures
    cov = {}
    if pngroot != '-':
        dirs = {'stigmataicons': 'stigmata', 'weaponicons': 'weapon', 'avatarcardfigures': 'battlesuit'}
        for root, _, fs in os.walk(pngroot):
            kind = dirs.get(os.path.basename(root).lower())
            if not kind: continue
            c = cov.setdefault(kind, [0, 0, []])
            for fn in fs:
                if not fn.lower().endswith('.png'): continue
                p = fn[:-4]; c[0] += 1
                e = pics.get(p.lower())
                if not e and kind == 'battlesuit':
                    e = fig_entry(p)
                    if e: pics[p.lower()] = e
                if e and e['type'] == kind:
                    c[1] += 1; e['picture'] = p
                else: c[2].append(p)
        for kind, c in cov.items():
            if kind != 'battlesuit':
                check(c[1] >= 0.9 * c[0], f'{kind}: only {c[1]}/{c[0]} pictures named (<90%)')
        cf = cov.get('battlesuit')
        if cf and cf[0]:
            withc = sum(1 for e in pics.values() if e['type'] == 'battlesuit' and e.get('character'))
            print(f'battlesuit entries with a character: {withc}')

    os.makedirs(out, exist_ok=True)
    result = {'meta': {'tables': chosen, 'text_strings': len(T.m), 'seconds': round(time.time() - t0, 1),
                       'decrypt_seconds': round(t_dec, 1),
                       'coverage': {k: {'pictures': c[0], 'named': c[1], 'unnamed': sorted(c[2])} for k, c in cov.items()}},
              'pictures': {e['picture']: {k: v for k, v in e.items() if k != 'picture'} for e in pics.values()}}
    json.dump(result, open(os.path.join(out, 'bh3_names.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
    print('tables', chosen)
    for k, c in cov.items(): print(f'{k}: {c[1]}/{c[0]} named ({c[1] / c[0]:.1%})')
    print(f'{len(pics)} names, {time.time() - t0:.0f} s (decrypt {t_dec:.0f} s)')

if __name__ == '__main__':
    if len(sys.argv) != 4: sys.exit(__doc__)
    try: main(*sys.argv[1:])
    except CheckFailed as e:
        print('SELF-CHECK FAILED:', e, file=sys.stderr); sys.exit(2)
