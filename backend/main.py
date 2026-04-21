import asyncio
import hashlib
import hmac
import json
import os
from typing import Any
from urllib.parse import parse_qsl

from aiohttp import web
from aiogram import Bot, Dispatcher
from dotenv import load_dotenv

import db
from handlers import router as user_router


load_dotenv()

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEBAPP_DIST = os.path.join(ROOT_DIR, "webapp", "dist")
ADMIN_DIST = os.path.join(ROOT_DIR, "admin_webapp", "dist")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://example.com")
ADMIN_WEBAPP_URL = os.getenv("ADMIN_WEBAPP_URL", WEBAPP_URL)
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8080"))
TOP_UP_AMOUNT = int(os.getenv("TOP_UP_AMOUNT", "1000"))


def json_response(data: Any, status: int = 200) -> web.Response:
    return web.json_response(data, status=status, dumps=lambda value: json.dumps(value, ensure_ascii=False))


def validate_init_data(init_data: str) -> dict[str, Any]:
    if not BOT_TOKEN:
        raise web.HTTPUnauthorized(text="BOT_TOKEN is not configured")
    if not init_data:
        raise web.HTTPUnauthorized(text="Missing Telegram initData")

    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise web.HTTPUnauthorized(text="Missing initData hash")

    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise web.HTTPUnauthorized(text="Invalid initData signature")

    user_raw = parsed.get("user")
    if not user_raw:
        raise web.HTTPUnauthorized(text="Missing Telegram user")

    try:
        user = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise web.HTTPUnauthorized(text="Invalid Telegram user payload") from exc

    telegram_id = int(user["id"])
    return db.get_or_create_user(
        telegram_id,
        first_name=str(user.get("first_name", "")),
        username=str(user.get("username", "")),
    )


@web.middleware
async def cors_middleware(request: web.Request, handler):
    if request.method == "OPTIONS":
        response = web.Response()
    else:
        response = await handler(request)

    response.headers["Access-Control-Allow-Origin"] = request.headers.get("Origin", "*")
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Telegram-Init-Data"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
    return response


@web.middleware
async def auth_middleware(request: web.Request, handler):
    if request.path.startswith("/api/"):
        init_data = request.headers.get("X-Telegram-Init-Data", "")
        request["user"] = validate_init_data(init_data)
    return await handler(request)


def current_user(request: web.Request) -> dict[str, Any]:
    return request["user"]


def require_admin(request: web.Request) -> None:
    user = current_user(request)
    if not ADMIN_ID or int(user["telegram_id"]) != ADMIN_ID:
        raise web.HTTPForbidden(text="Admin access required")


async def get_me(request: web.Request) -> web.Response:
    user = current_user(request)
    return json_response({
        "user": user,
        "top_up_amount": TOP_UP_AMOUNT,
        "favorite_ids": db.list_favorite_ids(user["id"]),
    })


async def get_products(request: web.Request) -> web.Response:
    return json_response({
        "products": db.list_products(),
        "categories": db.list_categories(),
    })


async def get_cart(request: web.Request) -> web.Response:
    user = current_user(request)
    return json_response(db.cart_payload(user["id"]))


async def add_cart_item(request: web.Request) -> web.Response:
    user = current_user(request)
    payload = await request.json()
    product_id = int(payload.get("product_id", 0))
    quantity = max(1, int(payload.get("quantity", 1)))
    try:
        cart = db.add_to_cart(user["id"], product_id, quantity)
    except ValueError as exc:
        return json_response({"error": str(exc)}, status=400)
    return json_response(cart)


async def update_cart_item(request: web.Request) -> web.Response:
    user = current_user(request)
    product_id = int(request.match_info["product_id"])
    payload = await request.json()
    quantity = int(payload.get("quantity", 0))
    try:
        cart = db.set_cart_quantity(user["id"], product_id, quantity)
    except ValueError as exc:
        return json_response({"error": str(exc)}, status=400)
    return json_response(cart)


async def delete_cart_item(request: web.Request) -> web.Response:
    user = current_user(request)
    product_id = int(request.match_info["product_id"])
    return json_response(db.remove_from_cart(user["id"], product_id))


async def clear_cart(request: web.Request) -> web.Response:
    user = current_user(request)
    return json_response(db.clear_cart(user["id"]))


async def top_up_balance(request: web.Request) -> web.Response:
    user = current_user(request)
    updated_user = db.top_up_balance(user["id"], TOP_UP_AMOUNT)
    return json_response({"user": updated_user, "amount": TOP_UP_AMOUNT})


async def checkout(request: web.Request) -> web.Response:
    user = current_user(request)
    payload = await request.json() if request.can_read_body else {}
    try:
        order = db.create_order_from_cart(
            user["id"],
            address=str(payload.get("address", "")).strip(),
            phone=str(payload.get("phone", "")).strip(),
            comment=str(payload.get("comment", "")).strip(),
            promo_code=str(payload.get("promo_code", "")).strip(),
        )
    except ValueError as exc:
        return json_response({"error": str(exc)}, status=400)
    updated_user = db.get_user(user["id"])
    return json_response({"order": order, "user": updated_user})


async def apply_promo(request: web.Request) -> web.Response:
    user = current_user(request)
    payload = await request.json()
    promo_code = str(payload.get("promo_code", "")).strip()
    promo = db.get_promo(promo_code)
    if not promo:
        return json_response({"error": "Promo code not found"}, status=404)
    return json_response(db.cart_payload(user["id"], promo_code=promo_code))


async def toggle_favorite(request: web.Request) -> web.Response:
    user = current_user(request)
    product_id = int(request.match_info["product_id"])
    return json_response(db.toggle_favorite(user["id"], product_id))


