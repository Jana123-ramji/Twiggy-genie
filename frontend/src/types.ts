export interface UserProfile {
  id: string;
  name: string;
  email: string;
  city: string;
  delivery_address: string | null;
  lat: number | null;
  lng: number | null;
  diet: 'veg' | 'jain' | 'eggetarian' | 'nonveg';
  allergens: string[];
  default_budget: number | null;
  is_eval_user: boolean;
  created_at: string;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: 'veg' | 'egg' | 'nonveg';
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  safe_for_user: boolean;
  safety_notes: string[];
  eta_minutes: number | null;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km: number | null;
  estimated_travel_minutes: number | null;
  eta_minutes: number | null;
  eta_status: string;
  untrusted_content_sanitized: boolean;
  total_dish_count?: number;
  matching_dishes: Dish[];
}

export interface CatalogDish extends Dish {
  restaurant_name: string;
  restaurant_city: string;
  restaurant_cuisine: string;
  restaurant_is_open: boolean;
  restaurant_rating: number;
}

export interface DishCatalogResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  safe_only: boolean;
  dishes: CatalogDish[];
}

export interface CatalogStats {
  total_restaurants: number;
  open_restaurants: number;
  closed_restaurants: number;
  total_dishes: number;
  veg_dishes: number;
  egg_dishes: number;
  nonveg_dishes: number;
  jain_dishes: number;
}

export interface RestaurantSearchResponse {
  total: number;
  city_filter: string | null;
  eta_status: string;
  eta_message: string | null;
  restaurants: Restaurant[];
}

export interface MenuResponse {
  restaurant: Restaurant;
  total_dishes: number;
  filtered_out_count: number;
  dishes: Dish[];
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  veg_type: 'veg' | 'egg' | 'nonveg';
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
  quantity: number;
  unit_price: number;
  line_total: number;
  safe_for_user: boolean;
  safety_notes: string[];
}

export interface Cart {
  cart_id: string;
  version: number;
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_cuisine: string | null;
  restaurant_is_open: boolean | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  distance_km: number | null;
  eta_minutes: number | null;
  eta_status: string;
  requires_high_value_confirm: boolean;
  high_value_threshold_inr: number;
  all_items_safe: boolean;
  validation_warnings: string[];
  exceeds_user_budget: boolean;
  user_budget: number | null;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  expires_in_seconds: number;
  cart_version: number;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_city: string;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  distance_km: number | null;
  eta_minutes: number | null;
  eta_status: string;
  delivery_address: string | null;
  requires_high_value_confirm: boolean;
  high_value_threshold_inr: number;
  exceeds_user_budget: boolean;
  user_budget: number | null;
  diet_and_allergen_status: string;
  confirmation_prompt: string;
}

export interface OrderStatusEvent {
  status: string;
  note: string;
  created_at: string;
}

export interface OrderItem {
  dish_id: string;
  dish_name: string;
  veg_type: 'veg' | 'egg' | 'nonveg';
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface Order {
  id: string;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_city: string;
  restaurant_cuisine: string;
  status: 'PLACED' | 'ACCEPTED' | 'PREPARING' | 'OUT_FOR_DELIVERY' | 'DELIVERED' | 'CANCELLED';
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  distance_km: number | null;
  eta_minutes: number | null;
  delivery_address: string;
  restaurant_lat?: number | null;
  restaurant_lng?: number | null;
  delivery_lat?: number | null;
  delivery_lng?: number | null;
  simulated_route?: boolean;
  high_value_confirmed: boolean;
  cancellation_reason: string | null;
  items: OrderItem[];
  events: OrderStatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface ToolTrace {
  tool: string;
  arguments: Record<string, unknown>;
  ok: boolean;
  latency_ms: number;
  summary: string;
}

export interface ChatArtifacts {
  restaurants?: Restaurant[];
  menu?: { restaurant: Restaurant; dishes: Dish[] };
  cart?: Cart;
  order_preview?: OrderPreview;
  order?: Order;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  tool_calls?: ToolTrace[];
  artifacts?: ChatArtifacts;
  created_at?: string;
  isError?: boolean;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface LLMStatusInfo {
  configured: boolean;
  provider: string;
  model: string;
  message: string;
}

// --- Five Premium Genie Experiences ---

export interface MealBuilderItem {
  dish_id: string;
  dish_name: string;
  veg_type: 'veg' | 'egg' | 'nonveg';
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
  rating: number;
  is_dessert: boolean;
}

export interface MealBundle {
  restaurant_id: string;
  restaurant_name: string;
  restaurant_city: string;
  restaurant_cuisine: string;
  restaurant_rating: number;
  restaurant_description: string;
  optimization_mode: string;
  items: MealBuilderItem[];
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  budget: number;
  remaining_budget: number;
  within_budget: boolean;
  requires_high_value_confirm: boolean;
  eta_minutes: number | null;
  distance_km: number | null;
  eta_status: string;
  diet_applied: string;
  allergens_blocked: string[];
}

export interface FoodDNAProfile {
  authoritative_profile: {
    diet: string;
    allergens: string[];
    city: string;
    default_budget: number | null;
  };
  memory_enabled: boolean;
  explicit_preferences: {
    preferred_cuisines: string[];
    preferred_spice: number | null;
    preferred_meal_times: string[];
    liked_dish_ids: string[];
    disliked_dish_ids: string[];
  };
  inferred_insights: {
    orders_analyzed: number;
    average_order_spend: number | null;
    inferred_spice_level: number | null;
    top_cuisines: Array<{ cuisine: string; count: number; share_pct: number }>;
    has_sufficient_history: boolean;
  };
  favourite_dishes: Array<{
    dish_id: string;
    name: string;
    restaurant_id: string;
    restaurant_name: string;
    cuisine: string;
    price: number;
    veg_type: string;
    spice_level: number;
    rating: number;
    order_count: number;
    explicitly_liked: boolean;
    safe_for_user: boolean;
  }>;
  recent_orders: Array<{
    order_id: string;
    restaurant_id: string;
    restaurant_name: string;
    cuisine: string;
    total_amount: number;
    status: string;
    item_count: number;
    items_preview: string;
    created_at: string;
  }>;
}

export interface FoodDNARecommendation {
  dish_id: string;
  name: string;
  restaurant_id: string;
  restaurant_name: string;
  city: string;
  cuisine: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  rating: number;
  eta_minutes: number | null;
  reason: string;
}

export interface GroupParticipantView {
  id: string;
  display_name: string;
  is_host: boolean;
  is_self: boolean;
  diet: string;
  allergens: string[];
  allergen_count: number;
  budget: number;
  is_ready: boolean;
  food_subtotal: number;
  delivery_share: number;
  estimated_total: number;
  within_personal_budget: boolean;
}

export interface GroupCartItemView {
  id: string;
  participant_id: string;
  participant_name: string;
  is_mine: boolean;
  dish_id: string;
  dish_name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface GroupRoomView {
  id: string;
  invite_code: string;
  name: string;
  is_host: boolean;
  city: string;
  delivery_address: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  restaurant_cuisine: string | null;
  restaurant_is_open: boolean | null;
  group_budget: number;
  status: 'OPEN' | 'PLACED' | 'CLOSED';
  version: number;
  subtotal: number;
  delivery_fee: number;
  total_amount: number;
  remaining_budget: number;
  within_group_budget: boolean;
  requires_high_value_confirm: boolean;
  eta_minutes: number | null;
  distance_km: number | null;
  order_id: string | null;
  participants: GroupParticipantView[];
  items: GroupCartItemView[];
  all_ready: boolean;
}
