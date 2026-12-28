"""Turn a text FBX file into the binary form Blender can open.

Some artists' files (most movements of the POLYGON dogs) were saved as text. Blender only
reads the binary form. Both hold the same tree: a node has a name, values and children.
"""

from __future__ import annotations

import re
import struct
import zlib

MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
_TOKEN = re.compile(
    rb'"(?P<text>[^"]*)"|(?P<open>\{)|(?P<close>\})|\*(?P<count>\d+)|(?P<name>[A-Za-z_][\w|]*):'
    rb'|(?P<number>[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(?:#\w+)?|[-+]?nan|[-+]?inf)|(?P<word>[A-Za-z]\w*)'
    rb'|(?P<comment>;[^\n]*)|(?P<line>\n)')
# Arrays of whole numbers; every other array holds fractions.
_LONG = {b"KeyTime"}
_WHOLE = {b"KeyAttrFlags", b"KeyAttrRefCount", b"Indexes", b"PolygonVertexIndex", b"Edges",
          b"Materials", b"NormalsIndex", b"UVIndex", b"ColorIndex", b"Smoothing"}
# Nodes whose first value is a long number even when it is small.
_IDS = {b"NodeAttribute", b"Model", b"AnimationCurve", b"AnimationCurveNode", b"AnimationStack",
        b"AnimationLayer", b"Geometry", b"Deformer", b"Material", b"Texture", b"Video", b"Pose", b"C"}
_SINGLE = {b"KeyValueFloat", b"KeyAttrDataFloat"}
# Types of a property ("P" line) that hold whole numbers; every other number is a fraction.
_WHOLE_TYPES = {b"int": b"I", b"Integer": b"I", b"enum": b"I", b"bool": b"I", b"Bool": b"I", b"Short": b"I",
                b"KTime": b"L", b"ULongLong": b"L", b"LongLong": b"L", b"UInt64": b"L"}


def is_text(data: bytes) -> bool:
    return not data.startswith(MAGIC[:18]) and b"FBXHeaderExtension" in data[:4000]


class _Node:
    __slots__ = ("name", "values", "children")

    def __init__(self, name: bytes):
        self.name, self.values, self.children = name, [], []


def _parse(data: bytes) -> list[_Node]:
    top = _Node(b"")
    stack, node, last, array = [top], None, top, False
    for token in _TOKEN.finditer(data):
        kind = token.lastgroup
        if kind == "comment" or kind == "line":
            continue
        value = token.group(kind)
        if kind == "name":
            node = _Node(value)
            stack[-1].children.append(node)
        elif kind == "open":
            stack.append(node)
        elif kind == "close":
            stack.pop()
            node = None
        elif node is None:
            raise ValueError("not an FBX text file")
        elif kind == "count":
            continue                 # how many numbers follow; they are counted when written
        elif kind == "number":
            node.values.append(value)
        else:
            node.values.append((value,))
    if len(stack) != 1:
        raise ValueError("the FBX text file ends too early")
    return top.children


def _text(value: bytes) -> bytes:
    """"AnimCurve::jaw" is "jaw\\0\\1AnimCurve" in the binary form."""
    before, mark, after = value.partition(b"::")
    if mark and re.fullmatch(rb"[A-Za-z]+", before):
        value = after + b"\x00\x01" + before
    return b"S" + struct.pack("<I", len(value)) + value


def _number(value: bytes, code: bytes) -> bytes:
    if code == b"D":
        return b"D" + struct.pack("<d", float(re.sub(rb"#.*", b"", value)))
    whole = int(float(value)) if re.search(rb"[.eE]", value) else int(value)
    return code + struct.pack("<i" if code == b"I" else "<q", whole)


def _array(name: bytes, values: list[bytes]) -> bytes:
    if name in _LONG:
        code, pack, numbers = b"l", "q", [int(value) for value in values]
    elif name in _WHOLE:
        code, pack, numbers = b"i", "i", [int(value) for value in values]
    else:
        code, pack = (b"f", "f") if name in _SINGLE else (b"d", "d")
        numbers = [float(re.sub(rb"#.*", b"", value)) for value in values]
    raw = zlib.compress(struct.pack(f"<{len(numbers)}{pack}", *numbers), 1)
    return code + struct.pack("<III", len(numbers), 1, len(raw)) + raw


def _values(node: _Node) -> list[bytes]:
    array = next((child for child in node.children if child.name == b"a"), None)
    if array is not None:
        return [_array(node.name, array.values)]
    code = None
    if node.name == b"P":
        kind = node.values[1][0] if len(node.values) > 1 and isinstance(node.values[1], tuple) else b""
        code = _WHOLE_TYPES.get(kind, b"D")
    return [_text(value[0]) if isinstance(value, tuple) else _number(
                value, code or (b"D" if re.search(rb"[.eE#n]", value) or node.name == b"Default" else
                                b"L" if abs(int(value)) > 0x7FFFFFFF or node.name in _IDS else b"I"))
            for value in node.values]


def _write(node: _Node, at: int) -> bytes:
    """The node as it stands at this place in the file (offsets count from its start)."""
    values = _values(node)
    body = b"".join(values)
    children = [child for child in node.children if child.name != b"a"]
    start = at + 13 + len(node.name) + len(body)
    inside, place = [], start
    for child in children:
        part = _write(child, place)
        inside.append(part)
        place += len(part)
    if children or not values:
        inside.append(b"\0" * 13)
        place += 13
    return struct.pack("<IIIB", place, len(values), len(body), len(node.name)) + node.name + body \
        + b"".join(inside)


def to_binary(data: bytes) -> bytes:
    """The same file in the binary form (version 7.4). Raises ValueError when it is no FBX text."""
    out = [MAGIC + struct.pack("<I", 7400)]
    at = len(out[0])
    for node in _parse(data):
        part = _write(node, at)
        out.append(part)
        at += len(part)
    return b"".join(out) + b"\0" * 13
