"""AS2-subset -> AVM1 compiler.  ***BOUNDARY / WORK IN PROGRESS***

`avm1` is the *assembler* (emit exact opcodes). This module is the *compiler*:
turn readable expressions and control flow into those opcodes so authors don't
hand-assemble bytecode.

What's DONE (and is the genuinely reusable core): `Assembler`, a code buffer with
named labels and **backpatched** `ActionJump` / `ActionIf` — the one fiddly part
of emitting control flow, since a forward jump's offset isn't known until its
target is placed.

What's TODO (the boundary this module stakes out):
  * a tiny expression grammar (`a + b`, comparisons, `obj.member`, calls)
  * statements (`if/else`, `while`, assignment)
  * a source parser so you can write `if (hp < 25) { warn() }` as text

Until then, you compose behaviour with `avm1` directly and use `Assembler` for
any branching. Example of what the finished front-end will lower to:

    # while (i < n) { total = total + i; i = i + 1; }
    a = Assembler()
    a.label("top")
    a.emit(avm1.var("i") + avm1.var("n") + LESS2)   # i < n  -> bool on stack
    a.jump_unless("end")                             # if not, exit
    ... body ...
    a.jump("top")
    a.label("end")
    body = a.assemble()
"""
import struct

from . import avm1
# comparison / arithmetic opcodes the front-end leans on (defined in avm1)
from .avm1 import ADD2, SUBTRACT, MULTIPLY, DIVIDE, LESS2, EQUALS2, GREATER, NOT


class Assembler:
    """AVM1 code buffer with labels and backpatched branches.

    Branch offsets in AVM1 are signed and measured from the byte *after* the
    2-byte offset field, so we stash a fixup and resolve it in `assemble()`.
    """

    JUMP = 0x99   # ActionJump: always
    IF = 0x9D     # ActionIf: pop bool, branch if true

    def __init__(self):
        self.buf = bytearray()
        self._labels = {}
        self._fixups = []          # (offset_field_pos, label_name)

    def emit(self, action_bytes):
        self.buf += bytes(action_bytes)
        return self

    def label(self, name):
        if name in self._labels:
            raise ValueError("duplicate label %r" % name)
        self._labels[name] = len(self.buf)
        return self

    def _branch(self, opcode, name):
        self.buf += bytes([opcode]) + struct.pack('<H', 2)
        self._fixups.append((len(self.buf), name))
        self.buf += b'\x00\x00'    # placeholder, patched in assemble()
        return self

    def jump(self, name):
        """Unconditional jump to `name`."""
        return self._branch(self.JUMP, name)

    def jump_if(self, name):
        """Pop a boolean; jump to `name` if true."""
        return self._branch(self.IF, name)

    def jump_unless(self, name):
        """Pop a boolean; jump to `name` if false (NOT + If)."""
        self.buf += NOT
        return self._branch(self.IF, name)

    def assemble(self):
        for pos, name in self._fixups:
            if name not in self._labels:
                raise ValueError("undefined label %r" % name)
            struct.pack_into('<h', self.buf, pos, self._labels[name] - (pos + 2))
        return bytes(self.buf)


# --- language front-end: TODO --------------------------------------------------

def compile_expression(node, asm):          # pragma: no cover - boundary stub
    """Lower one expression AST node, leaving its value on the stack."""
    raise NotImplementedError("expression compiler: TODO (see module docstring)")


def compile_statement(node, asm):           # pragma: no cover - boundary stub
    """Lower one statement AST node (assignment, if/else, while, call)."""
    raise NotImplementedError("statement compiler: TODO")


def compile_source(text):                   # pragma: no cover - boundary stub
    """Parse an AS2-subset function body and return AVM1 bytes."""
    raise NotImplementedError("AS2 parser: TODO")
