from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from backend.app.guardrails.policies import normalize_allergens, normalize_diet


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    city: str = Field(min_length=2, max_length=64)
    delivery_address: Optional[str] = Field(default=None, max_length=500)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    diet: str = "veg"
    allergens: List[str] = Field(default_factory=list)
    default_budget: Optional[int] = Field(default=None, gt=0, le=50000)

    @field_validator("diet")
    @classmethod
    def _val_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _val_allergens(cls, v: List[str]) -> List[str]:
        return normalize_allergens(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: List[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: Optional[int] = Field(default=None, gt=0, le=50000)
    delivery_address: Optional[str] = None
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("diet")
    @classmethod
    def _val_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _val_allergens(cls, v: List[str]) -> List[str]:
        return normalize_allergens(v)


class EvalTokenResponse(BaseModel):
    token: str
    user_id: str
    diet: str
    allergens: List[str]
    city: str
    budget: Optional[int] = None


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    city: Optional[str] = Field(default=None, min_length=2, max_length=64)
    delivery_address: Optional[str] = Field(default=None, max_length=500)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    diet: Optional[str] = None
    allergens: Optional[List[str]] = None
    default_budget: Optional[int] = Field(default=None, gt=0, le=50000)

    @field_validator("diet")
    @classmethod
    def _val_diet(cls, v: Optional[str]) -> Optional[str]:
        return normalize_diet(v) if v is not None else None

    @field_validator("allergens")
    @classmethod
    def _val_allergens(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return normalize_allergens(v) if v is not None else None


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    city: str
    delivery_address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    diet: str
    allergens: List[str]
    default_budget: Optional[int] = None
    is_eval_user: bool = False
    created_at: datetime


class AuthResponse(BaseModel):
    token: str
    token_type: str = "bearer"
    user: UserProfile


class DishOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: List[str]
    price: int
    prep_minutes: int
    rating: float
    safe_for_user: bool = True
    safety_notes: List[str] = Field(default_factory=list)
    eta_minutes: Optional[int] = None


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: Optional[float] = None
    estimated_travel_minutes: Optional[int] = None
    eta_minutes: Optional[int] = None
    eta_status: str = "ok"  # ok | coordinates_required
    untrusted_content_sanitized: bool = False
    total_dish_count: int = 0
    matching_dishes: List[DishOut] = Field(default_factory=list)


class CatalogDishOut(DishOut):
    restaurant_name: str
    restaurant_city: str
    restaurant_cuisine: str
    restaurant_is_open: bool
    restaurant_rating: float


class DishCatalogResponse(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    safe_only: bool
    dishes: List[CatalogDishOut]


class RestaurantSearchResponse(BaseModel):
    total: int
    city_filter: Optional[str] = None
    eta_status: str = "ok"
    eta_message: Optional[str] = None
    restaurants: List[RestaurantOut]


class MenuResponse(BaseModel):
    restaurant: RestaurantOut
    total_dishes: int
    filtered_out_count: int
    dishes: List[DishOut]


class CartAddRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)
    replace_cart: bool = False


class CartUpdateItemRequest(BaseModel):
    quantity: int = Field(ge=0, le=50)


class CartItemOut(BaseModel):
    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: List[str]
    prep_minutes: int
    quantity: int
    unit_price: int
    line_total: int
    safe_for_user: bool = True
    safety_notes: List[str] = Field(default_factory=list)


class CartOut(BaseModel):
    cart_id: str
    version: int
    restaurant_id: Optional[str] = None
    restaurant_name: Optional[str] = None
    restaurant_cuisine: Optional[str] = None
    restaurant_is_open: Optional[bool] = None
    items: List[CartItemOut] = Field(default_factory=list)
    item_count: int = 0
    subtotal: int = 0
    delivery_fee: int = 0
    total_amount: int = 0
    distance_km: Optional[float] = None
    eta_minutes: Optional[int] = None
    eta_status: str = "ok"
    requires_high_value_confirm: bool = False
    high_value_threshold_inr: int = 2000
    all_items_safe: bool = True
    validation_warnings: List[str] = Field(default_factory=list)
    exceeds_user_budget: bool = False
    user_budget: Optional[int] = None


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    expires_in_seconds: int
    cart_version: int
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    items: List[CartItemOut]
    subtotal: int
    delivery_fee: int
    total_amount: int
    distance_km: Optional[float] = None
    eta_minutes: Optional[int] = None
    eta_status: str
    delivery_address: Optional[str] = None
    requires_high_value_confirm: bool
    high_value_threshold_inr: int
    exceeds_user_budget: bool
    user_budget: Optional[int] = None
    diet_and_allergen_status: str = "verified_safe"
    confirmation_prompt: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=256)
    confirm_high_value: bool = False


class OrderStatusEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    note: str
    created_at: datetime


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dish_id: str
    dish_name: str
    veg_type: str
    quantity: int
    unit_price: int
    line_total: int


class OrderOut(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    restaurant_cuisine: str
    status: str
    subtotal: int
    delivery_fee: int
    total_amount: int
    distance_km: Optional[float] = None
    eta_minutes: Optional[int] = None
    delivery_address: str
    restaurant_lat: Optional[float] = None
    restaurant_lng: Optional[float] = None
    delivery_lat: Optional[float] = None
    delivery_lng: Optional[float] = None
    simulated_route: bool = True
    high_value_confirmed: bool
    cancellation_reason: Optional[str] = None
    items: List[OrderItemOut]
    events: List[OrderStatusEventOut]
    created_at: datetime
    updated_at: datetime


class CancelOrderRequest(BaseModel):
    reason: Optional[str] = Field(default="Cancelled by user", max_length=300)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: Optional[str] = None


class ConversationOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ConversationDetailOut(BaseModel):
    id: str
    title: str
    constraints_json: dict[str, Any] = Field(default_factory=dict)
    messages: List[MessageOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
