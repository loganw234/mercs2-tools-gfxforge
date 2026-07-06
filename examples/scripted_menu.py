"""A selectable menu whose navigation logic is written in an AS2 subset and
compiled to AVM1 by gfxforge.compiler — no hand-assembled bytecode.

`menu()` supplies the buttons + a movable highlight + a SetSelected(i) function;
this adds Move(d)/Choose() on top. The host drives it: the lua-loader can watch
keys (Loader.IsKeyDown / Loader.PopKeyEvents, as MasterCheatMenu does) and call:

    widget:CallActionScriptCallback("Move",   { 1 })   -- or {-1} : moves the highlight
    widget:CallActionScriptCallback("Choose", {})       -- fscommands "choose" with the index
    widget:SetFlashEventHandler("choose", cb)            -- cb receives the chosen index

    python examples/scripted_menu.py        # -> scriptedmenu.gfx
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gfxforge import Movie, compiler

OPTIONS = ["New Game", "Options", "Credits", "Quit"]

m = Movie(200, 140, name="scriptedmenu", background=(18, 20, 24))
m.menu(16, 16, OPTIONS, width=168)     # emits buttons + highlight + SetSelected(i)

# navigation authored in AS2, compiled to AVM1 (wraps the generated SetSelected)
m.script(compiler.compile_source('''
    _root.n = COUNT;
    _root.i = 0;
    function Move(d) {
        _root.i = _root.i + d;
        if (_root.i < 0)          { _root.i = _root.n - 1; }
        if (_root.i > _root.n - 1) { _root.i = 0; }
        SetSelected(_root.i);
    }
    function Choose() {
        fscommand("choose", _root.i);
    }
'''.replace("COUNT", str(len(OPTIONS)))))

out = os.path.join(os.path.dirname(__file__), "scriptedmenu.gfx")
print("wrote %s (%d bytes)" % (out, m.save(out)))
