"""A small picture of a model on the shelf, drawn here from its file: no Blender, no graphics card.

The packs have no picture for a single model, and a name such as "Father_02" does not say that the
man has a beard. `draw` shows one model, `sheet` many with a number each, so that somebody (a person
or an AI that sees) can say what they are. `mesh` is also what `cast_dye` reads: every face with its
place, its spot in the picture it wears and the bone it hangs on.
"""

from __future__ import annotations

import io
import math
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import cast_files
import config
import fbx_size

MOST_FACES = 120_000
_LIGHT = (-0.45, -0.75, 0.62)        # from the front, the left and above, in metres with z up
PAPER = (232, 234, 238)


class Mesh(NamedTuple):
    """The faces of a model, cut into triangles. Metres, z up, it looks towards -y."""
    at: object                       # (n, 3, 3) corners
    uv: object                       # (n, 3, 2) spots in its picture, v upwards
    bone: object                     # (n,) number of the bone it hangs on most, -1 = none
    bones: tuple[str, ...]           # their names, lower case
    part: object                     # (n,) number of its material
    head: tuple[float, ...] = ()     # where the bone of its head sits: what the packs sell for a head stands there


def _child(reader, node, name: bytes):
    return next((each for each in reader.children(node) if each.name == name), None)


def _numbers(reader, node, name: bytes, kind: str):
    import numpy as np

    found = _child(reader, node, name)
    return np.asarray(reader.numbers(found.values[0]), kind) if found is not None and found.values else np.zeros(0, kind)


def _triangles(corners):
    """Every polygon as a fan: the places of its corners in the list, three by three, and the number of the polygon."""
    import numpy as np

    ends = np.nonzero(corners < 0)[0]
    starts = np.concatenate([[0], ends[:-1] + 1])
    sides = ends - starts + 1
    out, whose = [], []
    for side in np.unique(sides[sides >= 3]):
        which = np.nonzero(sides == side)[0]
        for step in range(1, side - 1):
            first = starts[which]
            out.append(np.stack([first, first + step, first + step + 1], 1))
            whose.append(which)
    if not out:
        return np.zeros((0, 3), "i8"), np.zeros(0, "i8")
    return np.concatenate(out), np.concatenate(whose)


def read(data: bytes) -> Mesh | None:
    """The mesh inside a binary FBX file; None when there is none that can be read."""
    try:
        return _read(data)
    except Exception:                                # noqa: BLE001 - a damaged file has no picture, that is all
        return None


