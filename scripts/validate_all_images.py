"""Comprehensive dual-entity image validator for Twiggy Genie.

Validates:
  1. All 3,000 dishes (/assets/dishes/<dish_id>.webp):
     coverage, missing, broken, duplicate URLs, SHA-256 duplicates, pHash near-duplicates.
  2. All 120 restaurants (/assets/restaurants/<restaurant_id>.webp):
     coverage, missing, broken, duplicate URLs, SHA-256 duplicates, pHash near-duplicates.
  3. Strict Cross-Entity Separation:
     ensures ZERO restaurant URLs reference /assets/dishes/, and ZERO restaurant image
     SHA-256 hashes or perceptual hashes overlap with ANY dish image.

Writes exact results to data/image_validation_report.json.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Set

import imagehash
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT / "twiggy_genie_v1"
DISH_DIR = ROOT / "frontend" / "public" / "assets" / "dishes"
REST_DIR = ROOT / "frontend" / "public" / "assets" / "restaurants"
DISH_MANIFEST = ROOT / "data" / "dish_image_manifest.json"
REST_MANIFEST = ROOT / "data" / "restaurant_image_manifest.json"
REPORT_PATH = ROOT / "data" / "image_validation_report.json"


def _validate_entity(
    records: List[Dict[str, Any]],
    manifest_path: Path,
    asset_dir: Path,
    expected_prefix: str,
    forbidden_prefix: str,
    phash_threshold: int,
) -> tuple[Dict[str, Any], Set[str], Set[str]]:
    manifest: Dict[str, Dict[str, Any]] = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    )
    missing: List[str] = []
    broken: List[Dict[str, str]] = []
    forbidden_refs: List[str] = []
    url_map: Dict[str, List[str]] = collections.defaultdict(list)
    sha_map: Dict[str, List[str]] = collections.defaultdict(list)
    phashes: List[tuple[str, imagehash.ImageHash]] = []

    for rec in records:
        eid = rec["id"]
        meta = manifest.get(eid)
        if not meta:
            missing.append(eid)
            continue

        url = str(meta.get("image_url", ""))
        if forbidden_prefix in url or not url.startswith(expected_prefix):
            forbidden_refs.append(eid)

        fp = asset_dir / f"{eid}.webp"
        if not fp.exists() or fp.stat().st_size == 0:
            missing.append(eid)
            continue

        url_map[url].append(eid)
        try:
            raw = fp.read_bytes()
            sha = hashlib.sha256(raw).hexdigest()
            sha_map[sha].append(eid)
            with Image.open(fp) as img:
                img.load()
                phashes.append((eid, imagehash.phash(img)))
        except Exception as exc:
            broken.append({"id": eid, "error": str(exc)})

    dup_urls = {k: v for k, v in url_map.items() if len(v) > 1}
    dup_shas = {k: v for k, v in sha_map.items() if len(v) > 1}

    exact_ph: Dict[str, List[str]] = collections.defaultdict(list)
    for eid, ph in phashes:
        exact_ph[str(ph)].append(eid)
    dup_ph_exact = {k: v for k, v in exact_ph.items() if len(v) > 1}

    near_pairs: List[Dict[str, Any]] = []
    buckets: Dict[str, List[tuple[str, imagehash.ImageHash]]] = collections.defaultdict(list)
    for eid, ph in phashes:
        buckets[str(ph)[:4]].append((eid, ph))
    for b_items in buckets.values():
        for i in range(len(b_items)):
            id_a, ph_a = b_items[i]
            for j in range(i + 1, len(b_items)):
                id_b, ph_b = b_items[j]
                dist = int(ph_a - ph_b)
                if dist <= phash_threshold:
                    near_pairs.append({"a": id_a, "b": id_b, "hamming": dist})

    assigned = len(records) - len(missing)
    summary = {
        "total": len(records),
        "assigned": assigned,
        "coverage_pct": round((assigned / max(len(records), 1)) * 100, 2),
        "missing_count": len(missing),
        "missing_sample": missing[:15],
        "broken_count": len(broken),
        "broken_sample": broken[:15],
        "forbidden_cross_entity_paths": forbidden_refs,
        "duplicate_url_groups": len(dup_urls),
        "duplicate_sha256_groups": len(dup_shas),
        "duplicate_phash_exact_groups": len(dup_ph_exact),
        "near_duplicate_pairs_count": len(near_pairs),
        "near_duplicate_pairs_sample": near_pairs[:20],
        "passed": (
            len(missing) == 0
            and len(broken) == 0
            and len(forbidden_refs) == 0
            and len(dup_urls) == 0
            and len(dup_shas) == 0
            and len(dup_ph_exact) == 0
            and len(near_pairs) == 0
        ),
    }
    return summary, set(sha_map.keys()), set(exact_ph.keys())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phash-threshold", type=int, default=4)
    args = parser.parse_args()

    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    rests = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))

    dish_report, dish_shas, dish_phashes = _validate_entity(
        dishes, DISH_MANIFEST, DISH_DIR, "/assets/dishes/", "/assets/restaurants/", args.phash_threshold
    )
    rest_report, rest_shas, rest_phashes = _validate_entity(
        rests, REST_MANIFEST, REST_DIR, "/assets/restaurants/", "/assets/dishes/", args.phash_threshold
    )

    sha_overlap = sorted(dish_shas & rest_shas)
    phash_overlap = sorted(dish_phashes & rest_phashes)

    report = {
        "dishes": dish_report,
        "restaurants": rest_report,
        "cross_entity_isolation": {
            "shared_sha256_hashes": len(sha_overlap),
            "shared_phash_exact": len(phash_overlap),
            "isolated": len(sha_overlap) == 0 and len(phash_overlap) == 0,
        },
        "all_acceptance_checks_passed": (
            dish_report["passed"]
            and rest_report["passed"]
            and len(sha_overlap) == 0
            and len(phash_overlap) == 0
        ),
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nSaved dual-entity validation report to: {REPORT_PATH}")


if __name__ == "__main__":
    main()
