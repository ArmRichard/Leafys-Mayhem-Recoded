from __future__ import annotations

import argparse
from pathlib import Path

import unrealsdk
from mods_base import ENGINE, command

from .utils import log

# Can a PNG on disk become a game texture? KismetRenderingLibrary.
# ImportFileAsTexture2D is a stock Unreal function, but shipping builds sometimes
# strip it, so nothing here is assumed to work - every step logs what it found.
# maps.py uses load_image() to put the texture on a map icon.
_DEFAULT_IMAGE = "vending_icon.png"
_loaded: dict[str, object] = {}  # keep references so the texture isn't collected


def _library():
    for name in ("KismetRenderingLibrary", "/Script/Engine.KismetRenderingLibrary"):
        try:
            cls = unrealsdk.find_class(name) if not name.startswith("/") else unrealsdk.find_object("Class", name)
            return cls.ClassDefaultObject
        except Exception as e:
            log(f"<image> couldn't find {name}: {e!r}")
    return None


def load_texture(path: Path):
    lib = _library()
    if lib is None:
        return None
    world = ENGINE.GameViewport.World
    try:
        texture = lib.ImportFileAsTexture2D(world, str(path))
    except Exception as e:
        log(f"<image> ImportFileAsTexture2D failed: {e!r}")
        return None
    return texture


def load_image(name: str | None = None) -> tuple[object, Path] | None:
    """Load a PNG next to the mod and return (texture, path). Cached by path."""
    path = Path(__file__).parent / (name or _DEFAULT_IMAGE)
    if not path.exists():
        log(f"<image> {path} not found")
        return None
    key = str(path.resolve())
    texture = _loaded.get(key)
    if texture is not None:
        return texture, path
    texture = load_texture(path)
    if texture is None:
        log("<image> no texture returned - the import route doesn't work here")
        return None
    _loaded[key] = texture
    log(f"<image> loaded {path.name}: {texture}")
    for attr in ("SizeX", "SizeY"):
        try:
            log(f"<image>   {attr} = {getattr(texture, attr)}")
        except Exception:
            pass
    try:
        log(f"<image>   class = {texture.Class}")
    except Exception:
        pass
    return texture, path


@command(description="Test loading a PNG from the mod folder as a game texture (default vending_icon.png)")
def ap_image_test(args: argparse.Namespace) -> None:
    try:
        world = ENGINE.GameViewport.World
        log(f"<image> current map: {world}")
    except Exception as e:
        log(f"<image> couldn't read the current map: {e!r}")

    loaded = load_image(getattr(args, "file", None))
    if loaded is None:
        return
    log(f"<image> {loaded[1].name} is loaded and ready to use")


ap_image_test.add_argument("file", nargs="?", default=None, help="PNG file name in the mod folder")
