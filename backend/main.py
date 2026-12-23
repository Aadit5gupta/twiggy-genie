import asyncio
import json
import logging
import os
import re
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from threading import Lock
from time import monotonic
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.staticfiles import StaticFiles

from .agent import install_agent
from .commerce import Commerce
from .database import ROOT, Database
from .mcp_server import bearer_token, build_mcp
from .models import (
    AddItem, Approval, Cart, Confirmation, Credentials, EvalProfile, MealRecommendations, MenuResult, Order,
    Placement, Preview, Profile, Search, SearchResult, UpdateItem,
)
from .policy import CommerceError
from .weather import CityForecasts

logger = logging.getLogger("twiggy.http")
API_BODY_LIMIT = 32 * 1024


class ApiBodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http" or not scope["path"].startswith("/api/")
            or scope["method"] not in {"POST", "PUT", "PATCH"}
        ):
            await self.app(scope, receive, send)
            return
        body = bytearray()
        length = Headers(scope=scope).get("content-length", "0")
        too_large = not length.isdecimal() or len(length) > 9 or int(length) > API_BODY_LIMIT
        if not too_large:
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > API_BODY_LIMIT:
                    too_large = True
                    break
                body.extend(chunk)
                if not message.get("more_body"):
                    break
        if too_large:
            response = JSONResponse(
                {"detail": {"code": "payload_too_large", "message": "Request exceeds 32 KiB."}}, 413,
            )
            await response(scope, receive, send)
            return
        initial = {"type": "http.request", "body": bytes(body), "more_body": False}

        async def replay():
            nonlocal initial
            if initial is not None:
                message, initial = initial, None
                return message
            return await receive()

        await self.app(scope, replay, send)


class RateLimiter:
    def __init__(self):
        self._limits = OrderedDict()
        self._lock = Lock()

    def apply(self, request, group, limit, seconds=60):
        identity = request.client.host if request.client else "unknown"
        key = group, identity
        now = monotonic()
        with self._lock:
            history = self._limits.setdefault(key, deque())
            self._limits.move_to_end(key)
            if len(self._limits) > 2048:
                self._limits.popitem(last=False)
            while history and history[0] <= now - seconds:
                history.popleft()
            if len(history) >= limit:
                raise CommerceError("rate_limited", "Retry in a minute.", 429)
            history.append(now)


