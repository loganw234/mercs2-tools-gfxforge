"""A first-cut AS2-subset -> AVM1 compiler, built on `avm1` (the assembler) and
the `Assembler` below (labels + backpatched jumps).

Supported: number/string/bool/null/undefined literals; variables; `obj.member`
and `obj[key]`; unary `-` `!`; binary `+ - * / %`, `< > <= >= == !=`, `&& ||`;
calls `f(a, b)` and methods `o.m(a)`; `fscommand("evt", x)`; assignment to a
variable/member/index; `if/else`, `while`, `function name(params){...}`, `return`.

    from gfxforge import Movie, compiler
    m = Movie(...)
    m.script(compiler.compile_source('''
        function SetHealth(n) {
            _root.hp_val = n;
            if (n < 25) { fscommand("warn", n); }
        }
    '''))

Known limits (first cut): `&&`/`||` are NOT short-circuit; calls are by name (or
method); no `for`, `else if` chains desugar via nested `if`. Good enough for HUD
and menu logic; the lowering is straightforward to extend.
"""
import re
import struct

from . import avm1
from .avm1 import NOT   # used by the Assembler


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
        return self._branch(self.JUMP, name)

    def jump_if(self, name):
        return self._branch(self.IF, name)

    def jump_unless(self, name):
        self.buf += NOT
        return self._branch(self.IF, name)

    def assemble(self):
        for pos, name in self._fixups:
            if name not in self._labels:
                raise ValueError("undefined label %r" % name)
            struct.pack_into('<h', self.buf, pos, self._labels[name] - (pos + 2))
        return bytes(self.buf)


# --- lexer -------------------------------------------------------------------

_TOK = re.compile(r"""
    (?P<ws>\s+|//[^\n]*)
  | (?P<num>\d+\.\d+|\d+)
  | (?P<str>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
  | (?P<name>[A-Za-z_$][A-Za-z0-9_$]*)
  | (?P<op><=|>=|==|!=|&&|\|\||[-+*/%<>=!.,(){}\[\];])
""", re.VERBOSE)

_KEYWORDS = {"if", "else", "while", "function", "return", "var",
             "true", "false", "null", "undefined"}


def _unescape(s):
    q = s[0]
    body = s[1:-1]
    return (body.replace('\\' + q, q).replace('\\n', '\n')
            .replace('\\t', '\t').replace('\\\\', '\\'))


def tokenize(text):
    toks = []
    i = 0
    while i < len(text):
        m = _TOK.match(text, i)
        if not m:
            raise SyntaxError("bad token near %r" % text[i:i + 16])
        i = m.end()
        g = m.lastgroup
        if g == 'ws':
            continue
        v = m.group()
        if g == 'num':
            toks.append(('num', float(v)))
        elif g == 'str':
            toks.append(('str', _unescape(v)))
        elif g == 'name':
            toks.append(('kw' if v in _KEYWORDS else 'name', v))
        else:
            toks.append(('op', v))
    toks.append(('eof', ''))
    return toks


# --- parser (recursive descent + precedence climbing) ------------------------

_PREC = {'||': 1, '&&': 2, '==': 3, '!=': 3, '<': 4, '>': 4, '<=': 4, '>=': 4,
         '+': 5, '-': 5, '*': 6, '/': 6, '%': 6}


