/* ==========================================================================
   توابع مشترک همهٔ صفحه‌ها: ارتباط با API، هدر و منو، قالب‌بندی، پیام‌ها
   ========================================================================== */

(function () {
    // API روی همان هاستی اجرا می‌شود که فرانت‌اند از آن باز شده (برای کار کردن کوکی نشست)
    const API_BASE = `http://${location.hostname || "127.0.0.1"}:8000`;

    // ---------- شناسهٔ تب (نشست مستقل برای هر تب) ----------
    // کوکی‌ها بین همهٔ تب‌های یک مرورگر مشترک‌اند؛ برای اینکه ورود کاربر دوم در تب دوم نشست تب اول را
    // عوض نکند، هر تب یک شناسهٔ تصادفی در sessionStorage (مخصوص همان تب) دارد و Backend کوکی اختصاصی
    // همان شناسه را می‌خواند. این شناسه اعتبار نیست؛ اعتبار فقط کوکی HttpOnly است که جاوااسکریپت نمی‌بیند.
    const TAB_KEY = "fm_tab_id";
    let memoryTabId = null;

    function randomId() {
        const bytes = new Uint8Array(16);
        crypto.getRandomValues(bytes);
        return [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
    }

    function tabId() {
        try {
            let id = sessionStorage.getItem(TAB_KEY);
            if (!id) {
                id = randomId();
                sessionStorage.setItem(TAB_KEY, id);
            }
            return id;
        } catch {
            memoryTabId ||= randomId(); // sessionStorage در دسترس نیست (حالت خاص مرورگر)
            return memoryTabId;
        }
    }

    // ---------- امنیت و قالب‌بندی ----------

    function esc(value) {
        return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
            "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
        })[ch]);
    }

    function toLatinDigits(value) {
        return String(value)
            .replace(/[۰-۹]/g, (d) => d.charCodeAt(0) - 1776)
            .replace(/[٠-٩]/g, (d) => d.charCodeAt(0) - 1632);
    }

    const fmt = {
        number: (n) => Number(n || 0).toLocaleString("fa-IR"),
        price: (n) => `${Number(n || 0).toLocaleString("fa-IR")} تومان`,
        datetime(value) {
            if (!value) return "";
            const date = new Date(String(value));
            return Number.isNaN(date.getTime())
                ? ""
                : new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium", timeStyle: "short" }).format(date);
        },
        size(bytes) {
            const kb = Number(bytes || 0) / 1024;
            return kb < 1024 ? `${Math.max(1, Math.round(kb)).toLocaleString("fa-IR")} کیلوبایت` : `${(kb / 1024).toLocaleString("fa-IR", { maximumFractionDigits: 1 })} مگابایت`;
        },
        date(value) {
            if (!value) return "تعیین نشده";
            const text = String(value);
            const date = new Date(text.length === 10 ? `${text}T00:00:00` : text);
            return Number.isNaN(date.getTime())
                ? "تعیین نشده"
                : new Intl.DateTimeFormat("fa-IR", { dateStyle: "medium" }).format(date);
        },
    };

    // قیمت ثابت = مبلغ؛ ساعتی = نرخ هر ساعت
    function priceHTML(amount, pricingType) {
        const unit = pricingType === "Hourly" ? " / ساعت" : "";
        return `<span class="price">${fmt.number(amount)} <small>تومان${unit}</small></span>`;
    }

    const pricingLabel = (type) => (type === "Hourly" ? "ساعتی" : "قیمت ثابت");
    const amountLabel = (type) => (type === "Hourly" ? "نرخ ساعتی" : "مبلغ");

    const PROJECT_STATUS = {
        Draft: ["پیش‌نویس", "neutral"],
        Open: ["باز", "info"],
        "In Progress": ["در حال انجام", "warning"],
        Submitted: ["تحویل‌شده، در انتظار بررسی", "info"],
        "Revision Requested": ["نیازمند اصلاح", "danger"],
        Completed: ["تکمیل‌شده", "success"],
        Cancelled: ["لغوشده", "neutral"],
    };

    const DELIVERY_STATUS = {
        Submitted: ["در انتظار بررسی", "warning"],
        Approved: ["تأییدشده", "success"],
        "Revision Requested": ["نیازمند اصلاح", "danger"],
    };

    const PROPOSAL_STATUS = {
        Pending: ["در انتظار بررسی", "warning"],
        Accepted: ["پذیرفته‌شده", "success"],
        Rejected: ["ردشده", "danger"],
        Withdrawn: ["پس‌گرفته‌شده", "neutral"],
    };

    function badge(map, key) {
        const [label, tone] = map[key] || [key, "neutral"];
        return `<span class="badge ${tone}">${esc(label)}</span>`;
    }

    // آواتار: عکس پروفایل (در صورت وجود) یا حرف اول نام
    function avatarHTML(name, url, extraClass = "") {
        if (url) return `<span class="avatar ${extraClass}"><img src="${esc(fileUrl(url))}" alt=""></span>`;
        return `<span class="avatar ${extraClass}" aria-hidden="true">${esc((name || "؟").trim().charAt(0))}</span>`;
    }

    // میانگین امتیاز: «★ ۴٫۵ (۳ نظر)» یا «بدون امتیاز»
    function ratingHTML(rating) {
        if (!rating || !rating.count) return '<span class="rating none">بدون امتیاز</span>';
        return `<span class="rating" title="میانگین امتیاز ${fmt.number(rating.average)} از ۵">${icon("star", 14)}<strong>${fmt.number(rating.average)}</strong><small>(${fmt.number(rating.count)} نظر)</small></span>`;
    }

    const tagsHTML = (items, field, extraClass = "") =>
        (items || []).map((item) => `<span class="tag ${extraClass}">${esc(item[field])}</span>`).join("");

    // ---------- ارتباط با API ----------

    async function request(method, path, body, { redirectOn401 = true } = {}) {
        let response;
        try {
            response = await fetch(`${API_BASE}${path}`, {
                method,
                credentials: "include",
                headers: { "X-Tab-Id": tabId(), ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
                body: body === undefined ? undefined : JSON.stringify(body),
            });
        } catch {
            throw new Error("ارتباط با سرور برقرار نشد. مطمئن شو Backend اجرا شده است.");
        }

        const data = await response.json().catch(() => ({}));

        if (response.status === 401 && redirectOn401) {
            location.href = "index.html";
            return new Promise(() => {}); // تا انتقال کامل شود چیزی اجرا نشود
        }

        if (!response.ok) {
            const error = new Error(
                typeof data.detail === "string" ? data.detail : "خطایی رخ داد. دوباره تلاش کن."
            );
            error.status = response.status;
            throw error;
        }

        return data;
    }

    const api = {
        get: (path, options) => request("GET", path, undefined, options),
        post: (path, body, options) => request("POST", path, body ?? {}, options),
        put: (path, body) => request("PUT", path, body),
        patch: (path) => request("PATCH", path),
        del: (path) => request("DELETE", path),

        // آپلود فایل: بدنهٔ درخواست خودِ فایل است؛ نوع واقعی فایل در سرور بررسی می‌شود
        async upload(path, file) {
            let response;
            try {
                response = await fetch(`${API_BASE}${path}`, {
                    method: "POST",
                    credentials: "include",
                    headers: {
                        "Content-Type": "application/octet-stream",
                        "X-Tab-Id": tabId(),
                        "X-File-Name": encodeURIComponent(file.name),
                    },
                    body: file,
                });
            } catch {
                throw new Error("ارتباط با سرور برقرار نشد.");
            }
            const data = await response.json().catch(() => ({}));
            if (response.status === 401) { location.href = "index.html"; return new Promise(() => {}); }
            if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "آپلود فایل ناموفق بود.");
            return data;
        },
    };

    // آدرس فایل‌های سرور (تصویر نمونه‌کار، گواهینامه)
    // عکس و لینک فایل نمی‌توانند هدر بفرستند؛ شناسهٔ تب (که اعتبار نیست) در پارامتر tab می‌آید
    function fileUrl(path, download = false) {
        const url = new URL(`${API_BASE}${path}`);
        if (download) url.searchParams.set("download", "true");
        url.searchParams.set("tab", tabId());
        return url.toString();
    }

    // ---------- پیام‌ها ----------

    function toast(message, type = "success") {
        let region = document.getElementById("toastRegion");
        if (!region) {
            region = document.createElement("div");
            region.id = "toastRegion";
            region.setAttribute("aria-live", "polite");
            document.body.appendChild(region);
        }
        const item = document.createElement("div");
        item.className = `toast ${type}`;
        item.textContent = message;
        region.appendChild(item);
        setTimeout(() => item.remove(), 4500);
    }

    // پیامی که بعد از انتقال به صفحهٔ بعد نمایش داده می‌شود
    function flash(message, type = "success") {
        sessionStorage.setItem("flash", JSON.stringify({ message, type }));
    }

    function showFlash() {
        const raw = sessionStorage.getItem("flash");
        if (!raw) return;
        sessionStorage.removeItem("flash");
        try {
            const { message, type } = JSON.parse(raw);
            toast(message, type);
        } catch { /* نادیده گرفته می‌شود */ }
    }

    function showMessage(element, message, type = "error") {
        element.textContent = message;
        element.className = `message ${type}`;
        element.hidden = false;
        element.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }

    function hideMessage(element) {
        element.hidden = true;
        element.textContent = "";
    }

    function confirmDialog(message, { title = "تأیید", confirmText = "تأیید", danger = false } = {}) {
        return new Promise((resolve) => {
            const dialog = document.createElement("dialog");
            dialog.className = "confirm";
            dialog.innerHTML = `
                <h2>${esc(title)}</h2>
                <p>${esc(message)}</p>
                <div class="actions">
                    <button type="button" class="btn ${danger ? "btn-danger" : "btn-primary"}" data-ok>${esc(confirmText)}</button>
                    <button type="button" class="btn btn-secondary" data-cancel>انصراف</button>
                </div>`;
            document.body.appendChild(dialog);

            const finish = (result) => { dialog.close(); dialog.remove(); resolve(result); };
            dialog.querySelector("[data-ok]").addEventListener("click", () => finish(true));
            dialog.querySelector("[data-cancel]").addEventListener("click", () => finish(false));
            dialog.addEventListener("cancel", (event) => { event.preventDefault(); finish(false); });
            dialog.showModal();
        });
    }

    // ---------- فرم‌ها ----------

    // دکمه را در زمان پردازش غیرفعال می‌کند و متن «در حال ...» نشان می‌دهد
    function busy(button, isBusy, busyText = "در حال انجام...") {
        if (!button) return;
        if (isBusy) {
            button.dataset.label = button.textContent;
            button.textContent = busyText;
        } else if (button.dataset.label) {
            button.textContent = button.dataset.label;
        }
        button.disabled = isBusy;
    }

    // جلوگیری از ارسال تکراریِ فرم هنگام پردازش
    function onSubmit(form, handler) {
        let running = false;
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            if (running) return;
            running = true;
            try {
                await handler(event);
            } finally {
                running = false;
            }
        });
    }

    function setFieldError(input, message) {
        const field = input.closest(".field");
        let error = field.querySelector(".field-error");
        if (!error) {
            error = document.createElement("div");
            error.className = "field-error";
            error.id = `${input.id || input.name}-error`;
            field.appendChild(error);
        }
        error.textContent = message;
        input.setAttribute("aria-invalid", "true");
        input.setAttribute("aria-describedby", error.id);
    }

    function clearFieldErrors(form) {
        form.querySelectorAll(".field-error").forEach((el) => el.remove());
        form.querySelectorAll('[aria-invalid="true"]').forEach((el) => {
            el.removeAttribute("aria-invalid");
            el.removeAttribute("aria-describedby");
        });
    }

    // ورودی مبلغ: ارقام فارسی را به انگلیسی تبدیل می‌کند و ارقام را سه‌تا‌سه‌تا جدا می‌کند
    function bindMoney(input) {
        input.addEventListener("input", () => {
            const digits = toLatinDigits(input.value).replace(/\D/g, "");
            input.value = digits ? Number(digits).toLocaleString("en-US") : "";
        });
    }

    function readNumber(input) {
        const digits = toLatinDigits(input.value).replace(/\D/g, "");
        return digits ? Number(digits) : NaN;
    }

    // ---------- آیکون‌ها (SVG داخلی، بدون وابستگی) ----------

    const ICONS = {
        search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
        calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
        wallet: '<path d="M3 7a2 2 0 0 1 2-2h13v4"/><path d="M3 7v11a2 2 0 0 0 2 2h14a1 1 0 0 0 1-1v-9a1 1 0 0 0-1-1H5a2 2 0 0 1-2-2z"/><circle cx="16" cy="14" r="1"/>',
        user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>',
        clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
        inbox: '<path d="M3 13h5l1 3h6l1-3h5"/><path d="M5 5h14l2 8v6H3v-6z"/>',
        plus: '<path d="M12 5v14M5 12h14"/>',
        edit: '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z"/>',
        logout: '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 8l-4 4 4 4M6 12h10"/>',
        check: '<path d="m5 12 5 5 9-10"/>',
        file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
        pin: '<path d="M12 21s7-6.2 7-11a7 7 0 0 0-14 0c0 4.8 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/>',
        shield: '<path d="M12 3 5 6v6c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6z"/><path d="m9 12 2 2 4-4"/>',
        briefcase: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18"/>',
        send: '<path d="m21 3-9.5 18-2.2-7.8L3 11z"/><path d="m21 3-11.7 10.2"/>',
        heart: '<path d="M12 20s-7-4.4-9-9.2C1.6 7.3 3.6 4 7 4c2 0 3.3 1 5 3 1.7-2 3-3 5-3 3.4 0 5.4 3.3 4 6.8C19 15.6 12 20 12 20z"/>',
        filter: '<path d="M4 6h16M7 12h10M10 18h4"/>',
        trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
        upload: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
        link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
        download: '<path d="M12 4v12M7 11l5 5 5-5M4 20h16"/>',
        x: '<path d="M6 6l12 12M18 6 6 18"/>',
        image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/>',
        award: '<circle cx="12" cy="9" r="6"/><path d="m8.5 14 -1.5 7 5-3 5 3-1.5-7"/>',
        lock: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
        bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
        chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
        star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
        ban: '<circle cx="12" cy="12" r="9"/><path d="m5.6 5.6 12.8 12.8"/>',
        globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    };

    function icon(name, size = 16) {
        return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
    }

    // نوار اسکلتی برای زمان بارگذاری
    function skeletonRows(count = 3) {
        return Array.from({ length: count }, () =>
            '<div class="skeleton-card" aria-hidden="true"><span class="sk sk-title"></span><span class="sk sk-line"></span><span class="sk sk-line short"></span></div>'
        ).join("") + '<span class="sr-only" role="status">در حال بارگذاری...</span>';
    }

    // ---------- اجزای صفحه ----------

    function stateBox(title, text, actionHTML = "", iconName = "inbox") {
        return `<div class="state-box"><span class="state-icon">${icon(iconName, 26)}</span><h3>${esc(title)}</h3><p>${esc(text)}</p>${actionHTML}</div>`;
    }

    const loadingHTML = (text = "در حال بارگذاری...") =>
        `<div class="loading" role="status"><span class="spinner"></span>${esc(text)}</div>`;

    function renderPagination(container, { page, total_pages: totalPages }, onChange) {
        container.innerHTML = "";
        if (totalPages <= 1) return;

        const add = (label, target, { disabled = false, current = false, aria } = {}) => {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = label;
            button.disabled = disabled;
            if (aria) button.setAttribute("aria-label", aria);
            if (current) button.setAttribute("aria-current", "page");
            button.addEventListener("click", () => onChange(target));
            container.appendChild(button);
        };

        add("قبلی", page - 1, { disabled: page === 1, aria: "صفحهٔ قبل" });
        for (let p = Math.max(1, page - 2); p <= Math.min(totalPages, page + 2); p++) {
            add(fmt.number(p), p, { current: p === page });
        }
        add("بعدی", page + 1, { disabled: page === totalPages, aria: "صفحهٔ بعد" });
    }

    function debounce(fn, delay = 300) {
        let timer;
        return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), delay); };
    }

    const queryParam = (name) => new URLSearchParams(location.search).get(name);

    function backTo(fallback) {
        const sameSite = document.referrer && new URL(document.referrer).origin === location.origin;
        if (sameSite && history.length > 1) history.back();
        else location.href = fallback;
    }

    // حذف پروژه توسط مالک (مشترک بین فهرست، پروژه‌های من و جزئیات)
    async function deleteProject(projectId, proposalCount = 0) {
        const extra = proposalCount > 0
            ? ` پیشنهادهای دریافتی (${fmt.number(proposalCount)} مورد) هم حذف می‌شوند.` : "";
        const ok = await confirmDialog(`پروژه برای همیشه حذف می‌شود.${extra} این کار قابل بازگشت نیست.`,
            { title: "حذف پروژه", confirmText: "حذف پروژه", danger: true });
        if (!ok) return false;

        const data = await api.del(`/projects/${projectId}`);
        return data.message || true;
    }

    // ---------- هدر و منو ----------

    const NAV_ITEMS = [
        { key: "projects", href: "home.html", label: "پروژه‌ها" },
        { key: "my-projects", href: "my-projects.html", label: "پروژه‌های من", regularOnly: true },
        { key: "my-proposals", href: "my-proposals.html", label: "پیشنهادهای من", regularOnly: true },
        { key: "admin-users", href: "admin-users.html", label: "مدیریت کاربران", adminOnly: true },
        { key: "admin-projects", href: "admin-projects.html", label: "مدیریت پروژه‌ها", adminOnly: true },
        { key: "admin-catalog", href: "admin-catalog.html", label: "دسته‌بندی و مهارت", adminOnly: true },
        { key: "profile", href: "profile.html", label: "پروفایل" },
    ];

    // تعداد اعلان‌های خوانده‌نشده؛ هر ۳۰ ثانیه (فقط وقتی تب دیده می‌شود) تازه می‌شود
    async function refreshBell() {
        const badge = document.getElementById("bellBadge");
        if (!badge) return;
        try {
            const { unread } = await api.get("/notifications/unread-count", { redirectOn401: false });
            badge.hidden = unread === 0;
            badge.textContent = unread > 99 ? "۹۹+" : fmt.number(unread);
            document.getElementById("bellLink").setAttribute("aria-label", unread ? `اعلان‌ها (${fmt.number(unread)} خوانده‌نشده)` : "اعلان‌ها");
        } catch { /* اعلان‌ها نباید صفحه را خراب کنند */ }
    }

    function startBell() {
        refreshBell();
        setInterval(() => { if (!document.hidden) refreshBell(); }, 30000);
        document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshBell(); });
    }

    function renderHeader(user, activeKey) {
        const items = NAV_ITEMS.filter((item) => !(item.regularOnly && user.is_admin) && !(item.adminOnly && !user.is_admin));
        const roleText = user.is_admin ? "مدیر سیستم" : "کارفرما و فریلنسر";

        const header = document.getElementById("siteHeader");
        header.className = "site-header";
        header.innerHTML = `
            <div class="header-inner">
                <a href="home.html" class="brand">
                    <span class="brand-mark" aria-hidden="true">F</span>
                    <span>Freelancer</span>
                </a>

                <button type="button" class="nav-toggle" id="navToggle" aria-expanded="false" aria-controls="mainNav" aria-label="باز و بسته کردن منو">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>
                </button>

                <nav class="main-nav" id="mainNav" aria-label="منوی اصلی">
                    ${items.map((item) =>
                        `<a href="${item.href}"${item.key === activeKey ? ' aria-current="page"' : ""}>${item.label}</a>`
                    ).join("")}
                </nav>

                <div class="header-actions">
                    ${user.is_admin ? "" : `<a href="saved-projects.html" class="bell heart-link" id="savedLink" aria-label="پروژه‌های ذخیره‌شده" title="پروژه‌های ذخیره‌شده"${activeKey === "saved" ? ' aria-current="page"' : ""}>${icon("heart", 20)}</a>
                    <a href="notifications.html" class="bell" id="bellLink" aria-label="اعلان‌ها" title="اعلان‌ها">${icon("bell", 20)}<span class="bell-badge" id="bellBadge" hidden>۰</span></a>
                    <a href="project-form.html" class="btn btn-primary btn-sm">${icon("plus", 15)}ثبت پروژه</a>`}
                    <div class="user-chip">
                        ${avatarHTML(user.name, user.avatar_url)}
                        <div>${esc(user.name)}<small>${roleText}</small></div>
                    </div>
                    <button type="button" class="btn btn-secondary btn-sm" id="logoutButton">${icon("logout", 15)}<span>خروج</span></button>
                </div>
            </div>`;

        const onScroll = () => header.classList.toggle("scrolled", window.scrollY > 4);
        window.addEventListener("scroll", onScroll, { passive: true });
        onScroll();

        if (!user.is_admin) startBell();

        const toggle = document.getElementById("navToggle");
        const nav = document.getElementById("mainNav");
        toggle.addEventListener("click", () => {
            const open = nav.classList.toggle("open");
            toggle.setAttribute("aria-expanded", String(open));
        });

        const logoutButton = document.getElementById("logoutButton");
        logoutButton.addEventListener("click", async () => {
            logoutButton.disabled = true;
            try {
                await api.post("/logout", {}, { redirectOn401: false });
            } finally {
                location.href = "index.html";
            }
        });
    }

    // شروع هر صفحهٔ داخلی: بررسی ورود، رسم هدر، نمایش پیام انتقال
    async function initPage({ active, regularOnly = false, adminOnly = false } = {}) {
        const user = await api.get("/me");

        if (adminOnly && !user.is_admin) {
            flash("این بخش فقط برای مدیر سیستم است.", "error");
            location.href = "home.html";
            return new Promise(() => {});
        }

        if (regularOnly && user.is_admin) {
            flash("حساب مدیر به این صفحه دسترسی ندارد.", "error");
            location.href = "home.html";
            return new Promise(() => {});
        }

        renderHeader(user, active);
        showFlash();
        return user;
    }

    window.App = {
        api, fileUrl, deleteProject, esc, fmt, toLatinDigits, priceHTML, pricingLabel, amountLabel,
        PROJECT_STATUS, PROPOSAL_STATUS, DELIVERY_STATUS, badge, tagsHTML, ratingHTML, avatarHTML, refreshBell,
        toast, flash, showMessage, hideMessage, confirmDialog,
        busy, onSubmit, setFieldError, clearFieldErrors, bindMoney, readNumber,
        stateBox, loadingHTML, skeletonRows, icon, renderPagination, debounce, queryParam, backTo, initPage,
    };
})();
