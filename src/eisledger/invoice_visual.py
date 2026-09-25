"""Auditable close-up views of photographed documents; original evidence is retained."""
from __future__ import annotations
import hashlib
import json
import sys
import subprocess
from pathlib import Path
from PIL import Image


def detail_views(source: Path, directory: Path) -> list[dict]:
    with Image.open(source) as image:
        width, height = image.size
        if max(width, height) <= 2200:
            return []
        views = []
        for index, (start, end) in enumerate(((0, .45), (.275, .725), (.55, 1))):
            box = (0, int(height * start), width, int(height * end)) if height >= width else (int(width * start), 0, int(width * end), height)
            target = directory / f"detail-{source.stem}-{index}.jpg"
            image.crop(box).convert('RGB').save(target, quality=95)
            data = target.read_bytes()
            if len(data) > 8 * 1024 * 1024:
                target.unlink()
                continue
            try:
                result = subprocess.run(['tesseract', str(target), 'stdout', '-l', 'eng+fra+deu', '--psm', '6'], capture_output=True, text=True, timeout=20, check=True)
                ocr = result.stdout[:128000]
            except (subprocess.SubprocessError, OSError):
                ocr = ''
            views.append({'path': str(target), 'crop': list(box), 'sha256': hashlib.sha256(data).hexdigest(), 'ocr': ocr})
        return views


if __name__ == '__main__':
    print(json.dumps(detail_views(Path(sys.argv[1]), Path(sys.argv[2]))))
