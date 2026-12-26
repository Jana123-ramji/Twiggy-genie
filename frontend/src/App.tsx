import React, { useEffect, useState } from 'react';
import {
  Compass,
  Dna,
  LogOut,
  Menu,
  MessageSquare,
  Mic,
  PanelLeftClose,
  Plus,
  ReceiptText,
  Settings,
  ShoppingBag,
  Sparkles,
  Trash2,
  Users,
  Wand2,
  X,
} from 'lucide-react';
import { AnimatePresence, motion } from 'framer-motion';
import { api, getStoredToken, setStoredToken, streamGenieChat } from './services/api';
import type {
  Cart,
  ChatArtifacts,
  ChatMessage,
  ConversationSummary,
  LLMStatusInfo,
  Order,
  OrderPreview,
  ToolTrace,
  UserProfile,
} from './types';
import { BrandLogo } from './components/Badges';
import { CartPanel } from './components/CartPanel';
import { ChatWorkspace } from './components/ChatWorkspace';
import { VoiceOrderModal } from './components/VoiceOrderModal';
import { AuthPage } from './pages/AuthPage';
import { ExplorePage } from './pages/ExplorePage';
import { FoodDnaPage } from './pages/FoodDnaPage';
import { GroupOrderPage } from './pages/GroupOrderPage';
import { MealBuilderPage } from './pages/MealBuilderPage';
import { OrdersPage } from './pages/OrdersPage';
import { ProfilePage } from './pages/ProfilePage';

