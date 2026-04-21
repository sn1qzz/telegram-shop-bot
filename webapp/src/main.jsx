import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { api } from "./api";
import "./styles.css";

const tg = window.Telegram?.WebApp;
tg?.ready();
tg?.expand();

function formatPrice(value = 0) {
  return `${Number(value).toLocaleString("ru-RU")} ₽`;
}

function ProductImage({ product }) {
  if (product.image_url) {
    return <img className="productImage" src={product.image_url} alt={product.name} />;
  }
  return <div className="productImage placeholder"><span>{product.name.slice(0, 2).toUpperCase()}</span></div>;
}

function App() {
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [favoriteIds, setFavoriteIds] = useState([]);
  const [orders, setOrders] = useState([]);
  const [cart, setCart] = useState({ items: [], subtotal: 0, discount: 0, total: 0 });
  const [profile, setProfile] = useState(null);
  const [view, setView] = useState("catalog");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("All");
  const [promoCode, setPromoCode] = useState("");
  const [checkoutForm, setCheckoutForm] = useState({ address: "", phone: "", comment: "" });
  const [selectedProduct, setSelectedProduct] = useState(null);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");

  const cartCount = useMemo(
    () => cart.items.reduce((sum, item) => sum + item.quantity, 0),
    [cart.items],
  );

  const filteredProducts = useMemo(() => {
    return products.filter((product) => {
      const matchesCategory = category === "All" || product.category === category;
      const text = `${product.name} ${product.description}`.toLowerCase();
      return matchesCategory && text.includes(query.toLowerCase());
    });
  }, [products, query, category]);

  async function loadAll() {
    setLoading(true);
    try {
      const [me, productData, cartData, orderData] = await Promise.all([
        api("/api/me"),
        api("/api/products"),
        api("/api/cart"),
        api("/api/orders"),
      ]);
      setProfile(me);
      setFavoriteIds(me.favorite_ids || []);
      setProducts(productData.products);
      setCategories(["All", ...(productData.categories || [])]);
      setCart(cartData);
      setOrders(orderData.orders);
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function addToCart(productId) {
    try {
      const data = await api("/api/cart/items", {
        method: "POST",
        body: JSON.stringify({ product_id: productId, quantity: 1 }),
      });
      setCart(data);
      setMessage("Added to cart");
    } catch (error) {
      setMessage(error.message);
    }
  }

  async function changeQuantity(productId, quantity) {
    try {
      const data = await api(`/api/cart/items/${productId}`, {
        method: "PATCH",
        body: JSON.stringify({ quantity }),
      });
      setCart(data);
    } catch (error) {
      setMessage(error.message);
    }
  }

  async function clearCart() {
    const data = await api("/api/cart", { method: "DELETE" });
    setCart(data);
  }

  async function toggleFavorite(productId) {
    const data = await api(`/api/favorites/${productId}`, { method: "POST" });
    setFavoriteIds((ids) => (
      data.is_favorite ? [...ids, productId] : ids.filter((id) => id !== productId)
    ));
  }

  async function applyPromo() {
    try {
      const data = await api("/api/cart/promo", {
        method: "POST",
        body: JSON.stringify({ promo_code: promoCode }),
      });
      setCart(data);
      setMessage(`Promo applied: ${data.promo.code}`);
    } catch (error) {
      setMessage(error.message);
    }
  }

  async function topUp() {
    const data = await api("/api/balance/topup", { method: "POST" });
    setProfile((current) => ({ ...current, user: data.user }));
    setMessage(`Balance topped up by ${formatPrice(data.amount)}`);
  }

  async function checkout() {
    try {
      const data = await api("/api/orders", {
        method: "POST",
        body: JSON.stringify({ ...checkoutForm, promo_code: promoCode }),
      });
      setProfile((current) => ({ ...current, user: data.user }));
      setCart({ items: [], subtotal: 0, discount: 0, total: 0 });
      setPromoCode("");
      setCheckoutForm({ address: "", phone: "", comment: "" });
      setMessage(`Order #${data.order.id} created`);
      setOrders((items) => [data.order, ...items]);
      setView("orders");
    } catch (error) {
      setMessage(error.message);
    }
  }

  if (loading) {
    return <main className="center">Загружаем витрину...</main>;
  }

  return (
    <main className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brandMark">TS</span>
          <div>
            <h1>Telegram Shop</h1>
            <p>Баланс: {formatPrice(profile?.user.balance || 0)}</p>
          </div>
        </div>
        <button className="secondary" onClick={topUp}>Пополнить</button>
      </header>

      {message && <div className="notice" onClick={() => setMessage("")}>{message}</div>}

      <nav className="tabs">
        <button className={view === "catalog" ? "active" : ""} onClick={() => setView("catalog")}>Каталог</button>
        <button className={view === "favorites" ? "active" : ""} onClick={() => setView("favorites")}>Избранное</button>
        <button className={view === "cart" ? "active" : ""} onClick={() => setView("cart")}>Корзина ({cartCount})</button>
        <button className={view === "orders" ? "active" : ""} onClick={() => setView("orders")}>Заказы</button>
      </nav>

      {(view === "catalog" || view === "favorites") && (
        <>
          <section className="filters">
            <input placeholder="Поиск по товарам" value={query} onChange={(event) => setQuery(event.target.value)} />
            <select value={category} onChange={(event) => setCategory(event.target.value)}>
              {categories.map((item) => <option key={item}>{item}</option>)}
            </select>
          </section>

          <section className="grid">
            {filteredProducts
              .filter((product) => view === "catalog" || favoriteIds.includes(product.id))
              .map((product) => (
                <article className="card" key={product.id}>
                  <ProductImage product={product} />
                  <div className="cardBody" onClick={() => setSelectedProduct(product)}>
                    <span className="tag">{product.category}</span>
                    <h2>{product.name}</h2>
                    <p>{product.description}</p>
                    <small>{product.stock > 0 ? `Осталось: ${product.stock}` : "Нет в наличии"}</small>
                  </div>
                  <div className="cardFooter">
                    <strong>{formatPrice(product.price)}</strong>
                    <button className="iconButton" onClick={() => toggleFavorite(product.id)}>
                      {favoriteIds.includes(product.id) ? "★" : "☆"}
                    </button>
                    <button disabled={product.stock <= 0} onClick={() => addToCart(product.id)}>В корзину</button>
                  </div>
                </article>
              ))}
          </section>
        </>
      )}

      {view === "cart" && (
        <section className="cart">
          {cart.items.length === 0 && <p className="empty">Корзина пока пустая</p>}
          {cart.items.map((item) => (
            <article className="cartItem" key={item.product_id}>
              <div>
                <h2>{item.name}</h2>
                <p>{formatPrice(item.price)} за шт. • на складе {item.stock}</p>
              </div>
              <div className="quantity">
                <button onClick={() => changeQuantity(item.product_id, item.quantity - 1)}>-</button>
                <span>{item.quantity}</span>
                <button onClick={() => changeQuantity(item.product_id, item.quantity + 1)}>+</button>
              </div>
            </article>
          ))}

          <section className="checkoutForm">
            <div className="promo">
              <input placeholder="Промокод" value={promoCode} onChange={(event) => setPromoCode(event.target.value)} />
              <button disabled={!promoCode} onClick={applyPromo}>Применить</button>
            </div>
            <input placeholder="Адрес доставки" value={checkoutForm.address} onChange={(event) => setCheckoutForm({ ...checkoutForm, address: event.target.value })} />
            <input placeholder="Телефон" value={checkoutForm.phone} onChange={(event) => setCheckoutForm({ ...checkoutForm, phone: event.target.value })} />
            <textarea placeholder="Комментарий к заказу" value={checkoutForm.comment} onChange={(event) => setCheckoutForm({ ...checkoutForm, comment: event.target.value })} />
          </section>

          <footer className="checkout">
            <div>
              <p>Сумма: {formatPrice(cart.subtotal || cart.total)}</p>
              <p>Скидка: {formatPrice(cart.discount || 0)}</p>
              <strong>Итого: {formatPrice(cart.total)}</strong>
            </div>
            <div className="checkoutActions">
              <button className="secondary" disabled={!cart.items.length} onClick={clearCart}>Очистить</button>
              <button disabled={!cart.items.length} onClick={checkout}>Оформить</button>
            </div>
          </footer>
        </section>
      )}

      {view === "orders" && (
        <section className="orders">
          {orders.length === 0 && <p className="empty">Заказов пока нет</p>}
          {orders.map((order) => (
            <article className="order" key={order.id}>
              <div className="orderHead">
                <strong>Заказ #{order.id}</strong>
                <span className={`status ${order.status}`}>{order.status}</span>
              </div>
              <p>{formatPrice(order.total_price)} • {order.created_at}</p>
              <ul>
                {order.items.map((item, index) => (
                  <li key={`${order.id}-${index}`}>{item.product_name} x {item.quantity}</li>
                ))}
              </ul>
            </article>
          ))}
        </section>
      )}

      {selectedProduct && (
        <div className="modalBackdrop" onClick={() => setSelectedProduct(null)}>
          <article className="modal" onClick={(event) => event.stopPropagation()}>
            <ProductImage product={selectedProduct} />
            <h2>{selectedProduct.name}</h2>
            <p>{selectedProduct.description}</p>
              <p>Категория: {selectedProduct.category}</p>
              <p>Остаток: {selectedProduct.stock}</p>
              <div className="cardFooter">
                <strong>{formatPrice(selectedProduct.price)}</strong>
              <button onClick={() => addToCart(selectedProduct.id)}>В корзину</button>
            </div>
          </article>
        </div>
      )}
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
