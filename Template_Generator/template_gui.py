"""Template Generator - graphical interface (GTK 3, runs on GIMP 3's bundled Python).

Start with "Template Generator.bat". One tab per .xcf template, read from the GIMP
folder (template_engine.SOURCE_DIR), or from the backup copy in this folder if missing:
Template_Abyss_HD has its own form; the others are laid out from profiles.py.
"""
import copy
import datetime
import json
import os
import re
import threading
import traceback

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib, GdkPixbuf, Pango  # noqa: E402

import template_engine as eng  # noqa: E402
import profiles  # noqa: E402
import youtube_description as yd  # noqa: E402

HERE = eng.HERE
SETTINGS_FILE = os.path.join(HERE, ".settings.json")
PRESETS_DIR = os.path.join(HERE, "presets")
def _card_folder():
    """Honkai Creator's card folder (Settings › Folders, saved in ..\\user_settings.json), output\\ by default."""
    try:
        with open(os.path.join(os.path.dirname(HERE), "user_settings.json"), encoding="utf-8") as f:
            folder = json.load(f).get("card_folder")
        if folder:
            return os.path.normpath(folder)
    except (OSError, ValueError):
        pass
    return os.path.join(HERE, "output")


OUTPUT_DIR = _card_folder()
RANKS = ["SSS", "SS", "S3", "S2", "S1", "S", "A", "B"]
NONE = eng.NONE
THEME_FILE = os.path.join(HERE, "theme.css")
ICON_FILE = os.path.join(HERE, "icons", "template_generator.png")
# Windows taskbar identity: the same ID is set on "Template Generator.lnk", so the
# window groups with that shortcut (and its icon) instead of with Python.
APP_ID = "TemplateGenerator.App"
# colours used in messages (readable on the dark theme)
RED, GREEN, DIM = "#ff7a8a", "#7fe3b4", "#a9a2cf"


def apply_theme():
    """Dark base + theme.css (if present) for every window of the app."""
    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.set_property("gtk-application-prefer-dark-theme", True)
    if not os.path.exists(THEME_FILE):
        return
    css = Gtk.CssProvider()
    try:
        css.load_from_path(THEME_FILE)
    except GLib.Error as e:
        print("theme.css not loaded:", e)
        return
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def template_stems():
    """Templates in profile order (found in the GIMP folder or here), then any other
    .xcf in this folder (other .xcf files of the GIMP folder do not get a tab)."""
    def xcfs(d):
        try:
            return {os.path.splitext(f)[0] for f in os.listdir(d) if f.lower().endswith(".xcf")}
        except OSError:
            return set()
    here, src = xcfs(HERE), xcfs(eng.SOURCE_DIR)
    ordered = [s for s in profiles.PROFILES if s in here or s in src]
    return ordered + sorted(here - set(ordered), key=str.lower)


# ------------------------------------------------------------------ widgets
SEARCH_MIN = 12  # a list at least this long opens with a search box


class Choice(Gtk.ComboBoxText):
    """Combo box with a text entry; typing filters the list (autocomplete). A long list
    (SEARCH_MIN items or more), and any list made with search=True (the pictures:
    valkyries, bosses, Astral Ops...), opens as a pop-up with a search box instead of
    the plain menu."""

    def __init__(self, items=(), editable=True, width=22, search=False):
        super().__init__(has_entry=editable)
        self.editable = editable
        self.search = search
        self.connect("notify::popup-shown", self._on_popup)
        if editable:
            entry = self.get_child()
            entry.set_width_chars(width)
            self.store = Gtk.ListStore(str)
            comp = Gtk.EntryCompletion(model=self.store, text_column=0,
                                       inline_completion=False, popup_set_width=False)
            comp.set_match_func(lambda c, key, it, _: key.lower() in
                                (self.store[it][0] or "").lower(), None)
            entry.set_completion(comp)
        self.set_items(items)

    def set_items(self, items):
        cur = self.get_value()
        self.remove_all()
        if self.editable:
            self.store.clear()
        for i in items:
            self.append_text(i)
            if self.editable:
                self.store.append([i])
        self.items = list(items)
        self.set_value(cur)

    def get_value(self):
        if self.editable:
            return self.get_child().get_text()
        return self.get_active_text() or ""

    def set_value(self, v):
        if v in getattr(self, "items", []):
            self.set_active(self.items.index(v))
        elif self.editable:
            self.get_child().set_text(v or "")
        else:
            self.set_active(-1)

    def on_change(self, cb):
        self.connect("changed", lambda *_: cb())

    # -- the search pop-up, shown in place of the menu of a long list
    def _on_popup(self, *_):
        if self.get_property("popup-shown") and (self.search or len(self.items) >= SEARCH_MIN):
            GLib.idle_add(self._search_popup)

    def _search_popup(self):
        self.popdown()
        pop = Gtk.Popover(relative_to=self, position=Gtk.PositionType.BOTTOM)
        pop.get_style_context().add_class("tg-search-pop")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=6)
        search = Gtk.SearchEntry(placeholder_text="Search…")
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        cur = self.get_value()
        rows = []
        for item in self.items:
            row = Gtk.ListBoxRow()
            row.add(Gtk.Label(label=item, xalign=0, margin_start=6, margin_end=6,
                              margin_top=3, margin_bottom=3))
            row.item = item
            lb.add(row)
            rows.append(row)

        def query():
            return search.get_text().strip().lower()

        def matches(row):
            q = query()
            return not q or q in row.item.lower()

        def choose(item):
            if item in self.items:
                self.set_active(self.items.index(item))
            pop.popdown()

        def first():
            return next((r for r in rows if matches(r)), None)

        def changed(*_):
            lb.invalidate_filter()
            r = first()
            if r:
                lb.select_row(r)

        def key(_w, ev):
            if ev.keyval == Gdk.KEY_Down:  # into the list
                r = lb.get_selected_row() or first()
                if r:
                    r.grab_focus()
                return True
            return False

        lb.set_filter_func(matches)
        lb.connect("row-activated", lambda _lb, r: choose(r.item))
        search.connect("search-changed", changed)
        search.connect("activate", lambda *_: (lb.get_selected_row() or first())
                       and choose((lb.get_selected_row() or first()).item))
        search.connect("stop-search", lambda *_: pop.popdown())
        search.connect("key-press-event", key)
        sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                propagate_natural_height=True, max_content_height=420,
                                min_content_width=max(220, self.get_allocated_width() - 12))
        sw.add(lb)
        box.pack_start(search, False, False, 0)
        box.pack_start(sw, True, True, 0)
        pop.add(box)
        pop.connect("closed", lambda p: p.destroy())
        pop.show_all()
        search.grab_focus()
        if cur in self.items:  # show the current one, selected
            row = rows[self.items.index(cur)]
            lb.select_row(row)
            GLib.idle_add(lambda: (sw.get_vadjustment().set_value(
                max(0, row.get_allocation().y - 150)), False)[1])
        return False


def hue_shifted(pix, degrees):
    """Copy of a pixbuf with its hue turned by `degrees`, as GIMP's Hue-Saturation tool
    does with only the Hue slider moved (HSL hue + offset; lightness and saturation kept)."""
    if not degrees:
        return pix
    import colorsys
    w, h, rs, n = pix.get_width(), pix.get_height(), pix.get_rowstride(), pix.get_n_channels()
    data = bytearray(pix.get_pixels())
    shift, done = degrees / 360, {}
    for y in range(h):
        for o in range(y * rs, y * rs + w * n, n):
            if n == 4 and not data[o + 3]:
                continue
            key = bytes(data[o:o + 3])
            new = done.get(key)
            if new is None:
                hh, ll, ss = colorsys.rgb_to_hls(*(c / 255 for c in key))
                new = done[key] = bytes(round(c * 255) for c in
                                        colorsys.hls_to_rgb((hh + shift) % 1, ll, ss))
            data[o:o + 3] = new
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(data)), pix.get_colorspace(),
                                           pix.get_has_alpha(), 8, w, h, rs)


