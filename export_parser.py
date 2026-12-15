# -*- coding: utf-8 -*-
"""Read GearSwap exports as data without evaluating Lua expressions."""
import math
import re

from i18n import L

SLOTS = ['main', 'sub', 'range', 'ammo', 'head', 'neck', 'left_ear', 'right_ear', 'body',
         'hands', 'left_ring', 'right_ring', 'back', 'waist', 'legs', 'feet']

# Slot aliases GearSwap accepts (slot_map in GearSwap/statics.lua). //gs export itself only writes the full names,
# but hand-edited or shared sets can use them
SLOT_ALIASES = {
    'ranged': 'range',
    'ear1': 'left_ear', 'ear2': 'right_ear', 'lear': 'left_ear', 'rear': 'right_ear',
    'learring': 'left_ear', 'rearring': 'right_ear',
    'ring1': 'left_ring', 'ring2': 'right_ring', 'lring': 'left_ring', 'rring': 'right_ring',
}

SLOT_JA = {
    'main': 'メイン', 'sub': 'サブ', 'range': '遠隔', 'ammo': '矢弾', 'head': '頭', 'neck': '首',
    'left_ear': '左耳', 'right_ear': '右耳', 'body': '胴', 'hands': '手', 'left_ring': '左指',
    'right_ring': '右指', 'back': '背', 'waist': '腰', 'legs': '脚', 'feet': '足',
}

_KEY = re.compile(r'([A-Za-z_][A-Za-z_0-9]*)\s*=\s*')
# Inside a { ... } table, a slot= after a newline means the closing brace was forgotten and the next line's gear got swallowed
_SLOT_NAMES = '|'.join(sorted(SLOTS + list(SLOT_ALIASES), key=len, reverse=True))
_SLOT_IN_TABLE = re.compile(r'\n\s*(?:%s)\s*=' % _SLOT_NAMES)
_ITEM_TABLE = re.compile(r'\{\s*name\s*=')      # one item's table { name="...", augments={...} }
_NO_EQUALS = re.compile(r'(?:^|[{,])[ \t]*(%s)[ \t]*["\'{]' % _SLOT_NAMES, re.M)


class UnsafeValue(ValueError):
    """An item contains unsupported fields, expressions or syntax."""


# Fields used by GearSwap item tables.
ITEM_FIELDS = ("name", "augments", "augment", "bag", "priority")
_LUA_ESCAPES = {'a': '\a', 'b': '\b', 'f': '\f', 'n': '\n', 'r': '\r', 't': '\t', 'v': '\v',
                '\\': '\\', '"': '"', "'": "'", '\n': '\n'}
_IDENT = re.compile(r'[A-Za-z_][A-Za-z_0-9]*')
_NUMBER = re.compile(r'-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?')
_MAX_DEPTH = 2          # Allow item tables and nested augments.


def _has_control(s):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in s)


def decode_string(text, i):
    """Decode a quoted Lua string starting at the given offset."""
    quote = text[i]
    j = i + 1
    n = len(text)
    out = []
    while j < n:
        c = text[j]
        if c == '\\' and j + 1 < n:
            d = text[j + 1]
            if '0' <= d <= '9':
                m = re.match(r'[0-9]{1,3}', text[j + 1:j + 4])
                v = int(m.group())
                if v > 127:
                    raise UnsafeValue(L("数字で書いた文字 (\\%s) は読めません" % m.group(),
                                        "Numeric escapes (\\%s) can't be read" % m.group()))
                out.append(chr(v))
                j += 1 + len(m.group())
                continue
            out.append(_LUA_ESCAPES.get(d, d))     # Lua 5.1 removes the backslash on unknown escapes.
            j += 2
            continue
        if c == quote:
            return ''.join(out), j + 1
        if c in '\r\n':
            break                       # a Lua "..." string can't span lines (missing closing quote)
        out.append(c)
        j += 1
    raise ValueError('文字列が閉じていません')


