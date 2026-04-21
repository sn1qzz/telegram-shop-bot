# Telegram Shop Bot + WebApp

Полноценный пример Telegram-бота с WebApp-магазином, балансом, корзиной, заказами, промокодами, избранным, остатками и отдельной WebApp-админкой.

## Структура

```text
backend/
  main.py
  db.py
  handlers/
  models/
webapp/
  React WebApp магазина
admin_webapp/
  React WebApp админки
```

## Backend

Backend запускает два компонента в одном процессе:

- `aiogram 3.x` бот с inline-меню после `/start`
- `aiohttp` API для WebApp

Установка:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Заполните `.env`:

```env
BOT_TOKEN=токен_из_BotFather
WEBAPP_URL=https://your-domain.example/webapp/
ADMIN_WEBAPP_URL=https://your-domain.example/admin/
ADMIN_ID=ваш_telegram_id
API_HOST=0.0.0.0
API_PORT=8080
TOP_UP_AMOUNT=1000
```

Запуск:

```bash
python main.py
```

SQLite база создается автоматически. Если таблица `products` пустая, добавляются стартовые товары.

## API

Все `/api/*` endpoints ждут заголовок:

```text
X-Telegram-Init-Data: window.Telegram.WebApp.initData
```

Backend проверяет подпись `initData` через `BOT_TOKEN`, достает `telegram_id` и создает пользователя при первом обращении.

Основные endpoints:

- `GET /api/me` - текущий пользователь и сумма пополнения
- `GET /api/products` - список товаров
- `GET /api/cart` - корзина
- `POST /api/cart/items` - добавить товар
- `PATCH /api/cart/items/{product_id}` - изменить количество
- `DELETE /api/cart/items/{product_id}` - удалить товар из корзины
- `DELETE /api/cart` - очистить корзину
- `POST /api/cart/promo` - применить промокод к корзине
- `POST /api/favorites/{product_id}` - добавить или удалить избранное
- `POST /api/balance/topup` - пополнить баланс на фиксированную сумму
- `POST /api/orders` - оформить заказ
- `GET /api/orders` - история заказов пользователя
- `GET /api/admin/stats` - статистика админки, только `ADMIN_ID`
- `GET /api/admin/orders` - список заказов, только `ADMIN_ID`
- `POST /api/admin/products` - добавить товар, только `ADMIN_ID`
- `PATCH /api/admin/products/{product_id}` - обновить товар, только `ADMIN_ID`
- `DELETE /api/admin/products/{product_id}` - удалить товар, только `ADMIN_ID`
- `PATCH /api/admin/orders/{order_id}` - изменить статус заказа, только `ADMIN_ID`
- `GET /api/admin/promos` - список промокодов, только `ADMIN_ID`
- `POST /api/admin/promos` - создать промокод, только `ADMIN_ID`

## Добавленные функции

- Inline-меню бота вместо отдельных пользовательских slash-команд.
- Кнопки бота: магазин, баланс, последние заказы, помощь, админка.
- Поиск товаров в WebApp.
- Фильтр по категориям.
- Карточки товаров с изображением или fallback-обложкой.
- Детальная карточка товара в модальном окне.
- Избранные товары.
- История заказов пользователя.
- Оформление заказа с адресом, телефоном и комментарием.
- Промокоды со скидкой.
- Расчет subtotal, discount и total.
- Остатки товаров и запрет покупки сверх stock.
- Списание stock после заказа.
- Состав заказа в `order_items`.
- Статусы заказов.
- Админская статистика: пользователи, товары, заказы, выручка.
- Low-stock предупреждения в админке.
- Inline-редактирование цены и остатка товара в админке.
- Soft-delete товара через архивирование.

## WebApp магазина

```bash
cd webapp
npm install
copy .env.example .env
npm run dev
```

Для production:

```bash
npm run build
```

В `.env` укажите публичный адрес API:

```env
VITE_API_BASE_URL=https://your-api-domain.example
```

## Админ WebApp

```bash
cd admin_webapp
npm install
copy .env.example .env
npm run dev
```

Для production:

```bash
npm run build
```

Доступ к админским API разрешен только пользователю, чей Telegram ID равен `ADMIN_ID`.

## Подключение WebApp к боту

1. Разместите `webapp/dist` и `admin_webapp/dist` на HTTPS-домене. Telegram WebApp требует HTTPS, кроме локальной разработки через туннели.
2. Разместите backend на сервере и сделайте API доступным по HTTPS.
3. Укажите адреса в backend `.env`:

```env
WEBAPP_URL=https://your-domain.example/webapp/
ADMIN_WEBAPP_URL=https://your-domain.example/admin/
```

4. Запустите backend:

```bash
cd backend
python main.py
```

5. В Telegram отправьте боту `/start`, чтобы открыть магазин. Для админки отправьте `/admin` с аккаунта `ADMIN_ID`.

Для локального теста удобно использовать HTTPS-туннель, например ngrok или Cloudflare Tunnel, и указать публичные URL в `WEBAPP_URL`, `ADMIN_WEBAPP_URL` и `VITE_API_BASE_URL`.

## Временный запуск через ngrok

Без домена можно поднять один временный HTTPS tunnel на backend `localhost:8080`.
Backend отдает магазин из `webapp/dist` по `/`, админку из `admin_webapp/dist` по `/admin/`, а API по `/api/*`.

Установите ngrok и добавьте authtoken:

```bash
ngrok config add-authtoken YOUR_NGROK_AUTHTOKEN
```

Затем запустите помощник:

```powershell
.\scripts\start-ngrok.ps1
```

Скрипт:

- создаст `scripts/ngrok.yml` из примера, если его еще нет
- запустит tunnel `tgshop-api`
- получит публичные HTTPS URL через локальный ngrok API
- запишет URL в `backend/.env`, `webapp/.env`, `admin_webapp/.env`

Если хотите передать значения сразу:

```powershell
.\scripts\start-ngrok.ps1 -BotToken "123456:token" -AdminId "123456789"
```

После этого соберите фронты:

```powershell
cd webapp
npm install
npm run build
```

```powershell
cd admin_webapp
npm install
npm run build
```

И запустите backend:

```powershell
cd backend
pip install -r requirements.txt
python main.py
```

Важно: бесплатный ngrok обычно выдает новые URL при каждом запуске. После перезапуска ngrok заново выполните `.\scripts\start-ngrok.ps1`, пересоберите frontend, если менялся `VITE_API_BASE_URL`, и перезапустите backend.

## База данных

Создаются таблицы:

- `users (id, telegram_id, balance)`
- `products (id, name, price, description, category, image_url, stock, is_active)`
- `cart (id, user_id, product_id, quantity)`
- `orders (id, user_id, total_price, created_at, status, discount, promo_code, address, phone, comment)`
- `order_items (id, order_id, product_id, product_name, unit_price, quantity)`
- `favorites (id, user_id, product_id, created_at)`
- `promo_codes (id, code, discount_percent, is_active, created_at)`

Старые таблицы мигрируются автоматически при запуске backend.
