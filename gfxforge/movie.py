"""The ergonomic authoring API. A Movie collects rectangles, text, buttons and
(optionally) a selectable menu, plus AVM1 behaviour, then emits a ready-to-inject
.gfx. This is what the GUI drives and what most users import.

Items paint in the order added (later on top). Character ids and depths are
assigned automatically at build time."""
from . import swf, avm1
from ._bitio import encode_matrix, px


def _rgba(c):
    return (c[0], c[1], c[2], c[3]) if len(c) > 3 else (c[0], c[1], c[2], 255)


class Movie:
    """A single-frame GFX movie. Coordinates/sizes in pixels, origin top-left.

    Text (and button labels) need a host-provided font (default: the Mercs2
    shared '_normal_Font'); set font_name/font_url for another host.
    """

    FONT_ID = 1  # imported font's character id; content ids start above it

    def __init__(self, width, height, fps=30, name="movie", background=(0, 0, 0),
                 font_name="_normal_Font", font_url="_normal_Font.swf"):
        self.width = width
        self.height = height
        self.fps = fps
        self.name = name
        self.background = background
        self.font_name = font_name
        self.font_url = font_url
        self._items = []            # ordered list of dicts (kind + fields)
        self._script = bytearray()  # AVM1 body, no trailing End
        self._needs_font = False

    # -- content ------------------------------------------------------------

    def rect(self, x, y, w, h, fill=(255, 255, 255)):
        """A solid filled rectangle."""
        self._items.append({"kind": "rect", "x": x, "y": y, "w": w, "h": h, "fill": _rgba(fill)})
        return self

    def text(self, x, y, string, size=13, color=(255, 255, 255), var=None, width=None):
        """A text field. Pass var='name' to bind it to a variable (a live readout
        the host/AVM1 can update); otherwise a static label."""
        self._needs_font = True
        w = width if width is not None else max(8, self.width - x - 4)
        self._items.append({"kind": "text", "x": x, "y": y, "w": w, "size": size,
                            "text": string, "color": _rgba(color), "var": var or ""})
        return self

    def button(self, x, y, w, h, event, arg=None, fill=(52, 58, 68), hover=(74, 82, 96),
               label=None, label_color=(235, 238, 242), label_size=13):
        """A clickable button. On click it fires fscommand(event, arg) to the host
        (catch with widget:SetFlashEventHandler(event, cb)). `hover` (or None) is
        the over/down colour. NOTE: whether a HUD widget receives mouse/controller
        input is host-dependent — see README."""
        if label is not None:
            self._needs_font = True
        self._items.append({"kind": "button", "x": x, "y": y, "w": w, "h": h,
                            "event": event, "arg": arg, "fill": _rgba(fill),
                            "hover": _rgba(hover) if hover else None, "label": label,
                            "label_color": _rgba(label_color), "label_size": label_size})
        return self

    def clip(self, name, x, y, w, h, fill=(255, 255, 255)):
        """A named MovieClip wrapping a filled rect — script-addressable, so AVM1
        or the host can move/scale/hide it (a bar via `_xscale`, a cursor via
        `_y`, etc.). Only MovieClips (not raw shapes) can be named and scripted."""
        self._items.append({"kind": "clip", "name": name, "x": x, "y": y, "w": w, "h": h, "color": _rgba(fill)})
        return self

    def menu(self, x, y, options, width=170, row_h=22, gap=2, event="menuClick",
             fill=(40, 44, 52), hover=(66, 72, 84), highlight=(120, 190, 255),
             text_color=(235, 238, 242), text_size=13, highlight_name="sel",
             highlight_width=6):
        """A vertical list of buttons with a built-in movable selection highlight.

        Emits: a highlight bar (a named MovieClip the host can move) behind N
        buttons; each button i fires fscommand(event, i) on click. Adds an AVM1
        `SetSelected(i)` the host calls to move the highlight (e.g. on up/down
        keys). Returns metadata describing how to drive it.

            m.menu(20, 20, ["New Game", "Options", "Quit"])
            # host (Lua): on nav -> CallActionScriptCallback("SetSelected", {i})
            #             on click -> SetFlashEventHandler("menuClick", cb)  (cb gets i)
        """
        self._needs_font = True
        step = row_h + gap
        for i, label in enumerate(options):
            self.button(x, y + i * step, width, row_h, event, arg=i, fill=fill, hover=hover,
                        label=label, label_color=text_color, label_size=text_size)
        # selection marker LAST so it paints on TOP of the opaque buttons: an
        # opaque left-accent bar the host moves down via SetSelected (below).
        self.clip(highlight_name, x, y, highlight_width, row_h, fill=highlight)
        # SetSelected(i): _root.<name>._y = y + i*step   (pixels)
        value = avm1.push(int(y)) + avm1.var("i") + avm1.push(int(step)) + avm1.MULTIPLY + avm1.ADD2
        target = avm1.get_member(avm1.root(), highlight_name)
        body = avm1.set_member(target, "_y", value)
        self._script += avm1.define_function("SetSelected", ["i"], body)
        return {"select_fn": "SetSelected", "event": event, "count": len(options),
                "labels": list(options), "highlight": highlight_name}

    def script(self, script_or_bytes):
        """Attach behaviour: a gfxforge.avm1.Script, or raw AVM1 body bytes."""
        self._script += getattr(script_or_bytes, "body", lambda: bytes(script_or_bytes))()
        return self

    # -- output -------------------------------------------------------------

    def build(self):
        """Assemble the full .gfx byte string."""
        tags = bytearray()
        tags += swf.exporter_info(self.name)
        tags += swf.file_attributes()
        tags += swf.set_background_color(self.background)
        if self._needs_font:
            tags += swf.import_font(self.font_url, self.FONT_ID, self.font_name)

        self._cid = self.FONT_ID
        self._depth = 0
        places = bytearray()
        for it in self._items:
            self._emit_item(it, tags, places)

        tags += places
        if self._script:
            tags += swf.do_action(bytes(self._script) + avm1.END)
        tags += swf.SHOW_FRAME + swf.END
        return swf.build_gfx(self.width, self.height, self.fps, bytes(tags))

    def _next_cid(self):
        self._cid += 1
        return self._cid

    def _next_depth(self):
        self._depth += 1
        return self._depth

    def _emit_item(self, it, tags, places):
        kind = it["kind"]
        if kind == "rect":
            cid = self._next_cid()
            tags += swf.define_shape3(cid, it["x"], it["y"], it["x"] + it["w"], it["y"] + it["h"], it["fill"])
            places += swf.place_object(cid, self._next_depth())

        elif kind == "text":
            cid = self._next_cid()
            tags += swf.define_edittext(cid, it["x"], it["y"], it["x"] + it["w"], it["y"] + it["size"] + 6,
                                        self.FONT_ID, it["size"], it["text"], it["color"], it["var"])
            places += swf.place_object(cid, self._next_depth())

        elif kind == "button":
            x1, y1, x2, y2 = it["x"], it["y"], it["x"] + it["w"], it["y"] + it["h"]
            up = self._next_cid()
            tags += swf.define_shape3(up, x1, y1, x2, y2, it["fill"])
            if it["hover"]:
                ov = self._next_cid()
                tags += swf.define_shape3(ov, x1, y1, x2, y2, it["hover"])
                records = [(swf.BTN_UP | swf.BTN_HIT, up, 1, swf.IDENTITY_MATRIX),
                           (swf.BTN_OVER | swf.BTN_DOWN, ov, 1, swf.IDENTITY_MATRIX)]
            else:
                records = [(swf.BTN_UP | swf.BTN_OVER | swf.BTN_DOWN | swf.BTN_HIT, up, 1, swf.IDENTITY_MATRIX)]
            arg = avm1.push(it["arg"]) if it["arg"] is not None else avm1.push("")
            action = avm1.fscommand(it["event"], arg)
            btn = self._next_cid()
            tags += swf.define_button(btn, records, action)
            places += swf.place_object(btn, self._next_depth())
            if it["label"]:
                lb = self._next_cid()
                ly = y1 + max(0, (it["h"] - it["label_size"]) // 2) - 1
                tags += swf.define_edittext(lb, x1 + 6, ly, x2 - 2, y2, self.FONT_ID,
                                            it["label_size"], it["label"], it["label_color"], "")
                places += swf.place_object(lb, self._next_depth())

        elif kind == "clip":
            hl = self._next_cid()
            tags += swf.define_shape3(hl, 0, 0, it["w"], it["h"], it["color"])
            sprite = self._next_cid()
            control = swf.place_object(hl, 1) + swf.SHOW_FRAME + swf.END
            tags += swf.define_sprite(sprite, control)
            matrix = encode_matrix(px(it["x"]), px(it["y"]))
            places += swf.place_named(sprite, self._next_depth(), it["name"], matrix)

    def save(self, path):
        """Write the .gfx to disk; returns the byte length."""
        data = self.build()
        with open(path, "wb") as f:
            f.write(data)
        return len(data)
