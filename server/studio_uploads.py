"""What a person adds to a Studio chat: pictures, and documents of which DEX reads the text.

This module only turns bytes into something safe and small; ``studio_chat`` decides where it goes. A picture is drawn anew
and saved as JPEG, so nothing else that was in the file (where it was taken, with which camera) is kept. Of a document only
its text is kept. Nothing here leaves the PC, and every ``CannotRead`` is a sentence for the person.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image, ImageOps

MAX_MB = 25
MAX_BYTES = MAX_MB * 1024 * 1024    # one file
MAX_SIDE = 1600                     # of the copy that is kept
MAX_PIXELS = 60_000_000             # more than a large phone photo; a JPEG is read smaller, so it may have twice that
MAX_XML = 40_000_000                # a small Word file can unpack to something huge
MAX_KEPT = 2_000_000                # characters of one document on the disk
READ_CHARS = 60_000                 # what the AI reads of everything that comes with one message
PDF_SECONDS = 40
MIDDLE = "\n\n[... a part in the middle is left out here ...]\n\n"

TOO_BIG = f"This file is too big. Up to {MAX_MB} MB works."
OTHER_KIND = ("I can't read this kind of file. Pictures work as PNG, JPG or WebP, documents as TXT, MD, PDF or Word (docx).")
_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class CannotRead(ValueError):
    """This file is of no use; the text says why, in words for the person."""


# ---------------------------------------------------------------------------
# Which kind of file it is, and its name
# ---------------------------------------------------------------------------

def kind(data: bytes, name: str = "") -> str:
    """"picture", "pdf", "word" or "plain". What is in the file counts, not what it is called."""
    if not data:
        raise CannotRead("This file is empty.")
    if len(data) > MAX_BYTES:
        raise CannotRead(TOO_BIG)
    if data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")) or data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "picture"
    ending = Path(name).suffix.lower()
    if ending in (".png", ".jpg", ".jpeg", ".webp"):
        raise CannotRead("This isn't really a PNG, JPG or WebP picture. Open it, save it as one of those and add it again.")
    if b"%PDF-" in data[:1024]:
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        return "word"
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise CannotRead("This is an old kind of Office file. Save it as docx or PDF and add it again.")
    if ending in (".txt", ".md", ".markdown", ".text", ""):
        return "plain"
    raise CannotRead(OTHER_KIND)


def clean_name(name: str, fallback: str) -> str:
    """The file's own name for people to read, without folders or anything a page or a prompt could trip over."""
    last = re.split(r"[\\/]", str(name or ""))[-1]
    last = re.sub(r"[^\w .,()&+'-]+", " ", last)
    last = re.sub(r"\s+", " ", last).strip(" .")
    stem, dot, ending = last.rpartition(".")
    if dot and len(last) > 60:
        last = f"{stem[:52].rstrip()}...{ending[:5]}" if len(ending) <= 5 else last[:60]
    return last[:64] or fallback


def picture_title(name: str) -> str:
    """"dark_castle-02.png" -> "dark castle 02"; "" for names that say nothing, such as IMG_2041 or a row of numbers."""
    words = re.sub(r"[\s_\-.]+", " ", clean_name(name, "").rsplit(".", 1)[0]).strip()
    telling = [word for word in re.findall(r"[^\W\d_]{3,}", words)
               if not re.fullmatch(r"(?i)img|dsc[nf]?|pxl|image|picture|photo|bild|screenshot|download(ed)?|untitled|unbenannt|dall|midjourney"
                                   r"|generated|chatgpt|gemini|unnamed|whatsapp|[0-9a-f]{6,}", word)]
    return words[:48].strip() if telling else ""


# ---------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------

def picture(data: bytes) -> tuple[bytes, bool]:
    """The same picture as a JPEG of a sensible size, with nothing but the picture in it; and whether it is as wide as a screen."""
    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as source:
            jpeg = source.format in ("JPEG", "MPO")
            if source.width * source.height > MAX_PIXELS * (2 if jpeg else 1):
                raise CannotRead("This picture is too large for me. Make it smaller and add it again.")
            if jpeg:
                source.draft("RGB", (MAX_SIDE, MAX_SIDE))   # reads it smaller right away
            image = ImageOps.exif_transpose(source)
            clear = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
            image = image.convert("RGBA" if clear else "RGB")
            image.thumbnail((MAX_SIDE, MAX_SIDE))
            clean = Image.new("RGB", image.size, "white")   # what is see-through becomes white, not black
            clean.paste(image, mask=image if clear else None)
    except CannotRead:
        raise
    except Image.DecompressionBombError:
        raise CannotRead("This picture is too large for me. Make it smaller and add it again.") from None
    except Exception:  # noqa: BLE001 - damaged files fail in many ways, and all of them mean the same
        raise CannotRead("I can't open this picture, it seems to be damaged.") from None
    out = BytesIO()
    clean.save(out, format="JPEG", quality=90)
    return out.getvalue(), clean.width >= clean.height * 1.3


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

def text(data: bytes, sort: str, place: Path | None = None) -> tuple[str, bool]:
    """The words of a document, and whether there are pictures in it that nobody reads.

    ``sort`` is what ``kind`` said, ``place`` a folder for a file that is needed for a moment.
    """
    words, pictures = _pdf(data, place) if sort == "pdf" else _word(data) if sort == "word" else _plain(data)
    words = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\ufeff]", "", words.replace("\r\n", "\n").replace("\r", "\n"))
    words = "\n".join(line.rstrip() for line in words.split("\n"))     # a pattern for this takes hours on a very long run of blanks
    words = re.sub(r"\n{3,}", "\n\n", words).strip()[:MAX_KEPT]
    if not words:
        raise CannotRead("I found no text in this file. If it is a scan, take pictures of its pages and add those."
                         if sort == "pdf" else "I found no text in this file.")
    return words, pictures


