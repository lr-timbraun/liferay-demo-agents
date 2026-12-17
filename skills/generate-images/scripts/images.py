#!/usr/bin/env python3
"""
Produces one web-ready image for a demo slot from the workspace's image provider, and records where it came from.

  python "<skill_dir>/scripts/images.py" --check
      Which providers work, and which one the workspace uses (setting images.provider). Generates nothing.
  python "<skill_dir>/scripts/images.py" generate --out <file.jpg> --prompt "<what to show>" --query "<stock search words>"
                                       [--aspect 16:9] [--size 1K] [--pick 1]
      Generates (gemini, openai) or finds (pixabay, openverse) the image. When the chosen provider fails, it falls back
      to stock photos (Pixabay with a key, then Openverse) and says so. Give both --prompt and --query so the fallback
      can search. --pick N takes the N-th stock search result (after the one you looked at did not fit).
  python "<skill_dir>/scripts/images.py" placeholder --out <file.jpg> --colors "#0b5fff,#003366" [--aspect 16:9]
      A gradient without text, for decorative slots only (backgrounds, banners) when no image source works.

Run it from the workspace root. The result is a cropped, resized, compressed JPEG (1K: long edge at most 1600 px, 2K: at most 2400 px; never enlarged),
and its source record (provider, model or page, creator, license) goes to liferay/image-sources/<path>.json.
Look at every image before you use it. Exit code 1 when no provider delivered an image.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
from lda import images


def check():
    current = images.chosen()
    failed = False
    for name, (state, message) in images.check_all().items():
        print(f"  {state:<8}{name:<10} {images.PROVIDERS[name].kind:<10} {message}")
        failed |= name == current and state != "ok"
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("Error: Pillow is not installed: python -m pip install Pillow")
        return 1
    print(f"Chosen provider: {current or 'none (stock photos until the user chooses one with /lda:settings)'}")
    if failed:
        print(
            f"Error: the chosen provider {current} does not work; tell the orchestrator (the user fixes it in /lda:settings)"
        )
        return 1
    return 0


def generate(args):
    try:
        images.parse_aspect(args.aspect)
    except ValueError as error:
        print(f"Error: {error}")
        return 1
    if not args.prompt and not args.query:
        print("Error: give --prompt (for generators) and --query (for stock photos)")
        return 1
    request = images.Request(args.prompt or "", args.query or "", args.aspect, args.size, args.pick)
    primary = images.chosen()
    record, failures = images.produce(request, args.out, primary)
    for name, error in failures:
        print(f"  {name} failed: {error}")
    if record is None:
        print(
            "Error: no provider delivered an image. Decorative slot: use `placeholder`. Slot that needs a real "
            "subject: report it to the orchestrator with the errors above."
        )
        return 1
    if record["provider"] != primary and primary:
        print(f"Fallback: {primary} failed, so the image is a stock photo from {record['provider']}.")
    print(
        f"Wrote {record['file']} ({record['width']}x{record['height']}) from {record['provider']}; "
        f"source record {images.source_path(args.out).as_posix()}"
    )
    print(json.dumps({k: v for k, v in record.items() if k != "file"}, ensure_ascii=False))
    print("Now look at the image before you use it (generate-images skill, Image Review).")
    return 0


def placeholder(args):
    colors = [c.strip() for c in args.colors.split(",")]
    if len(colors) != 2 or not all(len(c.lstrip("#")) == 6 for c in colors):
        print('Error: --colors takes two hex colors, e.g. "#0b5fff,#003366"')
        return 1
    data, (width, height) = images.placeholder(colors, args.aspect, args.size)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    record_path = images.source_path(out)
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "provider": "placeholder",
        "colors": colors,
        "license": "made by LDA",
        "file": out.as_posix(),
        "width": width,
        "height": height,
    }
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote placeholder {out.as_posix()} ({width}x{height}); source record {record_path.as_posix()}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="which providers work; generates nothing")
    commands = parser.add_subparsers(dest="command")
    for name in ("generate", "placeholder"):
        sub = commands.add_parser(name)
        sub.add_argument("--out", required=True, help="the JPEG to write, e.g. liferay/content/news/hero.jpg")
        sub.add_argument("--aspect", default="16:9", help="W:H, e.g. 16:9, 1:1, 4:3 (default 16:9)")
        sub.add_argument("--size", default="1K", choices=sorted(images.LONG_EDGE), help="1K (default) or 2K")
        if name == "generate":
            sub.add_argument("--prompt", help="what the image shows, for gemini and openai")
            sub.add_argument("--query", help="a few search words, for pixabay and openverse (and the fallback)")
            sub.add_argument("--pick", type=int, default=1, help="use the N-th stock search result (default 1)")
        else:
            sub.add_argument("--colors", required=True, help='two hex colors from the style book, "#rrggbb,#rrggbb"')
    args = parser.parse_args()
    if args.check:
        sys.exit(check())
    if args.command == "generate":
        sys.exit(generate(args))
    if args.command == "placeholder":
        sys.exit(placeholder(args))
    parser.print_help()
    sys.exit(1)


if __name__ == "__main__":
    main()
