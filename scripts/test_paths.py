"""Checks for clickable file paths in answers (no AI, nothing is opened).

Run:  .venv\\Scripts\\python.exe scripts\\test_paths.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from markdown_it import MarkdownIt  # noqa: E402

from desktop.paths import linkify_paths, show_in_explorer  # noqa: E402

md = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable(["table", "strikethrough"])
results: list[bool] = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'[PASS]' if ok else '[FAIL]'} {name}" + ("" if ok else f"\n        {detail}"))


def links(html: str) -> list[str]:
    import re
    return [m.replace("&amp;", "&") for m in re.findall(r'data-path="([^"]*)"', html)]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="paths_test_"))
    folder = tmp / "my photos"
    folder.mkdir()
    photo = folder / "valid passport.jpg"
    photo.write_bytes(b"x")
    amp = tmp / "Tom & Jerry.txt"
    amp.write_text("x", encoding="utf-8")

    out = linkify_paths(md.render(f"I found **{photo}**. It is a photo."))
    check("Path with spaces inside bold, sentence after it", links(out) == [str(photo)], out)

    out = linkify_paths(md.render(f"- `{photo}`\n- {folder}, the folder"))
    check("Path in code + folder followed by a comma", links(out) == [str(photo), str(folder)], out)

    out = linkify_paths(md.render(f"Saved {tmp}\\does_not_exist.txt"))
    check("Missing file: only the existing folder part is linked", links(out) == [str(tmp)], out)

    out = linkify_paths(md.render(f"Files: {photo} and {amp}."))
    check("Two paths in one line (one with &)", links(out) == [str(photo), str(amp)], out)

    out = linkify_paths(md.render(f"[my link](https://example.com) and Z:\\nothing\\here.txt"))
    check("Web links untouched, missing drive not linked", not links(out) and 'href="https://example.com"' in out, out)

    out = linkify_paths(md.render("<img src=x onerror=alert(1)> C:\\Windows"))
    check("Raw HTML stays harmless text", "<img" not in out and "&lt;img" in out, out)

    check("Explorer: refuses network path", not show_in_explorer(r"\\server\share\x.txt"))
    check("Explorer: refuses missing path", not show_in_explorer(str(tmp / "nope.txt")))
    check("Explorer: refuses relative path", not show_in_explorer("notes.txt"))

    print(f"\n{sum(results)}/{len(results)} checks passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