def _plain(data: bytes) -> tuple[str, bool]:
    for mark, code in ((b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data.startswith(mark):
            return data.decode(code, "replace"), False
    if b"\x00" in data[:4096]:
        raise CannotRead(OTHER_KIND)
    try:
        return data.decode("utf-8"), False
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace"), False


def _word(data: bytes) -> tuple[str, bool]:
    try:
        with zipfile.ZipFile(BytesIO(data)) as packed:
            names = packed.namelist()
            if "word/document.xml" not in names:
                raise CannotRead(OTHER_KIND)
            # Word packs in these two ways only; the others would be unpacked whole before MAX_XML counts.
            if packed.getinfo("word/document.xml").compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise CannotRead("I can't open this document. Save it again as docx or PDF.")
            with packed.open("word/document.xml") as part:
                xml = part.read(MAX_XML + 1)
        if len(xml) > MAX_XML:
            raise CannotRead("This document is too long for me. Send me the part that matters most.")
        if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:       # Word never writes these
            raise CannotRead("I can't open this document. Save it again as docx or PDF.")
        root = ElementTree.fromstring(xml)
    except CannotRead:
        raise
    except Exception:  # noqa: BLE001 - damaged, or locked with a password
        raise CannotRead("I can't open this document, it seems to be damaged or locked.") from None

    def inside(node):       # without the second version of a drawing that Word keeps for old programs
        for child in node:
            if not child.tag.endswith("}Fallback"):
                yield child
                yield from inside(child) if child.tag != _WORD + "p" else ()

    def paragraphs(node):
        for child in inside(node):
            if child.tag == _WORD + "p":
                yield child
                yield from paragraphs(child)

    lines = []
    for paragraph in paragraphs(root):
        words = "".join(node.text or "" if node.tag == _WORD + "t" else "\t" if node.tag == _WORD + "tab"
                        else "\n" if node.tag in (_WORD + "br", _WORD + "cr") else "" for node in inside(paragraph))
        style = paragraph.find(f"{_WORD}pPr/{_WORD}pStyle")
        heading = style is not None and re.match(r"(?i)heading|title|berschrift", str(style.get(_WORD + "val")).lstrip("Ü"))
        listed = paragraph.find(f"{_WORD}pPr/{_WORD}numPr") is not None
        lines.append(("\n# " if heading else "- " if listed else "") + words if words.strip() else "")
    return "\n".join(lines), any(name.startswith("word/media/") for name in names)


def pdf_reader() -> str | None:
    """The small program that comes with Git for Windows and takes the text out of a PDF."""
    found = shutil.which("pdftotext")
    git = shutil.which("git")
    for root in list(Path(git).parents)[:3] if git and not found else []:
        for place in ("ucrt64/bin", "mingw64/bin", "clangarm64/bin"):
            if (root / place / "pdftotext.exe").is_file():
                return str(root / place / "pdftotext.exe")
    return found


def _pdf(data: bytes, place: Path | None) -> tuple[str, bool]:
    reader = pdf_reader()
    if not reader:
        raise CannotRead("I can't read PDFs on this PC. Open it, copy the text and paste it here, or save it as docx.")
    with tempfile.TemporaryDirectory(prefix="pdf-", dir=place, ignore_cleanup_errors=True) as desk:
        source, target = Path(desk) / "in.pdf", Path(desk) / "out.txt"
        source.write_bytes(data)
        try:
            done = subprocess.run([reader, "-q", "-enc", "UTF-8", "-nopgbrk", "-l", "500", str(source), str(target)],
                                  capture_output=True, timeout=PDF_SECONDS, cwd=desk, stdin=subprocess.DEVNULL,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
        except (OSError, subprocess.TimeoutExpired):
            raise CannotRead("Reading this PDF took too long. Copy the text that matters and paste it here.") from None
        if done.returncode == 3 or b"/Encrypt" in data and done.returncode:
            raise CannotRead("This PDF is locked. Copy the text that matters and paste it here.")
        if done.returncode or not target.is_file():
            raise CannotRead("I can't open this PDF, it seems to be damaged.")
        with target.open("rb") as handle:
            words = handle.read(MAX_KEPT * 4).decode("utf-8", "replace")
    return words, bool(re.search(rb"/Subtype\s*/Image\b", data))


# ---------------------------------------------------------------------------
# How much of it the AI reads
# ---------------------------------------------------------------------------

def shares(lengths: list[int], room: int = READ_CHARS) -> list[int]:
    """So many characters of each document: short ones whole, the long ones share what is left."""
    out, left = [0] * len(lengths), room
    order = sorted(range(len(lengths)), key=lambda index: lengths[index])
    for place, index in enumerate(order):
        out[index] = min(lengths[index], left // (len(order) - place))
        left -= out[index]
    return out


def part(words: str, room: int) -> str:
    """The whole text, or its beginning and its end: in a talk with another AI the end is where it stands now."""
    if len(words) <= room:
        return words
    head, tail = words[:room * 2 // 3], words[len(words) - room // 3:]
    end, start = head.rfind("\n", len(head) - 400), tail.find("\n", 0, 400)      # whole lines, where that costs little
    return head[:end if end > 0 else None].rstrip() + MIDDLE + tail[start + 1:].lstrip()


def note(length: int, room: int, pictures: bool) -> str:
    """What the person should know about how it is read, "" when there is nothing."""
    lines = []
    if room < length:
        percent = max(1, round(room * 100 / length))
        lines.append(f"This is long: I read the beginning and the end, about {percent}% of it.")
    if pictures:
        lines.append("I can't see the pictures inside it. Add them on their own if they matter.")
    return " ".join(lines)
