import type {
  Cart,
  CatalogStats,
  ChatArtifacts,
  ConversationSummary,
  DishCatalogResponse,
  FoodDNAProfile,
  FoodDNARecommendation,
  GroupRoomView,
  LLMStatusInfo,
  MealBundle,
  MealBuilderItem,
  MenuResponse,
  Order,
  OrderPreview,
  RestaurantSearchResponse,
  ToolTrace,
  UserProfile,
} from '../types';

const TOKEN_KEY = 'twiggy_genie_token';

export const API_BASE = ((import.meta.env.VITE_API_BASE_URL as string | undefined) || '').replace(/\/+$/, '');

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const res = await fetch(apiUrl(path), { ...options, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || data.error || detail;
    } catch {
      /* ignore json parse error */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  // Meta & LLM status
  getOptions: () => request<{ cities: string[]; diets: string[]; allergens: string[] }>('/api/meta/options'),
  getLLMStatus: () => request<LLMStatusInfo>('/api/chat/status'),

  // Auth & Profile
  register: (body: {
    name: string;
    email: string;
    password: string;
    city: string;
    delivery_address?: string;
    diet: string;
    allergens: string[];
    default_budget?: number | null;
  }) => request<{ token: string; user: UserProfile }>('/api/auth/register', { method: 'POST', body: JSON.stringify(body) }),

  login: (body: { email: string; password: string }) =>
    request<{ token: string; user: UserProfile }>('/api/auth/login', { method: 'POST', body: JSON.stringify(body) }),

  me: () => request<UserProfile>('/api/auth/me'),

  updateProfile: (body: Partial<Pick<UserProfile, 'name' | 'city' | 'delivery_address' | 'lat' | 'lng' | 'diet' | 'allergens' | 'default_budget'>>) =>
    request<UserProfile>('/api/profile', { method: 'PATCH', body: JSON.stringify(body) }),

  // Restaurants & Menus
  searchRestaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== null) qs.set(k, String(v));
    });
    return request<RestaurantSearchResponse>(`/api/restaurants?${qs.toString()}`);
  },

  getMenu: (restaurantId: string, includeUnsafe = false) =>
    request<MenuResponse>(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu?include_unsafe=${includeUnsafe}`),

  getCatalogStats: () => request<CatalogStats>('/api/catalog/stats'),

  listDishes: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== null) qs.set(k, String(v));
    });
    return request<DishCatalogResponse>(`/api/dishes?${qs.toString()}`);
  },

  // Cart
  getCart: () => request<Cart>('/api/cart'),
  addToCart: (dish_id: string, quantity = 1, replace_cart = false) =>
    request<Cart>('/api/cart/items', { method: 'POST', body: JSON.stringify({ dish_id, quantity, replace_cart }) }),
  updateCartItem: (dishId: string, quantity: number) =>
    request<Cart>(`/api/cart/items/${encodeURIComponent(dishId)}`, { method: 'PATCH', body: JSON.stringify({ quantity }) }),
  removeCartItem: (dishId: string) =>
    request<Cart>(`/api/cart/items/${encodeURIComponent(dishId)}`, { method: 'DELETE' }),
  clearCart: () => request<Cart>('/api/cart', { method: 'DELETE' }),

  // Orders
  previewOrder: () => request<OrderPreview>('/api/orders/preview', { method: 'POST' }),
  placeOrder: (confirmation_id: string, confirm_high_value = false) =>
    request<Order>('/api/orders', { method: 'POST', body: JSON.stringify({ confirmation_id, confirm_high_value }) }),
  listOrders: () => request<Order[]>('/api/orders'),
  getOrder: (orderId: string) => request<Order>(`/api/orders/${encodeURIComponent(orderId)}`),
  cancelOrder: (orderId: string, reason = 'Cancelled by user') =>
    request<Order>(`/api/orders/${encodeURIComponent(orderId)}/cancel`, { method: 'POST', body: JSON.stringify({ reason }) }),

  // Conversations
  listConversations: () => request<ConversationSummary[]>('/api/chat/conversations'),
  getConversation: (id: string) =>
    request<{
      id: string;
      title: string;
      messages: Array<{ id: string; role: 'user' | 'assistant' | 'system'; content: string; metadata_json: Record<string, unknown>; created_at: string }>;
    }>(`/api/chat/conversations/${encodeURIComponent(id)}`),
  deleteConversation: (id: string) => request<void>(`/api/chat/conversations/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  // Feature 1: Smart Meal Builder
  buildMeal: (body: {
    budget: number;
    meal_type: string;
    cuisine?: string;
    min_spice?: number | null;
    max_spice?: number | null;
    people: number;
    include_dessert: boolean;
    jain_only: boolean;
    optimization: string;
  }) => request<MealBundle>('/api/meal-builder/build', { method: 'POST', body: JSON.stringify(body) }),
  getSwapOptions: (body: { restaurant_id: string; exclude_dish_ids: string[]; max_price?: number }) =>
    request<{ alternatives: MealBuilderItem[] }>('/api/meal-builder/swap-options', { method: 'POST', body: JSON.stringify(body) }),
  recalculateMeal: (body: {
    restaurant_id: string;
    items: Array<{ dish_id: string; quantity: number }>;
    budget: number;
    optimization: string;
  }) => request<MealBundle>('/api/meal-builder/recalculate', { method: 'POST', body: JSON.stringify(body) }),
  addMealToCart: (body: {
    restaurant_id: string;
    items: Array<{ dish_id: string; quantity: number }>;
    replace_cart?: boolean;
  }) => request<{ cart: Cart; requires_confirmation: boolean }>('/api/meal-builder/add-to-cart', { method: 'POST', body: JSON.stringify(body) }),

  // Feature 5: Food DNA
  getFoodDNA: () => request<FoodDNAProfile>('/api/food-dna'),
  updateFoodDNA: (body: {
    memory_enabled?: boolean;
    preferred_cuisines?: string[];
    preferred_spice?: number | null;
    preferred_meal_times?: string[];
  }) => request<FoodDNAProfile>('/api/food-dna', { method: 'PATCH', body: JSON.stringify(body) }),
  sendDishFeedback: (dish_id: string, sentiment: 'like' | 'dislike' | 'neutral') =>
    request<FoodDNAProfile>('/api/food-dna/feedback', { method: 'POST', body: JSON.stringify({ dish_id, sentiment }) }),
  clearFoodDNALearned: () => request<FoodDNAProfile>('/api/food-dna/learned', { method: 'DELETE' }),
  getFoodDNARecommendations: (limit = 8) =>
    request<{ has_personalized_signals: boolean; diet_enforced: string; allergens_blocked: string[]; recommendations: FoodDNARecommendation[] }>(
      `/api/food-dna/recommendations?limit=${limit}`
    ),
  orderAgain: (orderId: string) =>
    request<{ cart: Cart; skipped_notes: string[]; requires_confirmation: boolean; message: string }>(
      `/api/orders/${encodeURIComponent(orderId)}/order-again`,
      { method: 'POST' }
    ),

  // Feature 3: Group Ordering
  listGroups: () => request<{ rooms: GroupRoomView[] }>('/api/groups'),
  createGroup: (body: {
    name: string;
    group_budget: number;
    city?: string;
    delivery_address?: string;
    host_personal_budget?: number;
  }) => request<GroupRoomView>('/api/groups', { method: 'POST', body: JSON.stringify(body) }),
  joinGroup: (inviteCode: string, body: { display_name?: string; diet?: string; allergens?: string[]; budget?: number }) =>
    request<GroupRoomView>(`/api/groups/${encodeURIComponent(inviteCode)}/join`, { method: 'POST', body: JSON.stringify(body) }),
  getGroup: (inviteCode: string) => request<GroupRoomView>(`/api/groups/${encodeURIComponent(inviteCode)}`),
  setGroupReady: (inviteCode: string, is_ready: boolean) =>
    request<GroupRoomView>(`/api/groups/${encodeURIComponent(inviteCode)}/ready`, { method: 'PATCH', body: JSON.stringify({ is_ready }) }),
  addGroupItem: (inviteCode: string, dish_id: string, quantity = 1) =>
    request<GroupRoomView>(`/api/groups/${encodeURIComponent(inviteCode)}/items`, { method: 'POST', body: JSON.stringify({ dish_id, quantity }) }),
  updateGroupItem: (inviteCode: string, itemId: string, quantity: number) =>
    request<GroupRoomView>(`/api/groups/${encodeURIComponent(inviteCode)}/items/${encodeURIComponent(itemId)}`, { method: 'PATCH', body: JSON.stringify({ quantity }) }),
  suggestGroupMeal: (inviteCode: string) =>
    request<GroupRoomView>(`/api/groups/${encodeURIComponent(inviteCode)}/suggest`, { method: 'POST' }),
  previewGroupOrder: (inviteCode: string) =>
    request<{ confirmation_id: string; expires_at: string; total_amount: number; requires_high_value_confirm: boolean; high_value_threshold_inr: number; room: GroupRoomView }>(
      `/api/groups/${encodeURIComponent(inviteCode)}/preview`,
      { method: 'POST' }
    ),
  placeGroupOrder: (inviteCode: string, confirmation_id: string, confirm_high_value = false) =>
    request<{ order: Order; room: GroupRoomView }>(`/api/groups/${encodeURIComponent(inviteCode)}/place`, {
      method: 'POST',
      body: JSON.stringify({ confirmation_id, confirm_high_value }),
    }),
};