def lua_quote(s, quote='"'):
    """Encode a Lua 5.1 string literal."""
    out = []
    for ch in s:
        if ch == '\\':
            out.append('\\\\')
        elif ch == quote:
            out.append('\\' + quote)
        elif ord(ch) < 32 or ord(ch) == 127:
            out.append('\\%03d' % ord(ch))
        else:
            out.append(ch)
    return quote + ''.join(out) + quote


class _Table:
    """Parsed table with named and positional fields."""

    def __init__(self):
        self.fields = {}
        self.items = []


def _skip_ws(text, i):
    n = len(text)
    while i < n and text[i] in ' \t\r\n':
        i += 1
    return i


def _snippet(text, i):
    return text[i:i + 20].split('\n')[0]


def _parse_value(text, i, depth):
    """Parse literal strings, numbers, booleans and tables only."""
    n = len(text)
    if i >= n:
        raise ValueError('値がありません')
    c = text[i]
    if c in ('"', "'"):
        return decode_string(text, i)
    if c == '{':
        return _parse_table(text, i, depth + 1)
    if c.isdigit() or c in '-.':
        m = _NUMBER.match(text, i)
        if m:
            end = m.end()
            if end < n and (text[end].isalnum() or text[end] in '_.'):
                raise UnsafeValue(L("数の書き方が違います (%s)", "Not a plain number (%s)") % _snippet(text, i))
            v = float(m.group())
            if not math.isfinite(v):
                raise UnsafeValue(L("数が大きすぎます (%s)", "Number too large (%s)") % m.group())
            if re.fullmatch(r'-?\d+', m.group()):
                v = int(m.group())
            return v, end
    m = _IDENT.match(text, i)
    if m and m.group() in ('true', 'false'):
        return m.group() == 'true', m.end()
    raise UnsafeValue(L("装備のデータ以外の式があります (%s)", "Contains an expression that isn't gear data (%s)")
                      % _snippet(text, i))


def _parse_table(text, i, depth):
    if depth > _MAX_DEPTH:
        raise UnsafeValue(L("表の入れ子が深すぎます", "Tables are nested too deeply"))
    n = len(text)
    t = _Table()
    i += 1
    while True:
        i = _skip_ws(text, i)
        if i >= n:
            raise ValueError('{ } が閉じていません')
        if text[i] == '}':
            return t, i + 1
        key = None
        m = _IDENT.match(text, i)
        if m:
            k = _skip_ws(text, m.end())
            if k < n and text[k] == '=' and text[k + 1:k + 2] != '=':
                key = m.group()
                i = _skip_ws(text, k + 1)
        elif text[i] == '[' and text[i + 1:i + 2] not in ('[', '='):
            kval, k = _parse_value(text, _skip_ws(text, i + 1), depth)
            k = _skip_ws(text, k)
            if not isinstance(kval, str) or k >= n or text[k] != ']':
                raise UnsafeValue(L("項目の名前の書き方が違います (%s)", "Unsupported key (%s)") % _snippet(text, i))
            k = _skip_ws(text, k + 1)
            if k >= n or text[k] != '=' or text[k + 1:k + 2] == '=':
                raise UnsafeValue(L("項目の名前の書き方が違います (%s)", "Unsupported key (%s)") % _snippet(text, i))
            key = kval
            i = _skip_ws(text, k + 1)
        value, i = _parse_value(text, i, depth)
        if key is None:
            t.items.append(value)
        else:
            if key in t.fields:
                raise UnsafeValue(L("同じ項目 (%s) が 2 つあります", "The field %s appears twice") % key)
            t.fields[key] = value
        i = _skip_ws(text, i)
        if i < n and text[i] in ',;':
            i += 1
            continue
        if i < n and text[i] == '}':
            continue
        if i >= n:
            raise ValueError('{ } が閉じていません')
        raise UnsafeValue(L("値のあとに式があります (%s)", "Expression after a value (%s)") % _snippet(text, i))


def _check_str(value, field):
    if not isinstance(value, str):
        raise UnsafeValue(L("%s は文字列で書きます", "%s must be a string") % field)
    if _has_control(value):
        raise UnsafeValue(L("%s に改行などの制御文字があります", "%s contains a control character (newline, etc.)") % field)
    return value


