"""Star Rail character names for avatar ids, from the avatar DesignData table.

  python -I sr_roundicon_names.py <textmap .json from sr_textmap.py> <avatar table .bytes> <out .txt>

Every 'SpriteOutput/AvatarRoundIcon/Avatar/<id>.png' path in the table is preceded by the avatar id
(varint) and a zigzag varint text hash, which is looked up in the text map. Output, tab separated,
one line per path: <id> <name or ?> mask=<row flag byte> offset=<position>.
build_library.py reads this file (--sr-names) and uses the rows with mask 0x3f / 0x37 (main table)
and, as fallback, 0xb. The avatar table is the DesignData .bytes file that contains those paths
(search the DesignData folder for the byte string 'AvatarRoundIcon').
"""
import json
import re
import sys


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    tm = json.load(open(sys.argv[1], encoding='utf-8'))
    b = open(sys.argv[2], 'rb').read()

    def vi(p):
        r = s = 0
        while True:
            c = b[p]; p += 1
            r |= (c & 0x7F) << s; s += 7
            if c < 0x80:
                return r, p

    def unzz(n):
        return (n >> 1) ^ -(n & 1)

    rows = 0
    with open(sys.argv[3], 'w', encoding='utf-8') as out:
        for m in re.finditer(rb'SpriteOutput/AvatarRoundIcon/Avatar/(\d+)\.png', b):
            st = m.start() - 1
            pid = int(m.group(1))
            idb = bytearray(); n = pid
            while True:
                c = n & 0x7F; n >>= 7
                idb.append(c | 0x80 if n else c)
                if not n:
                    break
            i = b.rfind(bytes(idb), st - 40, st)
            if i < 0:
                continue
            p = i + len(idb)
            h32, p = vi(p)
            out.write(f"{pid}\t{tm.get(str(unzz(h32)), '?')}\tmask={b[i - 1]:#x}\toffset={i}\n")
            rows += 1
    print(rows, 'rows')


if __name__ == '__main__':
    main()
