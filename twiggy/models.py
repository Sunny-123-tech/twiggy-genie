"""One strict contract for REST, MCP and the chat client's tool calls."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator

CENTRES = {
    "Bengaluru": (12.9716, 77.5946), "Mumbai": (19.076, 72.8777),
    "Delhi": (28.6139, 77.209), "Hyderabad": (17.385, 78.4867),
    "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567),
}
ALLERGENS = ("dairy","egg","gluten","peanut","shellfish","soy","tree_nut")
Diet = Literal["veg","jain","eggetarian","nonveg"]
City = Literal["Bengaluru","Mumbai","Delhi","Hyderabad","Chennai","Pune"]
Allergen = Literal["dairy","egg","gluten","peanut","shellfish","soy","tree_nut"]
DishID = Annotated[str, Field(pattern=r"^D[0-9]{4}$")]
RestID = Annotated[str, Field(pattern=r"^R[0-9]{3}$")]
Money = Annotated[int, Field(ge=0, le=1000000)]
Qty = Annotated[int, Field(ge=1, le=100)]
Spice = Annotated[int, Field(ge=1, le=5)]
Short = Annotated[str, Field(min_length=1, max_length=100)]
Secret = Annotated[str, Field(min_length=1, max_length=200)]

class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

class Empty(Model):
    pass

class Profile(Model):
    city: City
    diet: Diet
    allergens: list[Allergen] = Field(default_factory=list, max_length=7)
    budget: Money | None = None
    address: Annotated[str, Field(min_length=1,max_length=160)] | None = None
    lat: float | None = Field(None,ge=-90,le=90)
    lng: float | None = Field(None,ge=-180,le=180)

    @field_validator("city",mode="before")
    @classmethod
    def city_case(cls,v):
        return v.strip().title() if isinstance(v,str) else v

    @model_validator(mode="after")
    def complete(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Supply both coordinates or neither.")
        if self.lat is None:
            self.lat, self.lng = CENTRES[self.city]
        self.address = self.address or self.city+" centre"
        self.allergens = sorted(set(self.allergens))
        return self

class Login(Model):
    model_config = ConfigDict(str_strip_whitespace=False)
    email: Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",max_length=200)]
    password: Annotated[str, Field(min_length=10,max_length=128)]

class Signup(Login):
    profile: Profile

class Rules(Model):
    diet: Diet | None = Field(None, description="Extra restriction. Cannot relax the saved diet.")
    exclude_allergens: list[Allergen] = Field(default_factory=list,max_length=7)
    max_total: Money | None = Field(None,description="Whole-cart cap in INR, including quantities.")
    max_eta_minutes: int | None = Field(None,ge=1,le=1440)

class Search(Rules):
    city: City | None = None
    query: str = Field("",max_length=100,description="Dish, restaurant or cuisine keyword.")
    dish_only: bool = Field(False, description="Match the query against dish names only.")
    cuisine: Short | None = None
    restaurant_id: RestID | None = None
    veg: bool | None = None
    veg_type: Literal["veg","egg","nonveg"] | None = None
    jain_friendly: bool | None = None
    min_price: Money | None = None
    max_price: Money | None = Field(None,description="Maximum unit price in INR.")
    min_rating: float = Field(0,ge=0,le=5,description="Minimum restaurant rating.")
    min_dish_rating: float = Field(0,ge=0,le=5)
    min_spice: Spice = 1
    max_spice: Spice = 5
    quantity: Qty = 1
    sort_by: Literal["rating","price","eta","spice"] = "rating"
    limit: int = Field(12,ge=1,le=30)

class Menu(Rules):
    restaurant_id: RestID
    max_price: Money | None = None
    min_spice: Spice = 1
    max_spice: Spice = 5
    safe_only: bool = True

class Add(Rules):
    dish_id: DishID
    quantity: Qty = 1
    restaurant_id: RestID | None = None

class Edit(Rules):
    dish_id: DishID
    quantity: int = Field(ge=0,le=100,description="Absolute count. Zero removes this dish.")
    replacement_id: DishID | None = None

class Place(Model):
    confirmation_id: Secret
    confirm_high_value: bool = Field(False, description="Only after separate second approval above INR 2000.")

class OrderRef(Model):
    order_id: Short

class Restaurant(Model):
    id: RestID
    name: str
    city: City
    cuisine: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float
    travel_minutes: int

class Dish(Model):
    id: DishID
    restaurant_id: RestID
    name: str
    veg_type: Literal["veg","egg","nonveg"]
    jain_friendly: bool
    spice_level: Spice
    allergens: list[Allergen]
    price: Money
    prep_minutes: int
    rating: float
    eta_minutes: int
    safe_for_you: bool
    blocked_reasons: list[str]

class Hit(Restaurant):
    matching_dishes: list[Dish]
    eta_minutes: int
    min_price: Money

class NoMatches(Model):
    """Explain an empty search without surfacing blocked menu entries."""
    city: City
    listed_at_open_kitchen: bool
    max_total: Money | None
    minimum_total: Money | None = Field(
        description="Cheapest requested quantity after all filters except max_total, if any."
    )

class Results(Model):
    restaurants: list[Hit]
    matches: int
    unavailable: NoMatches | None = None

class MenuOut(Model):
    restaurant: Restaurant
    dishes: list[Dish]

class Line(Dish):
    quantity: Qty
    subtotal: Money

class Cart(Model):
    items: list[Line]
    restaurant: Restaurant | None
    total: Money
    currency: Literal["INR"] = "INR"
    eta_minutes: int
    address: str
    limits: Rules
    revision: int

class Preview(Cart):
    confirmation_id: str
    expires_at: int
    requires_second_confirmation: bool
    message: str

class Order(Cart):
    order_id: str
    status: Literal["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED","CANCELLED"]
    created_at: float
    can_cancel: bool

class History(Model):
    orders: list[Order]

class Chat(Model):
    message: Annotated[str,Field(min_length=1,max_length=600)]
