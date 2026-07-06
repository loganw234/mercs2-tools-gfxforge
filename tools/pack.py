#!/usr/bin/env python3
"""Build/verify/deploy a gfxforge movie in one step.

  verify (always):   structural check of the .gfx (tags + AVM1) — no game needed
  --roundtrip:       gfx_tool new + extract + byte-compare (proves it re-injects)
  --deploy:          inject into the game's patch WAD and (optionally) install a
                     paired OnKey Lua + bind a key

Examples:
  # just verify a generated movie
  python tools/pack.py examples/mercs2/stress.gfx --run examples/mercs2/stress_test.py \
         --require-fn SetHealth --require-fn Move

  # verify + round-trip + deploy the stress test into Mercs2
  python tools/pack.py examples/mercs2/stress.gfx --run examples/mercs2/stress_test.py \
         --gfx-tool /path/gfx_tool.exe --base-wad "/game/data/vz.wad" \
         --roundtrip --deploy --name stress --game "/game" --merge \
         --lua examples/mercs2/stress_test.lua --key home
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gfxforge.verify import verify_gfx, VerifyError


def _gfx_tool(tool, *args):
    subprocess.run([tool, *args], check=True, stdout=subprocess.DEVNULL)


def _bind_key(ini_path, lua_name, key):
    """Ensure `lua_name=key` exists under [OnKey] in lua_loader.ini."""
    lines = open(ini_path, encoding="utf-8", errors="replace").read().splitlines()
    if any(ln.strip().lower().startswith(lua_name.lower() + "=") for ln in lines):
        return False
    out = []
    for ln in lines:
        out.append(ln)
        if ln.strip().lower() == "[onkey]":
            out.append("%s=%s" % (lua_name, key))
    open(ini_path, "w", encoding="utf-8").write("\n".join(out) + "\n")
    return True


def main(argv=None):
    p = argparse.ArgumentParser(description="build/verify/deploy a gfxforge .gfx")
    p.add_argument("movie", help="path to the .gfx (written by --run, or existing)")
    p.add_argument("--run", metavar="GEN.py", help="run this generator first (it must write MOVIE)")
    p.add_argument("--require-fn", action="append", default=[], metavar="NAME",
                   help="assert an AVM1 function is defined (repeatable)")
    p.add_argument("--gfx-tool", help="path to gfx_tool(.exe) for round-trip/deploy")
    p.add_argument("--base-wad", help="clean base vz.wad")
    p.add_argument("--roundtrip", action="store_true", help="new+extract+compare via gfx_tool")
    p.add_argument("--deploy", action="store_true", help="inject into the game patch WAD")
    p.add_argument("--name", help="asset name for injection")
    p.add_argument("--game", help="game dir (patch = <game>/data/vz-patch.wad)")
    p.add_argument("--merge", action="store_true", help="merge into the existing deployed patch")
    p.add_argument("--lua", help="also install this OnKey Lua into <game>/scripts/OnKey/")
    p.add_argument("--key", help="bind the installed Lua to this key in lua_loader.ini")
    a = p.parse_args(argv)

    if a.run:
        print("- generate:", a.run)
        subprocess.run([sys.executable, a.run], check=True)

    data = open(a.movie, "rb").read()

    # 1) structural verify (always)
    try:
        s = verify_gfx(data, require={"functions": a.require_fn})
    except VerifyError as e:
        print("[FAIL] VERIFY FAILED:", e)
        return 1
    print("[ok] verify: %d bytes, tags=%s" % (s["bytes"], s["tags"]))
    if s["functions"]:
        print("  functions:", ", ".join(s["functions"]))

    # 2) round-trip through the WAD tool
    if a.roundtrip:
        if not (a.gfx_tool and a.base_wad):
            print("[FAIL] --roundtrip needs --gfx-tool and --base-wad"); return 1
        tmp = tempfile.mkdtemp()
        patch, out = os.path.join(tmp, "p.wad"), os.path.join(tmp, "rt.gfx")
        _gfx_tool(a.gfx_tool, "new", "--wad", a.base_wad, "--name", a.name or "verify",
                  "--movie", a.movie, "--out", patch)
        _gfx_tool(a.gfx_tool, "extract", "--wad", patch, "--name", a.name or "verify", "--out", out)
        ok = open(out, "rb").read() == data
        shutil.rmtree(tmp, ignore_errors=True)
        print("[ok] round-trip identical" if ok else "[FAIL] round-trip DIFFERS")
        if not ok:
            return 1

    # 3) deploy into the game
    if a.deploy:
        if not (a.gfx_tool and a.base_wad and a.name and a.game):
            print("[FAIL] --deploy needs --gfx-tool --base-wad --name --game"); return 1
        patch = os.path.join(a.game, "data", "vz-patch.wad")
        tmp = tempfile.mkdtemp()
        out = os.path.join(tmp, "vz-patch.wad")
        extra = ["--merge", patch] if (a.merge and os.path.exists(patch)) else []
        _gfx_tool(a.gfx_tool, "new", "--wad", a.base_wad, "--name", a.name,
                  "--movie", a.movie, *extra, "--out", out)
        shutil.copyfile(out, patch)
        shutil.rmtree(tmp, ignore_errors=True)
        print("[ok] deployed asset '%s' -> %s" % (a.name, patch))
        if a.lua:
            dst = os.path.join(a.game, "scripts", "OnKey", os.path.basename(a.lua))
            shutil.copyfile(a.lua, dst)
            print("[ok] installed", dst)
            if a.key:
                ini = os.path.join(a.game, "scripts", "lua_loader.ini")
                added = _bind_key(ini, os.path.basename(a.lua), a.key)
                print("[ok] bound %s=%s" % (os.path.basename(a.lua), a.key) if added
                      else "  (key binding already present)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
