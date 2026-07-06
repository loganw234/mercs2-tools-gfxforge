"""Structural verification of an emitted .gfx — catches emitter/compiler bugs
without a game or a WAD tool. Walks the whole tag stream (every tag header/body
in bounds, ExporterInfo first, terminates with End) AND the AVM1 in each
DoAction (every action parses, DefineFunction code sizes are consistent, and
every Jump/If lands inside its code). Pure stdlib."""
import struct
import zlib
from collections import Counter


class VerifyError(Exception):
    pass


def _walk_avm1(code, ctx, out):
    """Validate one AVM1 action stream; collect function names into `out`."""
    o = 0
    while o < len(code):
        op = code[o]; o += 1
        if op == 0x00:                       # End
            return
        if op < 0x80:                        # single-byte action
            continue
        if o + 2 > len(code):
            raise VerifyError("%s: truncated action-length field" % ctx)
        ln = struct.unpack('<H', code[o:o + 2])[0]; o += 2
        if o + ln > len(code):
            raise VerifyError("%s: action 0x%02X body overruns" % (ctx, op))
        pl = code[o:o + ln]; o += ln
        if op == 0x9B:                       # DefineFunction: header + body follows
            try:
                name = pl[:pl.index(0)].decode('latin1')
                q = pl.index(0) + 1
                nparams = struct.unpack('<H', pl[q:q + 2])[0]; q += 2
                for _ in range(nparams):
                    q = pl.index(0, q) + 1
                codesize = struct.unpack('<H', pl[q:q + 2])[0]
            except Exception:
                raise VerifyError("%s: malformed DefineFunction header" % ctx)
            if o + codesize > len(code):
                raise VerifyError("%s: function %r body overruns" % (ctx, name))
            out.append(name)
            _walk_avm1(code[o:o + codesize], "%s/%s" % (ctx, name), out)
            o += codesize
        elif op in (0x99, 0x9D):             # Jump / If: target must stay in range
            off = struct.unpack('<h', pl)[0]
            tgt = o + off
            if not (0 <= tgt <= len(code)):
                raise VerifyError("%s: branch target %d outside [0,%d]" % (ctx, tgt, len(code)))
    # falling off the end (no End) is legal for a function body (implicit return)


def verify_gfx(data, require=None):
    """Validate a .gfx byte string. Returns a summary dict; raises VerifyError.

    `require` (optional): {"functions": [...], "min_tags": {code: n}} assertions.
    """
    magic = data[:3]
    if magic not in (b'GFX', b'CFX', b'FWS', b'CWS'):
        raise VerifyError("bad magic %r" % magic)
    filelen = struct.unpack('<I', data[4:8])[0]
    if magic in (b'CFX', b'CWS'):
        body = zlib.decompress(data[8:])
    else:
        if filelen != len(data):
            raise VerifyError("FileLength %d != actual %d" % (filelen, len(data)))
        body = data[8:]

    nb = body[0] >> 3
    off = (5 + 4 * nb + 7) // 8 + 4          # RECT + framerate + framecount
    tags = []
    functions = []
    first = None
    ended = False
    while off + 2 <= len(body):
        rh = struct.unpack('<H', body[off:off + 2])[0]; off += 2
        code = rh >> 6; ln = rh & 0x3F
        if ln == 0x3F:
            if off + 4 > len(body):
                raise VerifyError("truncated long-tag length")
            ln = struct.unpack('<I', body[off:off + 4])[0]; off += 4
        if off + ln > len(body):
            raise VerifyError("tag %d body overruns (%d > %d)" % (code, off + ln, len(body)))
        tb = body[off:off + ln]; off += ln
        tags.append(code)
        if first is None:
            first = code
        if code == 12:                       # DoAction
            _walk_avm1(tb, "DoAction", functions)
        if code == 0:
            ended = True
            break

    if first != 1000:
        raise VerifyError("ExporterInfo (1000) is not the first tag (got %r)" % (first,))
    if not ended:
        raise VerifyError("no End tag — stream truncated")

    summary = {"bytes": len(data), "tags": dict(Counter(tags)), "functions": functions}
    if require:
        for fn in require.get("functions", []):
            if fn not in functions:
                raise VerifyError("required function %r not defined" % fn)
        for tcode, n in require.get("min_tags", {}).items():
            if summary["tags"].get(tcode, 0) < n:
                raise VerifyError("expected >=%d of tag %d, got %d" % (n, tcode, summary["tags"].get(tcode, 0)))
    return summary


def verify_movie(movie, require=None):
    """Build a Movie and verify its output in one call."""
    return verify_gfx(movie.build(), require=require)
