import React, { useEffect, useState } from 'react';
import { Store } from 'lucide-react';
import { apiUrl } from '../services/api';

// Strictly isolated restaurant manifest cache — never reads dish images
let restaurantManifestCache: Record<string, string> | null = null;
let restaurantManifestPromise: Promise<Record<string, string>> | null = null;

export function loadRestaurantImageManifest(forceRefresh = false): Promise<Record<string, string>> {
  if (restaurantManifestCache && !forceRefresh) return Promise.resolve(restaurantManifestCache);
  if (restaurantManifestPromise && !forceRefresh) return restaurantManifestPromise;

  restaurantManifestPromise = fetch(apiUrl('/api/restaurant-images/manifest'))
    .then((r) => (r.ok ? r.json() : { images: {} }))
    .then((data) => {
      const raw = (data?.images as Record<string, string>) || {};
      // Extra client-side isolation guard: refuse any dish asset path
      const filtered: Record<string, string> = {};
      for (const [rid, url] of Object.entries(raw)) {
        if (typeof url === 'string' && !url.includes('/dishes/')) {
          filtered[rid] = url;
        }
      }
      restaurantManifestCache = filtered;
      return restaurantManifestCache;
    })
    .catch(() => {
      restaurantManifestCache = {};
      return restaurantManifestCache;
    })
    .finally(() => {
      restaurantManifestPromise = null;
    });
  return restaurantManifestPromise;
}

export function clearRestaurantImageManifestCache(): void {
  restaurantManifestCache = null;
}

export function RestaurantImage({
  restaurantId,
  restaurantName,
  city,
  className = 'h-36 w-full',
}: {
  restaurantId: string;
  restaurantName: string;
  city?: string;
  className?: string;
}) {
  const [src, setSrc] = useState<string | null>(() =>
    restaurantManifestCache && restaurantManifestCache[restaurantId]
      ? restaurantManifestCache[restaurantId]
      : null
  );
  const [manifestLoaded, setManifestLoaded] = useState<boolean>(restaurantManifestCache !== null);
  const [loaded, setLoaded] = useState(false);
  const [errored, setErrored] = useState(false);

  useEffect(() => {
    let active = true;
    setLoaded(false);
    setErrored(false);

    if (restaurantManifestCache && restaurantManifestCache[restaurantId]) {
      setSrc(restaurantManifestCache[restaurantId]);
      setManifestLoaded(true);
      return;
    }

    loadRestaurantImageManifest().then((map) => {
      if (!active) return;
      setSrc(map[restaurantId] || null);
      setManifestLoaded(true);
    });
    return () => {
      active = false;
    };
  }, [restaurantId]);

  if (!manifestLoaded) {
    return <div className={`${className} animate-pulse bg-slate-800/80`} aria-label={`Loading ${restaurantName}`} />;
  }

  // Never substitute a dish/food photo for a missing restaurant storefront/interior image
  if (!src || errored) {
    return (
      <div
        className={`${className} relative flex flex-col items-center justify-center bg-gradient-to-br from-[#121C32] via-[#0F172A] to-[#0B101D] border-b border-white/8 text-slate-400 select-none overflow-hidden`}
        title={`Restaurant visual for ${restaurantId} (${restaurantName}) not generated yet`}
      >
        <div className="pointer-events-none absolute -right-6 -top-6 h-24 w-24 rounded-full bg-[#FF6B35]/8 blur-2xl" />
        <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/10 bg-white/5 text-[#FF8C5A]">
          <Store className="h-5 w-5" />
        </div>
        <span className="mt-2 font-mono text-[10px] font-semibold tracking-wider text-slate-300">
          {restaurantId}
        </span>
        {city && <span className="mt-0.5 text-[10px] text-slate-500">{city} • Storefront pending</span>}
      </div>
    );
  }

  return (
    <div className={`relative overflow-hidden ${className} bg-slate-900`}>
      {!loaded && <div className="absolute inset-0 animate-pulse bg-slate-800" />}
      <img
        src={src}
        alt={`${restaurantName} restaurant interior`}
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
