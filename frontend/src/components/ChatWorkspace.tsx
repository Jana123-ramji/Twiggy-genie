import React, { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Dna,
  Flame,
  Mic,
  Navigation,
  Plus,
  Send,
  ShieldCheck,
  Sparkles,
  Star,
  Users,
  Wand2,
  Wrench,
  Zap,
} from 'lucide-react';
import type {
  ChatMessage,
  Dish,
  LLMStatusInfo,
  Order,
  OrderPreview,
  Restaurant,
  ToolTrace,
  UserProfile,
} from '../types';
import { DishImage } from './DishImage';
import { RestaurantImage } from './RestaurantImage';
import { AllergenTags, DietBadge, SpiceMeter } from './Badges';
import { OrderPreviewCard } from './OrderPreviewCard';
import { OrderTrackerCard } from './OrderTrackerCard';

const SUGGESTED_PROMPTS = [
  {
    title: 'Spicy veg under ₹300',
    prompt: 'Order something spicy under ₹300 that arrives in 30 minutes. No peanuts. I am vegetarian.',
    icon: Flame,
    tag: 'Budget + ETA',
  },
  {
    title: 'Light Jain meal',
    prompt: 'Show me Jain-friendly meals under ₹350 nearby.',
    icon: ShieldCheck,
    tag: 'Diet Safe',
  },
  {
    title: 'Arriving fast',
    prompt: 'Find food arriving in 30 minutes with a great rating.',
    icon: Zap,
    tag: 'Express',
  },
  {
    title: 'Order my usual meal',
    prompt: 'Order my usual meal from my previous orders.',
    icon: Sparkles,
    tag: 'Memory',
  },
];

