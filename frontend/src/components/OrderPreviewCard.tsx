import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { AlertTriangle, CheckCircle2, Clock, MapPin, ShieldCheck, ShoppingBag } from 'lucide-react';
import type { OrderPreview } from '../types';

export function OrderPreviewCard({
  preview,
  submitting,
  onConfirm,
  onDismiss,
}: {
  preview: OrderPreview;
  submitting: boolean;
  onConfirm: (confirmationId: string, confirmHighValue: boolean) => void;
  onDismiss: () => void;
}) {
  const [highValueAck, setHighValueAck] = useState(false);
  const canSubmit = !preview.requires_high_value_confirm || highValueAck;

  return (
    <motion.div
      initial={{ opacity: 0, y: 12, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      className="surface-card rounded-2xl border border-[#FF6B35]/30 p-5 shadow-2xl shadow-black/40"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#FF6B35]/15 text-[#FF8C5A]">
            <ShoppingBag className="h-5 w-5" />
          </div>
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#FF8C5A]">
              Order Preview • Confirmation Required
            </div>
            <h3 className="font-display text-base font-bold text-white">{preview.restaurant_name}</h3>
          </div>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/12 px-2.5 py-1 text-[11px] font-medium text-emerald-300 border border-emerald-500/25">
          <ShieldCheck className="h-3.5 w-3.5" />
          Diet & Allergens Verified
        </span>
      </div>

      <div className="mt-4 divide-y divide-white/8 rounded-xl bg-[#0B101D]/70 px-3.5 py-1 border border-white/6">
        {preview.items.map((item) => (
          <div key={item.dish_id} className="flex items-center justify-between py-2.5 text-sm">
            <div className="text-slate-200">
              <span className="font-semibold text-white">{item.quantity}×</span> {item.dish_name}
            </div>
            <div className="font-medium text-slate-300">₹{item.line_total}</div>
          </div>
        ))}
      </div>

      <div className="mt-3 space-y-1.5 px-1 text-xs text-slate-400">
        <div className="flex justify-between">
          <span>Subtotal</span>
          <span className="text-slate-200">₹{preview.subtotal}</span>
        </div>
        <div className="flex justify-between">
          <span>Delivery Fee</span>
          <span className={preview.delivery_fee === 0 ? 'text-emerald-400 font-medium' : 'text-slate-200'}>
            {preview.delivery_fee === 0 ? 'FREE' : `₹${preview.delivery_fee}`}
          </span>
        </div>
        <div className="flex justify-between border-t border-white/10 pt-2 text-sm font-semibold text-white">
          <span>Total Payable</span>
          <span className="text-[#FF8C5A]">₹{preview.total_amount}</span>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap gap-3 text-xs text-slate-300">
        <span className="inline-flex items-center gap-1.5">
          <MapPin className="h-3.5 w-3.5 text-[#FF7F50]" />
          {preview.delivery_address || 'Delivery address missing'}
        </span>
        {preview.eta_minutes !== null && (
          <span className="inline-flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5 text-[#FF7F50]" />
            ETA ~{preview.eta_minutes} mins
            {preview.distance_km !== null ? ` (${preview.distance_km} km)` : ''}
          </span>
        )}
      </div>

      {preview.requires_high_value_confirm && (
        <label className="mt-4 flex cursor-pointer items-start gap-2.5 rounded-xl border border-amber-500/35 bg-amber-500/10 p-3 text-xs text-amber-200">
          <input
            type="checkbox"
            checked={highValueAck}
            onChange={(e) => setHighValueAck(e.target.checked)}
            className="mt-0.5 h-4 w-4 rounded accent-[#FF6B35]"
          />
          <div>
            <div className="flex items-center gap-1.5 font-semibold text-amber-300">
              <AlertTriangle className="h-3.5 w-3.5" />
              High-Value Order Confirmation (&gt; ₹{preview.high_value_threshold_inr})
            </div>
            <p className="mt-0.5 text-amber-200/85">
              This order totals ₹{preview.total_amount}. Check this box to explicitly approve the high-value charge before placing.
            </p>
          </div>
        </label>
      )}

      <div className="mt-4 flex items-center justify-end gap-2.5">
        <button
          onClick={onDismiss}
          disabled={submitting}
          className="rounded-xl border border-white/12 bg-white/5 px-4 py-2 text-xs font-medium text-slate-300 transition hover:bg-white/10 cursor-pointer"
        >
          Cancel
        </button>
        <button
          disabled={!canSubmit || submitting}
          onClick={() => onConfirm(preview.confirmation_id, highValueAck)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF514A] px-5 py-2 text-xs font-semibold text-white shadow-lg shadow-[#FF6B35]/25 transition hover:brightness-110 disabled:opacity-40 cursor-pointer"
        >
          <CheckCircle2 className="h-4 w-4" />
          {submitting ? 'Placing Order…' : `Confirm & Pay ₹${preview.total_amount}`}
        </button>
      </div>
    </motion.div>
  );
}
