import React from 'react';
import { motion } from 'framer-motion';
import { Bike, Home, Store } from 'lucide-react';
import type { Order } from '../types';

const STAGE_PROGRESS: Record<Order['status'], number> = {
  PLACED: 0.05,
  ACCEPTED: 0.18,
  PREPARING: 0.35,
  OUT_FOR_DELIVERY: 0.72,
  DELIVERED: 1.0,
  CANCELLED: 0,
};

export function LiveTrackingMap({ order }: { order: Order }) {
  const progress = STAGE_PROGRESS[order.status] ?? 0;

  // Compute curved route points projected cleanly inside 560x220 viewport
  // Real coordinates are shown explicitly beneath; movement is clearly labeled simulated.
  const start = { x: 80, y: 150 };
  const ctrl = { x: 280, y: 42 };
  const end = { x: 480, y: 145 };

  // Quadratic Bezier point at t in [0, 1]
  const t = order.status === 'CANCELLED' ? 0 : progress;
  const rx = (1 - t) * (1 - t) * start.x + 2 * (1 - t) * t * ctrl.x + t * t * end.x;
  const ry = (1 - t) * (1 - t) * start.y + 2 * (1 - t) * t * ctrl.y + t * t * end.y;

  const hasCoords =
    order.restaurant_lat != null &&
    order.restaurant_lng != null &&
    order.delivery_lat != null &&
    order.delivery_lng != null;

  return (
    <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-[#0A101E]">
      <div className="flex items-center justify-between border-b border-white/8 px-4 py-2 text-[11px]">
        <span className="font-semibold text-slate-200">Delivery Route Preview</span>
        <span className="rounded-full border border-amber-500/30 bg-amber-500/12 px-2 py-0.5 text-[10px] font-semibold text-amber-300">
          Simulated Route (Not Live GPS)
        </span>
      </div>

      <div className="relative h-48 w-full">
        <svg viewBox="0 0 560 200" className="h-full w-full">
          <defs>
            <linearGradient id="routeGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#FF6B35" />
              <stop offset="100%" stopColor="#FFB085" />
            </linearGradient>
          </defs>

          {/* Subtle stylized city grid */}
          {Array.from({ length: 8 }).map((_, i) => (
            <line
              key={`v-${i}`}
              x1={i * 80}
              y1="0"
              x2={i * 80}
              y2="200"
              stroke="rgba(148,163,184,0.08)"
              strokeWidth="1"
            />
          ))}
          {Array.from({ length: 5 }).map((_, i) => (
            <line
              key={`h-${i}`}
              x1="0"
              y1={i * 50}
              x2="560"
              y2={i * 50}
              stroke="rgba(148,163,184,0.08)"
              strokeWidth="1"
            />
          ))}

          {/* Full dashed planned route */}
          <path
            d={`M ${start.x} ${start.y} Q ${ctrl.x} ${ctrl.y} ${end.x} ${end.y}`}
            fill="none"
            stroke="rgba(148,163,184,0.28)"
            strokeWidth="3"
            strokeDasharray="6 6"
          />

          {/* Active completed route segment */}
          {order.status !== 'CANCELLED' && (
            <path
              d={`M ${start.x} ${start.y} Q ${ctrl.x} ${ctrl.y} ${end.x} ${end.y}`}
              fill="none"
              stroke="url(#routeGrad)"
              strokeWidth="4"
              strokeLinecap="round"
              pathLength={1}
              strokeDasharray="1"
              strokeDashoffset={1 - progress}
              style={{ transition: 'stroke-dashoffset 0.9s ease-in-out' }}
            />
          )}

          {/* Restaurant marker */}
          <g transform={`translate(${start.x}, ${start.y})`}>
            <circle r="15" fill="#131C30" stroke="#FF6B35" strokeWidth="2.5" />
          </g>

          {/* Destination marker */}
          <g transform={`translate(${end.x}, ${end.y})`}>
            <circle r="15" fill="#131C30" stroke="#34D399" strokeWidth="2.5" />
          </g>

          {/* Simulated delivery partner pulse */}
          {order.status !== 'CANCELLED' && (
            <motion.g
              animate={{ x: rx, y: ry }}
              transition={{ duration: 1.0, ease: 'easeInOut' }}
            >
              <motion.circle
                r="18"
                fill="rgba(255,107,53,0.22)"
                animate={{ scale: [1, 1.3, 1], opacity: [0.8, 0.2, 0.8] }}
                transition={{ repeat: Infinity, duration: 1.8 }}
              />
              <circle r="10" fill="#FF6B35" stroke="#fff" strokeWidth="2" />
            </motion.g>
          )}
        </svg>

        {/* Crisp HTML icon overlays aligned to markers */}
        <div
          className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 text-[#FF8C5A]"
          style={{ left: `${(start.x / 560) * 100}%`, top: `${(start.y / 200) * 100}%` }}
        >
          <Store className="h-3.5 w-3.5" />
        </div>
        <div
          className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 text-emerald-400"
          style={{ left: `${(end.x / 560) * 100}%`, top: `${(end.y / 200) * 100}%` }}
        >
          <Home className="h-3.5 w-3.5" />
        </div>
        {order.status !== 'CANCELLED' && (
          <motion.div
            className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 text-white"
            animate={{
              left: `${(rx / 560) * 100}%`,
              top: `${(ry / 200) * 100}%`,
            }}
            transition={{ duration: 1.0, ease: 'easeInOut' }}
          >
            <Bike className="h-3 w-3" />
          </motion.div>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/8 bg-[#0C1220] px-4 py-2 text-[10px] text-slate-400">
        <span>
          From: <strong className="text-slate-200">{order.restaurant_name}</strong>
          {hasCoords ? ` (${order.restaurant_lat!.toFixed(3)}, ${order.restaurant_lng!.toFixed(3)})` : ''}
        </span>
        <span>
          To: <strong className="text-slate-200">{order.distance_km != null ? `${order.distance_km} km` : 'Delivery address'}</strong>
          {hasCoords ? ` (${order.delivery_lat!.toFixed(3)}, ${order.delivery_lng!.toFixed(3)})` : ''}
        </span>
      </div>
    </div>
  );
}
