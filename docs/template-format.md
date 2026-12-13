# Templates without GIMP: `template.json`

A card template that needs neither a GIMP `.xcf` nor Python code in `profiles.py`. It is a folder
`Template_Generator/templates/<Name>/` holding `template.json` and the pictures it names. Pillow renders it
(`Template_Generator/jsontemplate.py`); the Card page builds its columns from it. The Template Editor mode
(`creator/editorpage.py`) writes these folders; they can also be written by hand (the editor watches the file).

## The file

```json
{
 "title": "Starward (simple)",          // the tab name on the Card page
 "game": "HSR",                         // "HI3" / "HSR": Library, description tags
 "size": [1920, 1080],
 "output": {"name": "{title}_{score_L}", "format": "png", "numbered": false, "jpg_copy": true},
 "description": true,                   // write the YouTube .txt (descriptions.json, as the other templates)
 "layers": [                            // bottom first
  {"id": "bg", "type": "image", "file": "background.png", "box": [0, 0, 1920, 1080], "fit": "cover"},
  {"id": "L", "type": "slot", "label": "Left", "kind": "character", "box": [40, 140, 560, 900],
   "fit": "cover", "align": [0.5, 1.0], "look": "HSR character", "name_to": "name_L", "row": "Characters"},
  {"id": "frame", "type": "image", "file": "frame.png", "box": [0, 0, 1920, 1080]},
  {"id": "score_L", "type": "text", "label": "Score", "row": "Characters", "column": "L",
   "box": [40, 900, 560, 90], "text": "40000", "font": "Bahnschrift Bold", "size": 64, "color": "#ffe14a",
   "align": "center", "valign": "middle", "lines": 1, "upper": false,
   "stroke": {"width": 3, "color": "#000000"}, "shadow": {"x": 4, "y": 6, "radius": 0, "color": "black", "opacity": 0.9}}
 ]
}
```

Boxes are `[x, y, width, height]` in card pixels.

### Layer types
| type | what it is | keys |
|---|---|---|
| `image` | a fixed picture of the template | `file` (in the folder), `box`, `fit` (`cover` / `contain` / `stretch`), `opacity` (0..1), `hidden` |
| `slot` | a picture chosen on the Card page (Library, file, clipboard) | `label`, `kind` (Library kind: character, boss, splash, king, logo…), `box`, `fit`, `align` [x, y] 0..1, `clip` (default true: cut to the box), `look` (filters.json look, default none), `mask` (a picture in the folder: its alpha cuts the slot), `name_to` (a text layer that gets the picked entry's name), `row`, `required` |
| `text` | a text typed on the Card page | `label`, `box`, `text` (default), `font` (installed font name; a variable font's style too: `Bahnschrift SemiBold`) or `font_file` (in the folder), `size` (largest; shrinks to fit), `color`, `align` (`left` / `center` / `right`), `valign` (`top` / `middle` / `bottom`), `lines` (most lines; words wrap), `upper`, `stroke` {width, color}, `shadow` (drop shadow values, as filters.json), `row`, `column` (a slot id: shown under that column), `required` |

Every layer may have `"hidden": true` (kept in the file, not drawn) and `opacity`.

### On the Card page
- One column per `slot`, in layer order, grouped by `row` (layers without one: a row of their own). A column has
  the Library picker (with New picture… / Paste picture) and the zoom (Size) / Across / Down / Flip / Look pills.
- A `text` with `column` is typed under that slot's column; the others are in the row under the columns.
- Values are saved per template like the others' (`Template_Generator/.settings.json`): `_upload.<slot id>` (the
  picture and its pills) and `text.<text id>`.

### Output name and description
- `output.name`: `{title}`, `{date}`, and `{<text id>}` / `{<slot id>}` (the picked entry's name). Parts that come
  out empty are dropped; characters Windows refuses are removed.
- `numbered`: `_<n>` added so nothing is overwritten (thumbnails); `jpg_copy`: a `.jpg` next to the `.png`.
- `description`: the YouTube `.txt` from `descriptions.json` (its layout for this template is made on first use).
  Slots of kind `boss` give `{bosses}`; the others give the team (`{teams}`, `{characters}`); every text id is a
  value (`{score_L}`).

## How it fits in
- `cardstep.templates()` lists these folders after the GIMP templates; `profiles.profile_for()` returns a profile made
  from the file, so the output name and the description work like the others.
- The Draft's catalog and model are small stand-ins (no layers to read, no GIMP); Generate always renders with Pillow.
- Looks of slots come from `filters.json` (the Looks mode), the same as uploads into GIMP templates.
