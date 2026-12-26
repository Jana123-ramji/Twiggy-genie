import React from 'react';
import { Minus, Plus, ShieldAlert, ShieldCheck, ShoppingBag, Trash2, Clock, Sparkles } from 'lucide-react';
import type { Cart } from '../types';
import { DishImage } from './DishImage';
import { DietBadge } from './Badges';

export function CartPanel({
  cart,
  loading,
  onUpdateQty,
  onRemove,
  onClear,
  onPreview,
}: {
  cart: Cart | null;
  loading: boolean;
  onUpdateQty: (dishId: string, qty: number) => void;
  onRemove: (dishId: string) => void;
  onClear: () => void;
  onPreview: () => void;
}) {
  const isEmpty = !cart || cart.items.length === 0;

  return (
    <aside className="flex h-full w-full flex-col border-l border-white/8 bg-[#0C1220]">
      <div className="flex items-center justify-between border-b border-white/8 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#FF6B35]/15 text-[#FF8C5A]">
            <ShoppingBag className="h-4 w-4" />
          </div>
          <div>
            <h2 className="font-display text-sm font-semibold text-white">Live Cart</h2>
            <p className="text-[11px] text-slate-400">
              {isEmpty ? 'Synced with backend' : `${cart.item_count} item(s) • v${cart.version}`}
            </p>
          </div>
        </div>
        {!isEmpty && (
          <button
            onClick={onClear}
            className="text-xs font-medium text-slate-400 transition hover:text-rose-400 cursor-pointer"
          >
            Clear
          </button>
        )}
      </div>

      {isEmpty ? (
        <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-white/4 text-slate-500 border border-white/8">
            <ShoppingBag className="h-6 w-6" />
          </div>
          <h3 className="mt-4 font-display text-sm font-semibold text-slate-200">Your cart is empty</h3>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
            Ask Genie to find something delicious or add dishes from Explore Restaurants.
          </p>
        </div>
      ) : (
        <>
          <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
            {/* Restaurant summary */}
            <div className="rounded-xl border border-white/8 bg-[#121A2D] p-3.5">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="truncate font-display text-sm font-semibold text-white">
                    {cart.restaurant_name}
                  </div>
                  <div className="text-[11px] text-slate-400">{cart.restaurant_cuisine}</div>
                </div>
                {cart.eta_minutes !== null && (
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-white/6 px-2 py-1 text-[11px] font-medium text-slate-200">
                    <Clock className="h-3 w-3 text-[#FF7F50]" />
                    {cart.eta_minutes}m
                  </span>
                )}
              </div>

              <div className="mt-2.5 flex items-center gap-1.5 text-[11px]">
                {cart.all_items_safe && cart.restaurant_is_open !== false ? (
                  <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Diet & allergen checks passed
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-amber-300 font-medium">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    Needs attention
                  </span>
                )}
              </div>
            </div>

            {/* Warnings */}
            {cart.validation_warnings.length > 0 && (
              <div className="space-y-1.5 rounded-xl border border-amber-500/25 bg-amber-500/10 p-3 text-[11px] text-amber-200">
                {cart.validation_warnings.map((w, i) => (
                  <div key={i} className="flex items-start gap-1.5">
                    <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            {/* Items */}
            <div className="space-y-2.5">
              {cart.items.map((item) => (
                <div
                  key={item.dish_id}
                  className="flex gap-3 rounded-xl border border-white/8 bg-[#121A2D]/80 p-2.5"
                >
                  <DishImage
                    dishId={item.dish_id}
                    alt={item.dish_name}
                    className="h-14 w-14 shrink-0 rounded-lg"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <DietBadge vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                          <span className="truncate text-xs font-semibold text-white">
                            {item.dish_name}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-slate-400">
                          ₹{item.unit_price} each
                        </div>
                      </div>
                      <button
                        onClick={() => onRemove(item.dish_id)}
                        className="text-slate-500 transition hover:text-rose-400 cursor-pointer"
                        title="Remove item"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    <div className="mt-2 flex items-center justify-between">
                      <div className="inline-flex items-center rounded-lg border border-white/10 bg-[#0A0F1C]">
                        <button
                          onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                          className="p-1 text-slate-300 hover:text-white cursor-pointer"
                          title="Decrease"
                        >
                          <Minus className="h-3 w-3" />
                        </button>
                        <span className="min-w-[24px] text-center text-xs font-semibold text-white">
                          {item.quantity}
                        </span>
                        <button
                          onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                          className="p-1 text-slate-300 hover:text-white cursor-pointer"
                          title="Increase"
                        >
                          <Plus className="h-3 w-3" />
                        </button>
                      </div>
                      <span className="text-xs font-semibold text-white">₹{item.line_total}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Totals & Checkout Preview */}
          <div className="border-t border-white/8 bg-[#0A0F1C] p-4 space-y-3">
            <div className="space-y-1.5 text-xs">
              <div className="flex justify-between text-slate-400">
                <span>Subtotal</span>
                <span className="text-slate-200">₹{cart.subtotal}</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Delivery fee</span>
                <span className={cart.delivery_fee === 0 ? 'text-emerald-400 font-medium' : 'text-slate-200'}>
                  {cart.delivery_fee === 0 ? 'FREE' : `₹${cart.delivery_fee}`}
                </span>
              </div>
              <div className="flex justify-between border-t border-white/8 pt-2 text-sm font-bold text-white">
                <span>Total</span>
                <span className="text-[#FF8C5A]">₹{cart.total_amount}</span>
              </div>
            </div>

            {cart.requires_high_value_confirm && (
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-200">
                Exceeds ₹{cart.high_value_threshold_inr} — extra confirmation required at checkout.
              </div>
            )}

            <button
              onClick={onPreview}
              disabled={loading || !cart.all_items_safe || cart.restaurant_is_open === false}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF514A] py-2.5 text-xs font-semibold text-white shadow-lg shadow-[#FF6B35]/20 transition hover:brightness-110 disabled:opacity-45 cursor-pointer"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {loading ? 'Preparing Preview…' : 'Review & Confirm Order'}
            </button>
          </div>
        </>
      )}
    </aside>
  );
}
