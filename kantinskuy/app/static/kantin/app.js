(() => {
  "use strict";

  // ------------------------------------------------------------------ konteks & konstanta
  const dashboardContext = JSON.parse(document.getElementById("dashboard-context").textContent);
  const role = dashboardContext.role; // customer (tanpa login) | seller | admin
  const isCustomer = role === "customer";
  const accountName = dashboardContext.full_name || "";
  const firstName = accountName.trim().split(/\s+/)[0] || accountName;
  // Pelanggan tidak punya akun: pesanan dikenali lewat ID acak yang disimpan di browser ini.
  const deviceId = (() => {
    const make = () => {
      const bytes = new Uint8Array(16);
      window.crypto.getRandomValues(bytes);
      return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
    };
    try {
      let id = window.localStorage.getItem("kantinskuy-device");
      if (!id || !/^[A-Za-z0-9_-]{16,64}$/.test(id)) { id = make(); window.localStorage.setItem("kantinskuy-device", id); }
      return id;
    } catch (error) { return make(); }
  })();
  const remembered = (key) => { try { return window.localStorage.getItem(key) || ""; } catch (error) { return ""; } };
  const remember = (key, value) => { try { window.localStorage.setItem(key, value); } catch (error) { /* abaikan */ } };
  const TZ = "Asia/Jakarta";
  const CATEGORIES = ["Makanan Berat", "Makanan Ringan", "Minuman"];
  const CATEGORY_ICONS = { "Makanan Berat": "🍱", "Makanan Ringan": "🥐", Minuman: "🥤" };
  const ACTIVE_STATUSES = ["Menunggu Konfirmasi", "Diproses", "Siap Diambil"];
  const STATUS_STYLES = {
    "Menunggu Konfirmasi": "",
    Diproses: "blue",
    "Siap Diambil": "green",
    Selesai: "gray",
    Ditolak: "red",
    Dibatalkan: "red",
    "Tidak Diambil": "red",
  };
  const POLL_MS = 10000;

  const navItems = {
    customer: [
      { page: "home", label: "Kios", icon: "⌂" },
      { page: "orders", label: "Pesanan saya", icon: "▣" },
    ],
    seller: [
      { page: "seller-home", label: "Ringkasan", icon: "⌂" },
      { page: "seller-orders", label: "Pesanan masuk", icon: "▣" },
      { page: "seller-menu", label: "Menu saya", icon: "▤" },
      { page: "seller-slots", label: "Jadwal pickup", icon: "◷" },
      { page: "seller-account", label: "Pengaturan akun", icon: "⚙" },
    ],
    admin: [
      { page: "admin-home", label: "Ringkasan", icon: "▦" },
      { page: "admin-sellers", label: "Penjual", icon: "♙" },
      { page: "admin-orders", label: "Pesanan", icon: "▣" },
    ],
  };

  const state = {
    page: role === "seller" ? "seller-home" : role === "admin" ? "admin-home" : "home",
    loading: true,
    menus: [],
    tenants: [],
    orders: [],
    notifications: [],
    category: "Semua",
    tenantId: 0,
    search: "",
    orderFilter: "Semua",
    sellerFilter: "Baru",
    cart: { tenantId: null, lines: {} },
    tenant: null,
    sellerMenus: [],
    slots: [],
    summary: null,
    accounts: [],
    adminSearch: "",
    views: [],
    viewIndex: 0,
  };

  const appContent = document.getElementById("app-content");
  const sidebar = document.getElementById("sidebar");
  const mobileNav = document.getElementById("mobile-nav");
  const modalRoot = document.getElementById("modal-root");

  // ------------------------------------------------------------------ utilitas
  const money = (amount) => `Rp${new Intl.NumberFormat("id-ID").format(amount)}`;
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
  const dateTimeFormat = new Intl.DateTimeFormat("id-ID", { timeZone: TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  const timeFormat = new Intl.DateTimeFormat("id-ID", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: false });
  const longDateFormat = new Intl.DateTimeFormat("id-ID", { timeZone: TZ, weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const weekdayFormat = new Intl.DateTimeFormat("id-ID", { timeZone: TZ, weekday: "long" });
  const toDate = (value) => { const date = new Date(value); return Number.isNaN(date.getTime()) ? null : date; };
  const fmtDateTime = (value) => { const date = toDate(value); return date ? dateTimeFormat.format(date) : "Baru saja"; };
  const fmtTime = (value) => { const date = toDate(value); return date ? timeFormat.format(date) : ""; };
  const todayKey = () => new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(new Date());

  const statusClass = (status) => STATUS_STYLES[status] || "";
  const statusPill = (status) => `<span class="status-pill ${statusClass(status)}">${escapeHtml(status)}</span>`;
  const isActiveOrder = (order) => ACTIVE_STATUSES.includes(order.status);
  const itemsText = (order) => order.items.map((item) => `${item.name} × ${item.quantity}`).join(" · ");
  const heading = (eyebrow, title, description, action = "") => `
    <div class="page-heading">
      <div><p class="eyebrow">${eyebrow}</p><h1>${title}</h1><p>${description}</p></div>
      ${action}
    </div>`;
  const emptyState = (icon, title, text) => `<div class="empty-state"><span>${icon}</span><h3>${escapeHtml(title)}</h3><p>${escapeHtml(text)}</p></div>`;

  const toast = (message) => {
    const region = document.getElementById("toast-region");
    const element = document.createElement("div");
    element.className = "toast";
    element.textContent = message;
    region.append(element);
    window.setTimeout(() => element.remove(), 3600);
  };

  const apiRequest = async (path, options = {}) => {
    const { body, headers, ...rest } = options;
    const response = await fetch(path, {
      credentials: "same-origin",
      ...rest,
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": dashboardContext.csrf_token || "",
        "X-Device-Id": deviceId,
        ...(headers || {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (response.status === 401 && !isCustomer) {
      window.location.assign("/login");
      throw new Error("Sesi berakhir. Silakan login lagi.");
    }
    if (response.status === 204) return null;
    let payload = null;
    try { payload = await response.json(); } catch (error) { payload = null; }
    if (!response.ok) {
      const detail = payload && payload.detail;
      const message = Array.isArray(detail) ? "Periksa kembali isian formulir." : detail;
      throw new Error(message || "Permintaan tidak dapat diproses.");
    }
    return payload;
  };

  // ------------------------------------------------------------------ modal
  const closeModal = () => { modalRoot.innerHTML = ""; };
  const openModal = (title, description, formMarkup, onSubmit, theme = "", submitLabel = "Simpan") => {
    modalRoot.innerHTML = `<div class="modal-backdrop" data-modal-backdrop><section class="modal ${theme}" role="dialog" aria-modal="true" aria-labelledby="modal-title"><div class="modal-header"><div><h2 id="modal-title">${title}</h2><p>${description}</p></div><button class="modal-close" type="button" data-action="close-modal" aria-label="Tutup">×</button></div><form id="modal-form">${formMarkup}<div class="modal-actions"><button type="button" data-action="close-modal">Batal</button><button class="submit" type="submit">${submitLabel}</button></div></form></section></div>`;
    const form = modalRoot.querySelector("form");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const submit = form.querySelector(".submit");
      const label = submit.textContent;
      submit.disabled = true;
      submit.textContent = "Memproses...";
      const values = Object.fromEntries(new FormData(form).entries());
      try {
        if (await onSubmit(values)) { closeModal(); if (!state.loading) render(); }
        else if (submit.isConnected) { submit.disabled = false; submit.textContent = label; }
      } catch (error) {
        toast(error.message);
        if (submit.isConnected) { submit.disabled = false; submit.textContent = label; }
      }
    });
    modalRoot.querySelector("[data-modal-backdrop]").addEventListener("click", (event) => {
      if (event.target === event.currentTarget) closeModal();
    });
    modalRoot.querySelector("input, select, textarea")?.focus();
  };
  const confirmModal = (title, text, label, onConfirm, theme = "") => openModal(
    title, escapeHtml(text), "", async () => { await onConfirm(); return true; }, theme, label,
  );

  // ------------------------------------------------------------------ navigasi
  const navCount = (page) => {
    if (page === "orders") return state.orders.filter(isActiveOrder).length;
    if (page === "seller-orders") return state.orders.filter((order) => order.status === "Menunggu Konfirmasi").length;
    return 0;
  };
  const navMarkup = (container, mobile = false) => {
    const links = navItems[role].map((item) => {
      const count = navCount(item.page);
      return `
      <button class="side-link ${state.page === item.page || (isCustomer && item.page === "home" && state.page === "browse") ? "active" : ""}" type="button" data-page="${item.page}">
        <span class="nav-icon">${item.icon}</span><span>${item.label}</span>
        ${count ? `<span class="nav-count">${count}</span>` : ""}
      </button>`;
    }).join("");
    if (mobile) { container.innerHTML = links; return; }
    const label = isCustomer ? "Menu utama" : role === "seller" ? "Kelola kios" : "Administrasi";
    const note = isCustomer
      ? `<div class="side-note"><p>Jeda makan, tanpa antre ✨</p><small>Pesan sekarang, ambil sendiri saat pesanan siap. Bayar langsung di kantin.</small></div>`
      : role === "seller"
        ? `<div class="side-note"><p>Tips kios</p><small>Tandai menu <b>Habis</b> dan atur kapasitas slot agar pesanan tidak menumpuk.</small></div>`
        : `<div class="side-note"><p>Panel pengelola</p><small>Kelola akun penjual dan pantau seluruh pesanan kantin.</small></div>`;
    container.innerHTML = `<p class="sidebar-label">${label}</p><div class="side-links">${links}</div>${note}`;
  };
  // Riwayat tampilan: tombol "Kembali" di halaman, serta tombol back browser/HP, memakai daftar ini.
  const snapshotView = () => ({ page: state.page, tenantId: state.tenantId, category: state.category, search: state.search, orderFilter: state.orderFilter, sellerFilter: state.sellerFilter });
  const commitView = () => {
    const view = snapshotView();
    if (JSON.stringify(view) === JSON.stringify(state.views[state.viewIndex])) return;
    state.views = state.views.slice(0, state.viewIndex + 1);
    state.views.push(view);
    state.viewIndex = state.views.length - 1;
    window.history.pushState({ kantinskuy: state.viewIndex }, "");
  };
  window.addEventListener("popstate", (event) => {
    const index = event.state && Number.isInteger(event.state.kantinskuy) ? event.state.kantinskuy : 0;
    const view = state.views[index];
    if (!view) return;
    closeModal();
    state.viewIndex = index;
    Object.assign(state, view);
    state.adminSearch = "";
    render();
    void loadPage(state.page);
  });
  const navigate = (page) => {
    state.page = page;
    state.adminSearch = "";
    commitView();
    render();
    void loadPage(page);
    appContent.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  // ------------------------------------------------------------------ pemesan: katalog & keranjang
  const menuById = (id) => state.menus.find((menu) => menu.id === Number(id));
  const tenantById = (id) => state.tenants.find((tenant) => tenant.id === Number(id));
  const orderable = (menu) => menu.is_available && menu.tenant_is_open;
  const visibleMenus = () => state.menus.filter((menu) => {
    const matchesCategory = state.category === "Semua" || menu.category === state.category;
    const matchesTenant = !state.tenantId || menu.tenant_id === state.tenantId;
    const term = state.search.toLowerCase().trim();
    const haystack = `${menu.name} ${menu.tenant} ${menu.category || ""} ${menu.description || ""}`.toLowerCase();
    return matchesCategory && matchesTenant && (!term || haystack.includes(term));
  });
  const cartLines = () => Object.entries(state.cart.lines)
    .map(([id, quantity]) => ({ menu: menuById(id), quantity }))
    .filter((line) => line.menu);
  const cartTotal = () => cartLines().reduce((sum, { menu, quantity }) => sum + Number(menu.price) * quantity, 0);
  const clearCart = () => { state.cart = { tenantId: null, lines: {} }; };
  const addToCart = (id, change = 1) => {
    const menu = menuById(id);
    if (!menu) return;
    if (change > 0) {
      if (!menu.tenant_is_open) return toast(`${menu.tenant} sedang tutup.`);
      if (!menu.is_available) return toast(`${menu.name} sedang habis.`);
      if (state.cart.tenantId && state.cart.tenantId !== menu.tenant_id) {
        const current = tenantById(state.cart.tenantId);
        return toast(`Keranjangmu berisi menu dari ${current ? current.name : "kios lain"}. Kosongkan dulu untuk pesan dari kios lain.`);
      }
    }
    const next = (state.cart.lines[menu.id] || 0) + change;
    if (next > 0) { state.cart.lines[menu.id] = Math.min(next, 50); state.cart.tenantId = menu.tenant_id; }
    else delete state.cart.lines[menu.id];
    if (!Object.keys(state.cart.lines).length) state.cart.tenantId = null;
    render();
    if (change > 0) toast(`${menu.name} ditambahkan ke keranjang`);
  };
  const pruneCart = () => {
    let removed = false;
    Object.keys(state.cart.lines).forEach((id) => {
      const menu = menuById(id);
      if (!menu || !orderable(menu)) { delete state.cart.lines[id]; removed = true; }
    });
    if (!Object.keys(state.cart.lines).length) state.cart.tenantId = null;
    if (removed) toast("Beberapa menu di keranjang sudah habis atau kiosnya tutup, jadi dihapus.");
  };

  const productCard = (menu) => {
    const ok = orderable(menu);
    const tag = !menu.tenant_is_open ? "Tutup" : !menu.is_available ? "Habis" : "";
    return `
    <article class="product-card ${ok ? "" : "is-unavailable"}">
      <div class="product-art ${menu.photo_url ? "has-photo" : ""}">${menu.photo_url ? `<img class="product-photo" src="${escapeHtml(menu.photo_url)}" alt="${escapeHtml(menu.name)}" loading="lazy">` : `<span class="food-emoji">${CATEGORY_ICONS[menu.category] || "🍽️"}</span>`}
        ${tag ? `<span class="product-tag unavailable">${tag}</span>` : ""}
      </div>
      <div class="product-info">
        <h3>${escapeHtml(menu.name)}</h3><div class="product-seller">${escapeHtml(menu.tenant)}</div>
        ${menu.description ? `<div class="product-desc">${escapeHtml(menu.description)}</div>` : ""}
        <div class="product-meta"><span class="product-price">${money(Number(menu.price))}</span>
          <button class="add-button" type="button" data-add="${menu.id}" ${ok ? "" : "disabled"} aria-label="Tambah ${escapeHtml(menu.name)}">+</button>
        </div>
      </div>
    </article>`;
  };
  const categoryMarkup = () => `<div class="categories">${["Semua", ...CATEGORIES].map((name) => `
    <button class="category-chip ${state.category === name ? "active" : ""}" type="button" data-category="${escapeHtml(name)}">
      <span class="category-emoji">${CATEGORY_ICONS[name] || "✨"}</span>${escapeHtml(name)}
    </button>`).join("")}</div>`;
  const menuGrid = (menus) => menus.length
    ? `<div class="product-grid">${menus.map(productCard).join("")}</div>`
    : emptyState("🔎", "Menu belum ditemukan", "Coba kata kunci atau kategori yang berbeda.");
  const shopAvatar = (tenant, size = "") => `<span class="store-avatar ${size} ${tenant && tenant.photo_url ? "has-photo" : ""}">${tenant && tenant.photo_url ? `<img src="${escapeHtml(tenant.photo_url)}" alt="">` : "🍲"}</span>`;
  const tenantHeader = (tenant) => `<section class="kios-header">
    <button class="text-button" type="button" data-tenant-filter="0">← Semua kios</button>
    <div class="kios-title">${shopAvatar(tenant, "medium")}<div><h2>${escapeHtml(tenant.name)}</h2><small>${escapeHtml(tenant.location || "")}</small></div></div>
    <span class="store-open ${tenant.is_open ? "" : "closed"}">${tenant.is_open ? "BUKA" : "TUTUP"}</span>
    <div class="pill-row"><span>Ambil mandiri</span><span>Siap ± ${tenant.prep_minutes} menit</span><span>Bayar di kantin</span></div>
  </section>`;
  const storesMarkup = () => state.tenants.length ? `<div class="store-list">${state.tenants.map((tenant) => `
    <article class="store-card" data-store="${tenant.id}" role="button" tabindex="0">
      ${shopAvatar(tenant)}
      <div class="store-copy"><strong>${escapeHtml(tenant.name)}</strong><small>${escapeHtml(tenant.location || "Lokasi belum diatur")} · ${tenant.available_count} menu tersedia · siap ± ${tenant.prep_minutes} menit</small></div>
      <span class="store-open ${tenant.is_open ? "" : "closed"}">${tenant.is_open ? "BUKA" : "TUTUP"}</span>
    </article>`).join("")}</div>` : emptyState("🏪", "Belum ada kios", "Kios mitra akan tampil di sini.");

  const cartMarkup = () => {
    const lines = cartLines();
    const tenant = tenantById(state.cart.tenantId);
    return `<aside class="pickup-card ${lines.length ? "has-items" : ""}">
      <h3>Keranjang saya</h3><p>${lines.length ? `${escapeHtml(tenant ? tenant.name : "")} · ${lines.length} pilihan menu` : "Pilih menu dari satu kios dulu"}</p>
      ${lines.length ? `<div class="cart-lines">${lines.map(({ menu, quantity }) => `
        <div class="cart-line"><span class="cart-icon">${menu.photo_url ? `<img class="cart-thumb" src="${escapeHtml(menu.photo_url)}" alt="">` : (CATEGORY_ICONS[menu.category] || "🍽️")}</span><span class="cart-name">${escapeHtml(menu.name)}</span>
          <span class="qty-controls"><button type="button" data-qty="${menu.id}" data-change="-1" aria-label="Kurangi">−</button><strong>${quantity}</strong><button type="button" data-qty="${menu.id}" data-change="1" aria-label="Tambah">+</button></span>
        </div>`).join("")}</div>
        <div class="cart-total"><span>Total</span><span>${money(cartTotal())}</span></div>
        <p class="cart-note">Bayar langsung di kantin saat mengambil pesanan.</p>
        <button class="primary-button" type="button" data-action="checkout">Pesan sekarang <span>→</span></button>
        <button class="text-button cart-clear" type="button" data-action="clear-cart">Kosongkan keranjang</button>`
        : `<div class="cart-empty"><span>🛍️</span>Keranjangmu masih kosong</div>`}
    </aside>`;
  };

  const checkout = async () => {
    const lines = cartLines();
    if (!lines.length) return toast("Keranjang masih kosong");
    const tenant = tenantById(state.cart.tenantId);
    let slots;
    try { slots = await apiRequest(`/api/tenants/${state.cart.tenantId}/slots`); }
    catch (error) { return toast(`Jam ambil belum dapat dimuat: ${error.message}`); }
    const open = slots.filter((slot) => slot.available);
    if (!open.length) return toast("Belum ada jam ambil yang tersedia: slot sudah lewat atau penuh, atau di luar jam kantin. Coba kios lain atau besok.");
    const options = slots.filter((slot) => !slot.past).map((slot) => `<option value="${escapeHtml(slot.label)}" ${slot.available ? "" : "disabled"}>${escapeHtml(slot.label)} · ${slot.available ? `sisa ${slot.remaining}` : "penuh"}</option>`).join("");
    openModal("Pesan sekarang", `Pesanan dari <b>${escapeHtml(tenant ? tenant.name : "kios")}</b>, diambil sendiri di kios.`, `
      <div class="form-field"><label for="checkout-name">Nama pemesan</label><input id="checkout-name" name="customer_name" required minlength="2" maxlength="60" autocomplete="name" value="${escapeHtml(remembered("kantinskuy-name"))}" placeholder="Nama yang dipanggil saat pesanan siap"></div>
      <div class="form-field"><label for="checkout-phone">No. HP/WA (opsional)</label><input id="checkout-phone" name="customer_phone" type="tel" maxlength="20" autocomplete="tel" value="${escapeHtml(remembered("kantinskuy-phone"))}" placeholder="08xxxxxxxxxx"></div>
      <div class="form-field"><label for="checkout-pickup">Jam ambil</label><select id="checkout-pickup" name="pickup" required>${options}</select></div>
      <div class="form-field"><label for="checkout-note">Catatan untuk penjual (opsional)</label><textarea id="checkout-note" name="note" maxlength="200" rows="2" placeholder="Contoh: pedas level 2, sambal dipisah"></textarea></div>
      <div class="form-field"><label for="checkout-payment">Cara bayar</label><select id="checkout-payment" name="payment_method"><option value="Tunai">Tunai di kantin</option>${tenant && tenant.has_qris ? '<option value="QRIS">QRIS (scan kode milik kios)</option>' : ""}</select></div>
      <div class="info-strip" style="margin-top:14px"><span>🧾</span><div>Total <strong>${money(cartTotal())}</strong>. Tunai dibayar saat mengambil; untuk QRIS, kodenya muncul di halaman Pesanan saya setelah pesanan dikirim. Pesanan tersimpan di browser ini, jangan hapus data situs sebelum diambil.</div></div>`,
    async (values) => {
      const order = await apiRequest("/api/orders", {
        method: "POST",
        body: {
          customer_name: values.customer_name,
          customer_phone: values.customer_phone || null,
          items: lines.map(({ menu, quantity }) => ({ menu_id: menu.id, quantity })),
          pickup_time: values.pickup,
          payment_method: values.payment_method || "Tunai",
          note: values.note || null,
        },
      });
      remember("kantinskuy-name", values.customer_name);
      remember("kantinskuy-phone", values.customer_phone || "");
      clearCart();
      await refreshLive();
      state.orderFilter = "Berlangsung";
      navigate("orders");
      toast(`Pesanan ${order.id} dikirim. Tunggu konfirmasi penjual.`);
      return true;
    }, "", "Kirim pesanan");
  };

  // ------------------------------------------------------------------ pemesan: halaman
  const orderTimeline = (order) => (order.history || []).map((entry) => `${escapeHtml(entry.status)} ${fmtTime(entry.at)}`).join(" → ");
  const customerOrderCard = (order) => `
    <article class="order-card"><div>
      <span class="order-id">${escapeHtml(order.id)} · ${fmtDateTime(order.created_at)}</span>
      <h3>${escapeHtml(order.shop)}</h3><p>${escapeHtml(itemsText(order))}</p>
      <p>Atas nama <strong>${escapeHtml(order.customer)}</strong></p>
      <p>Total <strong>${money(order.total)}</strong> · Bayar ${escapeHtml(order.payment)} (${escapeHtml(order.payment_status)})</p>
      ${order.payment === "QRIS" && order.qris && order.payment_status !== "Sudah dibayar" && isActiveOrder(order) ? `<div class="qris-box"><img src="/api/tenants/${order.tenant_id}/qris" alt="Kode QRIS ${escapeHtml(order.shop)}" loading="lazy"><p>Scan untuk membayar <strong>${money(order.total)}</strong>, lalu tunjukkan bukti bayar ke penjual saat mengambil. Penjual yang menandai pesanan sudah dibayar.</p></div>` : ""}
      <p>Ambil <strong>${escapeHtml(order.pickup)}</strong>${order.shop_location ? ` di ${escapeHtml(order.shop_location)}` : ""}</p>
      ${order.note ? `<p>Catatan: ${escapeHtml(order.note)}</p>` : ""}
      ${order.reason && ["Ditolak", "Dibatalkan"].includes(order.status) ? `<p class="order-reason">Alasan: ${escapeHtml(order.reason)}</p>` : ""}
      ${order.status === "Siap Diambil" ? `<p class="ready-note">✅ Pesananmu siap! Ambil di ${escapeHtml(order.shop)} dan bayar di kantin.</p>` : ""}
      <p class="order-timeline">${orderTimeline(order)}</p>
      ${order.status === "Menunggu Konfirmasi" ? `<button class="text-button danger" type="button" data-cancel-order="${order.db_id}">Batalkan pesanan</button>` : ""}
    </div>${statusPill(order.status)}</article>`;

  const studentHome = () => {
    const weekday = weekdayFormat.format(new Date()).toUpperCase();
    return `${heading(`${weekday}, WAKTUNYA MAKAN ENAK`, "Mau makan apa hari ini? 👋", "Pilih kios, lalu pesan. Tidak perlu daftar atau masuk.", `<label class="search-box"><span>⌕</span><input aria-label="Cari menu atau kios" placeholder="Cari menu atau kios..." data-search></label>`)}
      <section class="hero"><div class="hero-copy"><p class="hero-kicker">Pre-order kantin kampus</p><h2>Pesan dulu,<br>ambil tanpa antre.</h2><p>Pilih kios, lihat menu dan stoknya, tentukan jam ambil, lalu ambil saat pesanan siap.</p><button class="hero-button" type="button" data-page="browse">Pilih kios <span>→</span></button></div><div class="hero-art" aria-hidden="true">🍱</div></section>
      <div class="content-grid"><div>
        <section><div class="section-title"><div><h2>Kios di kantin</h2><p>Ketuk kios untuk melihat menunya</p></div></div>${storesMarkup()}</section>
        <section><div class="section-title"><div><h2>Aktivitas pesanan</h2><p>Pantau pesanan terbaru kamu</p></div><button class="text-button" type="button" data-page="orders">Lihat semua →</button></div>
          <div class="list-panel">${state.orders.slice(0, 2).map(customerOrderCard).join("") || emptyState("🧾", "Belum ada aktivitas", "Pesanan yang kamu buat akan muncul di sini.")}</div></section>
      </div>${cartMarkup()}</div>`;
  };
  const browsePage = () => {
    const term = state.search.trim();
    const tenant = tenantById(state.tenantId);
    const searchBox = `<label class="search-box"><span>⌕</span><input aria-label="Cari menu" placeholder="${tenant ? "Cari menu di kios ini..." : "Cari menu di semua kios..."}" data-search value="${escapeHtml(state.search)}"></label>`;
    let body;
    if (tenant) {
      const menus = visibleMenus();
      body = `${tenantHeader(tenant)}${categoryMarkup()}
        <div class="section-title"><div><h2>Menu ${escapeHtml(tenant.name)}</h2><p>${menus.length} menu</p></div></div>${menuGrid(menus)}`;
    } else if (term) {
      // Hasil pencarian dikelompokkan per kios karena menu yang sama bisa dijual di beberapa kios.
      const groups = state.tenants
        .map((item) => ({ item, menus: visibleMenus().filter((menu) => menu.tenant_id === item.id) }))
        .filter((group) => group.menus.length);
      body = groups.length ? groups.map(({ item, menus }) => `<section>
        <div class="section-title"><div><h2>${escapeHtml(item.name)}</h2><p>${escapeHtml(item.location || "")} · ${menus.length} menu cocok</p></div><button class="text-button" type="button" data-tenant-filter="${item.id}">Buka kios →</button></div>${menuGrid(menus)}</section>`).join("")
        : emptyState("🔎", "Menu belum ditemukan", "Coba kata kunci yang berbeda.");
    } else {
      body = `<div class="section-title"><div><h2>Kios di kantin</h2><p>Tiap kios punya menu, harga, dan jam siap sendiri</p></div></div>${storesMarkup()}`;
    }
    return `${heading("MENU KANTIN", tenant ? escapeHtml(tenant.name) : "Pilih kios", tenant ? "Pilih menu, lalu tentukan jam ambil." : "Pilih kios dulu, lalu lihat menunya.", searchBox)}
      <div class="info-strip"><span>⏱️</span><div><strong>Satu pesanan = satu kios.</strong> Menu bertanda Habis atau kios Tutup tidak bisa dipesan.</div></div>
      <div class="content-grid"><div>${body}</div>${cartMarkup()}</div>`;
  };
  const ordersPage = () => {
    const filtered = state.orders.filter((order) => state.orderFilter === "Semua" || (state.orderFilter === "Berlangsung" ? isActiveOrder(order) : !isActiveOrder(order)));
    return `${heading("AKTIVITASMU", "Pesanan saya", "Pantau status pesanan dan lihat riwayatnya.")}
      <div class="tabs">${["Semua", "Berlangsung", "Riwayat"].map((filter) => `<button class="tab-button ${state.orderFilter === filter ? "active" : ""}" type="button" data-order-filter="${filter}">${filter}</button>`).join("")}</div>
      <section class="list-panel">${filtered.map(customerOrderCard).join("") || emptyState("🧾", "Belum ada pesanan", "Pesanan kamu akan tampil di sini.")}</section>`;
  };
  // ------------------------------------------------------------------ penjual
  const ordersToday = () => state.orders.filter((order) => order.pickup_date === todayKey());
  const sellerActions = (order) => {
    const id = order.db_id;
    const button = (next, label, cls = "") => `<button class="${cls}" type="button" data-seller-order="${id}" data-next="${next}">${label}</button>`;
    let actions = "";
    if (order.status === "Menunggu Konfirmasi") actions = button("Diproses", "Terima &amp; proses") + button("Ditolak", "Tolak", "reject");
    if (order.status === "Diproses") actions = button("Siap Diambil", "Tandai siap");
    if (order.status === "Siap Diambil") actions = button("Selesai", "Serahkan &amp; selesai") + button("Tidak Diambil", "Tidak diambil", "reject");
    if (isActiveOrder(order) && order.payment_status !== "Sudah dibayar") {
      actions += `<button class="ghost" type="button" data-payment-order="${id}" data-payment="Sudah dibayar">Tandai sudah dibayar</button>`;
    }
    return actions;
  };
  const sellerOrderCard = (order) => `<article class="seller-order"><div>
      <span class="order-id">${escapeHtml(order.id)} · masuk ${fmtTime(order.created_at)}</span>
      <h3>${escapeHtml(order.customer)}</h3><p>${escapeHtml(itemsText(order))}</p>
      ${order.customer_phone ? `<p>HP: <a href="tel:${escapeHtml(order.customer_phone)}">${escapeHtml(order.customer_phone)}</a></p>` : ""}
      ${order.note ? `<p class="order-note">Catatan: <strong>${escapeHtml(order.note)}</strong></p>` : ""}
      <p>Total <strong>${money(order.total)}</strong> · ${escapeHtml(order.payment)} · <span class="${order.payment_status === "Sudah dibayar" ? "paid" : "unpaid"}">${escapeHtml(order.payment_status)}</span></p>
      <p>Diambil <strong>${escapeHtml(order.pickup)}</strong></p>
      ${order.reason && ["Ditolak", "Dibatalkan"].includes(order.status) ? `<p class="order-reason">Alasan: ${escapeHtml(order.reason)}</p>` : ""}
    </div>
    <div class="seller-order-actions">${statusPill(order.status)}${sellerActions(order)}</div></article>`;

  const sellerHome = () => {
    const tenant = state.tenant;
    const today = ordersToday();
    const doneValue = today.filter((order) => order.status === "Selesai").reduce((sum, order) => sum + order.total, 0);
    const pending = state.orders.filter((order) => order.status === "Menunggu Konfirmasi").length;
    const current = state.orders.filter(isActiveOrder).slice(0, 3);
    return `${heading("DASHBOARD PENJUAL", `Selamat datang, ${escapeHtml(firstName)} 👋`, "Ringkasan kiosmu hari ini.", `<button class="heading-action" type="button" data-page="seller-menu">Kelola menu</button>`)}
      <section class="seller-banner"><div class="banner-shop">${shopAvatar(tenant, "medium")}<div><h2>${escapeHtml(tenant ? tenant.name : dashboardContext.seller_name)}</h2><p>${escapeHtml((tenant && tenant.location) || dashboardContext.seller_location || "Lokasi kios belum diatur")}</p></div></div>
        <button class="seller-status" type="button" data-action="toggle-seller" ${tenant ? "" : "disabled"}><span class="toggle ${tenant && tenant.is_open ? "on" : ""}"></span>${tenant && tenant.is_open ? "Kios sedang buka" : "Kios sedang tutup"}</button></section>
      <div class="stats-grid"><article class="stat-card"><small>Pesanan hari ini</small><strong>${today.length}</strong><span class="stat-trend">${today.filter(isActiveOrder).length} masih berjalan</span></article>
        <article class="stat-card"><small>Perlu dikonfirmasi</small><strong>${pending}</strong><span class="stat-trend">Pesanan baru</span></article>
        <article class="stat-card"><small>Pesanan selesai hari ini</small><strong>${money(doneValue)}</strong><span class="stat-trend">Total nilai pesanan selesai</span></article></div>
      <div class="section-title"><div><h2>Pesanan berjalan</h2><p>Kelola pesanan masuk dari mahasiswa</p></div><button class="text-button" type="button" data-page="seller-orders">Lihat semua →</button></div>
      ${current.map(sellerOrderCard).join("") || emptyState("📭", "Belum ada pesanan berjalan", "Pesanan baru akan muncul di sini dan di notifikasi.")}`;
  };
  const SELLER_TABS = { Baru: ["Menunggu Konfirmasi"], Diproses: ["Diproses"], "Siap Diambil": ["Siap Diambil"], Riwayat: ["Selesai", "Ditolak", "Dibatalkan", "Tidak Diambil"] };
  const sellerOrdersPage = () => {
    const filtered = state.orders.filter((order) => SELLER_TABS[state.sellerFilter].includes(order.status));
    return `${heading("KELOLA PESANAN", "Pesanan masuk", "Terima, siapkan, dan serahkan pesanan mahasiswa.")}
      <div class="tabs">${Object.keys(SELLER_TABS).map((tab) => {
        const count = tab === "Riwayat" ? 0 : state.orders.filter((order) => SELLER_TABS[tab].includes(order.status)).length;
        return `<button class="tab-button ${state.sellerFilter === tab ? "active" : ""}" type="button" data-seller-filter="${tab}">${tab}${count ? ` (${count})` : ""}</button>`;
      }).join("")}</div>
      ${filtered.map(sellerOrderCard).join("") || emptyState("📭", "Tidak ada pesanan", "Pesanan pada tahap ini akan muncul di sini.")}`;
  };
  const sellerMenuPage = () => `${heading("KATALOG KIOS", "Menu saya", "Atur nama, harga, dan ketersediaan menu. Menu Habis tetap tampil di katalog mahasiswa.", `<button class="seller-button" style="width:auto;margin:0" type="button" data-action="add-menu">＋ Tambah menu</button>`)}
    <section class="list-panel">${state.sellerMenus.map((menu) => `<article class="menu-row"><span class="menu-thumb ${menu.photo_url ? "has-photo" : ""}">${menu.photo_url ? `<img src="${escapeHtml(menu.photo_url)}" alt="">` : (CATEGORY_ICONS[menu.category] || "🍽️")}</span><span><strong>${escapeHtml(menu.name)}</strong><small>${escapeHtml(menu.category || "")}${menu.description ? ` · ${escapeHtml(menu.description)}` : ""}</small></span><span class="product-price">${money(Number(menu.price))}</span><span class="availability"><button class="toggle ${menu.is_available ? "on" : ""}" type="button" data-menu-toggle="${menu.id}" aria-label="Ubah ketersediaan"></button>${menu.is_available ? "Tersedia" : "Habis"}</span><span class="row-actions"><button type="button" data-menu-edit="${menu.id}">Ubah</button><button type="button" class="danger" data-menu-delete="${menu.id}">Hapus</button></span></article>`).join("") || emptyState("🍽️", "Belum ada menu", "Tambahkan menu pertama kiosmu.")}</section>`;
  const sellerAccountPage = () => {
    const tenant = state.tenant;
    const info = [["Nama kios", tenant ? tenant.name : dashboardContext.seller_name], ["Lokasi", (tenant && tenant.location) || dashboardContext.seller_location || "-"], ["Pemilik", accountName], ["Email login", dashboardContext.email || "-"]];
    return `${heading("AKUN KIOS", "Pengaturan akun", "Atur foto kios dan QRIS pembayaran. Pelanggan melihatnya saat memilih kios dan membayar.")}
      <section class="list-panel settings-panel"><h3 style="margin:0 0 6px">Foto kios</h3><p style="margin:0 0 12px;color:var(--muted);font-size:11px">Foto profil bulat yang tampil di daftar kios pelanggan.</p>
        <div class="shop-photo-row">${shopAvatar(tenant, "large")}
          <div class="settings-grid"><div class="form-field"><label for="shop-photo-file">Pilih foto (JPG/PNG)</label><input id="shop-photo-file" type="file" accept="image/png,image/jpeg,image/webp"></div>
          ${tenant && tenant.photo_url ? `<button class="text-button danger" type="button" data-action="remove-shop-photo">Hapus foto</button>` : ""}</div></div></section>
      <section class="list-panel settings-panel"><h3 style="margin:0 0 6px">QRIS kios</h3><p style="margin:0 0 12px;color:var(--muted);font-size:11px">Unggah gambar kode QRIS milik kiosmu. Pelanggan yang memilih bayar QRIS akan melihat kode ini.</p>
        ${tenant && tenant.has_qris ? `<div class="qris-box"><img src="/api/tenants/${tenant.id}/qris?ts=${Date.now()}" alt="QRIS kios"></div>` : `<p class="order-note">Belum ada QRIS. Pelanggan hanya bisa bayar tunai.</p>`}
        <div class="settings-grid"><div class="form-field"><label for="qris-file">Gambar QRIS (PNG/JPG)</label><input id="qris-file" type="file" accept="image/png,image/jpeg,image/webp"></div>
        ${tenant && tenant.has_qris ? `<button class="text-button danger" type="button" data-action="remove-qris">Hapus QRIS</button>` : ""}</div></section>
      <section class="list-panel settings-panel"><h3 style="margin:0 0 6px">Informasi kios</h3>
        ${info.map(([label, value]) => `<div class="profile-row"><span><strong>${label}</strong><small>${escapeHtml(value)}</small></span></div>`).join("")}
        <p style="margin:10px 0 0;color:var(--muted);font-size:10px">Nama dan lokasi kios diubah oleh admin.</p></section>`;
  };
  const sellerSlotsPage = () => {
    const tenant = state.tenant;
    const upcoming = state.slots.filter((slot) => !slot.past);
    return `${heading("JADWAL PENGAMBILAN", "Slot pickup", "Batasi jumlah pesanan per jam ambil agar pesanan tidak terlambat disiapkan.")}
      <section class="list-panel settings-panel"><form id="tenant-settings" class="settings-grid">
        <div class="form-field"><label for="set-prep">Estimasi waktu siap (menit)</label><input id="set-prep" name="prep_minutes" type="number" min="0" max="90" value="${tenant ? tenant.prep_minutes : 10}"></div>
        <div class="form-field"><label for="set-capacity">Kapasitas pesanan per slot 15 menit</label><input id="set-capacity" name="slot_capacity" type="number" min="1" max="100" value="${tenant ? tenant.slot_capacity : 10}"></div>
        <button class="seller-button" style="width:auto;margin:0" type="submit">Simpan pengaturan</button></form></section>
      <div class="section-title"><div><h2>Hari ini · ${escapeHtml(longDateFormat.format(new Date()))}</h2><p>Pemakaian slot ${escapeHtml(tenant ? tenant.name : "")} (pesanan aktif dan selesai)</p></div></div>
      ${upcoming.length ? `<div class="slots-grid">${upcoming.map((slot) => `<article class="slot-card ${slot.remaining === 0 ? "full" : ""}"><strong>${escapeHtml(slot.label)}</strong><small>${slot.used} dari ${slot.capacity} pesanan${slot.remaining === 0 ? " · penuh" : ""}</small><div class="slot-occupancy"><span style="width:${Math.min(100, slot.used / slot.capacity * 100)}%"></span></div></article>`).join("")}</div>` : emptyState("🌙", "Slot hari ini sudah lewat", "Slot baru tersedia besok pagi.")}`;
  };

  // ------------------------------------------------------------------ admin
  const dataTable = (labels, rows) => `<div class="table-wrap"><table class="data-table"><thead><tr>${labels.map((label) => `<th>${label}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((cell, index) => `<td>${index === 0 ? `<span class="table-user"><span class="table-avatar">${escapeHtml(String(cell).replace(/<[^>]*>/g, "").charAt(0).toUpperCase() || "K")}</span><span>${cell}</span></span>` : cell}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  const accountStatus = (account) => `<span class="status-pill ${account.is_active ? "green" : "red"}">${account.is_active ? "Aktif" : "Nonaktif"}</span>`;
  const accountAction = (account) => account.id === dashboardContext.user_id ? "" : `<button class="text-button" type="button" data-account-toggle="${account.id}" data-active="${account.is_active ? "0" : "1"}">${account.is_active ? "Nonaktifkan" : "Aktifkan"}</button>`;
  const matchesAdminSearch = (...values) => { const term = state.adminSearch.toLowerCase().trim(); return !term || values.join(" ").toLowerCase().includes(term); };
  const adminSearchBox = () => `<label class="search-box" style="min-width:190px;padding:8px 10px"><span>⌕</span><input aria-label="Cari data" placeholder="Cari data..." data-admin-search value="${escapeHtml(state.adminSearch)}"></label>`;
  const sellerRows = () => state.accounts.filter((account) => account.role === "penjual" && matchesAdminSearch(account.name, account.tenant_name, account.tenant_location, account.email))
    .map((account) => [`<strong>${escapeHtml(account.tenant_name || account.name)}</strong><small>ID kios KS-${String(account.id).padStart(3, "0")}</small>`, escapeHtml(account.name), escapeHtml(account.tenant_location || "-"), account.tenant_is_open ? "Buka" : "Tutup", accountStatus(account), accountAction(account)]);
  const orderRows = (orders) => orders.map((order) => [`<strong>${escapeHtml(order.id)}</strong><small>${fmtDateTime(order.created_at)}</small>`, escapeHtml(order.customer), escapeHtml(order.shop), money(order.total), escapeHtml(order.pickup), statusPill(order.status)]);
  const ORDER_LABELS = ["No. pesanan", "Pemesan", "Kios", "Total", "Jam ambil", "Status"];
  const SELLER_LABELS = ["Kios", "Pemilik", "Lokasi", "Status kios", "Akun", ""];
  const adminDashboard = () => {
    const summary = state.summary;
    const value = (key) => (summary ? summary[key] : "–");
    return `${heading("PANEL ADMIN", "Ringkasan kantin", "Pantau aktivitas KantinSkuy dari satu tempat.", `<a class="heading-action" href="${escapeHtml(dashboardContext.accounts_url)}">Kelola akun</a>`)}
      <section class="admin-banner"><div><h2>Halo, ${escapeHtml(firstName)} 👋</h2><p>${summary ? `${summary.orders_in_progress} pesanan sedang berjalan.` : "Memuat data..."}</p></div><span class="admin-date">${escapeHtml(longDateFormat.format(new Date()))}</span></section>
      <div class="admin-stats">
        <article class="admin-stat"><small>Kios aktif</small><strong>${value("sellers_active")}</strong><span>${value("sellers_open")} sedang buka · ${value("sellers_total")} terdaftar</span></article>
        <article class="admin-stat"><small>Pelanggan hari ini</small><strong>${value("customers_today")}</strong><span>pemesan unik (per perangkat)</span></article>
        <article class="admin-stat"><small>Pesanan hari ini</small><strong>${value("orders_today")}</strong><span>${value("orders_in_progress")} berjalan</span></article>
        <article class="admin-stat"><small>Selesai hari ini</small><strong>${value("orders_completed_today")}</strong><span>${value("orders_not_collected_today")} tidak diambil</span></article></div>
      <div class="section-title"><div><h2>Pesanan terbaru</h2><p>Aktivitas terbaru di kantin</p></div><button class="text-button" type="button" data-page="admin-orders">Lihat semua →</button></div>
      <section class="table-panel">${state.orders.length ? dataTable(ORDER_LABELS, orderRows(state.orders.slice(0, 5))) : emptyState("🧾", "Belum ada pesanan", "Pesanan dari mahasiswa akan tampil di sini.")}</section>
      <div class="section-title"><div><h2>Kios mitra</h2><p>Kios yang terdaftar di KantinSkuy</p></div><button class="text-button" type="button" data-page="admin-sellers">Lihat semua →</button></div>
      <section class="table-panel">${dataTable(SELLER_LABELS, sellerRows().slice(0, 5))}</section>`;
  };
  const adminPages = {
    "admin-home": adminDashboard,
    "admin-sellers": () => `${heading("MANAJEMEN", "Daftar penjual", "Buat akun penjual dan kelola status kiosnya. Pelanggan tidak memerlukan akun.", `<button class="heading-action" type="button" data-action="add-seller">＋ Tambah penjual</button>`)}
      <section class="table-panel"><div class="table-head"><h2>Kios mitra</h2>${adminSearchBox()}</div>${dataTable(SELLER_LABELS, sellerRows())}</section>`,
    "admin-orders": () => {
      const rows = orderRows(state.orders.filter((order) => matchesAdminSearch(order.id, order.customer, order.shop, order.status)));
      return `${heading("TRANSAKSI", "Semua pesanan", "Pantau status seluruh pesanan kantin.")}
        <section class="table-panel"><div class="table-head"><h2>Pesanan</h2>${adminSearchBox()}</div>${rows.length ? dataTable(ORDER_LABELS, rows) : emptyState("🧾", "Tidak ada pesanan", "Belum ada pesanan yang cocok.")}</section>`;
    },
  };

  // ------------------------------------------------------------------ render & muat data
  const pages = {
    customer: { home: studentHome, browse: browsePage, orders: ordersPage },
    seller: { "seller-home": sellerHome, "seller-orders": sellerOrdersPage, "seller-menu": sellerMenuPage, "seller-slots": sellerSlotsPage, "seller-account": sellerAccountPage },
    admin: adminPages,
  };
  const render = () => {
    document.body.classList.toggle("seller-theme", role === "seller");
    navMarkup(sidebar);
    navMarkup(mobileNav, true);
    appContent.className = `main-content ${role === "seller" ? "seller-view" : role === "admin" ? "admin-view" : ""}`;
    if (state.loading) {
      appContent.innerHTML = `<div class="loading-state"><span class="loading-mark">K.</span><p>Menyiapkan KantinSkuy...</p></div>`;
      return;
    }
    const page = pages[role][state.page] || Object.values(pages[role])[0];
    const back = state.viewIndex > 0 ? `<button class="back-button" type="button" data-action="back">← Kembali</button>` : "";
    appContent.innerHTML = back + page();
  };
  const isEditing = () => {
    const active = document.activeElement;
    return Boolean(modalRoot.innerHTML) || Boolean(active && appContent.contains(active) && active.matches("input, textarea, select"));
  };

  let knownNotificationIds = null;
  const refreshOrdersAndNotifications = async () => {
    if (isCustomer) {
      const orders = await apiRequest("/api/my/orders");
      const before = new Map(state.orders.map((order) => [order.db_id, order.status]));
      state.orders = orders;
      // Tanpa akun tidak ada notifikasi tersimpan: beri tahu lewat toast saat status pesanan berubah.
      if (knownNotificationIds) {
        orders.forEach((order) => {
          if (before.has(order.db_id) && before.get(order.db_id) !== order.status) {
            toast(order.status === "Siap Diambil" ? `${order.id} siap diambil di ${order.shop}! Bayar di kantin.` : `${order.id}: ${order.status}`);
          }
        });
      }
      knownNotificationIds = new Set();
      return;
    }
    const [orders, notifications] = await Promise.all([apiRequest("/api/orders"), apiRequest("/api/notifications")]);
    state.orders = orders;
    state.notifications = notifications;
    const fresh = knownNotificationIds ? notifications.filter((item) => !item.is_read && !knownNotificationIds.has(item.id)) : [];
    knownNotificationIds = new Set(notifications.map((item) => item.id));
    fresh.slice(0, 3).forEach((item) => toast(`${item.title}: ${item.message}`));
  };
  const loadCatalog = async () => {
    const [menus, tenants] = await Promise.all([apiRequest("/api/menu"), apiRequest("/api/tenants")]);
    state.menus = menus;
    state.tenants = tenants;
    pruneCart();
  };
  const loadSeller = async () => {
    const [tenant, menus, slots] = await Promise.all([apiRequest("/api/seller/tenant"), apiRequest("/api/seller/menus"), apiRequest("/api/seller/slots")]);
    state.tenant = tenant;
    state.sellerMenus = menus;
    state.slots = slots;
  };
  const loadAdmin = async () => {
    const [summary, accounts] = await Promise.all([apiRequest("/api/admin/summary"), apiRequest("/api/admin/accounts")]);
    state.summary = summary;
    state.accounts = accounts;
  };
  const loadPage = async (page) => {
    try {
      if (isCustomer && (page === "browse" || page === "home")) await loadCatalog();
      if (role === "seller" && (page === "seller-menu" || page === "seller-slots" || page === "seller-home" || page === "seller-account")) await loadSeller();
      if (role === "admin") await loadAdmin();
      if (!isEditing() && state.page === page) render();
    } catch (error) { toast(error.message); }
  };
  const refreshLive = async () => {
    await refreshOrdersAndNotifications();
    if (isCustomer) await loadCatalog();
    if (role === "seller") await loadSeller();
    if (role === "admin") await loadAdmin();
    if (isEditing()) { navMarkup(sidebar); navMarkup(mobileNav, true); } else render();
  };
  let pollErrorShown = false;
  const poll = async () => {
    if (document.hidden) return;
    try { await refreshLive(); pollErrorShown = false; }
    catch (error) { if (!pollErrorShown) { pollErrorShown = true; toast(`Pembaruan aktivitas gagal: ${error.message}`); } }
  };
  const initialize = async () => {
    render();
    try {
      await refreshOrdersAndNotifications();
      if (isCustomer) await loadCatalog();
      if (role === "seller") await loadSeller();
      if (role === "admin") await loadAdmin();
    } catch (error) { toast(`Data belum dapat dimuat: ${error.message}`); }
    state.loading = false;
    render();
    window.setInterval(() => { void poll(); }, POLL_MS);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) void poll(); });
  };

  // ------------------------------------------------------------------ aksi
  const run = async (button, task, successMessage) => {
    if (button) button.disabled = true;
    try {
      await task();
      await refreshLive();
      if (successMessage) toast(successMessage);
    } catch (error) {
      toast(error.message);
      if (button && button.isConnected) button.disabled = false;
    }
  };
  const changeOrderStatus = (button, order, next, reason) => run(button, () => apiRequest(`/api/orders/${order.db_id}/status`, { method: "PATCH", body: { status: next, reason: reason || null } }), `${order.id}: ${next}`);

  const addSellerModal = () => openModal("Tambah penjual", "Buat akun penjual sekaligus profil kiosnya.", `
    <div class="form-field"><label for="owner-name">Nama pemilik</label><input id="owner-name" name="name" required maxlength="100" placeholder="Nama lengkap pemilik"></div>
    <div class="form-field"><label for="owner-email">Email login</label><input id="owner-email" name="identity" type="email" required placeholder="penjual@contoh.com"></div>
    <div class="form-field"><label for="owner-password">Kata sandi sementara (min. 10 karakter)</label><input id="owner-password" name="password" type="password" minlength="10" required></div>
    <div class="form-field"><label for="shop-name">Nama kios</label><input id="shop-name" name="tenant_name" required maxlength="100" placeholder="Contoh: Warung Bu Sari"></div>
    <div class="form-field"><label for="shop-location">Lokasi kios</label><input id="shop-location" name="tenant_location" required maxlength="150" placeholder="Contoh: Kantin Utama · Blok A-2"></div>`,
  async (values) => {
    await apiRequest("/api/admin/accounts", { method: "POST", body: { ...values, role: "penjual" } });
    await refreshLive();
    toast("Akun penjual berhasil dibuat");
    return true;
  });
  const menuForm = (menu = {}) => `
    <div class="form-field"><label for="menu-name">Nama menu</label><input id="menu-name" name="name" required maxlength="100" value="${escapeHtml(menu.name || "")}" placeholder="Contoh: Nasi Uduk"></div>
    <div class="form-field"><label for="menu-category">Kategori</label><select id="menu-category" name="category">${CATEGORIES.map((name) => `<option ${menu.category === name ? "selected" : ""}>${name}</option>`).join("")}</select></div>
    <div class="form-field"><label for="menu-price">Harga (Rp)</label><input id="menu-price" name="price" type="number" min="500" max="1000000" step="500" required value="${menu.price ? Number(menu.price) : ""}" placeholder="15000"></div>
    <div class="form-field"><label for="menu-desc">Deskripsi singkat (opsional)</label><input id="menu-desc" name="description" maxlength="255" value="${escapeHtml(menu.description || "")}"></div>
    <div class="form-field"><label for="menu-photo">Foto menu (opsional)</label>
      ${menu.photo_url ? `<div class="photo-current"><img src="${escapeHtml(menu.photo_url)}" alt=""><label class="photo-remove"><input type="checkbox" name="remove_photo" value="1"> Hapus foto</label></div>` : ""}
      <input id="menu-photo" name="photo" type="file" accept="image/png,image/jpeg,image/webp">
      <small class="field-hint">JPG atau PNG. Foto dikecilkan otomatis sebelum disimpan.</small></div>`;
  const menuPayload = (values) => ({ name: values.name.trim(), category: values.category, price: Number(values.price), description: values.description || null });
  const imageToDataUrl = (file, maxSide, mime, quality, maxChars) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Berkas tidak dapat dibaca."));
    reader.onload = () => {
      const image = new Image();
      image.onerror = () => reject(new Error("Berkas bukan gambar yang valid (pakai JPG atau PNG)."));
      image.onload = () => {
        const scale = Math.min(1, maxSide / Math.max(image.width, image.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.max(1, Math.round(image.width * scale));
        canvas.height = Math.max(1, Math.round(image.height * scale));
        const context = canvas.getContext("2d");
        context.fillStyle = "#fff";
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        let q = quality;
        let output = canvas.toDataURL(mime, q);
        while (output.length > maxChars && q > 0.4) { q -= 0.1; output = canvas.toDataURL(mime, q); }
        if (output.length > maxChars) reject(new Error("Foto terlalu besar. Pilih foto lain."));
        else resolve(output);
      };
      image.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
  // Foto dikirim terpisah dari data menu; kegagalan foto tidak membatalkan menu yang sudah tersimpan.
  const applyMenuPhoto = async (menuId, values) => {
    try {
      if (values.photo && values.photo.size) {
        const image = await imageToDataUrl(values.photo, 640, "image/jpeg", 0.82, 380000);
        await apiRequest(`/api/seller/menus/${menuId}/photo`, { method: "PUT", body: { image } });
      } else if (values.remove_photo) {
        await apiRequest(`/api/seller/menus/${menuId}/photo`, { method: "DELETE" });
      }
    } catch (error) { toast(`Menu tersimpan, tetapi foto gagal: ${error.message}`); }
  };
  const addMenuModal = () => openModal("Tambah menu", "Menu baru langsung tampil di katalog mahasiswa.", menuForm(), async (values) => {
    const created = await apiRequest("/api/seller/menus", { method: "POST", body: menuPayload(values) });
    await applyMenuPhoto(created.id, values);
    await loadSeller(); render();
    toast("Menu baru berhasil ditambahkan");
    return true;
  }, "seller-theme");
  const editMenuModal = (menu) => openModal("Ubah menu", "Perubahan harga langsung tampil di katalog.", menuForm(menu), async (values) => {
    await apiRequest(`/api/seller/menus/${menu.id}`, { method: "PATCH", body: menuPayload(values) });
    await applyMenuPhoto(menu.id, values);
    await loadSeller(); render();
    toast("Menu diperbarui");
    return true;
  }, "seller-theme");

  document.addEventListener("click", (event) => {
    const store = event.target.closest("[data-store]");
    if (store && !event.target.closest("button")) {
      state.tenantId = Number(store.dataset.store);
      state.category = "Semua";
      state.search = "";
      return navigate("browse");
    }
    const target = event.target.closest("button, a[data-action]");
    if (!target) return;
    const data = target.dataset;
    if (data.page) {
      if (data.page === "browse") { state.tenantId = 0; state.category = "Semua"; state.search = ""; }
      return navigate(data.page);
    }
    if (data.category) { state.category = data.category; return render(); }
    if (data.tenantFilter !== undefined) {
      state.tenantId = Number(data.tenantFilter);
      state.category = "Semua";
      state.search = "";
      commitView();
      return render();
    }
    if (data.add) return addToCart(data.add);
    if (data.qty) return addToCart(data.qty, Number(data.change));
    if (data.orderFilter) { state.orderFilter = data.orderFilter; return render(); }
    if (data.sellerFilter) { state.sellerFilter = data.sellerFilter; return render(); }
    if (data.cancelOrder) {
      const order = state.orders.find((item) => String(item.db_id) === data.cancelOrder);
      if (!order) return;
      return confirmModal("Batalkan pesanan?", `Pesanan ${order.id} di ${order.shop} akan dibatalkan. Ini hanya bisa dilakukan sebelum penjual menerimanya.`, "Ya, batalkan", () => run(null, () => apiRequest(`/api/orders/${order.db_id}/cancel`, { method: "POST", body: {} }), `${order.id} dibatalkan`));
    }
    if (data.sellerOrder) {
      const order = state.orders.find((item) => String(item.db_id) === data.sellerOrder);
      if (!order) return;
      if (data.next === "Ditolak") {
        return openModal("Tolak pesanan", `Pesanan ${escapeHtml(order.id)} akan ditolak dan pemesan diberi tahu.`, `<div class="form-field"><label for="reject-reason">Alasan (opsional)</label><input id="reject-reason" name="reason" maxlength="200" placeholder="Contoh: bahan habis"></div>`, async (values) => { await changeOrderStatus(null, order, "Ditolak", values.reason); return true; }, "seller-theme", "Tolak pesanan");
      }
      if (data.next === "Tidak Diambil") {
        return confirmModal("Tandai tidak diambil?", `Pesanan ${order.id} akan ditandai tidak diambil dan slotnya tetap terhitung.`, "Ya, tandai", () => changeOrderStatus(null, order, "Tidak Diambil"), "seller-theme");
      }
      return void changeOrderStatus(target, order, data.next);
    }
    if (data.paymentOrder) {
      const order = state.orders.find((item) => String(item.db_id) === data.paymentOrder);
      return void run(target, () => apiRequest(`/api/orders/${data.paymentOrder}/payment`, { method: "PATCH", body: { payment_status: data.payment } }), order ? `${order.id}: ${data.payment}` : "");
    }
    if (data.menuToggle) {
      const menu = state.sellerMenus.find((item) => item.id === Number(data.menuToggle));
      if (!menu) return;
      return void run(target, () => apiRequest(`/api/seller/menus/${menu.id}`, { method: "PATCH", body: { is_available: !menu.is_available } }), `${menu.name}: ${menu.is_available ? "ditandai Habis" : "tersedia lagi"}`);
    }
    if (data.menuEdit) { const menu = state.sellerMenus.find((item) => item.id === Number(data.menuEdit)); return menu && editMenuModal(menu); }
    if (data.menuDelete) {
      const menu = state.sellerMenus.find((item) => item.id === Number(data.menuDelete));
      if (!menu) return;
      return confirmModal("Hapus menu?", `${menu.name} akan dihapus dari katalog. Riwayat pesanan lama tidak berubah.`, "Hapus", () => run(null, () => apiRequest(`/api/seller/menus/${menu.id}`, { method: "DELETE" }), "Menu dihapus"), "seller-theme");
    }
    if (data.accountToggle) {
      const makeActive = data.active === "1";
      const account = state.accounts.find((item) => item.id === Number(data.accountToggle));
      if (!account) return;
      return confirmModal(makeActive ? "Aktifkan akun?" : "Nonaktifkan akun?", `${account.name} ${makeActive ? "dapat masuk kembali." : "tidak dapat masuk dan kiosnya disembunyikan dari katalog."}`, makeActive ? "Aktifkan" : "Nonaktifkan", () => run(null, () => apiRequest(`/api/admin/accounts/${account.id}`, { method: "PATCH", body: { is_active: makeActive } }), "Status akun diperbarui"));
    }
    switch (data.action) {
      case "checkout": return void checkout();
      case "clear-cart": clearCart(); return render();
      case "toggle-seller": return void run(target, () => apiRequest("/api/seller/tenant", { method: "PATCH", body: { is_open: !state.tenant.is_open } }), state.tenant && state.tenant.is_open ? "Kios sekarang tutup" : "Kios sekarang buka");
      case "add-seller": return addSellerModal();
      case "add-menu": return addMenuModal();
      case "back": window.history.back(); return undefined;
      case "remove-shop-photo": return void run(target, () => apiRequest("/api/seller/photo", { method: "DELETE" }), "Foto kios dihapus");
      case "remove-qris": return void run(target, () => apiRequest("/api/seller/qris", { method: "DELETE" }), "QRIS dihapus");
      case "close-modal": return closeModal();
      case "read-notifications": return void run(target, () => apiRequest("/api/notifications/read", { method: "PATCH" }), "Semua notifikasi ditandai dibaca");
      default: return undefined;
    }
  });
  const fileToQrisDataUrl = (file) => new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Berkas tidak dapat dibaca."));
    reader.onload = () => {
      const image = new Image();
      image.onerror = () => reject(new Error("Berkas bukan gambar yang valid."));
      image.onload = () => {
        const scale = Math.min(1, 560 / Math.max(image.width, image.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(image.width * scale);
        canvas.height = Math.round(image.height * scale);
        const context = canvas.getContext("2d");
        context.fillStyle = "#fff";
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        let output = canvas.toDataURL("image/png");
        if (output.length > 550000) output = canvas.toDataURL("image/jpeg", 0.9);
        resolve(output);
      };
      image.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
  document.addEventListener("change", async (event) => {
    if (event.target.id !== "qris-file" || !event.target.files.length) return;
    try {
      const image = await fileToQrisDataUrl(event.target.files[0]);
      await apiRequest("/api/seller/qris", { method: "PUT", body: { image } });
      await refreshLive();
      toast("QRIS kios disimpan");
    } catch (error) { toast(error.message); }
  });
  document.addEventListener("change", async (event) => {
    if (event.target.id !== "shop-photo-file" || !event.target.files.length) return;
    try {
      const image = await imageToDataUrl(event.target.files[0], 480, "image/jpeg", 0.85, 300000);
      await apiRequest("/api/seller/photo", { method: "PUT", body: { image } });
      await refreshLive();
      toast("Foto kios disimpan");
    } catch (error) { toast(error.message); }
  });
  document.addEventListener("submit", (event) => {
    if (event.target.id !== "tenant-settings") return;
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.target).entries());
    void run(event.target.querySelector("button"), () => apiRequest("/api/seller/tenant", { method: "PATCH", body: { prep_minutes: Number(values.prep_minutes), slot_capacity: Number(values.slot_capacity) } }), "Pengaturan disimpan");
  });
  const restoreFocus = (selector, cursor) => {
    const input = appContent.querySelector(selector);
    if (input) { input.focus(); input.setSelectionRange(cursor, cursor); }
  };
  document.addEventListener("input", (event) => {
    if (event.target.matches("[data-search]")) {
      const cursor = event.target.selectionStart;
      state.search = event.target.value;
      if (state.page !== "browse") { state.tenantId = 0; state.page = "browse"; commitView(); }
      render();
      restoreFocus("[data-search]", cursor);
    } else if (event.target.matches("[data-admin-search]")) {
      const cursor = event.target.selectionStart;
      state.adminSearch = event.target.value;
      render();
      restoreFocus("[data-admin-search]", cursor);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && modalRoot.innerHTML) closeModal();
    if (event.key === "Enter" && event.target.matches("[data-store]")) { state.tenantId = Number(event.target.dataset.store); state.category = "Semua"; state.search = ""; navigate("browse"); }
  });

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => {}); });
  }
  const accountChip = document.querySelector(".account-button");
  if (accountChip && role === "seller") {
    accountChip.classList.add("clickable");
    accountChip.title = "Pengaturan akun";
    accountChip.addEventListener("click", () => navigate("seller-account"));
  }
  state.views = [snapshotView()];
  window.history.replaceState({ kantinskuy: 0 }, "");
  void initialize();
})();
