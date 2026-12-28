"""
Cinti DEX — Configuration
Drive-letter agnostic: all paths resolved relative to the USB root
(which is the directory containing the DEX/ folder).
"""

from pathlib import Path
import os

# When running from C:\DEX\server\config.py, the USB root is two levels up: G:\
# We resolve this at runtime so it works on any drive letter.
SERVER_DIR = Path(__file__).resolve().parent
DEX_DIR = SERVER_DIR.parent
# DEX_USB_ROOT lets a copy of DEX (tests, previews) use the real asset library.
USB_ROOT = Path(os.environ.get("DEX_USB_ROOT") or DEX_DIR.parent)

# Asset root on the USB (all assets must live here to be indexed)
ASSETS_ROOT = USB_ROOT / "Assets"
GENERATED_ROOT = Path(os.environ.get("DEX_GENERATED_ROOT") or (ASSETS_ROOT / "Generated"))

# Game-template storage (see docs/GAME_TEMPLATE_PLAN.md sections 11A and 14)
PROJECTS_ROOT = Path(os.environ.get("DEX_PROJECTS_ROOT") or (DEX_DIR / "projects"))
TEMPLATES_ROOT = Path(os.environ.get("DEX_TEMPLATES_ROOT") or (DEX_DIR / "templates"))
SCHEMAS_DIR = DEX_DIR / "docs" / "schemas"
EXAMPLES_DIR = DEX_DIR / "docs" / "examples"

# Kit/module registry (vendor kits, source repos, and KITS manifests)
KITS_REGISTRY_ROOT = Path(os.environ.get("DEX_KITS_ROOT") or (DEX_DIR / "kits"))
KITS_MANIFEST_ROOT = Path(os.environ.get("DEX_KITS_MANIFEST_ROOT") or (USB_ROOT / "KITS"))
OPENSOURCE_ROOT = Path(os.environ.get("DEX_OPENSOURCE_ROOT") or (USB_ROOT / "OpenSource"))
# Systems that builds wrote themselves and that the next game takes from here (systems_shelf.py)
SYSTEMS_ROOT = Path(os.environ.get("DEX_SYSTEMS_ROOT") or (DEX_DIR / "systems"))
# Models that are ready for every engine: trees, realistic people and places (cast_real.py)
GAME_READY_ROOT = Path(os.environ.get("DEX_GAME_READY_ROOT") or (USB_ROOT / "GameReady"))
# Games that were put away, one zip file each (studio_archive.py)
ARCHIVE_ROOT = Path(os.environ.get("DEX_ARCHIVE_ROOT") or (USB_ROOT / "DEX-Archive"))
DB_DIR = DEX_DIR / "db"
DB_PATH = Path(os.environ.get("DEX_DB_PATH") or (DB_DIR / "dex.db"))

# Ensure directories exist
DB_DIR.mkdir(parents=True, exist_ok=True)
PROJECTS_ROOT.mkdir(parents=True, exist_ok=True)

DEX_VERSION = "1.0.0"

# API settings
# Only this computer. DEX has no login: set DEX_HOST=0.0.0.0 only in a network you trust.
API_HOST = os.environ.get("DEX_HOST") or "127.0.0.1"
API_PORT = 8765

# Supported asset categories
CATEGORIES = [
    "3d",
    "2d",
    "texture",
    "audio",
    "sfx",
    "music",
    "rigging",
    "animation",
    "interface",
    "fx",
    "other",
]

# File extensions grouped by category (for auto-categorization during scan)
EXTENSION_MAP = {
    # 3D models
    ".fbx": "3d",
    ".obj": "3d",
    ".gltf": "3d",
    ".glb": "3d",
    ".blend": "3d",
    ".ma": "3d",
    ".mb": "3d",
    ".x": "3d",
    ".3ds": "3d",
    ".stl": "3d",
    # Textures/images
    ".png": "texture",
    ".jpg": "texture",
    ".jpeg": "texture",
    ".tga": "texture",
    ".bmp": "texture",
    ".psd": "texture",
    ".tif": "texture",
    ".tiff": "texture",
    ".exr": "texture",
    ".hdr": "texture",
    ".mat": "texture",
    # Audio
    ".wav": "audio",
    ".mp3": "audio",
    ".ogg": "audio",
    ".flac": "audio",
    ".aiff": "audio",
    ".m4a": "audio",
    ".wma": "audio",
    # 2D art
    ".ai": "2d",
    ".eps": "2d",
    ".svg": "2d",
    # Animation
    ".anim": "animation",
    ".psa": "animation",
    # Rigging
    ".psk": "rigging",
    ".pskx": "rigging",
    # Unreal content (name intent still separates textures/materials)
    ".umap": "3d",
    ".uasset": "3d",
    ".unity": "interface",
    ".prefab": "interface",
    # Archives/packages
    ".zip": "archive",
    ".unitypackage": "archive",
    ".rar": "archive",
    ".7z": "archive",
    ".tar": "archive",
    ".gz": "archive",
    # Documents
    ".pdf": "document",
    ".doc": "document",
    ".docx": "document",
    ".txt": "document",
    ".rtf": "document",
    ".md": "document",
}