def item_spec(value):
    """Validate a parsed item and its attributes."""
    if isinstance(value, str):
        return {"name": _check_str(value, "name")}, False
    if not isinstance(value, _Table):
        raise UnsafeValue(L("装備は、名前の文字列か { name=… } の表で書きます", "Gear must be a name string or a { name=… } table"))
    if value.items:
        raise UnsafeValue(L("表に、項目の名前の無い値があります", "The table has a value without a field name"))
    for k in value.fields:
        if k not in ITEM_FIELDS:
            raise UnsafeValue(L("使えない項目 (%s) があります。使えるのは %s です", "Unsupported field (%s). Allowed: %s")
                              % (k, ", ".join(ITEM_FIELDS)))
    f = value.fields
    if "name" not in f:
        raise UnsafeValue(L("装備の名前 (name) がありません", "The gear name (name) is missing"))
    spec = {"name": _check_str(f["name"], "name")}
    if "augments" in f:
        augs = f["augments"]
        if not isinstance(augs, _Table) or augs.fields:
            raise UnsafeValue(L("augments は {'…', '…'} の形で書きます", "augments must be a list like {'…', '…'}"))
        spec["augments"] = [_check_str(a, "augments") for a in augs.items]
    for k in ("augment", "bag"):
        if k in f:
            spec[k] = _check_str(f[k], k)
    if "priority" in f:
        p = f["priority"]
        if isinstance(p, bool) or not isinstance(p, (int, float)):
            raise UnsafeValue(L("priority は数で書きます", "priority must be a number"))
        spec["priority"] = p
    return spec, True


def render_item(spec, as_table):
    """Render validated item data as Lua 5.1."""
    if not as_table:
        return lua_quote(spec["name"])
    parts = ["name=" + lua_quote(spec["name"])]
    if "augments" in spec:
        parts.append("augments={%s}" % "".join(lua_quote(a, "'") + "," for a in spec["augments"]))
    if "augment" in spec:
        parts.append("augment=" + lua_quote(spec["augment"], "'"))
    if "bag" in spec:
        parts.append("bag=" + lua_quote(spec["bag"]))
    if "priority" in spec:
        p = spec["priority"]
        parts.append("priority=" + (str(p) if isinstance(p, int) else repr(float(p))))
    return "{ " + ", ".join(parts) + "}"      # Use the same table layout as GearSwap exports.


def parse_item_raw(raw):
    """Parse a single exported item, rejecting trailing expressions."""
    if not isinstance(raw, str):
        raise UnsafeValue(L("装備の表記が文字列ではありません", "The gear entry isn't a string"))
    text = strip_comments(raw)
    i = _skip_ws(text, 0)
    value, j = _parse_value(text, i, 0)
    if _skip_ws(text, j) != len(text):
        raise UnsafeValue(L("装備の値のあとに余分な文字があります (%s)", "Extra text after the gear value (%s)")
                          % _snippet(text, _skip_ws(text, j)))
    return item_spec(value)


class Item:
    """An item with validated attributes and a read-only Lua representation."""

    def __init__(self, slot, name, raw):
        spec, as_table = parse_item_raw(raw)
        self.slot = slot
        self.spec = spec
        self.name = spec["name"]
        self._raw = render_item(spec, as_table)

    @property
    def raw(self):
        return self._raw

    def __repr__(self):
        return 'Item(%s, %s)' % (self.slot, self.name)

    def __eq__(self, other):
        return isinstance(other, Item) and self.slot == other.slot and self.raw == other.raw

    def __hash__(self):
        return hash((self.slot, self.raw))


def item_lua(item):
    """Return safe Lua for one item."""
    return render_item(*parse_item_raw(item.raw))


def _read_string(text, i):
    """When text[i] is a quote, return (string contents, next position)."""
    quote = text[i]
    j = i + 1
    out = []
    while j < len(text):
        c = text[j]
        if c == '\\' and j + 1 < len(text):
            out.append(text[j + 1])
            j += 2
            continue
        if c == quote:
            return ''.join(out), j + 1
        if c == '\n':
            break                       # a Lua "..." string can't span lines (missing closing quote)
        out.append(c)
        j += 1
    raise ValueError('文字列が閉じていません')