def _read(data: bytes) -> Mesh | None:
    import numpy as np

    if not data.startswith(fbx_size.MAGIC):
        return None
    reader = fbx_size._Reader(data)
    unit, up = 1.0, 1
    shapes, models, names, kinds = {}, {}, {}, {}
    clusters, links, parents = {}, [], {}
    for top in reader.nodes(len(fbx_size.MAGIC) + 6, len(data)):
        if top.name == b"GlobalSettings":
            settings = fbx_size._settings(reader, top)
            unit = float((settings.get(b"UnitScaleFactor") or [1.0])[0])
            up = int((settings.get(b"UpAxis") or [1])[0])
        elif top.name == b"Objects":
            for item in reader.children(top):
                if item.name == b"Geometry" and item.values[2] == b"Mesh":
                    shapes[item.values[0]] = _shape(reader, item)
                elif item.name == b"Model":
                    models[item.values[0]] = fbx_size._placement(fbx_size._settings(reader, item))
                    names[item.values[0]] = fbx_size._plain(item.values[1]).lower()
                    kinds[item.values[0]] = item.values[2]
                elif item.name == b"Deformer":
                    kinds[item.values[0]] = item.values[2]
                    if item.values[2] == b"Cluster":
                        clusters[item.values[0]] = (_numbers(reader, item, b"Indexes", "i8"), _numbers(reader, item, b"Weights", "f8"))
        elif top.name == b"Connections":
            links = [link.values[1:3] for link in reader.children(top) if link.values[0] == b"OO"]
    owner = {}
    skin_of, bones_of = {}, {}
    for child, parent in links:
        if child in shapes and parent in models:
            owner[child] = parent
        elif child in models and parent in models:
            parents[child] = parent
        elif kinds.get(child) == b"Skin" and parent in shapes:
            skin_of[parent] = child
        elif kinds.get(child) == b"Cluster" and kinds.get(parent) == b"Skin":
            bones_of.setdefault(parent, []).append(child)
    bone_of = {parent: names[child] for child, parent in links if child in models and parent in clusters}
    called: dict[str, int] = {}
    ats, uvs, bones, parts = [], [], [], []
    for shape_id, model_id in owner.items():
        points, faces, spots, material = shapes[shape_id]
        if not len(faces):
            continue
        world = fbx_size._times(*models[model_id])
        above, seen = parents.get(model_id), {model_id}
        while above is not None and above not in seen:
            seen.add(above)
            world = fbx_size._times(models[above][0], world)
            above = parents.get(above)
        matrix = np.asarray(world, "f8")
        points = points @ matrix[:, :3].T + matrix[:, 3]
        most, whose = np.zeros(len(points)), np.full(len(points), -1, "i4")
        for cluster in bones_of.get(skin_of.get(shape_id), ()):
            index, weight = clusters[cluster]
            index, weight = index[:len(weight)], weight[:len(index)]
            good = index < len(points)
            index, weight = index[good], weight[good]
            better = weight > most[index]
            most[index[better]] = weight[better]
            whose[index[better]] = called.setdefault(bone_of.get(cluster, ""), len(called))
        ats.append(points[faces])
        uvs.append(spots)
        bones.append(whose[faces[:, 0]] if not len(called) else _of_a_face(whose[faces]))
        parts.append(material)
    if not ats:
        return None
    top = next((number for number in sorted(names) if names[number] == "head"), None)
    if top is not None:
        world, above, seen = models[top][0], parents.get(top), {top}
        while above is not None and above not in seen:
            seen.add(above)
            world, above = fbx_size._times(models[above][0], world), parents.get(above)
        ats.append(np.asarray(world, "f8")[None, None, :, 3])
    at = [each * unit / 100.0 for each in ats]
    # The file calls up y or z; here z is up and the model looks towards us, along -y.
    at = [np.stack([each[..., 0], -each[..., 2], each[..., 1]], -1) if up != 2 else each for each in at]
    head = tuple(float(value) for value in at.pop()[0, 0]) if top is not None else ()
    return Mesh(np.concatenate(at).astype("f4"), np.concatenate(uvs).astype("f4"), np.concatenate(bones), tuple(called), np.concatenate(parts), head)


def _of_a_face(whose):
    """The bone two of three corners hang on, else that of the first."""
    import numpy as np

    return np.where(whose[:, 1] == whose[:, 2], whose[:, 1], whose[:, 0])


def _shape(reader, item) -> tuple:
    """(points, faces as three points, their spots, their material) of one mesh."""
    import numpy as np

    points = _numbers(reader, item, b"Vertices", "f8").reshape(-1, 3)
    corners = _numbers(reader, item, b"PolygonVertexIndex", "i8")
    fans, polygon = _triangles(corners)
    if len(fans) > MOST_FACES:
        raise ValueError("too large for a small picture")
    whole = np.where(corners < 0, -corners - 1, corners)
    spots = np.zeros((len(fans), 3, 2))
    layer = _child(reader, item, b"LayerElementUV")
    if layer is not None and len(fans):
        uv, order = _numbers(reader, layer, b"UV", "f8").reshape(-1, 2), _numbers(reader, layer, b"UVIndex", "i8")
        by_corner = _child(reader, layer, b"MappingInformationType")
        place = fans if by_corner is None or by_corner.values[0] == b"ByPolygonVertex" else whole[fans]
        place = order[np.minimum(place, len(order) - 1)] if len(order) else place
        if len(uv):
            spots = uv[np.clip(place, 0, len(uv) - 1)]
    material = np.zeros(len(fans), "i4")
    layer = _child(reader, item, b"LayerElementMaterial")
    if layer is not None and len(fans):
        numbers = _numbers(reader, layer, b"Materials", "i4")
        if len(numbers) == len(np.unique(polygon)) or len(numbers) > 1:
            material = numbers[np.minimum(polygon, len(numbers) - 1)]
    return points, whole[fans], spots, material


@lru_cache(maxsize=24)
def _mesh(path: str, member: str) -> Mesh | None:
    pack = cast_files._open_pack(path)
    return read(cast_files._read_member(pack, member))


def mesh(pack_id: str, member: str) -> Mesh | None:
    """The mesh of a model in a pack; None when it cannot be read right now."""
    try:
        return _mesh(str(Path(config.USB_ROOT) / pack_id), member)
    except Exception:                                # noqa: BLE001
        return None


