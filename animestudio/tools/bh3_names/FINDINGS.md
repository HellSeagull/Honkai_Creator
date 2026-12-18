# HI3 data-cache decryption: findings

## The 2019 lead (wzy96/bh3tool FileDecryptTool) does not apply
It decrypts a whole file with AES-256-CBC + PKCS7, using a key/IV that is RSA-wrapped in two side files (the key isn't in the source).
The XOR 0xA5 is a separate button. It targets game 3.4 (last commit Sep 2019). Today's files have sizes that aren't multiples of 16, so they can't be whole-file CBC.

## Actual current scheme (found from the data alone)
- Each `<crc>_<sha1>.unity3d` cache file is XORed with a **512-byte key that repeats, aligned to the file start, different for each file**.
  Evidence: c[i]^c[i+512] is 0 far more often than chance; 511 and 513 give random results.
- Key derivation: **unknown**. I tested MT19937, XorShift128 (BH3 style), System.Random seeded with the crc, the size and parts of the sha1. None matched.
  The file-name sha1 is not the sha1 of the plaintext.
- Key recovery without the derivation: for each column j (bytes j, j+512, ...), pick the key byte that makes the plaintext most like 0x00 or ASCII.
  This works on large files. The 45 MB file decrypts to clean text.
- The plaintext is **not UnityFS**. It's miHoYo's own binary table format, so AnimeStudio CLI can't be used on it.

## What is in there
- `2359570149` = English text map (45 MB, about 530k strings). `3616477898` = French text map.
  String records: u32 (offset/next pointer), u16 len, UTF-8 bytes. The index before the strings isn't decoded yet.
- `1269322018` = weapon table: rows with u32 text IDs (e.g. 0x1A8F1) followed by paths like `SpriteOutput/WeaponIcons/Weapon_Pistol_K9_63_2`.
- `184925700` = stigmata table: rows with paths like `SpriteOutput/StigmataIcons/S4GW_1`, `S4GW_1`, with text IDs before them.
- `1854393544` (24 MB) has AvatarData / `Avatar_Kiana` paths.

## Not reached
- ID → name rows: needs the text-map index format (text ID → string) plus the row layouts of the tables.
- Files under 30 KB (about 290) were not tried. Statistical recovery is weak there.
- Some files >30 KB scored low (less ASCII/zero). Could be float-heavy data or a wrong key.

Scripts: `bh3_cache_decrypt.py` (statistical key recovery, writes decrypted copies; early prototype) and, later, `bh3_names.py` (everything in memory, no decrypted files written).
Decrypted output is game data and is never committed.

## Follow-up: ID -> name records
- `textmap.py`: `TextMap(path).text(id)`. Layout: entries of [i32 id][u8 flag=1] start at offset 142, sorted as signed (the last entry has no flag byte).
  Then come N u32 offsets. Each string record sits at off+133: [u32 off+4][u16 len][utf-8 bytes]. 567,987 strings, 0 bad records.
- `bh3_tables.py DECRYPTED_DIR OUT_DIR` writes `weapon_names.json`, `stigmata_names.json` and `battlesuit_names.json`.
  - Weapon and stigmata rule: the icon path (a string with a u16 length) comes right after [01][u32 name id][01][u32 desc id].
  - Battlesuits: base id -> name comes from the card table 1647223347 (same pair rule, searched up to 320 bytes back, card suffixes stripped) and from the costume table 3294728635.
  - Costume rows: the costume's [name][desc] pair comes right AFTER the figure path. Its desc starts with `<color=..>Battlesuit</color>`.
- Coverage against extracted PNGs: weapons 798/821 (97.2%), stigmata 731/735 (99.5%), card figures 340/391 (87.0%; most of the misses are TestIcon*, Gacha*, 3-4 digit ids, Elysian-style 30203xx).
- Character names (Kiana, Mei...) are not extracted yet.

## One command (bh3_names.py)
`python -I bh3_names.py <cache dir> <png root|-> <out dir>` writes bh3_names.json. Takes about 30 s; all decryption happens in memory.
- Tables are found by content: the text map = the largest [01][i32] sorted index whose strings contain the most " the ".
  Weapons and stigmata = the most resolved `...Icons/` paths. Battlesuit table = rows [name][name][jp][`<color`Features] with `VO_M_` present.
  Card table = figure names that match battlesuit names. Costume table = the most `<color>Battlesuit</color>` descriptions.
- Text-map offsets come from the structure (index start, then offsets, then records). The record base and delta come from the first record.
- Keys are rebuilt from 512-aligned chunks spread over the file. A prefix-only sample put every key byte off by 1 on the text map, because its index is mostly 0x01.
- Self-checks: weapon/stigmata tables must resolve ≥90% of their distinct icons, the text map must have ≤0.1% bad records,
  ≥80% of battlesuit rows must have a character, and ≥90% of weapon/stigmata PNGs must get a name. Any failure exits with code 2.
- Character: in battlesuit rows, after Features come 4 [01] slots. Character = the non-empty of slots 1-2 ("Kiana"+"Kaslana", ""+"Raiden Mei").
  Linked by battlesuit name. Fallback: the most common character in the same 6CC base-id family.
- Weapon leftovers: 7 are named through their model path `Entities/Weapon/../<icon>` (the name pair follows it). The other 16 icons appear in no table.
  Stigmata S4DJ_1-3 appear only in an upgrade list and S3EL_1 nowhere: unused.
- Uncertain: a base id named only from a costume's battlesuit (e.g. 60202 -> Shadow Dash, where the older card table said Danzai Spectramancer).
