"""AVM1 (ActionScript 1/2) bytecode assembler. GFx 2.x runs AVM1, so this is the
behaviour layer: define functions the host (Lua) can call, bind variables that
text fields display, and fscommand back out to the host. Actions with code < 0x80
are single-byte; >= 0x80 carry a u16 length. This is deliberately small — enough
to hand-build the common HUD patterns; a real expression compiler layers on top."""
import struct

# opcodes with no payload
GET_VARIABLE = b'\x1C'
SET_VARIABLE = b'\x1D'
GET_MEMBER = b'\x4E'
SET_MEMBER = b'\x4F'
ADD2 = b'\x47'
SUBTRACT = b'\x0B'
MULTIPLY = b'\x0C'
DIVIDE = b'\x0D'
MODULO = b'\x3F'
LESS2 = b'\x48'
EQUALS2 = b'\x49'
GREATER = b'\x67'
AND = b'\x10'
OR = b'\x11'
NOT = b'\x12'
POP = b'\x17'
RETURN = b'\x3E'
CALL_FUNCTION = b'\x3D'
CALL_METHOD = b'\x52'
END = b'\x00'


def push(*values):
    """ActionPush. Accepts str (type 0), bool (5), int (7), float (6)."""
    body = bytearray()
    for v in values:
        if isinstance(v, str):
            body += b'\x00' + v.encode('latin1') + b'\x00'
        elif isinstance(v, bool):
            body += b'\x05' + bytes([1 if v else 0])
        elif isinstance(v, int):
            body += b'\x07' + struct.pack('<i', v)
        elif isinstance(v, float):
            body += b'\x06' + struct.pack('<d', v)
        else:
            raise TypeError("push: unsupported value %r" % (v,))
    return b'\x96' + struct.pack('<H', len(body)) + bytes(body)


def get_url2(flags=0):
    return b'\x9A' + struct.pack('<H', 1) + bytes([flags])


def define_function(name, params, body):
    """ActionDefineFunction. A non-empty name defines the fn in the current scope
    (e.g. _root, so the host can call it by name); an empty name pushes the fn
    object on the stack. `body` bytes follow the header and are skipped at
    definition time (CodeSize)."""
    hdr = name.encode('latin1') + b'\x00' + struct.pack('<H', len(params))
    for p in params:
        hdr += p.encode('latin1') + b'\x00'
    hdr += struct.pack('<H', len(body))
    return b'\x9B' + struct.pack('<H', len(hdr)) + hdr + bytes(body)


# --- convenience expression/statement fragments -----------------------------

def var(name):
    """Value of variable `name` (leaves it on the stack)."""
    return push(name) + GET_VARIABLE


def literal(value):
    """A literal value on the stack."""
    return push(value)


def root():
    """The _root object on the stack."""
    return push('_root') + GET_VARIABLE


def get_member(obj, name):
    """obj.<name> on the stack. `obj` is a fragment leaving the object."""
    return bytes(obj) + push(name) + GET_MEMBER


def set_member(obj, name, value):
    """obj.<name> = value. `obj`/`value` are stack fragments."""
    return bytes(obj) + push(name) + bytes(value) + SET_MEMBER


def set_root(member, value):
    """_root.<member> = <value>. `value` is a fragment leaving one value on the
    stack (e.g. var('n') or literal('hi'))."""
    return set_member(root(), member, value)


def fscommand(command, value):
    """fscommand(command, value) — fires an event to the host. In Mercs2 this is
    caught by widget:SetFlashEventHandler(command, ...). `value` is a stack
    fragment (use literal('') for no argument)."""
    return push('FSCommand:' + command) + bytes(value) + get_url2(0)


class Script:
    """Builds a frame-1 action block: initialise variables and define functions
    the host can call. Emit with .to_action() and hand to Movie.script()."""

    def __init__(self):
        self._b = bytearray()

    def set(self, name, value):
        """_root.<name> = <literal>. Runs once at load."""
        self._b += set_root(name, push(value))
        return self

    def function(self, name, params, body):
        """Define a callable function. `body` is AVM1 bytes (compose with
        set_root/var/fscommand/…)."""
        self._b += define_function(name, params, body)
        return self

    def raw(self, action_bytes):
        self._b += bytes(action_bytes)
        return self

    def body(self):
        """The accumulated actions, WITHOUT a trailing End (for composing)."""
        return bytes(self._b)

    def to_action(self):
        """The DoAction body (terminated with End)."""
        return bytes(self._b) + END