function ToolTraceAccordion({ traces }: { traces: ToolTrace[] }) {
  const [open, setOpen] = useState(false);
  if (!traces.length) return null;

  return (
    <div className="mt-2.5">
      <button
        onClick={() => setOpen((o) => !o)}
        className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/4 px-2.5 py-1 text-[11px] font-medium text-slate-300 transition hover:bg-white/8 cursor-pointer"
      >
        <Wrench className="h-3 w-3 text-[#FF8C5A]" />
        <span>
          {traces.length} MCP tool call{traces.length > 1 ? 's' : ''}
        </span>
        {open ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="mt-2 overflow-hidden space-y-1.5"
          >
            {traces.map((t, idx) => (
              <div
                key={`${t.tool}-${idx}`}
                className="flex items-start justify-between gap-3 rounded-xl border border-white/8 bg-[#0A0F1C] px-3 py-2 text-[11px]"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    {t.ok ? (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                    ) : (
                      <AlertCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
                    )}
                    <span className="font-mono font-semibold text-[#FF9970]">{t.tool}</span>
                    <span className="text-slate-500">• {t.latency_ms}ms</span>
                  </div>
                  <div className="mt-0.5 text-slate-300">{t.summary}</div>
                </div>
              </div>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function InlineDishGrid({
  dishes,
  cuisine,
  onAddToCart,
}: {
  dishes: Dish[];
  cuisine?: string;
  onAddToCart: (dishId: string) => void;
}) {
  if (!dishes.length) return null;
  return (
    <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
      {dishes.slice(0, 6).map((d) => (
        <div
          key={d.id}
          className="group flex gap-3 rounded-xl border border-white/10 bg-[#0F1627] p-2.5 transition hover:border-[#FF6B35]/35"
        >
          <DishImage
            dishId={d.id}
            alt={d.name}
            className="h-16 w-16 shrink-0 rounded-lg"
          />
          <div className="flex min-w-0 flex-1 flex-col justify-between">
            <div>
              <div className="flex items-center gap-1.5">
                <DietBadge vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                <span className="truncate text-xs font-semibold text-white">{d.name}</span>
              </div>
              <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                <SpiceMeter level={d.spice_level} />
                <span>•</span>
                <span className="inline-flex items-center gap-0.5">
                  <Clock className="h-3 w-3" />
                  {d.eta_minutes ? `${d.eta_minutes}m` : `${d.prep_minutes}m prep`}
                </span>
              </div>
              <div className="mt-1">
                <AllergenTags allergens={d.allergens} />
              </div>
            </div>
            <div className="mt-2 flex items-center justify-between">
              <span className="text-xs font-bold text-white">₹{d.price}</span>
              <button
                onClick={() => onAddToCart(d.id)}
                className="inline-flex items-center gap-1 rounded-lg bg-[#FF6B35]/15 px-2.5 py-1 text-[11px] font-semibold text-[#FF8C5A] border border-[#FF6B35]/30 transition hover:bg-[#FF6B35] hover:text-white cursor-pointer"
              >
                <Plus className="h-3 w-3" /> Add
              </button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

function InlineRestaurantCards({
  restaurants,
  onAddToCart,
}: {
  restaurants: Restaurant[];
  onAddToCart: (dishId: string) => void;
}) {
  if (!restaurants.length) return null;
  return (
    <div className="mt-3 space-y-2.5">
      {restaurants.slice(0, 4).map((r) => (
        <div
          key={r.id}
          className="rounded-xl border border-white/10 bg-[#121A2D]/85 p-3.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <RestaurantImage
                restaurantId={r.id}
                restaurantName={r.name}
                city={r.city}
                className="h-12 w-16 shrink-0 rounded-lg border border-white/10"
              />
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="truncate font-display text-sm font-semibold text-white">{r.name}</span>
                  <span className="inline-flex shrink-0 items-center gap-0.5 rounded-md bg-emerald-500/15 px-1.5 py-0.5 text-[11px] font-semibold text-emerald-300">
                    <Star className="h-3 w-3 fill-emerald-300" />
                    {r.rating}
                  </span>
                </div>
                <div className="text-[11px] text-slate-400">
                  {r.cuisine} • {r.city}
                  {r.eta_minutes ? ` • ~${r.eta_minutes} min ETA` : ''}
                </div>
              </div>
            </div>
          </div>
          {r.matching_dishes.length > 0 && (
            <InlineDishGrid dishes={r.matching_dishes} cuisine={r.cuisine} onAddToCart={onAddToCart} />
          )}
        </div>
      ))}
    </div>
  );
}

export function ChatWorkspace({
  user,
  llmStatus,
  messages,
  streaming,
  statusHint,
  liveTraces,
  activePreview,
  placingOrder,
  onSend,
  onAddToCart,
  onConfirmOrder,
  onDismissPreview,
  onCancelOrder,
  onGoExplore,
  onOpenVoice,
  onNavigateExperience,
}: {
  user: UserProfile;
  llmStatus: LLMStatusInfo | null;
  messages: ChatMessage[];
  streaming: boolean;
  statusHint: string;
  liveTraces: ToolTrace[];
  activePreview: OrderPreview | null;
  placingOrder: boolean;
  onSend: (text: string) => void;
  onAddToCart: (dishId: string) => void;
  onConfirmOrder: (confirmationId: string, confirmHighValue: boolean) => void;
  onDismissPreview: () => void;
  onCancelOrder: (orderId: string) => void;
  onGoExplore: () => void;
  onOpenVoice?: () => void;
  onNavigateExperience?: (target: 'meal-builder' | 'groups' | 'orders' | 'food-dna') => void;
}) {
  const [input, setInput] = useState('');
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streaming, activePreview, liveTraces]);

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || streaming) return;
    setInput('');
    onSend(trimmed);
  };

  return (
    <div className="flex h-full flex-col">
      {/* LLM configuration notice (honest banner when no API key is set) */}
      {llmStatus && !llmStatus.configured && (
        <div className="mx-4 mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200 sm:mx-6">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              <strong>Genie LLM key not configured</strong> ({llmStatus.message}). Set it in <code className="rounded bg-black/30 px-1 py-0.5">.env</code> for live AI chat — Explore, Cart, Checkout & <code className="rounded bg-black/30 px-1 py-0.5">/mcp</code> are fully live right now.
            </span>
          </div>
          <button
            onClick={onGoExplore}
            className="rounded-lg bg-amber-500/20 px-3 py-1 font-semibold text-amber-200 hover:bg-amber-500/30 cursor-pointer"
          >
            Explore Menus
          </button>
        </div>
      )}

      {/* Messages area */}
      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-8">
        <div className="mx-auto max-w-3xl space-y-5">
          {messages.length === 0 ? (
            <motion.div
              initial={{ opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45 }}
              className="py-8 sm:py-12"
            >
              <div className="inline-flex items-center gap-1.5 rounded-full border border-[#FF6B35]/30 bg-[#FF6B35]/10 px-3 py-1 text-[11px] font-semibold text-[#FF9970]">
                <Sparkles className="h-3.5 w-3.5" />
                Powered by Official MCP Server • {user.city}
              </div>
              <h1 className="mt-4 font-display text-3xl font-bold tracking-tight text-white sm:text-4xl">
                Good food starts with a good idea.
                <span className="block bg-gradient-to-r from-[#FF6B35] to-[#FFB085] bg-clip-text text-transparent">
                  What are you craving today, {user.name.split(' ')[0]}?
                </span>
              </h1>
              <p className="mt-3 max-w-xl text-sm leading-relaxed text-slate-400">
                I remember your <strong className="text-slate-200">{user.diet}</strong> preference
                {user.allergens.length > 0 ? (
                  <>
                    {' '}and strictly block <strong className="text-slate-200">{user.allergens.join(', ')}</strong>
                  </>
                ) : null}
                . Every order goes through verified MCP tools and waits for your explicit confirmation.
              </p>

              <div className="mt-8 grid gap-3 sm:grid-cols-2">
                {SUGGESTED_PROMPTS.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.title}
                      onClick={() => onSend(item.prompt)}
                      className="group flex flex-col items-start rounded-2xl border border-white/10 bg-[#101829]/85 p-4 text-left transition hover:-translate-y-0.5 hover:border-[#FF6B35]/40 hover:bg-[#141F35] cursor-pointer"
                    >
                      <div className="flex w-full items-center justify-between">
                        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#FF6B35]/12 text-[#FF8C5A] transition group-hover:bg-[#FF6B35] group-hover:text-white">
                          <Icon className="h-4 w-4" />
                        </div>
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                          {item.tag}
                        </span>
                      </div>
                      <div className="mt-3 font-display text-sm font-semibold text-white">
                        {item.title}
                      </div>
                      <div className="mt-1 text-xs leading-relaxed text-slate-400">
                        {item.prompt}
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Genie Experiences discovery strip */}
              {onNavigateExperience && (
                <div className="mt-6">
                  <div className="mb-2.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                    Genie Experiences
                  </div>
                  <div className="grid gap-2.5 grid-cols-2 sm:grid-cols-5">
                    <button
                      onClick={() => onNavigateExperience('meal-builder')}
                      className="flex flex-col items-start rounded-xl border border-white/10 bg-[#101829] p-3 text-left transition hover:border-[#FF6B35]/45 cursor-pointer"
                    >
                      <Wand2 className="h-4 w-4 text-[#FF8C5A]" />
                      <span className="mt-2 text-xs font-semibold text-white">Meal Builder</span>
                      <span className="text-[10px] text-slate-400">Budget combos</span>
                    </button>
                    <button
                      onClick={() => onOpenVoice?.()}
                      className="flex flex-col items-start rounded-xl border border-white/10 bg-[#101829] p-3 text-left transition hover:border-[#FF6B35]/45 cursor-pointer"
                    >
                      <Mic className="h-4 w-4 text-[#FF8C5A]" />
                      <span className="mt-2 text-xs font-semibold text-white">Voice Order</span>
                      <span className="text-[10px] text-slate-400">EN / Hinglish</span>
                    </button>
                    <button
                      onClick={() => onNavigateExperience('groups')}
                      className="flex flex-col items-start rounded-xl border border-white/10 bg-[#101829] p-3 text-left transition hover:border-[#FF6B35]/45 cursor-pointer"
                    >
                      <Users className="h-4 w-4 text-[#FF8C5A]" />
                      <span className="mt-2 text-xs font-semibold text-white">Group Order</span>
                      <span className="text-[10px] text-slate-400">Shared room</span>
                    </button>
                    <button
                      onClick={() => onNavigateExperience('orders')}
                      className="flex flex-col items-start rounded-xl border border-white/10 bg-[#101829] p-3 text-left transition hover:border-[#FF6B35]/45 cursor-pointer"
                    >
                      <Navigation className="h-4 w-4 text-[#FF8C5A]" />
                      <span className="mt-2 text-xs font-semibold text-white">Live Tracking</span>
                      <span className="text-[10px] text-slate-400">Route & ETA</span>
                    </button>
                    <button
                      onClick={() => onNavigateExperience('food-dna')}
                      className="flex flex-col items-start rounded-xl border border-white/10 bg-[#101829] p-3 text-left transition hover:border-[#FF6B35]/45 cursor-pointer col-span-2 sm:col-span-1"
                    >
                      <Dna className="h-4 w-4 text-[#FF8C5A]" />
                      <span className="mt-2 text-xs font-semibold text-white">Food DNA</span>
                      <span className="text-[10px] text-slate-400">Taste profile</span>
                    </button>
                  </div>
                </div>
              )}
            </motion.div>
          ) : (
            messages.map((msg) => (
              <motion.div
                key={msg.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {msg.role === 'user' ? (
                  <div className="max-w-[82%] rounded-2xl rounded-br-md bg-gradient-to-br from-[#FF6B35] to-[#E84D3D] px-4 py-3 text-sm font-medium text-white shadow-lg shadow-[#FF6B35]/15">
                    {msg.content}
                  </div>
                ) : (
                  <div className="flex max-w-[92%] gap-3">
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#FF6B35] to-[#FF3D68] text-white shadow-md shadow-[#FF6B35]/20">
                      <Sparkles className="h-4 w-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div
                        className={`rounded-2xl rounded-tl-md px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
                          msg.isError
                            ? 'border border-rose-500/30 bg-rose-500/10 text-rose-200'
                            : 'border border-white/10 bg-[#121A2D] text-slate-100'
                        }`}
                      >
                        {msg.content}
                      </div>
                      {msg.tool_calls && msg.tool_calls.length > 0 && (
                        <ToolTraceAccordion traces={msg.tool_calls} />
                      )}
                      {msg.artifacts?.restaurants && (
                        <InlineRestaurantCards
                          restaurants={msg.artifacts.restaurants}
                          onAddToCart={onAddToCart}
                        />
                      )}
                      {msg.artifacts?.menu && (
                        <InlineDishGrid
                          dishes={msg.artifacts.menu.dishes}
                          cuisine={msg.artifacts.menu.restaurant?.cuisine}
                          onAddToCart={onAddToCart}
                        />
                      )}
                      {msg.artifacts?.order && (
                        <div className="mt-3">
                          <OrderTrackerCard
                            order={msg.artifacts.order as Order}
                            onCancel={onCancelOrder}
                            compact
                          />
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </motion.div>
            ))
          )}

          {/* Typing / streaming status */}
          {streaming && (
            <div className="flex items-start gap-3">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#FF6B35] to-[#FF3D68] text-white">
                <Sparkles className="h-4 w-4 animate-pulse" />
              </div>
              <div className="rounded-2xl rounded-tl-md border border-white/10 bg-[#121A2D] px-4 py-3">
                <div className="flex items-center gap-2 text-xs text-slate-300">
                  <span className="flex gap-1">
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#FF6B35]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#FF8C5A] [animation-delay:150ms]" />
                    <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#FFB085] [animation-delay:300ms]" />
                  </span>
                  <span>{statusHint || 'Genie is thinking…'}</span>
                </div>
                {liveTraces.length > 0 && <ToolTraceAccordion traces={liveTraces} />}
              </div>
            </div>
          )}

          {/* Active confirmation preview card */}
          {activePreview && (
            <OrderPreviewCard
              preview={activePreview}
              submitting={placingOrder}
              onConfirm={onConfirmOrder}
              onDismiss={onDismissPreview}
            />
          )}

          <div ref={endRef} />
        </div>
      </div>

      {/* Prompt composer */}
      <div className="border-t border-white/8 bg-[#0B101D]/95 px-4 py-4 sm:px-8">
        <form onSubmit={handleSubmit} className="mx-auto max-w-3xl">
          <div className="flex items-center gap-2 rounded-2xl border border-white/12 bg-[#121A2D] p-2 shadow-xl shadow-black/30 focus-within:border-[#FF6B35]/50 transition">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask Genie — e.g. 'Something spicy under ₹300, no peanuts, arriving in 30 mins'"
              className="flex-1 bg-transparent px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none"
            />
            {onOpenVoice && (
              <button
                type="button"
                onClick={onOpenVoice}
                className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#FF6B35]/30 bg-[#FF6B35]/12 text-[#FF8C5A] transition hover:bg-[#FF6B35] hover:text-white cursor-pointer"
                title="Voice Order (English / Hinglish / Tanglish)"
              >
                <Mic className="h-4 w-4" />
              </button>
            )}
            <button
              type="submit"
              disabled={!input.trim() || streaming}
              className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#FF6B35] to-[#FF4A4A] text-white shadow-lg shadow-[#FF6B35]/25 transition hover:brightness-110 disabled:opacity-35 cursor-pointer"
              title="Send message"
            >
              <Send className="h-4 w-4" />
            </button>
          </div>
          <div className="mt-2 flex items-center justify-between px-1 text-[11px] text-slate-500">
            <span>Server-side guardrails protect your diet, allergies, and ₹2,000+ confirmations.</span>
            <span className="hidden sm:inline">MCP • Streamable HTTP</span>
          </div>
        </form>
      </div>
    </div>
  );
}
