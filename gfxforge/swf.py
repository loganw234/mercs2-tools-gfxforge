"""GFX/SWF tag encoders. A GFX movie is a SWF tag stream with a GFx ExporterInfo
tag first and a 'GFX' magic. These functions each emit one tag; `build_gfx`
assembles the container. Coordinates are accepted in PIXELS and converted to
twips internally. Game-agnostic except for the ExporterInfo version and the fact
that fonts are IMPORTED (see import_font) rather than embedded."""
import struct
from ._bitio import BitWriter, sbits_needed, encode_rect, px, IDENTITY_MATRIX


def tag(code, body):
    """Frame a tag: short form if it fits in 6 bits, else the long form."""
    if len(body) < 0x3F:
        return struct.pack('<H', (code << 6) | len(body)) + body
    return struct.pack('<H', (code << 6) | 0x3F) + struct.pack('<I', len(body)) + bytes(body)


def _rgba(c):
    return bytes((c[0], c[1], c[2], c[3] if len(c) > 3 else 255))


# --- movie preamble ---------------------------------------------------------

def exporter_info(name, version=0x0207):
    """GFx ExporterInfo (tag 1000), the required first tag. version 0x0207 =
    the GFxExport 2.07 era that retail Mercenaries 2 shipped with."""
    b = struct.pack('<H', version) + struct.pack('<I', 0) + struct.pack('<H', 0x000D) + bytes([0])
    nm = name.encode('latin1')
    return tag(1000, b + bytes([len(nm)]) + nm)


def file_attributes():
    return tag(69, bytes([0, 0, 0, 0]))


def set_background_color(rgb):
    return tag(9, bytes(rgb[:3]))


def import_font(url, font_id, export_name):
    """ImportAssets2 (tag 71): borrow a font the host already has loaded, by its
    export name, rather than embedding glyph outlines. In Mercs2 the shared font
    is '_normal_Font' from GFxFontLib. `font_id` is the local character id the
    DefineEditText tags will reference."""
    b = (url.encode('latin1') + b'\x00' + bytes([1, 0]) + struct.pack('<H', 1)
         + struct.pack('<H', font_id) + export_name.encode('latin1') + b'\x00')
    return tag(71, b)


# --- display objects --------------------------------------------------------

def define_shape3(shape_id, x1, y1, x2, y2, color):
    """A solid-filled rectangle as DefineShape3 (RGBA). Absolute pixel coords;
    placed later with an identity matrix."""
    X1, Y1, X2, Y2 = px(x1), px(y1), px(x2), px(y2)
    w, h = X2 - X1, Y2 - Y1
    body = bytearray(struct.pack('<H', shape_id))
    body += encode_rect(X1, X2, Y1, Y2)              # bounds
    body += bytes([1]) + bytes([0x00]) + _rgba(color)  # 1 fill: solid RGBA
    body += bytes([0])                                # 0 line styles
    b = BitWriter()
    b.ubits(1, 4).ubits(0, 4)                         # NumFillBits=1 NumLineBits=0
    b.ubits(0, 1).ubits(0, 1).ubits(0, 1).ubits(1, 1).ubits(0, 1).ubits(1, 1)  # style change: fill1 + moveto
    mb = sbits_needed(X1, Y1)
    b.ubits(mb, 5).sbits(X1, mb).sbits(Y1, mb).ubits(1, 1)  # move to (X1,Y1); FillStyle1=1
    for dx, dy in [(w, 0), (0, h), (-w, 0), (0, -h)]:       # four straight edges
        nb = sbits_needed(dx, dy)
        b.ubits(1, 1).ubits(1, 1).ubits(nb - 2, 4).ubits(1, 1).sbits(dx, nb).sbits(dy, nb)
    b.ubits(0, 6)                                     # end shape
    body += b.flush()
    return tag(32, bytes(body))


def define_edittext(char_id, x1, y1, x2, y2, font_id, size_px, text, color, varname=""):
    """A text field (DefineEditText) using an imported font. If `varname` is set,
    the field is bound to that variable and updates when the variable changes
    (the hook AVM1 / Lua uses to drive text)."""
    X1, Y1, X2, Y2 = px(x1), px(y1), px(x2), px(y2)
    body = bytearray(struct.pack('<H', char_id))
    body += encode_rect(X1, X2, Y1, Y2)
    body += bytes([0x8D, 0x11])                       # HasText|ReadOnly|HasTextColor|HasFont / NoSelect|UseOutlines
    body += struct.pack('<H', font_id) + struct.pack('<H', px(size_px))
    body += _rgba(color)
    body += varname.encode('latin1') + b'\x00'
    body += text.encode('latin1') + b'\x00'
    return tag(37, bytes(body))


def place_object(char_id, depth, matrix=IDENTITY_MATRIX):
    """PlaceObject2 with HasCharacter|HasMatrix (flags 0x06). The matrix-less
    0x40 that bit us for weeks is deliberately never emitted here."""
    return tag(26, bytes([0x06]) + struct.pack('<H', depth) + struct.pack('<H', char_id) + matrix)


def place_named(char_id, depth, name, matrix=IDENTITY_MATRIX):
    """PlaceObject2 that also gives the instance a NAME (flags 0x26 =
    HasName|HasMatrix|HasCharacter), so AVM1 can address it (e.g. move a
    selection highlight). Only DefineSprite instances are script-addressable."""
    return tag(26, bytes([0x26]) + struct.pack('<H', depth) + struct.pack('<H', char_id)
               + matrix + name.encode('latin1') + b'\x00')


# button state bits
BTN_UP, BTN_OVER, BTN_DOWN, BTN_HIT = 0x01, 0x02, 0x04, 0x08


def define_button(button_id, records, on_release):
    """DefineButton (tag 7): a clickable character. `records` is a list of
    (state_flags, char_id, depth, matrix) — which character shows in which
    states (use BTN_* bits; include BTN_HIT for the clickable area). `on_release`
    is AVM1 run on click (over-down-to-over-up); we terminate it with End."""
    body = bytearray(struct.pack('<H', button_id))
    for flags, char, depth, matrix in records:
        body += bytes([flags]) + struct.pack('<H', char) + struct.pack('<H', depth) + matrix
    body += bytes([0])                              # end of button records
    body += bytes(on_release) + b'\x00'             # actions + End
    return tag(7, bytes(body))


def define_sprite(sprite_id, control_tags, frames=1):
    """DefineSprite (tag 39): a nested, script-addressable timeline (MovieClip).
    `control_tags` are the sprite's own tags (place its contents, ShowFrame, End)."""
    body = struct.pack('<H', sprite_id) + struct.pack('<H', frames) + bytes(control_tags)
    return tag(39, bytes(body))


def do_action(avm1_body):
    """A frame action block. Callers append their own End (0x00)."""
    return tag(12, bytes(avm1_body))


SHOW_FRAME = tag(1, b'')
END = tag(0, b'')


# --- container --------------------------------------------------------------

def build_gfx(stage_w, stage_h, fps, body_tags):
    """Wrap a tag stream in a raw (uncompressed) GFX movie."""
    body = encode_rect(0, px(stage_w), 0, px(stage_h))
    body += struct.pack('<H', int(fps) << 8) + struct.pack('<H', 1)
    body += bytes(body_tags)
    return b'GFX' + bytes([8]) + struct.pack('<I', 8 + len(body)) + body
