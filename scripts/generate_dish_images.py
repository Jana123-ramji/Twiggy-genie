"""Resumable batch generator creating strictly unique WebP food photos per dish_id (D0001-D3000).

Uses the Gemini Image Generation API (configurable via IMAGE_GEN_MODEL in .env).
Every dish receives a deterministic, unique prompt incorporating:
  - exact dish name & portion variant (Base / Regular / Large / Combo / Special)
  - cuisine, city, restaurant culinary style
  - veg / egg / nonveg / Jain diet & spice level
  - distinct plating, vessel, angle, lighting & table backdrop per dish_id so even
    dishes sharing a base name across restaurants look visually distinct.

Saves optimized WebP images to frontend/public/images/dishes/<dish_id>.webp,
updates the persistent dish_images DB table, and writes data/dish_image_manifest.json.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

import imagehash
from google import genai
from google.genai import types
from PIL import Image

from backend.app.database import SessionLocal, init_db
from backend.app.models import DishImage

DATASET_DIR = ROOT / "twiggy_genie_v1"
OUTPUT_DIR = ROOT / "frontend" / "public" / "assets" / "dishes"
MANIFEST_PATH = ROOT / "data" / "dish_image_manifest.json"
DEFAULT_MODEL = os.getenv("IMAGE_GEN_MODEL", "models/gemini-3.1-flash-lite-image")

# Visual diversity axes keyed deterministically by dish index so all 3,000 IDs diverge visually
VESSELS = [
    "matte black ceramic plate",
    "handcrafted terracotta clay plate",
    "traditional brushed brass thali plate",
    "white speckled stoneware bowl",
    "banana leaf lined woven tray",
    "warm walnut wooden platter",
    "slate stone serving board",
    "antique copper serving bowl",
    "cream glazed artisan bowl",
    "deep indigo ceramic bowl",
]
ANGLES = [
    "45-degree hero dining angle",
    "overhead flat-lay food photography angle",
    "low close-up macro angle showing texture and steam",
    "three-quarter editorial restaurant table angle",
]
LIGHTING = [
    "warm golden morning window daylight with soft shadows",
    "moody high-contrast fine-dining candlelight ambiance",
    "bright natural airy cafe daylight",
    "rich warm tungsten evening restaurant lighting",
    "crisp diffused studio food-magazine lighting",
]
BACKDROPS = [
    "dark weathered teakwood dining table",
    "natural off-white linen tablecloth with subtle weave",
    "honed dark grey marble countertop",
    "terracotta-tiled Indian kitchen table",
    "warm sandstone tabletop with brass cutlery edge",
    "charcoal slate table with subtle spices scattered out of focus",
    "muted sage ceramic dining surface",
    "rustic bamboo mat over light oak table",
]
GARNISH_NOTES = [
    "fresh cilantro sprigs and lime wedge beside",
    "lightly toasted whole spices and crisp curry leaves",
    "delicate wisps of rising aromatic steam",
    "tiny bowls of mint chutney and sliced red onion in background",
    "subtle drizzle of glistening oil/ghee catching the light",
    "clean minimalist fine-dining plating with zero clutter",
]


def _build_dish_prompt(dish: Dict[str, Any], rest: Dict[str, Any]) -> str:
    idx = int(re.sub(r"\D", "", dish["id"]) or "1")
    name = dish["name"]
    variant_match = re.search(r"\((Regular|Large|Combo|Special)\)$", name)
    variant = variant_match.group(1) if variant_match else "Signature"
    base_name = re.sub(r"\s*\((Regular|Large|Combo|Special)\)$", "", name).strip()

    diet_desc = (
        "strictly pure vegetarian Jain (no onion, no garlic, no root vegetables)"
        if dish.get("jain_friendly")
        else {
            "veg": "pure vegetarian",
            "egg": "eggetarian containing egg",
            "nonveg": "authentic non-vegetarian",
        }.get(dish.get("veg_type", "veg"), "authentic Indian")
    )

    spice = int(dish.get("spice_level", 2))
    spice_visual = (
        "mild, creamy, gentle appearance"
        if spice <= 1
        else "lightly spiced golden hues"
        if spice == 2
        else "rich vibrant red-amber masala spices"
        if spice == 3
        else "fiery deep-red chili oil and roasted spice glaze"
    )

    variant_visual = {
        "Signature": "classic chef signature single-plate presentation",
        "Regular": "tidy everyday standard portion",
        "Large": "generous hearty family-style abundant portion",
        "Combo": "complete combo meal platter with complementary side accompaniments and drink/raita/chutney",
        "Special": "elevated gourmet chef's special garnish and artisanal plating",
    }[variant]

    # Specific disambiguation so visually distinct dishes never blur together
    specific = ""
    bn_low = base_name.lower()
    if bn_low == "mysore masala dosa":
        specific = "crisp golden folded crepe visibly spread inside with fiery red garlic-chili chutney and spiced yellow potato filling, served with sambar and coconut chutney"
    elif bn_low == "masala dosa":
        specific = "crisp thin golden-brown South Indian crepe gently folded around spiced turmeric potato masala (NO red Mysore smear), served with white coconut chutney and lentil sambar"
    elif "idli" in bn_low:
        specific = "fluffy steamed white round rice cakes stacked neatly beside steaming amber sambar"
    elif "medu vada" in bn_low:
        specific = "crispy dark-golden donut-shaped fried lentil fritters with crunchy exterior"
    elif "vada pav" in bn_low:
        specific = "Mumbai street-style buttered soft ladi pav bun stuffed with crisp golden potato batata vada and fried green chili"
    elif "hyderabadi chicken biryani" in bn_low:
        specific = "long saffron-streaked basmati rice layered with spiced bone-in chicken, caramelized fried onions, and fresh mint"
    elif "paneer biryani" in bn_low:
        specific = "fragrant layered basmati rice with visibly seared golden cubes of paneer cheese, saffron strands, and browned onions"
    elif "egg biryani" in bn_low:
        specific = "aromatic spiced basmati rice topped with halved golden roasted boiled eggs"
    elif "mutton biryani" in bn_low:
        specific = "rich dark spiced basmati rice with tender slow-cooked mutton chunks and saffron"
    elif "veg dum biryani" in bn_low:
        specific = "vibrant layered vegetable basmati biryani with carrots, peas, beans, cauliflower, and fried shallots"
    elif "prawn" in bn_low:
        specific = "succulent curled pink-orange prawns glistening in thick coastal masala curry"
    elif "crab" in bn_low:
        specific = "cracked coastal crab claws coated in rich spicy red-brown South Indian masala"
    elif "fish fry" in bn_low:
        specific = "pan-seared spice-crusted crispy Indian fish fillets with charred curry leaves and lemon"
    elif "veg thali" in bn_low:
        specific = "strictly vegetarian coastal Indian thali with small katoris of vegetable curries, dal, rice, appam/roti, pickle, and papad — NO meat or fish"

    vessel = VESSELS[idx % len(VESSELS)]
    angle = ANGLES[(idx // 3) % len(ANGLES)]
    light = LIGHTING[(idx // 7) % len(LIGHTING)]
    backdrop = BACKDROPS[(idx // 11) % len(BACKDROPS)]
    garnish = GARNISH_NOTES[(idx // 13) % len(GARNISH_NOTES)]

    parts = [
        f"Ultra-realistic commercial food photography of {base_name} ({variant} portion), {diet_desc}.",
        f"{specific}." if specific else "",
        f"Cuisine style: {rest.get('cuisine', 'Indian')} from {rest.get('city', 'India')}.",
        f"Appearance: {spice_visual}, {variant_visual}.",
        f"Plating: served on a {vessel}, resting on a {backdrop}, {garnish}.",
        f"Camera: {angle}, {light}, shallow depth of field, razor-sharp appetizing food texture.",
        "STRICT: Photorealistic photograph only. NO text, NO labels, NO menus, NO watermarks, NO logos, NO hands, NO people, NO borders.",
    ]
    return " ".join(p for p in parts if p)


def _compute_sha256_and_phash(img_bytes: bytes, img: Image.Image) -> Tuple[str, str]:
    sha = hashlib.sha256(img_bytes).hexdigest()
    ph = str(imagehash.phash(img))
    return sha, ph


def _save_manifest(records: Dict[str, Dict[str, Any]]) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = MANIFEST_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(records, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(MANIFEST_PATH)


def _load_existing_manifest() -> Dict[str, Dict[str, Any]]:
    if MANIFEST_PATH.exists():
        try:
            return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _generate_one(
    client: genai.Client,
    model_name: str,
    dish: Dict[str, Any],
    rest: Dict[str, Any],
    size: int,
    max_retries: int,
) -> Tuple[str, Optional[Dict[str, Any]], Optional[str]]:
    did = dish["id"]
    out_file = OUTPUT_DIR / f"{did}.webp"
    prompt = _build_dish_prompt(dish, rest)

    last_err = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                ),
            )
            raw_img_bytes = None
            for cand in getattr(resp, "candidates", None) or []:
                content = getattr(cand, "content", None)
                for part in getattr(content, "parts", None) or []:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None):
                        raw_img_bytes = inline.data
                        break
                if raw_img_bytes:
                    break

            if not raw_img_bytes:
                raise RuntimeError("No image bytes returned in API response.")

            img = Image.open(io.BytesIO(raw_img_bytes)).convert("RGB")
            img = img.resize((size, size), Image.Resampling.LANCZOS)

            buf = io.BytesIO()
            img.save(buf, format="WEBP", quality=82, method=4)
            webp_bytes = buf.getvalue()

            out_file.write_bytes(webp_bytes)
            sha, ph = _compute_sha256_and_phash(webp_bytes, img)

            meta = {
                "dish_id": did,
                "dish_name": dish["name"],
                "image_url": f"/assets/dishes/{did}.webp",
                "file_path": f"frontend/public/assets/dishes/{did}.webp",
                "sha256": sha,
                "phash": ph,
                "width": img.width,
                "height": img.height,
                "file_size_bytes": len(webp_bytes),
                "source": "gemini-image-gen",
                "model": model_name,
                "prompt": prompt,
            }
            return did, meta, None

        except Exception as exc:
            last_err = str(exc)
            # Exponential backoff on 429/rate-limits/transient 5xx
            if any(k in last_err.lower() for k in ("429", "quota", "resource_exhausted", "rate", "503", "500")):
                sleep_s = min(30, 2 ** attempt)
                time.sleep(sleep_s)
            else:
                time.sleep(1.0)

    return did, None, last_err


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate unique WebP images for Twiggy Genie dishes.")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--limit", type=int, default=3000, help="Max dishes to process in this run.")
    parser.add_argument("--dish-ids", default="", help="Comma-separated specific dish IDs (e.g. D0001,D0002).")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--regenerate", action="store_true", help="Overwrite existing WebP files.")
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ERROR: GEMINI_API_KEY is not set in .env")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    init_db()

    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    rests = {r["id"]: r for r in json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))}

    if args.dish_ids.strip():
        wanted = {x.strip().upper() for x in args.dish_ids.split(",") if x.strip()}
        target = [d for d in dishes if d["id"] in wanted]
    else:
        target = dishes[: args.limit]

    manifest = _load_existing_manifest()
    todo: List[Dict[str, Any]] = []
    skipped = 0
    for d in target:
        did = d["id"]
        fp = OUTPUT_DIR / f"{did}.webp"
        if not args.regenerate and fp.exists() and fp.stat().st_size > 1000 and did in manifest:
            skipped += 1
            continue
        todo.append(d)

    print(
        f"Batch plan: model={args.model} | target={len(target)} | skipped(existing)={skipped} | to_generate={len(todo)} | workers={args.workers}",
        flush=True,
    )
    if not todo:
        print("Nothing to generate — all target dish images already exist.")
        return

    client = genai.Client(api_key=api_key)
    lock = threading.Lock()
    succeeded = 0
    failed = 0
    failures: List[Dict[str, str]] = []
    t0 = time.perf_counter()

    with SessionLocal() as db:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = [
                pool.submit(_generate_one, client, args.model, d, rests[d["restaurant_id"]], args.size, args.retries)
                for d in todo
            ]
            for i, fut in enumerate(as_completed(futs), 1):
                did, meta, err = fut.result()
                if meta is not None:
                    with lock:
                        manifest[did] = meta
                        existing_row = db.get(DishImage, did)
                        if existing_row is None:
                            db.add(
                                DishImage(
                                    dish_id=meta["dish_id"],
                                    image_url=meta["image_url"],
                                    file_path=meta["file_path"],
                                    sha256=meta["sha256"],
                                    phash=meta["phash"],
                                    width=meta["width"],
                                    height=meta["height"],
                                    file_size_bytes=meta["file_size_bytes"],
                                    source=meta["source"],
                                    model=meta["model"],
                                    prompt=meta["prompt"],
                                )
                            )
                        else:
                            for k in ("image_url", "file_path", "sha256", "phash", "width", "height", "file_size_bytes", "source", "model", "prompt"):
                                setattr(existing_row, k, meta[k])
                        succeeded += 1
                        if succeeded % 10 == 0 or i == len(todo):
                            db.commit()
                            _save_manifest(manifest)
                else:
                    failed += 1
                    failures.append({"dish_id": did, "error": err or "unknown"})
                    print(f"  [FAIL] {did}: {(err or '')[:180]}", flush=True)

                if i % 10 == 0 or i == len(todo):
                    elapsed = time.perf_counter() - t0
                    rate = i / max(elapsed, 0.1)
                    eta_s = (len(todo) - i) / max(rate, 0.01)
                    print(
                        f"  Progress: {i}/{len(todo)} | ok={succeeded} fail={failed} | {rate:.2f} img/s | ETA {eta_s:.0f}s",
                        flush=True,
                    )

        db.commit()
    _save_manifest(manifest)

    if failures:
        fail_path = ROOT / "data" / "image_generation_failures.json"
        fail_path.write_text(json.dumps(failures, indent=2), encoding="utf-8")
        print(f"Saved {len(failures)} failure(s) to {fail_path}")

    print(
        f"DONE: generated={succeeded}, failed={failed}, skipped={skipped}, total_manifest={len(manifest)} in {time.perf_counter()-t0:.1f}s",
        flush=True,
    )


if __name__ == "__main__":
    main()