type ViewKey = 'chat' | 'explore' | 'orders' | 'profile' | 'meal-builder' | 'groups' | 'food-dna';

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [booting, setBooting] = useState(true);
  const [view, setView] = useState<ViewKey>('chat');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileMenu, setMobileMenu] = useState(false);
  const [mobileCart, setMobileCart] = useState(false);

  const [llmStatus, setLlmStatus] = useState<LLMStatusInfo | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [statusHint, setStatusHint] = useState('');
  const [liveTraces, setLiveTraces] = useState<ToolTrace[]>([]);
  const [activePreview, setActivePreview] = useState<OrderPreview | null>(null);
  const [placingOrder, setPlacingOrder] = useState(false);
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [speakEnabled, setSpeakEnabled] = useState(false);
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const showToast = (type: 'ok' | 'err', text: string) => {
    setToast({ type, text });
    window.setTimeout(() => setToast((t) => (t?.text === text ? null : t)), 3600);
  };

  const hydrateUserData = async () => {
    try {
      const [c, o, convs, st] = await Promise.all([
        api.getCart(),
        api.listOrders(),
        api.listConversations(),
        api.getLLMStatus(),
      ]);
      setCart(c);
      setOrders(o);
      setConversations(convs);
      setLlmStatus(st);
    } catch {
      /* ignore transient fetch errors */
    }
  };

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setBooting(false);
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
        const params = new URLSearchParams(window.location.search);
        if (params.get('group')) setView('groups');
        return hydrateUserData();
      })
      .catch(() => setStoredToken(null))
      .finally(() => setBooting(false));
  }, []);

  const handleAuthenticated = async (u: UserProfile) => {
    setUser(u);
    setView('chat');
    await hydrateUserData();
  };

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    setCart(null);
    setOrders([]);
    setConversations([]);
    setMessages([]);
    setActiveConvId(null);
    setActivePreview(null);
  };

  const startNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setActivePreview(null);
    setLiveTraces([]);
    setView('chat');
    setMobileMenu(false);
  };

  const loadConversation = async (id: string) => {
    try {
      const detail = await api.getConversation(id);
      setActiveConvId(detail.id);
      setMessages(
        detail.messages.map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content,
          tool_calls: (m.metadata_json?.tool_calls as ToolTrace[]) || [],
          artifacts: (m.metadata_json?.artifacts as ChatArtifacts) || undefined,
          created_at: m.created_at,
        }))
      );
      setView('chat');
      setMobileMenu(false);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Failed to load chat.');
    }
  };

  const deleteConv = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await api.deleteConversation(id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeConvId === id) startNewChat();
    } catch {
      showToast('err', 'Could not delete conversation.');
    }
  };

  const handleSendChat = async (text: string) => {
    const userMsg: ChatMessage = { id: `u_${Date.now()}`, role: 'user', content: text };
    setMessages((prev) => [...prev, userMsg]);
    setStreaming(true);
    setStatusHint('Genie is connecting to MCP tools…');
    setLiveTraces([]);

    let streamedText = '';
    const tracesAcc: ToolTrace[] = [];
    let artifactsAcc: ChatArtifacts = {};
    const assistantId = `a_${Date.now()}`;

    await streamGenieChat(text, activeConvId, {
      onConversation: (id) => {
        setActiveConvId(id);
      },
      onStatus: (msg) => setStatusHint(msg),
      onToolTrace: (t) => {
        tracesAcc.push(t);
        setLiveTraces([...tracesAcc]);
      },
      onArtifacts: (art) => {
        artifactsAcc = { ...artifactsAcc, ...art };
        if (art.cart) setCart(art.cart);
        if (art.order_preview) setActivePreview(art.order_preview);
        if (art.order) {
          setOrders((prev) => {
            const exists = prev.some((o) => o.id === art.order!.id);
            return exists ? prev.map((o) => (o.id === art.order!.id ? art.order! : o)) : [art.order!, ...prev];
          });
        }
      },
      onToken: (chunk) => {
        streamedText += chunk;
        setMessages((prev) => {
          const exists = prev.some((m) => m.id === assistantId);
          if (exists) {
            return prev.map((m) => (m.id === assistantId ? { ...m, content: streamedText } : m));
          }
          return [
            ...prev,
            {
              id: assistantId,
              role: 'assistant',
              content: streamedText,
              tool_calls: [...tracesAcc],
              artifacts: artifactsAcc,
            },
          ];
        });
      },
      onDone: (payload) => {
        setMessages((prev) => {
          const exists = prev.some((m) => m.id === assistantId);
          const finalMsg: ChatMessage = {
            id: assistantId,
            role: 'assistant',
            content: payload.reply,
            tool_calls: payload.tool_calls,
            artifacts: payload.artifacts,
          };
          return exists ? prev.map((m) => (m.id === assistantId ? finalMsg : m)) : [...prev, finalMsg];
        });
        api.listConversations().then(setConversations).catch(() => {});
        api.getCart().then(setCart).catch(() => {});
        if (speakEnabled && typeof window !== 'undefined' && 'speechSynthesis' in window && payload.reply) {
          try {
            window.speechSynthesis.cancel();
            const utter = new SpeechSynthesisUtterance(payload.reply.slice(0, 320));
            window.speechSynthesis.speak(utter);
          } catch {
            /* ignore TTS failure */
          }
        }
      },
      onError: (err) => {
        setMessages((prev) => [
          ...prev,
          { id: assistantId, role: 'assistant', content: err.message, isError: true },
        ]);
      },
    });

    setStreaming(false);
    setStatusHint('');
    setLiveTraces([]);
  };

  const handleAddToCart = async (dishId: string) => {
    try {
      const updated = await api.addToCart(dishId, 1, false);
      setCart(updated);
      setActivePreview(null);
      showToast('ok', 'Added to your cart.');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Could not add item.';
      if (msg.toLowerCase().includes('already contains items')) {
        if (window.confirm(`${msg}\n\nReplace cart with this restaurant?`)) {
          const replaced = await api.addToCart(dishId, 1, true);
          setCart(replaced);
          setActivePreview(null);
          showToast('ok', 'Cart switched to the new restaurant.');
        }
        return;
      }
      showToast('err', msg);
    }
  };

  const handleUpdateQty = async (dishId: string, qty: number) => {
    try {
      const updated = await api.updateCartItem(dishId, qty);
      setCart(updated);
      setActivePreview(null);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Update failed.');
    }
  };

  const handleRemoveItem = async (dishId: string) => {
    try {
      const updated = await api.removeCartItem(dishId);
      setCart(updated);
      setActivePreview(null);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Remove failed.');
    }
  };

  const handleClearCart = async () => {
    try {
      const updated = await api.clearCart();
      setCart(updated);
      setActivePreview(null);
    } catch {
      showToast('err', 'Failed to clear cart.');
    }
  };

  const handlePreviewOrder = async () => {
    try {
      const preview = await api.previewOrder();
      setActivePreview(preview);
      setView('chat');
      setMobileCart(false);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Cannot preview order.');
    }
  };

  const handleConfirmOrder = async (confirmationId: string, confirmHighValue: boolean) => {
    setPlacingOrder(true);
    try {
      const placed = await api.placeOrder(confirmationId, confirmHighValue);
      setActivePreview(null);
      setOrders((prev) => [placed, ...prev]);
      const freshCart = await api.getCart();
      setCart(freshCart);
      setMessages((prev) => [
        ...prev,
        {
          id: `ord_${Date.now()}`,
          role: 'assistant',
          content: `Your order ${placed.id} from ${placed.restaurant_name} has been placed! Tracking live updates below.`,
          artifacts: { order: placed },
        },
      ]);
      showToast('ok', `Order ${placed.id} placed!`);
      setView('chat');
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Order confirmation failed.');
    } finally {
      setPlacingOrder(false);
    }
  };

  const handleCancelOrder = async (orderId: string) => {
    try {
      const updated = await api.cancelOrder(orderId, 'Cancelled by user');
      setOrders((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
      showToast('ok', `Order ${orderId} cancelled.`);
    } catch (err) {
      showToast('err', err instanceof Error ? err.message : 'Could not cancel order.');
    }
  };

  if (booting) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#090D16] text-slate-300">
        <div className="flex items-center gap-3">
          <Sparkles className="h-5 w-5 animate-pulse text-[#FF6B35]" />
          <span className="font-display text-sm font-medium">Loading Twiggy Genie…</span>
        </div>
      </div>
    );
  }

  if (!user) {
    return <AuthPage onAuthenticated={handleAuthenticated} />;
  }

  const navItems: Array<{ key: ViewKey; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { key: 'chat', label: 'Genie AI', icon: Sparkles },
    { key: 'explore', label: 'Explore', icon: Compass },
    { key: 'orders', label: 'My Orders', icon: ReceiptText },
    { key: 'profile', label: 'Preferences', icon: Settings },
  ];

  const experienceItems: Array<{ key: ViewKey | 'voice'; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { key: 'meal-builder', label: 'Smart Meal Builder', icon: Wand2 },
    { key: 'voice', label: 'Voice Order', icon: Mic },
    { key: 'groups', label: 'Group Order', icon: Users },
    { key: 'food-dna', label: 'Food DNA', icon: Dna },
  ];

  const SidebarContent = (compact: boolean) => (
    <div className="flex h-full flex-col bg-[#0B101D] border-r border-white/8">
      <div className="flex items-center justify-between px-4 py-4">
        <BrandLogo compact={compact} />
        <button
          onClick={() => (mobileMenu ? setMobileMenu(false) : setSidebarOpen((o) => !o))}
          className="hidden lg:flex rounded-lg p-1.5 text-slate-400 hover:bg-white/8 hover:text-white cursor-pointer"
          title={compact ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {compact ? <Menu className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        </button>
      </div>

      <div className="px-3">
        <button
          onClick={startNewChat}
          className={`flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#FF6B35] to-[#FF514A] py-2.5 text-xs font-semibold text-white shadow-lg shadow-[#FF6B35]/20 transition hover:brightness-110 cursor-pointer ${
            compact ? 'px-0' : 'px-3'
          }`}
          title="New conversation"
        >
          <Plus className="h-4 w-4" />
          {!compact && <span>New Conversation</span>}
        </button>
      </div>

      <nav className="mt-4 space-y-1 px-3">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = view === item.key;
          return (
            <button
              key={item.key}
              onClick={() => {
                setView(item.key);
                setMobileMenu(false);
              }}
              className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-xs font-medium transition cursor-pointer ${
                active
                  ? 'bg-[#FF6B35]/15 text-[#FF9970] border border-[#FF6B35]/25'
                  : 'text-slate-400 border border-transparent hover:bg-white/5 hover:text-white'
              } ${compact ? 'justify-center' : ''}`}
              title={item.label}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!compact && <span>{item.label}</span>}
              {!compact && item.key === 'orders' && orders.length > 0 && (
                <span className="ml-auto rounded-full bg-white/10 px-1.5 py-0.5 text-[10px] text-slate-300">
                  {orders.length}
                </span>
              )}
            </button>
          );
        })}

        {!compact && (
          <div className="pt-3 pb-1 px-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
            Genie Experiences
          </div>
        )}
        {experienceItems.map((item) => {
          const Icon = item.icon;
          const active = item.key !== 'voice' && view === item.key;
          return (
            <button
              key={item.key}
              onClick={() => {
                if (item.key === 'voice') {
                  setView('chat');
                  setVoiceOpen(true);
                } else {
                  setView(item.key);
                }
                setMobileMenu(false);
              }}
              className={`flex w-full items-center gap-3 rounded-xl px-3 py-2 text-xs font-medium transition cursor-pointer ${
                active
                  ? 'bg-[#FF6B35]/15 text-[#FF9970] border border-[#FF6B35]/25'
                  : 'text-slate-400 border border-transparent hover:bg-white/5 hover:text-white'
              } ${compact ? 'justify-center' : ''}`}
              title={item.label}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!compact && <span>{item.label}</span>}
            </button>
          );
        })}
      </nav>

      {!compact && (
        <div className="mt-5 flex-1 overflow-y-auto px-3">
          <div className="px-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
            Recent Chats
          </div>
          <div className="mt-2 space-y-1">
            {conversations.length === 0 ? (
              <div className="px-2 py-2 text-[11px] text-slate-500">No conversations yet</div>
            ) : (
              conversations.map((c) => (
                <div
                  key={c.id}
                  onClick={() => loadConversation(c.id)}
                  className={`group flex items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-xs transition cursor-pointer ${
                    activeConvId === c.id
                      ? 'bg-white/8 text-white'
                      : 'text-slate-400 hover:bg-white/5 hover:text-slate-200'
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <MessageSquare className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                    <span className="truncate">{c.title}</span>
                  </div>
                  <button
                    onClick={(e) => deleteConv(c.id, e)}
                    className="opacity-0 group-hover:opacity-100 text-slate-500 hover:text-rose-400 cursor-pointer"
                    title="Delete"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Account footer */}
      <div className="mt-auto border-t border-white/8 p-3">
        <div className={`flex items-center gap-2.5 rounded-xl bg-white/4 p-2 ${compact ? 'justify-center' : ''}`}>
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#FF6B35]/20 font-display text-xs font-bold text-[#FF9970]">
            {user.name.slice(0, 1).toUpperCase()}
          </div>
          {!compact && (
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-semibold text-white">{user.name}</div>
              <div className="truncate text-[10px] text-slate-400">
                {user.city} • {user.diet}
              </div>
            </div>
          )}
          {!compact && (
            <button
              onClick={handleLogout}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-rose-400 cursor-pointer"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-[#090D16] text-slate-100">
      {/* Desktop sidebar */}
      <div className={`hidden lg:block shrink-0 transition-all duration-200 ${sidebarOpen ? 'w-64' : 'w-[72px]'}`}>
        {SidebarContent(!sidebarOpen)}
      </div>

      {/* Mobile sidebar drawer */}
      <AnimatePresence>
        {mobileMenu && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex lg:hidden bg-black/60 backdrop-blur-sm"
            onClick={() => setMobileMenu(false)}
          >
            <motion.div
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              className="w-64 h-full"
              onClick={(e) => e.stopPropagation()}
            >
              {SidebarContent(false)}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Main center workspace */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile top header */}
        <header className="flex items-center justify-between border-b border-white/8 bg-[#0B101D] px-4 py-3 lg:hidden">
          <button
            onClick={() => setMobileMenu(true)}
            className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10"
          >
            <Menu className="h-5 w-5" />
          </button>
          <BrandLogo />
          <button
            onClick={() => setMobileCart(true)}
            className="relative rounded-lg p-1.5 text-slate-300 hover:bg-white/10"
          >
            <ShoppingBag className="h-5 w-5" />
            {cart && cart.item_count > 0 && (
              <span className="absolute -right-0.5 -top-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-[#FF6B35] text-[10px] font-bold text-white">
                {cart.item_count}
              </span>
            )}
          </button>
        </header>

        <main className="min-h-0 flex-1">
          {view === 'chat' && (
            <ChatWorkspace
              user={user}
              llmStatus={llmStatus}
              messages={messages}
              streaming={streaming}
              statusHint={statusHint}
              liveTraces={liveTraces}
              activePreview={activePreview}
              placingOrder={placingOrder}
              onSend={handleSendChat}
              onAddToCart={handleAddToCart}
              onConfirmOrder={handleConfirmOrder}
              onDismissPreview={() => setActivePreview(null)}
              onCancelOrder={handleCancelOrder}
              onGoExplore={() => setView('explore')}
              onOpenVoice={() => setVoiceOpen(true)}
              onNavigateExperience={(target) => setView(target)}
            />
          )}
          {view === 'explore' && <ExplorePage user={user} onAddToCart={handleAddToCart} />}
          {view === 'meal-builder' && (
            <MealBuilderPage user={user} onCartUpdated={(c) => setCart(c)} onToast={showToast} />
          )}
          {view === 'food-dna' && (
            <FoodDnaPage onAddToCart={handleAddToCart} onCartUpdated={(c) => setCart(c)} onToast={showToast} />
          )}
          {view === 'groups' && (
            <GroupOrderPage
              user={user}
              onOrderPlaced={(o) => {
                setOrders((prev) => [o, ...prev]);
                setView('orders');
              }}
              onToast={showToast}
            />
          )}
          {view === 'orders' && (
            <OrdersPage orders={orders} onOrdersChange={setOrders} onCancelOrder={handleCancelOrder} />
          )}
          {view === 'profile' && <ProfilePage user={user} onSaved={(u) => setUser(u)} />}
        </main>
      </div>

      <VoiceOrderModal
        open={voiceOpen}
        onClose={() => setVoiceOpen(false)}
        speakEnabled={speakEnabled}
        onToggleSpeak={() => setSpeakEnabled((s) => !s)}
        onSubmitTranscript={(text) => {
          setView('chat');
          handleSendChat(text);
        }}
      />

      {/* Desktop persistent Live Cart panel */}
      <div className="hidden xl:block w-80 shrink-0">
        <CartPanel
          cart={cart}
          loading={placingOrder}
          onUpdateQty={handleUpdateQty}
          onRemove={handleRemoveItem}
          onClear={handleClearCart}
          onPreview={handlePreviewOrder}
        />
      </div>

      {/* Mobile/tablet cart drawer */}
      <AnimatePresence>
        {mobileCart && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex justify-end xl:hidden bg-black/60 backdrop-blur-sm"
            onClick={() => setMobileCart(false)}
          >
            <motion.div
              initial={{ x: 320 }}
              animate={{ x: 0 }}
              exit={{ x: 320 }}
              className="relative h-full w-80 max-w-[90vw]"
              onClick={(e) => e.stopPropagation()}
            >
              <button
                onClick={() => setMobileCart(false)}
                className="absolute right-3 top-3 z-10 rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
              <CartPanel
                cart={cart}
                loading={placingOrder}
                onUpdateQty={handleUpdateQty}
                onRemove={handleRemoveItem}
                onClear={handleClearCart}
                onPreview={handlePreviewOrder}
              />
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Toast notification */}
      <AnimatePresence>
        {toast && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 20 }}
            className={`fixed bottom-5 right-5 z-[60] rounded-xl px-4 py-2.5 text-xs font-semibold shadow-2xl ${
              toast.type === 'ok'
                ? 'bg-emerald-600 text-white'
                : 'bg-rose-600 text-white'
            }`}
          >
            {toast.text}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

export default App;
