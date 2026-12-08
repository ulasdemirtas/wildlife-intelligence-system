#!/usr/bin/env bash
set -euo pipefail

# Usage: ./extract_black_bears.sh /path/to/source_dataset /path/to/black_bear_only
# Requires python3 (standard library). Recursively finds Pascal VOC XML files.

if [[ $# -ne 2 ]]; then
  echo "Usage: $0 SOURCE_DATASET OUTPUT_DIRECTORY" >&2
  exit 2
fi
SOURCE=$(realpath "$1")
mkdir -p "$2"
DEST=$(realpath "$2")
if [[ "$SOURCE" == "$DEST" || "$DEST" == "$SOURCE"/* ]]; then
  echo "Error: output directory must be outside the source dataset." >&2
  exit 2
fi

python3 - "$SOURCE" "$DEST" <<'PY'
import sys
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

source, dest = map(Path, sys.argv[1:])
if not source.is_dir():
    sys.exit(f"Source directory not found: {source}")
(dest / 'images').mkdir(parents=True, exist_ok=True)
(dest / 'annotations').mkdir(parents=True, exist_ok=True)

images = {}
for p in source.rglob('*'):
    if p.is_file() and p.suffix.lower() in {'.jpg', '.jpeg', '.png'}:
        images.setdefault(p.name.lower(), []).append(p)

copied, skipped, ambiguous = 0, 0, 0
for xml in sorted(source.rglob('*.xml')):
    try:
        root = ET.parse(xml).getroot()
    except ET.ParseError as exc:
        print(f"SKIP invalid XML: {xml}: {exc}")
        skipped += 1
        continue
    labels = [((o.findtext('name') or '').strip().casefold().replace('_','').replace(' ',''))
              for o in root.findall('object')]
    if 'blackbear' not in labels:
        continue
    filename = Path(root.findtext('filename') or '').name
    matches = images.get(filename.lower(), []) if filename else []
    if not matches:
        # Fallback for XML files with no filename or a stale filename.
        matches = [p for ext in ('.jpg', '.jpeg', '.png')
                   for p in images.get(xml.stem.lower() + ext, [])]
    if len(matches) != 1:
        print(f"SKIP {'missing' if not matches else 'ambiguous'} image for {xml} (matches={len(matches)})")
        ambiguous += 1
        continue
    img = matches[0]
    # Use a deterministic relative-path prefix to avoid overwriting duplicate basenames.
    import hashlib
    tag = hashlib.sha1(str(xml.relative_to(source)).encode()).hexdigest()[:10]
    name = f"{xml.stem}_{tag}"
    shutil.copy2(img, dest / 'images' / (name + img.suffix.lower()))
    # Rewrite XML filename so the converter can match the copied image.
    root.find('filename').text = name + img.suffix.lower() if root.find('filename') is not None else ''
    if root.find('filename') is None:
        ET.SubElement(root, 'filename').text = name + img.suffix.lower()
    ET.ElementTree(root).write(dest / 'annotations' / (name + '.xml'), encoding='utf-8', xml_declaration=True)
    copied += 1
print(f"Done: {copied} black-bear image/XML pairs copied; {skipped} malformed XML; {ambiguous} missing/ambiguous images.")
print(f"Output: {dest}")
PY