def _finished(path: Path) -> tuple[Mesh, list] | None:
    """The mesh of a finished model (.glb) and the picture of every material."""
    import numpy as np
    from PIL import Image

    import glb
    import posters

    document, binary = glb.read(path)
    ats, uvs, parts = [], [], []
    for each in document.get("meshes") or []:
        for primitive in each["primitives"]:
            marks = primitive.get("attributes") or {}
            if primitive.get("mode", 4) != 4 or "indices" not in primitive or "POSITION" not in marks:
                continue
            face = posters._numbers(document, binary, primitive["indices"]).reshape(-1, 3).astype("i8")
            at = posters._numbers(document, binary, marks["POSITION"])[face].astype("f4")
            ats.append(np.stack([at[..., 0], -at[..., 2], at[..., 1]], -1))
            uv = posters._numbers(document, binary, marks["TEXCOORD_0"])[face].astype("f4") if "TEXCOORD_0" in marks else np.zeros((len(face), 3, 2), "f4")
            uvs.append(np.stack([uv[..., 0], 1.0 - uv[..., 1]], -1))
            parts.append(np.full(len(face), primitive.get("material", 0), "i4"))
        if each is (document.get("meshes") or [])[0] and sum(map(len, ats)) > 500 and not any("JOINTS_0" in (p.get("attributes") or {}) for p in each["primitives"]):
            break                                    # the other meshes are its shapes for far away
    pictures = []
    for material in document.get("materials") or []:
        skin = material.get("pbrMetallicRoughness") or {}
        tint = [min(1.0, max(0.0, value)) ** (1 / 2.2) for value in (skin.get("baseColorFactor") or [1, 1, 1, 1])[:3]]
        found = skin.get("baseColorTexture")
        picture = None
        if found:
            image = document["images"][document["textures"][found["index"]].get("source", 0)]
            if "bufferView" in image:
                view = document["bufferViews"][image["bufferView"]]
                start = view.get("byteOffset", 0)
                with Image.open(io.BytesIO(binary[start:start + view["byteLength"]])) as opened:
                    picture = opened.convert("RGBA").resize((min(opened.width, 512), min(opened.height, 512)))
        pictures.append((picture, tuple(int(255 * value) for value in tint)))
    if not ats:
        return None
    return Mesh(np.concatenate(ats), np.concatenate(uvs), np.zeros(sum(map(len, ats)), "i4"), (), np.concatenate(parts)), pictures


def colours(model: Mesh, picture) -> object:
    """The colour every face shows in its middle, (n, 3) 0 to 255."""
    import numpy as np

    spots = model.uv.mean(1)
    pixels = np.asarray(picture.convert("RGB"))
    high, wide = pixels.shape[:2]
    return pixels[((1.0 - spots[:, 1] % 1.0) * high).astype("i8") % high, (spots[:, 0] % 1.0 * wide).astype("i8") % wide]


def rests(model: Mesh) -> float:
    """How high other things stand on it, as a part of its whole height: 0.75 for a stove with a panel at its back, 1.0 for a table.
    The highest of its large level areas; what lies near the floor does not count."""
    import numpy as np

    at = model.at.astype("f8")
    low, high = float(at[..., 2].min()), float(at[..., 2].max())
    across = np.cross(at[:, 1] - at[:, 0], at[:, 2] - at[:, 0])
    size = np.linalg.norm(across, axis=1)
    level = (size > 0) & (np.abs(across[:, 2]) > 0.97 * size)
    if high <= low or not level.any():
        return 1.0
    where = (at[level][..., 2].mean(1) - low) / (high - low)
    areas = np.bincount((where * 50).round().astype("i8"), weights=size[level], minlength=51)
    areas = areas + np.append(areas[1:], 0.0)           # a top that lies between two steps
    areas[:13] = 0.0
    if areas.max() <= 0:
        return 1.0
    step = int(np.nonzero(areas >= 0.6 * areas.max())[0][-1])
    near = np.abs(where * 50 - step) <= 1.5
    return round(float(np.average(where[near], weights=size[level][near])), 2) if near.any() else 1.0