class _Parser:
    def __init__(self, toks):
        self.t = toks
        self.i = 0

    def _peek(self):
        return self.t[self.i]

    def _next(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def _at(self, kind, val=None):
        k, v = self.t[self.i]
        return k == kind and (val is None or v == val)

    def _eat(self, kind, val=None):
        k, v = self.t[self.i]
        if k != kind or (val is not None and v != val):
            raise SyntaxError("expected %s %r, got %s %r" % (kind, val, k, v))
        self.i += 1
        return v

    def program(self):
        out = []
        while not self._at('eof'):
            out.append(self.statement())
        return out

    def block(self):
        self._eat('op', '{')
        out = []
        while not self._at('op', '}'):
            out.append(self.statement())
        self._eat('op', '}')
        return out

    def statement(self):
        k, v = self._peek()
        if k == 'kw' and v == 'if':
            return self._if()
        if k == 'kw' and v == 'while':
            self._next(); self._eat('op', '('); c = self.expression(); self._eat('op', ')')
            return ('while', c, self.block())
        if k == 'kw' and v == 'function':
            self._next(); name = self._eat('name'); self._eat('op', '(')
            params = []
            if not self._at('op', ')'):
                params.append(self._eat('name'))
                while self._at('op', ','):
                    self._next(); params.append(self._eat('name'))
            self._eat('op', ')')
            return ('func', name, params, self.block())
        if k == 'kw' and v == 'return':
            self._next()
            if self._at('op', ';'):
                self._next(); return ('return', None)
            e = self.expression(); self._eat('op', ';'); return ('return', e)
        if k == 'kw' and v == 'var':
            self._next(); name = self._eat('name'); self._eat('op', '=')
            e = self.expression(); self._eat('op', ';')
            return ('assign', ('var', name), e)
        # expression statement or assignment
        e = self.expression()
        if self._at('op', '='):
            self._next(); rhs = self.expression(); self._eat('op', ';')
            return ('assign', e, rhs)
        self._eat('op', ';')
        return ('expr', e)

    def _if(self):
        self._eat('kw', 'if'); self._eat('op', '('); c = self.expression(); self._eat('op', ')')
        then = self.block()
        els = None
        if self._at('kw', 'else'):
            self._next()
            els = [self._if()] if self._at('kw', 'if') else self.block()
        return ('if', c, then, els)

    def expression(self, min_prec=1):
        left = self._unary()
        while True:
            k, v = self._peek()
            if k == 'op' and v in _PREC and _PREC[v] >= min_prec:
                self._next()
                left = ('binop', v, left, self.expression(_PREC[v] + 1))
            else:
                return left

    def _unary(self):
        k, v = self._peek()
        if k == 'op' and v in ('-', '!'):
            self._next()
            return ('unop', v, self._unary())
        return self._postfix()

    def _postfix(self):
        e = self._primary()
        while True:
            if self._at('op', '.'):
                self._next(); e = ('member', e, self._eat('name'))
            elif self._at('op', '('):
                self._next(); args = []
                if not self._at('op', ')'):
                    args.append(self.expression())
                    while self._at('op', ','):
                        self._next(); args.append(self.expression())
                self._eat('op', ')'); e = ('call', e, args)
            elif self._at('op', '['):
                self._next(); idx = self.expression(); self._eat('op', ']'); e = ('index', e, idx)
            else:
                return e

    def _primary(self):
        k, v = self._next()
        if k == 'num':
            return ('num', v)
        if k == 'str':
            return ('str', v)
        if k == 'name':
            return ('var', v)
        if k == 'kw':
            if v == 'true':
                return ('bool', True)
            if v == 'false':
                return ('bool', False)
            if v == 'null':
                return ('null',)
            if v == 'undefined':
                return ('undef',)
        if k == 'op' and v == '(':
            e = self.expression(); self._eat('op', ')'); return e
        raise SyntaxError("unexpected %s %r" % (k, v))


# --- code generator ----------------------------------------------------------

_BINOP = {'+': avm1.ADD2, '-': avm1.SUBTRACT, '*': avm1.MULTIPLY, '/': avm1.DIVIDE,
          '%': avm1.MODULO, '<': avm1.LESS2, '>': avm1.GREATER, '==': avm1.EQUALS2,
          '&&': avm1.AND, '||': avm1.OR}
_NULL = b'\x96\x01\x00\x02'
_UNDEF = b'\x96\x01\x00\x03'


class _Gen:
    def __init__(self):
        self.asm = Assembler()
        self._n = 0

    def _label(self, prefix):
        self._n += 1
        return "%s%d" % (prefix, self._n)

    def emit(self, b):
        self.asm.emit(b)

    def block(self, stmts):
        for s in stmts:
            self.statement(s)

    def statement(self, node):
        t = node[0]
        if t == 'assign':
            self._assign(node[1], node[2])
        elif t == 'if':
            self._if(node[1], node[2], node[3])
        elif t == 'while':
            self._while(node[1], node[2])
        elif t == 'func':
            self.emit(avm1.define_function(node[1], node[2], _compile_body(node[3])))
        elif t == 'return':
            self.expression(node[1]) if node[1] is not None else self.emit(_UNDEF)
            self.emit(avm1.RETURN)
        elif t == 'expr':
            for _ in range(self.expression(node[1])):
                self.emit(avm1.POP)
        else:
            raise SyntaxError("bad statement %r" % (t,))

    def _assign(self, lval, rhs):
        if lval[0] == 'var':
            self.emit(avm1.push(lval[1])); self.expression(rhs); self.emit(avm1.SET_VARIABLE)
        elif lval[0] == 'member':
            self.expression(lval[1]); self.emit(avm1.push(lval[2]))
            self.expression(rhs); self.emit(avm1.SET_MEMBER)
        elif lval[0] == 'index':
            self.expression(lval[1]); self.expression(lval[2])
            self.expression(rhs); self.emit(avm1.SET_MEMBER)
        else:
            raise SyntaxError("cannot assign to %r" % (lval[0],))

    def _if(self, cond, then, els):
        end = self._label('endif')
        self.expression(cond)
        if els:
            elsel = self._label('else')
            self.asm.jump_unless(elsel)
            self.block(then)
            self.asm.jump(end)
            self.asm.label(elsel)
            self.block(els)
        else:
            self.asm.jump_unless(end)
            self.block(then)
        self.asm.label(end)

    def _while(self, cond, body):
        top, end = self._label('while'), self._label('endwhile')
        self.asm.label(top)
        self.expression(cond)
        self.asm.jump_unless(end)
        self.block(body)
        self.asm.jump(top)
        self.asm.label(end)

    def expression(self, node):
        """Emit code leaving the value on the stack; returns values pushed (0 or 1)."""
        t = node[0]
        if t == 'num':
            v = node[1]
            self.emit(avm1.push(int(v) if v == int(v) else v)); return 1
        if t in ('str', 'bool'):
            self.emit(avm1.push(node[1])); return 1
        if t == 'null':
            self.emit(_NULL); return 1
        if t == 'undef':
            self.emit(_UNDEF); return 1
        if t == 'var':
            self.emit(avm1.var(node[1])); return 1
        if t == 'member':
            self.expression(node[1]); self.emit(avm1.push(node[2]) + avm1.GET_MEMBER); return 1
        if t == 'index':
            self.expression(node[1]); self.expression(node[2]); self.emit(avm1.GET_MEMBER); return 1
        if t == 'unop':
            if node[1] == '-':
                self.emit(avm1.push(0)); self.expression(node[2]); self.emit(avm1.SUBTRACT)
            else:
                self.expression(node[2]); self.emit(avm1.NOT)
            return 1
        if t == 'binop':
            return self._binop(node[1], node[2], node[3])
        if t == 'call':
            return self._call(node[1], node[2])
        raise SyntaxError("bad expression %r" % (t,))

    def _binop(self, op, a, b):
        self.expression(a); self.expression(b)
        if op in _BINOP:
            self.emit(_BINOP[op])
        elif op == '!=':
            self.emit(avm1.EQUALS2 + avm1.NOT)
        elif op == '<=':
            self.emit(avm1.GREATER + avm1.NOT)
        elif op == '>=':
            self.emit(avm1.LESS2 + avm1.NOT)
        else:
            raise SyntaxError("bad operator %r" % op)
        return 1

    def _call(self, callee, args):
        # fscommand("evt", value) -> GetURL2 form (pushes nothing)
        if callee[0] == 'var' and callee[1] == 'fscommand' and args and args[0][0] == 'str':
            self.emit(avm1.push('FSCommand:' + args[0][1]))
            self.expression(args[1]) if len(args) > 1 else self.emit(avm1.push(''))
            self.emit(avm1.get_url2(0))
            return 0
        if callee[0] == 'member':                    # method call: obj.m(args)
            for a in reversed(args):
                self.expression(a)
            self.emit(avm1.push(len(args)))
            self.expression(callee[1])
            self.emit(avm1.push(callee[2]))
            self.emit(avm1.CALL_METHOD)
            return 1
        for a in reversed(args):                     # function call by name
            self.expression(a)
        self.emit(avm1.push(len(args)))
        self.emit(avm1.push(callee[1]) if callee[0] == 'var' else b'')
        if callee[0] != 'var':
            self.expression(callee)
        self.emit(avm1.CALL_FUNCTION)
        return 1


def _compile_body(stmts):
    g = _Gen()
    g.block(stmts)
    return g.asm.assemble()


# --- public API --------------------------------------------------------------

def compile_source(text):
    """Compile AS2-subset source (statements + function defs) to an AVM1 body
    (no trailing End). Hand to Movie.script() or wrap in swf.do_action()."""
    return _compile_body(_Parser(tokenize(text)).program())


def compile_expression(text):
    """Compile a single expression to AVM1 bytes leaving its value on the stack."""
    p = _Parser(tokenize(text))
    node = p.expression()
    if not p._at('eof'):
        raise SyntaxError("trailing tokens after expression")
    g = _Gen()
    g.expression(node)
    return g.asm.assemble()
