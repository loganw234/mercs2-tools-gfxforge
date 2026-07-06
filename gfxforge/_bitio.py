"""Low-level SWF bit/byte encoding primitives. SWF packs many fields as
variable-width bitfields (big-endian, MSB first) and measures geometry in
*twips* (1/20 px). Everything here is format-level and game-agnostic."""
import struct

TWIPS = 20


def px(value):
    """Pixels -> twips (SWF's internal unit)."""
    return int(round(value * TWIPS))


class BitWriter:
    """Accumulates variable-width bitfields, MSB first, and pads to a byte."""

    def __init__(self):
        self._acc = 0
        self._nbits = 0
        self._out = bytearray()

    def ubits(self, value, nbits):
        for i in range(nbits - 1, -1, -1):
            self._acc = (self._acc << 1) | ((value >> i) & 1)
            self._nbits += 1
            if self._nbits == 8:
                self._out.append(self._acc)
                self._acc = 0
                self._nbits = 0
        return self

    def sbits(self, value, nbits):
        return self.ubits(value & ((1 << nbits) - 1), nbits)  # two's complement

    def flush(self):
        if self._nbits:
            self._acc <<= (8 - self._nbits)
            self._out.append(self._acc)
            self._acc = 0
            self._nbits = 0
        return bytes(self._out)


def sbits_needed(*values):
    """Minimum signed-bit width that holds every value."""
    width = 1
    for v in values:
        bits = (v.bit_length() + 1) if v >= 0 else ((-v - 1).bit_length() + 1)
        width = max(width, bits, 1)
    return width


def encode_rect(xmin, xmax, ymin, ymax):
    """A SWF RECT (twips): 5-bit width prefix then four signed coords."""
    w = BitWriter()
    nb = sbits_needed(xmin, xmax, ymin, ymax)
    w.ubits(nb, 5)
    for v in (xmin, xmax, ymin, ymax):
        w.sbits(v, nb)
    return w.flush()


def encode_matrix(translate_x=0, translate_y=0, scale=None):
    """A SWF MATRIX (twips translate). `scale` is an optional (sx, sy) pair in
    plain float; rotation/skew is intentionally omitted for v1 simplicity.
    Identity (no scale, no translate) collapses to a single 0x00 byte."""
    w = BitWriter()
    if scale is not None:
        sx = int(round(scale[0] * 65536))
        sy = int(round(scale[1] * 65536))
        nb = sbits_needed(sx, sy)
        w.ubits(1, 1).ubits(nb, 5).sbits(sx, nb).sbits(sy, nb)
    else:
        w.ubits(0, 1)                       # HasScale = 0
    w.ubits(0, 1)                           # HasRotate = 0
    if translate_x or translate_y:
        nb = sbits_needed(translate_x, translate_y)
        w.ubits(nb, 5).sbits(translate_x, nb).sbits(translate_y, nb)
    else:
        w.ubits(0, 5)                       # NTranslateBits = 0
    return w.flush()


IDENTITY_MATRIX = encode_matrix()
