import React, { useEffect, useState } from 'react';
import { Package, RefreshCw } from 'lucide-react';
import { api, subscribeOrderStream } from '../services/api';
import type { Order } from '../types';
import { OrderTrackerCard } from '../components/OrderTrackerCard';

export function OrdersPage({
  orders,
  onOrdersChange,
  onCancelOrder,
}: {
  orders: Order[];
  onOrdersChange: (orders: Order[]) => void;
  onCancelOrder: (orderId: string) => void;
}) {
  const [loading, setLoading] = useState(false);

  const refresh = async () => {
    setLoading(true);
    try {
      const list = await api.listOrders();
      onOrdersChange(list);
    } finally {
      setLoading(false);
    }
  };

  // Subscribe to SSE live status streams for every active order (G3)
  useEffect(() => {
    const activeIds = orders
      .filter((o) => o.status !== 'DELIVERED' && o.status !== 'CANCELLED')
      .map((o) => o.id);
    if (!activeIds.length) return;

    const unsubs = activeIds.map((id) =>
      subscribeOrderStream(id, (updated) => {
        onOrdersChange(orders.map((o) => (o.id === updated.id ? updated : o)));
      })
    );
    return () => unsubs.forEach((fn) => fn());
  }, [orders.map((o) => `${o.id}:${o.status}`).join(',')]);

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex items-center justify-between border-b border-white/8 bg-[#0B101D]/90 px-5 py-4 sm:px-8">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">My Orders</h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Live order tracking powered by backend SSE updates and order-status simulation.
          </p>
        </div>
        <button
          onClick={refresh}
          className="inline-flex items-center gap-1.5 rounded-xl border border-white/12 bg-[#121A2D] px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-white/10 cursor-pointer"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-6 sm:px-8">
        <div className="mx-auto max-w-4xl space-y-4">
          {orders.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-3xl border border-white/8 bg-[#101829] py-20 text-center">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-white/5 text-slate-500">
                <Package className="h-6 w-6" />
              </div>
              <h3 className="mt-4 font-display text-base font-semibold text-slate-200">No orders yet</h3>
              <p className="mt-1 text-xs text-slate-400">
                Ask Genie or add dishes from Explore to place your first order.
              </p>
            </div>
          ) : (
            orders.map((order) => (
              <OrderTrackerCard key={order.id} order={order} onCancel={onCancelOrder} />
            ))
          )}
        </div>
      </div>
    </div>
  );
}
