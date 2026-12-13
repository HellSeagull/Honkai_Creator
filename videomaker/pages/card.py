"""Card step glue: the Template Generator page (videomaker.tgpage) fed from the recordings."""
from __future__ import annotations

import os
from pathlib import Path

from .. import cardstep as cs
from ..engine import Project
from creator.look import Paint
from .common import GAMES, recorder_folder, PRESET_NAMES
from ..tgpage import PANEL_TINT


class CardPage:
    """Card step glue: the Template Generator page (videomaker.tgpage) fed from the recordings.
    A mixin of videomaker.launcher.Recordings (no __init__)."""
    def chosen_fights(self, cols) -> list:
        recs = {r.path: r for r in self.recs.values()}
        return [recs[s.chosen].ident for c in cols for s in c
                if s.kind == "fight" and s.chosen in recs and recs[s.chosen].ident]

    def sync_draft(self, cols):
        """(Re)build the run's card (and Hi3rd's thumbnail) when the chosen takes change; values typed stay
        while they don't."""
        preset = self.preset()
        fights = self.chosen_fights(cols)
        key = (preset, tuple(sorted((i.path, i.score or 0) for i in fights)))
        if key == self.draft_key or self.pending or self.tg_rendering is not None:
            return
        stem = cs.TEMPLATE_OF.get(preset)
        if stem and (self.tg_reading or stem in self.tg_failed):
            return                                   # its layers are being read (or can't be): wait
        self.draft_key = key
        self.draft, self.card_error = None, ""
        if not stem:
            return
        try:
            fs = cs.fights_from(fights)
            self.draft = cs.prefill(preset, fs, self.tg_dir())
        except cs.NoLayers:
            self.draft_key = None
            self.tg_read_layers(stem)
            return
        except Exception as e:
            self.card_error = f"Template Generator: {e}"
            return
        thumb = cs.THUMB_OF.get(preset)
        if thumb:
            try:
                self.tg_drafts[thumb] = cs.prefill_thumb(preset, fs)
            except cs.NoLayers:
                self.tg_drafts.pop(thumb, None)      # read when its tab is opened
            except Exception as e:
                self.tg_failed[thumb] = f"{thumb}: {e}"
        self.card_state, self.card_out = "edit", ""
        self.tg_stem = stem

    def tg_dir(self) -> str:
        # the Template Generator's code lives in the app (Honkai_Creator/Template_Generator); the card folder
        # (Settings › Folders) is only where cards are saved, anywhere the user likes
        d = self.cfg.data.get("template_generator_dir")
        return d if d and (Path(d) / "template_engine.py").exists() else cs.DEFAULT_DIR

    # TemplatePage hooks
    def tg_tabs(self) -> list[str]:
        """The run's card, and its thumbnail for Hi3rd (Star Rail has none); before the recordings say which
        mode it is, every template of the game shown at the top right."""
        try:
            avail = cs.templates(self.tg_dir())
        except Exception:
            return []
        preset = self.preset()
        if preset in cs.TEMPLATE_OF:
            return [t for t in (cs.TEMPLATE_OF[preset], cs.THUMB_OF.get(preset)) if t in avail]
        game = next(({"BH3": "HI3", "StarRail": "HSR"}.get(exe) for exe, _ in GAMES
                     if os.path.normcase(recorder_folder(exe)) == os.path.normcase(self.folder)), "")
        return [t for t in avail if not game or cs.game_of(t) == game]

    def tg_prefilled(self, stem: str):
        return self.draft if self.draft is not None and self.draft.stem == stem else None

    def tg_layers_done(self, stem: str):
        preset = self.preset()
        if self.draft is not None and self.draft.stem == stem:
            try:
                self.draft = cs.reload_draft(self.draft)
            except Exception as e:
                self.card_error = f"Template Generator: {e}"
        elif stem == cs.THUMB_OF.get(preset) and stem not in self.tg_drafts:
            try:
                self.tg_drafts[stem] = cs.prefill_thumb(preset, self.draft.fights if self.draft else [])
            except Exception as e:
                self.tg_failed[stem] = f"{stem}: {e}"
        elif stem == cs.TEMPLATE_OF.get(preset):
            self.draft_key = None                   # first read: fill it from the recordings now

    def tg_changed(self, d):
        if d is self.draft and self.card_state == "done":
            self.card_state = "edit"
        super().tg_changed(d)

    def tg_rendered(self, d, res):
        if d is self.draft and not res.get("warning"):
            self.card_state, self.card_out = "done", d.made
            self.message += " Make project when you're ready."
            self.relink()
        elif d.stem == cs.THUMB_OF.get(self.preset()) and d.made:
            self.set_thumbnail(d.made)

    def run_thumbnail(self) -> str:
        """The YouTube thumbnail made for this run in the Card step ("" for Star Rail, or none made yet)."""
        stem = cs.THUMB_OF.get(self.preset(), "")
        if not stem:
            return ""
        try:
            d = self.tg_drafts.get(stem) or cs.load_draft(stem)     # (not kept: the Card step fills its own)
            return cs.last_output(d) if d is not None else ""
        except Exception:
            return ""

    def set_thumbnail(self, path: str):
        """Write the thumbnail into the run's project (Render shows it, Publish uploads it)."""
        pp = self.project_path
        if not pp or not Path(pp).exists():
            return
        try:
            proj = Project.load(pp)
            if proj.thumbnail != path:
                proj.thumbnail = path.replace("\\", "/")
                proj.save(pp)
                self.cproj_key = ("", 0.0)
        except Exception:
            pass

    def card_ribbon(self) -> list[str]:
        stem, d = self.tg_current()
        if d is None:
            return ["Card", "reading the template…" if self.tg_reading else "not ready"]
        if self.tg_rendering is d:
            state = "generating…"
        elif d is self.draft and self.card_state == "done":
            state = "card made"
        else:
            state = "made" if d.made else "ready to generate"
        name = cs.output_path(d).stem
        return [d.title.title(), name if len(name) <= 44 else name[:42] + "…", state]

    def layout_card(self, p: "Paint", w: float, h: float):
        px0, py0, px1, py1 = 120, 160, w - 36, h - 140
        p.glass((px0, py0, px1, py1), 20, tint=PANEL_TINT)
        preset = self.preset()
        self.tg_panel(p, (px0, py0, px1, py1), f"for this {PRESET_NAMES[preset]} run" if preset in PRESET_NAMES
                      else "")
        stem, d = self.tg_current()
        self.notices(p, w, h, self.card_error or self.tg_notice(d))
        if self.tg_rendering is not None:
            bx, by, bw, bh = self.big_button(p, w, h, "Generating…", lambda: None, False, "gen")
        elif d is not None and d is self.draft and self.card_state == "done":
            bx, by, bw, bh = self.big_button(p, w, h, "Make project", self.make_project, True, "make")
        else:
            what = "thumbnail" if d is not None and "THUMBNAIL" in d.title.upper() else "card"
            ready = d is not None and not self.tg_reading and not self.sf_missing(d)
            bx, by, bw, bh = self.big_button(p, w, h, f"Generate {what}", self.tg_generate if ready else lambda: None,
                                             ready, "gen")
        self.round_button(p, w - 36 - 37, by + bh / 2, "back", lambda: self.show_page("video"), "back")

    def relink(self):
        """Read every take again (from the cache: instant) so they link to the new card."""
        for k in list(self.recs):
            self.pending += 1
            self.jobs.put((self.gen, k))
        self.draft_key = self.draft_key   # the card stays as typed
