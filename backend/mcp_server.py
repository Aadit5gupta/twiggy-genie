import logging
import os
from time import perf_counter

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from .commerce import Commerce
from .models import (
    Approval, Budget, Cart, Constraints, Diet, ErrorResult, History, MealPeriod, MenuResult, ModelProfile,
    Order, Preview, Quantity, Search, SearchResult,
)
from .policy import CommerceError

logger = logging.getLogger("twiggy.mcp")


def bearer_token(header):
    scheme, _, token = (header or "").partition(" ")
    return token.strip() if scheme.casefold() == "bearer" else ""


class AuthenticatedMCP:
    def __init__(self, app, commerce):
        self.app = app
        self.commerce = commerce
        self.origins = set(filter(None, os.getenv("TWIGGY_MCP_ORIGINS", "").split(",")))

    async def __call__(self, scope, receive, send):
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin and origin not in self.origins:
            await JSONResponse({"code": "origin_forbidden"}, 403)(scope, receive, send)
            return
        try:
            uid = await run_in_threadpool(self.commerce.authenticate, bearer_token(headers.get("authorization")))
        except CommerceError as exc:
            response = JSONResponse(exc.result(), exc.status, headers={"WWW-Authenticate": "Bearer"})
            await response(scope, receive, send)
            return
        scope = {**scope, "twiggy_uid": uid}
        await self.app(scope, receive, send)


