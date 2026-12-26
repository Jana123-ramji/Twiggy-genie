"""Resumable batch generator creating unique restaurant storefront/interior WebP images (R001-R120).

Strictly separated from dish images:
  - Saves 16:9 WebP visuals (640x360) under frontend/public/assets/restaurants/<restaurant_id>.webp
  - Populates restaurant_images DB table & data/restaurant_image_manifest.json
  - Explicitly instructs the model to depict architecture, interiors, dining ambience & warmth —
    NEVER plated food or dish close-ups.
"""
from __future__ import annotations

import argparse
import base64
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

import httpx
import imagehash
from google import genai
from google.genai import types
from PIL import Image

from backend.app.database import SessionLocal, init_db
from backend.app.models import RestaurantImage

DATASET_DIR = ROOT / "twiggy_genie_v1"
OUTPUT_DIR = ROOT / "frontend" / "public" / "assets" / "restaurants"
MANIFEST_PATH = ROOT / "data" / "restaurant_image_manifest.json"

SCENE_TYPES = [
    "cozy modern restaurant dining room interior with warm pendant lights and wooden tables",
    "inviting evening street-facing restaurant storefront facade with glowing glass windows and indoor plants",
    "contemporary Indian boutique dining hall with brass accents, arched mirrors, and linen booths",
    "open courtyard garden restaurant patio with string lights, terracotta planters, and timber seating",
    "architectural cafe-restaurant interior with terrazzo floor, curved arches, and soft daylight",
    "intimate upscale evening lounge dining room with textured plaster walls and candlelit tables",
]
TIME_MOODS = [
    "golden hour evening warmth",
    "soft morning natural daylight",
    "vibrant twilight blue-hour exterior glow",
    "warm ambient candlelit dinner atmosphere",
]
PALETTES = [
    "warm teakwood, brushed brass, and terracotta tones",
    "deep charcoal, warm walnut, and amber lighting",
    "sage green, natural cane, and cream stone palette",
    "rich indigo accents, warm copper fixtures, and soft oak",
    "earthy sandstone, olive foliage, and soft linen tones",
]


