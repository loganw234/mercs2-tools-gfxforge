"""Self-tests: build movies that exercise every feature, structurally verify the
output (tags + AVM1), check the compiler's control flow, and confirm malformed
input is rejected. No game or WAD tool needed.

    python tests/test_build.py        # exits 0 on success, 1 on failure
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from gfxforge import Movie, compiler, verify_movie, verify_gfx
from gfxforge.verify import VerifyError


def test_all_features():
    m = Movie(220, 170, name="t")
    m.rect(0, 0, 220, 20, fill=(50, 50, 50))
    m.text(4, 4, "HI", size=12, color=(255, 255, 255))
    m.text(4, 26, "--", size=12, color=(255, 200, 0), var="v")   # dynamic
    m.clip("bar", 4, 44, 100, 8, fill=(0, 200, 0))               # named clip
    m.button(4, 60, 80, 20, "go", label="GO")                   # button
    m.menu(120, 40, ["A", "B", "C"], width=80)                  # 3 buttons + highlight + SetSelected
    m.script(compiler.compile_source(
        'function Set(n) { v = n; if (n < 1) { fscommand("z", n); } }'))
    # 4 DefineButton tags (1 explicit + 3 menu); Set + SetSelected must exist
    s = verify_movie(m, require={"functions": ["Set", "SetSelected"], "min_tags": {7: 4}})
    assert "Set" in s["functions"] and "SetSelected" in s["functions"], s["functions"]


def test_compiler_control_flow():
    body = compiler.compile_source(
        'function f() { x = 0; while (x < 3) { x = x + 1; } if (x == 3) { fscommand("ok", ""); } }')
    m = Movie(10, 10, name="c"); m.script(body)
    verify_movie(m, require={"functions": ["f"]})


def test_bad_input_rejected():
    try:
        verify_gfx(b"GFX\x08\x0c\x00\x00\x00zzzz")   # bogus body, no valid tags/End
        raise AssertionError("malformed .gfx was not rejected")
    except VerifyError:
        pass


if __name__ == "__main__":
    tests = [test_all_features, test_compiler_control_flow, test_bad_input_rejected]
    try:
        for t in tests:
            t(); print("[ok]", t.__name__)
    except Exception as e:
        print("[FAIL]", t.__name__, "->", repr(e)); sys.exit(1)
    print("all %d tests passed" % len(tests))
