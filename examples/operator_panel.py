"""Rebuild the 'OPERATOR STATUS' proof-of-concept panel entirely through the
gfxforge API — layered shapes, imported-font text (one field bound to a variable),
and AVM1 behaviour with a host callback and an fscommand event back out.

    python examples/operator_panel.py           # -> hudpanel.gfx

Then inject it as movie asset 'hudpanel' with your WAD tool and drive it from Lua:
    widget:CallActionScriptCallback("SetHealth", {"92%"})   -- updates HEALTH, fscommands "echo" back
    widget:CallActionScriptCallback("SetStatus", {"rx 92%"}) -- updates the LINK field
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # run from a clone w/o install
from gfxforge import Movie, avm1

AMBER = (255, 196, 72)
LIGHT = (228, 232, 236)
DARK = (25, 25, 25)
GREY = (150, 160, 172)
CYAN = (90, 210, 220)

m = Movie(380, 150, fps=30, name="hudpanel", background=(22, 24, 28))

# layered vector chrome
m.rect(0, 0, 380, 150, fill=(22, 24, 28))          # body
m.rect(0, 0, 380, 30, fill=(232, 140, 24))         # header bar
m.rect(0, 30, 380, 3, fill=(255, 196, 72))         # accent line
m.rect(0, 33, 5, 117, fill=(232, 140, 24))         # left stripe
m.rect(14, 120, 352, 18, fill=(44, 48, 54))        # bar track

# text: labels + two dynamic fields (HEALTH driven in, LINK echoed back)
m.text(14, 6, "OPERATOR STATUS", size=15, color=DARK)
m.text(16, 38, "HEALTH", size=13, color=LIGHT)
m.text(250, 38, "--", size=13, color=AMBER, var="hp_val", width=116)
m.text(16, 60, "AMMO", size=13, color=LIGHT)
m.text(250, 60, "240", size=13, color=AMBER, width=116)
m.text(16, 82, "LINK", size=13, color=LIGHT)
m.text(250, 82, "...", size=13, color=CYAN, var="evt_val", width=116)
m.text(16, 102, "SYNC LEVEL", size=12, color=GREY)

# behaviour: SetHealth(n) updates the field AND fscommands "echo" to the host;
# SetStatus(s) updates the LINK field.
script = (avm1.Script()
          .set("hp_val", "--")
          .set("evt_val", "...")
          .function("SetHealth", ["n"],
                    avm1.set_root("hp_val", avm1.var("n")) + avm1.fscommand("echo", avm1.var("n")))
          .function("SetStatus", ["s"],
                    avm1.set_root("evt_val", avm1.var("s"))))
m.script(script)

out = os.path.join(os.path.dirname(__file__), "hudpanel.gfx")
print("wrote %s (%d bytes)" % (out, m.save(out)))
