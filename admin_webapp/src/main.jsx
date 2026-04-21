import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { api } from "./api";
import "./styles.css";

const tg = window.Telegram?.WebApp;
tg?.ready();
tg?.expand();

const emptyProduct = {
  name: "",
  price: "",
  description: "",
  category: "Other",
  image_url: "",
  stock: "10",
};

const orderStatuses = ["new", "paid", "processing", "shipped", "done", "cancelled"];

function formatPrice(value = 0) {
  return `${Number(value).toLocaleString("ru-RU")} ₽`;
}

function App() {
  const [products, setProducts] = useState([]);
  const [orders, setOrders] = useState([]);
  const [promos, setPromos] = useState([]);
  const [stats, setStats] = useState(null);
  const [form, setForm] = useState(emptyProduct);
  const [promoForm, setPromoForm] = useState({ code: "", discount_percent: "10" });
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);

  const lowStock = useMemo(() => products.filter((product) => product.stock <= 5 && product.is_active), [products]);

  async function loadData() {
    setLoading(true);
    try {
      const [productData, orderData, statsData, promoData] = await Promise.all([
        api("/api/products"),
        api("/api/admin/orders"),
        api("/api/admin/stats"),
        api("/api/admin/promos"),
      ]);
      setProducts(productData.products);
      setOrders(orderData.orders);
      setStats(statsData.stats);
      setPromos(promoData.promos);
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  async function submitProduct(event) {
    event.preventDefault();
    try {
      await api("/api/admin/products", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          price: Number(form.price),
          stock: Number(form.stock),
        }),
      });
      setForm(emptyProduct);
      setMessage("Product added");
      loadData();
    } catch (error) {
      setMessage(error.message);
    }
  }

  async function updateProduct(productId, patch) {
    try {
      const data = await api(`/api/admin/products/${productId}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      setProducts((items) => items.map((item) => (item.id === productId ? data.product : item)));
    } catch (error) {
      setMessage(error.message);
    }
  }

  async function deleteProduct(productId) {
    await api(`/api/admin/products/${productId}`, { method: "DELETE" });
    setProducts((items) => items.filter((item) => item.id !== productId));
  }

  async function changeOrderStatus(orderId, status) {
    const data = await api(`/api/admin/orders/${orderId}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    setOrders((items) => items.map((item) => (item.id === orderId ? data.order : item)));
  }

  async function submitPromo(event) {
    event.preventDefault();
    try {
      await api("/api/admin/promos", {
        method: "POST",
        body: JSON.stringify({
          code: promoForm.code,
          discount_percent: Number(promoForm.discount_percent),
        }),
      });
      setPromoForm({ code: "", discount_percent: "10" });
      setMessage("Promo created");
      loadData();
    } catch (error) {
      setMessage(error.message);
    }
  }

  if (loading) {
    return <main className="center">Загружаем админку...</main>;
  }

  return (
    <main className="app">
      <header>
        <div className="brand">
          <span className="brandMark">AD</span>
          <div>
            <h1>Shop Admin</h1>
            <p>Товары, остатки, заказы, промокоды и статистика</p>
          </div>
        </div>
      </header>

      {message && <div className="notice" onClick={() => setMessage("")}>{message}</div>}

      {stats && (
        <section className="stats">
          <article><strong>{stats.users_count}</strong><span>Пользователи</span></article>
          <article><strong>{stats.active_products}</strong><span>Товары</span></article>
          <article><strong>{stats.orders_count}</strong><span>Заказы</span></article>
          <article><strong>{formatPrice(stats.revenue)}</strong><span>Выручка</span></article>
        </section>
      )}

      {lowStock.length > 0 && (
        <section className="warning">
          Мало товара на складе: {lowStock.map((item) => `${item.name} (${item.stock})`).join(", ")}
        </section>
      )}

      <section className="panel">
        <h2>Новый товар</h2>
        <form onSubmit={submitProduct}>
          <input required placeholder="Название" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
          <input required min="0" placeholder="Цена" type="number" value={form.price} onChange={(event) => setForm({ ...form, price: event.target.value })} />
          <input placeholder="Категория" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })} />
          <input min="0" placeholder="Остаток" type="number" value={form.stock} onChange={(event) => setForm({ ...form, stock: event.target.value })} />
          <input placeholder="URL изображения" value={form.image_url} onChange={(event) => setForm({ ...form, image_url: event.target.value })} />
          <textarea placeholder="Описание" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
          <button>Добавить товар</button>
        </form>
      </section>

      <section className="panel">
        <h2>Товары</h2>
        <div className="list">
          {products.map((product) => (
            <article className="productRow" key={product.id}>
              <div className="productInfo">
                {product.image_url ? <img src={product.image_url} alt={product.name} /> : <div className="thumb">{product.name.slice(0, 2).toUpperCase()}</div>}
                <div>
                  <strong>{product.name}</strong>
                  <p>{formatPrice(product.price)} • {product.category} • остаток {product.stock}</p>
                </div>
              </div>
              <div className="productActions">
                <input type="number" min="0" defaultValue={product.stock} onBlur={(event) => updateProduct(product.id, { stock: Number(event.target.value) })} />
                <input type="number" min="0" defaultValue={product.price} onBlur={(event) => updateProduct(product.id, { price: Number(event.target.value) })} />
                <button className="danger" onClick={() => deleteProduct(product.id)}>Архив</button>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="panel">
        <h2>Промокоды</h2>
        <form className="promoForm" onSubmit={submitPromo}>
          <input required placeholder="Код" value={promoForm.code} onChange={(event) => setPromoForm({ ...promoForm, code: event.target.value })} />
          <input required min="0" max="100" type="number" value={promoForm.discount_percent} onChange={(event) => setPromoForm({ ...promoForm, discount_percent: event.target.value })} />
          <button>Создать</button>
        </form>
        <div className="chips">
          {promos.map((promo) => (
            <span key={promo.id}>{promo.code}: {promo.discount_percent}%</span>
          ))}
        </div>
      </section>

      <section className="panel">
        <h2>Заказы</h2>
        <div className="orders">
          {orders.map((order) => (
            <article className="order" key={order.id}>
              <div>
                <strong>#{order.id} • {formatPrice(order.total_price)}</strong>
                <p>Пользователь {order.telegram_id} • {order.created_at}</p>
                <p>{order.phone || "Телефон не указан"} • {order.address || "Адрес не указан"}</p>
                <ul>
                  {order.items.map((item, index) => (
                    <li key={`${order.id}-${index}`}>{item.product_name} x {item.quantity}</li>
                  ))}
                </ul>
              </div>
              <select value={order.status} onChange={(event) => changeOrderStatus(order.id, event.target.value)}>
                {orderStatuses.map((status) => <option key={status}>{status}</option>)}
              </select>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