# Default scan roots — known asset folders on the USB.
# Add folder names here as you acquire more libraries.
ASSET_FOLDERS = ["Synty", "AudioHero", "Humble", "Leartes", "Fab",
                 "Assets", "FreeAssets", "itch"]
# Kit/module lanes are parsed by the kit manifest/registry, not indexed as raw
# asset files: OpenSource contains code repositories, KITS contains manifests.
KIT_FOLDERS = ["OpenSource", "KITS"]
SCAN_ROOTS = [USB_ROOT / f for f in ASSET_FOLDERS]

# Ignored folders/files during scan
IGNORE_DIRS = {
    "$RECYCLE.BIN",
    "System Volume Information",
    "DEX",
    "dex_build",
}

IGNORE_NAMES = {
    "desktop.ini",
    ".DS_Store",
    "Thumbs.db",
    "README.md",
    "manifest.csv",
    "manifest.json",
}

IGNORE_EXTENSIONS = {
    ".lnk",
    ".ini",
    ".db",
    ".sys",
}

# Friendly-name cleanup: strip these prefixes and extensions for display
FRIENDLY_STRIP_PREFIXES = [
    "ANIMATION_",
    "POLYGON_",
    "INTERFACE_",
    "TEXTURE_",
    "AUDIO_",
    "SFX_",
    "MUSIC_",
    "RIGGING_",
    "MODEL_",
]

FRIENDLY_STRIP_SUFFIXES = [
    "_ICON",
    "_ICON.png",
    "_ICON.jpg",
    "_SourceFiles",
    "_SourceFiles_v3",
]


def friendly_name(file_name: str) -> str:
    """Return a human-friendly display name for an asset file."""
    name = file_name
    # Strip extension
    if "." in name:
        name = name.rsplit(".", 1)[0]
    # Strip known prefixes (case-insensitive)
    low = name
    for prefix in FRIENDLY_STRIP_PREFIXES:
        if low.upper().startswith(prefix):
            name = name[len(prefix):]
            low = name
            break
    # Strip known suffixes
    for suffix in FRIENDLY_STRIP_SUFFIXES:
        if low.upper().endswith(suffix.upper()):
            name = name[: -len(suffix)]
            low = name
            break
    # Replace underscores/hyphens with spaces, collapse multiple spaces
    name = name.replace("_", " ").replace("-", " ")
    import re
    name = re.sub(r"\s+", " ", name).strip()
    return name or file_name


def rel_path(usb_path: Path) -> str:
    """Return a path relative to the USB root, using forward slashes.

    Uses string normalisation instead of ``Path.resolve()`` so the scanner does
    not issue two realpath syscalls per file (which dominates scan time on slow
    or network-backed drives). Falls back to ``resolve()`` only when the paths
    are not share a common prefix.
    """
    root = os.path.abspath(str(USB_ROOT))
    candidate = os.path.abspath(str(usb_path))
    try:
        rel = os.path.relpath(candidate, root)
    except ValueError:
        rel = str(usb_path)
    if rel == os.pardir or rel.startswith(os.pardir + os.sep):
        try:
            rel = str(Path(candidate).resolve().relative_to(Path(root).resolve()))
        except ValueError:
            rel = str(usb_path)
    return rel.replace("\\", "/")


def abs_path(rel: str) -> Path:
    """Convert a relative USB path to an absolute Path on this machine."""
    return USB_ROOT / rel.replace("/", "\\")


def usb_root_str() -> str:
    """Return the USB root as a string (e.g., 'G:\\')."""
    return str(USB_ROOT.resolve()) + "\\"


if __name__ == "__main__":
    print(f"USB Root: {USB_ROOT}")
    print(f"DEX Dir:  {DEX_DIR}")
    print(f"Assets:   {ASSETS_ROOT}")
    print(f"DB:       {DB_PATH}")