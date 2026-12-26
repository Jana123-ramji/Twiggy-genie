"""Automated validation & duplicate detector across all 3,000 Twiggy Genie dishes.

Checks:
  - Total dishes vs assigned manifest images
  - Missing image files
  - Broken/unreadable image files
  - Duplicate image URLs
  - Duplicate SHA-256 exact file hashes
  - Visual near-duplicate clusters via perceptual hash (pHash, Hamming distance <= threshold)

Writes exact results to data/image_validation_report.json.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import imagehash
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT / "twiggy_genie_v1"
IMAGES_DIR = ROOT / "frontend" / "public" / "images" / "dishes"
MANIFEST_PATH = ROOT / "data" / "dish_image_manifest.json"
REPORT_PATH = ROOT / "data" / "image_validation_report.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phash-threshold", type=int, default=4, help="Max Hamming distance to flag visual duplicate.")
    args = parser.parse_args()

    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    manifest: Dict[str, Dict[str, Any]] = (
        json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {}
    )

    missing: List[str] = []
    broken: List[Dict[str, str]] = []
    url_map: Dict[str, List[str]] = collections.defaultdict(list)
    sha_map: Dict[str, List[str]] = collections.defaultdict(list)
    phashes: List[tuple[str, imagehash.ImageHash]] = []

    for d in dishes:
        did = d["id"]
        meta = manifest.get(did)
        if not meta:
            missing.append(did)
            continue

        fp = IMAGES_DIR / f"{did}.webp"
        if not fp.exists() or fp.stat().st_size == 0:
            missing.append(did)
            continue

        url_map[meta.get("image_url", "")].append(did)
        try:
            raw = fp.read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            sha_map[sha].append(did)
            with Image.open(fp) as img:
                img.load()
                ph = imagehash.phash(img)
                phashes.append((did, ph))
        except Exception as exc:
            broken.append({"dish_id": did, "error": str(exc)})

    dup_urls = {u: ids for u, ids in url_map.items() if len(ids) > 1}
    dup_shas = {s: ids for s, ids in sha_map.items() if len(ids) > 1}

    # Exact pHash duplicate groups + near-duplicate scan
    exact_ph_groups: Dict[str, List[str]] = collections.defaultdict(list)
    for did, ph in phashes:
        exact_ph_groups[str(ph)].append(did)
    dup_phash_exact = {k: v for k, v in exact_ph_groups.items() if len(v) > 1}

    near_pairs: List[Dict[str, Any]] = []
    if len(phashes) <= 1000:
        for i in range(len(phashes)):
            id_a, ph_a = phashes[i]
            for j in range(i + 1, len(phashes)):
                id_b, ph_b = phashes[j]
                dist = int(ph_a - ph_b)
                if dist <= args.phash_threshold:
                    near_pairs.append({"a": id_a, "b": id_b, "hamming": dist})
    else:
        # Bucket by top 16 bits for fast approximate lookup on 3,000+ images
        buckets: Dict[str, List[tuple[str, imagehash.ImageHash]]] = collections.defaultdict(list)
        for did, ph in phashes:
            buckets[str(ph)[:4]].append((did, ph))
        for b_items in buckets.values():
            for i in range(len(b_items)):
                id_a, ph_a = b_items[i]
                for j in range(i + 1, len(b_items)):
                    id_b, ph_b = b_items[j]
                    dist = int(ph_a - ph_b)
                    if dist <= args.phash_threshold:
                        near_pairs.append({"a": id_a, "b": id_b, "hamming": dist})

    assigned = len(dishes) - len(missing)
    report = {
        "total_dishes": len(dishes),
        "dishes_with_assigned_images": assigned,
        "coverage_pct": round((assigned / max(len(dishes), 1)) * 100, 2),
        "missing_images_count": len(missing),
        "missing_sample": missing[:20],
        "broken_images_count": len(broken),
        "broken_images": broken[:20],
        "duplicate_url_groups": len(dup_urls),
        "duplicate_sha256_groups": len(dup_shas),
        "duplicate_phash_exact_groups": len(dup_phash_exact),
        "near_duplicate_pairs_count": len(near_pairs),
        "near_duplicate_pairs_sample": near_pairs[:30],
        "phash_threshold": args.phash_threshold,
        "all_checks_pass_100pct": (
            len(missing) == 0
            and len(broken) == 0
            and len(dup_urls) == 0
            and len(dup_shas) == 0
            and len(dup_phash_exact) == 0
            and len(near_pairs) == 0
        ),
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nSaved validation report to: {REPORT_PATH}")


if __name__ == "__main__":
    main()
