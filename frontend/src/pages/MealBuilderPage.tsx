import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  AlertCircle,
  Clock,
  Minus,
  Plus,
  RefreshCw,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Trash2,
  Wand2,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import type { Cart, MealBuilderItem, MealBundle, UserProfile } from '../types';
import { AllergenTags, DietBadge, SpiceMeter } from '../components/Badges';
import { DishImage } from '../components/DishImage';
import { RestaurantImage } from '../components/RestaurantImage';

const CUISINES = ['All', 'South Indian', 'North Indian', 'Biryani', 'Chinese', 'Street Food', 'Healthy', 'Seafood', 'Desserts'];
const MEAL_TYPES = ['Breakfast', 'Lunch', 'Dinner', 'Snacks'];
const MODES = [
  { key: 'best_budget', label: 'Best in Budget' },
  { key: 'fastest', label: 'Fastest Delivery' },
  { key: 'highest_rated', label: 'Highest Rated' },
  { key: 'lowest_cost', label: 'Lowest Cost' },
];

export function MealBuilderPage({
  user,
  onCartUpdated,
  onToast,
}: {
  user: UserProfile;
  onCartUpdated: (cart: Cart) => void;
  onToast: (type: 'ok' | 'err', text: string) => void;
}) {
  const [budget, setBudget] = useState(user.default_budget || 450);
  const [mealType, setMealType] = useState('Dinner');
  const [cuisine, setCuisine] = useState('All');
  const [people, setPeople] = useState(1);
  const [minSpice, setMinSpice] = useState<string>('');
  const [includeDessert, setIncludeDessert] = useState(false);
  const [optimization, setOptimization] = useState('best_budget');
  const [jainOnly, setJainOnly] = useState(user.diet === 'jain');

  const [bundle, setBundle] = useState<MealBundle | null>(null);
  const [loading, setLoading] = useState(false);
  const [applying, setApplying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [swapTarget, setSwapTarget] = useState<string | null>(null);
  const [swapOptions, setSwapOptions] = useState<MealBuilderItem[]>([]);

  const handleBuild = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.buildMeal({
        budget,
        meal_type: mealType.toLowerCase(),
        cuisine: cuisine === 'All' ? undefined : cuisine,
        min_spice: minSpice === '' ? null : Number(minSpice),
        people,
        include_dessert: includeDessert,
        jain_only: jainOnly,
        optimization,
      });
      setBundle(res);
    } catch (err) {
      setBundle(null);
      setError(err instanceof Error ? err.message : 'No valid meal combination found.');
    } finally {
      setLoading(false);
    }
  };

  const recalc = async (nextItems: Array<{ dish_id: string; quantity: number }>) => {
    if (!bundle) return;
    if (!nextItems.length) {
      setBundle(null);
      return;
    }
    try {
      const updated = await api.recalculateMeal({
        restaurant_id: bundle.restaurant_id,
        items: nextItems,
        budget,
        optimization,
      });
      setBundle(updated);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Recalculation failed.');
    }
  };

  const openSwap = async (dishId: string) => {
    if (!bundle) return;
    setSwapTarget(dishId);
    try {
      const res = await api.getSwapOptions({
        restaurant_id: bundle.restaurant_id,
        exclude_dish_ids: bundle.items.map((i) => i.dish_id),
      });
      setSwapOptions(res.alternatives);
    } catch {
      setSwapOptions([]);
    }
  };

  const performSwap = async (newDishId: string) => {
    if (!bundle || !swapTarget) return;
    const next = bundle.items.map((i) =>
      i.dish_id === swapTarget ? { dish_id: newDishId, quantity: i.quantity } : { dish_id: i.dish_id, quantity: i.quantity }
    );
    setSwapTarget(null);
    await recalc(next);
  };

  const handleAddToCart = async () => {
    if (!bundle) return;
    setApplying(true);
    try {
      const res = await api.addMealToCart({
        restaurant_id: bundle.restaurant_id,
        items: bundle.items.map((i) => ({ dish_id: i.dish_id, quantity: i.quantity })),
        replace_cart: true,
      });
      onCartUpdated(res.cart);
      onToast('ok', 'Meal added to cart — review and confirm before placing your order!');
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Could not add meal to cart.');
    } finally {
      setApplying(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="border-b border-white/8 bg-[#0B101D]/90 px-5 py-4 sm:px-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="font-display text-2xl font-bold text-white">Smart Meal Builder</h1>
              <span className="rounded-full border border-[#FF6B35]/30 bg-[#FF6B35]/12 px-2.5 py-0.5 text-[11px] font-semibold text-[#FF9970]">
                Single-Restaurant Optimizer
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Automatically applies your <strong className="text-slate-200">{user.diet}</strong> diet
              {user.allergens.length ? ` & blocks ${user.allergens.join(', ')}` : ''} in <strong className="text-slate-200">{user.city}</strong>.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/25 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-300">
            <ShieldCheck className="h-4 w-4" />
            Guardrails Enforced
          </span>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-6 sm:px-8">
        <div className="mx-auto grid max-w-5xl gap-6 lg:grid-cols-12">
          {/* Preferences panel */}
          <div className="surface-card rounded-3xl p-5 lg:col-span-5 space-y-4">
            <div>
              <div className="flex items-center justify-between text-xs">
                <label className="font-semibold text-slate-200">Total Budget (incl. delivery)</label>
                <span className="font-display text-base font-bold text-[#FF8C5A]">₹{budget}</span>
              </div>
              <input
                type="range"
                min={150}
                max={3000}
                step={25}
                value={budget}
                onChange={(e) => setBudget(Number(e.target.value))}
                className="mt-2 w-full accent-[#FF6B35]"
              />
            </div>

            <div>
              <label className="text-xs font-semibold text-slate-200">Meal Type</label>
              <div className="mt-1.5 grid grid-cols-4 gap-1.5">
                {MEAL_TYPES.map((m) => (
                  <button
                    key={m}
                    onClick={() => setMealType(m)}
                    className={`rounded-lg border py-1.5 text-[11px] font-medium transition cursor-pointer ${
                      mealType === m
                        ? 'border-[#FF6B35] bg-[#FF6B35]/20 text-[#FF9970]'
                        : 'border-white/10 bg-[#0A0F1C] text-slate-400 hover:text-white'
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-slate-200">Cuisine</label>
                <select
                  value={cuisine}
                  onChange={(e) => setCuisine(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3 py-2 text-xs text-white focus:border-[#FF6B35] focus:outline-none"
                >
                  {CUISINES.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="text-xs font-semibold text-slate-200">People</label>
                <div className="mt-1.5 flex items-center justify-between rounded-xl border border-white/12 bg-[#0A0F1C] px-2 py-1">
                  <button onClick={() => setPeople((p) => Math.max(1, p - 1))} className="p-1 text-slate-300 hover:text-white cursor-pointer">
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                  <span className="text-sm font-bold text-white">{people}</span>
                  <button onClick={() => setPeople((p) => Math.min(8, p + 1))} className="p-1 text-slate-300 hover:text-white cursor-pointer">
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-slate-200">Min Spice</label>
                <select
                  value={minSpice}
                  onChange={(e) => setMinSpice(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3 py-2 text-xs text-white focus:border-[#FF6B35] focus:outline-none"
                >
                  <option value="">Any spice</option>
                  <option value="0">Mild (0+)</option>
                  <option value="2">Medium (2+)</option>
                  <option value="3">Spicy (3+)</option>
                  <option value="4">Extra Spicy (4+)</option>
                </select>
              </div>
              <div>
                <label className="text-xs font-semibold text-slate-200">Optimize For</label>
                <select
                  value={optimization}
                  onChange={(e) => setOptimization(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3 py-2 text-xs text-white focus:border-[#FF6B35] focus:outline-none"
                >
                  {MODES.map((m) => (
                    <option key={m.key} value={m.key}>{m.label}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex flex-wrap gap-3 text-xs text-slate-300">
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeDessert}
                  onChange={(e) => setIncludeDessert(e.target.checked)}
                  className="accent-[#FF6B35]"
                />
                Include dessert if budget allows
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={jainOnly}
                  disabled={user.diet === 'jain'}
                  onChange={(e) => setJainOnly(e.target.checked)}
                  className="accent-[#FF6B35]"
                />
                Jain-friendly only
              </label>
            </div>

            <button
              onClick={handleBuild}
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF4A4A] py-3 text-sm font-semibold text-white shadow-lg shadow-[#FF6B35]/25 transition hover:brightness-110 disabled:opacity-50 cursor-pointer"
            >
              <Wand2 className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
              {loading ? 'Optimizing Safe Meal…' : 'Build My Meal'}
            </button>
          </div>

          {/* Generated meal card */}
          <div className="lg:col-span-7">
            {error && (
              <div className="mb-4 flex items-start gap-2.5 rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                <div>
                  <div className="font-semibold text-amber-300">Constraint Conflict</div>
                  <p className="mt-1">{error}</p>
                </div>
              </div>
            )}

            {!bundle ? (
              <div className="surface-card flex h-full min-h-[340px] flex-col items-center justify-center rounded-3xl p-8 text-center">
                <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#FF6B35]/12 text-[#FF8C5A]">
                  <Sparkles className="h-7 w-7" />
                </div>
                <h3 className="mt-4 font-display text-lg font-bold text-white">Ready to optimize your meal</h3>
                <p className="mt-1.5 max-w-sm text-xs leading-relaxed text-slate-400">
                  Pick your budget and preferences on the left, then click <strong className="text-slate-200">Build My Meal</strong>. Every dish is verified safe for your profile.
                </p>
              </div>
            ) : (
              <motion.div
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                className="surface-card overflow-hidden rounded-3xl border border-[#FF6B35]/25"
              >
                <div className="relative h-32">
                  <RestaurantImage
                    restaurantId={bundle.restaurant_id}
                    restaurantName={bundle.restaurant_name}
                    city={bundle.restaurant_city}
                    className="h-full w-full"
                  />
                  <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#0F1625] via-[#0F1625]/40 to-transparent" />
                  <div className="absolute bottom-3 left-5 right-5 flex items-end justify-between gap-2">
                    <div>
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-[#FF9970]">
                        {bundle.restaurant_cuisine} • {bundle.optimization_mode.replace(/_/g, ' ')}
                      </div>
                      <h3 className="font-display text-xl font-bold text-white">{bundle.restaurant_name}</h3>
                    </div>
                    {bundle.eta_minutes !== null && (
                      <span className="inline-flex items-center gap-1 rounded-xl bg-black/60 px-2.5 py-1 text-xs font-medium text-white backdrop-blur-sm">
                        <Clock className="h-3.5 w-3.5 text-[#FF8C5A]" />
                        ~{bundle.eta_minutes}m
                      </span>
                    )}
                  </div>
                </div>

                <div className="p-5 space-y-3">
                  {bundle.items.map((item) => (
                    <div
                      key={item.dish_id}
                      className="flex items-center gap-3 rounded-2xl border border-white/8 bg-[#121A2D] p-3"
                    >
                      <DishImage dishId={item.dish_id} alt={item.dish_name} className="h-14 w-14 shrink-0 rounded-xl" />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          <DietBadge vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                          <span className="truncate text-sm font-semibold text-white">{item.dish_name}</span>
                        </div>
                        <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-400">
                          <SpiceMeter level={item.spice_level} />
                          <span>•</span>
                          <span>₹{item.price} each</span>
                        </div>
                        <div className="mt-1"><AllergenTags allergens={item.allergens} /></div>
                      </div>
                      <div className="flex shrink-0 flex-col items-end gap-1.5">
                        <div className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-[#0A0F1C]">
                          <button
                            onClick={() =>
                              recalc(
                                bundle.items
                                  .map((x) => (x.dish_id === item.dish_id ? { dish_id: x.dish_id, quantity: x.quantity - 1 } : { dish_id: x.dish_id, quantity: x.quantity }))
                                  .filter((x) => x.quantity > 0)
                              )
                            }
                            className="p-1 text-slate-300 hover:text-white cursor-pointer"
                          >
                            <Minus className="h-3 w-3" />
                          </button>
                          <span className="w-5 text-center text-xs font-bold text-white">{item.quantity}</span>
                          <button
                            onClick={() =>
                              recalc(
                                bundle.items.map((x) =>
                                  x.dish_id === item.dish_id ? { dish_id: x.dish_id, quantity: x.quantity + 1 } : { dish_id: x.dish_id, quantity: x.quantity }
                                )
                              )
                            }
                            className="p-1 text-slate-300 hover:text-white cursor-pointer"
                          >
                            <Plus className="h-3 w-3" />
                          </button>
                        </div>
                        <div className="flex items-center gap-2 text-[11px]">
                          <button
                            onClick={() => openSwap(item.dish_id)}
                            className="font-medium text-[#FF8C5A] hover:underline cursor-pointer"
                          >
                            Swap
                          </button>
                          <button
                            onClick={() =>
                              recalc(bundle.items.filter((x) => x.dish_id !== item.dish_id).map((x) => ({ dish_id: x.dish_id, quantity: x.quantity })))
                            }
                            className="text-slate-500 hover:text-rose-400 cursor-pointer"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}

                  {/* Budget progress */}
                  <div className="rounded-2xl border border-white/8 bg-[#0A0F1C] p-4 space-y-2">
                    <div className="flex justify-between text-xs text-slate-400">
                      <span>Subtotal</span><span className="text-slate-200">₹{bundle.subtotal}</span>
                    </div>
                    <div className="flex justify-between text-xs text-slate-400">
                      <span>Delivery Fee</span>
                      <span className={bundle.delivery_fee === 0 ? 'text-emerald-400' : 'text-slate-200'}>
                        {bundle.delivery_fee === 0 ? 'FREE' : `₹${bundle.delivery_fee}`}
                      </span>
                    </div>
                    <div className="flex justify-between border-t border-white/8 pt-2 text-sm font-bold text-white">
                      <span>Final Total</span><span className="text-[#FF8C5A]">₹{bundle.total_amount}</span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-slate-800">
                      <div
                        className={`h-full rounded-full transition-all ${bundle.within_budget ? 'bg-gradient-to-r from-[#FF6B35] to-emerald-400' : 'bg-rose-500'}`}
                        style={{ width: `${Math.min(100, (bundle.total_amount / Math.max(bundle.budget, 1)) * 100)}%` }}
                      />
                    </div>
                    <div className={`text-[11px] font-medium ${bundle.within_budget ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {bundle.within_budget
                        ? `₹${bundle.remaining_budget} remaining inside your ₹${bundle.budget} budget`
                        : `₹${Math.abs(bundle.remaining_budget)} over your ₹${bundle.budget} budget`}
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2.5 pt-1">
                    <button
                      onClick={handleBuild}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-white/12 bg-white/5 px-4 py-2.5 text-xs font-semibold text-slate-200 hover:bg-white/10 cursor-pointer"
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Regenerate
                    </button>
                    <button
                      disabled={applying}
                      onClick={handleAddToCart}
                      className="flex-1 inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF514A] py-2.5 text-xs font-semibold text-white shadow-lg shadow-[#FF6B35]/25 hover:brightness-110 disabled:opacity-45 cursor-pointer"
                    >
                      <ShoppingBag className="h-4 w-4" />
                      {applying ? 'Adding…' : `Add Meal to Cart (₹${bundle.total_amount})`}
                    </button>
                  </div>
                </div>
              </motion.div>
            )}
          </div>
        </div>
      </div>

      {/* Swap Modal */}
      <AnimatePresence>
        {swapTarget && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
            onClick={() => setSwapTarget(null)}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.96 }}
              animate={{ opacity: 1, scale: 1 }}
              onClick={(e) => e.stopPropagation()}
              className="w-full max-w-lg rounded-3xl border border-white/12 bg-[#0F1625] p-5 shadow-2xl"
            >
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <h3 className="font-display text-base font-bold text-white">Swap with a Safe Dish</h3>
                <button onClick={() => setSwapTarget(null)} className="text-slate-400 hover:text-white cursor-pointer">
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="mt-3 max-h-80 overflow-y-auto space-y-2">
                {swapOptions.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-400">No alternative safe dishes at this restaurant.</p>
                ) : (
                  swapOptions.map((alt) => (
                    <button
                      key={alt.dish_id}
                      onClick={() => performSwap(alt.dish_id)}
                      className="flex w-full items-center gap-3 rounded-xl border border-white/8 bg-[#141D31] p-2.5 text-left hover:border-[#FF6B35]/40 cursor-pointer"
                    >
                      <DishImage dishId={alt.dish_id} alt={alt.dish_name} className="h-12 w-12 shrink-0 rounded-lg" />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-xs font-semibold text-white">{alt.dish_name}</div>
                        <div className="mt-0.5 flex items-center gap-2 text-[11px] text-slate-400">
                          <SpiceMeter level={alt.spice_level} /> • Rating {alt.rating}
                        </div>
                      </div>
                      <span className="font-display text-xs font-bold text-[#FF8C5A]">₹{alt.price}</span>
                    </button>
                  ))
                )}
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
