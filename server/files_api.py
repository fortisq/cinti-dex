"""Archive preview and selection-download API.

One owner for zip / unitypackage / uasset / RAR / audio preview and the
streamed selection downloads. The routes already start with ``/api``; :mod:`app`
mounts this router next to the other feature routers.

Preview helpers keep their caches here (thumbnails, zip indexes, uasset info)
so the app module only wires routers and the catalogue routes.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import html
import io
import json
import os
import posixpath
import re
import secrets
import subprocess
import tarfile
import threading
import time
import zipfile
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from zipstream import ZipStream

from config import USB_ROOT, abs_path, friendly_name, rel_path
import database
import uasset as ue

try:
    from PIL import Image, ImageDraw, ImageStat, ImageOps, ImageEnhance
    _HAVE_PIL = True
except Exception:  # Pillow optional
    _HAVE_PIL = False

try:
    import soundfile as sf
    _HAVE_SF = True
except Exception:
    _HAVE_SF = False

router = APIRouter(tags=["archive-preview"])

DEX_DIR = Path(__file__).resolve().parent.parent
CACHE_DIR = DEX_DIR / "cache"
UNITY_CACHE = CACHE_DIR / "unity"
UNITY_CACHE.mkdir(parents=True, exist_ok=True)
_unity_lock = threading.Lock()
_uasset_cache: dict = {}


# ---------------- Asset file download / preview ----------------

@router.get("/api/file/{rel_path:path}")
def get_file(rel_path: str):
    """Serve the actual asset file (for preview/download)."""
    full = abs_path(rel_path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")
    return FileResponse(path=str(full), filename=full.name)


# ---------------- Zip browsing (server-side, handles huge zips) ----------------

@router.get("/api/zip/list")
def zip_list(path: str):
    """List a zip's contents without downloading/extracting it (reads central dir only).
    Works instantly even for multi-GB archives."""
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Zip not found")
    if full.suffix.lower() not in (".zip", ".unitypackage"):
        raise HTTPException(status_code=400, detail="Not a zip file")
    try:
        with zipfile.ZipFile(full) as zf:
            files = [
                {"name": i.filename, "size": i.file_size}
                for i in zf.infolist() if not i.is_dir()
            ]
        return {"files": files, "count": len(files)}
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Not a valid zip archive")


@router.get("/api/zip/file")
def zip_file(path: str, member: str, thumb: bool = False, wave: bool = False):
    """Stream a single file out of a zip without extracting the whole archive.
    With thumb=true, return a downscaled PNG thumbnail (used by grid cards).
    With wave=true, return a waveform image for an audio member."""
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Zip not found")
    try:
        zf = zipfile.ZipFile(full)
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Not a valid zip archive")
    try:
        info = zf.getinfo(member)
    except KeyError:
        raise HTTPException(status_code=404, detail="Member not found in zip")

    if thumb:
        try:
            st = full.stat()
            cache_key = ("member", str(full), st.st_mtime_ns, st.st_size, member)
            cached = _thumb_cache.get(cache_key)
            if cached is not None:
                zf.close()
                return Response(content=cached, media_type="image/png",
                                headers={"Cache-Control": "max-age=86400"})

            ext_l = member.lower().rsplit(".", 1)[-1]
            if ext_l in ("tsx", "tmx"):
                tiled = _tiled_image_from_zip(zf, member)
                t = _make_thumb(tiled, max_px=320) if tiled else None
                zf.close()
                if t:
                    _thumb_cache[cache_key] = t
                    return Response(content=t, media_type="image/png",
                                    headers={"Cache-Control": "max-age=86400"})
                return Response(content=_PLACEHOLDER_SVG, media_type="image/svg+xml",
                                headers={"Cache-Control": "no-store"})

            with zf.open(info) as f:
                data = f.read()
            cached = _make_thumb(data, max_px=320)
            if cached is None:
                cached = data
            _thumb_cache[cache_key] = cached
            if len(_thumb_cache) > 800:
                _thumb_cache.clear()
                _thumb_cache[cache_key] = cached
            zf.close()
            return Response(content=cached, media_type="image/png",
                            headers={"Cache-Control": "max-age=86400"})
        except Exception:
            try:
                zf.close()
            except Exception:
                pass
            raise HTTPException(status_code=500, detail="Could not make thumbnail")

    if wave:
        try:
            if info.file_size > 60 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Audio member too large")
            with zf.open(info) as f:
                data = f.read()
            zf.close()
            if _HAVE_SF:
                try:
                    samples, _ = sf.read(io.BytesIO(data), frames=44100 * 8,
                                         dtype="float32", always_2d=True)
                    png = _waveform_from_audio(samples)
                    if png:
                        return Response(content=png, media_type="image/png",
                                        headers={"Cache-Control": "max-age=86400"})
                except Exception:
                    pass
            return Response(content=_AUDIO_SVG, media_type="image/svg+xml",
                            headers={"Cache-Control": "max-age=86400"})
        except HTTPException:
            raise
        except Exception:
            try:
                zf.close()
            except Exception:
                pass
            raise HTTPException(status_code=500, detail="Could not read audio member")

    def iter_chunks():
        try:
            with zf.open(info) as f:
                while True:
                    chunk = f.read(1024 * 256)
                    if not chunk:
                        break
                    yield chunk
        finally:
            zf.close()

    return StreamingResponse(
        iter_chunks(),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{Path(member).name}"'},
    )


IMG_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".tga", ".bmp", ".dds", ".psd", ".tif", ".tiff")
_thumb_cache: dict = {}
_texture_cache: dict = {}

_PLACEHOLDER_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256"></svg>'
)


def _make_thumb(data: bytes, max_px: int = 420) -> bytes | None:
    """Downscale image bytes to a small PNG thumbnail (cached-friendly)."""
    if not _HAVE_PIL:
        return None
    try:
        im = Image.open(io.BytesIO(data))
        im = im.convert("RGBA")
        im.thumbnail((max_px, max_px), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, format="PNG", optimize=True)
        return out.getvalue()
    except Exception:
        return None


def _image_is_flat(data: bytes, min_std: float = 2.5) -> bool:
    """True for blank/flat thumbnails (solid grey, black, etc.)."""
    if not _HAVE_PIL:
        return False
    try:
        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.thumbnail((64, 64))
        st = ImageStat.Stat(im)
        return (sum(st.stddev) / 3) < min_std
    except Exception:
        return False


def _norm_member_stem(name: str) -> str:
    """Normalise a filename so size-suffixed siblings compare equal.

    Tiled TSX files often reference ``tree wall (bare).png`` while the pack
    stores ``tree wall (bare) 128x128.png``.
    """
    base = name.rsplit("/", 1)[-1].lower()
    base = base.rsplit(".", 1)[0]
    base = re.sub(r"[_\- ]?\d{2,5}\s*x\s*\d{2,5}", "", base)
    base = re.sub(r"[_\- ]?\d{2,5}\s*px\b", "", base)
    base = re.sub(r"@\d+x", "", base)
    base = re.sub(r"[^a-z0-9]+", " ", base).strip()
    return base


def _find_zip_member(zf: zipfile.ZipFile, target: str):
    names = zf.namelist()
    if target in names:
        return target
    low = target.lower()
    for n in names:
        if n.lower() == low:
            return n
    base = target.rsplit("/", 1)[-1].lower()
    for n in names:
        if n.lower() == base or n.lower().endswith("/" + base):
            return n
    # Tiled tilesets frequently point at an un-suffixed name while the actual
    # image is stored as "... 128x128.png" / "..._512px.png". Match those.
    if low.endswith(IMG_SUFFIXES):
        ext = low.rsplit(".", 1)[-1]
        want = _norm_member_stem(target)
        want_t = set(want.split())
        want_dir = target.rsplit("/", 1)[0].lower() if "/" in target else ""
        want_leaf = want_dir.rsplit("/", 1)[-1]
        cands = []
        if want_t:
            for n in names:
                nl = n.lower()
                if not nl.endswith("." + ext):
                    continue
                cand_t = set(_norm_member_stem(n).split())
                if not cand_t:
                    continue
                common = len(want_t & cand_t)
                dist = len(want_t ^ cand_t)
                if common == 0:
                    continue
                # Exact after size-normalisation wins; otherwise allow a close
                # variant such as "castle dungeon" -> "castle dungeon v01".
                if dist > max(2, len(want_t) // 2) or common < max(2, len(want_t) - 2):
                    continue
                n_dir = nl.rsplit("/", 1)[0] if "/" in nl else ""
                same = 2 if n_dir == want_dir else (1 if want_leaf and n_dir.endswith("/" + want_leaf) else 0)
                try:
                    size = zf.getinfo(n).file_size
                except Exception:
                    size = 0
                cands.append((dist, -same, -size, n))
        if cands:
            return min(cands)[3]
    return None


def _resolve_zip_path(reference_member: str, src: str) -> str:
    base = reference_member.rsplit("/", 1)[0] if "/" in reference_member else ""
    return posixpath.normpath(posixpath.join(base, src)).replace("\\", "/").lstrip("/")


def _tiled_image_from_zip(zf: zipfile.ZipFile, member: str):
    """TSX/TMX are Tiled XML files; return the real tileset image they reference."""
    try:
        txt = zf.read(member).decode("utf-8", "replace")
        low = member.lower()
        if low.endswith(".tmx"):
            m = re.search(r'<tileset[^>]*\bsource=["\']([^"\']+)', txt)
            if m:
                source = html.unescape(m.group(1))
                target = _find_zip_member(zf, _resolve_zip_path(member, source))
                if target:
                    return _tiled_image_from_zip(zf, target)
            m = re.search(r'<image[^>]*\bsource=["\']([^"\']+)', txt)
        else:
            m = re.search(r'<image[^>]*\bsource=["\']([^"\']+)', txt)
        if not m:
            return None
        source = html.unescape(m.group(1))
        target = _find_zip_member(zf, _resolve_zip_path(member, source))
        return zf.read(target) if target else None
    except Exception:
        return None


def _tiled_thumb_from_zip(zf: zipfile.ZipFile):
    for i in zf.infolist():
        if not i.is_dir() and i.filename.lower().endswith((".tsx", ".tmx")) and i.file_size < 4 * 1024 * 1024:
            data = _tiled_image_from_zip(zf, i.filename)
            if data:
                return data
    return None


def _zip_image_candidates(zf: zipfile.ZipFile):
    """Images inside a zip, ordered from most preview-like to least."""
    imgs = [i for i in zf.infolist()
            if not i.is_dir() and i.filename.lower().endswith(IMG_SUFFIXES)
            and 1024 < i.file_size < 24 * 1024 * 1024]
    if not imgs:
        imgs = [i for i in zf.infolist()
                if not i.is_dir() and i.filename.lower().endswith(IMG_SUFFIXES) and i.file_size > 512]
    if not imgs:
        return []

    def score(i):
        n = i.filename.lower()
        s = 0
        for kw, w in (("preview", 60), ("screenshot", 55), ("render", 50),
                      ("cover", 45), ("logo", 40), ("icon", 25), ("thumb", 20),
                      ("splash", 15), ("banner", 15), ("tileset", 45),
                      ("sheet", 25), ("atlas", 30)):
            if kw in n:
                s += w
        if 40_000 < i.file_size < 3_000_000:
            s += 10
        # base colour / diffuse textures are more representative than masks
        if re.search(r"(_b\.|_d\.|_albedo|_diffuse|_basecolor)", n):
            s += 15
        if re.search(r"(_n\.|_normal|_norm|_orm|_rma|_msk|_mask|_metallic|_roughness|_ao\.|_m\.)", n):
            s -= 35
        return s

    imgs.sort(key=lambda i: score(i), reverse=True)
    return imgs


_VEG_RE = re.compile(
    r"(tree|leaf|leav|foliage|plant|bush|shrub|grass|fern|conifer|forest|"
    r"ivy|vine|pine|palm|birch|maple|canopy|needle)", re.I)


def _is_vegetation(hint: str) -> bool:
    return bool(hint and _VEG_RE.search(hint))


def _enhance_mesh_thumb(data: bytes, hint: str = "") -> bytes:
    """Clean up dark UE mesh previews without blowing out pale geometry.

    ``autocontrast`` maps the brightest mesh pixel to pure white, which turns
    pale tree/leaf previews into washed-out white cut-outs. A gentle gamma lift
    keeps the mid-tone detail and colour instead.

    Unreal often renders foliage meshes with an untextured white material. For
    vegetation we give those neutral pixels a muted sage tint so the card reads
    as a tree instead of a white silhouette.
    """
    if not _HAVE_PIL:
        return data
    try:
        im = Image.open(io.BytesIO(data)).convert("RGB")
        st = ImageStat.Stat(im)
        if sum(st.mean) / 3 > 80:
            return data
        px = im.load()
        w, h = im.size
        mask = Image.new("L", im.size, 0)
        mp = mask.load()
        for y in range(h):
            for x in range(w):
                r, g, b = px[x, y]
                v = max(r, g, b)
                if v < 45 and (v - min(r, g, b)) < 14:
                    mp[x, y] = 255
        lut = [int(round(255 * ((i / 255) ** 0.78))) for i in range(256)] * 3
        boosted = im.point(lut)
        boosted = ImageEnhance.Contrast(boosted).enhance(1.06)
        if _is_vegetation(hint):
            bp = boosted.load()
            for y in range(h):
                for x in range(w):
                    if mp[x, y] == 255:
                        continue
                    r, g, b = bp[x, y]
                    mx, mn = max(r, g, b), min(r, g, b)
                    if mx < 40 or (mx - mn) > 10:
                        continue
                    t = mx / 255.0
                    a = 0.40 + 0.25 * t
                    bp[x, y] = (int(r * (1 - a) + 104 * a),
                                int(g * (1 - a) + 138 * a),
                                int(b * (1 - a) + 84 * a))
        bg = Image.new("RGB", im.size, (15, 23, 42))
        out = Image.composite(bg, boosted, mask)
        buf = io.BytesIO()
        out.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return data


def _enhance_info_thumb(info: dict) -> dict:
    if info.get("class") in ("StaticMesh", "SkeletalMesh") and info.get("thumbnail"):
        try:
            raw = base64.b64decode(info["thumbnail"].split(",", 1)[1])
            enh = _enhance_mesh_thumb(raw, info.get("filename", ""))
            if enh and enh != raw:
                info["thumbnail"] = "data:image/png;base64," + base64.b64encode(enh).decode("ascii")
                im = Image.open(io.BytesIO(enh))
                info["thumbnail_size"] = list(im.size)
        except Exception:
            pass
    return info


def _pick_zip_image(zf: zipfile.ZipFile):
    c = _zip_image_candidates(zf)
    return c[0] if c else None


def _unity_thumb_from_zip(zf: zipfile.ZipFile, cache_key):
    """Fallback: a zip whose only content is a .unitypackage — open it for a cover."""
    up = next((i for i in zf.infolist()
               if not i.is_dir() and i.filename.lower().endswith(".unitypackage")
               and 1024 < i.file_size < 400 * 1024 * 1024), None)
    if up is None:
        return None
    d = UNITY_CACHE / "zipped"
    d.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(f"{cache_key}|{up.filename}|{up.file_size}".encode("utf-8")).hexdigest()
    temp = d / f"{h}.unitypackage"
    if not temp.exists():
        try:
            with zf.open(up) as f, open(temp, "wb") as w:
                while True:
                    chunk = f.read(1024 * 1024)
                    if not chunk:
                        break
                    w.write(chunk)
        except Exception:
            return None
    try:
        key, index = _unity_index(temp)
        return _unity_thumb_source(temp, key, index)
    except Exception:
        return None


def _nested_zip_thumb(zf: zipfile.ZipFile, depth: int = 2):
    """Fallback: look inside nested zips (bundles often ship a zip of zips)."""
    if depth <= 0:
        return None
    inners = [i for i in zf.infolist()
              if not i.is_dir() and i.filename.lower().endswith(".zip")
              and 1024 < i.file_size < 250 * 1024 * 1024]
    inners.sort(key=lambda i: i.file_size)
    for i in inners[:4]:
        try:
            with zipfile.ZipFile(io.BytesIO(zf.read(i))) as z2:
                pick = _pick_zip_image(z2)
                if pick is not None:
                    return z2.read(pick)
                d = _uasset_thumb_from_zip(z2)
                if d:
                    return d[0]
                d = _unity_thumb_from_zip(z2, ("nested", i.filename, i.file_size))
                if d:
                    return d
                d = _audio_thumb_from_zip(z2)
                if d:
                    return d
                d = _nested_zip_thumb(z2, depth - 1)
                if d:
                    return d
        except Exception:
            continue
    return None


_MESH_CLASSES = {"StaticMesh", "SkeletalMesh", "Blueprint", "WidgetBlueprint"}


def _uasset_thumb_from_zip(zf: zipfile.ZipFile, max_candidates: int = 40):
    """Return (image_bytes, class) for the best embedded Unreal thumbnail.

    Prefers 3D mesh/blueprint previews over textures, and rejects flat/blank
    thumbnails such as T_Fill_B / T_Norm.
    """
    from uasset import inspect_uasset_bytes
    candidates = [i for i in zf.infolist()
                  if not i.is_dir() and i.filename.lower().endswith((".uasset", ".umap"))
                  and 2048 < i.file_size < 24 * 1024 * 1024]
    if not candidates:
        return None

    def name_score(i):
        n = i.filename.lower()
        base = n.rsplit("/", 1)[-1]
        s = 0
        if base.startswith("t_") or "/textures/" in n:
            s += 20
        if base.startswith("sm_") or "/meshes/" in n:
            s += 35
        if base.startswith("sk_") or base.startswith("skm_"):
            s += 35
        if base.startswith("mi_") or base.startswith("m_") or "/materials/" in n:
            s += 20
        if base.startswith("bp_") or base.startswith("wbp_"):
            s += 25
        if re.search(r"(_n\.|_normal|_orm|_rma|_msk|_mask|_metallic|_roughness|_ao\.)", n):
            s -= 25
        return s

    candidates.sort(key=name_score, reverse=True)
    class_score = {
        "StaticMesh": 120, "SkeletalMesh": 120, "Blueprint": 110,
        "WidgetBlueprint": 90, "MaterialInstanceConstant": 45,
        "Material": 40, "Texture2D": 25, "World": 15,
    }
    best = None
    best_score = -1
    total = 0
    for i in candidates[:max_candidates]:
        try:
            data = zf.read(i)
            total += len(data)
            info = inspect_uasset_bytes(data, i.filename)
            thumb = info.get("thumbnail")
            if not thumb:
                continue
            raw = base64.b64decode(thumb.split(",", 1)[1])
            cls = info.get("class", "Asset")
            if cls in ("StaticMesh", "SkeletalMesh"):
                raw = _enhance_mesh_thumb(raw, i.filename)
            if _image_is_flat(raw):
                continue
            score = class_score.get(cls, 10) + name_score(i)
            if score > best_score:
                best_score = score
                best = (raw, cls)
            if cls in _MESH_CLASSES and score >= 120:
                break
            if total > 80 * 1024 * 1024:
                break
        except Exception:
            continue
    return best


_zip_model_cache: dict = {}


@router.get("/api/zip/model")
def zip_model(path: str):
    """Find a representative FBX/OBJ/GLTF inside a zip for a 3D thumbnail."""
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Zip not found")
    try:
        st = full.stat()
        ck = (str(full), st.st_mtime_ns, st.st_size)
        cached = _zip_model_cache.get(ck)
        if cached:
            return cached
        result = {"member": None}
        with zipfile.ZipFile(full) as zf:
            cands = [i for i in zf.infolist()
                     if not i.is_dir()
                     and i.filename.lower().endswith((".fbx", ".obj", ".gltf", ".glb"))
                     and 1024 < i.file_size < 80 * 1024 * 1024]
            def score(i):
                n = i.filename.lower()
                base = n.rsplit("/", 1)[-1]
                s = 0
                if base.startswith(("sm_", "sk_", "skm_")): s += 50
                if "lod0" in base: s += 25
                if "lod1" in base: s += 15
                if "lod2" in base or "lod3" in base: s -= 15
                if any(k in base for k in ("collision", "physics", "_col", "_phys", "shadow", "proxy")):
                    s -= 60
                if base.endswith(".fbx") or base.endswith(".obj"): s += 10
                return s
            cands.sort(key=score, reverse=True)
            if cands:
                i = cands[0]
                ext = i.filename.lower().rsplit(".", 1)[-1]
                result = {"member": i.filename, "ext": "." + ext, "size": i.file_size}
        _zip_model_cache[ck] = result
        if len(_zip_model_cache) > 400:
            _zip_model_cache.clear()
            _zip_model_cache[ck] = result
        return result
    except HTTPException:
        raise
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Not a valid zip archive")
    except Exception:
        raise HTTPException(status_code=500, detail="Could not inspect zip")


_sibling_cache: dict = {}


def _sibling_zip_thumb(rel_path: str, full: Path):
    """Reuse a 3D mesh preview from a sibling version of the same asset.

    Unity source zips (builtin/hdrp/urp) often have no embedded render, while
    the Unreal high/medium/low/nanite zip for the same asset does.
    """
    try:
        st = full.stat()
        key = ("sibling", rel_path, st.st_mtime_ns, st.st_size)
        if key in _sibling_cache:
            return _sibling_cache[key]
        stem = full.stem
        suffixes = r"(_(builtin|hdrp|urp|high|low|medium|nanite|standard|mobile|ue\d*|unity\d*))+$"
        base = re.sub(suffixes, "", stem, flags=re.I)
        if not base or base == stem:
            _sibling_cache[key] = None
            return None
        conn = database.get_conn()
        try:
            rows = conn.execute(
                "SELECT rel_path FROM assets WHERE file_ext='.zip' AND is_missing=0 "
                "AND file_name LIKE ? AND rel_path != ? LIMIT 16",
                (base + "%", rel_path),
            ).fetchall()
        finally:
            conn.close()
        cands = [r["rel_path"] for r in rows]

        def pref(p):
            low = p.lower()
            return (0 if ("/unreal/" in low or "high" in low or "medium" in low or "nanite" in low) else 1,
                    p.lower())

        cands.sort(key=pref)
        for crel in cands[:10]:
            cf = abs_path(crel)
            if not cf.exists():
                continue
            try:
                with zipfile.ZipFile(cf) as zf:
                    ua = _uasset_thumb_from_zip(zf)
                    if ua and ua[1] in _MESH_CLASSES:
                        _sibling_cache[key] = ua[0]
                        return ua[0]
                    imgs = _zip_image_candidates(zf)
                    if imgs and re.search(r"(preview|render|screenshot|cover|logo)", imgs[0].filename.lower()):
                        raw = zf.read(imgs[0])
                        if not _image_is_flat(raw):
                            _sibling_cache[key] = raw
                            return raw
            except Exception:
                continue
        _sibling_cache[key] = None
        if len(_sibling_cache) > 400:
            _sibling_cache.clear()
        return None
    except Exception:
        return None


def _basecolor_name_ok(name: str) -> bool:
    base = name.lower().rsplit("/", 1)[-1]
    if any(x in base for x in ("placeholder", "gradient", "gradinet", "perlin",
                               "noise", "mask", "mannequin")):
        return False
    if re.search(r"(_n\.|_normal|_orm|_rma|_msk|_metallic|_roughness|_ao[._]|_m[._])", base):
        return False
    # Covers _B, _B_512px, _1024_B, _BaseColor, _Albedo, _Diffuse.
    return bool(re.search(r"(_b(\.|_|$)|_basecolor|_albedo|_diffuse|_bc(\.|_|$)|_color(\.|_|$))", base))


def _pick_basecolor_texture(zf: zipfile.ZipFile, kind: str):
    """Pick a leaf/bark base-colour texture for a textured 3D poster."""
    cands = [i for i in zf.infolist()
             if not i.is_dir() and i.filename.lower().endswith((".png", ".jpg", ".jpeg"))
             and 2048 < i.file_size < 16 * 1024 * 1024]
    scored = []
    for i in cands:
        base = i.filename.lower().rsplit("/", 1)[-1]
        if not _basecolor_name_ok(base):
            continue
        leaf = bool(re.search(r"(leav|leaf|foliage|needle|canopy)", base))
        if kind == "leaf" and not leaf:
            continue
        if kind != "leaf" and leaf:
            continue
        s = 0
        if leaf:
            s += 100
        elif re.search(r"(bark|trunk|branch|wood|ash|tree|pine|oak|birch|maple)", base):
            s += 40
        if re.search(r"(^|[_-])512(px)?([_.-]|$)", base):
            s += 40
        elif re.search(r"(^|[_-])1024(px)?([_.-]|$)", base):
            s += 30
        elif re.search(r"(^|[_-])2048(px)?([_.-]|$)", base):
            s += 10
        elif re.search(r"(^|[_-])4096(px)?([_.-]|$)", base):
            s -= 30
        else:
            s += 15
        if base.endswith((".jpg", ".jpeg")):
            s += 5
        scored.append((s, i))
    if not scored:
        return None
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored[0][1] if scored[0][0] > 0 else None


@router.get("/api/zip/texture")
def zip_texture(path: str, kind: str = "leaf"):
    """Serve a base-colour texture from a zip for textured 3D thumbnails."""
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Zip not found")
    kind = "leaf" if kind == "leaf" else "bark"
    try:
        st = full.stat()
        ck = ("texture", str(full), st.st_mtime_ns, st.st_size, kind)
        cached = _texture_cache.get(ck)
        if cached:
            return Response(content=cached[0], media_type=cached[1],
                            headers={"Cache-Control": "max-age=86400"})
        with zipfile.ZipFile(full) as zf:
            pick = _pick_basecolor_texture(zf, kind)
            if pick is None:
                raise HTTPException(status_code=404, detail=f"No {kind} texture")
            data = zf.read(pick)
        lower = pick.filename.lower()
        mime = "image/png" if lower.endswith(".png") else "image/jpeg"
        _texture_cache[ck] = (data, mime)
        if len(_texture_cache) > 400:
            _texture_cache.clear()
            _texture_cache[ck] = (data, mime)
        return Response(content=data, media_type=mime,
                        headers={"Cache-Control": "max-age=86400"})
    except HTTPException:
        raise
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Not a valid zip archive")
    except Exception:
        raise HTTPException(status_code=500, detail="Could not read texture")


@router.get("/api/zip/thumbnail")
def zip_thumbnail(path: str):
    """Pick a real preview from inside a zip (image, else Unreal thumbnail)."""
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Zip not found")
    try:
        st = full.stat()
        cache_key = (str(full), st.st_mtime_ns, st.st_size)
        cached = _thumb_cache.get(cache_key)
        if cached:
            return Response(content=cached, media_type="image/png",
                            headers={"Cache-Control": "max-age=86400"})

        with zipfile.ZipFile(full) as zf:
            data = None
            imgs = _zip_image_candidates(zf)
            strong = False
            if imgs:
                n0 = imgs[0].filename.lower()
                strong = bool(re.search(
                    r"(preview|screenshot|render|cover|logo|icon|thumb|tileset|sheet|atlas|splash|banner)", n0))
            if strong:
                for pick in imgs[:5]:
                    raw = zf.read(pick)
                    if not _image_is_flat(raw):
                        data = raw
                        break

            ua = None
            if data is None:
                ua = _uasset_thumb_from_zip(zf)
                if ua and ua[1] in _MESH_CLASSES:
                    data = ua[0]

            if data is None:
                sib = _sibling_zip_thumb(path, full)
                if sib:
                    data = sib

            if data is None:
                for pick in imgs[:8]:
                    raw = zf.read(pick)
                    if not _image_is_flat(raw):
                        data = raw
                        break
            if data is None and ua:
                data = ua[0]
            if data is None:
                data = _tiled_thumb_from_zip(zf)
            if data is None:
                data = _unity_thumb_from_zip(zf, cache_key)
            if data is None:
                data = _nested_zip_thumb(zf)
            if data is None:
                data = _audio_thumb_from_zip(zf)
            if data is None:
                return Response(content=_PLACEHOLDER_SVG, media_type="image/svg+xml",
                                headers={"Cache-Control": "no-store"})

        thumb = _make_thumb(data)
        if thumb is None:
            return Response(content=_PLACEHOLDER_SVG, media_type="image/svg+xml",
                            headers={"Cache-Control": "no-store"})
        _thumb_cache[cache_key] = thumb
        if len(_thumb_cache) > 800:
            _thumb_cache.clear()
            _thumb_cache[cache_key] = thumb
        return Response(content=thumb, media_type="image/png",
                        headers={"Cache-Control": "max-age=86400"})
    except HTTPException:
        raise
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Not a valid zip archive")
    except Exception:
        raise HTTPException(status_code=500, detail="Could not read zip thumbnail")


# ---------------- Audio waveform thumbnails ----------------

_AUDIO_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">'
    b'<rect width="256" height="256" fill="#0b1220"/>'
    b'<g fill="#38bdf8"><rect x="44" y="112" width="10" height="32" rx="4"/>'
    b'<rect x="64" y="92" width="10" height="72" rx="4"/><rect x="84" y="72" width="10" height="112" rx="4"/>'
    b'<rect x="104" y="100" width="10" height="56" rx="4"/><rect x="124" y="60" width="10" height="136" rx="4"/>'
    b'<rect x="144" y="96" width="10" height="64" rx="4"/><rect x="164" y="80" width="10" height="96" rx="4"/>'
    b'<rect x="184" y="108" width="10" height="40" rx="4"/></g></svg>'
)


def _waveform_from_audio(data, width: int = 420, height: int = 220) -> bytes | None:
    if not _HAVE_PIL or data is None or len(data) == 0:
        return None
    try:
        mono = data.mean(axis=1) if getattr(data, "ndim", 1) > 1 else data
        n = min(width, 210)
        step = max(1, len(mono) // n)
        peaks = []
        for i in range(n):
            chunk = mono[i * step:(i + 1) * step]
            peaks.append(float(abs(chunk).max()) if len(chunk) else 0.0)
        top = max(peaks) or 1.0
        peaks = [p / top for p in peaks]

        im = Image.new("RGBA", (width, height), (11, 18, 32, 255))
        d = ImageDraw.Draw(im)
        mid = height // 2
        d.line([(0, mid), (width, mid)], fill=(51, 65, 85, 255), width=1)
        bar_w = max(1, width // n)
        for i, p in enumerate(peaks):
            h = max(1, int(p * (height * 0.43)))
            x = i * bar_w
            d.rectangle([x, mid - h, x + bar_w - 1, mid + h], fill=(56, 189, 248, 255))
        out = io.BytesIO()
        im.save(out, format="PNG", optimize=True)
        return out.getvalue()
    except Exception:
        return None


def _waveform_png(full: Path, width: int = 420, height: int = 220) -> bytes | None:
    if not _HAVE_SF:
        return None
    try:
        info = sf.info(str(full))
        sr = info.samplerate or 44100
        frames = min(info.frames or 1, int(sr * 12))
        data, _ = sf.read(str(full), frames=frames, dtype="float32", always_2d=True)
        return _waveform_from_audio(data, width, height)
    except Exception:
        return None


def _audio_thumb_from_zip(zf: zipfile.ZipFile):
    """Fallback: generate a waveform from an audio member inside a zip."""
    if not _HAVE_SF:
        return None
    auds = [i for i in zf.infolist()
            if not i.is_dir() and i.filename.lower().endswith((".wav", ".mp3", ".ogg", ".flac"))
            and 2048 < i.file_size < 40 * 1024 * 1024]
    if not auds:
        return None
    # prefer full tracks over tiny stingers
    auds.sort(key=lambda i: abs(i.file_size - 3_000_000))
    for i in auds[:2]:
        try:
            data = zf.read(i)
            samples, _ = sf.read(io.BytesIO(data), frames=44100 * 8, dtype="float32", always_2d=True)
            png = _waveform_from_audio(samples)
            if png:
                return png
        except Exception:
            continue
    return None


@router.get("/api/audio/waveform")
def audio_waveform(path: str):
    """Generate a waveform image for an audio file (real visual identity)."""
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Audio file not found")
    if full.suffix.lower() not in (".wav", ".mp3", ".ogg", ".flac", ".aiff", ".aif", ".m4a"):
        raise HTTPException(status_code=400, detail="Not an audio file")
    try:
        st = full.stat()
        ck = ("audio", str(full), st.st_mtime_ns, st.st_size)
        cached = _thumb_cache.get(ck)
        if cached:
            return Response(content=cached, media_type="image/png",
                            headers={"Cache-Control": "max-age=86400"})
        png = _waveform_png(full)
        if png is None:
            return Response(content=_AUDIO_SVG, media_type="image/svg+xml",
                            headers={"Cache-Control": "max-age=86400"})
        _thumb_cache[ck] = png
        if len(_thumb_cache) > 800:
            _thumb_cache.clear()
            _thumb_cache[ck] = png
        return Response(content=png, media_type="image/png",
                        headers={"Cache-Control": "max-age=86400"})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Could not read audio")


# ---------------- Unity packages (.unitypackage = gzip tar) ----------------

_UNITY_KINDS = {
    ".fbx": "Model", ".obj": "Model", ".png": "Texture", ".jpg": "Texture",
    ".jpeg": "Texture", ".tga": "Texture", ".psd": "Texture", ".exr": "Texture",
    ".mat": "Material", ".prefab": "Prefab", ".cs": "C# Script", ".shader": "Shader",
    ".controller": "Animator", ".anim": "Animation", ".asset": "Asset",
    ".unity": "Scene", ".meta": "Meta", ".txt": "Text", ".json": "Text",
    ".xml": "Text", ".dll": "Plugin", ".physicMaterial": "Physics Material",
}


def _unity_kind(ext: str) -> str:
    return _UNITY_KINDS.get(ext.lower(), (ext.replace(".", "").upper() or "File"))


def _unity_key(full: Path) -> str:
    st = full.stat()
    raw = f"v2|{full}|{st.st_mtime_ns}|{st.st_size}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()


def _unity_index_from_tar(tf, d: Path) -> dict:
    """Build a Unity package index from an open tar stream."""
    previews = d / "previews"
    previews.mkdir(parents=True, exist_ok=True)
    assets: dict = {}
    sizes: dict = {}
    for m in tf:
        if not m.isfile():
            continue
        guid, sep, leaf = m.name.partition("/")
        if not sep:
            continue
        if leaf == "pathname":
            f = tf.extractfile(m)
            try:
                txt = (f.read() if f else b"").decode("utf-8", "replace").strip()
            except Exception:
                txt = ""
            if txt:
                assets.setdefault(guid, {"guid": guid, "path": ""})["path"] = txt
        elif leaf == "asset":
            sizes[guid] = m.size
        elif leaf == "preview.png":
            f = tf.extractfile(m)
            data = f.read() if f else b""
            if data[:8] == b"\x89PNG\r\n\x1a\n":
                (previews / f"{guid}.png").write_bytes(data)
                assets.setdefault(guid, {"guid": guid, "path": ""})["preview"] = True
    out = []
    for g, a in assets.items():
        p = a.get("path") or ""
        if not p:
            continue
        ext = os.path.splitext(p)[1].lower()
        size = sizes.get(g, 0)
        if not ext and not size:
            continue
        out.append({
            "guid": g,
            "path": p,
            "name": os.path.basename(p),
            "ext": ext,
            "size": size,
            "has_preview": bool(a.get("preview")),
            "kind": _unity_kind(ext),
        })
    out.sort(key=lambda x: x["path"].casefold())
    return {"package": str(d.name), "count": len(out), "assets": out}


def _unity_index(full: Path):
    """Return (cache_key, index). Builds a cached index on first use."""
    key = _unity_key(full)
    d = UNITY_CACHE / key
    idx_file = d / "index.json"
    if idx_file.exists():
        try:
            return key, json.loads(idx_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    with _unity_lock:
        if idx_file.exists():
            try:
                return key, json.loads(idx_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        d.mkdir(parents=True, exist_ok=True)
        with tarfile.open(full, mode="r|gz") as tf:
            index = _unity_index_from_tar(tf, d)
        idx_file.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
        return key, index


def _unity_read_member(full: Path, want: str, limit: int = 256 * 1024 * 1024):
    with tarfile.open(full, mode="r|gz") as tf:
        for m in tf:
            if m.name == want and m.isfile():
                f = tf.extractfile(m)
                return f.read(limit) if f else None
    return None


def _unity_archive_key(archive_rel: str, pkg_member: str) -> str:
    full = abs_path(archive_rel)
    st = full.stat()
    with zipfile.ZipFile(full) as zf:
        zi = zf.getinfo(pkg_member)
    raw = f"zipidx|{full}|{st.st_mtime_ns}|{st.st_size}|{pkg_member}|{zi.file_size}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()


def _unity_archive_index(archive_rel: str, pkg_member: str):
    """Index a .unitypackage that lives inside a zip, streaming it (no extraction)."""
    full = abs_path(archive_rel)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Archive not found")
    key = _unity_archive_key(archive_rel, pkg_member)
    idx_file = UNITY_CACHE / key / "index.json"
    if idx_file.exists():
        try:
            return key, json.loads(idx_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    with zipfile.ZipFile(full) as zf:
        zi = zf.getinfo(pkg_member)
        (UNITY_CACHE / key).mkdir(parents=True, exist_ok=True)
        with zf.open(zi) as raw:
            gz = gzip.GzipFile(fileobj=raw)
            with tarfile.open(fileobj=gz, mode="r|") as tf:
                index = _unity_index_from_tar(tf, UNITY_CACHE / key)
    idx_file.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return key, index


def _unity_archive_member(archive_rel: str, pkg_member: str, want: str,
                          limit: int = 256 * 1024 * 1024):
    """Read one member from a zip-contained .unitypackage by streaming the tar."""
    full = abs_path(archive_rel)
    with zipfile.ZipFile(full) as zf:
        zi = zf.getinfo(pkg_member)
        with zf.open(zi) as raw:
            gz = gzip.GzipFile(fileobj=raw)
            with tarfile.open(fileobj=gz, mode="r|") as tf:
                for m in tf:
                    if m.name == want and m.isfile():
                        f = tf.extractfile(m)
                        return f.read(limit) if f else None
    return None


def _unity_preview_bytes(key: str, index: dict):
    d = UNITY_CACHE / key
    by_guid = {a["guid"]: a for a in index["assets"]}

    def score(p):
        path_l = (by_guid.get(p.stem, {}).get("path") or "").lower()
        s = 0
        if "logo" in path_l:
            s += 60
        if "icon" in path_l:
            s += 45
        if "/textures/" in path_l or "/samples/" in path_l:
            s += 30
        return s

    previews = sorted((d / "previews").glob("*.png"), key=score, reverse=True)
    return previews[0].read_bytes() if previews else None


def _unity_image_png(data: bytes, ext: str):
    if not data:
        return None
    try:
        if ext == ".png" and data[:8] == b"\x89PNG\r\n\x1a\n":
            return data
        if _HAVE_PIL:
            im = Image.open(io.BytesIO(data)).convert("RGBA")
            im.thumbnail((512, 512), Image.LANCZOS)
            out = io.BytesIO()
            im.save(out, format="PNG", optimize=True)
            return out.getvalue()
    except Exception:
        pass
    return None


def _unity_thumb_source(full: Path, key: str, index: dict, max_reads: int = 3):
    data = _unity_preview_bytes(key, index)
    if data:
        return data

    reads = 0
    for a in sorted(index["assets"], key=lambda a: (not a["has_preview"], a["path"])):
        if a["ext"] in (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".psd") and reads < max_reads:
            reads += 1
            data = _unity_read_member(full, a["guid"] + "/asset", limit=16 * 1024 * 1024)
            if data:
                return data
    return None


@router.get("/api/unitypackage/thumbnail")
def unitypackage_thumbnail(path: Optional[str] = None, archive: Optional[str] = None, member: Optional[str] = None):
    """Real cover for a Unity package: an exported preview or a texture asset."""
    try:
        if archive and member:
            key, index = _unity_archive_index(archive, member)
            data = _unity_preview_bytes(key, index)
        else:
            if not path:
                raise HTTPException(status_code=400, detail="path or archive+member required")
            full = abs_path(path)
            if not full.exists():
                raise HTTPException(status_code=404, detail="Unity package not found")
            key, index = _unity_index(full)
            data = _unity_thumb_source(full, key, index)
        d = UNITY_CACHE / key
        tp = d / "thumb.png"
        if tp.exists():
            return Response(content=tp.read_bytes(), media_type="image/png",
                            headers={"Cache-Control": "max-age=86400"})
        thumb = _make_thumb(data, 512) if data else None
        if thumb:
            d.mkdir(parents=True, exist_ok=True)
            tp.write_bytes(thumb)
            return Response(content=thumb, media_type="image/png",
                            headers={"Cache-Control": "max-age=86400"})
        return Response(content=_PLACEHOLDER_SVG, media_type="image/svg+xml",
                        headers={"Cache-Control": "no-store"})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Could not read Unity package thumbnail")


@router.get("/api/unitypackage/list")
def unitypackage_list(path: Optional[str] = None, archive: Optional[str] = None, member: Optional[str] = None):
    try:
        if archive and member:
            _, index = _unity_archive_index(archive, member)
        else:
            if not path:
                raise HTTPException(status_code=400, detail="path or archive+member required")
            full = abs_path(path)
            if not full.exists():
                raise HTTPException(status_code=404, detail="Unity package not found")
            _, index = _unity_index(full)
        return index
    except HTTPException:
        raise
    except tarfile.ReadError:
        raise HTTPException(status_code=400, detail="Not a valid Unity package")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not read Unity package: {e}")


@router.get("/api/unitypackage/preview")
def unitypackage_preview(guid: str, path: Optional[str] = None, archive: Optional[str] = None, member: Optional[str] = None):
    if archive and member:
        key, index = _unity_archive_index(archive, member)
        read_asset = lambda: _unity_archive_member(archive, member, f"{guid}/asset")
    else:
        if not path:
            raise HTTPException(status_code=400, detail="path or archive+member required")
        full = abs_path(path)
        if not full.exists():
            raise HTTPException(status_code=404, detail="Unity package not found")
        key, index = _unity_index(full)
        read_asset = lambda: _unity_read_member(full, f"{guid}/asset")

    d = UNITY_CACHE / key
    pv = d / "previews" / f"{guid}.png"
    if pv.exists():
        return Response(content=pv.read_bytes(), media_type="image/png",
                        headers={"Cache-Control": "max-age=86400"})

    entry = next((a for a in index["assets"] if a["guid"] == guid), None)
    if entry and entry["ext"] in (".png", ".jpg", ".jpeg", ".tga", ".psd", ".bmp"):
        png = _unity_image_png(read_asset(), entry["ext"])
        if png:
            pv.parent.mkdir(parents=True, exist_ok=True)
            pv.write_bytes(png)
            return Response(content=png, media_type="image/png",
                            headers={"Cache-Control": "max-age=86400"})
    return Response(content=_PLACEHOLDER_SVG, media_type="image/svg+xml",
                    headers={"Cache-Control": "no-store"})


@router.get("/api/unitypackage/file")
def unitypackage_file(guid: str, path: Optional[str] = None, archive: Optional[str] = None,
                      member: Optional[str] = None, download: bool = False):
    if archive and member:
        key, index = _unity_archive_index(archive, member)
        read_asset = lambda: _unity_archive_member(archive, member, f"{guid}/asset")
    else:
        if not path:
            raise HTTPException(status_code=400, detail="path or archive+member required")
        full = abs_path(path)
        if not full.exists():
            raise HTTPException(status_code=404, detail="Unity package not found")
        key, index = _unity_index(full)
        read_asset = lambda: _unity_read_member(full, f"{guid}/asset")

    entry = next((a for a in index["assets"] if a["guid"] == guid), None)
    ext = (entry or {}).get("ext", "")
    d = UNITY_CACHE / key / "files"
    d.mkdir(parents=True, exist_ok=True)
    cached = d / f"{guid}{ext or '.bin'}"
    if not cached.exists():
        data = read_asset()
        if data is None:
            raise HTTPException(status_code=404, detail="Asset not found in package")
        cached.write_bytes(data)
    headers = {"Cache-Control": "max-age=86400"}
    if download and entry:
        headers["Content-Disposition"] = f'attachment; filename="{entry["name"]}"'
    import mimetypes
    media = mimetypes.guess_type(cached.name)[0] or "application/octet-stream"
    return FileResponse(str(cached), media_type=media, headers=headers)


@router.get("/api/unitypackage/meta")
def unitypackage_meta(guid: str, path: Optional[str] = None, archive: Optional[str] = None,
                      member: Optional[str] = None):
    if archive and member:
        data = _unity_archive_member(archive, member, f"{guid}/asset.meta", limit=4 * 1024 * 1024)
    else:
        if not path:
            raise HTTPException(status_code=400, detail="path or archive+member required")
        full = abs_path(path)
        if not full.exists():
            raise HTTPException(status_code=404, detail="Unity package not found")
        data = _unity_read_member(full, f"{guid}/asset.meta", limit=4 * 1024 * 1024)
    if data is None:
        return {"meta": ""}
    return {"meta": data.decode("utf-8", "replace")}


# ---------------- Unreal Engine assets (.uasset / .umap) ----------------

@router.get("/api/uasset/info")
def uasset_info(path: str):
    """Inspect a .uasset/.umap that lives directly on the USB drive."""
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Asset not found")
    try:
        st = full.stat()
        ck = ("disk", str(full), st.st_mtime_ns, st.st_size)
        cached = _uasset_cache.get(ck)
        if cached:
            return cached
        data = full.read_bytes()
        info = _enhance_info_thumb(ue.inspect_uasset_bytes(data, full.name))
        info["size"] = st.st_size
        info["rel_path"] = path
        _uasset_cache[ck] = info
        if len(_uasset_cache) > 400:
            _uasset_cache.clear()
            _uasset_cache[ck] = info
        return info
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not inspect asset: {e}")


@router.get("/api/zip/uasset")
def zip_uasset(path: str, member: str):
    """Inspect a .uasset/.umap stored inside a zip (no full extraction)."""
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Zip not found")
    try:
        with zipfile.ZipFile(full) as zf:
            info = zf.getinfo(member)
            if info.is_dir():
                raise HTTPException(status_code=400, detail="Member is a directory")
            if info.file_size > 200 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Asset too large to inspect")
            st = full.stat()
            ck = ("zip", str(full), st.st_mtime_ns, st.st_size, member, info.file_size)
            cached = _uasset_cache.get(ck)
            if cached:
                return cached
            with zf.open(info) as f:
                data = f.read()
        result = _enhance_info_thumb(ue.inspect_uasset_bytes(data, member))
        result["size"] = info.file_size
        result["member"] = member
        result["inside"] = path
        _uasset_cache[ck] = result
        if len(_uasset_cache) > 400:
            _uasset_cache.clear()
            _uasset_cache[ck] = result
        return result
    except HTTPException:
        raise
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Not a valid zip archive")
    except KeyError:
        raise HTTPException(status_code=404, detail="Member not found in zip")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not inspect asset: {e}")


# ---------------- RAR archives (read via Windows bsdtar) ----------------

_rar_list_cache: dict = {}


def _rar_key(full: Path) -> str:
    st = full.stat()
    return hashlib.sha1(f"rar|{full}|{st.st_mtime_ns}|{st.st_size}".encode("utf-8")).hexdigest()


def _rar_list(full: Path) -> dict:
    key = _rar_key(full)
    cached = _rar_list_cache.get(key)
    if cached:
        return cached
    r = subprocess.run(["tar", "-tvf", str(full)], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "could not read rar")[:300])
    files = []
    pat = re.compile(r"^\S+\s+\S+\s+\S+\s+\S+\s+(\d+)\s+\w+\s+\d+\s+[\d:]+\s+(.*)$")
    for line in r.stdout.splitlines():
        m = pat.match(line)
        if not m:
            # tolerate different bsdtar column layouts
            parts = line.split(None, 8)
            if len(parts) >= 9 and parts[4].isdigit():
                size = int(parts[4])
                name = parts[8].strip()
                if name and not name.endswith("/") and not line.startswith("d"):
                    files.append({"name": name, "size": size})
            continue
        size = int(m.group(1))
        name = m.group(2).strip()
        if not name or name.endswith("/"):
            continue
        files.append({"name": name, "size": size})
    data = {"files": files, "count": len(files)}
    _rar_list_cache[key] = data
    if len(_rar_list_cache) > 60:
        _rar_list_cache.clear()
        _rar_list_cache[key] = data
    return data


def _rar_read(full: Path, member: str, limit: int = 256 * 1024 * 1024):
    if not member:
        return None
    # bsdtar on Windows does not accept "--" before the member
    safe = ("./" + member) if member.startswith("-") else member
    r = subprocess.run(["tar", "-xOf", str(full), safe], capture_output=True, timeout=300)
    if r.returncode != 0:
        return None
    return r.stdout[:limit]


def _img_score_name(name: str) -> int:
    n = name.lower()
    s = 0
    for kw, w in (("preview", 60), ("screenshot", 55), ("render", 50), ("cover", 45),
                  ("logo", 40), ("icon", 25), ("thumb", 20)):
        if kw in n:
            s += w
    return s


@router.get("/api/rar/list")
def rar_list(path: str):
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="RAR not found")
    if full.suffix.lower() != ".rar":
        raise HTTPException(status_code=400, detail="Not a .rar file")
    try:
        return _rar_list(full)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Could not read RAR: {e}")


@router.get("/api/rar/member")
def rar_member(path: str, member: str, thumb: bool = False, wave: bool = False):
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="RAR not found")
    data = _rar_read(full, member)
    if data is None:
        raise HTTPException(status_code=404, detail="Member not found in RAR")
    if thumb:
        t = _make_thumb(data, 320)
        if t:
            return Response(content=t, media_type="image/png",
                            headers={"Cache-Control": "max-age=86400"})
        return Response(content=_PLACEHOLDER_SVG, media_type="image/svg+xml",
                        headers={"Cache-Control": "no-store"})
    if wave:
        if _HAVE_SF:
            try:
                samples, _ = sf.read(io.BytesIO(data), frames=44100 * 8,
                                     dtype="float32", always_2d=True)
                png = _waveform_from_audio(samples)
                if png:
                    return Response(content=png, media_type="image/png",
                                    headers={"Cache-Control": "max-age=86400"})
            except Exception:
                pass
        return Response(content=_AUDIO_SVG, media_type="image/svg+xml",
                        headers={"Cache-Control": "max-age=86400"})
    return Response(content=data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{Path(member).name}"'})


@router.get("/api/rar/thumbnail")
def rar_thumbnail(path: str):
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="RAR not found")
    try:
        key = _rar_key(full)
        ck = ("rarthumb", key)
        cached = _thumb_cache.get(ck)
        if cached:
            return Response(content=cached, media_type="image/png",
                            headers={"Cache-Control": "max-age=86400"})
        files = _rar_list(full)["files"]
        imgs = [f for f in files if f["name"].lower().endswith(IMG_SUFFIXES)
                and 512 < f["size"] < 24 * 1024 * 1024]
        imgs.sort(key=lambda f: _img_score_name(f["name"]), reverse=True)
        data = None
        for f in imgs[:3]:
            raw = _rar_read(full, f["name"], limit=24 * 1024 * 1024)
            if raw:
                data = raw
                break
        if data is None:
            from uasset import inspect_uasset_bytes
            ues = [f for f in files if f["name"].lower().endswith((".uasset", ".umap"))
                   and 1024 < f["size"] < 24 * 1024 * 1024]
            ues.sort(key=lambda f: f["name"].lower().rsplit("/", 1)[-1].startswith("t_"), reverse=True)
            for f in ues[:8]:
                raw = _rar_read(full, f["name"], limit=24 * 1024 * 1024)
                if not raw:
                    continue
                info = _enhance_info_thumb(inspect_uasset_bytes(raw, f["name"]))
                thumb = info.get("thumbnail")
                if thumb:
                    data = base64.b64decode(thumb.split(",", 1)[1])
                    break
        thumb = _make_thumb(data) if data else None
        if thumb is None:
            return Response(content=_PLACEHOLDER_SVG, media_type="image/svg+xml",
                            headers={"Cache-Control": "no-store"})
        _thumb_cache[ck] = thumb
        if len(_thumb_cache) > 800:
            _thumb_cache.clear()
            _thumb_cache[ck] = thumb
        return Response(content=thumb, media_type="image/png",
                        headers={"Cache-Control": "max-age=86400"})
    except Exception:
        return Response(content=_PLACEHOLDER_SVG, media_type="image/svg+xml",
                        headers={"Cache-Control": "no-store"})


@router.get("/api/rar/uasset")
def rar_uasset(path: str, member: str):
    full = abs_path(path)
    if not full.exists():
        raise HTTPException(status_code=404, detail="RAR not found")
    data = _rar_read(full, member, limit=200 * 1024 * 1024)
    if data is None:
        raise HTTPException(status_code=404, detail="Member not found in RAR")
    info = _enhance_info_thumb(ue.inspect_uasset_bytes(data, member))
    info["size"] = len(data)
    info["member"] = member
    info["inside"] = path
    return info


# ---------------- Selection downloads (streamed ZIP64) ----------------

class PackRef(BaseModel):
    source: str = ""
    pack_name: str


class MemberRef(BaseModel):
    kind: str = "zip"
    archive: str
    member: str


class DownloadRequest(BaseModel):
    packs: List[PackRef] = Field(default_factory=list)
    files: List[str] = Field(default_factory=list)
    members: List[MemberRef] = Field(default_factory=list)


class ArchiveDownloadRequest(BaseModel):
    kind: str = "zip"
    archive: str
    members: List[str] = Field(default_factory=list)


_downloads: dict = {}
_DOWNLOAD_TTL = 900


def _prune_downloads(now: float | None = None):
    now = now or time.time()
    for k, v in list(_downloads.items()):
        if now - v["created"] > _DOWNLOAD_TTL:
            _downloads.pop(k, None)


def _safe_abs(rel: str) -> Path:
    try:
        p = abs_path(rel).resolve()
        root = USB_ROOT.resolve()
        if not p.is_relative_to(root):
            raise HTTPException(status_code=400, detail="Invalid path")
        return p
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid path")


def _clean_name(s: str, fallback: str = "download") -> str:
    s = (s or "").strip()
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return (s or fallback)[:90]


def _clean_arcname(name: str) -> str:
    parts = []
    for part in (name or "").replace("\\", "/").split("/"):
        if part in ("", ".", ".."):
            continue
        parts.append(_clean_name(part, "file"))
    return "/".join(parts) or "file"


def _unique_arc(arc: str, used: set) -> str:
    if arc not in used:
        used.add(arc)
        return arc
    stem, dot, ext = arc.rpartition(".")
    if dot:
        i = 2
        while f"{stem} ({i}).{ext}" in used:
            i += 1
        arc = f"{stem} ({i}).{ext}"
    else:
        i = 2
        while f"{arc} ({i})" in used:
            i += 1
        arc = f"{arc} ({i})"
    used.add(arc)
    return arc


def _path_entry(rel: str, arcname: str, used: set):
    full = _safe_abs(rel)
    if not full.exists() or not full.is_file():
        return None
    return {"type": "path", "path": str(full), "rel": rel,
            "arcname": _unique_arc(arcname, used), "size": full.stat().st_size}


def _pack_rows(source: str, pack_name: str):
    conn = database.get_conn()
    try:
        if source:
            rows = conn.execute(
                "SELECT rel_path,file_name,file_size FROM assets "
                "WHERE source=? AND pack_name=? AND is_missing=0",
                (source, pack_name)).fetchall()
        else:
            rows = conn.execute(
                "SELECT rel_path,file_name,file_size FROM assets "
                "WHERE pack_name=? AND is_missing=0", (pack_name,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _collect_entries(packs, files, members=None):
    entries = []
    used = set()
    seen = set()
    pack_labels = []
    for pref in packs:
        source = pref.get("source", "") if isinstance(pref, dict) else ""
        pack_name = pref.get("pack_name", "") if isinstance(pref, dict) else ""
        rows = _pack_rows(source, pack_name)
        if not rows:
            continue
        folder = _clean_name(friendly_name(pack_name) or pack_name, "Pack")
        if len(packs) > 1 and source:
            folder = _clean_name(f"{source} - {folder}", "Pack")
        pack_labels.append(friendly_name(pack_name) or pack_name)
        for r in rows:
            if r["rel_path"] in seen:
                continue
            e = _path_entry(r["rel_path"], f"{folder}/{_clean_name(r['file_name'], 'file')}", used)
            if e:
                seen.add(r["rel_path"])
                entries.append(e)
    for rel in files:
        if rel in seen:
            continue
        conn = database.get_conn()
        try:
            row = conn.execute(
                "SELECT file_name FROM assets WHERE rel_path=? AND is_missing=0", (rel,)
            ).fetchone()
        finally:
            conn.close()
        if not row:
            continue
        e = _path_entry(rel, _clean_name(row["file_name"], "file"), used)
        if e:
            seen.add(rel)
            entries.append(e)
    for mem in members or []:
        kind = mem.get("kind", "zip") if isinstance(mem, dict) else "zip"
        archive = mem.get("archive", "") if isinstance(mem, dict) else ""
        member = mem.get("member", "") if isinstance(mem, dict) else ""
        if not archive or not member:
            continue
        for e in _archive_entries(kind, archive, [member]):
            e["arcname"] = _unique_arc(_clean_arcname(member), used)
            entries.append(e)
    return entries, pack_labels


def _download_label(packs, files, pack_labels, entries, members=None):
    if members and not packs and not files:
        return f"{len(entries)} Files"
    if packs and not files:
        return pack_labels[0] if len(pack_labels) == 1 else f"{len(pack_labels)} Packs"
    if files and not packs:
        return Path(files[0]).stem if len(entries) == 1 else f"{len(entries)} Files"
    return "Mixed Selection"


def _register_download(entries, filename):
    token = secrets.token_urlsafe(24)
    now = time.time()
    _prune_downloads(now)
    total = sum(e.get("size", 0) for e in entries)
    _downloads[token] = {"entries": entries, "filename": filename,
                          "total": total, "count": len(entries), "created": now}
    direct = None
    if len(entries) == 1 and entries[0]["type"] == "path":
        direct = "/api/file/" + quote(entries[0]["rel"], safe="/")
    return {"token": token, "filename": filename, "size": total,
            "count": len(entries), "direct": direct}


def _zip_response(entries, filename):
    zs = ZipStream(compress_type=zipfile.ZIP_STORED)
    for e in entries:
        if e["type"] == "path":
            zs.add_path(e["path"], e["arcname"])
        elif e["type"] == "zip":
            zs.add(_zip_member_iter(e["archive"], e["member"]), e["arcname"], size=e["size"])
        elif e["type"] == "rar":
            zs.add(_rar_member_iter(e["archive"], e["member"]), e["arcname"], size=e["size"])
    ascii_name = filename.encode("ascii", "replace").decode().replace("?", "_")
    disp = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"
    return StreamingResponse(zs, media_type="application/zip",
                             headers={"Content-Disposition": disp})


def _archive_entries(kind, archive_rel, members):
    full = _safe_abs(archive_rel)
    if not full.exists():
        raise HTTPException(status_code=404, detail="Archive not found")
    entries = []
    used = set()
    if kind == "rar":
        sizes = {f["name"]: f["size"] for f in _rar_list(full)["files"]}
        for m in members:
            if m not in sizes:
                continue
            entries.append({"type": "rar", "archive": str(full), "member": m,
                            "arcname": _unique_arc(_clean_arcname(m), used),
                            "size": sizes[m]})
    else:
        with zipfile.ZipFile(full) as zf:
            for m in members:
                try:
                    zi = zf.getinfo(m)
                except KeyError:
                    continue
                if zi.is_dir():
                    continue
                entries.append({"type": "zip", "archive": str(full), "member": m,
                                "arcname": _unique_arc(_clean_arcname(m), used),
                                "size": zi.file_size})
    return entries


def _archive_filename(archive_rel, entries):
    label = f"{Path(archive_rel).stem} ({len(entries)} files)"
    return f"CintiDEX - {_clean_name(label, 'Archive')}.zip"


@router.post("/api/download/prepare")
def download_prepare(req: DownloadRequest):
    packs = [p.model_dump() if hasattr(p, "model_dump") else p.dict() for p in req.packs]
    members = [m.model_dump() if hasattr(m, "model_dump") else m.dict() for m in req.members]
    entries, labels = _collect_entries(packs, req.files, members)
    if not entries:
        raise HTTPException(status_code=400, detail="Nothing to download")
    label = _download_label(packs, req.files, labels, entries, members)
    filename = f"CintiDEX - {_clean_name(label, 'Download')}.zip"
    return _register_download(entries, filename)


@router.post("/api/archive/prepare")
def archive_prepare(req: ArchiveDownloadRequest):
    entries = _archive_entries(req.kind, req.archive, req.members)
    if not entries:
        raise HTTPException(status_code=400, detail="Nothing to download")
    return _register_download(entries, _archive_filename(req.archive, entries))


@router.post("/api/download/selection")
async def download_selection_form(request: Request):
    form = await request.form()
    try:
        data = json.loads(form.get("payload") or "{}")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid selection")
    packs = data.get("packs") or []
    files = data.get("files") or []
    members = data.get("members") or []
    entries, labels = await run_in_threadpool(_collect_entries, packs, files, members)
    if not entries:
        raise HTTPException(status_code=400, detail="Nothing to download")
    label = await run_in_threadpool(_download_label, packs, files, labels, entries, members)
    filename = f"CintiDEX - {_clean_name(label, 'Download')}.zip"
    return await run_in_threadpool(_zip_response, entries, filename)


@router.post("/api/archive/selection")
async def archive_selection_form(request: Request):
    form = await request.form()
    try:
        data = json.loads(form.get("payload") or "{}")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid selection")
    entries = await run_in_threadpool(
        _archive_entries, data.get("kind", "zip"), data.get("archive", ""), data.get("members") or [])
    if not entries:
        raise HTTPException(status_code=400, detail="Nothing to download")
    return await run_in_threadpool(_zip_response, entries, _archive_filename(data.get("archive", ""), entries))


def _zip_member_iter(archive: str, member: str):
    zf = zipfile.ZipFile(archive)
    try:
        info = zf.getinfo(member)
        with zf.open(info) as f:
            while True:
                chunk = f.read(1024 * 256)
                if not chunk:
                    break
                yield chunk
    finally:
        zf.close()


def _rar_member_iter(archive: str, member: str):
    safe = ("./" + member) if member.startswith("-") else member
    p = subprocess.Popen(["tar", "-xOf", archive, safe],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while True:
            chunk = p.stdout.read(1024 * 256)
            if not chunk:
                break
            yield chunk
    finally:
        try:
            p.stdout.close()
        except Exception:
            pass
        try:
            p.wait(timeout=5)
        except Exception:
            p.kill()


@router.get("/api/download/{token}")
def download_token(token: str):
    _prune_downloads()
    item = _downloads.get(token)
    if not item:
        raise HTTPException(status_code=404, detail="Download link expired")
    return _zip_response(item["entries"], item["filename"])


# ---------------- Deep pack-content search ----------------

