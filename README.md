# gfxforge

Author **Scaleform GFx 2.x** (`.gfx`) movies in **pure Python** — vector shapes,
text, and **AVM1** behaviour — with **no Adobe tools and no external compilers**.
Stdlib-only and MIT-licensed, so the movies you make (and this tool) are free to
redistribute. Built for modding **Mercenaries 2: World in Flames**, but the output
is generic GFx 2.x.

## Why

GFx movies are a SWF tag stream with a `GFx` header. Everything a HUD/UI needs —
boxes, panels, labels, live readouts, and scripting that talks to the host game —
is just bytes we can emit directly. That means no dependency on Adobe Flash,
MTASC (GPL), libming (LGPL), or Scaleform's proprietary `gfxexport`.

## Install

```
pip install -e .
```

No third-party dependencies.

## Quick start

```python
from gfxforge import Movie

m = Movie(380, 150, name="hud", background=(22, 24, 28))
m.rect(0, 0, 380, 30, fill=(232, 140, 24))          # amber header
m.text(14, 6, "OPERATOR STATUS", size=15, color=(25, 25, 25))
m.text(16, 40, "HEALTH", size=13, color=(228, 232, 236))
m.save("hud.gfx")
```

Then inject `hud.gfx` as a movie asset with your WAD tool (for Mercs2:
`gfx_tool new --name hud --movie hud.gfx …`) and show it from Lua with a
`FlashWidget` + `SetSwfFile("hud.gfx")`.

## Visual editor

```
python -m gfxforge.gui
```

A tkinter canvas for laying out boxes and text, then **Export .gfx**. Draw boxes
(Box mode, click-drag), place text (Text mode), recolour, move (Select mode),
and set the stage size — all stdlib.

## Live / scripted text

Text bound to a variable updates when the host sets it. Define AVM1 functions the
host calls, and fire `fscommand` events back out:

```python
from gfxforge import Movie, avm1

m = Movie(200, 40, name="hp")
m.text(4, 4, "--", size=16, color=(255, 196, 72), var="hp_val")   # dynamic field
m.script(avm1.Script().function(
    "SetHealth", ["n"],
    avm1.set_root("hp_val", avm1.var("n")) + avm1.fscommand("echo", avm1.var("n"))))
m.save("hp.gfx")
```

Host side (Mercs2 Lua): `widget:CallActionScriptCallback("SetHealth", {"92%"})`
updates the field; `widget:SetFlashEventHandler("echo", cb)` catches the event.

### Compile AS2 instead of hand-assembling

For real logic, write an AS2 subset and let `compiler` lower it to AVM1 (with
proper precedence and backpatched `if`/`while` jumps):

```python
from gfxforge import Movie, compiler
m = Movie(200, 60, name="hp")
m.text(4, 4, "--", size=16, color=(255, 196, 72), var="hp_val")
m.script(compiler.compile_source('''
    function SetHealth(n) {
        _root.hp_val = n;
        if (n < 25) { fscommand("warn", n); }
    }
'''))
```

Supported: literals, variables, `obj.member` / `obj[key]`, `+ - * / %`,
comparisons, `&& ||`, `! -`, calls, `if/else`, `while`, `function`, `return`.
See `examples/operator_panel.py` (hand-assembled) and `examples/scripted_menu.py`
(compiled) for full programs.

## Buttons & selectable menus

A button fires an `fscommand` event to the host on click:

```python
m.button(20, 90, 120, 24, "quit", label="QUIT")     # host: SetFlashEventHandler("quit", cb)
```

`menu(...)` lays out a vertical list of buttons **with a built-in selection
highlight** — a named MovieClip the host moves via a generated `SetSelected(i)`
function (e.g. on up/down keys), while each item also fires `fscommand(event, i)`
on click:

```python
info = m.menu(20, 20, ["New Game", "Options", "Quit"])
# host (Lua): on nav    -> widget:CallActionScriptCallback("SetSelected", {i})
#             on select -> widget:SetFlashEventHandler("menuClick", cb)   -- cb receives i
```

> **Input caveat:** emitting buttons/menus is fully supported here, but whether a
> given HUD widget actually *receives* mouse/controller input is up to the host
> game's widget system — you route input and/or drive `SetSelected` from the host
> (in Mercs2, via the Lua GUI bridge). The selection *highlight* uses the same
> proven host→movie call path as live text.

## Layers

| Module | Role |
|---|---|
| `gfxforge._bitio` | SWF bitfields, rects, matrices (twips) |
| `gfxforge.swf` | GFX/SWF tag encoders + container (shapes, text, buttons, sprites) |
| `gfxforge.avm1` | AVM1 bytecode assembler + `Script` builder |
| `gfxforge.compiler` | AS2-subset → AVM1 (expressions, `if`/`while`, functions, calls, `fscommand`) |
| `gfxforge.movie` | `Movie` — the ergonomic authoring API |
| `gfxforge.gui` | tkinter layout editor |

## Scope & limits

- **Vector + text + AVM1 scripting**: fully supported, pure Python.
- **Text** imports a host-provided font by name (default `_normal_Font`, the
  Mercs2 shared font); embedding arbitrary fonts is not (yet) supported.
- **Bitmaps**: GFx keeps images as external textures; injecting those is your WAD
  tool's job, not gfxforge's.

## License

MIT. Note this ships none of Adobe/MTASC/libming/Scaleform code.

## Disclaimer

This is an unofficial, non-commercial community fan project. It is **not affiliated with, associated with,
authorized by, endorsed by, or in any way officially connected to Electronic Arts or Pandemic Studios**.
*Mercenaries 2: World in Flames* and all related marks are the property of their respective owners.

This repository contains original code only -- no game assets are redistributed. It requires your own
legally-obtained copy of the game to be of any use.

If a rights holder objects to anything in this repository, contact me and I will comply with a removal
request.