def build_mcp(commerce: Commerce):
    server = FastMCP(
        "Twiggy Commerce", instructions="Authenticated simulated commerce. Preview before placing every order.",
        stateless_http=True, json_response=True, max_request_body_size=32768,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    async def invoke(name, context, function, *arguments, **options):
        started = perf_counter()
        outcome = "ok"
        try:
            uid = context.request_context.request.scope["twiggy_uid"]
            return await run_in_threadpool(function, uid, *arguments, **options)
        except CommerceError as exc:
            outcome = exc.code
            return exc.result()
        except ValidationError:
            outcome = "invalid_arguments"
            return {"code": outcome, "message": "Check the tool argument types and permitted ranges."}
        finally:
            logger.info("tool=%s outcome=%s elapsed_ms=%.2f", name, outcome, (perf_counter() - started) * 1000)

    @server.tool()
    async def search_restaurants(
        ctx: Context,
        query: str | None = None,
        dish_name: str | None = None,
        restaurant_name: str | None = None,
        city: str | None = None,
        cuisine: str | None = None,
        meal_period: MealPeriod | None = None,
        diet: Diet | None = None,
        jain_friendly: bool | None = None,
        allergens: list[str] | None = None,
        max_spice_level: int | None = None,
        min_spice_level: int | None = None,
        max_price: Budget | None = None,
        budget: Budget | None = None,
        min_rating: float | None = None,
        max_eta_minutes: int | None = None,
        quantity: Quantity = 1,
        use_cart_constraints: bool = False,
        open_only: bool = True,
        limit: int = 6,
    ) -> SearchResult | ErrorResult:
        """Find compliant open restaurants and matching dishes. Use budget for the full quantity and max_price for a unit."""
        try:
            filters = Search(
                query=query, dish_name=dish_name, restaurant_name=restaurant_name, city=city, cuisine=cuisine,
                meal_period=meal_period,
                diet=diet, jain_friendly=jain_friendly, allergens=allergens or [], max_spice_level=max_spice_level,
                min_spice_level=min_spice_level, max_price=max_price, budget=budget, min_rating=min_rating,
                max_eta_minutes=max_eta_minutes, quantity=quantity, use_cart_constraints=use_cart_constraints,
                open_only=open_only, limit=limit,
            )
        except ValidationError:
            return {"code": "invalid_arguments", "message": "Check search filters and supported ranges."}
        return await invoke("search_restaurants", ctx, commerce.search, filters)

    @server.tool()
    async def get_menu(restaurant_id: str, ctx: Context) -> MenuResult | ErrorResult:
        """Read a restaurant menu filtered to the authenticated dietary and allergy profile."""
        return await invoke("get_menu", ctx, commerce.menu, restaurant_id)

    @server.tool()
    async def add_to_cart(dish_id: str, ctx: Context, quantity: Quantity = 1,
                          constraints: Constraints | None = None) -> Cart | ErrorResult:
        """Add units using a dish ID and persist additional hard constraints for the basket."""
        return await invoke("add_to_cart", ctx, commerce.mutate, "add", dish_id, quantity, constraints)

    @server.tool()
    async def view_cart(ctx: Context) -> Cart | ErrorResult:
        """Read the authenticated basket with server-calculated prices, totals, and ETA."""
        return await invoke("view_cart", ctx, commerce.cart)

    @server.tool()
    async def preview_order(ctx: Context) -> Preview | ErrorResult:
        """Validate the basket and return a five-minute confirmation ID for the exact current order."""
        return await invoke("preview_order", ctx, commerce.preview)

    @server.tool()
    async def place_order(confirmation_id: str, ctx: Context, approval_id: str | None = None) -> Order | ErrorResult:
        """Place a simulated order using its confirmation ID after user approval. High totals need an approval ID."""
        return await invoke("place_order", ctx, commerce.place, confirmation_id, approval_id)

    @server.tool()
    async def track_order(order_id: str, ctx: Context) -> Order | ErrorResult:
        """Read the current simulated state and event timeline of an owned order."""
        return await invoke("track_order", ctx, commerce.track, order_id)

    @server.tool()
    async def cancel_order(order_id: str, ctx: Context) -> Order | ErrorResult:
        """Cancel an owned order before it goes out for delivery."""
        return await invoke("cancel_order", ctx, commerce.cancel, order_id)

    @server.tool()
    async def update_cart_item(dish_id: str, quantity: Quantity, ctx: Context,
                               constraints: Constraints | None = None) -> Cart | ErrorResult:
        """Set the absolute quantity of an existing basket item."""
        return await invoke("update_cart_item", ctx, commerce.mutate, "update", dish_id, quantity, constraints)

    @server.tool()
    async def replace_cart_item(dish_id: str, replacement_dish_id: str, ctx: Context, quantity: Quantity | None = None,
                                constraints: Constraints | None = None) -> Cart | ErrorResult:
        """Replace an existing basket item atomically after checking the entire resulting basket."""
        return await invoke("replace_cart_item", ctx, commerce.mutate, "replace", dish_id,
                            quantity, constraints, replacement_id=replacement_dish_id)

    @server.tool()
    async def remove_from_cart(dish_id: str, ctx: Context) -> Cart | ErrorResult:
        """Remove an item from the basket."""
        return await invoke("remove_from_cart", ctx, commerce.mutate, "remove", dish_id)

    @server.tool()
    async def clear_cart(ctx: Context) -> Cart | ErrorResult:
        """Clear the authenticated basket and its order-specific constraints."""
        return await invoke("clear_cart", ctx, commerce.mutate, "clear")

    @server.tool()
    async def approve_high_value_order(confirmation_id: str, ctx: Context) -> Approval | ErrorResult:
        """Record an additional approval for a preview above ₹2,000 and return an approval ID."""
        return await invoke("approve_high_value_order", ctx, commerce.approve_high_value, confirmation_id)

    def safe_profile(uid):
        return ModelProfile.model_validate(
            {key: value for key, value in commerce.profile(uid).items() if key in ModelProfile.model_fields}
        ).model_dump()

    @server.tool()
    async def get_profile(ctx: Context) -> ModelProfile | ErrorResult:
        """Get city, diet, allergy list, and default budget for the authenticated user."""
        return await invoke("get_profile", ctx, safe_profile)

    @server.tool()
    async def order_history(ctx: Context) -> History | ErrorResult:
        """List recent simulated orders for the authenticated user."""
        return await invoke("order_history", ctx, lambda uid: {"orders": commerce.history(uid)})

    return server, AuthenticatedMCP(server.streamable_http_app(), commerce)
