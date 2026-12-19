"""Star Rail light cone, relic and medal names, from the DesignData tables.

  python -I sr_item_names.py <textmap .json from sr_textmap.py> <DesignData dir> <out .json> [<png root>]

<DesignData dir> is StarRail_Data/Persistent/DesignData/Windows (read only). Its .bytes files are hash-named and
change with game versions, so every table is found by content (icon path strings), never by file name or offset:

- Light cones: each 'SpriteOutput/LightConeMaxFigures/<id>.png' path sits in a row of the equipment table that
  starts with the row mask and the id (varint); the name is the first text hash (zigzag varint) after the id.
- Relic pieces: rows holding 'SpriteOutput/RelicFigures/IconRelic_<set>_<n>.png' (relic item table, one row per
  rarity). The row id is the item id <rarity><set><n> (e.g. 61011); the piece name is the first text hash after it.
- Relic sets: rows of the set table hold the set id just before an 'ItemIcon/<x>.png' + 'ItemFigures/<x>.png'
  path pair, and the set name hash right after the pair. Checked against the text key 'RelicSetName_<set>'.
- Medals: rows holding 'ChallengePeak/MedallionIcon/ChallengePeakMedalIcon<nnnn>/Bronze.png' start with the
  group id <nnnn> and its name hash.

A "text hash" is a key of the text map; a varint counts as one only when it is in the map with a text (and is not
a small number). <png root> (optional): the extracted sr_target/assets/asbres/spriteoutput folder, to report how
many extracted pictures got a name. Output JSON:
  {"light_cones": {"20000": "Arrows", ...}, "relic_sets": {"101": "Passerby of Wandering Cloud", ...},
   "relic_pieces": {"101_1": {"name": "...", "slot": "Head"}, ...}, "medals": {"0001": "...", ...},
   "checks": {...}}
Exits with code 2 and 'SELF-CHECK FAILED' when under 90% of the light cones, relic pieces or relic sets found
in the tables (or extracted, with <png root>) are named.
"""
import collections
import json
import os
import re
import sys

SLOTS = {1: "Head", 2: "Hands", 3: "Body", 4: "Feet", 5: "Planar Sphere", 6: "Link Rope"}
MIN_SHARE = 0.9

LC_PATH = re.compile(rb'SpriteOutput/LightConeMaxFigures/(\d+)\.png')
RELIC_PATH = re.compile(rb'SpriteOutput/RelicFigures/IconRelic_(\d+)_(\d)\.png')
SET_PAIR = re.compile(rb'SpriteOutput/ItemIcon/(\d+)\.png[\x00-\xff]SpriteOutput/ItemFigures/\1\.png')
MEDAL_PATH = re.compile(rb'SpriteOutput/ChallengePeak/MedallionIcon/ChallengePeakMedalIcon(\d+)/Bronze\.png')


def enc(n):
    """Varint bytes of a non-negative int."""
    out = bytearray()
    while True:
        c = n & 0x7F
        n >>= 7
        out.append(c | 0x80 if n else c)
        if not n:
            return bytes(out)


def varint(b, p):
    r = s = 0
    while True:
        c = b[p]
        p += 1
        r |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            return r, p


def unzz(n):
    return (n >> 1) ^ -(n & 1)


def i32(x):
    x &= 0xFFFFFFFF
    return x - (1 << 32) if x >= 1 << 31 else x


def text_key_hash(s):
    """The game's text hash of a text key string (e.g. 'RelicSetName_101'): used as a cross-check only."""
    h1 = h2 = 5381
    for i in range(0, len(s), 2):
        h1 = i32(((h1 << 5) + h1) ^ ord(s[i]))
        if i == len(s) - 1:
            break
        h2 = i32(((h2 << 5) + h2) ^ ord(s[i + 1]))
    return i32(h1 + h2 * 1566083941)


class Names:
    def __init__(self, tm):
        self.tm = tm

    def text(self, z):
        if abs(z) < 65536:
            return None
        t = self.tm.get(str(z))
        return clean(t) if t else None

    def after(self, b, p, fields):
        """The first text among the next `fields` varints from p."""
        for _ in range(fields):
            try:
                v, p = varint(b, p)
            except IndexError:
                return None
            t = self.text(unzz(v))
            if t:
                return t
        return None

    def row(self, b, row_id, end, window, fields):
        """Name of the row starting with (mask, row_id) closest before `end` (within window bytes)."""
        idb = enc(row_id)
        lo = max(1, end - window)
        i = b.rfind(idb, lo, end)
        while i >= lo:
            if b[i - 1] < 0x80:                       # a varint (the row mask) ends right before the id
                t = self.after(b, i + len(idb), fields)
                if t:
                    return t
            i = b.rfind(idb, lo, i)
        return None


def clean(s):
    return re.sub(r'\s+', ' ', re.sub(r'</?[a-zA-Z]+[^>]*>', '', s)).strip()


