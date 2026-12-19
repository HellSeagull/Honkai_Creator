# Python tools: names and picture library

Helper scripts that turn the pictures extracted by the AnimeStudio CLI into a **named, sorted library**. They
moved here from the AnimeStudio fork; the extraction itself goes through `animestudio.cli` (pinned release,
installed on first use). `animestudio/gamelib.py` runs them for the app (`python -m animestudio update HI3` / `update HSR`); they are separate from
`Template_Generator/library/` (different formats: do not mix the two). Commands below run from the
Honkai_Studio folder. Requirements: Python 3.9+,
standard library only. Run them with `python -I` (isolated mode). They read game files but never write
into the game folders, and nothing they produce (names JSON, decrypted data) may be committed.

## Pipeline

```
HI3 data cache  --bh3_names.py-->  bh3_names.json  --+
SR DesignData   --sr_textmap.py + sr_roundicon_names.py--> sr names .txt (optional) --+--> build_library.py --> library/
CLI picture extraction (bh3_target / sr_target) ----------------------------------------+
```

## bh3_names/bh3_names.py (main entry point)

```
python -I animestudio/tools/bh3_names/bh3_names.py <HI3 cache dir> <png root or -> <out dir>
```

- `<HI3 cache dir>`: `%USERPROFILE%\AppData\LocalLow\miHoYo\Honkai Impact 3rd\Data\data` (read only).
- `<png root>`: folder holding the extracted `stigmataicons`, `weaponicons`, `avatarcardfigures` (searched
  recursively; typically `<extraction>\bh3_target\assets\asbres\spriteoutput`), or `-` to skip the coverage check.
- Output: `<out dir>\bh3_names.json` (picture name -> type, display name, set / character / outfit ...).
- Takes about 30 s. Exits with code 2 and a `SELF-CHECK FAILED` message when a check fails.
- Typical result: weapons about 98%, stigmata 99.5%, battlesuits about 90% of the extracted pictures named.

How it works (details in `bh3_names/FINDINGS.md`): each cache file is XORed with a per-file 512-byte key
that repeats from the file start; the key is rebuilt from byte statistics. Everything is decrypted in
memory. The tables are found by content, not by file name, so a game update that renames files does
not break it. Self-checks: text map record check, at least 90% of weapon / stigmata icons resolved, at least
80% of battlesuit rows with a character.

Other modules in `bh3_names/`:
- `bh3_cache_decrypt.py <src dir> <out dir> [min size]`: early prototype, writes decrypted copies to disk.
- `textmap.py`, `bh3_tables.py <decrypted dir> <out dir>`: early prototypes that work on those decrypted copies
  (`bh3_tables.py` has file ids of one game version hard-coded). Superseded by `bh3_names.py`, kept for reference.

## sr_names/ (Star Rail character names)

```
python -I animestudio/tools/sr_names/sr_textmap.py <text map .bytes> <textmap.json>
python -I animestudio/tools/sr_names/sr_roundicon_names.py <textmap.json> <avatar table .bytes> <names.txt>
```

Both read files from `StarRail_Data\Persistent\DesignData\Windows`. The English text map is the large file under
its `en` subfolder; the avatar table is the `.bytes` file containing `AvatarRoundIcon` paths. The file names are
hashes and can change with game versions, so they are arguments. `names.txt` (tab separated: id, name, row
flag, offset) is what `build_library.py --sr-names` reads.

Several DesignData files contain `AvatarRoundIcon` paths. `gamelib.py` runs `sr_roundicon_names.py` on each of them
and keeps the output with the most main-table rows (masks 0x3f / 0x37) that have a name: the avatar table. The text
map is the largest file of the `en` sub-folder.

## library/build_library.py

```
python -I animestudio/tools/library/build_library.py [--bh3-names <bh3_names.json>] [--sr-names <names.txt>] <extraction root> <library dir>
```

- `<extraction root>` contains `bh3_target\assets\asbres\spriteoutput` and `sr_target\assets\asbres\spriteoutput`
  (CLI output). `animestudio.cli.export_for_library(game, bundle_dir, root, map_path)` writes exactly that, with
  the bundled filter (`animestudio/filters/<game>_pictures.txt`) and an AssetMap from `cli.build_asset_map`.
- `<library dir>` is **deleted and rebuilt** each run. Files are copies; sources are untouched. Game folders missing
  from the extraction root are skipped, so the app keeps both `<game>_target` folders and rebuilds from both (an
  update of one game keeps the other's pictures). Without `--bh3-names`, HI3 pictures go to `_unsorted`.
- Layout: `bh3\battlesuits\<Character>\...`, `bh3\stigmata\<rank> <code> - <Set>\...`, `bh3\weapons\PRI|other`,
  `bh3\astra`, `bh3\quest_boss_icons`, `sr\characters\<Name>`, `sr\light_cones`, `sr\medals`, `sr\story_cgs`,
  `sr\relics\<set>`; plus `index.json` (library file -> source and metadata) and a `README.txt`.
- Pictures without a name go to `_unsorted`. Without `--sr-names`, SR characters are named by id.
- With the full extraction it produces 2,486 HI3 and 1,226 SR files.

## Known limits

- HI3 battlesuit coverage is about 90%: test icons, gacha icons and some Elysian-style ids have no table row.
  About 16 weapon icons and a few stigmata appear in no table (unused).
- The base-id to battlesuit mapping is uncertain when only a costume row names it.
- `sr_textmap.py` stops at the first unknown row flag (about half the declared entries). The parsed part
  holds the names needed here. SR names are partial: the avatar table gives character names only, other
  SR categories (light cones, relics) are sorted by id or folder, not named.
- The HI3 key recovery is statistical and relies on the data layout of the current game version. The
  self-checks fail loudly instead of writing wrong names.
