import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DB_PATH", BASE_DIR / "shop.db"))


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def rows_to_list(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                balance INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                price INTEGER NOT NULL CHECK(price >= 0),
                description TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS cart (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                UNIQUE(user_id, product_id),
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                total_price INTEGER NOT NULL CHECK(total_price >= 0),
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(user_id, product_id),
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER,
                product_name TEXT NOT NULL,
                unit_price INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE,
                FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS promo_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                discount_percent INTEGER NOT NULL CHECK(discount_percent >= 0 AND discount_percent <= 100),
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
            """
        )

        ensure_column(conn, "users", "first_name", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "users", "username", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "products", "category", "TEXT NOT NULL DEFAULT 'Other'")
        ensure_column(conn, "products", "image_url", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "products", "stock", "INTEGER NOT NULL DEFAULT 100")
        ensure_column(conn, "products", "is_active", "INTEGER NOT NULL DEFAULT 1")
        ensure_column(conn, "orders", "status", "TEXT NOT NULL DEFAULT 'new'")
        ensure_column(conn, "orders", "discount", "INTEGER NOT NULL DEFAULT 0")
        ensure_column(conn, "orders", "promo_code", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "orders", "address", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "orders", "phone", "TEXT NOT NULL DEFAULT ''")
        ensure_column(conn, "orders", "comment", "TEXT NOT NULL DEFAULT ''")

        product_count = conn.execute("SELECT COUNT(*) AS count FROM products").fetchone()["count"]
        if product_count == 0:
            conn.executemany(
                """
                INSERT INTO products (name, price, description, category, image_url, stock, is_active)
                VALUES (?, ?, ?, ?, ?, ?, 1)
                """,
                [
                    ("Telegram Premium", 499, "Gift subscription for one month.", "Digital", "", 50),
                    ("Sticker Pack", 199, "Unique sticker pack for chats.", "Digital", "", 100),
                    ("Club Access", 999, "Monthly access to a private channel.", "Subscriptions", "", 30),
                ],
            )

        promo_count = conn.execute("SELECT COUNT(*) AS count FROM promo_codes").fetchone()["count"]
        if promo_count == 0:
            conn.execute(
                "INSERT INTO promo_codes (code, discount_percent, is_active, created_at) VALUES (?, ?, 1, ?)",
                ("WELCOME10", 10, datetime.utcnow().isoformat(timespec="seconds")),
            )


def get_or_create_user(telegram_id: int, first_name: str = "", username: str = "") -> dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, telegram_id, balance, first_name, username FROM users WHERE telegram_id = ?",
            (telegram_id,),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE users SET first_name = ?, username = ? WHERE id = ?",
                (first_name or row["first_name"], username or row["username"], row["id"]),
            )
            return dict(conn.execute(
                "SELECT id, telegram_id, balance, first_name, username FROM users WHERE id = ?",
                (row["id"],),
            ).fetchone())

        cursor = conn.execute(
            "INSERT INTO users (telegram_id, balance, first_name, username) VALUES (?, 0, ?, ?)",
            (telegram_id, first_name, username),
        )
        return {
            "id": cursor.lastrowid,
            "telegram_id": telegram_id,
            "balance": 0,
            "first_name": first_name,
            "username": username,
        }


def get_user(user_id: int) -> dict[str, Any] | None:
    with get_connection() as conn:
        return row_to_dict(conn.execute(
            "SELECT id, telegram_id, balance, first_name, username FROM users WHERE id = ?",
            (user_id,),
        ).fetchone())


def get_user_by_telegram_id(telegram_id: int) -> dict[str, Any] | None:
    with get_connection() as conn:
        return row_to_dict(conn.execute(
            "SELECT id, telegram_id, balance, first_name, username FROM users WHERE telegram_id = ?",
            (telegram_id,),
        ).fetchone())


def list_products(include_inactive: bool = False) -> list[dict[str, Any]]:
    with get_connection() as conn:
        where = "" if include_inactive else "WHERE is_active = 1"
        rows = conn.execute(
            f"""
            SELECT id, name, price, description, category, image_url, stock, is_active
            FROM products
            {where}
            ORDER BY id DESC
            """
        ).fetchall()
        return rows_to_list(rows)


def list_categories() -> list[str]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT category FROM products WHERE is_active = 1 ORDER BY category"
        ).fetchall()
        return [row["category"] for row in rows]


def create_product(data: dict[str, Any]) -> dict[str, Any]:
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO products (name, price, description, category, image_url, stock, is_active)
            VALUES (?, ?, ?, ?, ?, ?, 1)
            """,
            (
                data["name"],
                data["price"],
                data.get("description", ""),
                data.get("category", "Other") or "Other",
                data.get("image_url", ""),
                data.get("stock", 0),
            ),
        )
        row = conn.execute(
            """
            SELECT id, name, price, description, category, image_url, stock, is_active
            FROM products
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)


def get_product(product_id: int, include_inactive: bool = False) -> dict[str, Any] | None:
    with get_connection() as conn:
        inactive_filter = "" if include_inactive else "AND is_active = 1"
        return row_to_dict(conn.execute(
            f"""
            SELECT id, name, price, description, category, image_url, stock, is_active
            FROM products
            WHERE id = ? {inactive_filter}
            """,
            (product_id,),
        ).fetchone())


def update_product(product_id: int, data: dict[str, Any]) -> dict[str, Any] | None:
    allowed = ["name", "price", "description", "category", "image_url", "stock", "is_active"]
    updates = {key: data[key] for key in allowed if key in data}
    if not updates:
        return get_product(product_id, include_inactive=True)
    assignments = ", ".join(f"{key} = ?" for key in updates)
    values = list(updates.values()) + [product_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE products SET {assignments} WHERE id = ?", values)
    return get_product(product_id, include_inactive=True)


def delete_product(product_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.execute("UPDATE products SET is_active = 0 WHERE id = ?", (product_id,))
        conn.execute("DELETE FROM cart WHERE product_id = ?", (product_id,))
        return cursor.rowcount > 0


def get_cart(user_id: int) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                cart.id,
                cart.product_id,
                cart.quantity,
                products.name,
                products.price,
                products.description,
                products.category,
                products.image_url,
                products.stock,
                products.price * cart.quantity AS line_total
            FROM cart
            JOIN products ON products.id = cart.product_id
            WHERE cart.user_id = ? AND products.is_active = 1
            ORDER BY cart.id DESC
            """,
            (user_id,),
        ).fetchall()
        return rows_to_list(rows)


def cart_payload(user_id: int, promo_code: str = "") -> dict[str, Any]:
    items = get_cart(user_id)
    subtotal = sum(item["line_total"] for item in items)
    promo = get_promo(promo_code) if promo_code else None
    discount = subtotal * promo["discount_percent"] // 100 if promo else 0
    return {
        "items": items,
        "subtotal": subtotal,
        "discount": discount,
        "total": max(0, subtotal - discount),
        "promo": promo,
    }


def add_to_cart(user_id: int, product_id: int, quantity: int = 1) -> dict[str, Any]:
    with get_connection() as conn:
        product = conn.execute(
            "SELECT id, stock, is_active FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if not product or not product["is_active"]:
            raise ValueError("Product not found")
        current = conn.execute(
            "SELECT quantity FROM cart WHERE user_id = ? AND product_id = ?",
            (user_id, product_id),
        ).fetchone()
        next_quantity = quantity + (current["quantity"] if current else 0)
        if product["stock"] < next_quantity:
            raise ValueError("Not enough stock")
        conn.execute(
            """
            INSERT INTO cart (user_id, product_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, product_id)
            DO UPDATE SET quantity = excluded.quantity
            """,
            (user_id, product_id, next_quantity),
        )
    return cart_payload(user_id)


def set_cart_quantity(user_id: int, product_id: int, quantity: int) -> dict[str, Any]:
    with get_connection() as conn:
        if quantity <= 0:
            conn.execute("DELETE FROM cart WHERE user_id = ? AND product_id = ?", (user_id, product_id))
        else:
            product = conn.execute("SELECT stock FROM products WHERE id = ?", (product_id,)).fetchone()
            if not product:
                raise ValueError("Product not found")
            if product["stock"] < quantity:
                raise ValueError("Not enough stock")
            conn.execute(
                "UPDATE cart SET quantity = ? WHERE user_id = ? AND product_id = ?",
                (quantity, user_id, product_id),
            )
    return cart_payload(user_id)


def remove_from_cart(user_id: int, product_id: int) -> dict[str, Any]:
    with get_connection() as conn:
        conn.execute("DELETE FROM cart WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    return cart_payload(user_id)


def clear_cart(user_id: int) -> dict[str, Any]:
    with get_connection() as conn:
        conn.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))
    return cart_payload(user_id)


def top_up_balance(user_id: int, amount: int) -> dict[str, Any]:
    with get_connection() as conn:
        conn.execute("UPDATE users SET balance = balance + ? WHERE id = ?", (amount, user_id))
        return dict(conn.execute(
            "SELECT id, telegram_id, balance, first_name, username FROM users WHERE id = ?",
            (user_id,),
        ).fetchone())


def get_promo(code: str) -> dict[str, Any] | None:
    normalized = code.strip().upper()
    if not normalized:
        return None
    with get_connection() as conn:
        return row_to_dict(conn.execute(
            """
            SELECT id, code, discount_percent, is_active, created_at
            FROM promo_codes
            WHERE code = ? AND is_active = 1
            """,
            (normalized,),
        ).fetchone())


def list_promos() -> list[dict[str, Any]]:
    with get_connection() as conn:
        return rows_to_list(conn.execute(
            "SELECT id, code, discount_percent, is_active, created_at FROM promo_codes ORDER BY id DESC"
        ).fetchall())


def create_promo(code: str, discount_percent: int) -> dict[str, Any]:
    normalized = code.strip().upper()
    if not normalized:
        raise ValueError("Promo code is required")
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO promo_codes (code, discount_percent, is_active, created_at) VALUES (?, ?, 1, ?)",
            (normalized, discount_percent, datetime.utcnow().isoformat(timespec="seconds")),
        )
        return row_to_dict(conn.execute(
            "SELECT id, code, discount_percent, is_active, created_at FROM promo_codes WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone())


def toggle_favorite(user_id: int, product_id: int) -> dict[str, Any]:
    now = datetime.utcnow().isoformat(timespec="seconds")
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM favorites WHERE user_id = ? AND product_id = ?",
            (user_id, product_id),
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM favorites WHERE id = ?", (existing["id"],))
            is_favorite = False
        else:
            conn.execute(
                "INSERT INTO favorites (user_id, product_id, created_at) VALUES (?, ?, ?)",
                (user_id, product_id, now),
            )
            is_favorite = True
    return {"product_id": product_id, "is_favorite": is_favorite}


def list_favorite_ids(user_id: int) -> list[int]:
    with get_connection() as conn:
        rows = conn.execute("SELECT product_id FROM favorites WHERE user_id = ?", (user_id,)).fetchall()
        return [row["product_id"] for row in rows]


def create_order_from_cart(
    user_id: int,
    address: str = "",
    phone: str = "",
    comment: str = "",
    promo_code: str = "",
) -> dict[str, Any]:
    with get_connection() as conn:
        cart_rows = conn.execute(
            """
            SELECT cart.product_id, cart.quantity, products.name, products.price, products.stock
            FROM cart
            JOIN products ON products.id = cart.product_id
            WHERE cart.user_id = ? AND products.is_active = 1
            """,
            (user_id,),
        ).fetchall()
        if not cart_rows:
            raise ValueError("Cart is empty")
        for row in cart_rows:
            if row["stock"] < row["quantity"]:
                raise ValueError(f"Not enough stock for {row['name']}")

        subtotal = sum(row["price"] * row["quantity"] for row in cart_rows)
        promo = get_promo(promo_code) if promo_code else None
        discount = subtotal * promo["discount_percent"] // 100 if promo else 0
        total_price = max(0, subtotal - discount)
        user = conn.execute("SELECT id, balance FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise ValueError("User not found")
        if user["balance"] < total_price:
            raise ValueError("Not enough balance")

        conn.execute("UPDATE users SET balance = balance - ? WHERE id = ?", (total_price, user_id))
        cursor = conn.execute(
            """
            INSERT INTO orders
                (user_id, total_price, created_at, status, discount, promo_code, address, phone, comment)
            VALUES (?, ?, ?, 'new', ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                total_price,
                datetime.utcnow().isoformat(timespec="seconds"),
                discount,
                promo["code"] if promo else "",
                address,
                phone,
                comment,
            ),
        )
        order_id = cursor.lastrowid
        for row in cart_rows:
            conn.execute(
                """
                INSERT INTO order_items (order_id, product_id, product_name, unit_price, quantity)
                VALUES (?, ?, ?, ?, ?)
                """,
                (order_id, row["product_id"], row["name"], row["price"], row["quantity"]),
            )
            conn.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ?",
                (row["quantity"], row["product_id"]),
            )
        conn.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))
    return get_order(order_id)


def get_order(order_id: int) -> dict[str, Any]:
    with get_connection() as conn:
        order = dict(conn.execute(
            """
            SELECT orders.*, users.telegram_id, users.first_name, users.username
            FROM orders
            JOIN users ON users.id = orders.user_id
            WHERE orders.id = ?
            """,
            (order_id,),
        ).fetchone())
        items = rows_to_list(conn.execute(
            "SELECT product_id, product_name, unit_price, quantity FROM order_items WHERE order_id = ?",
            (order_id,),
        ).fetchall())
        order["items"] = items
        return order


def list_orders(user_id: int | None = None) -> list[dict[str, Any]]:
    with get_connection() as conn:
        where = "WHERE orders.user_id = ?" if user_id else ""
        params = (user_id,) if user_id else ()
        rows = conn.execute(
            f"""
            SELECT orders.*, users.telegram_id, users.first_name, users.username
            FROM orders
            JOIN users ON users.id = orders.user_id
            {where}
            ORDER BY orders.id DESC
            """,
            params,
        ).fetchall()
        orders = rows_to_list(rows)
        for order in orders:
            order["items"] = rows_to_list(conn.execute(
                "SELECT product_id, product_name, unit_price, quantity FROM order_items WHERE order_id = ?",
                (order["id"],),
            ).fetchall())
        return orders


def update_order_status(order_id: int, status: str) -> dict[str, Any] | None:
    allowed = {"new", "paid", "processing", "shipped", "done", "cancelled"}
    if status not in allowed:
        raise ValueError("Invalid status")
    with get_connection() as conn:
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    return get_order(order_id)


def admin_stats() -> dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM users) AS users_count,
                (SELECT COUNT(*) FROM products WHERE is_active = 1) AS active_products,
                (SELECT COUNT(*) FROM orders) AS orders_count,
                (SELECT COALESCE(SUM(total_price), 0) FROM orders WHERE status != 'cancelled') AS revenue,
                (SELECT COUNT(*) FROM products WHERE is_active = 1 AND stock <= 5) AS low_stock_count
            """
        ).fetchone()
        low_stock = rows_to_list(conn.execute(
            """
            SELECT id, name, stock
            FROM products
            WHERE is_active = 1 AND stock <= 5
            ORDER BY stock ASC, id DESC
            """
        ).fetchall())
        stats = dict(row)
        stats["low_stock"] = low_stock
        return stats