def _seen_from(at, turn: float, tip: float):
    """Turned about the upright axis and tipped towards us, in degrees. x right, y away, z up."""
    import numpy as np

    a, b = math.radians(turn), math.radians(tip)
    x = at[..., 0] * math.cos(a) - at[..., 1] * math.sin(a)
    y = at[..., 0] * math.sin(a) + at[..., 1] * math.cos(a)
    z = at[..., 2]
    return np.stack([x, y * math.cos(b) - z * math.sin(b), y * math.sin(b) + z * math.cos(b)], -1)


def draw(model: Mesh, paint, size: tuple[int, int] = (200, 280), *, turn: float = 24.0, tip: float = 8.0, only=None, box=None):
    """One model on light grey. ``paint``: (n, 3) colours of its faces, or a picture it wears.

    ``only``: which faces, ``box``: (low, high) corners of what shall fill the picture (default: all of it)."""
    import numpy as np
    from PIL import Image

    twice = 2
    wide, high = size[0] * twice, size[1] * twice
    pixels = None if isinstance(paint, np.ndarray) else np.asarray(paint.convert("RGB"))
    faces = np.arange(len(model.at)) if only is None else np.nonzero(only)[0]
    at = _seen_from(model.at[faces], turn, tip)
    frame = at.reshape(-1, 3) if box is None else _seen_from(np.asarray([[box[i][0], box[j][1], box[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)], "f4"), turn, tip)
    low, far = frame.min(0), frame.max(0)
    scale = min(wide * 0.94 / max(far[0] - low[0], 1e-6), high * 0.94 / max(far[2] - low[2], 1e-6))
    x = (at[..., 0] - (low[0] + far[0]) / 2) * scale + wide / 2
    y = high / 2 - (at[..., 2] - (low[2] + far[2]) / 2) * scale
    across = np.cross(at[:, 1] - at[:, 0], at[:, 2] - at[:, 0])
    normal = across / np.maximum(np.linalg.norm(across, axis=1, keepdims=True), 1e-9)
    light = np.asarray(_LIGHT) / np.linalg.norm(_LIGHT)
    bright = 0.62 + 0.42 * np.abs(normal @ light)
    # Every face becomes so many dots that no gap is left, nearer dots cover farther ones.
    area = np.abs((x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])) / 2
    edge = np.maximum(np.hypot(x[:, 1] - x[:, 0], y[:, 1] - y[:, 0]), np.hypot(x[:, 2] - x[:, 0], y[:, 2] - y[:, 0]))
    dots = np.clip((area * 2.4 + edge * 1.2).astype("i8") + 1, 1, 60_000)
    whose = np.repeat(np.arange(len(faces)), dots)
    step = np.arange(len(whose)) - np.repeat(np.cumsum(dots) - dots, dots)
    u = (step * 0.7548776662466927 + 0.5) % 1.0      # an even scatter without luck
    v = (step * 0.5698402909980532 + 0.5) % 1.0
    out = u + v > 1
    u, v = np.where(out, 1 - u, u), np.where(out, 1 - v, v)

    def between(values):
        return values[whose, 0] + u * (values[whose, 1] - values[whose, 0]) + v * (values[whose, 2] - values[whose, 0])

    px, py, depth = between(x).astype("i8"), between(y).astype("i8"), between(at[..., 1])
    inside = (px >= 0) & (px < wide) & (py >= 0) & (py < high)
    if pixels is None:
        shown = paint[faces][whose].astype("f4")
    else:
        spots = model.uv[faces]
        su, sv = between(spots[..., 0]) % 1.0, between(spots[..., 1]) % 1.0
        shown = pixels[((1.0 - sv) * pixels.shape[0]).astype("i8") % pixels.shape[0], (su * pixels.shape[1]).astype("i8") % pixels.shape[1]].astype("f4")
    shown = np.clip(shown * bright[whose][:, None], 0, 255).astype("u1")
    order = np.argsort(-depth[inside], kind="stable")
    canvas = np.empty((high, wide, 3), "u1")
    canvas[:] = PAPER
    canvas[py[inside][order], px[inside][order]] = shown[inside][order]
    return Image.fromarray(canvas).resize(size, Image.BOX)


def of(pack_id: str, member: str, *, texture: str | None = None, size: tuple[int, int] = (200, 280), turn: float = 24.0, tip: float = 8.0, head: bool = False):
    """The picture of a model on the shelf, a pack's or a finished one; None when it cannot be drawn. ``head``: only its head, larger."""
    if member.lower().endswith(".glb"):
        return _of_finished(Path(pack_id) / member, size, turn, tip, head)
    model, facts = mesh(pack_id, member), cast_files.read_facts(pack_id, member)
    texture = texture or (facts.texture if facts else None)
    if model is None:
        return None
    return _drawn(model, _paint(pack_id, texture), size, turn, tip, head)


