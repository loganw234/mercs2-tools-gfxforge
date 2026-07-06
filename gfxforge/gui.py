"""A minimal tkinter canvas editor for laying out boxes and text visually, then
exporting a .gfx via gfxforge.Movie. Stdlib-only. Behaviour/AVM1 is authored in
code (see gfxforge.avm1); this GUI covers the "very basic visual creation" case.

Run:  python -m gfxforge.gui
"""
import tkinter as tk
from tkinter import colorchooser, simpledialog, filedialog, messagebox

from .movie import Movie

SCALE = 2  # on-screen pixels per movie pixel, so small stages are workable


def _hex(rgb):
    return "#%02x%02x%02x" % (rgb[0], rgb[1], rgb[2])


class Editor:
    def __init__(self, root):
        self.root = root
        root.title("gfxforge — GFX layout editor")

        self.stage_w = 380
        self.stage_h = 150
        self.movie_name = "movie"
        self.bg = (22, 24, 28)
        self.color = (232, 140, 24)   # current draw color
        self.items = []               # dicts: kind, x, y, w, h, color, text, size
        self.selected = None
        self.mode = "select"
        self._drag = None             # transient drag state

        # toolbar
        bar = tk.Frame(root)
        bar.pack(side=tk.TOP, fill=tk.X)
        self._tool_buttons = {}
        for label, mode in (("Select", "select"), ("Box", "box"), ("Text", "text"), ("Button", "button")):
            b = tk.Button(bar, text=label, width=7, command=lambda m=mode: self.set_mode(m))
            b.pack(side=tk.LEFT, padx=1, pady=2)
            self._tool_buttons[mode] = b
        tk.Button(bar, text="Color…", command=self.pick_color).pack(side=tk.LEFT, padx=1)
        self.swatch = tk.Label(bar, width=3, bg=_hex(self.color), relief=tk.SUNKEN)
        self.swatch.pack(side=tk.LEFT, padx=2)
        tk.Button(bar, text="Delete", command=self.delete_selected).pack(side=tk.LEFT, padx=1)
        tk.Button(bar, text="Stage…", command=self.edit_stage).pack(side=tk.LEFT, padx=6)
        tk.Button(bar, text="BG…", command=self.pick_bg).pack(side=tk.LEFT, padx=1)
        tk.Button(bar, text="Export .gfx", command=self.export).pack(side=tk.RIGHT, padx=4)

        # canvas
        self.canvas = tk.Canvas(root, background="#101216", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Double-Button-1>", self.on_double)

        self.status = tk.Label(root, anchor=tk.W, relief=tk.SUNKEN)
        self.status.pack(side=tk.BOTTOM, fill=tk.X)

        self.set_mode("box")
        self.resize_canvas()
        self.redraw()

    # -- helpers ------------------------------------------------------------

    def set_mode(self, mode):
        self.mode = mode
        for m, b in self._tool_buttons.items():
            b.config(relief=(tk.SUNKEN if m == mode else tk.RAISED))
        self.set_status()

    def set_status(self, extra=""):
        self.status.config(text="  stage %dx%d '%s'   mode:%s   items:%d   %s"
                           % (self.stage_w, self.stage_h, self.movie_name, self.mode, len(self.items), extra))

    def resize_canvas(self):
        self.canvas.config(width=self.stage_w * SCALE, height=self.stage_h * SCALE)

    def hit(self, x, y):
        for it in reversed(self.items):           # topmost first
            if it["x"] <= x <= it["x"] + it["w"] and it["y"] <= y <= it["y"] + it["h"]:
                return it
        return None

    # -- drawing ------------------------------------------------------------

    def redraw(self):
        c = self.canvas
        c.delete("all")
        c.create_rectangle(0, 0, self.stage_w * SCALE, self.stage_h * SCALE,
                           fill=_hex(self.bg), outline="#3a3f47")
        for it in self.items:
            x, y, w, h = it["x"] * SCALE, it["y"] * SCALE, it["w"] * SCALE, it["h"] * SCALE
            if it["kind"] == "box":
                c.create_rectangle(x, y, x + w, y + h, fill=_hex(it["color"]), outline="")
            elif it["kind"] == "button":
                c.create_rectangle(x, y, x + w, y + h, fill=_hex(it["color"]), outline="#8fa0b4")
                c.create_text(x + w / 2, y + h / 2, text=it.get("label", "Button"),
                             fill="#ffffff", font=("Arial", max(6, int(13 * SCALE * 0.9)), "bold"))
            else:
                c.create_text(x + 2, y + 1, text=it["text"], anchor=tk.NW,
                             fill=_hex(it["color"]), font=("Arial", max(6, int(it["size"] * SCALE * 0.9)), "bold"))
            if it is self.selected:
                c.create_rectangle(x, y, x + w, y + h, outline="#59d0ff", dash=(3, 2))
        self.set_status()

    # -- mouse --------------------------------------------------------------

    def on_press(self, e):
        x, y = e.x / SCALE, e.y / SCALE
        if self.mode in ("box", "button"):
            it = {"kind": self.mode, "x": x, "y": y, "w": 1, "h": 1, "color": self.color}
            if self.mode == "button":
                it.update(label="Button", event="click")
            self.items.append(it)
            self.selected = it
            self._drag = ("create", x, y)
        elif self.mode == "text":
            s = simpledialog.askstring("Text", "Text content:", parent=self.root)
            if s:
                self.items.append({"kind": "text", "x": x, "y": y, "w": max(20, len(s) * 8),
                                   "h": 16, "color": self.color, "text": s, "size": 13})
                self.selected = self.items[-1]
            self.redraw()
        else:  # select
            it = self.hit(x, y)
            self.selected = it
            if it:
                self._drag = ("move", x - it["x"], y - it["y"])
        self.redraw()

    def on_drag(self, e):
        if not self._drag:
            return
        x, y = e.x / SCALE, e.y / SCALE
        kind = self._drag[0]
        if kind == "create":
            sx, sy = self._drag[1], self._drag[2]
            self.selected["x"], self.selected["y"] = min(sx, x), min(sy, y)
            self.selected["w"], self.selected["h"] = abs(x - sx), abs(y - sy)
        elif kind == "move" and self.selected:
            self.selected["x"], self.selected["y"] = x - self._drag[1], y - self._drag[2]
        self.redraw()

    def on_release(self, e):
        if self._drag and self._drag[0] == "create":
            it = self.selected
            if it["w"] < 2 or it["h"] < 2:               # discard stray click
                self.items.remove(it)
                self.selected = None
            elif it["kind"] == "button":                 # ask for label + event
                lbl = simpledialog.askstring("Button", "Label:", initialvalue="Button", parent=self.root)
                ev = simpledialog.askstring("Button", "fscommand event name:", initialvalue="click", parent=self.root)
                if lbl is not None:
                    it["label"] = lbl
                if ev:
                    it["event"] = ev
        self._drag = None
        self.redraw()

    def on_double(self, e):
        it = self.hit(e.x / SCALE, e.y / SCALE)
        if it and it["kind"] == "text":
            s = simpledialog.askstring("Edit text", "Text content:", initialvalue=it["text"], parent=self.root)
            if s is not None:
                it["text"] = s
                it["w"] = max(20, len(s) * 8)
            self.redraw()

    # -- toolbar actions ----------------------------------------------------

    def pick_color(self):
        rgb, _ = colorchooser.askcolor(_hex(self.color), parent=self.root)
        if rgb:
            self.color = tuple(int(v) for v in rgb)
            self.swatch.config(bg=_hex(self.color))
            if self.selected:
                self.selected["color"] = self.color
                self.redraw()

    def pick_bg(self):
        rgb, _ = colorchooser.askcolor(_hex(self.bg), parent=self.root)
        if rgb:
            self.bg = tuple(int(v) for v in rgb)
            self.redraw()

    def delete_selected(self):
        if self.selected in self.items:
            self.items.remove(self.selected)
            self.selected = None
            self.redraw()

    def edit_stage(self):
        w = simpledialog.askinteger("Stage", "Width (px):", initialvalue=self.stage_w, parent=self.root)
        h = simpledialog.askinteger("Stage", "Height (px):", initialvalue=self.stage_h, parent=self.root)
        nm = simpledialog.askstring("Stage", "Asset name:", initialvalue=self.movie_name, parent=self.root)
        if w:
            self.stage_w = w
        if h:
            self.stage_h = h
        if nm:
            self.movie_name = nm
        self.resize_canvas()
        self.redraw()

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".gfx",
                                            initialfile=self.movie_name + ".gfx",
                                            filetypes=[("GFX movie", "*.gfx")], parent=self.root)
        if not path:
            return
        m = Movie(self.stage_w, self.stage_h, name=self.movie_name, background=self.bg)
        for it in self.items:
            if it["kind"] == "box":
                m.rect(it["x"], it["y"], it["w"], it["h"], fill=it["color"])
            elif it["kind"] == "button":
                m.button(it["x"], it["y"], it["w"], it["h"], it["event"], label=it["label"], fill=it["color"])
            else:
                m.text(it["x"], it["y"], it["text"], size=it["size"], color=it["color"])
        try:
            n = m.save(path)
        except Exception as exc:                       # pragma: no cover
            messagebox.showerror("Export failed", str(exc), parent=self.root)
            return
        messagebox.showinfo("Exported",
                            "Wrote %s (%d bytes).\n\nInject it as movie asset '%s' with your WAD tool,\n"
                            "e.g.  gfx_tool new --name %s --movie %s"
                            % (path, n, self.movie_name, self.movie_name, path), parent=self.root)


def main():
    root = tk.Tk()
    Editor(root)
    root.mainloop()


if __name__ == "__main__":
    main()
