"""gfxforge — author Scaleform GFx 2.x (.gfx) movies in pure Python.

Shapes, text and AVM1 behaviour, no Adobe tools and no external compilers, so the
output can be injected into GFx-based games (built for Mercenaries 2). The whole
package is stdlib-only and MIT-licensed.

    from gfxforge import Movie
    m = Movie(380, 150, name="hud")
    m.rect(0, 0, 380, 30, fill=(232, 140, 24))
    m.text(14, 6, "HELLO", size=15, color=(25, 25, 25))
    m.save("hud.gfx")

Then inject the .gfx as a movie asset with your WAD tool. For live/dynamic text
and host callbacks, see gfxforge.avm1.
"""
from .movie import Movie
from . import swf, avm1, compiler, verify, _bitio
from .verify import verify_gfx, verify_movie, VerifyError

__version__ = "0.1.0"
__all__ = ["Movie", "swf", "avm1", "compiler", "verify", "verify_gfx", "verify_movie"]