def somebody(pack_id: str, member: str, *, size: tuple[int, int] = (250, 420)):
    """One person so that somebody can describe them: the body without the ends of the arms, and the head once more, larger."""
    from PIL import Image

    model = mesh(pack_id, member)
    if model is None:
        return None
    low, high = model.at.reshape(-1, 3).min(0), model.at.reshape(-1, 3).max(0)
    middle, tall, wide = (low[0] + high[0]) / 2, high[2] - low[2], int(size[0] * 0.6)
    half = tall * wide / size[1] / 2
    texture = cast_files.read_facts(pack_id, member)
    paint = _paint(pack_id, texture.texture if texture else None)
    body = _drawn(model, paint, (wide, size[1]), 16, 3, False, box=((middle - half, low[1], low[2]), (middle + half, high[1], high[2])))
    head = _drawn(model, paint, (size[0] - wide, size[0] - wide), 16, 3, True)
    out = Image.new("RGB", size, PAPER)
    out.paste(body, (0, 0))
    if head is not None:
        out.paste(head, (wide, 0))
    return out


def _paint(pack_id: str, texture: str | None):
    import cast_colour

    try:
        return cast_colour._picture(pack_id, texture) if texture else None
    except Exception:                                # noqa: BLE001 - then it is grey
        return None


def _of_finished(path: Path, size, turn, tip, head):
    import numpy as np

    found = _finished(path)
    if found is None:
        return None
    model, pictures = found
    paint = np.full((len(model.at), 3), 160, "u1")
    for number, (picture, tint) in enumerate(pictures):
        mine = model.part == number
        if mine.any():
            part = model._replace(at=model.at[mine], uv=model.uv[mine], bone=model.bone[mine], part=model.part[mine])
            paint[mine] = np.clip(colours(part, picture) * (np.asarray(tint) / 255.0), 0, 255) if picture is not None else tint
    return _drawn(model, paint, size, turn, tip, head)


def _drawn(model: Mesh, paint, size, turn, tip, head, box=None):
    import numpy as np

    if paint is None:
        paint = np.full((len(model.at), 3), 170, "u1")
    if not head:
        return draw(model, paint, size, turn=turn, tip=tip, box=box)
    top, bottom = float(model.at[..., 2].max()), float(model.at[..., 2].min())
    tall = 0.23 * (top - bottom)
    on = model.at[..., 2].min(1) > top - tall
    if not on.any():
        return None
    middle = np.median(model.at[on].reshape(-1, 3), 0)
    half = tall / 2
    return draw(model, paint, size, turn=turn, tip=tip, only=model.at[..., 2].max(1) > top - 1.25 * tall,
                box=((middle[0] - half, middle[1] - half, top - tall), (middle[0] + half, middle[1] + half, top)))


def sheet(cells: list[tuple[str, object]], *, columns: int = 6, size: tuple[int, int] = (200, 280), title: str = ""):
    """Many pictures on one sheet, each with its words below it."""
    from PIL import Image, ImageDraw, ImageFont

    line, top = 18, 26 if title else 0
    rows = max(1, math.ceil(len(cells) / columns))
    most = max((text.count("\n") + 1 for text, _ in cells), default=1)
    tall = size[1] + 6 + line * most
    out = Image.new("RGB", (columns * (size[0] + 8), top + rows * tall), (250, 250, 250))
    pen, font = ImageDraw.Draw(out), ImageFont.load_default(14)
    if title:
        pen.text((8, 5), title, fill=(20, 20, 20), font=ImageFont.load_default(16))
    for number, (text, picture) in enumerate(cells):
        left, high = number % columns * (size[0] + 8) + 4, top + number // columns * tall
        if picture is not None:
            out.paste(picture, (left + (size[0] - picture.width) // 2, high))
        else:
            pen.rectangle((left, high, left + size[0], high + size[1]), outline=(190, 190, 190))
            pen.text((left + 10, high + size[1] // 2), "nothing", fill=(150, 150, 150), font=font)
        for row, words in enumerate(text.split("\n")):
            pen.text((left + 2, high + size[1] + 3 + row * line), words[: size[0] // 7], fill=(30, 30, 30), font=font)
    return out
