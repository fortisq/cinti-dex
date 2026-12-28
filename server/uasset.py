"""Minimal Unreal Engine .uasset / .umap inspector.

Unreal packages are a proprietary binary format, but the package summary and
name table at the start of the file are enough to identify the asset class
(Texture2D, StaticMesh, Blueprint, Material, ...). Many packages also embed a
small JPEG/PNG thumbnail used by the editor's Content Browser — we extract that
so the catalog can show a real preview instead of a generic icon.
"""

from __future__ import annotations

import base64
import io
import struct

try:
    from PIL import Image
    _HAVE_PIL = True
except Exception:  # Pillow optional
    _HAVE_PIL = False

PNG_SIG = b"\x89PNG\r\n\x1a\n"
JPG_SIG = b"\xff\xd8\xff"

# Filename-prefix -> Unreal class (used when the token is present in the name table)
PREFIX_CLASS = [
    ("WBP_", "WidgetBlueprint"),
    ("ABP_", "AnimBlueprint"),
    ("BP_", "Blueprint"),
    ("MI_", "MaterialInstanceConstant"),
    ("M_", "Material"),
    ("T_", "Texture2D"),
    ("SM_", "StaticMesh"),
    ("SKM_", "SkeletalMesh"),
    ("SK_", "SkeletalMesh"),
    ("A_", "AnimSequence"),
    ("NS_", "NiagaraSystem"),
    ("P_", "ParticleSystem"),
    ("DT_", "DataTable"),
    ("PHYS_", "PhysicsAsset"),
    ("S_", "Skeleton"),
]

CLASS_PRIORITY = [
    "Texture2D", "StaticMesh", "SkeletalMesh", "MaterialInstanceConstant",
    "Material", "Blueprint", "WidgetBlueprint", "AnimBlueprint", "AnimSequence",
    "NiagaraSystem", "ParticleSystem", "SoundWave", "SoundCue", "DataTable",
    "Skeleton", "PhysicsAsset", "World",
]


def _read_fstring(b: bytes, p: int) -> tuple[str, int]:
    if p + 4 > len(b):
        raise ValueError("eof")
    (n,) = struct.unpack_from("<i", b, p)
    p += 4
    if n == 0:
        return "", p
    if n < 0:
        cnt = -n
        if p + cnt * 2 > len(b):
            raise ValueError("eof")
        return b[p:p + cnt * 2].decode("utf-16-le", "replace").rstrip("\x00"), p + cnt * 2
    if p + n > len(b):
        raise ValueError("eof")
    return b[p:p + n].decode("utf-8", "replace").rstrip("\x00"), p + n


def _parse_summary(b: bytes):
    if len(b) < 24:
        return None
    tag, legacy = struct.unpack_from("<Ii", b, 0)
    if tag != 0x9E2A83C1:
        return None
    p = 8
    info: dict = {"legacy": legacy}
    if legacy != 0:
        (ue3,) = struct.unpack_from("<i", b, p)
        p += 4
        info["ue3"] = ue3
        if legacy <= -8:
            (ue5,) = struct.unpack_from("<i", b, p)
            p += 4
            info["ue5"] = ue5
        ue4, lic = struct.unpack_from("<ii", b, p)
        p += 8
        info["ue4"] = ue4
        info["licensee"] = lic
        (ncv,) = struct.unpack_from("<i", b, p)
        p += 4
        if ncv < 0 or ncv > 1000:
            return None
        info["custom_versions"] = ncv
        p += ncv * 20
    (total,) = struct.unpack_from("<i", b, p)
    p += 4
    pkg, p = _read_fstring(b, p)
    (flags,) = struct.unpack_from("<I", b, p)
    p += 4
    name_count, name_off = struct.unpack_from("<ii", b, p)
    p += 8
    info.update(total_header=total, package_name=pkg, flags=flags,
                name_count=name_count, name_offset=name_off)
    return info


