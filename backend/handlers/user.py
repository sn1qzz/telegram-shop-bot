from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from db import get_or_create_user, get_user_by_telegram_id, list_orders


router = Router()


def main_menu(webapp_url: str, admin_webapp_url: str, is_admin: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🛍️ Открыть магазин", web_app=WebAppInfo(url=webapp_url))],
        [
            InlineKeyboardButton(text="💳 Баланс", callback_data="menu:balance"),
            InlineKeyboardButton(text="📦 Мои заказы", callback_data="menu:orders"),
        ],
        [
            InlineKeyboardButton(text="✨ Помощь", callback_data="menu:help"),
            InlineKeyboardButton(text="🔄 Обновить", callback_data="menu:refresh"),
        ],
    ]
    if is_admin:
        rows.append([InlineKeyboardButton(text="⚙️ Админ-панель", web_app=WebAppInfo(url=admin_webapp_url))])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def menu_text() -> str:
    return (
        "🛒 <b>Telegram Shop</b>\n\n"
        "Добро пожаловать! Здесь можно быстро открыть магазин, проверить баланс и посмотреть последние заказы.\n\n"
        "Выберите действие ниже 👇"
    )


async def send_menu(message: Message, webapp_url: str, admin_webapp_url: str, admin_id: int) -> None:
    user = get_or_create_user(
        message.from_user.id,
        first_name=message.from_user.first_name or "",
        username=message.from_user.username or "",
    )
    await message.answer(
        menu_text(),
        reply_markup=main_menu(webapp_url, admin_webapp_url, user["telegram_id"] == admin_id),
        parse_mode="HTML",
    )


@router.message(CommandStart())
async def start(message: Message, webapp_url: str, admin_webapp_url: str, admin_id: int) -> None:
    await send_menu(message, webapp_url, admin_webapp_url, admin_id)


@router.callback_query(F.data == "menu:refresh")
async def refresh_menu(callback: CallbackQuery, webapp_url: str, admin_webapp_url: str, admin_id: int) -> None:
    await callback.message.edit_text(
        menu_text(),
        reply_markup=main_menu(webapp_url, admin_webapp_url, callback.from_user.id == admin_id),
        parse_mode="HTML",
    )
    await callback.answer("Меню обновлено ✨")


@router.callback_query(F.data == "menu:balance")
async def balance_button(callback: CallbackQuery) -> None:
    user = get_user_by_telegram_id(callback.from_user.id)
    if not user:
        user = get_or_create_user(callback.from_user.id)
    await callback.answer(f"💳 Ваш баланс: {user['balance']} RUB", show_alert=True)


@router.callback_query(F.data == "menu:orders")
async def orders_button(callback: CallbackQuery) -> None:
    user = get_user_by_telegram_id(callback.from_user.id)
    if not user:
        await callback.answer("📦 Заказов пока нет", show_alert=True)
        return
    latest = list_orders(user_id=user["id"])[:5]
    if not latest:
        await callback.answer("📦 Заказов пока нет", show_alert=True)
        return
    lines = ["📦 <b>Последние заказы</b>"]
    for order in latest:
        lines.append(f"#{order['id']} • {order['total_price']} RUB • {order['status']}")
    await callback.message.answer("\n".join(lines), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "menu:help")
async def help_button(callback: CallbackQuery) -> None:
    await callback.answer(
        "🛍️ Откройте магазин, добавьте товары в корзину и оплатите балансом. Админка видна только владельцу.",
        show_alert=True,
    )
