"""Make the app icon from your picture (removes the text under the "AI" logo).

    .venv\\Scripts\\python.exe scripts\\make_icon.py "C:\\path\\to\\icon.jpg" [preview folder]

Writes ui/icon.png (256 px), ui/icon-small.png (robot face, for the tray and tiny sizes)
and ui/icon.ico (16-256 px; small sizes use the robot face, so they stay clear).
Made for a 512x512 picture: robot + "AI" at the top, text lines underneath.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "ui"

CLEAR = (36, 34, 476, 468)    # the middle part that is made dark (the glowing frame stays as it is)
CONTENT = (50, 42, 462, 360)  # robot + ring + "AI" (left, top, right, bottom); the text is lower
SHIFT = 46                    # move the robot + "AI" down to the middle
FACE = (112, 74, 400, 250)    # the robot's head with headphones
DARK = (4, 9, 17)             # the picture's background colour


def soft_mask(size: tuple[int, int], edge: int) -> Image.Image:
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rectangle((edge, edge, size[0] - edge, size[1] - edge), fill=255)
    return m.filter(ImageFilter.GaussianBlur(edge / 2))


def full_icon(src: Image.Image) -> Image.Image:
    src = src.convert("RGB").resize((512, 512), Image.LANCZOS)
    out = src.copy()
    w, h = CLEAR[2] - CLEAR[0], CLEAR[3] - CLEAR[1]
    out.paste(Image.new("RGB", (w, h), DARK), CLEAR[:2], soft_mask((w, h), 10))   # old robot + text gone
    block = src.crop(CONTENT)
    out.paste(block, (CONTENT[0], CONTENT[1] + SHIFT), soft_mask(block.size, 12))
    return rounded(out)

def rounded(im: Image.Image, radius_frac: float = 0.2) -> Image.Image:
    """Transparent corners (the picture's rounded square, without the white corners)."""
    im = im.convert("RGBA")
    m = Image.new("L", (im.width * 4, im.height * 4), 0)
    r = int(im.width * 4 * radius_frac)
    ImageDraw.Draw(m).rounded_rectangle((8, 8, m.width - 8, m.height - 8), radius=r, fill=255)
    im.putalpha(m.resize(im.size, Image.LANCZOS))
    return im


def face_icon(src: Image.Image) -> Image.Image:
    """Only the robot's face on a dark rounded square: readable at 16-32 px."""
    src = src.convert("RGB").resize((512, 512), Image.LANCZOS)
    face = src.crop(FACE)
    size = 256
    canvas = Image.new("RGB", (size, size), DARK)
    w = int(size * 0.94)
    h = int(face.height * w / face.width)
    face = face.resize((w, h), Image.LANCZOS)
    canvas.paste(face, ((size - w) // 2, (size - h) // 2 + 4), soft_mask(face.size, 6))
    return rounded(canvas, 0.22)

def main() -> int:
    src = Image.open(sys.argv[1])
    full, face = full_icon(src), face_icon(src)
    full.resize((256, 256), Image.LANCZOS).save(UI / "icon.png")
    face.resize((64, 64), Image.LANCZOS).save(UI / "icon-small.png")
    sizes = {16: face, 20: face, 24: face, 32: face, 40: full, 48: full, 64: full, 128: full, 256: full}
    frames = [img.resize((s, s), Image.LANCZOS) for s, img in sizes.items()]
    frames[-1].save(UI / "icon.ico", sizes=[(s, s) for s in sizes], append_images=frames[:-1])
    if len(sys.argv) > 2:                                    # optional: big previews to look at
        full.save(Path(sys.argv[2]) / "icon_full.png")
        face.save(Path(sys.argv[2]) / "icon_face.png")
    print("Wrote ui/icon.png, ui/icon-small.png, ui/icon.ico")
    return 0


if __name__ == "__main__":
    sys.exit(main())
