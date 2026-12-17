(() => {
  const products = [
    { id: 1, name: "Nasi Goreng Spesial", seller: "Warung Bu Siti", price: 18000, category: "Makanan berat", icon: "🍛", rating: "4.9", tag: "Favorit" },
    { id: 2, name: "Mie Ayam Bakso", seller: "Mie Ayam Pak Darto", price: 15000, category: "Makanan berat", icon: "🍜", rating: "4.8", tag: "Terlaris" },
    { id: 3, name: "Ayam Geprek", seller: "Dapur Kak Nisa", price: 17000, category: "Makanan berat", icon: "🍗", rating: "4.8", tag: "Pedas" },
    { id: 4, name: "Roti Bakar Cokelat", seller: "Kedai Senja", price: 12000, category: "Camilan", icon: "🥪", rating: "4.7", tag: "Baru" },
    { id: 5, name: "Es Kopi Susu", seller: "Kopi Sudut Kampus", price: 14000, category: "Minuman", icon: "🧋", rating: "4.9", tag: "Favorit" },
    { id: 6, name: "Pisang Crispy", seller: "Warung Bu Siti", price: 10000, category: "Camilan", icon: "🍌", rating: "4.6", tag: "" },
    { id: 7, name: "Soto Ayam", seller: "Dapur Kak Nisa", price: 16000, category: "Makanan berat", icon: "🍲", rating: "4.8", tag: "" },
    { id: 8, name: "Es Teh Lemon", seller: "Kopi Sudut Kampus", price: 7000, category: "Minuman", icon: "🍹", rating: "4.7", tag: "Segar" },
  ];
  const categories = [
    { name: "Semua", icon: "✨" },
    { name: "Makanan berat", icon: "🍱" },
    { name: "Camilan", icon: "🥐" },
    { name: "Minuman", icon: "🥤" },
  ];
  const stores = [
    { name: "Warung Bu Siti", detail: "Makanan rumahan · Blok A", icon: "🍲" },
    { name: "Kedai Senja", detail: "Camilan · Gedung B", icon: "🥪" },
    { name: "Kopi Sudut Kampus", detail: "Minuman · Student center", icon: "☕" },
  ];
  const statusStyles = {
    "Menunggu konfirmasi": "yellow",
    "Sedang diproses": "blue",
    "Siap diambil": "green",
    "Selesai": "gray",
    "Ditolak": "red",
  };
  const navItems = {
    guest: [
      { page: "home", label: "Beranda", icon: "⌂" },
      { page: "browse", label: "Cari makanan", icon: "⌕" },
      { page: "orders", label: "Pesanan", icon: "▣" },
    ],
    student: [
      { page: "home", label: "Beranda", icon: "⌂" },
      { page: "browse", label: "Cari makanan", icon: "⌕" },
      { page: "orders", label: "Pesanan", icon: "▣", count: 2 },
      { page: "notifications", label: "Notifikasi", icon: "♧", count: 1 },
      { page: "profile", label: "Profil", icon: "◉" },
    ],
    dosen: [
      { page: "home", label: "Beranda", icon: "⌂" },
      { page: "browse", label: "Cari makanan", icon: "⌕" },
      { page: "orders", label: "Pesanan", icon: "▣" },
      { page: "notifications", label: "Notifikasi", icon: "♧" },
      { page: "profile", label: "Profil", icon: "◉" },
    ],
    seller: [
      { page: "seller-home", label: "Ringkasan", icon: "⌂" },
      { page: "seller-orders", label: "Pesanan masuk", icon: "▣", count: 2 },
      { page: "seller-menu", label: "Menu saya", icon: "▤" },
      { page: "seller-slots", label: "Jadwal pickup", icon: "◷" },
    ],
    admin: [
      { page: "admin-home", label: "Ringkasan", icon: "▦" },
      { page: "admin-sellers", label: "Penjual", icon: "♙" },
      { page: "admin-students", label: "Mahasiswa", icon: "♧" },
      { page: "admin-orders", label: "Pesanan", icon: "▣" },
    ],
  };
  const dashboardContext = JSON.parse(document.getElementById("dashboard-context").textContent);
  const serverMode = dashboardContext.orders_api === true;
  const guestMode = dashboardContext.guest_mode === true;
  const accountName = dashboardContext.full_name;
  const firstName = accountName.trim().split(/\s+/)[0] || accountName;
  const sellerName = dashboardContext.seller_name || accountName;
  const orderData = [
    { id: "KS-0142", customer: "Aditya Pratama", shop: "Warung Bu Siti", items: "Nasi Goreng Spesial × 1", total: 18000, status: "Menunggu konfirmasi", time: "Hari ini, 11.32" },
    { id: "KS-0138", customer: "Nadia Putri", shop: "Kedai Senja", items: "Roti Bakar Cokelat × 1 · Es Teh × 1", total: 19000, status: "Siap diambil", time: "Hari ini, 10.48" },
    { id: "KS-0124", customer: "Rizky Ramadhan", shop: "Kopi Sudut Kampus", items: "Es Kopi Susu × 1", total: 14000, status: "Selesai", time: "Kemarin, 14.15" },
  ];
  const sellerOrders = [
    { id: "KS-0142", customer: "Aditya Pratama", shop: "Warung Bu Siti", items: "Nasi Goreng Spesial × 1", total: 18000, status: "Menunggu konfirmasi", time: "11.32" },
    { id: "KS-0141", customer: "Nadia Putri", shop: "Warung Bu Siti", items: "Ayam Geprek × 1 · Es Teh Lemon × 1", total: 24000, status: "Menunggu konfirmasi", time: "11.27" },
    { id: "KS-0139", customer: "Rizky Ramadhan", shop: "Dapur Kak Nisa", items: "Soto Ayam × 1", total: 16000, status: "Sedang diproses", time: "11.10" },
    { id: "KS-0136", customer: "Dinda Safitri", shop: "Warung Bu Siti", items: "Nasi Goreng Spesial × 1", total: 18000, status: "Siap diambil", time: "10.52" },
  ];
  const adminRows = {
    sellers: [
      ["Warung Bu Siti", "Bu Siti Rahma", "Blok A-1", "Aktif"],
      ["Kedai Senja", "Raka Pratama", "Gedung B", "Aktif"],
      ["Kopi Sudut Kampus", "Bima Saputra", "Student Center", "Aktif"],
      ["Dapur Kak Nisa", "Nisa Amelia", "Blok C-2", "Menunggu"],
    ],
    students: [
      ["Aditya Pratama", "20241320050", "aditya@kampus.ac.id", "Aktif"],
      ["Nadia Putri", "20241320074", "nadia@kampus.ac.id", "Aktif"],
      ["Rizky Ramadhan", "20241320091", "rizky@kampus.ac.id", "Aktif"],
      ["Dinda Safitri", "20241320112", "dinda@kampus.ac.id", "Aktif"],
    ],
  };
  const savedOrderState = serverMode ? null : JSON.parse(window.localStorage.getItem("kantinskuy-orders") || "null");
  const state = {
    role: dashboardContext.role,
    page: dashboardContext.role === "seller" ? "seller-home" : dashboardContext.role === "admin" ? "admin-home" : "home",
    category: "Semua",
    search: "",
    cart: {},
    orders: serverMode ? [] : Array.isArray(savedOrderState?.orders) ? savedOrderState.orders : [...orderData],
    sellerOrders: serverMode ? [] : Array.isArray(savedOrderState?.sellerOrders) ? savedOrderState.sellerOrders : sellerOrders.map((order) => ({ ...order })),
    notifications: serverMode ? [] : [
      { icon: "🛍️", title: "Pesanan berhasil dibuat", body: "Pesanan KS-0138 dari Kedai Senja siap diambil di Gedung B.", time: "12 menit lalu" },
      { icon: "✅", title: "Pesanan selesai", body: "Terima kasih sudah memesan di KantinSkuy. Selamat menikmati!", time: "Kemarin, 14.30" },
    ],
    sellerOpen: true,
    sellerFilter: "Semua",
    menu: products.slice(0, 5).map((product) => ({ ...product, available: true })),
    customSellers: [],
    payment: "QRIS",
    pickup: "12.00 – 12.30",
  };
  const appContent = document.getElementById("app-content");
  const sidebar = document.getElementById("sidebar");
  const mobileNav = document.getElementById("mobile-nav");
  const modalRoot = document.getElementById("modal-root");
  let selectedOrderStatus = "Semua";

  const persistOrders = () => {
    if (serverMode) return;
    window.localStorage.setItem("kantinskuy-orders", JSON.stringify({
      orders: state.orders,
      sellerOrders: state.sellerOrders,
    }));
  };
  const sellerOrdersForCurrentShop = () => state.sellerOrders.filter((order) => !order.shop || order.shop === sellerName);
  const money = (amount) => `Rp${new Intl.NumberFormat("id-ID").format(amount)}`;
  const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
  const statusClass = (status) => {
    const style = statusStyles[status];
    return style === "yellow" ? "" : style || "";
  };
  const statusPill = (status) => `<span class="status-pill ${statusClass(status)}">${escapeHtml(status)}</span>`;
  const heading = (eyebrow, title, description, action = "") => `
    <div class="page-heading">
      <div><p class="eyebrow">${eyebrow}</p><h1>${title}</h1><p>${description}</p></div>
      ${action}
    </div>`;
  const navMarkup = (container, mobile = false) => {
    const items = navItems[state.role];
    const activePage = state.page;
    const links = items.map((item) => {
      const count = serverMode && item.page === "orders"
        ? state.orders.filter((order) => !["Selesai", "Ditolak"].includes(order.status)).length
        : serverMode && item.page === "notifications"
          ? state.notifications.filter((notification) => !notification.is_read).length
          : serverMode && item.page === "seller-orders"
            ? state.sellerOrders.filter((order) => order.status === "Menunggu konfirmasi").length
            : item.count;
      return `
      <button class="side-link ${activePage === item.page ? "active" : ""}" type="button" data-page="${item.page}">
        <span class="nav-icon">${item.icon}</span><span>${item.label}</span>
        ${count ? `<span class="nav-count">${count}</span>` : ""}
      </button>`;
    }).join("");
    if (mobile) {
      container.innerHTML = links;
      return;
    }
    container.innerHTML = `
      <p class="sidebar-label">${state.role === "guest" || state.role === "student" || state.role === "dosen" ? "Menu utama" : state.role === "seller" ? "Kelola kios" : "Administrasi"}</p>
      <div class="side-links">${links}</div>
      ${state.role === "guest" || state.role === "student" || state.role === "dosen" ? `<div class="side-note"><p>Jeda makan, tanpa antre ✨</p><small>Pesan sekarang dan ambil saat istirahat tiba.</small></div>` : ""}
      ${state.role === "seller" ? `<div class="side-note"><p>Butuh bantuan?</p><small>Tim KantinSkuy siap bantu kiosmu berkembang.</small></div>` : ""}
      ${state.role === "admin" ? `<div class="side-note"><p>Panel pengelola</p><small>Data demo untuk pratinjau tampilan admin.</small></div>` : ""}`;
  };
  const updateTopbar = () => {
    document.body.classList.toggle("seller-theme", state.role === "seller");
  };
  const productCard = (product) => `
    <article class="product-card">
      <div class="product-art"><span class="food-emoji">${product.icon}</span>
        ${product.tag ? `<span class="product-tag">${escapeHtml(product.tag)}</span>` : ""}
        <button class="product-fav" type="button" data-favorite="${product.id}" aria-label="Simpan favorit">♡</button>
      </div>
      <div class="product-info">
        <h3>${escapeHtml(product.name)}</h3><div class="product-seller">${escapeHtml(product.seller)}</div>
        <div class="product-meta"><span class="product-price">${money(product.price)}</span>
          <span class="rating">★ ${product.rating}</span>
          <button class="add-button" type="button" data-add="${product.id}" aria-label="Tambah ${escapeHtml(product.name)}">+</button>
        </div>
      </div>
    </article>`;
  const visibleProducts = () => products.filter((product) => {
    const matchesCategory = state.category === "Semua" || product.category === state.category;
    const term = state.search.toLowerCase().trim();
    const matchesSearch = !term || `${product.name} ${product.seller} ${product.category}`.toLowerCase().includes(term);
    return matchesCategory && matchesSearch;
  });
  const categoryMarkup = () => `<div class="categories">${categories.map((category) => `
    <button class="category-chip ${state.category === category.name ? "active" : ""}" type="button" data-category="${escapeHtml(category.name)}">
      <span class="category-emoji">${category.icon}</span>${escapeHtml(category.name)}
    </button>`).join("")}</div>`;
  const storesMarkup = () => `<div class="store-list">${stores.map((store) => `
    <article class="store-card"><span class="store-avatar">${store.icon}</span>
      <div class="store-copy"><strong>${escapeHtml(store.name)}</strong><small>${escapeHtml(store.detail)}</small></div>
      <span class="store-open">BUKA</span>
    </article>`).join("")}</div>`;
  const cartContents = () => Object.entries(state.cart).map(([id, quantity]) => {
    const product = products.find((item) => item.id === Number(id));
    return product ? { product, quantity } : null;
  }).filter(Boolean);
  const cartTotal = () => cartContents().reduce((total, item) => total + item.product.price * item.quantity, 0);
  const cartMarkup = () => {
    const items = cartContents();
    return `<aside class="pickup-card ${items.length ? "has-items" : ""}">
      <h3>Keranjang saya</h3><p>${items.length ? `${items.length} pilihan menu` : "Pilih menu favoritmu dulu"}</p>
      ${items.length ? `<div class="cart-lines">${items.map(({ product, quantity }) => `
        <div class="cart-line"><span>${product.icon}</span><span class="cart-name">${escapeHtml(product.name)}</span>
          <span class="qty-controls"><button type="button" data-qty="${product.id}" data-change="-1" aria-label="Kurangi">−</button><strong>${quantity}</strong><button type="button" data-qty="${product.id}" data-change="1" aria-label="Tambah">+</button></span>
        </div>`).join("")}</div>
        <div class="cart-total"><span>Total</span><span>${money(cartTotal())}</span></div>
        <button class="primary-button" type="button" data-action="checkout">Lanjut pesan <span>→</span></button>`
        : `<div class="cart-empty"><span>🛍️</span>Keranjangmu masih kosong</div>`}
    </aside>`;
  };
  const studentHome = () => {
    const popular = visibleProducts().slice(0, 3);
    const greeting = `Halo, ${escapeHtml(firstName)}! 👋`;
    const description = state.role === "dosen" ? "Pesan santapanmu sebelum jadwal berikutnya." : "Lagi pengin makan apa hari ini?";
    return `${heading("SENIN, WAKTUNYA MAKAN ENAK", greeting, description, `<label class="search-box"><span>⌕</span><input aria-label="Cari menu atau kios" placeholder="Cari menu atau kios..." data-search></label>`)}
      <section class="hero"><div class="hero-copy"><p class="hero-kicker">Istirahat jadi lebih santai</p><h2>Pesan dulu,<br>ambil tanpa antre.</h2><p>Menu favorit kampus, tinggal pesan dari genggamanmu.</p><button class="hero-button" type="button" data-page="browse">Jelajahi menu <span>→</span></button></div><div class="hero-art" aria-hidden="true">🍱</div></section>
      <div class="content-grid"><div>
        <section><div class="section-title"><div><h2>Mau makan apa?</h2><p>Pilih dari menu favorit di sekitar kampus</p></div></div>${categoryMarkup()}</section>
        <section><div class="section-title"><div><h2>Populer hari ini</h2><p>Pilihan yang lagi disukai teman-temanmu</p></div><button class="text-button" type="button" data-page="browse">Lihat semua →</button></div>
          ${popular.length ? `<div class="product-grid">${popular.map(productCard).join("")}</div>` : `<div class="empty-state"><span>🔎</span><h3>Menu belum ditemukan</h3><p>Coba kategori yang berbeda.</p></div>`}</section>
        <section><div class="section-title"><div><h2>Kios pilihan</h2><p>Siap melayani pesananmu</p></div></div>${storesMarkup()}</section>
        <section><div class="section-title"><div><h2>Aktivitas pesanan</h2><p>Pantau pesanan terbaru kamu</p></div><button class="text-button" type="button" data-page="orders">Lihat semua →</button></div>
          ${state.orders.slice(0, 2).map((order) => `<article class="order-card"><div><span class="order-id">${escapeHtml(order.id)} · ${escapeHtml(order.time)}</span><h3>${escapeHtml(order.shop)}</h3><p>${escapeHtml(order.items)}</p></div>${statusPill(order.status)}</article>`).join("") || `<div class="empty-state"><span>🧾</span><h3>Belum ada aktivitas</h3><p>Pesanan yang kamu buat akan muncul di sini.</p></div>`}</section>
      </div>${cartMarkup()}</div>`;
  };
  const browsePage = () => {
    const found = visibleProducts();
    return `${heading("MENU KANTIN", "Temukan favoritmu", "Cari menu dan kios, lalu pesan untuk pickup.", `<label class="search-box"><span>⌕</span><input aria-label="Cari menu atau kios" placeholder="Coba “ayam geprek”..." data-search value="${escapeHtml(state.search)}"></label>`)}
      <div class="info-strip"><span>⏱️</span><div><strong>Hemat waktu istirahatmu.</strong> Pesan online, pilih jadwal, lalu tinggal ambil di kios.</div></div>
      <div class="section-title"><div><h2>Semua menu</h2><p>${found.length} menu tersedia</p></div></div>${categoryMarkup()}
      ${found.length ? `<div class="content-grid"><div class="product-grid">${found.map(productCard).join("")}</div>${cartMarkup()}</div>` : `<div class="empty-state"><span>🔎</span><h3>Menu belum ditemukan</h3><p>Coba kata kunci atau kategori yang berbeda.</p></div>`}`;
  };
  const ordersPage = () => `${heading("AKTIVITASMU", "Pesanan saya", "Pantau pesanan dan riwayat makanmu.")}
    <div class="tabs">${["Semua", "Berlangsung", "Selesai"].map((filter) => `<button class="tab-button ${selectedOrderStatus === filter ? "active" : ""}" type="button" data-order-filter="${filter}">${filter}</button>`).join("")}</div>
    <section class="list-panel">${state.orders.filter((order) => selectedOrderStatus === "Semua" || (selectedOrderStatus === "Selesai" ? order.status === "Selesai" : !["Selesai", "Ditolak"].includes(order.status))).map((order) => `
      <article class="order-card receipt-card"><div><div class="receipt-heading"><span class="eyebrow">BUKTI PESANAN</span><span class="order-id">${escapeHtml(order.id)} · ${escapeHtml(order.time)}</span></div><div class="receipt-queue"><span>Nomor antrean</span><strong>#${escapeHtml(order.queue_number || "—")}</strong></div><h3>${escapeHtml(order.shop)}</h3><p>Pemesan <strong>${escapeHtml(order.customer)}</strong></p><p>${escapeHtml(order.items)}</p><p>Mode <strong>${escapeHtml(order.service_mode || "Dibungkus")}</strong></p><p>Total pembayaran <strong>${money(order.total)}</strong></p>${order.service_mode !== "Makan di tempat" && order.pickup ? `<p>Waktu ambil <strong>${escapeHtml(order.pickup)}</strong></p>` : ""}${order.payment ? `<p>Metode bayar <strong>${escapeHtml(order.payment)}</strong></p>` : ""}</div><div class="receipt-status">${statusPill(order.status)}</div></article>`).join("") || `<div class="empty-state"><span>🧾</span><h3>Belum ada pesanan</h3><p>Pesanan kamu akan tampil di sini.</p></div>`}</section>`;
  const notificationsPage = () => `${heading("KABAR TERBARU", "Notifikasi", "Info terbaru tentang pesanan dan akunmu.", `<button class="text-button" type="button" data-action="read-notifications">Tandai semua dibaca</button>`)}
    <section class="list-panel">${state.notifications.map((notification) => `
      <article class="notification-card"><span class="notification-icon">${notification.icon}</span><div><h3>${escapeHtml(notification.title)}</h3><p>${escapeHtml(notification.body)}</p><small>${escapeHtml(notification.time)}</small></div></article>`).join("") || `<div class="empty-state"><span>🔔</span><h3>Belum ada notifikasi</h3><p>Info pesanan terbaru akan muncul di sini.</p></div>`}</section>`;
  const profilePage = () => `${heading("AKUNMU", "Profil saya", "Kelola informasi akun dan preferensimu.")}
    <section class="profile-panel"><div class="profile-top"><span class="avatar">${escapeHtml(firstName.charAt(0).toUpperCase())}</span><div><h2>${escapeHtml(accountName)}</h2><p>${escapeHtml(dashboardContext.role_label)}${dashboardContext.nim ? ` · ${escapeHtml(dashboardContext.nim)}` : ""}</p></div></div>
      ${[["Email", dashboardContext.email || "Belum diatur"], ["NIM", dashboardContext.nim || "Tidak berlaku"], ["Metode pembayaran", "QRIS · Tunai"], ["Bantuan", "Pertanyaan yang sering diajukan"]].map(([title, detail]) => `<div class="profile-row"><span><strong>${title}</strong><small>${escapeHtml(detail)}</small></span><span class="profile-arrow">›</span></div>`).join("")}</section>`;
  const sellerOrderCard = (order) => `<article class="seller-order"><div><span class="order-id">${escapeHtml(order.id)} · ${escapeHtml(order.time)}</span><h3>Antrean #${escapeHtml(order.queue_number || "—")} · ${escapeHtml(order.customer)}</h3><p>${escapeHtml(order.items)}</p><p>Mode <strong>${escapeHtml(order.service_mode || "Dibungkus")}</strong></p><p>Total <strong>${money(order.total)}</strong></p>${order.service_mode !== "Makan di tempat" && order.pickup ? `<p>Pickup <strong>${escapeHtml(order.pickup)}</strong></p>` : ""}${order.payment ? `<p>Metode bayar <strong>${escapeHtml(order.payment)}</strong></p>` : ""}</div>
    <div class="seller-order-actions">${statusPill(order.status)}
      ${order.status === "Menunggu konfirmasi" ? `<button type="button" data-seller-order="${serverMode ? order.serverId : escapeHtml(order.id)}" data-next="Sedang diproses">Terima pesanan</button><button class="reject" type="button" data-seller-order="${serverMode ? order.serverId : escapeHtml(order.id)}" data-next="Ditolak">Tolak</button>` : ""}
      ${order.status === "Sedang diproses" ? `<button type="button" data-seller-order="${serverMode ? order.serverId : escapeHtml(order.id)}" data-next="Siap diambil">Tandai siap</button>` : ""}
      ${order.status === "Siap diambil" ? `<button type="button" data-seller-order="${serverMode ? order.serverId : escapeHtml(order.id)}" data-next="Selesai">Selesaikan</button>` : ""}
    </div></article>`;
  const sellerHome = () => `${heading("DASHBOARD PENJUAL", `Selamat datang, ${escapeHtml(firstName)} 👋`, "Berikut ringkasan kiosmu hari ini.", `<button class="heading-action" type="button" data-page="seller-menu">Kelola menu</button>`)}
    <section class="seller-banner"><div><h2>${escapeHtml(sellerName)}</h2><p>${escapeHtml(dashboardContext.seller_location || "Profil kios perlu dilengkapi oleh admin")}</p></div><button class="seller-status" type="button" data-action="toggle-seller"><span class="toggle ${state.sellerOpen ? "on" : ""}"></span>${state.sellerOpen ? "Kios sedang buka" : "Kios sedang tutup"}</button></section>
    <div class="stats-grid"><article class="stat-card"><small>Pesanan hari ini</small><strong>${sellerOrdersForCurrentShop().length + (serverMode ? 0 : 8)}</strong><span class="stat-trend">${serverMode ? "Data pesanan tersimpan" : "↑ 12% dari kemarin"}</span></article><article class="stat-card"><small>Pendapatan hari ini</small><strong>${serverMode ? money(sellerOrdersForCurrentShop().reduce((sum, order) => sum + order.total, 0)) : "Rp386.000"}</strong><span class="stat-trend">${serverMode ? "Total nilai pesanan kios" : "↑ 8% dari kemarin"}</span></article><article class="stat-card"><small>Perlu dikonfirmasi</small><strong>${sellerOrdersForCurrentShop().filter((order) => order.status === "Menunggu konfirmasi").length}</strong><span class="stat-trend">Pesanan baru</span></article></div>
    <div class="section-title"><div><h2>Pesanan terbaru</h2><p>Kelola pesanan masuk dari mahasiswa</p></div><button class="text-button" type="button" data-page="seller-orders">Lihat semua →</button></div>
    ${sellerOrdersForCurrentShop().slice(0, 3).map(sellerOrderCard).join("")}`;
  const sellerOrdersPage = () => {
    const filters = ["Semua", "Menunggu konfirmasi", "Sedang diproses", "Siap diambil"];
    const filtered = sellerOrdersForCurrentShop().filter((order) => state.sellerFilter === "Semua" || order.status === state.sellerFilter);
    return `${heading("KELOLA PESANAN", "Pesanan masuk", "Terima dan siapkan pesanan mahasiswa.")}
      <div class="tabs">${filters.map((filter) => `<button class="tab-button ${state.sellerFilter === filter ? "active" : ""}" type="button" data-seller-filter="${filter}">${filter === "Menunggu konfirmasi" ? "Baru" : filter}</button>`).join("")}</div>
      ${filtered.map(sellerOrderCard).join("") || `<div class="empty-state"><span>📭</span><h3>Tidak ada pesanan</h3><p>Pesanan pada status ini akan muncul di sini.</p></div>`}`;
  };
  const sellerMenuPage = () => `${heading("KATALOG KIOS", "Menu saya", "Atur ketersediaan dan harga menu kiosmu.", `<button class="seller-button" style="width:auto;margin:0" type="button" data-action="add-menu">＋ Tambah menu</button>`)}
    <section class="list-panel">${state.menu.map((product) => `<article class="menu-row"><span class="menu-thumb">${product.icon}</span><span><strong>${escapeHtml(product.name)}</strong><small>${escapeHtml(product.category)}</small></span><span class="product-price">${money(product.price)}</span><span class="availability"><button class="toggle ${product.available ? "on" : ""}" type="button" data-menu-toggle="${product.id}" aria-label="Ubah ketersediaan"></button>${product.available ? "Tersedia" : "Habis"}</span></article>`).join("")}</section>`;
  const sellerSlotsPage = () => `${heading("JADWAL PENGAMBILAN", "Slot pickup", "Atur kapasitas agar pesanan tetap tertangani.")}
    <div class="info-strip"><span>💡</span><div>Slot yang tersedia akan ditampilkan kepada mahasiswa saat checkout.</div></div>
    <div class="section-title"><div><h2>Hari ini · Senin, 30 November</h2><p>Kapasitas pickup Warung Bu Siti</p></div><button class="seller-button" style="width:auto;margin:0" type="button" data-action="add-slot">＋ Tambah slot</button></div>
    <div class="slots-grid">${[["11.30 – 12.00", 7, 10], ["12.00 – 12.30", 9, 10], ["12.30 – 13.00", 4, 10], ["13.00 – 13.30", 2, 10], ["13.30 – 14.00", 0, 10], ["14.00 – 14.30", 0, 10]].map(([time, used, capacity]) => `<article class="slot-card"><strong>${time}</strong><small>${used} dari ${capacity} pesanan</small><div class="slot-occupancy"><span style="width:${used / capacity * 100}%"></span></div></article>`).join("")}</div>`;
  const adminRowsPage = (type) => {
    const rows = type === "sellers" ? [...adminRows.sellers, ...state.customSellers] : type === "orders"
      ? state.orders.map((order) => [order.id, order.customer || accountName, order.shop, money(order.total), order.status])
      : adminRows[type];
    const labels = type === "sellers" ? ["Nama kios", "Pemilik", "Lokasi", "Status"] : type === "students" ? ["Mahasiswa", "NIM", "Email", "Status"] : ["No. pesanan", "Mahasiswa", "Penjual", "Total", "Status"];
    const rowMarkup = rows.map((row, index) => `<tr><td><span class="table-user"><span class="table-avatar">${type === "orders" ? "K" : escapeHtml(row[0].charAt(0))}</span><span><strong>${escapeHtml(row[0])}</strong>${type === "sellers" ? `<small>ID kios KS-${String(index + 1).padStart(3, "0")}</small>` : ""}</span></span></td>${row.slice(1).map((cell) => `<td>${cell === "Aktif" || cell === "Selesai" || cell === "Siap diambil" ? `<span class="status-pill green">${escapeHtml(cell)}</span>` : cell === "Menunggu" || cell === "Menunggu konfirmasi" ? `<span class="status-pill">${escapeHtml(cell)}</span>` : cell === "Sedang diproses" ? `<span class="status-pill blue">${escapeHtml(cell)}</span>` : cell === "Ditolak" ? `<span class="status-pill red">${escapeHtml(cell)}</span>` : escapeHtml(cell)}</td>`).join("")}</tr>`).join("");
    return `<section class="table-panel"><div class="table-head"><h2>${type === "sellers" ? "Daftar penjual" : type === "students" ? "Mahasiswa terdaftar" : "Semua pesanan"}</h2><label class="search-box" style="min-width:190px;padding:8px 10px"><span>⌕</span><input aria-label="Cari data" placeholder="Cari data..."></label></div><div class="table-wrap"><table class="data-table"><thead><tr>${labels.map((label) => `<th>${label}</th>`).join("")}</tr></thead><tbody>${rowMarkup}</tbody></table></div></section>`;
  };
  const adminDashboard = () => `${heading("PANEL ADMIN", "Ringkasan kantin", "Pantau aktivitas KantinSkuy dari satu tempat.", `<a class="heading-action" href="${escapeHtml(dashboardContext.accounts_url)}">Kelola akun</a>`)}
    <section class="admin-banner"><div><h2>Halo, ${escapeHtml(firstName)} 👋</h2><p>Aktivitas kantin kampus terlihat baik hari ini.</p></div><span class="admin-date">Senin, 30 November 2026</span></section>
    <div class="admin-stats"><article class="admin-stat"><small>Total penjual</small><strong>${14 + state.customSellers.length}</strong><span>↑ 2 bulan ini</span></article><article class="admin-stat"><small>Mahasiswa aktif</small><strong>1.284</strong><span>↑ 8% bulan ini</span></article><article class="admin-stat"><small>Pesanan hari ini</small><strong>86</strong><span>↑ 14% dari kemarin</span></article><article class="admin-stat"><small>Transaksi hari ini</small><strong>Rp2,4 jt</strong><span>↑ 11% dari kemarin</span></article></div>
    <div class="section-title"><div><h2>Pesanan terbaru</h2><p>Aktivitas transaksi terbaru di kantin</p></div><button class="text-button" type="button" data-page="admin-orders">Lihat semua →</button></div>
    ${adminRowsPage("orders")}
    <div class="section-title"><div><h2>Penjual terbaru</h2><p>Kios yang terdaftar di KantinSkuy</p></div><button class="text-button" type="button" data-page="admin-sellers">Lihat semua →</button></div>${adminRowsPage("sellers")}`;
  const pageContent = () => {
    const studentPages = {
      home: studentHome,
      browse: browsePage,
      orders: ordersPage,
      notifications: notificationsPage,
      profile: profilePage,
    };
    const sellerPages = {
      "seller-home": sellerHome,
      "seller-orders": sellerOrdersPage,
      "seller-menu": sellerMenuPage,
      "seller-slots": sellerSlotsPage,
    };
    const adminPages = {
      "admin-home": adminDashboard,
      "admin-sellers": () => `${heading("MANAJEMEN", "Daftar penjual", "Tinjau dan kelola kios kantin.", `<button class="heading-action" type="button" data-action="add-seller">＋ Tambah penjual</button>`)}${adminRowsPage("sellers")}`,
      "admin-students": () => `${heading("MANAJEMEN", "Data mahasiswa", "Mahasiswa yang menggunakan KantinSkuy.")}${adminRowsPage("students")}`,
      "admin-orders": () => `${heading("TRANSAKSI", "Semua pesanan", "Pantau status seluruh pesanan kantin.")}${adminRowsPage("orders")}`,
    };
    return state.role === "guest" || state.role === "student" || state.role === "dosen" ? studentPages[state.page]() : state.role === "seller" ? sellerPages[state.page]() : adminPages[state.page]();
  };
  const render = () => {
    updateTopbar();
    navMarkup(sidebar);
    navMarkup(mobileNav, true);
    appContent.className = `main-content ${state.role === "seller" ? "seller-view" : state.role === "admin" ? "admin-view" : ""}`;
    appContent.innerHTML = pageContent();
  };
  const navigate = (page) => {
    state.page = page;
    render();
    appContent.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const toast = (message) => {
    const toastRegion = document.getElementById("toast-region");
    const element = document.createElement("div");
    element.className = "toast";
    element.textContent = message;
    toastRegion.append(element);
    window.setTimeout(() => element.remove(), 2800);
  };
  const serverMenuByName = new Map();
  let serverSyncErrorShown = false;
  const apiRequest = async (path, options = {}) => {
    const response = await fetch(path, {
      ...options,
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": dashboardContext.csrf_token || "",
        ...(options.headers || {}),
      },
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.detail || "Permintaan tidak dapat diproses.");
    }
    return payload;
  };
  const displayTime = (value) => {
    const date = new Date(value);
    return Number.isNaN(date.getTime())
      ? "Baru saja"
      : new Intl.DateTimeFormat("id-ID", {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      }).format(date);
  };
  const mapServerOrder = (order) => ({
    ...order,
    serverId: order.db_id,
    items: order.items.map((item) => `${item.name} × ${item.quantity}`).join(" · "),
    time: displayTime(order.created_at),
  });
  const refreshServerData = async () => {
    const ordersPath = guestMode ? "/api/guest/orders" : "/api/orders";
    const [orders, notifications] = await Promise.all([
      apiRequest(ordersPath),
      guestMode ? Promise.resolve([]) : apiRequest("/api/notifications"),
    ]);
    state.orders = orders.map(mapServerOrder);
    state.sellerOrders = orders.map(mapServerOrder);
    state.notifications = notifications.map((notification) => ({
      ...notification,
      body: notification.message,
      icon: notification.title.toLowerCase().includes("selesai") ? "✅" : "🛍️",
      time: displayTime(notification.created_at),
    }));
    serverSyncErrorShown = false;
    if (state.page === "browse") {
      navMarkup(sidebar);
      navMarkup(mobileNav, true);
    } else {
      render();
    }
  };
  const initializeServerData = async () => {
    try {
      const menus = await apiRequest("/api/menu");
      menus.forEach((menu) => {
        const product = products.find((item) => item.name === menu.name && item.seller === menu.tenant);
        if (product) {
          product.price = Number(menu.price);
          serverMenuByName.set(product.name, menu);
        }
      });
      await refreshServerData();
    } catch (error) {
      serverSyncErrorShown = true;
      toast(`Data pesanan belum dapat dimuat: ${error.message}`);
    }
  };
  const pollServerData = async () => {
    try {
      await refreshServerData();
    } catch (error) {
      if (!serverSyncErrorShown) {
        serverSyncErrorShown = true;
        toast(`Pembaruan aktivitas gagal: ${error.message}`);
      }
    }
  };
  const submitServerCheckout = async (values) => {
    const submitButton = modalRoot.querySelector(".submit");
    submitButton.disabled = true;
    submitButton.textContent = "Mengirim pesanan...";
    try {
      const items = cartContents().map(({ product, quantity }) => {
        const menu = serverMenuByName.get(product.name);
        if (!menu || menu.tenant !== product.seller) {
          throw new Error(`Menu ${product.name} belum tersedia di katalog server.`);
        }
        return { menu_id: menu.id, quantity };
      });
      const createdOrders = await apiRequest(guestMode ? "/api/guest/orders" : "/api/orders", {
        method: "POST",
        body: JSON.stringify({
          items,
          pickup_time: values.service_mode === "Makan di tempat" ? "Segera" : values.pickup,
          service_mode: values.service_mode,
          payment_method: values.payment,
          ...(guestMode ? {
            customer_name: values.customer_name,
          } : {}),
        }),
      });
      state.orders = [...createdOrders.map(mapServerOrder), ...state.orders];
      state.cart = {};
      modalRoot.innerHTML = "";
      try {
        await refreshServerData();
      } catch (error) {
        toast(`Pesanan tersimpan, tetapi aktivitas belum dapat diperbarui: ${error.message}`);
      }
      navigate("orders");
      toast(createdOrders.length === 1
        ? `Antrean #${createdOrders[0].queue_number} di ${createdOrders[0].shop} berhasil dibuat`
        : `Tiket terpisah: ${createdOrders.map((order) => `${order.shop} #${order.queue_number}`).join("; ")}`);
    } catch (error) {
      if (modalRoot.querySelector(".submit")) {
        const button = modalRoot.querySelector(".submit");
        button.disabled = false;
        button.textContent = "Buat pesanan";
      }
      toast(`Pesanan gagal dibuat: ${error.message}`);
    }
  };
  const addToCart = (id, change = 1) => {
    const product = products.find((item) => item.id === Number(id));
    if (!product) return;
    const next = (state.cart[id] || 0) + change;
    if (next > 0) state.cart[id] = next;
    else delete state.cart[id];
    render();
    if (change > 0) toast(`${product.name} ditambahkan ke keranjang`);
  };
  const openModal = (title, description, formMarkup, onSubmit, theme = "", submitLabel = "Simpan") => {
    modalRoot.innerHTML = `<div class="modal-backdrop" data-modal-backdrop><section class="modal ${theme}" role="dialog" aria-modal="true" aria-labelledby="modal-title"><div class="modal-header"><div><h2 id="modal-title">${title}</h2><p>${description}</p></div><button class="modal-close" type="button" data-action="close-modal" aria-label="Tutup">×</button></div><form id="modal-form">${formMarkup}<div class="modal-actions"><button type="button" data-action="close-modal">Batal</button><button class="submit" type="submit">${submitLabel}</button></div></form></section></div>`;
    modalRoot.querySelector("form").addEventListener("submit", (event) => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(event.currentTarget).entries());
      if (onSubmit(values)) modalRoot.innerHTML = "";
    });
    modalRoot.querySelector("[data-modal-backdrop]").addEventListener("click", (event) => {
      if (event.target === event.currentTarget) modalRoot.innerHTML = "";
    });
    modalRoot.querySelector("input, select")?.focus();
  };
  const checkout = () => {
    if (!cartContents().length) return toast("Keranjang masih kosong");
    const shopCount = new Set(cartContents().map(({ product }) => product.seller)).size;
    const splitNotice = shopCount > 1
      ? `<p class="checkout-split-note">${shopCount} kios dipilih. Tiap kios membuat bukti dan nomor antrean sendiri.</p>`
      : "";
    const guestFields = guestMode ? `
      <div class="form-field"><label for="checkout-name">Nama pemesan</label><input id="checkout-name" name="customer_name" type="text" maxlength="100" autocomplete="name" required placeholder="Nama yang akan disebut saat mengambil"></div>` : "";
    openModal("Atur pesananmu", guestMode ? "Isi nama pemesan, pilih jenis pesanan dan metode pembayaran." : "Pilih jenis pesanan dan metode pembayaran.", `
      ${guestFields}
      <div class="form-field"><label for="checkout-service-mode">Jenis pesanan</label><select id="checkout-service-mode" name="service_mode" data-service-mode><option value="Dibungkus">Dibungkus</option><option value="Makan di tempat">Makan di tempat</option></select></div>
      <div class="form-field"><label for="checkout-payment">Metode pembayaran</label><select id="checkout-payment" name="payment"><option>QRIS</option><option>Tunai di kantin</option><option>E-wallet</option></select></div>
      <div class="form-field" data-pickup-field><label for="checkout-pickup">Waktu pengambilan</label><select id="checkout-pickup" name="pickup"><option>12.00 – 12.30</option><option>12.30 – 13.00</option><option>13.00 – 13.30</option></select></div>
      <div class="info-strip" style="margin-top:14px"><span>🛍️</span><div>Total pesanan <strong>${money(cartTotal())}</strong>${guestMode ? "<br>Status pesanan dapat dilihat di menu Pesanan pada browser ini." : ""}${splitNotice}</div></div>`, (values) => {
      if (serverMode) {
        void submitServerCheckout(values);
        return false;
      }
      state.payment = values.payment;
      state.pickup = values.pickup;
      const itemsByShop = new Map();
      cartContents().forEach((item) => {
        const items = itemsByShop.get(item.product.seller) || [];
        items.push(item);
        itemsByShop.set(item.product.seller, items);
      });
      let nextOrderNumber = state.orders.reduce((highest, order) => Math.max(highest, Number(order.id.slice(-4)) || 0), 142) + 1;
      const orderNumbers = [];
      itemsByShop.forEach((items, shop) => {
        const sequenceNumber = nextOrderNumber++;
        const orderNumber = `KS-${String(sequenceNumber).padStart(4, "0")}`;
        const orderItems = items.map(({ product, quantity }) => `${product.name} × ${quantity}`).join(" · ");
        const total = items.reduce((sum, { product, quantity }) => sum + product.price * quantity, 0);
        const order = {
          id: orderNumber,
          customer: accountName,
          shop,
          items: orderItems,
          total,
          status: "Menunggu konfirmasi",
          queue_number: String(sequenceNumber).padStart(3, "0"),
          service_mode: values.service_mode,
          time: "Baru saja",
          pickup: values.service_mode === "Makan di tempat" ? "Segera" : values.pickup,
          payment: values.payment,
        };
        state.orders.unshift(order);
        state.sellerOrders.unshift({ ...order, time: "Baru saja" });
        state.notifications.unshift({ icon: "🛍️", title: "Pesanan berhasil dibuat", body: `Pesanan ${orderNumber} sudah dikirim ke ${shop}.`, time: "Baru saja" });
        orderNumbers.push(orderNumber);
      });
      persistOrders();
      state.cart = {};
      navigate("orders");
      toast(orderNumbers.length === 1 ? `Pesanan ${orderNumbers[0]} berhasil dibuat` : `${orderNumbers.length} pesanan berhasil dibuat`);
      return true;
    }, "", "Buat pesanan");
  };
  const addSellerModal = () => openModal("Tambah penjual", "Daftarkan kios baru ke KantinSkuy.", `
    <div class="form-field"><label for="shop-name">Nama kios</label><input id="shop-name" name="name" required placeholder="Contoh: Warung Bu Siti"></div>
    <div class="form-field"><label for="owner-name">Nama pemilik</label><input id="owner-name" name="owner" required placeholder="Nama lengkap pemilik"></div>
    <div class="form-field"><label for="shop-location">Lokasi kios</label><input id="shop-location" name="location" required placeholder="Contoh: Blok A-2"></div>`, (values) => {
      state.customSellers.unshift([values.name.trim(), values.owner.trim(), values.location.trim(), "Aktif"]);
      if (state.page !== "admin-sellers") state.page = "admin-sellers";
      render();
      toast("Penjual baru berhasil ditambahkan");
      return true;
    });
  const addMenuModal = () => openModal("Tambah menu", "Masukkan informasi menu yang akan dijual.", `
    <div class="form-field"><label for="menu-name">Nama menu</label><input id="menu-name" name="name" required placeholder="Contoh: Nasi Uduk"></div>
    <div class="form-field"><label for="menu-category">Kategori</label><select id="menu-category" name="category"><option>Makanan berat</option><option>Camilan</option><option>Minuman</option></select></div>
    <div class="form-field"><label for="menu-price">Harga (Rp)</label><input id="menu-price" name="price" type="number" min="1" required placeholder="15000"></div>`, (values) => {
      const price = Number(values.price);
      if (!Number.isFinite(price) || price < 1) return toast("Masukkan harga yang valid"), false;
      const icon = values.category === "Minuman" ? "🥤" : values.category === "Camilan" ? "🥐" : "🍱";
      state.menu.push({ id: Date.now(), name: values.name.trim(), category: values.category, price, icon, available: true });
      render();
      toast("Menu baru berhasil ditambahkan");
      return true;
    }, "seller-theme");

  document.addEventListener("click", (event) => {
    const target = event.target.closest("button");
    if (!target) return;
    if (target.dataset.page) return navigate(target.dataset.page);
    if (target.dataset.category) {
      state.category = target.dataset.category;
      return render();
    }
    if (target.dataset.add) return addToCart(target.dataset.add);
    if (target.dataset.qty) return addToCart(target.dataset.qty, Number(target.dataset.change));
    if (target.dataset.favorite) {
      target.classList.toggle("liked");
      target.textContent = target.classList.contains("liked") ? "♥" : "♡";
      return;
    }
    if (target.dataset.orderFilter) {
      selectedOrderStatus = target.dataset.orderFilter;
      return render();
    }
    if (target.dataset.sellerFilter) {
      state.sellerFilter = target.dataset.sellerFilter;
      return render();
    }
    if (target.dataset.sellerOrder) {
      const order = state.sellerOrders.find((item) => serverMode
        ? String(item.serverId) === target.dataset.sellerOrder
        : item.id === target.dataset.sellerOrder);
      if (order) {
        if (serverMode) {
          target.disabled = true;
          void apiRequest(`/api/orders/${order.serverId}/status`, {
            method: "PATCH",
            body: JSON.stringify({ status: target.dataset.next }),
          }).then(async () => {
            try {
              await refreshServerData();
              toast(`Status ${order.id} diperbarui`);
            } catch (error) {
              toast(`Status tersimpan, tetapi daftar pesanan gagal diperbarui: ${error.message}`);
            }
          }).catch((error) => {
            target.disabled = false;
            toast(`Status pesanan gagal diperbarui: ${error.message}`);
          });
          return;
        }
        order.status = target.dataset.next;
        const customerOrder = state.orders.find((item) => item.id === order.id);
        if (customerOrder) customerOrder.status = order.status;
        persistOrders();
        if (order.status === "Ditolak") toast(`${order.id} ditolak`);
        else toast(`Status ${order.id} diperbarui`);
        return render();
      }
    }
    if (target.dataset.menuToggle) {
      const menu = state.menu.find((item) => item.id === Number(target.dataset.menuToggle));
      if (menu) menu.available = !menu.available;
      return render();
    }
    if (target.dataset.action === "checkout") return checkout();
    if (target.dataset.action === "toggle-seller") {
      state.sellerOpen = !state.sellerOpen;
      render();
      return toast(state.sellerOpen ? "Kios sekarang buka" : "Kios sekarang tutup");
    }
    if (target.dataset.action === "add-seller") return addSellerModal();
    if (target.dataset.action === "add-menu") return addMenuModal();
    if (target.dataset.action === "add-slot") return toast("Form jadwal pickup akan tersedia setelah backend dihubungkan");
    if (target.dataset.action === "read-notifications") {
      if (serverMode) {
        target.disabled = true;
        void apiRequest("/api/notifications/read", { method: "PATCH" }).then(async () => {
          try {
            await refreshServerData();
            toast("Semua notifikasi ditandai dibaca");
          } catch (error) {
            toast(`Notifikasi dibaca, tetapi daftar gagal diperbarui: ${error.message}`);
          }
        }).catch((error) => {
          target.disabled = false;
          toast(`Notifikasi gagal diperbarui: ${error.message}`);
        });
        return;
      }
      state.notifications = [];
      render();
      return toast("Semua notifikasi ditandai dibaca");
    }
    if (target.dataset.action === "close-modal") return modalRoot.innerHTML = "";
  });
  document.addEventListener("input", (event) => {
    if (!event.target.matches("[data-search]")) return;
    const cursor = event.target.selectionStart;
    state.search = event.target.value;
    state.page = "browse";
    const nextValue = state.search;
    render();
    const searchInput = appContent.querySelector("[data-search]");
    if (searchInput) {
      searchInput.focus();
      searchInput.setSelectionRange(cursor, cursor);
    }
  });
  document.addEventListener("change", (event) => {
    if (!event.target.matches("[data-service-mode]")) return;
    const pickupField = modalRoot.querySelector("[data-pickup-field]");
    if (pickupField) pickupField.hidden = event.target.value === "Makan di tempat";
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && modalRoot.innerHTML) modalRoot.innerHTML = "";
  });
  window.addEventListener("storage", (event) => {
    if (serverMode || event.key !== "kantinskuy-orders" || !event.newValue) return;
    const updatedOrders = JSON.parse(event.newValue);
    if (!Array.isArray(updatedOrders.orders) || !Array.isArray(updatedOrders.sellerOrders)) return;
    state.orders = updatedOrders.orders;
    state.sellerOrders = updatedOrders.sellerOrders;
    render();
  });
  render();
  if (serverMode) {
    void initializeServerData();
    window.setInterval(() => { void pollServerData(); }, 10000);
  }
})();
