import React, { useEffect, useState } from 'react';
import { ImageOff } from 'lucide-react';
import { apiUrl } from '../services/api';

// In-memory cache of the persistent backend dish_id -> unique WebP URL manifest
let manifestCache: Record<string, string> | null = null;
let manifestPromise: Promise<Record<string, string>> | null = null;

export function loadDishImageManifest(forceRefresh = false): Promise<Record<string, string>> {
  if (manifestCache && !forceRefresh) return Promise.resolve(manifestCache);
  if (manifestPromise && !forceRefresh) return manifestPromise;

  manifestPromise = fetch(apiUrl('/api/dish-images/manifest'))
    .then((r) => (r.ok ? r.json() : { images: {} }))
    .then((data) => {
      const raw = (data?.images as Record<string, string>) || {};
      const filtered: Record<string, string> = {};
      for (const [did, url] of Object.entries(raw)) {
        if (typeof url === 'string' && !url.includes('/restaurants/')) {
          filtered[did] = url;
        }
      }
      manifestCache = filtered;
      return manifestCache;
    })
    .catch(() => {
      manifestCache = {};
      return manifestCache;
    })
    .finally(() => {
      manifestPromise = null;
    });
  return manifestPromise;
}

export function clearDishImageManifestCache(): void {
  manifestCache = null;
}

export function DishImage({
  dishId,
  alt,
  className = 'h-16 w-16 rounded-xl object-cover',
}: {
  dishId: string;
  alt: string;
  className?: string;
}) {
  const [src, setSrc] = useState<string | null>(() =>
    manifestCache && manifestCache[dishId] ? manifestCache[dishId] : null
  );
  const [manifestLoaded, setManifestLoaded] = useState<boolean>(manifestCache !== null);
  const [loaded, setLoaded] = useState(false);
  const [errored, setErrored] = useState(false);

  useEffect(() => {
    let active = true;
    setLoaded(false);
    setErrored(false);

    if (manifestCache && manifestCache[dishId]) {
      setSrc(manifestCache[dishId]);
      setManifestLoaded(true);
      return;
    }

    loadDishImageManifest().then((map) => {
      if (!active) return;
      setSrc(map[dishId] || null);
      setManifestLoaded(true);
    });
    return () => {
      active = false;
    };
  }, [dishId]);

  // Never silently display one generic shared food photo for multiple different dishes
  if (!manifestLoaded) {
    return (
      <div
        className={`${className} animate-pulse bg-slate-800/80 border border-white/6`}
        aria-label={`Loading image for ${alt}`}
      />
    );
  }

  if (!src || errored) {
    return (
      <div
        className={`${className} flex flex-col items-center justify-center bg-[#0D1424] border border-white/10 text-slate-500 select-none`}
        title={`Unique image for ${dishId} (${alt}) not generated yet`}
      >
        <ImageOff className="h-4 w-4 text-slate-500/80" />
        <span className="mt-0.5 font-mono text-[9px] font-medium text-slate-500">{dishId}</span>
      </div>
    );
  }

  return (
    <div className={`relative overflow-hidden ${className} bg-slate-800/60`}>
      {!loaded && (
        <div className="absolute inset-0 animate-pulse bg-slate-800" />
      )}
      <img
        src={src}
        alt={alt}
        loading="lazy"
        decoding="async"
        onLoad={() => setLoaded(true)}
        onError={() => setErrored(true)}
        className={`h-full w-full object-cover transition-opacity duration-300 ${
          loaded ? 'opacity-100' : 'opacity-0'
        }`}
      />
    </div>
  );
}