def _parse_summary_legacy9(b: bytes):
    """Fallback for UE 5.4+ (legacy -9), whose summary layout moved.

    The package-name FString still precedes PackageFlags/NameCount/NameOffset,
    so locate it and read the name table from there.
    """
    for root in (b"/Game/", b"/Engine/", b"/Script/", b"/Plugin/"):
        start = 0
        while True:
            idx = b.find(root, start)
            if idx < 0 or idx < 4:
                break
            start = idx + 1
            try:
                (ln,) = struct.unpack_from("<i", b, idx - 4)
            except Exception:
                continue
            if not (4 < ln < 512) or idx + ln > len(b):
                continue
            raw = b[idx:idx + ln]
            if raw.count(b"\x00", len(raw) - 1) != 1:
                continue
            name = raw.decode("utf-8", "replace").rstrip("\x00")
            if not name.startswith(root.decode("utf-8")):
                continue
            q = idx + ln
            try:
                flags = struct.unpack_from("<I", b, q)[0]
                nc, no = struct.unpack_from("<ii", b, q + 4)
            except Exception:
                continue
            if 0 < nc < 1_000_000 and 0 < no < len(b):
                return {"legacy": -9, "package_name": name, "flags": flags,
                        "name_count": nc, "name_offset": no}
    return None


def _read_names(b: bytes, count: int, off: int) -> list[str]:
    out: list[str] = []
    if not (0 < off < len(b)) or count <= 0:
        return out
    p = off
    for _ in range(min(count, 200_000)):
        try:
            s, p = _read_fstring(b, p)
        except Exception:
            break
        p += 4  # name hash
        out.append(s)
        if p >= len(b):
            break
    return out


def _guess_class(names: list[str], package_name: str, filename: str) -> str:
    base = (filename or package_name or "").rsplit("/", 1)[-1]
    stem = base.rsplit(".", 1)[0].upper()
    name_set = set(names)

    if base.lower().endswith(".umap"):
        return "Level"

    for pref, cls in PREFIX_CLASS:
        if stem.startswith(pref.upper()) and cls in name_set:
            return cls
    for cls in CLASS_PRIORITY:
        if cls in name_set:
            return cls
    return "Asset"


def _valid_size(cand: bytes):
    if not _HAVE_PIL:
        return None
    try:
        im = Image.open(io.BytesIO(cand))
        im.load()
        return im.size
    except Exception:
        return None


def find_thumbnail(data: bytes):
    """Return (bytes, mime, (w, h)) for the largest embedded thumbnail, or None."""
    found = []
    # PNG candidates
    pos = 0
    while len(found) < 16:
        j = data.find(PNG_SIG, pos)
        if j < 0:
            break
        end = data.find(b"IEND", j)
        if end < 0:
            break
        cand = data[j:end + 8]
        sz = _valid_size(cand)
        if sz:
            found.append((sz[0] * sz[1], cand, "image/png", sz))
        pos = j + 8
    # JPEG candidates
    pos = 0
    while len(found) < 32:
        j = data.find(JPG_SIG, pos)
        if j < 0:
            break
        end = data.find(b"\xff\xd9", j)
        if end > 0:
            cand = data[j:end + 2]
            sz = _valid_size(cand)
            if sz:
                found.append((sz[0] * sz[1], cand, "image/jpeg", sz))
        pos = j + 3

    if not found:
        return None
    found.sort(key=lambda x: x[0], reverse=True)
    _, cand, mime, sz = found[0]
    return cand, mime, sz


def inspect_uasset_bytes(data: bytes, filename: str = "") -> dict:
    """Inspect raw .uasset/.umap bytes and return a JSON-serialisable dict."""
    result = {"filename": filename, "is_unreal": False, "class": "Asset",
              "package_name": "", "thumbnail": None, "name_count": 0, "names": []}
    try:
        info = _parse_summary(data)
    except Exception:
        info = None
    if not info:
        # UE 5.4+ packages use a newer summary layout; recover the name table
        try:
            info = _parse_summary_legacy9(data)
        except Exception:
            info = None
    if not info:
        result["error"] = "Not a recognised Unreal package"
        return result

    names = _read_names(data, info.get("name_count", 0), info.get("name_offset", 0))
    cls = _guess_class(names, info.get("package_name", ""), filename)
    thumb = find_thumbnail(data[:64 * 1024 * 1024])

    result.update({
        "is_unreal": True,
        "package_name": info.get("package_name", ""),
        "class": cls,
        "ue4": info.get("ue4"),
        "ue5": info.get("ue5"),
        "legacy": info.get("legacy"),
        "custom_versions": info.get("custom_versions"),
        "name_count": len(names),
        "names": [n for n in names[:120] if len(n) < 96],
    })
    if thumb:
        cand, mime, sz = thumb
        result["thumbnail"] = "data:%s;base64,%s" % (mime, base64.b64encode(cand).decode("ascii"))
        result["thumbnail_size"] = [sz[0], sz[1]]
    return result