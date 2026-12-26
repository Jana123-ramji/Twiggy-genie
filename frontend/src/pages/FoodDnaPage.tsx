import React, { useEffect, useState } from 'react';
import {
  Dna,
  Flame,
  Heart,
  Plus,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { api } from '../services/api';
import type { Cart, FoodDNAProfile, FoodDNARecommendation } from '../types';
import { DietBadge, SpiceMeter } from '../components/Badges';
import { DishImage } from '../components/DishImage';

const ALL_CUISINES = ['South Indian', 'North Indian', 'Biryani', 'Chinese', 'Street Food', 'Healthy', 'Seafood', 'Desserts'];

export function FoodDnaPage({
  onAddToCart,
  onCartUpdated,
  onToast,
}: {
  onAddToCart: (dishId: string) => void;
  onCartUpdated: (cart: Cart) => void;
  onToast: (type: 'ok' | 'err', text: string) => void;
}) {
  const [dna, setDna] = useState<FoodDNAProfile | null>(null);
  const [recs, setRecs] = useState<FoodDNARecommendation[]>([]);
  const [loading, setLoading] = useState(true);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [profile, recData] = await Promise.all([
        api.getFoodDNA(),
        api.getFoodDNARecommendations(8),
      ]);
      setDna(profile);
      setRecs(recData.recommendations);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const toggleMemory = async (enabled: boolean) => {
    const updated = await api.updateFoodDNA({ memory_enabled: enabled });
    setDna(updated);
    onToast('ok', enabled ? 'Preference memory enabled.' : 'Preference memory paused.');
  };

  const toggleCuisine = async (c: string) => {
    if (!dna) return;
    const curr = dna.explicit_preferences.preferred_cuisines;
    const next = curr.includes(c) ? curr.filter((x) => x !== c) : [...curr, c];
    const updated = await api.updateFoodDNA({ preferred_cuisines: next });
    setDna(updated);
    const recData = await api.getFoodDNARecommendations(8);
    setRecs(recData.recommendations);
  };

  const setSpicePref = async (level: number) => {
    const updated = await api.updateFoodDNA({ preferred_spice: level });
    setDna(updated);
    const recData = await api.getFoodDNARecommendations(8);
    setRecs(recData.recommendations);
  };

  const toggleLike = async (dishId: string, currentlyLiked: boolean) => {
    const updated = await api.sendDishFeedback(dishId, currentlyLiked ? 'neutral' : 'like');
    setDna(updated);
    onToast('ok', currentlyLiked ? 'Removed from favourites.' : 'Saved to Food DNA favourites!');
  };

  const clearLearned = async () => {
    if (!window.confirm('Clear learned/explicit taste preferences? Your past order history and diet/allergy rules will NOT be deleted.')) return;
    const updated = await api.clearFoodDNALearned();
    setDna(updated);
    const recData = await api.getFoodDNARecommendations(8);
    setRecs(recData.recommendations);
    onToast('ok', 'Taste memory cleared. Order history preserved.');
  };

  const handleOrderAgain = async (orderId: string) => {
    try {
      const res = await api.orderAgain(orderId);
      onCartUpdated(res.cart);
      onToast(
        'ok',
        res.skipped_notes.length
          ? `Added available items to cart (${res.skipped_notes.length} skipped for safety). Review before confirming!`
          : 'Previous order loaded into cart with current prices — confirm before ordering!'
      );
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Could not repeat this order.');
    }
  };

  if (loading || !dna) {
    return (
      <div className="p-8">
        <div className="h-48 animate-pulse rounded-3xl bg-[#121A2D]" />
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/8 bg-[#0B101D]/90 px-5 py-4 sm:px-8">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="font-display text-2xl font-bold text-white">Food DNA</h1>
            <span className="rounded-full border border-[#FF6B35]/30 bg-[#FF6B35]/12 px-2.5 py-0.5 text-[11px] font-semibold text-[#FF9970]">
              Personal Taste Profile
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            Explicit taste controls paired with consent-based order memory. Never overrides your diet or allergies.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label className="inline-flex items-center gap-2 rounded-xl border border-white/12 bg-[#121A2D] px-3 py-2 text-xs text-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={dna.memory_enabled}
              onChange={(e) => toggleMemory(e.target.checked)}
              className="accent-[#FF6B35]"
            />
            Memory {dna.memory_enabled ? 'On' : 'Paused'}
          </label>
          <button
            onClick={clearLearned}
            className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs font-medium text-rose-300 hover:bg-rose-500/20 cursor-pointer"
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear Learned
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-6 sm:px-8">
        <div className="mx-auto max-w-5xl space-y-6">
          {/* Top DNA Overview */}
          <div className="grid gap-4 md:grid-cols-3">
            <div className="surface-card rounded-3xl p-5 space-y-2">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-400">
                <ShieldCheck className="h-4 w-4" /> Authoritative Rules
              </div>
              <div className="font-display text-lg font-bold capitalize text-white">
                {dna.authoritative_profile.diet}
              </div>
              <div className="text-xs text-slate-400">
                City: <strong className="text-slate-200">{dna.authoritative_profile.city}</strong>
              </div>
              <div className="text-xs text-slate-400">
                Blocked Allergens:{' '}
                <strong className="text-amber-300">
                  {dna.authoritative_profile.allergens.length
                    ? dna.authoritative_profile.allergens.join(', ')
                    : 'None'}
                </strong>
              </div>
            </div>

            <div className="surface-card rounded-3xl p-5 space-y-2">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#FF8C5A]">
                <Dna className="h-4 w-4" /> Spending & History
              </div>
              <div className="font-display text-lg font-bold text-white">
                {dna.inferred_insights.average_order_spend
                  ? `₹${dna.inferred_insights.average_order_spend} avg`
                  : dna.authoritative_profile.default_budget
                  ? `₹${dna.authoritative_profile.default_budget} target`
                  : 'No orders yet'}
              </div>
              <div className="text-xs text-slate-400">
                Analyzed orders: <strong className="text-slate-200">{dna.inferred_insights.orders_analyzed}</strong>
              </div>
            </div>

            <div className="surface-card rounded-3xl p-5 space-y-2">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[#FF8C5A]">
                <Flame className="h-4 w-4" /> Spice Preference
              </div>
              <div className="flex gap-1.5 pt-1">
                {[0, 1, 2, 3, 4, 5].map((lvl) => {
                  const active = dna.explicit_preferences.preferred_spice === lvl;
                  return (
                    <button
                      key={lvl}
                      onClick={() => setSpicePref(lvl)}
                      className={`h-8 w-8 rounded-lg border text-xs font-bold transition cursor-pointer ${
                        active
                          ? 'border-[#FF6B35] bg-[#FF6B35] text-white'
                          : 'border-white/10 bg-[#0A0F1C] text-slate-400 hover:text-white'
                      }`}
                    >
                      {lvl}
                    </button>
                  );
                })}
              </div>
              <div className="text-[11px] text-slate-400">
                Inferred from orders:{' '}
                {dna.inferred_insights.inferred_spice_level != null
                  ? `${dna.inferred_insights.inferred_spice_level}/5`
                  : 'Insufficient history'}
              </div>
            </div>
          </div>

          {/* Cuisine Preferences + Bars */}
          <div className="surface-card rounded-3xl p-6">
            <h2 className="font-display text-base font-bold text-white">Preferred Cuisines</h2>
            <p className="mt-0.5 text-xs text-slate-400">Tap cuisines to tune Genie’s recommendations explicitly.</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {ALL_CUISINES.map((c) => {
                const active = dna.explicit_preferences.preferred_cuisines.includes(c);
                return (
                  <button
                    key={c}
                    onClick={() => toggleCuisine(c)}
                    className={`rounded-full border px-3.5 py-1.5 text-xs font-medium transition cursor-pointer ${
                      active
                        ? 'border-[#FF6B35] bg-[#FF6B35]/20 text-[#FF9970]'
                        : 'border-white/10 bg-[#0A0F1C] text-slate-400 hover:text-white'
                    }`}
                  >
                    {c}
                  </button>
                );
              })}
            </div>

            {dna.inferred_insights.top_cuisines.length > 0 && (
              <div className="mt-5 space-y-2.5 border-t border-white/8 pt-4">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  Learned From Your Orders
                </div>
                {dna.inferred_insights.top_cuisines.map((c) => (
                  <div key={c.cuisine} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-200">{c.cuisine}</span>
                      <span className="text-slate-400">{c.share_pct}% ({c.count} order{c.count > 1 ? 's' : ''})</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-slate-800">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-[#FF6B35] to-[#FFB085]"
                        style={{ width: `${c.share_pct}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Recommended for You */}
          <div>
            <div className="flex items-center gap-2 mb-3">
              <Sparkles className="h-4 w-4 text-[#FF8C5A]" />
              <h2 className="font-display text-lg font-bold text-white">Recommended for You</h2>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {recs.map((r) => {
                const isLiked = dna.explicit_preferences.liked_dish_ids.includes(r.dish_id);
                return (
                  <div key={r.dish_id} className="surface-card flex flex-col justify-between rounded-2xl p-3">
                    <div>
                      <div className="flex gap-2.5">
                        <DishImage dishId={r.dish_id} alt={r.name} className="h-14 w-14 shrink-0 rounded-xl" />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1">
                            <DietBadge vegType={r.veg_type} jainFriendly={r.jain_friendly} />
                            <span className="truncate text-xs font-bold text-white">{r.name}</span>
                          </div>
                          <div className="truncate text-[10px] text-slate-400">{r.restaurant_name}</div>
                          <div className="mt-1"><SpiceMeter level={r.spice_level} /></div>
                        </div>
                      </div>
                      <div className="mt-2 rounded-lg bg-white/4 px-2 py-1 text-[10px] text-[#FF9970]">
                        {r.reason}
                      </div>
                    </div>
                    <div className="mt-3 flex items-center justify-between">
                      <span className="font-display text-sm font-bold text-white">₹{r.price}</span>
                      <div className="flex items-center gap-1.5">
                        <button
                          onClick={() => toggleLike(r.dish_id, isLiked)}
                          className={`rounded-lg border p-1.5 transition cursor-pointer ${
                            isLiked
                              ? 'border-rose-500/40 bg-rose-500/15 text-rose-400'
                              : 'border-white/10 bg-white/5 text-slate-400 hover:text-rose-300'
                          }`}
                          title={isLiked ? 'Unlike' : 'Like'}
                        >
                          <Heart className={`h-3.5 w-3.5 ${isLiked ? 'fill-rose-400' : ''}`} />
                        </button>
                        <button
                          onClick={() => onAddToCart(r.dish_id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#FF6B35] px-2.5 py-1.5 text-[11px] font-semibold text-white hover:brightness-110 cursor-pointer"
                        >
                          <Plus className="h-3 w-3" /> Add
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Order Again */}
          {dna.recent_orders.length > 0 && (
            <div className="surface-card rounded-3xl p-6">
              <h2 className="font-display text-base font-bold text-white">Order Again</h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Revalidates live restaurant status, prices, diet, and allergens — always asks confirmation before ordering.
              </p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {dna.recent_orders.map((o) => (
                  <div key={o.order_id} className="flex items-center justify-between gap-3 rounded-2xl border border-white/8 bg-[#121A2D] p-3.5">
                    <div className="min-w-0">
                      <div className="truncate font-display text-sm font-semibold text-white">{o.restaurant_name}</div>
                      <div className="truncate text-[11px] text-slate-400">{o.items_preview}</div>
                      <div className="mt-1 text-[11px] text-slate-500">₹{o.total_amount} • {o.status}</div>
                    </div>
                    <button
                      onClick={() => handleOrderAgain(o.order_id)}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-[#FF6B35]/35 bg-[#FF6B35]/15 px-3 py-2 text-xs font-semibold text-[#FF9970] hover:bg-[#FF6B35] hover:text-white cursor-pointer"
                    >
                      <RotateCcw className="h-3.5 w-3.5" /> Order Again
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