def _read_table(text, i):
    """When text[i] == '{', return the text up to the matching '}' (both braces included) and the next position."""
    depth = 0
    j = i
    while j < len(text):
        c = text[j]
        if c in ('"', "'"):
            _, j = _read_string(text, j)
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return text[i:j + 1], j + 1
        j += 1
    raise ValueError('{ } が閉じていません')


def strip_comments(text):
    """Strip Lua comments (-- to end of line, and multi-line --[[ ... ]] / --[==[ ... ]==]). A -- inside a string is kept.
    This way, gear lines commented out by hand-editing an export file aren't read."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in ('"', "'"):
            try:
                _value, j = _read_string(text, i)
            except ValueError:
                j = text.find('\n', i)          # unclosed quote: keep the rest of the line as is and carry on
                j = n if j < 0 else j
            out.append(text[i:j])
            i = j
            continue
        if c == '-' and text.startswith('--', i):
            m = re.match(r'--\[(=*)\[', text[i:])
            if m:
                close = ']' + m.group(1) + ']'
                end = text.find(close, i + m.end())
                stop = n if end < 0 else end + len(close)
                out.append('\n' * text.count('\n', i, stop))   # keep the newlines so line numbers don't shift
                i = stop
            else:
                end = text.find('\n', i)
                i = n if end < 0 else end      # keep the newline
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def _scan(text):
    """Return (gear read [Item, ...], spots that couldn't be read [positions in the comment-stripped text, ...], the comment-stripped text).
    Spots that couldn't be read = a slot name whose value isn't "..." / { ... } (ear1== etc.), an unclosed quote or { },
    or a non-slot name with what looks like an item name (lefft_ear="..." etc.)."""
    text = strip_comments(text)
    items, unread = [], []
    reasons = {}        # Position mapped to the reason for skipping an entry.
    i = 0
    while True:
        m = _KEY.search(text, i)
        if not m:
            break
        key = SLOT_ALIASES.get(m.group(1), m.group(1))
        j = m.end()
        if j >= len(text):
            if key in SLOTS:
                unread.append(m.start())
            break
        if key not in SLOTS:
            # Not a slot (e.g. the outer sets.exported = {): keep reading inside it.
            # But if it carries a gear-shaped value ("..." or { name=... }), it's a misspelled slot name (lefft_ear etc.)
            if key not in ('item', 'name') and (text[j] in ('"', "'") or _ITEM_TABLE.match(text, j)):
                unread.append(m.start())
                if text[j] == '{':
                    try:
                        _raw, i = _read_table(text, j)
                        continue
                    except ValueError as ex:
                        reasons[m.start()] = str(ex)
            i = j
            continue
        try:
            if text[j] in ('"', "'"):
                value, nxt = _read_string(text, j)
                name = value
            elif text[j] == '{':
                _raw, nxt = _read_table(text, j)
                if _SLOT_IN_TABLE.search(_raw):
                    raise ValueError('{ } が閉じていません')   # missing closing brace: it swallowed the next line's slot
                name = None
            elif re.match(r'empty\b', text[j:j + 6]):
                i = j + 5            # sub=empty (GearSwap's "wear nothing") isn't treated as gear
                continue
            else:
                unread.append(m.start())     # a variable (gear.X etc.) or a typo (ear1== etc.)
                i = j
                continue
            if name is not None and '=' in name:
                # Item names never contain = (checked against res): a missing closing quote read on into the next item on the same line (compact format).
                # Skip this item and re-read from just after its opening quote (the next item then reads correctly with its own quotes)
                unread.append(m.start())
                i = j + 1
                continue
        except ValueError:
            unread.append(m.start())     # unclosed quote or { }: skip this line and carry on from the next one
            nl = text.find('\n', j)
            if nl < 0:
                break
            i = nl
            continue
        end = _skip_ws(text, nxt)
        if end < len(text) and text[end] not in ",;}" and not _KEY.match(text, end):
            unread.append(m.start())
            reasons[m.start()] = L("装備の値に続く式は使えません", "Unexpected expression after gear value")
            i = nxt
            continue
        if name is not None and not name.strip():
            i = nxt          # an empty item such as head="" is not treated as gear
            continue
        try:
            items.append(Item(key, name, text[j:nxt]))
        except ValueError as ex:
            # Keep the reason for rejecting an expression or field.
            reasons[m.start()] = str(ex)
            unread.append(m.start())
        i = nxt   # name= and augments= inside the table were already handled when the table was read
    # A missing = (neck"..." / neck "..."): a slot name and a value at the start of a line or right after { or ,
    for m in _NO_EQUALS.finditer(text):
        unread.append(m.start(1))
    unread.sort()
    return items, unread, text, reasons


def parse_entries(text):
    """Return every "slot=gear" in the file in order of appearance ([Item, ...]). item= lines (non-gear items) are skipped.
    Gear inside comments (--) isn't read."""
    return _scan(text)[0]


def unread_details(text):
    """List unreadable gear lines."""
    _items, unread, stripped, reasons = _scan(text)
    out = []
    for pos in unread:
        no = stripped.count('\n', 0, pos) + 1
        if not out or out[-1][0] != no:
            # The line text runs from the unread slot name to the end of the line (so even a one-line file shows which item it is)
            end = stripped.find('\n', pos)
            out.append((no, stripped[pos:end if end >= 0 else len(stripped)].strip(), reasons.get(pos)))
        elif reasons.get(pos) and not out[-1][2]:
            out[-1] = (out[-1][0], out[-1][1], reasons[pos])
    return out


def unread_lines(text):
    """Return the lines that look like gear but couldn't be read, as [(line number, line text), ...] (to flag typos made when editing by hand)."""
    return [(no, s) for no, s, _why in unread_details(text)]


def rejected_lines(text):
    """Return entries rejected for unsupported expressions or fields."""
    return [d for d in unread_details(text) if d[2]]


def parse_equipped_set(text):
    """Return the equipped set as {slot: Item}. If a slot appears more than once, the first one is used."""
    result = {}
    for it in parse_entries(text):
        result.setdefault(it.slot, it)
    return result


def parse_inventory(text):
    """Return the inventory list as {slot: [Item, ...]} (duplicates removed)."""
    result = {}
    for it in parse_entries(text):
        lst = result.setdefault(it.slot, [])
        if it not in lst:
            lst.append(it)
    return result


def looks_like_inventory(text):
    """Treat the text as an inventory list if any slot appears twice or more, or if there are item= lines."""
    seen = set()
    for it in parse_entries(text):
        if it.slot in seen:
            return True
        seen.add(it.slot)
    return bool(re.search(r'^\s*item\s*=', strip_comments(text), re.M))


def read_file(path):
    with open(path, 'rb') as f:
        data = f.read()
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        # Japanese exports may use CP932. Report invalid input if neither decoding works.
        try:
            return data.decode('cp932')
        except UnicodeDecodeError as ex:
            raise OSError(L("UTF-8・CP932のどちらでも読めません: ", "Cannot decode as UTF-8 or CP932: ") + str(path) + " (" + str(ex) + ")") from ex


def weapon_candidates(inventory, slot, resdb=None):
    """From an inventory list (the result of parse_inventory), return the weapon candidates usable in that slot.
    main = main lines; sub = sub lines + main lines (for dual-wielding one-handed weapons); range = range lines; ammo = ammo lines."""
    # //gs export all writes one-handed weapons (Burtgang etc.) as sub=, so sub lines are included in the main candidates too.
    # With res available, items that can't go in main (shields, grips) are excluded
    keys = {"main": ["main", "sub"], "sub": ["sub", "main"], "range": ["range"], "ammo": ["ammo"]}.get(slot, [])
    out = []
    for key in keys:
        for it in inventory.get(key, []):
            if slot == "main" and key == "sub" and resdb is not None:
                mask = resdb.item_slots(it.name)
                if mask is not None and not (mask & 1):
                    continue
            cand = Item(slot, it.name, it.raw)
            if cand not in out:
                out.append(cand)
    return out
