const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || window.location.origin;

function getInitData() {
  return window.Telegram?.WebApp?.initData || "";
}

export async function api(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      "X-Telegram-Init-Data": getInitData(),
      ...(options.headers || {}),
    },
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || data.message || response.statusText);
  }
  return data;
}
