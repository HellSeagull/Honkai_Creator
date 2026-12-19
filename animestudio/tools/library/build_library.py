"""Build a sorted, named picture library (copies) from CLI-extracted HI3 / SR pictures.

  python -I animestudio/tools/library/build_library.py [--bh3-names bh3_names.json] [--sr-names sr_names.txt]
      [--sr-items sr_items.json] <extraction root> <library dir>

<extraction root> holds bh3_target/assets/asbres/spriteoutput and sr_target/assets/asbres/spriteoutput.
Missing game folders are skipped (the library then holds only the games found). Without --bh3-names, HI3
pictures go to _unsorted. animestudio.cli.export_for_library() produces that layout.
See animestudio/tools/README.md.
"""
import argparse, sys, os, re, json, shutil, time, collections
from pathlib import Path

BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

def san(s):
    s = BAD.sub(lambda m: ' - ' if m.group(0) in ':/\\' else ' ', str(s)).replace('\ufffd', ' - ')
    s = re.sub(r'\s+', ' ', s).strip(' .')
    s = re.sub(r'\s*-\s*-\s*', ' - ', s)
    return s or '_'

def main(out, lib, bh3_names, sr_names, sr_items=None):
    t0 = time.time()
    out, lib = Path(out).resolve(), Path(lib).resolve()
    pics = json.load(open(bh3_names, encoding='utf8'))['pictures'] if bh3_names else {}
    if lib.exists(): shutil.rmtree(lib)
    lib.mkdir(parents=True)

    plan = {}  # lower dest rel -> (dest rel, src, meta)
    collisions = []
    def add(dest, src, meta):
        dest = Path(dest); key = str(dest).lower()
        if key in plan:
            n = 2
            while True:
                d2 = dest.with_name(f'{dest.stem} ({n}){dest.suffix}')
                if str(d2).lower() not in plan: break
                n += 1
            collisions.append((str(dest), str(d2), str(src)))
            dest, key = d2, str(d2).lower()
        plan[key] = (dest, src, meta)

    # ---------- BH3 ----------
    sp = out / 'bh3_target/assets/asbres/spriteoutput'
    B = Path('bh3')
    def files(d): return sorted(p for p in d.rglob('*.png'))
    chars = set()
    for p in files(sp / 'avatarcardfigures'):
        m = pics.get(p.stem, {})
        if m.get('type') == 'battlesuit' and m.get('character') and m.get('name'):
            suit = m.get('battlesuit') or m['name']
            nm = san(suit + (f" - {m['outfit']}" if m.get('outfit') else ''))
            ch = san(m['character']); chars.add(ch)
            add(B / 'battlesuits' / ch / f'{nm} ({p.stem}).png', p, m)
        else:
            add(B / 'battlesuits' / '_unsorted' / p.name, p, m or None)
    # stigmata
    def code_key(c):
        g, l = re.match(r'S(\d+)([A-Za-z]+)$', c).groups()
        return (int(g), len(l), l.upper())
    sfiles = files(sp / 'stigmataicons')
    parsed = {}
    for p in sfiles:
        m = re.match(r'(S\d+[A-Za-z]+)_(\d+)$', p.stem)
        if m: parsed[p] = (m.group(1), m.group(2))
    codes = sorted({c for c, _ in parsed.values()}, key=code_key, reverse=True)
    rank = {c: f'{i+1:04d}' for i, c in enumerate(codes)}
    setcnt = collections.defaultdict(collections.Counter)
    for p, (c, n) in parsed.items():
        m = pics.get(p.stem, {})
        if m.get('set'): setcnt[c][m['set']] += 1
    pm = {'1': 'T', '2': 'M', '3': 'B'}
    for p in sfiles:
        m = pics.get(p.stem)
        if p not in parsed or not m or m.get('type') != 'stigmata' or not m.get('name'):
            add(B / 'stigmata' / '_unsorted' / p.name, p, m); continue
        c, n = parsed[p]
        st = m.get('set') or (setcnt[c].most_common(1)[0][0] if setcnt[c] else None)
        folder = f'{rank[c]} {c}' + (f' - {san(st)}' if st else '')
        pc = m.get('piece') or pm.get(n, 'X')
        add(B / 'stigmata' / folder / f'{pc} ({p.stem}).png', p, m)
    # weapons
    for p in files(sp / 'weaponicons'):
        m = pics.get(p.stem)
        if not m or m.get('type') != 'weapon' or not m.get('name'):
            add(B / 'weapons' / '_unsorted' / p.name, p, m); continue
        grp = 'PRI' if (m.get('pri') is True or p.stem.endswith('_6')) else 'other'
        add(B / 'weapons' / grp / f"{san(m['name'])} ({p.stem}).png", p, m)
    for p in files(sp / 'astracardfigures'): add(B / 'astra' / p.name, p, pics.get(p.stem))
    for p in files(sp / 'openworld/questbossicon'):
        add(B / 'quest_boss_icons' / p.relative_to(sp / 'openworld/questbossicon'), p, None)

    # ---------- SR ----------
    sr = out / 'sr_target/assets/asbres/spriteoutput'
    S = Path('sr')
    rows = [l.rstrip('\r\n').split('\t') for l in open(sr_names, encoding='utf8') if l.strip()] if sr_names else []
    def clean(n): return re.sub(r'\s+', ' ', re.sub(r'</?[a-zA-Z]+>', '', n)).strip()
    srname = {}
    for r in rows:      # main avatar table: masks 0x3f / 0x37
        if len(r) >= 3 and r[2] in ('mask=0x3f', 'mask=0x37') and r[1] not in ('?', ''):
            srname.setdefault(r[0], clean(r[1]))
    fallback = []
    for r in rows:      # fallback: mask 0xb table (same names), only if absent from main and not noise
        if len(r) >= 3 and r[2] == 'mask=0xb' and r[0] not in srname and r[1] not in ('?', '') and '{' not in r[1]:
            srname[r[0]] = clean(r[1]); fallback.append(r[0])
    named_sr = set()
    for p in files(sr / 'avatardrawcard'):
        rel = p.relative_to(sr / 'avatardrawcard')
        isskin = rel.parts[0] == 'avatarskin'
        stem = p.stem
        if isskin:
            cid = stem[1:5] if re.fullmatch(r'1\d{4}\d\d', stem) else stem
            fn = f'{stem} skin.png'
        else:
            cid = re.match(r'\d+', stem).group(0); fn = p.name
        nm = srname.get(cid)
        if nm: named_sr.add(cid)
        add(S / 'characters' / san(nm or cid) / fn, p, {'id': cid, 'name': nm, 'skin': isskin})
    items = json.load(open(sr_items, encoding='utf8')) if sr_items else {}
    lcn, setn = items.get('light_cones', {}), items.get('relic_sets', {})
    piecen, medaln = items.get('relic_pieces', {}), items.get('medals', {})
    named_items = collections.Counter()
    for p in files(sr / 'lightconemaxfigures'):
        nm = lcn.get(p.stem)
        if nm:
            named_items['light cones'] += 1
            add(S / 'light_cones' / f'{san(nm)} ({p.stem}).png', p, {'id': p.stem, 'name': nm})
        else: add(S / 'light_cones' / p.name, p, None)
    for p in files(sr / 'challengepeak'):
        rel = p.relative_to(sr / 'challengepeak/medallionicon')
        g = re.search(r'(\d+)$', rel.parts[0]) if len(rel.parts) > 1 else None
        nm = medaln.get(g.group(1)) if g else None
        if nm:
            named_items['medals'] += 1
            add(S / 'medals' / f'{san(nm)} ({g.group(1)})' / p.name, p,
                {'id': g.group(1), 'name': p.stem, 'set': nm})
        else: add(S / 'medals' / rel, p, None)
    for p in files(sr / 'pictalkcg'): add(S / 'story_cgs' / p.relative_to(sr / 'pictalkcg'), p, None)
    for p in files(sr / 'relicfigures'):
        m = re.fullmatch(r'IconRelic_(.+?)_(\d+)', p.stem)
        if not m:
            add(S / 'relics' / '_other' / p.name, p, None); continue
        sid, n = m.groups()
        st, pc = setn.get(sid), piecen.get(f'{sid}_{n}') or {}
        meta = {'set_id': sid, 'piece': n}
        if st:
            meta['set'] = st
        if pc.get('slot'):
            meta['slot'] = pc['slot']
        if pc.get('name'):
            meta['name'] = pc['name']
        if st and pc.get('name'): named_items['relics'] += 1
        folder = f'{san(st)} ({sid})' if st else sid
        fn = f"{san(pc['name'])} ({sid}_{n}).png" if pc.get('name') else f'{n}.png'
        add(S / 'relics' / folder / fn, p, meta)

    # ---------- write ----------
    index = []
    for dest, src, meta in plan.values():
        d = lib / dest; d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, d)
        index.append({'library': dest.as_posix(), 'source': src.relative_to(out).as_posix(), 'meta': meta})
    json.dump(index, open(lib / 'index.json', 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    open(lib / 'README.txt', 'w', encoding='utf8').write(
"""Picture library built by build_library.py (copies; sources untouched). Rerun to rebuild.
bh3\\battlesuits\\<Character>\\<Battlesuit> - <Outfit> (<id>).png   (_unsorted = no name/character)
bh3\\stigmata\\<rank> <code> - <Set>\\<T|M|B> (<code>_<n>).png   rank 0001 = newest set
bh3\\weapons\\PRI|other\\<Name> (<icon>).png ; bh3\\astra ; bh3\\quest_boss_icons
sr\\characters\\<Name>\\<id>.png (+ '<skinid> skin.png') ; sr\\light_cones\\<Name> (<id>).png ;
sr\\medals\\<Group> (<nnnn>)\\<tier>.png ; sr\\story_cgs ; sr\\relics\\<Set> (<set id>)\\<Piece> (<set id>_<n>).png
(without the SR names files: ids and folder names instead of names)
index.json maps each library file to its source path (relative to the extraction root) and metadata.
""")
    dt = time.time() - t0
    # ---------- report ----------
    cnt = collections.Counter(); uns = collections.Counter()
    for dest, _, _ in plan.values():
        cnt['/'.join(dest.parts[:2])] += 1; cnt[dest.parts[0]] += 1
        if '_unsorted' in dest.parts: uns['/'.join(dest.parts[:3])] += 1
    print('counts', json.dumps(dict(sorted(cnt.items())), indent=1))
    print('bh3 total', cnt['bh3'], '(2486 with a full extraction); sr total', cnt['sr'], '(1226 with a full extraction)')
    print('unsorted', dict(uns))
    print('HI3 characters', len(chars), '; SR named characters (with art)', len(named_sr), '; name table size', len(srname))
    print('sr fallback-named ids', fallback)
    print('SR named items', dict(named_items))
    print('collisions', collisions)
    cat = collections.defaultdict(list)
    for dest, _, _ in plan.values(): cat['/'.join(dest.parts[:2])].append(dest.as_posix())
    for k, v in sorted(cat.items()):
        step = max(1, len(v) // 5); print(k, v[::step][:5])
    print(f'time {dt:.2f}s')
if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--bh3-names', help='bh3_names.json from bh3_names.py (optional: without it HI3 pictures go to _unsorted)')
    ap.add_argument('--sr-names', help='optional SR names file (sr_roundicon_names.py output); without it SR characters are named by id')
    ap.add_argument('--sr-items', help='optional SR light cone / relic / medal names (sr_item_names.py output); '
                    'without it those are sorted by id')
    ap.add_argument('out', help='extraction root (contains bh3_target, sr_target)')
    ap.add_argument('lib', help='library directory (deleted and rebuilt)')
    a = ap.parse_args()
    main(a.out, a.lib, a.bh3_names, a.sr_names, a.sr_items)