def scan(design, tm):
    nm = Names(tm)
    lc, pieces, sets, medals = {}, collections.defaultdict(collections.Counter), {}, {}
    lc_rows, piece_rows, set_ids, medal_rows = set(), set(), set(), set()
    set_rows = collections.defaultdict(list)          # set id -> [(gap, name)]
    files = sorted(os.path.join(design, f) for f in os.listdir(design)
                   if os.path.isfile(os.path.join(design, f)))
    blobs = []
    for f in files:
        with open(f, 'rb') as fh:
            b = fh.read()
        if b'SpriteOutput/' not in b:
            continue
        blobs.append(b)
        for m in LC_PATH.finditer(b):
            cid = int(m.group(1))
            lc_rows.add(cid)
            t = nm.row(b, cid, m.start(), 160, 4)
            if t and str(cid) not in lc:
                lc[str(cid)] = t
        for m in RELIC_PATH.finditer(b):
            s, n = int(m.group(1)), int(m.group(2))
            set_ids.add(s)
            piece_rows.add((s, n))
            best = None
            for r in range(1, 10):                    # item id <rarity><set><n>: the closest row start wins
                iid = r * 10 ** (len(str(s)) + 1) + s * 10 + n
                idb = enc(iid)
                i = b.rfind(idb, max(1, m.start() - 200), m.start())
                if i > 0 and b[i - 1] < 0x80 and (best is None or i > best[0]):
                    t = nm.after(b, i + len(idb), 10)
                    if t:
                        best = (i, t)
            if best:
                pieces[(s, n)][best[1]] += 1
        for m in MEDAL_PATH.finditer(b):
            g = m.group(1).decode()
            medal_rows.add(g)
            t = nm.row(b, int(g), m.start(), 600, 1)
            if t and g not in medals:
                medals[g] = t
    # relic sets: in the rows of an ItemIcon/ItemFigures pair, the set id comes just before the pair (closest wins)
    for b in blobs:
        for m in SET_PAIR.finditer(b):
            st = m.start() - 1                         # length byte of the ItemIcon path
            try:
                v, _ = varint(b, m.end())
            except IndexError:
                continue
            t = nm.text(unzz(v))
            if not t:
                continue
            best = None
            for s in set_ids:
                idb = enc(s)
                i = b.rfind(idb, st - 12, st)
                if i > 0 and b[i - 1] < 0x80 and (best is None or i > best[0]):
                    best = (i, s)
            if best:
                set_rows[best[1]].append((st - best[0], t))
    agree = 0
    for s in sorted(set_ids):
        key = nm.text(text_key_hash(f'RelicSetName_{s}'))
        found = [t for _, t in sorted(set_rows.get(s, []))]
        name = found[0] if found else key
        if name:
            sets[str(s)] = name
            agree += bool(key and name == key)
    lc_agree = sum(1 for k, v in lc.items() if nm.text(text_key_hash(f'EquipmentConfig_EquipmentName_{k}')) == v)
    out_pieces = {f'{s}_{n}': {'name': c.most_common(1)[0][0], 'slot': SLOTS.get(n, str(n))}
                  for (s, n), c in sorted(pieces.items())}
    checks = {'light_cone_rows': len(lc_rows), 'light_cones_named': len(lc),
              'light_cones_key_check': lc_agree,
              'relic_piece_rows': len(piece_rows), 'relic_pieces_named': len(out_pieces),
              'relic_sets': len(set_ids), 'relic_sets_named': len(sets), 'relic_sets_key_check': agree,
              'medal_rows': len(medal_rows), 'medals_named': len(medals)}
    return {'light_cones': lc, 'relic_sets': sets, 'relic_pieces': out_pieces, 'medals': medals, 'checks': checks}


def coverage(res, root):
    """Extracted pictures with a name: light cones, relic pieces (set + piece), medal folders."""
    def stems(sub):
        d = os.path.join(root, sub)
        return [os.path.splitext(f)[0] for _, _, fs in os.walk(d) for f in fs if f.lower().endswith('.png')]
    lcs = stems('lightconemaxfigures')
    rel = [re.fullmatch(r'IconRelic_(\d+)_(\d+)', s) for s in stems('relicfigures')]
    rel = [m for m in rel if m]
    med = sorted({d[-4:] for d in os.listdir(os.path.join(root, 'challengepeak', 'medallionicon'))}) \
        if os.path.isdir(os.path.join(root, 'challengepeak', 'medallionicon')) else []
    return {'light_cone_pictures': len(lcs), 'light_cone_pictures_named': sum(s in res['light_cones'] for s in lcs),
            'relic_pictures': len(rel),
            'relic_pictures_named': sum(f'{m.group(1)}_{m.group(2)}' in res['relic_pieces']
                                        and m.group(1) in res['relic_sets'] for m in rel),
            'medal_folders': len(med), 'medal_folders_named': sum(g in res['medals'] for g in med)}


def main():
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    tm = json.load(open(sys.argv[1], encoding='utf-8'))
    res = scan(sys.argv[2], tm)
    c = res['checks']
    if len(sys.argv) == 5:
        c.update(coverage(res, sys.argv[4]))
    for k, v in c.items():
        print(f'{k}: {v}')
    with open(sys.argv[3], 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    bad = []
    pairs = [('light cones', 'light_cones_named', 'light_cone_rows'),
             ('relic pieces', 'relic_pieces_named', 'relic_piece_rows'),
             ('relic sets', 'relic_sets_named', 'relic_sets')]
    if 'light_cone_pictures' in c:
        pairs += [('extracted light cones', 'light_cone_pictures_named', 'light_cone_pictures'),
                  ('extracted relics', 'relic_pictures_named', 'relic_pictures')]
    for what, named, total in pairs:
        if not c[total] or c[named] < MIN_SHARE * c[total]:
            bad.append(f'{what}: {c[named]} / {c[total]} named')
    if bad:
        print('SELF-CHECK FAILED: ' + '; '.join(bad), file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
