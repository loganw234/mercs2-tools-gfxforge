# Mercenaries 2 integration — stress test

A paired example that authors a movie with **gfxforge** and drives it live in
*Mercenaries 2: World in Flames*. Together they exercise nearly the whole library.

| File | Role |
|---|---|
| `stress_test.py` | generates `stress.gfx` — shapes, static + dynamic text, an AVM1-scaled bar `clip()`, a `menu()`, and a compiled AS2 program |
| `stress_test.lua` | host script — loads the movie, cycles values on a timer, drives the menu from key input, handles the movie→Lua events |

Both files begin with the **shared contract** (asset name, and the
function/variable/event/clip names they agree on). Change one, change the other.

## Deploy

1. Generate the movie:
   ```
   python stress_test.py                     # -> stress.gfx
   ```
2. Inject it as a WAD asset named `stress` (merging into your existing patch):
   ```
   gfx_tool new --wad "<game>/data/vz.wad" --name stress --movie stress.gfx \
                --merge "<game>/data/vz-patch.wad" --out vz-patch.wad
   copy /Y vz-patch.wad "<game>/data/vz-patch.wad"
   ```
3. Install the host script and bind a key:
   ```
   copy stress_test.lua "<game>/scripts/OnKey/"
   ```
   then add to `<game>/scripts/lua_loader.ini` under `[OnKey]`:
   ```
   stress_test.lua=home
   ```
4. Launch, get in-world, press **Home**. Home again pauses/resumes the value
   cycle; **up/down** move the selection, **enter** chooses.

## What each piece proves

- **HEALTH / AMMO / LINK** updating → variable-bound dynamic text (host→movie).
- **SYNC bar** filling/emptying → an AVM1 function scaling a named `clip` (`_xscale`).
- **Menu highlight** moving with up/down → `menu()`'s generated `SetSelected`,
  called from compiled `Move(d)` (arithmetic + `if` clamping).
- **LINK showing "LOW HP …"** when health dips → the compiled `if (n < 25)` firing
  `fscommand("warn")`, caught by Lua, which writes back via `SetStatus` (round trip).
- **"SEL …" on enter** → `Choose()` → `fscommand("choose", i)` → Lua handler.

Input uses the lua-loader key watch (`Loader.IsKeyDown`), so it works whether or
not native mouse/controller input reaches a HUD widget.