def create_app(database=None, *, clock=None):
    db = database or Database()
    commerce = Commerce(db, **({"clock": clock} if clock else {}))
    mcp, mcp_app = build_mcp(commerce)
    limiter = RateLimiter()

    @asynccontextmanager
    async def lifespan(application):
        await run_in_threadpool(db.initialize)
        async with (mcp.session_manager.run(), httpx.AsyncClient(timeout=25) as gemini_http,
                    httpx.AsyncClient() as weather_http):
            application.state.gemini_http = gemini_http
            application.state.forecasts = CityForecasts(weather_http, db)
            yield

    app = FastAPI(title="Twiggy Commerce", version="1.0.0", lifespan=lifespan)
    app.state.commerce = commerce
    app.add_route("/mcp", mcp_app, include_in_schema=False)

    @app.exception_handler(CommerceError)
    async def business_error(_, exc):
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        return JSONResponse({"detail": exc.result()}, status_code=exc.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_, exc):
        details = [
            {"loc": violation["loc"], "msg": violation["msg"], "type": violation["type"]}
            for violation in exc.errors()
        ]
        return JSONResponse({"detail": details}, status_code=422)

    @app.middleware("http")
    async def request_metadata(request, call_next):
        request_id = uuid4().hex
        start = monotonic()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith(("/api/", "/mcp")):
            response.headers["Cache-Control"] = "no-store"
        logger.info("request_id=%s method=%s status=%d duration_ms=%.2f",
                    request_id, request.method, response.status_code, (monotonic() - start) * 1000)
        return response

    def authenticate(token: str):
        try:
            return commerce.authenticate(token)
        except CommerceError as exc:
            raise HTTPException(exc.status, detail=exc.result(), headers={"WWW-Authenticate": "Bearer"}) from exc

    def current_user(request: Request):
        return authenticate(bearer_token(request.headers.get("authorization")))

    @app.get("/health")
    def health(response: Response):
        revision = os.getenv("RENDER_GIT_COMMIT", "")
        if re.fullmatch(r"[0-9a-f]{40}", revision):
            response.headers["X-Twiggy-Revision"] = revision
        return {"status": "ok"}

    @app.post("/api/auth/register", status_code=201)
    def register(request: Request, credentials: Credentials):
        limiter.apply(request, "register", 12)
        return commerce.register(credentials)

    @app.post("/api/auth/login")
    def login(request: Request, credentials: Credentials):
        limiter.apply(request, "login", 30)
        return commerce.login(credentials)

    @app.post("/api/auth/logout", status_code=204)
    def logout(request: Request, uid: str = Depends(current_user)):
        commerce.logout(bearer_token(request.headers.get("authorization")))
        return Response(status_code=204)

    @app.post("/api/eval/token")
    def eval_token(request: Request, profile: EvalProfile):
        limiter.apply(request, "eval", 120)
        return commerce.eval_token(profile)

    @app.get("/api/profile", response_model=Profile)
    def profile(uid: str = Depends(current_user)):
        return commerce.profile(uid)

    @app.put("/api/profile", response_model=Profile)
    def edit_profile(profile: Profile, uid: str = Depends(current_user)):
        return commerce.set_profile(uid, profile)

    @app.get("/api/preferences")
    def preferences(uid: str = Depends(current_user)):
        return commerce.preferences(uid)

    @app.delete("/api/preferences")
    def clear_preferences(uid: str = Depends(current_user)):
        return commerce.clear_preferences(uid)

    @app.get("/api/restaurants", response_model=SearchResult)
    def search_restaurants(params: Annotated[Search, Query()], uid: str = Depends(current_user)):
        return commerce.search(uid, params)

    @app.get("/api/restaurants/recommend-now", response_model=MealRecommendations)
    async def recommend_now(request: Request, weather: bool = False, uid: str = Depends(current_user)):
        forecast = None
        if weather:
            profile = await run_in_threadpool(commerce.profile, uid)
            forecast = await request.app.state.forecasts.get(profile["city"])
        return await run_in_threadpool(commerce.recommend_now, uid, forecast)

    @app.get("/api/restaurants/{restaurant_id}/menu", response_model=MenuResult)
    def get_menu(restaurant_id: str, uid: str = Depends(current_user)):
        return commerce.menu(uid, restaurant_id)

    @app.get("/api/cart", response_model=Cart)
    def view_cart(uid: str = Depends(current_user)):
        return commerce.cart(uid)

    @app.post("/api/cart/items", response_model=Cart)
    def add_to_cart(item: AddItem, uid: str = Depends(current_user)):
        return commerce.mutate(uid, "add", item.dish_id, item.quantity, item.constraints)

    @app.patch("/api/cart/items/{dish_id}", response_model=Cart)
    def update_cart_item(dish_id: str, item: UpdateItem, uid: str = Depends(current_user)):
        return commerce.mutate(uid, "update", dish_id, item.quantity, item.constraints)

    @app.delete("/api/cart/items/{dish_id}", response_model=Cart)
    def remove_from_cart(dish_id: str, uid: str = Depends(current_user)):
        return commerce.mutate(uid, "remove", dish_id)

    @app.delete("/api/cart", response_model=Cart)
    def clear_cart(uid: str = Depends(current_user)):
        return commerce.mutate(uid, "clear")

    @app.post("/api/orders/preview", response_model=Preview)
    def preview_order(uid: str = Depends(current_user)):
        return commerce.preview(uid)

    @app.post("/api/orders/high-value-approval", response_model=Approval)
    def approve_order(confirmation: Confirmation, uid: str = Depends(current_user)):
        return commerce.approve_high_value(uid, confirmation.confirmation_id)

    @app.post("/api/orders", response_model=Order, status_code=201)
    def place_order(confirmation: Placement, uid: str = Depends(current_user)):
        return commerce.place(uid, confirmation.confirmation_id, confirmation.approval_id)

    @app.get("/api/orders", response_model=list[Order])
    def orders(uid: str = Depends(current_user)):
        return commerce.history(uid)

    @app.get("/api/orders/{order_id}", response_model=Order)
    def track_order(order_id: str, uid: str = Depends(current_user)):
        return commerce.track(uid, order_id)

    @app.post("/api/orders/{order_id}/cancel", response_model=Order)
    def cancel_order(order_id: str, uid: str = Depends(current_user)):
        return commerce.cancel(uid, order_id)

    @app.get("/api/orders/{order_id}/events")
    async def tracking_events(order_id: str, request: Request, uid: str = Depends(current_user)):
        initial = await run_in_threadpool(commerce.track, uid, order_id)

        async def listen():
            order = initial
            previous = None
            for _ in range(75):
                if await request.is_disconnected():
                    break
                if previous != order["status"]:
                    yield f"event: order\ndata: {json.dumps(order)}\n\n"
                    previous = order["status"]
                else:
                    yield ": keepalive\n\n"
                if order["status"] in {"DELIVERED", "CANCELLED"}:
                    break
                await asyncio.sleep(2)
                order = await run_in_threadpool(commerce.track, uid, order_id)

        return StreamingResponse(listen(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})

    install_agent(app, authenticate)
    app.add_middleware(ApiBodyLimit)

    dist = ROOT / "frontend" / "dist"
    if (dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def frontend():
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