def color_swatch(sample, size=(36, 22)):
    """A small rectangle in the colours of a text's letters (from its sample image):
    each row has the average colour of the letters at that height, so a top-to-bottom
    gradient still shows. None if the sample cannot be read or has no letters."""
    try:
        pix = GdkPixbuf.Pixbuf.new_from_file(sample)
    except GLib.Error:
        return None
    if not pix.get_has_alpha():
        pix = pix.add_alpha(False, 0, 0, 0)
    w, h, rs = pix.get_width(), pix.get_height(), pix.get_rowstride()
    px = pix.get_pixels()
    rows = []
    for y in range(h):
        tot, acc = 0, [0, 0, 0]
        for o in range(y * rs, y * rs + w * 4, 4):
            a = px[o + 3]
            if a > 32:  # leave out the faint edges of the letters
                tot += a
                for i in range(3):
                    acc[i] += px[o + i] * a
        rows.append([round(c / tot) for c in acc] if tot else None)
    known = [i for i, r in enumerate(rows) if r]
    if not known:
        return None
    # rows with no letters (e.g. between two lines of text) take the nearest colour
    rows = [r or rows[min(known, key=lambda k: abs(k - i))] for i, r in enumerate(rows)]
    rows = rows[known[0]:known[-1] + 1]
    sw, sh = size
    data = bytearray()
    for y in range(sh):
        data += bytes(rows[min(len(rows) - 1, (y * len(rows)) // sh)]) * sw
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(data)),
                                           GdkPixbuf.Colorspace.RGB, False, 8, sw, sh, sw * 3)


class HueControl(Gtk.Box):
    """'Hue' + a -180..180 spin box: the Hue slider of GIMP's Hue-Saturation tool, and a
    small rectangle of the text's colour showing the shifted colour as you change it.
    Greyed out (the reason in its tooltip) when the text has no colour to shift."""

    def __init__(self, enabled=True, tooltip="", sample=None, below=False, thumb=None):
        """below: the colour as a thin bar under the Hue box (for narrow columns).
        thumb: a small picture of a layer, shown (hue shifted) instead of a colour."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL if below
                         else Gtk.Orientation.HORIZONTAL, spacing=3 if below else 4)
        row = Gtk.Box(spacing=4) if below else self
        if below:
            self.pack_start(row, False, False, 0)
        row.pack_start(Gtk.Label(label="Hue"), False, False, 0)
        adj = Gtk.Adjustment(value=0, lower=-180, upper=180, step_increment=1,
                             page_increment=15)
        self.spin = Gtk.SpinButton(adjustment=adj, digits=0, numeric=True, width_chars=4)
        row.pack_start(self.spin, False, False, 0)
        self.base = color_swatch(sample, (150, 10) if below else (36, 22)) if sample else None
        if thumb:
            try:
                self.base = GdkPixbuf.Pixbuf.new_from_file(thumb)
            except GLib.Error:
                self.base = None
        self.image = None
        if self.base:
            self.image = Gtk.Image.new_from_pixbuf(self.base)
            fr = Gtk.Frame(valign=Gtk.Align.CENTER,  # thin outline around the colour
                           halign=Gtk.Align.START)
            fr.add(self.image)
            self.pack_start(fr, False, False, 0 if below else 2)
            self.spin.connect("value-changed", lambda *_: self.image.set_from_pixbuf(
                hue_shifted(self.base, self.spin.get_value_as_int())))
        self.set_tooltip_text(tooltip)
        self.set_sensitive(enabled)

    def on_change(self, cb):
        self.spin.connect("value-changed", lambda *_: cb())

    def get_value(self):
        return self.spin.get_value_as_int()

    def set_value(self, v):
        self.spin.set_value(int(v or 0))


class TextItem(Gtk.Box):
    """A text layer: optional 'show' tick box + its text (one line or several), and
    optionally a Hue control (hue = (enabled, tooltip, sample image)); hue_below puts it
    on a 2nd line."""

    def __init__(self, label=None, toggle=False, multiline=False, width=14, hue=None,
                 hue_below=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL if hue_below
                         else Gtk.Orientation.HORIZONTAL, spacing=3 if hue_below else 6)
        line = Gtk.Box(spacing=6) if hue_below else self
        if hue_below:
            self.pack_start(line, False, False, 0)
        self.check = None
        if toggle:
            self.check = Gtk.CheckButton(label=label or "")
            self.check.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            self.check.get_child().set_width_chars(18)
            self.check.get_child().set_max_width_chars(18)
            self.check.set_tooltip_text(label)
            line.pack_start(self.check, False, False, 0)
        self.view = self.entry = None
        if hue and not hue_below:  # leave room for the Hue box and its colour sample
            width = min(width, 14)
        if multiline:
            self.view = Gtk.TextView(left_margin=4, top_margin=2)
            self.view.set_size_request(200 if hue and not hue_below else 240, 58)
            fr = Gtk.Frame()
            fr.add(self.view)
            line.pack_start(fr, True, True, 0)
        else:
            self.entry = Gtk.Entry(width_chars=width)
            line.pack_start(self.entry, True, True, 0)
        self.hue = HueControl(*hue, below=hue_below) if hue else None
        if self.hue:
            self.pack_start(self.hue, False, False, 0)

    def on_change(self, cb):
        if self.check:
            self.check.connect("toggled", lambda *_: cb())
        if self.entry:
            self.entry.connect("changed", lambda *_: cb())
        else:
            self.view.get_buffer().connect("changed", lambda *_: cb())
        if self.hue:
            self.hue.on_change(cb)

    def get_value(self):
        if self.entry:
            text = self.entry.get_text()
        else:
            b = self.view.get_buffer()
            text = b.get_text(b.get_start_iter(), b.get_end_iter(), False)
        v = {"show": self.check.get_active() if self.check else True, "text": text}
        if self.hue:
            v["hue"] = self.hue.get_value()
        return v

    def set_value(self, v):
        if self.hue:
            self.hue.set_value(v.get("hue", 0))
        if self.check:
            self.check.set_active(bool(v.get("show")))
        if self.entry:
            self.entry.set_text(v.get("text", ""))
        else:
            self.view.get_buffer().set_text(v.get("text", ""))


class FitTextItem(Gtk.Box):
    """Typed text + size (Auto picks the biggest size that fits)."""

    def __init__(self, sizes, width=14):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.entry = Gtk.Entry(width_chars=width, placeholder_text="name")
        self.pack_start(self.entry, False, False, 0)
        row = Gtk.Box(spacing=4)
        row.pack_start(Gtk.Label(label="size"), False, False, 0)
        self.size = Choice(["Auto"] + [str(s) for s in sizes], editable=False)
        self.size.set_value("Auto")
        self.size.set_tooltip_text("Auto: the biggest size that fits the name bar")
        row.pack_start(self.size, True, True, 0)
        self.pack_start(row, False, False, 0)

    def on_change(self, cb):
        self.entry.connect("changed", lambda *_: cb())
        self.size.on_change(cb)

    def get_value(self):
        return {"text": self.entry.get_text(), "size": self.size.get_value() or "Auto"}

    def set_value(self, v):
        self.entry.set_text(v.get("text", ""))
        self.size.set_value(str(v.get("size", "Auto")))


class ToggleList(Gtk.Box):
    """Tick boxes for a list of layers, with a filter when the list is long."""

    def __init__(self, names, columns=3):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.checks = {}
        self.query = ""
        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                max_children_per_line=columns, min_children_per_line=columns)
        for n in names:
            cb = Gtk.CheckButton(label=n, tooltip_text=n)
            cb.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            self.checks[n] = cb
            self.flow.add(cb)
        if len(names) > 12:
            bar = Gtk.Box(spacing=6)
            search = Gtk.SearchEntry(placeholder_text="Filter…", hexpand=True)
            search.connect("search-changed", self._on_search)
            bar.pack_start(search, True, True, 0)
            b = Gtk.Button(label="Untick all")
            b.connect("clicked", lambda *_: self.set_value([]))
            bar.pack_start(b, False, False, 0)
            self.pack_start(bar, False, False, 0)
            self.flow.set_filter_func(self._filter)
        if len(names) > 18:
            sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            sc.set_size_request(-1, 230)
            sc.add(self.flow)
            self.pack_start(sc, True, True, 0)
        else:
            self.pack_start(self.flow, False, False, 0)

    def _on_search(self, entry):
        self.query = entry.get_text().lower()
        self.flow.invalidate_filter()

    def _filter(self, child, *_):
        cb = child.get_child()
        return not self.query or self.query in cb.get_label().lower() or cb.get_active()

    def on_change(self, cb):
        for c in self.checks.values():
            c.connect("toggled", lambda *_: cb())

    def get_value(self):
        return [n for n, c in self.checks.items() if c.get_active()]

    def set_value(self, names):
        for n, c in self.checks.items():
            c.set_active(n in names)


class PlaceList(Gtk.Box):
    """Pictures of a group, each with the side it goes on ((none) = hidden), with a
    filter when the list is long. Value: {picture: side code or NONE}."""

    def __init__(self, names, sides, columns=2):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.combos = {}
        self.query = ""
        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                max_children_per_line=columns, min_children_per_line=columns,
                                row_spacing=2, column_spacing=12)
        for n in names:
            row = Gtk.Box(spacing=6)
            lab = Gtk.Label(label=n, xalign=0, tooltip_text=n)
            lab.set_ellipsize(Pango.EllipsizeMode.END)
            lab.set_width_chars(16)
            lab.set_max_width_chars(16)
            row.pack_start(lab, True, True, 0)
            cb = Gtk.ComboBoxText()
            cb.append(NONE, NONE)
            for code, label in sides.items():
                cb.append(code, label)
            cb.set_active_id(NONE)
            row.pack_start(cb, False, False, 0)
            row.name = n
            self.combos[n] = cb
            self.flow.add(row)
        bar = Gtk.Box(spacing=6)
        if len(names) > 8:
            search = Gtk.SearchEntry(placeholder_text="Filter…", hexpand=True)
            search.connect("search-changed", self._on_search)
            bar.pack_start(search, True, True, 0)
            self.flow.set_filter_func(self._filter)
        b = Gtk.Button(label="Hide all")
        b.connect("clicked", lambda *_: self.set_value({}))
        bar.pack_end(b, False, False, 0)
        self.pack_start(bar, False, False, 0)
        if len(names) > 16:
            sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            sc.set_size_request(-1, 260)
            sc.add(self.flow)
            self.pack_start(sc, True, True, 0)
        else:
            self.pack_start(self.flow, False, False, 0)

    def _on_search(self, entry):
        self.query = entry.get_text().lower()
        self.flow.invalidate_filter()

    def _filter(self, child, *_):
        n = child.get_child().name
        return (not self.query or self.query in n.lower()
                or self.combos[n].get_active_id() != NONE)

    def on_change(self, cb):
        for c in self.combos.values():
            c.connect("changed", lambda *_: cb())

    def get_value(self):
        return {n: c.get_active_id() or NONE for n, c in self.combos.items()}

    def set_value(self, v):
        for n, c in self.combos.items():
            if not c.set_active_id(v.get(n, NONE)):  # unknown side: hidden
                c.set_active_id(NONE)


class HueLayers(Gtk.Box):
    """A Hue control per layer or group of layers (one shift for all of them), with a
    small picture of them in the new colours. Value: {layer: hue}."""

    def __init__(self, items, missing=()):
        """items: [([layer, ...], thumb image or None)]; missing: controls whose layers
        are not in the template (a note instead)."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.ctrls = []  # [(layers, HueControl)]
        grid = Gtk.Grid(column_spacing=10, row_spacing=6)
        for r, (ns, thumb) in enumerate(items):
            names = ", ".join(ns)
            lab = Gtk.Label(label=names, xalign=0)
            grid.attach(lab, 0, r, 1, 1)
            h = HueControl(tooltip=f"Shifts the colours of {names} (all by the same amount) "
                                   "like GIMP's Hue-Saturation tool (Hue slider). 0 = as in "
                                   "the template. The picture shows the result.", thumb=thumb)
            grid.attach(h, 1, r, 1, 1)
            self.ctrls.append((ns, h))
        self.pack_start(grid, False, False, 0)
        for key in missing:
            note = Gtk.Label(xalign=0, wrap=True)
            note.set_markup(f"<span foreground='{DIM}'>'{GLib.markup_escape_text(key)}' is "
                            "not in the template: save the .xcf with it, then Reload.</span>")
            self.pack_start(note, False, False, 0)

    def on_change(self, cb):
        for _, h in self.ctrls:
            h.on_change(cb)

    def get_value(self):
        return {n: h.get_value() for ns, h in self.ctrls for n in ns}

    def set_value(self, v):
        for ns, h in self.ctrls:
            h.set_value(next((v[n] for n in ns if n in v), 0))


def clean_name(text):
    """A piece of a file name: one line, without the characters Windows refuses (and
    the invisible word joiners some layer names have)."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f⁠​]+', " ", str(text))
    return re.sub(r"\s+", " ", text).strip(" .")


def next_numbered(path):
    """path with "_<n>" added before the extension: one more than the highest n of the
    files "<name>_<n>.<any extension>" already in its folder (1 if there are none)."""
    folder, name = os.path.split(path)
    base, ext = os.path.splitext(name)
    pat = re.compile(re.escape(base) + r"_(\d+)\.\w+$", re.IGNORECASE)
    try:
        files = os.listdir(folder)
    except OSError:
        files = []
    used = [int(m.group(1)) for m in map(pat.match, files) if m]
    return os.path.join(folder, f"{base}_{max(used, default=0) + 1}{ext}")


def frame(parent, title, advanced=False):
    grid = Gtk.Grid(column_spacing=8, row_spacing=6, margin=8)
    if advanced:
        box = Gtk.Expander()
        box.set_label_widget(Gtk.Label(label=f"{title}  (click to open)"))
    else:
        box = Gtk.Frame(label=f" {title} ")
        box.get_label_widget().set_markup(f"<b> {GLib.markup_escape_text(title)} </b>")
    box.add(grid)
    parent.pack_start(box, False, False, 0)
    return grid


# --------------------------------------------------------------- tab base
class TemplateTab(Gtk.Paned):
    def __init__(self, app, stem, profile):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.app, self.stem, self.profile = app, stem, profile
        self.xcf = eng.template_path(stem)
        self.cat = None
        self.loading = False  # suppress auto-updates while filling the form
        self._plan = ([], ["The template is not loaded yet."])

        form_scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        form_scroll.set_size_request(660, -1)
        self.form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=4)
        form_scroll.add(self.form)
        self.pack1(form_scroll, False, False)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.form.pack_start(self.body, False, False, 0)
        self.warn_label = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.form.pack_start(self.warn_label, False, False, 0)

        nb = Gtk.Notebook()
        self.pack2(nb, True, False)
        self.preview = Gtk.Image()
        prev_scroll = Gtk.ScrolledWindow()
        prev_scroll.add(self.preview)
        nb.append_page(prev_scroll, Gtk.Label(label="Preview"))
        self.check_view = Gtk.TextView(editable=False, monospace=True, left_margin=8,
                                       top_margin=8)
        self.check_view.get_style_context().add_class("tg-check")
        check_scroll = Gtk.ScrolledWindow()
        check_scroll.add(self.check_view)
        nb.append_page(check_scroll, Gtk.Label(label="Check (what will change)"))
        buf = self.check_view.get_buffer()
        buf.create_tag("warn", foreground=RED, weight=Pango.Weight.BOLD)
        buf.create_tag("head", weight=Pango.Weight.BOLD, scale=1.15, foreground="#ecc985")
        self.notebook = nb
        self._build_youtube(nb)
        self.build_form()

    # -- YouTube description page
    def _build_youtube(self, nb):
        self._yt_items = None
        self._yt_pending = {}
        if not self.profile.get("description"):
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=8)
        bar = Gtk.Box(spacing=6)
        bar.pack_start(Gtk.Label(
            label="Label and #tags of what is chosen, kept in descriptions.json "
                  "(blank tags: #label). Saved next to the image on Generate.",
            xalign=0, wrap=True, max_width_chars=30), True, True, 0)
        b = Gtk.Button(label="Open descriptions.json")
        b.set_tooltip_text("Edit every name, and each template's layout "
                           "({teams} {bosses} {characters} {tags} {name} {date} {week} "
                           "{version} {round}; Memorial Arena also {chapters}; "
                           "HSR Starward also {mode} {mode_tags})")
        b.connect("clicked", lambda *_: os.path.isfile(yd.JSON_FILE)
                  and os.startfile(yd.JSON_FILE))
        bar.pack_end(b, False, False, 0)
        b = Gtk.Button(label="Copy description")
        b.get_style_context().add_class("tg-primary")
        b.connect("clicked", self._yt_copy)
        bar.pack_end(b, False, False, 0)
        box.pack_start(bar, False, False, 0)
        # {version} / {round} / {king}... of the layout (kept per game)
        self._yt_value_keys = None
        self._yt_value_entries = {}
        self.yt_values = Gtk.Box(spacing=6)
        box.pack_start(self.yt_values, False, False, 0)
        self.yt_grid = Gtk.Grid(column_spacing=8, row_spacing=4)
        box.pack_start(self.yt_grid, False, False, 0)
        self.yt_view = Gtk.TextView(editable=False, monospace=True, left_margin=8,
                                    top_margin=8, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.yt_view.get_style_context().add_class("tg-check")
        box.pack_start(self.yt_view, True, True, 0)
        # fit the panel's width (no sideways scrolling that cuts the buttons off)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.add(box)
        nb.append_page(scroll, Gtk.Label(label="YouTube description"))

    def _yt_rows(self, items):
        for child in self.yt_grid.get_children():
            self.yt_grid.remove(child)
        game = self.profile["description"]["game"]
        data = yd.load()
        # Memorial Arena ({chapters}): each character's own name ("HLE" -> "Elysia")
        names = bool(self.profile["description"].get("fights"))
        heads = ("", "Name", "Label") + (("Character name",) if names else ()) + ("Tags",)
        for col, head in enumerate(heads):
            lab = Gtk.Label(xalign=0)
            lab.set_markup(f"<b>{head}</b>")
            self.yt_grid.attach(lab, col, 0, 1, 1)
        for row, (group, key) in enumerate(items, start=1):
            e = data.get(game, {}).get(group, {}).get(yd.find(data, game, group, key) or key, {})
            self.yt_grid.attach(Gtk.Label(label=group[:-1] if group == "Bosses"
                                          else "Character", xalign=0), 0, row, 1, 1)
            self.yt_grid.attach(Gtk.Label(label=key, xalign=0), 1, row, 1, 1)
            label = Gtk.Entry(width_chars=16, placeholder_text=key.replace("_", " "))
            label.set_text(e.get("label", ""))
            tags = Gtk.Entry(hexpand=True)
            tags.set_text(e.get("tags", ""))
            tags.set_placeholder_text(yd.default_tags(label.get_text() or
                                                      label.get_placeholder_text()))
            self.yt_grid.attach(label, 2, row, 1, 1)
            name = None
            if names and group == "Characters":
                name = Gtk.Entry(width_chars=16)
                name.set_text(e.get("name", ""))
                name.set_placeholder_text(label.get_text() or label.get_placeholder_text())
                self.yt_grid.attach(name, 3, row, 1, 1)
            self.yt_grid.attach(tags, len(heads) - 1, row, 1, 1)
            for w in (label, tags) + ((name,) if name else ()):
                w.connect("changed", self._yt_edited, group, key, label, tags, name)
        self.yt_grid.show_all()

    def _yt_edited(self, w, group, key, label, tags, name=None):
        tags.set_placeholder_text(yd.default_tags(label.get_text() or
                                                  label.get_placeholder_text()))
        if name:
            name.set_placeholder_text(label.get_text() or label.get_placeholder_text())

        def save():
            yd.set_entry(self.profile["description"]["game"], group, key,
                         label.get_text(), tags.get_text(),
                         name.get_text() if name else None)
        self._yt_later((group, key), save)

    def _yt_later(self, pkey, write):
        """Save half a second after the last key press, then rebuild the description."""
        old = self._yt_pending.pop(pkey, None)
        if old:
            GLib.source_remove(old[0])

        def save():
            self._yt_pending.pop(pkey, None)
            try:
                write()
            except Exception as e:
                self.app.set_status(f"Could not save descriptions.json: {e}", error=True)
            if self.cat:
                self.update_youtube(self.read_form())
            return False
        self._yt_pending[pkey] = (GLib.timeout_add(500, save), save)

    def _yt_value_row(self, free):
        """Entries for {version} / {round}... (kept per game in descriptions.json)."""
        for child in self.yt_values.get_children():
            self.yt_values.remove(child)
        game = self.profile["description"]["game"]
        self._yt_value_entries = {}
        for key, value in free:
            self.yt_values.pack_start(Gtk.Label(label=key.capitalize()), False, False, 0)
            ent = Gtk.Entry(width_chars=self.YT_VALUE_WIDTH.get(key, 6))
            ent.set_text(value)
            ent.connect("changed", lambda w, k=key: self._yt_later(
                ("Values", k), lambda: yd.set_value(game, k, w.get_text())))
            self.yt_values.pack_start(ent, False, False, 0)
            self._yt_value_entries[key] = ent
        self.yt_values.show_all()

    YT_VALUE_WIDTH = {"king": 22, "cycle": 10}  # in characters; the others: 6

    def _yt_value_refresh(self, free):
        """Show a value that changed elsewhere (e.g. Starward's title text gave a new
        week), except in the box being typed in."""
        for key, value in free:
            ent = self._yt_value_entries.get(key)
            if ent and not ent.has_focus() and ent.get_text() != value:
                ent.set_text(value)

    def update_youtube(self, cfg):
        if not self.profile.get("description"):
            return
        try:
            items, _ = yd.chosen(self.profile, cfg)
            if items != self._yt_items:
                self._yt_items = items
                self._yt_rows(items)
            free = yd.free_values(self.stem, self.profile, cfg)
            if [k for k, _ in free] != self._yt_value_keys:
                self._yt_value_keys = [k for k, _ in free]
                self._yt_value_row(free)
            else:
                self._yt_value_refresh(free)
            text = yd.build(self.stem, self.profile, cfg, self.output_path(cfg))
        except Exception:
            text = "Could not build the description:\n" + traceback.format_exc()
        self.yt_view.get_buffer().set_text(text or "")

    def _yt_copy(self, *_):
        buf = self.yt_view.get_buffer()
        text = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clip.set_text(text, -1)
        clip.store()
        self.app.set_status("YouTube description copied.")

    def flush_youtube(self):
        """Save tags still being typed (before Generate)."""
        for _, (src, save) in list(self._yt_pending.items()):
            GLib.source_remove(src)
            save()

    # -- to override
    def build_form(self):
        pass

    def setup(self):
        """Called once the catalog is read (fill choice lists)."""

    def config_from_catalog(self):
        raise NotImplementedError

    def merge(self, cfg):
        raise NotImplementedError

    def read_form(self):
        raise NotImplementedError

    def fill_form(self, cfg):
        raise NotImplementedError

    def plan(self, cfg):
        """Return (errors, actions, warnings)."""
        raise NotImplementedError

    def summary(self, cfg):
        return ""

    def output_stem(self, cfg):
        """Output file name without extension: the profile's "output_name" parts joined
        with "_" (empty parts skipped), else the template's name."""
        rule = self.profile.get("output_name")
        try:
            parts = rule(cfg) if rule else [self.stem]
        except Exception:
            traceback.print_exc()
            parts = [self.stem]
        parts = [clean_name(p) for p in parts]
        return "_".join(p for p in parts if p) or self.stem

    def output_path(self, cfg):
        """Automatic output file: output\\<stem>.png (.jpg with "format": "jpg"),
        overwritten on each Generate; profiles with "numbered" (the thumbnails) get the
        next free _<n> instead."""
        ext = "." + self.profile.get("format", "png")
        out = os.path.join(OUTPUT_DIR, f"{self.output_stem(cfg)}{ext}")
        return next_numbered(out) if self.profile.get("numbered") else out

    # -- shared
    def ensure_loaded(self):
        if self.cat is None and not self.app.busy:
            self.load_template()

    def load_template(self, force=False):
        self.xcf = eng.template_path(self.stem)  # the GIMP folder's copy may appear later
        if self.app.current() is self:
            self.app.path_label.set_text(self.xcf)
        if not os.path.isfile(self.xcf):
            self.app.set_status(f"Template not found: {self.xcf}", error=True)
            return
        data = None if force else eng.load_catalog(self.xcf)
        if data and not eng.catalog_complete(data, self.profile):
            data = None  # read before the template needed more (block shapes, previews)
        if data:
            self._catalog_ready(data)
        else:
            self.app.run_job(f"Reading the layers of {self.stem} in GIMP…",
                             {"mode": "catalog", "xcf": self.xcf,
                              "samples": eng.sample_spec(self.profile),
                              "places": eng.place_spec(self.profile),
                              "thumbs": eng.thumb_spec(self.profile)},
                             lambda res: self._catalog_ready(eng.load_catalog(self.xcf)))

    def _catalog_ready(self, data):
        if not data:
            self.app.set_status("Could not read the template.", error=True)
            return
        self.cat = eng.Catalog(data)
        try:  # every boss / character of the template gets a line in descriptions.json
            yd.add_names(self.profile, yd.catalog_names(self.profile, self.cat))
        except Exception:
            traceback.print_exc()
        self.loading = True
        try:
            self.setup()
        finally:
            self.loading = False
        saved = self.app.settings.get("configs", {}).get(self.stem)
        self.fill_form(self.merge(saved) if saved else self.config_from_catalog())
        n = len(self.cat.by_name)
        note = (f" (not in {eng.SOURCE_DIR}: using the backup copy)"
                if eng.is_backup(self.xcf) else "")
        self.app.set_status(f"{self.profile['title']} loaded: {n} layers{note}. "
                            "Choose what goes where, then Generate.")

    def reset(self):
        if self.cat:
            self.fill_form(self.config_from_catalog())

    def on_form_changed(self):
        if self.loading or not self.cat:
            return
        cfg = self.read_form()
        errs, acts, warns = self.plan(cfg)
        problems = errs + warns
        if problems:
            self.warn_label.set_markup(f"<span foreground='{RED}'><b>⚠ "
                                       + "\n⚠ ".join(GLib.markup_escape_text(p) for p in problems)
                                       + "</b></span>")
        else:
            self.warn_label.set_markup(f"<span foreground='{GREEN}'><b>✔ Everything is in "
                                       "place.</b></span>")
        buf = self.check_view.get_buffer()
        buf.set_text("")
        text = self.summary(cfg)
        if text:
            buf.insert_with_tags_by_name(buf.get_end_iter(), "Choices\n", "head")
            buf.insert(buf.get_end_iter(), text)
        if problems:
            buf.insert_with_tags_by_name(buf.get_end_iter(), "\nProblems\n", "head")
            for p in problems:
                buf.insert_with_tags_by_name(buf.get_end_iter(), f"  ⚠ {p}\n", "warn")
        if acts:
            lines = eng.describe_plan(self.cat, acts)
            buf.insert_with_tags_by_name(buf.get_end_iter(),
                                         f"\nChanges from the saved template ({len(lines)})\n",
                                         "head")
            buf.insert(buf.get_end_iter(), "\n".join("  " + l for l in lines) + "\n")
        # A layer can't be in two places at once: block generation for that.
        self._plan = (acts, errs + [w for w in warns if eng.DUP_WARNING in w])
        if self.app.current() is self:
            self.app.show_output_name(self.output_path(cfg))
        self.update_youtube(cfg)

    def rendered(self, res):
        out = res["output"]
        if self.app.current() is self:  # a numbered name moves on to the next number
            self.app.show_output_name(self.output_path(self.read_form()))
        width = max(480, self.notebook.get_allocated_width() - 24)
        pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(out, width, -1, True)
        self.preview.set_from_pixbuf(pix)
        self.notebook.set_current_page(0)
        real = GdkPixbuf.Pixbuf.get_file_info(out)
        self.app.set_status(f"Saved ({real[1]}×{real[2]}): {out}")


# ------------------------------------------------------------- Abyss tab
class AbyssTab(TemplateTab):
    """Template_Abyss_HD: its own form (rules in template_engine LAYOUT/build_plan)."""

    def _row(self, grid, row, label, widget, col=0):
        grid.attach(Gtk.Label(label=label, xalign=1), col, row, 1, 1)
        grid.attach(widget, col + 1, row, 1, 1)
        if isinstance(widget, Choice):
            widget.on_change(self.on_form_changed)
        elif isinstance(widget, Gtk.Entry):
            widget.connect("changed", lambda *_: self.on_form_changed())
        return widget

    def build_form(self):
        form = self.body
        # Hue controls of profiles.py ("hue" field): filled in setup(), once the
        # template's previews are read
        self.hue = None
        self.hue_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        if self.profile.get("fields", {}).get("hue"):
            g = frame(form, "Colours (Hue)")
            g.attach(self.hue_box, 0, 0, 1, 1)
        g = frame(form, "Boss")
        self.boss_image = self._row(g, 0, "Image", Choice(search=True))
        fit = eng.LAYOUT["boss_name_fit"]
        self.boss_name = self._row(g, 1, "Name", FitTextItem(fit["sizes"], width=24))
        self.boss_name.on_change(self.on_form_changed)
        self.boss_type = self._row(g, 2, "Type", Choice(editable=False))
        self.boss_info1 = self._row(g, 3, "Info line 1", Gtk.Entry(placeholder_text="e.g. FIRE"))
        self.boss_info2 = self._row(g, 4, "Info line 2", Gtk.Entry(placeholder_text="e.g. 591D"))
        box = Gtk.Box(spacing=8)
        self.state_checks = {}
        for s in eng.STATES:
            cb = Gtk.CheckButton(label=s)
            cb.connect("toggled", lambda *_: self.on_form_changed())
            self.state_checks[s] = cb
            box.pack_start(cb, False, False, 0)
        g.attach(Gtk.Label(label="States", xalign=1), 0, 5, 1, 1)
        g.attach(box, 1, 5, 1, 1)

        g = frame(form, "Astral Op / Score")
        self.astral_image = self._row(g, 0, "Astral Op", Choice(search=True))
        self.astral_name = self._row(g, 1, "Name text", Gtk.Entry())
        self.astral_rank = self._row(g, 2, "Rank", Choice(editable=False))
        self.score = self._row(g, 3, "Score", Gtk.Entry())
        self.tiles = self._row(g, 4, "Weapon tiles", Choice(list(eng.WEAPON_TILES), editable=False))

        # Team: one column per position, so you see what goes where.
        g = frame(form, "Team  (one column per position)")
        fields = [("valk", "Valkyrie"), ("weapon", "Weapon"), ("stigmata", "Stigmata"),
                  ("type", "Type"), ("rank", "Rank"), ("atk", "ATK"), ("sync", "Weapon sync")]
        for c, s in enumerate(eng.SLOTS):
            lab = Gtk.Label(xalign=0.5)
            lab.set_markup(f"<b>{eng.SLOT_LABELS[s]} ({s})</b>")
            g.attach(lab, c + 1, 0, 1, 1)
        for r, (key, label) in enumerate(fields, start=1):
            g.attach(Gtk.Label(label=label, xalign=1), 0, r, 1, 1)
        self.slot_w = {}
        for c, s in enumerate(eng.SLOTS):
            w = {
                "valk": Choice(width=12, search=True), "weapon": Choice(width=12, search=True),
                "stigmata": Choice(width=12, search=True), "type": Choice(editable=False),
                "rank": Choice(RANKS, width=12), "atk": Gtk.Entry(width_chars=12),
                "sync": Choice(eng.SYNC_LEVELS, editable=False),
            }
            for r, (key, _) in enumerate(fields, start=1):
                g.attach(w[key], c + 1, r, 1, 1)
                if isinstance(w[key], Choice):
                    w[key].on_change(self.on_form_changed)
                else:
                    w[key].connect("changed", lambda *_: self.on_form_changed())
            w["valk"].on_change(lambda s=s: self.on_valk_changed(s))
            self.slot_w[s] = w
        hint = Gtk.Label(xalign=0, wrap=True)
        hint.set_markup("<small>Choosing a valkyrie selects its matching weapon and "
                        "stigmata. Change them afterwards if needed.</small>")
        g.attach(hint, 0, len(fields) + 1, 4, 1)

    def setup(self):
        cat = self.cat
        none = [NONE]
        self.boss_image.set_items(cat.names("boss"))
        self.boss_type.set_items(cat.types())
        self.astral_image.set_items(cat.names("astral"))
        self.astral_rank.set_items(cat.names("astral_rank"))
        for s in eng.SLOTS:
            w = self.slot_w[s]
            w["valk"].set_items(none + sorted(cat.names("valk"), key=str.lower))
            w["weapon"].set_items(none + sorted(cat.names("weapon"), key=str.lower))
            w["stigmata"].set_items(none + sorted(cat.names("stigmata"), key=str.lower))
            w["type"].set_items(cat.types())
        self._build_hue()

    def _build_hue(self):
        for child in self.hue_box.get_children():
            child.destroy()
        self.hue = None
        f = self.profile.get("fields", {}).get("hue")
        if not f:
            return
        thumbs = self.cat.data.get("thumbs", {})
        items, missing = [], []
        for e in eng.hue_entries(f):
            ns = [n for n in e if n in self.cat.by_name]
            key = eng.thumb_key(e)
            if not ns:
                missing.append(key)
                continue
            p = os.path.join(eng.samples_dir(self.xcf), thumbs[key]) if key in thumbs else None
            items.append((ns, p if p and os.path.isfile(p) else None))
        self.hue = HueLayers(items, missing)
        self.hue.set_hexpand(True)
        self.hue.on_change(self.on_form_changed)
        self.hue_box.pack_start(self.hue, False, False, 0)
        self.hue_box.show_all()

    def config_from_catalog(self):
        return eng.config_from_catalog(self.cat)

    def merge(self, cfg):
        merged = copy.deepcopy(self.config_from_catalog())
        for k, v in cfg.items():
            if isinstance(v, dict) and k in merged:
                for kk, vv in v.items():
                    if isinstance(vv, dict):
                        merged[k].setdefault(kk, {}).update(vv)
                    else:
                        merged[k][kk] = vv
            else:
                merged[k] = v
        # older settings / presets chose a layer of "Boss Name": use that layer's text
        name = merged["boss"].get("name")
        if name == NONE:
            merged["boss"]["name"] = ""
        elif name in self.cat.names("boss_name"):
            merged["boss"]["name"] = self.cat.text(name)
        return merged

    def fill_form(self, cfg):
        self.loading = True
        try:
            b = cfg["boss"]
            self.boss_image.set_value(b["image"])
            self.boss_name.set_value({"text": b["name"], "size": b.get("name_size", "Auto")})
            self.boss_type.set_value(b["type"])
            lines = (b["info"] + "\n").split("\n")
            self.boss_info1.set_text(lines[0])
            self.boss_info2.set_text("\n".join(lines[1:]).strip("\n"))
            for s, cb in self.state_checks.items():
                cb.set_active(s in b["states"])
            a = cfg["astral"]
            self.astral_image.set_value(a["image"])
            self.astral_name.set_text(a["name"])
            self.astral_rank.set_value(a["rank"])
            self.score.set_text(cfg["score"])
            self.tiles.set_value(cfg["weapon_tiles"])
            if self.hue:
                self.hue.set_value(cfg.get("hue") or {})
            for s in eng.SLOTS:
                for k, v in cfg["slots"][s].items():
                    w = self.slot_w[s][k]
                    w.set_text(v) if isinstance(w, Gtk.Entry) else w.set_value(v)
        finally:
            self.loading = False
        self.on_form_changed()

    def read_form(self):
        info = self.boss_info1.get_text()
        if self.boss_info2.get_text():
            info += "\n" + self.boss_info2.get_text()
        cfg = {
            "boss": {"image": self.boss_image.get_value(),
                     "name": self.boss_name.get_value()["text"],
                     "name_size": self.boss_name.get_value()["size"],
                     "type": self.boss_type.get_value(), "info": info,
                     "states": [s for s, cb in self.state_checks.items() if cb.get_active()]},
            "astral": {"image": self.astral_image.get_value(),
                       "name": self.astral_name.get_text(),
                       "rank": self.astral_rank.get_value()},
            "score": self.score.get_text(),
            "weapon_tiles": self.tiles.get_value(),
            "hue": self.hue.get_value() if self.hue else {},
            "slots": {},
        }
        for s in eng.SLOTS:
            cfg["slots"][s] = {k: (w.get_text() if isinstance(w, Gtk.Entry) else w.get_value())
                               for k, w in self.slot_w[s].items()}
        return cfg

    def on_valk_changed(self, s):
        if self.loading or not self.cat:
            return
        valk = self.slot_w[s]["valk"].get_value()
        if valk not in self.cat.by_name:
            return
        code = eng.base_code(valk)
        self.loading = True
        for key in ("weapon", "stigmata"):
            self.slot_w[s][key].set_value(eng.match_code(self.cat, key, code))
        self.loading = False
        self.on_form_changed()

    def plan(self, cfg):
        errs = []
        cat = self.cat
        checks = [("Boss image", cfg["boss"]["image"], "boss"),
                  ("Astral Op", cfg["astral"]["image"], "astral")]
        for s in eng.SLOTS:
            for key in ("valk", "weapon", "stigmata"):
                checks.append((f"{eng.SLOT_LABELS[s]} {key}", cfg["slots"][s][key], key))
        for label, v, key in checks:
            if v != NONE and v not in cat.names(key):
                errs.append(f"{label}: '{v}' is not a layer of group '{eng.GROUPS[key]}'.")
        acts, warns = eng.build_plan(cat, cfg) if not errs else ([], [])
        return errs, acts, warns

    def summary(self, cfg):
        out = ""
        for s in eng.SLOTS:
            sl = cfg["slots"][s]
            out += (f"  {eng.SLOT_LABELS[s]:<7} valkyrie {sl['valk']:<14} type {sl['type']:<5}"
                    f" rank {sl['rank']:<4} ATK {sl['atk']}\n"
                    f"  {'':<7} weapon   {sl['weapon']:<14} sync {sl['sync']:<5}"
                    f" stigmata {sl['stigmata']}\n")
        out += "".join(f"  {n}: hue {h:+d}°\n" for n, h in (cfg.get("hue") or {}).items() if h)
        return out


# ----------------------------------------------------------- profile tabs
class ProfileTab(TemplateTab):
    """Any other template: the form is built from its profile (profiles.py)."""

    def setup(self):
        self.model = eng.Model(self.cat, self.profile)
        for child in self.body.get_children():
            child.destroy()
        self.w = {}
        self.labels = {}
        for sec in self.model.sections:
            self._build_section(sec)
        self.body.show_all()

    def _build_section(self, sec):
        grid = frame(self.body, sec["title"], sec.get("advanced", False))
        slots = sec.get("slots", [""])
        labels = sec.get("slot_labels", {})
        row = 0
        if len(slots) > 1:
            for c, s in enumerate(slots):
                lab = Gtk.Label(xalign=0.5)
                lab.set_markup(f"<b>{GLib.markup_escape_text(labels.get(s, s))}</b>")
                grid.attach(lab, c + 1, 0, 1, 1)
            for r, (fid, label) in enumerate(sec["rows"], start=1):
                grid.attach(Gtk.Label(label=label, xalign=1), 0, r, 1, 1)
                for c, s in enumerate(slots):
                    grid.attach(self._widget(fid, s, narrow=True), c + 1, r, 1, 1)
                    self.labels[(fid, s)] = f"{label} [{labels.get(s, s)}]"
            return
        for fid, label in sec["rows"]:
            w = self._widget(fid, "")
            self.labels[(fid, "")] = label or sec["title"]
            if self.model.fields[fid]["kind"] in ("toggles", "texts", "place", "hue_layers"):
                if label:
                    grid.attach(Gtk.Label(label=label, xalign=0), 0, row, 2, 1)
                    row += 1
                w.set_hexpand(True)
                grid.attach(w, 0, row, 2, 1)
            else:
                grid.attach(Gtk.Label(label=label, xalign=1), 0, row, 1, 1)
                grid.attach(w, 1, row, 1, 1)
            row += 1

    def _multiline(self, name):
        return "\n" in self.cat.text(name)

    def _hue(self, f, layer):
        """(enabled, tooltip, sample image) for the Hue control of a text layer;
        None = no control."""
        if not f.get("hue"):
            return None
        name = self.cat.data.get("samples", {}).get(layer)
        sample = os.path.join(eng.samples_dir(self.xcf), name) if name else None
        if sample and not os.path.isfile(sample):
            sample = None
        target = self.model.hue_target(layer)
        if target is None:
            return (False, "This text is plain black / white: it has no colour (hue) "
                           "to shift.", sample)
        where = "its colour layer" if target != layer else "the text"
        return (True, "Shifts the colour like GIMP's Hue-Saturation tool (Hue slider), "
                      f"applied to {where} '{target}'. 0 = colour of the template. "
                      "The rectangle shows the resulting colour.", sample)

    def _widget(self, fid, slot, narrow=False):
        f = self.model.fields[fid]
        kind = f["kind"]
        width = 12 if narrow else 24
        if kind == "pick":
            w = Choice([NONE] + sorted(f["options"], key=str.lower), width=width,
                       search=True)
        elif kind == "variant":
            opts = self.model.variant_options(fid, slot)
            # pictures (Astral Ops) get the search box; the type icons (6) do not
            w = Choice([NONE] + opts, editable=False, search=len(opts) > 7)
        elif kind == "one_of":
            w = Choice([NONE] + f["options"], editable=len(f["options"]) > 10, width=width)
        elif kind == "text":
            layers = f["layers"].get(slot)
            if not layers:
                return Gtk.Label(label="—")
            w = TextItem(multiline=self._multiline(layers[0]), width=width,
                         hue=self._hue(f, layers[0]), hue_below=narrow)
        elif kind == "fit_text":
            if slot not in f["layers"]:
                return Gtk.Label(label="—")
            w = FitTextItem(f["sizes"], width=width)
        elif kind == "toggles":
            w = ToggleList(f["options"])
        elif kind == "place":
            w = PlaceList(f["options"], {s: f.get("side_labels", eng.SIDE_LABELS).get(s, s)
                                         for s in f["seeds"]})
        elif kind == "hue_layers":
            thumbs = self.cat.data.get("thumbs", {})
            items, missing = [], []
            for key, ns in f["groups"]:
                if not ns:
                    missing.append(key)
                    continue
                p = os.path.join(eng.samples_dir(self.xcf), thumbs[key]) if key in thumbs else None
                items.append((ns, p if p and os.path.isfile(p) else None))
            w = HueLayers(items, missing)
        elif kind == "texts":
            w = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            items = self.w.setdefault(fid, {})
            for n in f["options"]:
                it = TextItem(label=n, toggle=True, multiline=self._multiline(n), width=20,
                              hue=self._hue(f, n))
                it.on_change(self.on_form_changed)
                items[n] = it
                w.pack_start(it, False, False, 0)
            return w
        w.on_change(self.on_form_changed)
        self.w.setdefault(fid, {})[slot] = w
        return w

    def config_from_catalog(self):
        return self.model.config_from_catalog()

    def merge(self, cfg):
        return self.model.merge(cfg)

    def read_form(self):
        cfg = {}
        for fid, f in self.model.fields.items():
            ws = self.w.get(fid)
            if not ws:
                continue
            kind = f["kind"]
            if kind in ("pick", "variant"):
                cfg[fid] = {s: w.get_value() or NONE for s, w in ws.items()}
            elif kind == "one_of":
                cfg[fid] = ws[""].get_value() or NONE
            elif kind in ("toggles", "place", "hue_layers"):
                cfg[fid] = ws[""].get_value()
            else:  # text / texts
                cfg[fid] = {k: w.get_value() for k, w in ws.items()}
        return cfg

    def fill_form(self, cfg):
        self.loading = True
        try:
            for fid, ws in self.w.items():
                v = cfg.get(fid)
                if v is None:
                    continue
                if self.model.fields[fid]["kind"] in ("place", "hue_layers"):
                    ws[""].set_value(v)
                elif isinstance(v, dict):
                    for k, w in ws.items():
                        if k in v:
                            w.set_value(v[k])
                else:
                    ws[""].set_value(v)
        finally:
            self.loading = False
        self.on_form_changed()

    def plan(self, cfg):
        errs = self.model.validate(cfg)
        acts, warns = self.model.build_plan(cfg) if not errs else ([], [])
        return errs, acts, warns

    def summary(self, cfg):
        lines = []
        for (fid, s), label in self.labels.items():
            v = cfg.get(fid)
            f = self.model.fields[fid]
            if f["kind"] == "place" and isinstance(v, dict):
                names = f.get("side_labels", eng.SIDE_LABELS)
                for side in f["seeds"]:
                    shown = [n for n, sd in v.items() if sd == side]
                    lines.append(f"  {f['group']} {names.get(side, side)}: "
                                 + (", ".join(shown) or NONE))
                continue
            if f["kind"] == "hue_layers" and isinstance(v, dict):
                lines += [f"  {n}: hue {h:+d}°" for n, h in v.items() if h]
                continue
            if isinstance(v, dict) and s in v and not isinstance(v[s], dict):
                lines.append(f"  {label}: {v[s]}")
            elif isinstance(v, dict) and s in v:
                hue = v[s].get("hue") or 0
                lines.append(f"  {label}: {v[s]['text']!r}"
                             + (f"  hue {hue:+d}°" if hue else ""))
            elif isinstance(v, str):
                lines.append(f"  {label}: {v}")
            elif isinstance(v, list) and not fid.startswith("_"):
                lines.append(f"  {label}: {', '.join(v) or '(none)'}")
        return "\n".join(lines) + "\n"


# --------------------------------------------------------------------- app
class App(Gtk.Window):
    def __init__(self):
        super().__init__(title="Template Generator")
        apply_theme()
        self.get_style_context().add_class("tg-window")
        self.set_default_size(1600, 960)  # size used when un-maximized
        self.maximize()
        self.connect("destroy", Gtk.main_quit)
        self.busy = False
        self.settings = self._load_settings()

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=10)
        self.add(root)

        # title band
        top = Gtk.Box(spacing=12)
        title = Gtk.Label(label="✦  TEMPLATE GENERATOR", xalign=0)
        title.get_style_context().add_class("tg-title")
        top.pack_start(title, False, False, 0)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        sub = Gtk.Label(label="Pick what goes where, then generate the image", xalign=0)
        sub.get_style_context().add_class("tg-subtitle")
        info.pack_start(sub, False, False, 0)
        self.path_label = Gtk.Label(xalign=0, selectable=True, hexpand=True)
        self.path_label.set_ellipsize(Pango.EllipsizeMode.START)
        self.path_label.get_style_context().add_class("tg-path")
        info.pack_start(self.path_label, False, False, 0)
        top.pack_start(info, True, True, 0)
        b = Gtk.Button(label="Re-read layers", valign=Gtk.Align.CENTER)
        b.set_tooltip_text("Read the layer list again from the .xcf (after you edit it in GIMP)")
        b.connect("clicked", lambda *_: not self.busy and self.current().load_template(force=True))
        top.pack_start(b, False, False, 0)
        root.pack_start(top, False, False, 0)
        rule = Gtk.Box()
        rule.get_style_context().add_class("tg-rule")
        root.pack_start(rule, False, False, 2)

        self.tabs_nb = Gtk.Notebook(scrollable=True)
        self.tabs_nb.get_style_context().add_class("tg-templates")
        self.tabs = []
        for stem in template_stems():
            prof = profiles.profile_for(stem)
            tab = (AbyssTab if prof.get("special") == "abyss" else ProfileTab)(self, stem, prof)
            self.tabs.append(tab)
            self.tabs_nb.append_page(tab, Gtk.Label(label=prof["title"]))
        root.pack_start(self.tabs_nb, True, True, 0)

        # --- bottom bars (act on the open tab)
        bottom = Gtk.Box(spacing=6)
        bottom.get_style_context().add_class("tg-statusbar")
        for label, cb in (("Load preset…", self.on_load_preset),
                          ("Save preset…", self.on_save_preset),
                          ("Reset to template", lambda *_: self.current().reset())):
            b = Gtk.Button(label=label)
            b.connect("clicked", cb)
            bottom.pack_start(b, False, False, 0)
        bottom.pack_start(Gtk.Label(label="   Size:"), False, False, 0)
        self.size_choice = Choice(list(eng.OUTPUT_SIZES), editable=False)
        size = self.settings.get("size")
        self.size_choice.set_value(size if size in eng.OUTPUT_SIZES else "Template size")
        bottom.pack_start(self.size_choice, False, False, 0)
        bottom.pack_start(Gtk.Label(label="Upscaler:"), False, False, 0)
        self.upscaler_choice = Gtk.ComboBoxText()
        for key, label in eng.UPSCALERS.items():
            if key == "ai" and not eng.ai_available():
                label += "  (not installed)"
            self.upscaler_choice.append(key, label)
        self.upscaler_choice.set_active_id(self.settings.get("upscaler") or "gimp")
        self.upscaler_choice.set_tooltip_text("Only used when the size differs from the "
                                              "template's own size")
        bottom.pack_start(self.upscaler_choice, False, False, 0)
        root.pack_start(bottom, False, False, 0)

        bottom2 = Gtk.Box(spacing=6)
        bottom2.pack_start(Gtk.Label(label="Output file:"), False, False, 0)
        self.out_entry = Gtk.Entry(hexpand=True, placeholder_text="automatic name in output\\",
                                   valign=Gtk.Align.CENTER)
        bottom2.pack_start(self.out_entry, True, True, 0)
        self.spinner = Gtk.Spinner()
        bottom2.pack_start(self.spinner, False, False, 0)
        b = Gtk.Button(label="Open output folder", valign=Gtk.Align.CENTER)
        b.connect("clicked", lambda *_: (os.makedirs(OUTPUT_DIR, exist_ok=True),
                                         os.startfile(OUTPUT_DIR)))
        bottom2.pack_start(b, False, False, 0)
        self.gen_btn = Gtk.Button(label="  Generate image  ")
        self.gen_btn.get_style_context().add_class("tg-primary")
        self.gen_btn.connect("clicked", self.on_generate)
        bottom2.pack_start(self.gen_btn, False, False, 0)
        root.pack_start(bottom2, False, False, 0)
        self.status = Gtk.Label(xalign=0, selectable=True)
        self.status.get_style_context().add_class("tg-status")
        root.pack_start(self.status, False, False, 0)

        self.show_all()
        self.tabs_nb.connect("switch-page", lambda nb, page, i: GLib.idle_add(self._on_tab))
        stems = [t.stem for t in self.tabs]
        last = self.settings.get("tab")
        self.tabs_nb.set_current_page(stems.index(last) if last in stems else 0)
        GLib.idle_add(self._on_tab)

    def current(self):
        return self.tabs[self.tabs_nb.get_current_page()]

    def _on_tab(self):
        if not self.tabs:
            self.set_status("No .xcf template in this folder.", error=True)
            return False
        tab = self.current()
        self.path_label.set_text(tab.xcf)
        if self.settings.get("tab") != tab.stem:
            self.settings["tab"] = tab.stem
            self._save_settings()
        tab.ensure_loaded()
        self.show_output_name(tab.output_path(tab.read_form()) if tab.cat else None)
        return False

    def show_output_name(self, path):
        """The automatic output name, shown greyed in the empty Output file box."""
        self.out_entry.set_placeholder_text(
            f"automatic: output\\{os.path.basename(path)}" if path
            else "automatic name in output\\")

    # ----------------------------------------------------------- actions
    def on_generate(self, *_):
        tab = self.current()
        if not tab.cat or self.busy:
            return
        tab.flush_youtube()
        tab.on_form_changed()
        acts, errs = tab._plan
        if errs:
            self.set_status("Fix the problems in red first.", error=True)
            return
        cfg = tab.read_form()
        out = self.out_entry.get_text().strip()
        if not out:
            out = tab.output_path(cfg)  # overwrites, except numbered (thumbnail) names
        elif not os.path.isabs(out):
            out = os.path.join(OUTPUT_DIR, out)
        if not os.path.splitext(out)[1]:
            out += ".png"
        os.makedirs(os.path.dirname(out), exist_ok=True)
        size_label = self.size_choice.get_value()
        size = eng.OUTPUT_SIZES.get(size_label)
        if size and (size[0], size[1]) == (tab.cat.data["width"], tab.cat.data["height"]):
            size = None
        upscaler = self.upscaler_choice.get_active_id() or "gimp"
        if size and upscaler == "ai" and not eng.ai_available():
            self.set_status("The AI upscaler is not installed: choose GIMP, or install "
                            "Real-ESRGAN in tools\\realesrgan.", error=True)
            return
        self.settings.setdefault("configs", {})[tab.stem] = cfg
        self.settings.update(size=size_label, upscaler=upscaler)
        self._save_settings()
        xcf = tab.xcf

        def rendered(res):
            try:  # the YouTube description, next to the image
                txt = yd.write(tab.stem, tab.profile, cfg, res.get("output") or out)
            except Exception:
                traceback.print_exc()
                txt = None
            tab.rendered(res)
            tab.update_youtube(tab.read_form())  # a numbered name moved on
            extra = [os.path.basename(p) for p in (res.get("jpg"), txt) if p]
            if extra:
                self.set_status(self.status.get_text() + "  +  " + "  +  ".join(extra))
        # a .jpg is made from a .png render (GIMP's JPEG export needs settings and
        # does not take transparency); "also_jpg" profiles keep the .png and add a .jpg
        want_jpg = os.path.splitext(out)[1].lower() in (".jpg", ".jpeg")
        extra_jpg = bool(tab.profile.get("also_jpg")) and not want_jpg

        def work(progress):
            png = out + ".tmp.png" if want_jpg else out
            res = eng.render(xcf, acts, png, size, upscaler, progress)
            done = res.get("output") or png
            if want_jpg:
                eng.save_jpg(done, out)
                os.remove(done)
                res["output"] = out
            elif extra_jpg:
                res["jpg"] = eng.save_jpg(done, os.path.splitext(done)[0] + ".jpg")
            return res
        self.run_job("Generating…", None, rendered, func=work)

    def run_job(self, message, job, on_ok, func=None):
        self.busy = True
        self.gen_btn.set_sensitive(False)
        self.spinner.start()
        self.set_status(message)
        progress = lambda msg: GLib.idle_add(self.set_status, msg)

        def work():
            try:
                res = func(progress) if func else eng.run_gimp(job)
            except Exception:
                res = {"ok": False, "error": traceback.format_exc()}
            GLib.idle_add(done, res)

        def done(res):
            self.busy = False
            self.gen_btn.set_sensitive(True)
            self.spinner.stop()
            if res.get("ok"):
                on_ok(res)
            else:
                self.set_status("GIMP error (details below)", error=True)
                self.error_dialog(res.get("error", "unknown error"))
            self.current().ensure_loaded()  # a tab opened while GIMP was busy
            return False
        threading.Thread(target=work, daemon=True).start()

    def _presets_dir(self):
        d = os.path.join(PRESETS_DIR, self.current().stem)
        os.makedirs(d, exist_ok=True)
        return d

    def on_save_preset(self, *_):
        tab = self.current()
        if not tab.cat:
            return
        d = Gtk.FileChooserDialog(title=f"Save preset ({tab.profile['title']})", parent=self,
                                  action=Gtk.FileChooserAction.SAVE)
        d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Save", Gtk.ResponseType.OK)
        d.set_current_folder(self._presets_dir())
        d.set_current_name("preset.json")
        d.set_do_overwrite_confirmation(True)
        if d.run() == Gtk.ResponseType.OK:
            path = d.get_filename()
            if not path.lower().endswith(".json"):
                path += ".json"
            with open(path, "w", encoding="utf-8") as f:
                json.dump(tab.read_form(), f, indent=2, ensure_ascii=False)
            self.set_status(f"Preset saved: {path}")
        d.destroy()

    def on_load_preset(self, *_):
        tab = self.current()
        if not tab.cat:
            return
        d = Gtk.FileChooserDialog(title=f"Load preset ({tab.profile['title']})", parent=self,
                                  action=Gtk.FileChooserAction.OPEN)
        d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open", Gtk.ResponseType.OK)
        d.set_current_folder(self._presets_dir())
        if d.run() == Gtk.ResponseType.OK:
            try:
                with open(d.get_filename(), encoding="utf-8") as f:
                    tab.fill_form(tab.merge(json.load(f)))
                self.set_status(f"Preset loaded: {d.get_filename()}")
            except Exception as e:
                self.error_dialog(f"Could not load preset:\n{e}")
        d.destroy()

    # ------------------------------------------------------------ utils
    def set_status(self, text, error=False):
        color = RED if error else DIM
        self.status.set_markup(f"<span foreground='{color}'>{GLib.markup_escape_text(text)}</span>")

    def error_dialog(self, text):
        d = Gtk.MessageDialog(parent=self, message_type=Gtk.MessageType.ERROR,
                              buttons=Gtk.ButtonsType.OK, text="Something went wrong")
        d.format_secondary_text(text[-2500:])
        d.run()
        d.destroy()

    def _load_settings(self):
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                s = json.load(f)
        except Exception:
            return {}
        if "last_config" in s:  # settings from the single-template version
            xcf = os.path.splitext(os.path.basename(s.pop("xcf", "") or ""))[0]
            s.setdefault("configs", {})[xcf or "Template_Abyss_HD"] = s.pop("last_config")
        s.pop("xcf", None)
        return s

    def _save_settings(self):
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=1, ensure_ascii=False)


def set_app_identity():
    """Own taskbar button and icon, instead of being grouped as GIMP's Python."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass
    if os.path.isfile(ICON_FILE):
        try:
            Gtk.Window.set_default_icon_from_file(ICON_FILE)  # every window and dialog
        except GLib.Error:
            pass


if __name__ == "__main__":
    set_app_identity()
    App()
    Gtk.main()