async def user_orders(request: web.Request) -> web.Response:
    user = current_user(request)
    return json_response({"orders": db.list_orders(user_id=user["id"])})


async def admin_orders(request: web.Request) -> web.Response:
    require_admin(request)
    return json_response({"orders": db.list_orders()})


async def admin_stats(request: web.Request) -> web.Response:
    require_admin(request)
    return json_response({"stats": db.admin_stats()})


async def admin_create_product(request: web.Request) -> web.Response:
    require_admin(request)
    payload = await request.json()
    name = str(payload.get("name", "")).strip()
    price = int(payload.get("price", 0))
    if not name or price < 0:
        return json_response({"error": "Name and non-negative price are required"}, status=400)
    product = db.create_product({
        "name": name,
        "price": price,
        "description": str(payload.get("description", "")).strip(),
        "category": str(payload.get("category", "Other")).strip() or "Other",
        "image_url": str(payload.get("image_url", "")).strip(),
        "stock": max(0, int(payload.get("stock", 0))),
    })
    return json_response({"product": product}, status=201)


async def admin_update_product(request: web.Request) -> web.Response:
    require_admin(request)
    product_id = int(request.match_info["product_id"])
    payload = await request.json()
    data: dict[str, Any] = {}
    for key in ("name", "description", "category", "image_url"):
        if key in payload:
            data[key] = str(payload[key]).strip()
    for key in ("price", "stock", "is_active"):
        if key in payload:
            data[key] = int(payload[key])
    product = db.update_product(product_id, data)
    if not product:
        return json_response({"error": "Product not found"}, status=404)
    return json_response({"product": product})


async def admin_delete_product(request: web.Request) -> web.Response:
    require_admin(request)
    product_id = int(request.match_info["product_id"])
    deleted = db.delete_product(product_id)
    if not deleted:
        return json_response({"error": "Product not found"}, status=404)
    return json_response({"ok": True})


async def admin_update_order(request: web.Request) -> web.Response:
    require_admin(request)
    order_id = int(request.match_info["order_id"])
    payload = await request.json()
    try:
        order = db.update_order_status(order_id, str(payload.get("status", "")))
    except ValueError as exc:
        return json_response({"error": str(exc)}, status=400)
    return json_response({"order": order})


async def admin_promos(request: web.Request) -> web.Response:
    require_admin(request)
    return json_response({"promos": db.list_promos()})


async def admin_create_promo(request: web.Request) -> web.Response:
    require_admin(request)
    payload = await request.json()
    try:
        promo = db.create_promo(
            str(payload.get("code", "")).strip(),
            max(0, min(100, int(payload.get("discount_percent", 0)))),
        )
    except (ValueError, TypeError) as exc:
        return json_response({"error": str(exc)}, status=400)
    except Exception as exc:
        return json_response({"error": "Promo code already exists"}, status=400)
    return json_response({"promo": promo}, status=201)


def create_api_app() -> web.Application:
    app = web.Application(middlewares=[cors_middleware, auth_middleware])
    app.router.add_get("/api/me", get_me)
    app.router.add_get("/api/products", get_products)
    app.router.add_get("/api/cart", get_cart)
    app.router.add_post("/api/cart/items", add_cart_item)
    app.router.add_patch("/api/cart/items/{product_id}", update_cart_item)
    app.router.add_delete("/api/cart/items/{product_id}", delete_cart_item)
    app.router.add_delete("/api/cart", clear_cart)
    app.router.add_post("/api/cart/promo", apply_promo)
    app.router.add_post("/api/favorites/{product_id}", toggle_favorite)
    app.router.add_post("/api/balance/topup", top_up_balance)
    app.router.add_post("/api/orders", checkout)
    app.router.add_get("/api/orders", user_orders)
    app.router.add_get("/api/admin/stats", admin_stats)
    app.router.add_get("/api/admin/orders", admin_orders)
    app.router.add_post("/api/admin/products", admin_create_product)
    app.router.add_patch("/api/admin/products/{product_id}", admin_update_product)
    app.router.add_delete("/api/admin/products/{product_id}", admin_delete_product)
    app.router.add_patch("/api/admin/orders/{order_id}", admin_update_order)
    app.router.add_get("/api/admin/promos", admin_promos)
    app.router.add_post("/api/admin/promos", admin_create_promo)
    if os.path.exists(ADMIN_DIST):
        app.router.add_static("/admin/assets", os.path.join(ADMIN_DIST, "assets"))
        app.router.add_get("/admin", lambda request: web.FileResponse(os.path.join(ADMIN_DIST, "index.html")))
        app.router.add_get("/admin/", lambda request: web.FileResponse(os.path.join(ADMIN_DIST, "index.html")))
    if os.path.exists(WEBAPP_DIST):
        app.router.add_static("/assets", os.path.join(WEBAPP_DIST, "assets"))
        app.router.add_get("/", lambda request: web.FileResponse(os.path.join(WEBAPP_DIST, "index.html")))
    return app


async def run_api() -> None:
    runner = web.AppRunner(create_api_app())
    await runner.setup()
    site = web.TCPSite(runner, API_HOST, API_PORT)
    await site.start()
    print(f"API started on http://{API_HOST}:{API_PORT}")
    await asyncio.Event().wait()


async def run_bot() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Set BOT_TOKEN environment variable")

    bot = Bot(BOT_TOKEN)
    dispatcher = Dispatcher(webapp_url=WEBAPP_URL, admin_id=ADMIN_ID, admin_webapp_url=ADMIN_WEBAPP_URL)
    dispatcher.include_router(user_router)
    await dispatcher.start_polling(bot)


async def main() -> None:
    db.init_db()
    await asyncio.gather(run_api(), run_bot())


if __name__ == "__main__":
    asyncio.run(main())
