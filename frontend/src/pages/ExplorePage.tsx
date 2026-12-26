import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  ChevronLeft,
  ChevronRight,
  Clock,
  Lock,
  Plus,
  Search,
  ShieldCheck,
  Star,
  Store,
  UtensilsCrossed,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import type {
  CatalogDish,
  CatalogStats,
  Dish,
  MenuResponse,
  Restaurant,
  UserProfile,
} from '../types';
import { DishImage } from '../components/DishImage';
import { RestaurantImage } from '../components/RestaurantImage';
import { AllergenTags, DietBadge, SpiceMeter } from '../components/Badges';

const CITIES = ['All', 'Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const CUISINES = [
  'All',
  'South Indian',
  'North Indian',
  'Biryani',
  'Chinese',
  'Street Food',
  'Healthy',
  'Seafood',
  'Desserts',
];
const VEG_FILTERS = [
  { value: 'all', label: 'All Diets' },
  { value: 'veg', label: 'Veg' },
  { value: 'egg', label: 'Egg' },
  { value: 'nonveg', label: 'Non-Veg' },
];

export function ExplorePage({
  user,
  onAddToCart,
}: {
  user: UserProfile;
  onAddToCart: (dishId: string) => void;
}) {
  const [tab, setTab] = useState<'restaurants' | 'dishes'>('restaurants');
  const [stats, setStats] = useState<CatalogStats | null>(null);

  const [city, setCity] = useState('All');
  const [cuisine, setCuisine] = useState('All');
  const [query, setQuery] = useState('');
  const [maxPrice, setMaxPrice] = useState('');
  const [openOnly, setOpenOnly] = useState(false);

  // Restaurants tab state
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [restTotal, setRestTotal] = useState(0);
  const [loadingRest, setLoadingRest] = useState(true);

  // All Dishes (3,000) tab state
  const [dishes, setDishes] = useState<CatalogDish[]>([]);
  const [dishTotal, setDishTotal] = useState(0);
  const [dishPage, setDishPage] = useState(1);
  const [dishTotalPages, setDishTotalPages] = useState(1);
  const [vegType, setVegType] = useState('all');
  const [jainOnly, setJainOnly] = useState(false);
  const [safeOnly, setSafeOnly] = useState(false);
  const [loadingDishes, setLoadingDishes] = useState(false);

  // Menu modal state (shows all 25 dishes per restaurant by default)
  const [selectedRestId, setSelectedRestId] = useState<string | null>(null);
  const [includeUnsafeInMenu, setIncludeUnsafeInMenu] = useState(true);
  const [selectedMenu, setSelectedMenu] = useState<MenuResponse | null>(null);
  const [menuLoading, setMenuLoading] = useState(false);

  useEffect(() => {
    api.getCatalogStats().then(setStats).catch(() => {});
  }, []);

  const loadRestaurants = async () => {
    setLoadingRest(true);
    try {
      const res = await api.searchRestaurants({
        city,
        cuisine: cuisine === 'All' ? undefined : cuisine,
        query: query.trim() || undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        open_only: openOnly,
        include_all: true,
        limit: 150,
      });
      setRestaurants(res.restaurants);
      setRestTotal(res.total);
    } catch {
      setRestaurants([]);
      setRestTotal(0);
    } finally {
      setLoadingRest(false);
    }
  };

  const loadDishes = async (pageOverride?: number) => {
    const targetPage = pageOverride ?? dishPage;
    setLoadingDishes(true);
    try {
      const res = await api.listDishes({
        city,
        cuisine: cuisine === 'All' ? undefined : cuisine,
        query: query.trim() || undefined,
        veg_type: vegType === 'all' ? undefined : vegType,
        jain_only: jainOnly,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        open_only: openOnly,
        safe_only: safeOnly,
        page: targetPage,
        page_size: 48,
      });
      setDishes(res.dishes);
      setDishTotal(res.total);
      setDishPage(res.page);
      setDishTotalPages(res.total_pages);
    } catch {
      setDishes([]);
      setDishTotal(0);
    } finally {
      setLoadingDishes(false);
    }
  };

  useEffect(() => {
    if (tab === 'restaurants') {
      loadRestaurants();
    } else {
      loadDishes(1);
    }
  }, [tab, city, cuisine, openOnly, vegType, jainOnly, safeOnly]);

  const applySearch = () => {
    if (tab === 'restaurants') loadRestaurants();
    else loadDishes(1);
  };

  const openMenu = async (restId: string, showAll = includeUnsafeInMenu) => {
    setSelectedRestId(restId);
    setMenuLoading(true);
    try {
      const data = await api.getMenu(restId, showAll);
      setSelectedMenu(data);
    } finally {
      setMenuLoading(false);
    }
  };

  const toggleMenuUnsafe = async (showAll: boolean) => {
    setIncludeUnsafeInMenu(showAll);
    if (selectedRestId) {
      await openMenu(selectedRestId, showAll);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Header + Dataset Stats + Tabs */}
      <div className="border-b border-white/8 bg-[#0B101D]/90 px-5 py-4 sm:px-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="font-display text-2xl font-bold text-white">Explore Catalog</h1>
              {stats && (
                <span className="rounded-full border border-[#FF6B35]/30 bg-[#FF6B35]/12 px-2.5 py-0.5 text-[11px] font-semibold text-[#FF9970]">
                  {stats.total_restaurants} Restaurants • {stats.total_dishes.toLocaleString()} Dishes
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Complete <code className="text-slate-300">twiggy_genie_v1</code> dataset across 6 cities. Unsafe items for your <span className="text-slate-200">{user.diet}</span> profile remain locked server-side.
            </p>
          </div>

          <div className="flex items-center rounded-xl border border-white/10 bg-[#121A2D] p-1">
            <button
              onClick={() => setTab('restaurants')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition cursor-pointer ${
                tab === 'restaurants'
                  ? 'bg-[#FF6B35] text-white'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <Store className="h-3.5 w-3.5" />
              Restaurants ({stats ? stats.total_restaurants : restTotal})
            </button>
            <button
              onClick={() => setTab('dishes')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition cursor-pointer ${
                tab === 'dishes'
                  ? 'bg-[#FF6B35] text-white'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              <UtensilsCrossed className="h-3.5 w-3.5" />
              All Dishes ({stats ? stats.total_dishes.toLocaleString() : '3,000'})
            </button>
          </div>
        </div>

        {/* Filters */}
        <div className="mt-3.5 flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[200px] max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && applySearch()}
              placeholder={tab === 'dishes' ? 'Search dish, ID (D0001), or restaurant…' : 'Search restaurant, ID (R001), or dish…'}
              className="w-full rounded-xl border border-white/12 bg-[#121A2D] py-2 pl-9 pr-3 text-xs text-white placeholder-slate-500 focus:border-[#FF6B35] focus:outline-none"
            />
          </div>
          <select
            value={city}
            onChange={(e) => setCity(e.target.value)}
            className="rounded-xl border border-white/12 bg-[#121A2D] px-3 py-2 text-xs text-white focus:border-[#FF6B35] focus:outline-none"
          >
            {CITIES.map((c) => (
              <option key={c} value={c}>
                {c === 'All' ? 'All 6 Cities' : c}
              </option>
            ))}
          </select>
          <input
            type="number"
            placeholder="Max ₹"
            value={maxPrice}
            onChange={(e) => setMaxPrice(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && applySearch()}
            className="w-20 rounded-xl border border-white/12 bg-[#121A2D] px-2.5 py-2 text-xs text-white placeholder-slate-500 focus:border-[#FF6B35] focus:outline-none"
          />
          <button
            onClick={applySearch}
            className="rounded-xl bg-[#FF6B35] px-3.5 py-2 text-xs font-semibold text-white hover:brightness-110 cursor-pointer"
          >
            Search
          </button>

          <label className="inline-flex items-center gap-1.5 rounded-xl border border-white/12 bg-[#121A2D] px-2.5 py-2 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={openOnly}
              onChange={(e) => setOpenOnly(e.target.checked)}
              className="accent-[#FF6B35]"
            />
            Open only
          </label>

          {tab === 'dishes' && (
            <>
              <select
                value={vegType}
                onChange={(e) => setVegType(e.target.value)}
                className="rounded-xl border border-white/12 bg-[#121A2D] px-2.5 py-2 text-xs text-white focus:border-[#FF6B35] focus:outline-none"
              >
                {VEG_FILTERS.map((v) => (
                  <option key={v.value} value={v.value}>
                    {v.label}
                  </option>
                ))}
              </select>
              <label className="inline-flex items-center gap-1.5 rounded-xl border border-white/12 bg-[#121A2D] px-2.5 py-2 text-xs text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={jainOnly}
                  onChange={(e) => setJainOnly(e.target.checked)}
                  className="accent-[#FF6B35]"
                />
                Jain
              </label>
              <label className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/25 bg-emerald-500/10 px-2.5 py-2 text-xs text-emerald-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={safeOnly}
                  onChange={(e) => setSafeOnly(e.target.checked)}
                  className="accent-emerald-500"
                />
                Safe for me only
              </label>
            </>
          )}
        </div>

        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {CUISINES.map((c) => (
              <button
                key={c}
                onClick={() => setCuisine(c)}
                className={`rounded-full px-3 py-1 text-[11px] font-medium transition cursor-pointer ${
                  cuisine === c
                    ? 'bg-[#FF6B35]/20 text-[#FF9970] border border-[#FF6B35]/40'
                    : 'bg-white/5 text-slate-400 border border-white/8 hover:text-white'
                }`}
              >
                {c}
              </button>
            ))}
          </div>
          <div className="text-[11px] text-slate-400">
            {tab === 'restaurants'
              ? `Showing ${restaurants.length} of ${restTotal} restaurants`
              : `Showing ${dishes.length} of ${dishTotal.toLocaleString()} dishes (Page ${dishPage}/${dishTotalPages})`}
          </div>
        </div>
      </div>

      {/* Main Content Grid */}
      <div className="flex-1 overflow-y-auto px-5 py-6 sm:px-8">
        {tab === 'restaurants' ? (
          loadingRest ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="h-60 animate-pulse rounded-2xl bg-[#121A2D]" />
              ))}
            </div>
          ) : restaurants.length === 0 ? (
            <div className="flex h-64 flex-col items-center justify-center text-center">
              <p className="font-display text-base font-semibold text-slate-200">No restaurants match these filters.</p>
              <p className="mt-1 text-xs text-slate-400">Try selecting All 6 Cities or clearing your search.</p>
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {restaurants.map((r) => (
                <motion.button
                  key={r.id}
                  type="button"
                  onClick={() => openMenu(r.id)}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="group overflow-hidden rounded-2xl border border-white/10 bg-[#101829] text-left transition hover:-translate-y-0.5 hover:border-[#FF6B35]/40 cursor-pointer"
                >
                  <div className="relative h-36 overflow-hidden">
                    <RestaurantImage
                      restaurantId={r.id}
                      restaurantName={r.name}
                      city={r.city}
                      className="h-full w-full transition duration-300 group-hover:scale-105"
                    />
                    <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#101829] via-transparent to-black/20" />
                    <span
                      className={`absolute right-3 top-3 rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                        r.is_open ? 'bg-emerald-500/85 text-white' : 'bg-rose-500/85 text-white'
                      }`}
                    >
                      {r.is_open ? 'Open' : 'Closed'}
                    </span>
                    <span className="absolute bottom-2.5 left-3 inline-flex items-center gap-1 rounded-lg bg-black/60 px-2 py-0.5 text-[11px] font-semibold text-white backdrop-blur-sm">
                      <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                      {r.rating}
                    </span>
                  </div>
                  <div className="p-4">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="truncate font-display text-sm font-bold text-white">{r.name}</h3>
                      <span className="shrink-0 font-mono text-[10px] text-slate-500">{r.id}</span>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-slate-400">
                      <span>{r.city}</span>
                      <span>•</span>
                      <span>{r.cuisine}</span>
                      <span>•</span>
                      <span>{'₹'.repeat(r.price_band)}</span>
                      {r.eta_minutes !== null && (
                        <>
                          <span>•</span>
                          <span className="inline-flex items-center gap-1 text-slate-300">
                            <Clock className="h-3 w-3 text-[#FF7F50]" />
                            {r.eta_minutes}m
                          </span>
                        </>
                      )}
                    </div>
                    <p className="mt-2 line-clamp-2 text-[11px] text-slate-400">{r.description}</p>
                    <div className="mt-3 flex items-center justify-between text-[11px]">
                      <span className="font-medium text-[#FF8C5A]">
                        {r.total_dish_count ?? 25} dishes in menu
                      </span>
                      <span className="text-slate-500">{r.open_hours}</span>
                    </div>
                  </div>
                </motion.button>
              ))}
            </div>
          )
        ) : loadingDishes ? (
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 12 }).map((_, i) => (
              <div key={i} className="h-28 animate-pulse rounded-2xl bg-[#121A2D]" />
            ))}
          </div>
        ) : dishes.length === 0 ? (
          <div className="flex h-64 flex-col items-center justify-center text-center">
            <p className="font-display text-base font-semibold text-slate-200">No dishes match these filters.</p>
          </div>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {dishes.map((d) => (
                <div
                  key={d.id}
                  className={`flex gap-3 rounded-2xl border p-3 transition ${
                    d.safe_for_user
                      ? 'border-white/10 bg-[#101829] hover:border-[#FF6B35]/35'
                      : 'border-amber-500/20 bg-[#101521]/80 opacity-85'
                  }`}
                >
                  <DishImage
                    dishId={d.id}
                    alt={d.name}
                    className="h-20 w-20 shrink-0 rounded-xl"
                  />
                  <div className="flex min-w-0 flex-1 flex-col justify-between">
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex min-w-0 items-center gap-1.5">
                          <DietBadge vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                          <span className="truncate text-xs font-bold text-white">{d.name}</span>
                        </div>
                        <span className="shrink-0 font-mono text-[10px] text-slate-500">{d.id}</span>
                      </div>
                      <div className="mt-0.5 truncate text-[11px] text-slate-400">
                        {d.restaurant_name} • {d.restaurant_city}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                        <SpiceMeter level={d.spice_level} />
                        <span>•</span>
                        <span>{d.prep_minutes}m</span>
                        {!d.restaurant_is_open && (
                          <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-rose-300">
                            Closed
                          </span>
                        )}
                      </div>
                      <div className="mt-1">
                        <AllergenTags allergens={d.allergens} />
                      </div>
                    </div>

                    <div className="mt-2 flex items-center justify-between gap-2">
                      <span className="font-display text-sm font-bold text-white">₹{d.price}</span>
                      {d.safe_for_user ? (
                        <button
                          disabled={!d.restaurant_is_open}
                          onClick={() => onAddToCart(d.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#FF6B35] px-2.5 py-1 text-[11px] font-semibold text-white transition hover:brightness-110 disabled:opacity-35 cursor-pointer"
                        >
                          <Plus className="h-3 w-3" /> Add
                        </button>
                      ) : (
                        <span
                          className="inline-flex items-center gap-1 rounded-lg border border-amber-500/30 bg-amber-500/10 px-2 py-1 text-[10px] font-semibold text-amber-300"
                          title={d.safety_notes.join(' ')}
                        >
                          <Lock className="h-3 w-3" /> Restricted
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {/* Pagination Controls */}
            <div className="mt-6 flex items-center justify-center gap-3 pb-4">
              <button
                disabled={dishPage <= 1}
                onClick={() => loadDishes(dishPage - 1)}
                className="inline-flex items-center gap-1 rounded-xl border border-white/12 bg-[#121A2D] px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-white/10 disabled:opacity-35 cursor-pointer"
              >
                <ChevronLeft className="h-4 w-4" /> Prev
              </button>
              <span className="text-xs text-slate-400">
                Page <strong className="text-white">{dishPage}</strong> of{' '}
                <strong className="text-white">{dishTotalPages}</strong> ({dishTotal.toLocaleString()} dishes)
              </span>
              <button
                disabled={dishPage >= dishTotalPages}
                onClick={() => loadDishes(dishPage + 1)}
                className="inline-flex items-center gap-1 rounded-xl border border-white/12 bg-[#121A2D] px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-white/10 disabled:opacity-35 cursor-pointer"
              >
                Next <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </>
        )}
      </div>

      {/* Menu Modal showing ALL 25 dishes per restaurant */}
      <AnimatePresence>
        {(selectedMenu || menuLoading) && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
            onClick={() => {
              setSelectedMenu(null);
              setSelectedRestId(null);
            }}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96 }}
              className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-3xl border border-white/12 bg-[#0F1625] shadow-2xl"
              onClick={(e) => e.stopPropagation()}
            >
              {menuLoading || !selectedMenu ? (
                <div className="p-12 text-center text-sm text-slate-400">Loading complete menu…</div>
              ) : (
                <>
                  <div className="relative h-36 w-full shrink-0 overflow-hidden border-b border-white/10">
                    <RestaurantImage
                      restaurantId={selectedMenu.restaurant.id}
                      restaurantName={selectedMenu.restaurant.name}
                      city={selectedMenu.restaurant.city}
                      className="h-full w-full"
                    />
                    <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#0F1625] via-[#0F1625]/35 to-transparent" />
                    <button
                      onClick={() => {
                        setSelectedMenu(null);
                        setSelectedRestId(null);
                      }}
                      className="absolute right-4 top-4 rounded-xl bg-black/50 p-1.5 text-slate-200 backdrop-blur-sm hover:bg-black/75 hover:text-white cursor-pointer"
                    >
                      <X className="h-5 w-5" />
                    </button>
                  </div>
                  <div className="border-b border-white/10 px-5 py-4">
                    <div>
                      <div className="flex items-center gap-2">
                        <h2 className="font-display text-xl font-bold text-white">
                          {selectedMenu.restaurant.name}
                        </h2>
                        <span className="font-mono text-xs text-slate-500">
                          {selectedMenu.restaurant.id}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        {selectedMenu.restaurant.cuisine} • {selectedMenu.restaurant.city} •{' '}
                        <strong className="text-slate-200">{selectedMenu.total_dishes}</strong> dishes shown
                        {selectedMenu.filtered_out_count > 0
                          ? ` (${selectedMenu.filtered_out_count} restricted hidden)`
                          : ''}
                      </p>
                      <div className="mt-2.5 flex flex-wrap items-center gap-2">
                        <label className="inline-flex items-center gap-1.5 rounded-lg border border-white/12 bg-white/5 px-2.5 py-1 text-[11px] text-slate-200 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={includeUnsafeInMenu}
                            onChange={(e) => toggleMenuUnsafe(e.target.checked)}
                            className="accent-[#FF6B35]"
                          />
                          Show all {selectedMenu.restaurant.total_dish_count ?? 25} dishes (incl. restricted)
                        </label>
                        {!selectedMenu.restaurant.is_open && (
                          <span className="rounded-lg border border-rose-500/25 bg-rose-500/15 px-2.5 py-1 text-[11px] font-medium text-rose-300">
                            Currently Closed — ordering disabled
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex-1 overflow-y-auto p-5 space-y-2.5">
                    {selectedMenu.dishes.length === 0 ? (
                      <div className="py-10 text-center text-sm text-slate-400">
                        No safe dishes match your dietary & allergen restrictions. Toggle “Show all dishes” above to view the full menu.
                      </div>
                    ) : (
                      selectedMenu.dishes.map((d: Dish) => (
                        <div
                          key={d.id}
                          className={`flex items-center gap-3 rounded-2xl border p-3 ${
                            d.safe_for_user
                              ? 'border-white/8 bg-[#141D31]'
                              : 'border-amber-500/20 bg-[#141826] opacity-80'
                          }`}
                        >
                          <DishImage
                            dishId={d.id}
                            alt={d.name}
                            className="h-16 w-16 shrink-0 rounded-xl"
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-1.5">
                              <DietBadge vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                              <span className="truncate text-sm font-semibold text-white">{d.name}</span>
                              <span className="font-mono text-[10px] text-slate-500">{d.id}</span>
                            </div>
                            <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                              <SpiceMeter level={d.spice_level} />
                              <span>•</span>
                              <span>{d.prep_minutes}m prep</span>
                              <span>•</span>
                              {d.safe_for_user ? (
                                <span className="inline-flex items-center gap-0.5 text-emerald-300">
                                  <ShieldCheck className="h-3 w-3" /> Safe
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-0.5 text-amber-300">
                                  <Lock className="h-3 w-3" /> Blocked by profile
                                </span>
                              )}
                            </div>
                            <div className="mt-1">
                              <AllergenTags allergens={d.allergens} />
                            </div>
                            {!d.safe_for_user && d.safety_notes.length > 0 && (
                              <div className="mt-1 text-[10px] text-amber-300/90">
                                {d.safety_notes[0]}
                              </div>
                            )}
                          </div>
                          <div className="flex shrink-0 flex-col items-end gap-2">
                            <span className="font-display text-sm font-bold text-white">₹{d.price}</span>
                            {d.safe_for_user ? (
                              <button
                                disabled={!selectedMenu.restaurant.is_open}
                                onClick={() => onAddToCart(d.id)}
                                className="inline-flex items-center gap-1 rounded-xl bg-[#FF6B35] px-3 py-1.5 text-xs font-semibold text-white transition hover:brightness-110 disabled:opacity-35 cursor-pointer"
                              >
                                <Plus className="h-3.5 w-3.5" /> Add
                              </button>
                            ) : (
                              <span className="rounded-xl border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[10px] font-semibold text-amber-300">
                                Restricted
                              </span>
                            )}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