export function subscribeGroupStream(inviteCode: string, onUpdate: (room: GroupRoomView) => void): () => void {
  const token = getStoredToken();
  if (!token) return () => {};
  const url = apiUrl(`/api/groups/${encodeURIComponent(inviteCode)}/stream?token=${encodeURIComponent(token)}`);
  const es = new EventSource(url);
  es.addEventListener('room_update', (evt) => {
    try {
      onUpdate(JSON.parse((evt as MessageEvent).data) as GroupRoomView);
    } catch {
      /* ignore */
    }
  });
  es.onerror = () => es.close();
  return () => es.close();
}

export interface StreamCallbacks {
  onConversation?: (id: string) => void;
  onStatus?: (message: string) => void;
  onToolTrace?: (trace: ToolTrace) => void;
  onArtifacts?: (artifacts: ChatArtifacts) => void;
  onToken?: (text: string) => void;
  onDone?: (payload: { reply: string; tool_calls: ToolTrace[]; artifacts: ChatArtifacts }) => void;
  onError?: (err: { code?: string; message: string }) => void;
}

export async function streamGenieChat(
  message: string,
  conversationId: string | null,
  callbacks: StreamCallbacks
): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(apiUrl('/api/chat/stream'), {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message, conversation_id: conversationId }),
  });

  if (!res.ok || !res.body) {
    let msg = `Chat stream failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch {
      /* ignore */
    }
    callbacks.onError?.({ message: msg });
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const processBlock = (block: string) => {
    let eventType = 'message';
    const dataLines: string[] = [];
    for (const rawLine of block.split('\n')) {
      const line = rawLine.trimEnd();
      if (line.startsWith('event:')) eventType = line.slice(6).trim();
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
    }
    if (!dataLines.length) return;
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(dataLines.join('\n'));
    } catch {
      return;
    }

    if (eventType === 'conversation' && typeof parsed.conversation_id === 'string') {
      callbacks.onConversation?.(parsed.conversation_id);
    } else if (eventType === 'status' && typeof parsed.message === 'string') {
      callbacks.onStatus?.(parsed.message);
    } else if (eventType === 'tool_trace') {
      callbacks.onToolTrace?.(parsed as unknown as ToolTrace);
    } else if (eventType === 'artifacts') {
      callbacks.onArtifacts?.(parsed as unknown as ChatArtifacts);
    } else if (eventType === 'token' && typeof parsed.text === 'string') {
      callbacks.onToken?.(parsed.text);
    } else if (eventType === 'done') {
      callbacks.onDone?.(parsed as unknown as { reply: string; tool_calls: ToolTrace[]; artifacts: ChatArtifacts });
    } else if (eventType === 'error') {
      callbacks.onError?.({
        code: typeof parsed.code === 'string' ? parsed.code : undefined,
        message: typeof parsed.message === 'string' ? parsed.message : 'Something went wrong.',
      });
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) {
      buffer += decoder.decode();
      buffer = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
      for (const block of buffer.split('\n\n')) {
        if (block.trim()) processBlock(block);
      }
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    buffer = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n');

    const blocks = buffer.split('\n\n');
    buffer = blocks.pop() || '';
    for (const block of blocks) {
      if (block.trim()) processBlock(block);
    }
  }
}

export function subscribeOrderStream(
  orderId: string,
  onUpdate: (order: Order) => void
): () => void {
  const token = getStoredToken();
  if (!token) return () => {};
  const url = apiUrl(`/api/orders/${encodeURIComponent(orderId)}/stream?token=${encodeURIComponent(token)}`);
  const es = new EventSource(url);

  es.addEventListener('order_update', (evt) => {
    try {
      const order = JSON.parse((evt as MessageEvent).data) as Order;
      onUpdate(order);
    } catch {
      /* ignore parse errors */
    }
  });

  es.addEventListener('done', () => {
    es.close();
  });

  es.onerror = () => {
    es.close();
  };

  return () => es.close();
}