def _build_restaurant_prompt(rest: Dict[str, Any]) -> str:
    idx = int(re.sub(r"\D", "", rest["id"]) or "1")
    band = int(rest.get("price_band", 2))
    tier_desc = (
        "casual lively neighborhood eatery"
        if band == 1
        else "stylish contemporary mid-scale bistro and dining room"
        if band == 2
        else "refined upscale modern Indian fine-dining interior"
    )
    scene = SCENE_TYPES[idx % len(SCENE_TYPES)]
    mood = TIME_MOODS[(idx // 3) % len(TIME_MOODS)]
    palette = PALETTES[(idx // 5) % len(PALETTES)]
    cuisine = rest.get("cuisine", "Indian")
    city = rest.get("city", "India")

    return (
        f"Editorial architectural photography of a {tier_desc} inspired by {cuisine} hospitality in {city}, India. "
        f"Scene: {scene}. Lighting and mood: {mood}. Color palette: {palette}. "
        "Wide 16:9 composition, crisp realistic architectural detail, welcoming empty dining tables and chairs. "
        "STRICT: Represent restaurant environment, storefront, or interior ambience ONLY. "
        "NO close-up plated food, NO dishes on tables, NO text signage, NO restaurant names, NO logos, NO watermarks, NO people."
    )


def _save_manifest(records: Dict[str, Dict[str, Any]]) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = MANIFEST_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(records, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(MANIFEST_PATH)


def _generate_one(
    client: Optional[genai.Client],
    provider: str,
    model_name: str,
    rest: Dict[str, Any],
    width: int,
    height: int,
    max_retries: int,
) -> Tuple[str, Optional[Dict[str, Any]], Optional[str]]:
    rid = rest["id"]
    out_file = OUTPUT_DIR / f"{rid}.webp"
    prompt = _build_restaurant_prompt(rest)
    or_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    or_base = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")

    last_err = None
    for attempt in range(1, max_retries + 1):
        try:
            raw_bytes = None
            if provider == "openrouter":
                r = httpx.post(
                    f"{or_base}/chat/completions",
                    headers={"Authorization": f"Bearer {or_key}", "Content-Type": "application/json"},
                    json={
                        "model": model_name,
                        "messages": [{"role": "user", "content": prompt}],
                        "modalities": ["image", "text"],
                    },
                    timeout=90.0,
                )
                if r.status_code != 200:
                    raise RuntimeError(f"OpenRouter HTTP {r.status_code}: {r.text[:250]}")
                imgs = r.json()["choices"][0]["message"].get("images") or []
                if not imgs:
                    raise RuntimeError("No image returned in OpenRouter response.")
                url_str = imgs[0].get("image_url", {}).get("url", "")
                if url_str.startswith("data:") and ";base64," in url_str:
                    raw_bytes = base64.b64decode(url_str.split(";base64,", 1)[1])
                elif url_str.startswith("http"):
                    raw_bytes = httpx.get(url_str, timeout=30.0).content
            else:
                assert client is not None
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
                )
                for cand in getattr(resp, "candidates", None) or []:
                    for part in getattr(getattr(cand, "content", None), "parts", None) or []:
                        inline = getattr(part, "inline_data", None)
                        if inline and getattr(inline, "data", None):
                            raw_bytes = inline.data
                            break
                    if raw_bytes:
                        break

            if not raw_bytes:
                raise RuntimeError("No image bytes returned.")

            img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
            img = img.resize((width, height), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, format="WEBP", quality=82, method=4)
            webp_bytes = buf.getvalue()
            out_file.write_bytes(webp_bytes)

            meta = {
                "restaurant_id": rid,
                "restaurant_name": rest["name"],
                "image_url": f"/assets/restaurants/{rid}.webp",
                "file_path": f"frontend/public/assets/restaurants/{rid}.webp",
                "sha256": hashlib.sha256(webp_bytes).hexdigest(),
                "phash": str(imagehash.phash(img)),
                "width": img.width,
                "height": img.height,
                "file_size_bytes": len(webp_bytes),
                "asset_type": "interior_or_storefront",
                "source": f"{provider}-image-gen",
                "model": model_name,
                "prompt": prompt,
            }
            return rid, meta, None
        except Exception as exc:
            last_err = str(exc)
            if "402" in last_err or "insufficient" in last_err.lower():
                break
            time.sleep(min(30, 2 ** attempt) if "429" in last_err else 1.0)
    return rid, None, last_err


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate unique storefront/interior WebP images for all 120 restaurants.")
    parser.add_argument("--provider", choices=["gemini", "openrouter"], default="openrouter")
    parser.add_argument("--model", default="")
    parser.add_argument("--limit", type=int, default=120)
    parser.add_argument("--ids", default="", help="Comma-separated restaurant IDs (e.g. R001,R002).")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--regenerate", action="store_true")
    args = parser.parse_args()

    if args.provider == "openrouter":
        model_name = args.model or os.getenv("OPENROUTER_IMAGE_MODEL", "google/gemini-3.1-flash-lite-image")
        if not os.getenv("OPENROUTER_API_KEY", "").strip():
            raise SystemExit("ERROR: OPENROUTER_API_KEY is not set in .env")
        client = None
    else:
        model_name = args.model or os.getenv("IMAGE_GEN_MODEL", "models/gemini-3.1-flash-lite-image")
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise SystemExit("ERROR: GEMINI_API_KEY is not set in .env")
        client = genai.Client(api_key=api_key)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    rests = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    if args.ids.strip():
        wanted = {x.strip().upper() for x in args.ids.split(",") if x.strip()}
        target = [r for r in rests if r["id"] in wanted]
    else:
        target = rests[: args.limit]

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {}
    todo = [
        r for r in target
        if args.regenerate or not ((OUTPUT_DIR / f"{r['id']}.webp").exists() and r["id"] in manifest)
    ]
    print(f"Restaurants batch: provider={args.provider} model={model_name} | target={len(target)} | todo={len(todo)}", flush=True)
    if not todo:
        return

    lock = threading.Lock()
    ok = fail = 0
    with SessionLocal() as db:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = [pool.submit(_generate_one, client, args.provider, model_name, r, args.width, args.height, args.retries) for r in todo]
            for i, fut in enumerate(as_completed(futs), 1):
                rid, meta, err = fut.result()
                if meta:
                    with lock:
                        manifest[rid] = meta
                        row = db.get(RestaurantImage, rid)
                        if row is None:
                            db.add(RestaurantImage(**{k: meta[k] for k in ("restaurant_id","image_url","file_path","sha256","phash","width","height","file_size_bytes","asset_type","source","model","prompt")}))
                        else:
                            for k in ("image_url","file_path","sha256","phash","width","height","file_size_bytes","asset_type","source","model","prompt"):
                                setattr(row, k, meta[k])
                        ok += 1
                        if ok % 10 == 0 or i == len(todo):
                            db.commit()
                            _save_manifest(manifest)
                else:
                    fail += 1
                    print(f"  [FAIL] {rid}: {(err or '')[:180]}", flush=True)
        db.commit()
    _save_manifest(manifest)
    print(f"DONE: ok={ok}, fail={fail}, total_manifest={len(manifest)}", flush=True)


if __name__ == "__main__":
    main()
