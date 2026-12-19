"""Star Rail text map: parse a DesignData text-map .bytes file into {hash: text} JSON.

  python -I sr_textmap.py <textmap .bytes file> <out .json>

File layout (varint stream): a count N, then two sections of N/2 entries each.
  1. texts, per entry: [mask u8][zigzag varint hash][varint hash2 (64-bit) if mask&1]
     [varint len + utf-8 text if mask&2][varint if mask&4]
  2. an index: the count N again, then per entry [mask 0x0f][64-bit hash][offset][length][0] (no text).
Only section 1 is read: it holds every text. The keys of the JSON are the 32-bit hashes the DesignData tables use.
The English text map is the largest file of DesignData's `en` sub-folder. The script prints how many entries it
parsed and whether it reached the index (= the whole text section).
"""
import json
import sys


def parse(b):
    p = 0

    def vi():
        nonlocal p
        r = s = 0
        while True:
            c = b[p]; p += 1
            r |= (c & 0x7F) << s; s += 7
            if c < 0x80:
                return r

    def zz(n):
        return (n >> 1) ^ -(n & 1)

    n = vi()
    out = {}
    masks = {}
    i = 0
    header = b[:p]                       # the count's bytes: section 2 starts with them again
    try:
        for i in range(n):
            if b[p] & ~7 and b.startswith(header, p):
                print(f'index section reached after {i} entries (text section complete)', file=sys.stderr)
                break
            m = b[p]; p += 1
            masks[m] = masks.get(m, 0) + 1
            h = zz(vi())
            if m & 1:
                vi()
            s = None
            if m & 2:
                L = vi(); s = b[p:p + L].decode('utf-8', 'replace'); p += L
            if m & 4:
                vi()
            if m & ~7:
                raise ValueError('unknown mask %#x' % m)
            out[h] = s
    except Exception as e:
        print('stopped at entry', i, 'offset', p, ':', e, file=sys.stderr)
    return out, n, p


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    b = open(sys.argv[1], 'rb').read()
    out, n, p = parse(b)
    print(f'declared {n} (2 sections), parsed {len(out)} texts, stopped at offset {p} of {len(b)}')
    with open(sys.argv[2], 'w', encoding='utf-8') as f:
        json.dump({str(k): v for k, v in out.items()}, f, ensure_ascii=False)


if __name__ == '__main__':
    main()
