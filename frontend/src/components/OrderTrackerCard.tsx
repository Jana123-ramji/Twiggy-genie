import React from 'react';
import { motion } from 'framer-motion';
import { Check, CheckCircle2, ChefHat, Clock, MapPin, PackageCheck, Truck, XCircle } from 'lucide-react';
import type { Order } from '../types';
import { DishImage } from './DishImage';
import { LiveTrackingMap } from './LiveTrackingMap';
import { RestaurantImage } from './RestaurantImage';

const STEPS = [
  { key: 'PLACED', label: 'Placed', icon: PackageCheck },
  { key: 'ACCEPTED', label: 'Accepted', icon: CheckCircle2 },
  { key: 'PREPARING', label: 'Preparing', icon: ChefHat },
  { key: 'OUT_FOR_DELIVERY', label: 'On the Way', icon: Truck },
  { key: 'DELIVERED', label: 'Delivered', icon: Check },
] as const;

export function OrderTrackerCard({
  order,
  onCancel,
  compact = false,
}: {
  order: Order;
  onCancel?: (orderId: string) => void;
  compact?: boolean;
}) {
  const isCancelled = order.status === 'CANCELLED';
  const currentIdx = STEPS.findIndex((s) => s.key === order.status);
  const canCancel = order.status === 'PLACED' || order.status === 'ACCEPTED';

  return (
    <div className={`surface-card rounded-2xl ${compact ? 'p-4' : 'p-6'} shadow-xl shadow-black/25`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          {!compact && (
            <RestaurantImage
              restaurantId={order.restaurant_id}
              restaurantName={order.restaurant_name}
              city={order.restaurant_city}
              className="hidden sm:block h-14 w-20 shrink-0 rounded-xl border border-white/10"
            />
          )}
          <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs text-[#FF8C5A]">{order.id}</span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${
                isCancelled
                  ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                  : order.status === 'DELIVERED'
                  ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                  : 'bg-[#FF6B35]/15 text-[#FF9970] border border-[#FF6B35]/30'
              }`}
            >
              {order.status.replace(/_/g, ' ')}
            </span>
          </div>
          <h3 className="mt-1 font-display text-lg font-semibold text-white">{order.restaurant_name}</h3>
          <p className="text-xs text-slate-400">
            {order.restaurant_cuisine} • {order.restaurant_city} • ₹{order.total_amount}
          </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {order.eta_minutes !== null && !isCancelled && order.status !== 'DELIVERED' && (
            <div className="flex items-center gap-1.5 rounded-xl bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-200 border border-white/10">
              <Clock className="h-3.5 w-3.5 text-[#FF7F50]" />
              ETA ~{order.eta_minutes} min
            </div>
          )}
          {canCancel && onCancel && (
            <button
              onClick={() => onCancel(order.id)}
              className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-300 transition hover:bg-rose-500/20 cursor-pointer"
            >
              Cancel Order
            </button>
          )}
        </div>
      </div>

      {!compact && !isCancelled && (
        <div className="mt-4">
          <LiveTrackingMap order={order} />
        </div>
      )}

      {isCancelled ? (
        <div className="mt-5 flex items-center gap-2.5 rounded-xl border border-rose-500/25 bg-rose-500/10 p-3 text-sm text-rose-200">
          <XCircle className="h-5 w-5 shrink-0 text-rose-400" />
          <span>{order.cancellation_reason || 'This order was cancelled.'}</span>
        </div>
      ) : (
        <div className="mt-6">
          <div className="relative flex items-center justify-between">
            <div className="absolute left-4 right-4 top-4 h-0.5 bg-slate-800" />
            <motion.div
              className="absolute left-4 top-4 h-0.5 bg-gradient-to-r from-[#FF6B35] to-[#FF9B6A]"
              initial={{ width: '0%' }}
              animate={{
                width: currentIdx >= 0 ? `${(currentIdx / (STEPS.length - 1)) * 94}%` : '0%',
              }}
              transition={{ duration: 0.6, ease: 'easeOut' }}
            />
            {STEPS.map((step, idx) => {
              const Icon = step.icon;
              const done = idx < currentIdx || order.status === 'DELIVERED';
              const active = idx === currentIdx && order.status !== 'DELIVERED';
              return (
                <div key={step.key} className="relative z-10 flex flex-col items-center gap-1.5">
                  <motion.div
                    animate={active ? { scale: [1, 1.08, 1] } : { scale: 1 }}
                    transition={active ? { repeat: Infinity, duration: 2 } : undefined}
                    className={`flex h-8 w-8 items-center justify-center rounded-full border transition ${
                      done
                        ? 'border-[#FF6B35] bg-[#FF6B35] text-white'
                        : active
                        ? 'border-[#FF6B35] bg-[#1D253B] text-[#FF8C5A] shadow-md shadow-[#FF6B35]/30'
                        : 'border-slate-700 bg-[#0F1625] text-slate-500'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                  </motion.div>
                  <span
                    className={`text-[10px] font-medium whitespace-nowrap ${
                      done || active ? 'text-slate-200' : 'text-slate-500'
                    }`}
                  >
                    {step.label}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="mt-5 grid gap-3 border-t border-white/8 pt-4 sm:grid-cols-2">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Items</div>
          <ul className="mt-1.5 space-y-1.5 text-xs text-slate-300">
            {order.items.map((item) => (
              <li key={item.dish_id} className="flex items-center justify-between gap-2">
                <span className="flex min-w-0 items-center gap-2">
                  <DishImage
                    dishId={item.dish_id}
                    alt={item.dish_name}
                    className="h-7 w-7 shrink-0 rounded-md"
                  />
                  <span className="truncate">
                    {item.quantity}× {item.dish_name}
                  </span>
                </span>
                <span className="shrink-0 text-slate-400">₹{item.line_total}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Delivery</div>
          <div className="mt-1.5 flex items-start gap-1.5 text-xs text-slate-300">
            <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#FF7F50]" />
            <span>{order.delivery_address}</span>
          </div>
          {order.events.length > 0 && (
            <div className="mt-2 text-[11px] text-slate-400">
              Latest: {order.events[order.events.length - 1].note}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
