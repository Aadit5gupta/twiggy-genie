from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
MealPeriod = Literal["breakfast", "lunch", "snacks", "dinner"]
Quantity = Annotated[int, Field(ge=1, le=50, strict=True)]
Budget = Annotated[int, Field(ge=0, le=100_000, strict=True)]
Text = Annotated[str, Field(max_length=120)]
Allergens = Annotated[list[Annotated[str, Field(min_length=1, max_length=40)]], Field(max_length=30)]
Stat = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Credentials(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    email: Annotated[str, Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    password: Annotated[str, Field(min_length=8, max_length=128)]


class EvalProfile(Input):
    diet: Diet = "nonveg"
    allergens: Allergens = Field(default_factory=list)
    city: Text
    budget: Budget | None = None


class Profile(EvalProfile):
    address: Annotated[str, Field(max_length=400)] | None = None
    lat: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)] | None = None
    lng: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def coordinate_pair(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Provide both latitude and longitude")
        return self


class Constraints(Input):
    diet: Diet | None = None
    jain_friendly: bool | None = None
    allergens: Allergens = Field(default_factory=list)
    budget: Budget | None = None
    max_eta_minutes: Annotated[int, Field(ge=1, le=300)] | None = None
    min_spice_level: Annotated[int, Field(ge=0, le=5)] | None = None
    max_spice_level: Annotated[int, Field(ge=0, le=5)] | None = None


class Search(Constraints):
    query: Text | None = None
    dish_name: Text | None = None
    restaurant_name: Text | None = None
    city: Text | None = None
    cuisine: Text | None = None
    meal_period: MealPeriod | None = None
    budget: Annotated[int, Field(ge=0, le=100_000)] | None = None
    max_price: Annotated[int, Field(ge=0, le=100_000)] | None = None
    min_rating: Annotated[float, Field(ge=0, le=5)] | None = None
    quantity: Annotated[int, Field(ge=1, le=50)] = 1
    use_cart_constraints: bool = False
    open_only: bool = True
    limit: Annotated[int, Field(ge=1, le=20)] = 6


class AddItem(Input):
    dish_id: Annotated[str, Field(min_length=1, max_length=24)]
    quantity: Quantity = 1
    constraints: Constraints | None = None


class UpdateItem(Input):
    quantity: Quantity
    constraints: Constraints | None = None


class Confirmation(Input):
    confirmation_id: Annotated[str, Field(min_length=1, max_length=128)]


class Placement(Confirmation):
    approval_id: Annotated[str, Field(max_length=128)] | None = None


class ErrorResult(BaseModel):
    code: str
    message: str


class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    lat: float
    lng: float
    open_hours: str
    is_open: bool
    price_band: int


class Match(Restaurant):
    match_count: int
    matching_dishes: list[Dish]


class SearchResult(BaseModel):
    restaurants: list[Match]
    restriction_conflicts: list[Literal["diet_restricted", "allergen_restricted", "allergen_unverified"]] = Field(
        default_factory=list, exclude_if=lambda values: not values,
    )


class WeatherHint(BaseModel):
    city: str
    condition: Literal["rain", "hot", "cool", "mild"]
    degrees_c: int
    forecast_at: str


class MealRecommendations(SearchResult):
    meal_period: MealPeriod
    weather: WeatherHint | None = Field(default=None, exclude_if=lambda value: value is None)


class MenuResult(BaseModel):
    restaurant: Restaurant
    dishes: list[Dish]


class CartItem(Dish):
    dish_id: str
    quantity: int
    subtotal: int


class Cart(BaseModel):
    items: list[CartItem]
    total: int
    eta_minutes: int | None
    restaurant_id: str | None
    restaurant_name: str | None
    version: int
    constraints: Constraints


class Preview(Cart):
    confirmation_id: str
    expires_at: str
    requires_extra_approval: bool
    delivery_address: str | None
    delivery_city: str


class Approval(BaseModel):
    approval_id: str


class OrderEvent(BaseModel):
    status: Stat
    at: str


class Order(BaseModel):
    order_id: str
    status: Stat
    items: list[CartItem]
    total: int
    eta_minutes: int
    restaurant_id: str
    restaurant_name: str
    placed_at: str
    events: list[OrderEvent]
    delivery_address: str | None
    delivery_city: str


class History(BaseModel):
    orders: list[Order]


class ModelProfile(EvalProfile):
    pass
