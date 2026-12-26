import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Copy,
  Crown,
  Minus,
  Plus,
  ShieldCheck,
  Sparkles,
  Users,
} from 'lucide-react';
import { api, subscribeGroupStream } from '../services/api';
import type { GroupRoomView, Order, UserProfile } from '../types';
import { DietBadge } from '../components/Badges';
import { DishImage } from '../components/DishImage';

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];

export function GroupOrderPage({
  user,
  onOrderPlaced,
  onToast,
}: {
  user: UserProfile;
  onOrderPlaced: (order: Order) => void;
  onToast: (type: 'ok' | 'err', text: string) => void;
}) {
  const [rooms, setRooms] = useState<GroupRoomView[]>([]);
  const [activeRoom, setActiveRoom] = useState<GroupRoomView | null>(null);

  const [newName, setNewName] = useState('Friday Team Lunch');
  const [newBudget, setNewBudget] = useState(1200);
  const [newCity, setNewCity] = useState(user.city);
  const [joinCode, setJoinCode] = useState('');

  const [dishInput, setDishInput] = useState('');
  const [previewInfo, setPreviewInfo] = useState<{
    confirmation_id: string;
    total_amount: number;
    requires_high_value_confirm: boolean;
  } | null>(null);
  const [hvAck, setHvAck] = useState(false);

  const loadRooms = async () => {
    try {
      const res = await api.listGroups();
      setRooms(res.rooms);
      if (res.rooms.length && !activeRoom) setActiveRoom(res.rooms[0]);
    } catch {
      /* ignore */
    }
  };

  useEffect(() => {
    loadRooms();
    // Auto-read ?group=GRP-... invite link parameter
    const params = new URLSearchParams(window.location.search);
    const code = params.get('group');
    if (code) setJoinCode(code);
  }, []);

  // Real-time SSE room synchronization
  useEffect(() => {
    if (!activeRoom) return;
    const unsub = subscribeGroupStream(activeRoom.invite_code, (updated) => {
      setActiveRoom(updated);
      setRooms((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
    });
    return unsub;
  }, [activeRoom?.invite_code]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const room = await api.createGroup({
        name: newName,
        group_budget: newBudget,
        city: newCity,
      });
      setRooms((prev) => [room, ...prev]);
      setActiveRoom(room);
      setPreviewInfo(null);
      onToast('ok', `Created room ${room.invite_code}! Share the link to invite friends.`);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Failed to create room.');
    }
  };

  const handleJoin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!joinCode.trim()) return;
    try {
      const room = await api.joinGroup(joinCode.trim(), {
        display_name: user.name,
        diet: user.diet,
        budget: user.default_budget || 350,
      });
      setRooms((prev) => {
        const exists = prev.some((r) => r.id === room.id);
        return exists ? prev.map((r) => (r.id === room.id ? room : r)) : [room, ...prev];
      });
      setActiveRoom(room);
      setJoinCode('');
      onToast('ok', `Joined ${room.name}!`);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Could not join room.');
    }
  };

  const copyInvite = () => {
    if (!activeRoom) return;
    const link = `${window.location.origin}?group=${activeRoom.invite_code}`;
    navigator.clipboard?.writeText(link);
    onToast('ok', `Invite link copied: ${activeRoom.invite_code}`);
  };

  const handleSuggest = async () => {
    if (!activeRoom) return;
    try {
      const updated = await api.suggestGroupMeal(activeRoom.invite_code);
      setActiveRoom(updated);
      setPreviewInfo(null);
      onToast('ok', `Genie built a safe group meal at ${updated.restaurant_name}!`);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'No single restaurant fits everyone.');
    }
  };

  const handleAddItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeRoom || !dishInput.trim()) return;
    try {
      const updated = await api.addGroupItem(activeRoom.invite_code, dishInput.trim(), 1);
      setActiveRoom(updated);
      setDishInput('');
      setPreviewInfo(null);
      onToast('ok', 'Item added to group cart.');
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Item rejected by guardrails.');
    }
  };

  const handleUpdateQty = async (itemId: string, qty: number) => {
    if (!activeRoom) return;
    try {
      const updated = await api.updateGroupItem(activeRoom.invite_code, itemId, qty);
      setActiveRoom(updated);
      setPreviewInfo(null);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Cannot modify this item.');
    }
  };

  const toggleReady = async () => {
    if (!activeRoom) return;
    const me = activeRoom.participants.find((p) => p.is_self);
    try {
      const updated = await api.setGroupReady(activeRoom.invite_code, !(me?.is_ready));
      setActiveRoom(updated);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Update failed.');
    }
  };

  const handlePreview = async () => {
    if (!activeRoom) return;
    try {
      const res = await api.previewGroupOrder(activeRoom.invite_code);
      setPreviewInfo({
        confirmation_id: res.confirmation_id,
        total_amount: res.total_amount,
        requires_high_value_confirm: res.requires_high_value_confirm,
      });
      setHvAck(false);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Group preview failed.');
    }
  };

  const handlePlace = async () => {
    if (!activeRoom || !previewInfo) return;
    try {
      const res = await api.placeGroupOrder(activeRoom.invite_code, previewInfo.confirmation_id, hvAck);
      setActiveRoom(res.room);
      setPreviewInfo(null);
      onOrderPlaced(res.order);
      onToast('ok', `Group order ${res.order.id} placed!`);
    } catch (err) {
      onToast('err', err instanceof Error ? err.message : 'Could not place group order.');
    }
  };

  const myPart = activeRoom?.participants.find((p) => p.is_self);

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="border-b border-white/8 bg-[#0B101D]/90 px-5 py-4 sm:px-8">
        <h1 className="font-display text-2xl font-bold text-white">AI Group Ordering Room</h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Real-time collaborative cart with per-participant diet/allergen enforcement & exact bill splitting.
        </p>
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-6 sm:px-8">
        <div className="mx-auto grid max-w-5xl gap-6 lg:grid-cols-12">
          {/* Left column: Create + Join + My Rooms */}
          <div className="space-y-4 lg:col-span-4">
            <form onSubmit={handleCreate} className="surface-card rounded-2xl p-4 space-y-3">
              <div className="font-display text-sm font-bold text-white">Create Group Room</div>
              <input
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Room name"
                className="w-full rounded-xl border border-white/12 bg-[#0A0F1C] px-3 py-2 text-xs text-white focus:border-[#FF6B35] focus:outline-none"
              />
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={newCity}
                  onChange={(e) => setNewCity(e.target.value)}
                  className="rounded-xl border border-white/12 bg-[#0A0F1C] px-2.5 py-2 text-xs text-white focus:border-[#FF6B35] focus:outline-none"
                >
                  {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
                <input
                  type="number"
                  min={150}
                  value={newBudget}
                  onChange={(e) => setNewBudget(Number(e.target.value))}
                  className="rounded-xl border border-white/12 bg-[#0A0F1C] px-3 py-2 text-xs text-white focus:border-[#FF6B35] focus:outline-none"
                  placeholder="Budget ₹"
                />
              </div>
              <button className="w-full rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF514A] py-2 text-xs font-semibold text-white hover:brightness-110 cursor-pointer">
                Create Room
              </button>
            </form>

            <form onSubmit={handleJoin} className="surface-card rounded-2xl p-4 space-y-2.5">
              <div className="font-display text-sm font-bold text-white">Join with Invite Code</div>
              <div className="flex gap-2">
                <input
                  value={joinCode}
                  onChange={(e) => setJoinCode(e.target.value)}
                  placeholder="GRP-XXXX"
                  className="flex-1 rounded-xl border border-white/12 bg-[#0A0F1C] px-3 py-2 text-xs text-white uppercase focus:border-[#FF6B35] focus:outline-none"
                />
                <button className="rounded-xl border border-[#FF6B35]/40 bg-[#FF6B35]/15 px-3.5 py-2 text-xs font-semibold text-[#FF9970] hover:bg-[#FF6B35] hover:text-white cursor-pointer">
                  Join
                </button>
              </div>
            </form>

            {rooms.length > 0 && (
              <div className="surface-card rounded-2xl p-4 space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Your Rooms</div>
                {rooms.map((r) => (
                  <button
                    key={r.id}
                    onClick={() => {
                      setActiveRoom(r);
                      setPreviewInfo(null);
                    }}
                    className={`w-full rounded-xl border p-2.5 text-left transition cursor-pointer ${
                      activeRoom?.id === r.id
                        ? 'border-[#FF6B35]/45 bg-[#FF6B35]/12'
                        : 'border-white/8 bg-[#0A0F1C] hover:bg-white/5'
                    }`}
                  >
                    <div className="flex items-center justify-between text-xs font-semibold text-white">
                      <span className="truncate">{r.name}</span>
                      <span className="text-[10px] text-slate-400">{r.status}</span>
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-400">
                      {r.participants.length} member(s) • ₹{r.total_amount} / ₹{r.group_budget}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Right column: Active room */}
          <div className="lg:col-span-8">
            {!activeRoom ? (
              <div className="surface-card flex h-72 flex-col items-center justify-center rounded-3xl p-8 text-center">
                <Users className="h-10 w-10 text-slate-500" />
                <h3 className="mt-3 font-display text-base font-bold text-white">No room selected</h3>
                <p className="mt-1 text-xs text-slate-400">Create a room or join with an invite code to start ordering together.</p>
              </div>
            ) : (
              <div className="surface-card rounded-3xl p-5 space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/8 pb-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="font-display text-xl font-bold text-white">{activeRoom.name}</h2>
                      <span className="rounded-full border border-[#FF6B35]/30 bg-[#FF6B35]/12 px-2 py-0.5 font-mono text-[10px] text-[#FF9970]">
                        {activeRoom.invite_code}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-400">
                      {activeRoom.city} • Budget ₹{activeRoom.group_budget}
                      {activeRoom.restaurant_name ? ` • ${activeRoom.restaurant_name}` : ''}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={copyInvite}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-white/12 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-white/10 cursor-pointer"
                    >
                      <Copy className="h-3.5 w-3.5" /> Copy Invite
                    </button>
                    {activeRoom.status === 'OPEN' && (
                      <button
                        onClick={handleSuggest}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF514A] px-3 py-1.5 text-xs font-semibold text-white hover:brightness-110 cursor-pointer"
                      >
                        <Sparkles className="h-3.5 w-3.5" /> Ask Genie to Build Group Meal
                      </button>
                    )}
                  </div>
                </div>

                {/* Participants + Bill split */}
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {activeRoom.participants.map((p) => (
                    <div
                      key={p.id}
                      className="flex items-center justify-between gap-2 rounded-2xl border border-white/8 bg-[#121A2D] p-3"
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#FF6B35]/20 font-display text-xs font-bold text-[#FF9970]">
                          {p.display_name.slice(0, 1).toUpperCase()}
                        </div>
                        <div className="min-w-0">
                          <div className="flex items-center gap-1 text-xs font-semibold text-white">
                            <span className="truncate">{p.display_name}</span>
                            {p.is_host && <Crown className="h-3 w-3 text-amber-400" />}
                          </div>
                          <div className="text-[10px] text-slate-400">
                            {p.diet} • {p.is_self && p.allergens.length ? `blocks ${p.allergens.join(', ')}` : `${p.allergen_count} allergen rule(s)`}
                          </div>
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <div className="font-display text-xs font-bold text-white">₹{p.estimated_total}</div>
                        <div className={`text-[10px] font-medium ${p.is_ready ? 'text-emerald-400' : 'text-slate-500'}`}>
                          {p.is_ready ? 'Ready' : 'Picking'}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>

                {/* Add dish + Ready toggle */}
                {activeRoom.status === 'OPEN' && (
                  <div className="flex flex-wrap gap-2">
                    <form onSubmit={handleAddItem} className="flex flex-1 gap-2 min-w-[220px]">
                      <input
                        value={dishInput}
                        onChange={(e) => setDishInput(e.target.value)}
                        placeholder="Add dish by ID (e.g. D0001)"
                        className="flex-1 rounded-xl border border-white/12 bg-[#0A0F1C] px-3 py-2 text-xs text-white uppercase focus:border-[#FF6B35] focus:outline-none"
                      />
                      <button className="rounded-xl bg-white/10 px-3.5 py-2 text-xs font-semibold text-white hover:bg-white/15 cursor-pointer">
                        Add Item
                      </button>
                    </form>
                    <button
                      onClick={toggleReady}
                      className={`inline-flex items-center gap-1.5 rounded-xl border px-4 py-2 text-xs font-semibold transition cursor-pointer ${
                        myPart?.is_ready
                          ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                          : 'border-white/12 bg-white/5 text-slate-200 hover:bg-white/10'
                      }`}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {myPart?.is_ready ? 'Marked Ready' : 'Mark Ready'}
                    </button>
                  </div>
                )}

                {/* Shared Cart */}
                <div className="space-y-2">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Shared Cart ({activeRoom.items.length} line item(s))
                  </div>
                  {activeRoom.items.length === 0 ? (
                    <div className="rounded-2xl border border-dashed border-white/12 py-6 text-center text-xs text-slate-500">
                      Cart is empty — click “Ask Genie to Build Group Meal” or add a dish ID.
                    </div>
                  ) : (
                    activeRoom.items.map((item) => (
                      <div key={item.id} className="flex items-center gap-3 rounded-xl border border-white/8 bg-[#0E1525] p-2.5">
                        <DishImage dishId={item.dish_id} alt={item.dish_name} className="h-11 w-11 shrink-0 rounded-lg" />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5">
                            <DietBadge vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                            <span className="truncate text-xs font-semibold text-white">{item.dish_name}</span>
                          </div>
                          <div className="text-[10px] text-slate-400">For {item.participant_name} • ₹{item.unit_price} each</div>
                        </div>
                        {item.is_mine && activeRoom.status === 'OPEN' ? (
                          <div className="inline-flex items-center rounded-lg border border-white/10 bg-[#0A0F1C]">
                            <button onClick={() => handleUpdateQty(item.id, item.quantity - 1)} className="p-1 text-slate-300 cursor-pointer"><Minus className="h-3 w-3" /></button>
                            <span className="w-5 text-center text-xs font-bold text-white">{item.quantity}</span>
                            <button onClick={() => handleUpdateQty(item.id, item.quantity + 1)} className="p-1 text-slate-300 cursor-pointer"><Plus className="h-3 w-3" /></button>
                          </div>
                        ) : (
                          <span className="text-xs text-slate-400">×{item.quantity}</span>
                        )}
                        <span className="w-14 text-right font-display text-xs font-bold text-white">₹{item.line_total}</span>
                      </div>
                    ))
                  )}
                </div>

                {/* Totals + Host checkout */}
                <div className="rounded-2xl border border-white/8 bg-[#0A0F1C] p-4 space-y-2 text-xs">
                  <div className="flex justify-between text-slate-400"><span>Subtotal</span><span className="text-slate-200">₹{activeRoom.subtotal}</span></div>
                  <div className="flex justify-between text-slate-400"><span>Shared Delivery Fee</span><span className="text-slate-200">{activeRoom.delivery_fee === 0 ? 'FREE' : `₹${activeRoom.delivery_fee}`}</span></div>
                  <div className="flex justify-between border-t border-white/8 pt-2 text-sm font-bold text-white">
                    <span>Group Total</span><span className="text-[#FF8C5A]">₹{activeRoom.total_amount}</span>
                  </div>
                  <div className="text-[11px] text-slate-400">
                    Remaining budget: ₹{activeRoom.remaining_budget} • Bill-split shares sum exactly to ₹{activeRoom.total_amount}.
                  </div>
                </div>

                {activeRoom.status === 'OPEN' && activeRoom.is_host && activeRoom.items.length > 0 && (
                  !previewInfo ? (
                    <button
                      onClick={handlePreview}
                      className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF514A] py-2.5 text-xs font-semibold text-white hover:brightness-110 cursor-pointer"
                    >
                      <ShieldCheck className="h-4 w-4" /> Host: Validate & Preview Group Order
                    </button>
                  ) : (
                    <div className="rounded-2xl border border-[#FF6B35]/35 bg-[#FF6B35]/10 p-4 space-y-3">
                      <div className="text-xs font-semibold text-white">
                        Confirm group order for ₹{previewInfo.total_amount}
                      </div>
                      {previewInfo.requires_high_value_confirm && (
                        <label className="flex items-center gap-2 text-xs text-amber-200 cursor-pointer">
                          <input type="checkbox" checked={hvAck} onChange={(e) => setHvAck(e.target.checked)} className="accent-[#FF6B35]" />
                          I explicitly confirm this high-value group order (&gt; ₹2,000).
                        </label>
                      )}
                      <button
                        disabled={previewInfo.requires_high_value_confirm && !hvAck}
                        onClick={handlePlace}
                        className="w-full rounded-xl bg-[#FF6B35] py-2.5 text-xs font-semibold text-white hover:brightness-110 disabled:opacity-40 cursor-pointer"
                      >
                        Confirm & Place Group Order
                      </button>
                    </div>
                  )
                )}

                {activeRoom.status === 'PLACED' && activeRoom.order_id && (
                  <div className="rounded-2xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-xs text-emerald-200">
                    Group order placed! Order ID: <strong className="font-mono">{activeRoom.order_id}</strong>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
