/* اعلان‌ها: فهرست، خوانده‌شدن و رفتن به صفحهٔ مربوط */

(async function () {
    const { api, esc, fmt, icon, stateBox, skeletonRows, renderPagination, showMessage, hideMessage, toast, refreshBell } = App;

    await App.initPage({ active: "notifications", regularOnly: true });

    const listEl = document.getElementById("list");
    const countText = document.getElementById("countText");
    const paginationEl = document.getElementById("pagination");
    const messageEl = document.getElementById("pageMessage");
    let page = 1;

    const ICONS = {
        proposal: "inbox", proposal_accepted: "check", proposal_rejected: "x", message: "chat",
        delivery: "upload", revision: "edit", completed: "award", review: "star", project_cancelled: "ban",
    };

    function item(n) {
        const inner = `
            <span class="notif-icon">${icon(ICONS[n.type] || "bell", 18)}</span>
            <span class="notif-body"><span class="notif-text">${esc(n.message)}</span><small>${fmt.datetime(n.created_at)}</small></span>
            ${n.is_read ? "" : '<span class="notif-dot" aria-label="خوانده‌نشده"></span>'}`;
        return n.link
            ? `<a class="notif ${n.is_read ? "" : "unread"}" href="${esc(n.link)}" data-id="${n.id}" data-unread="${n.is_read ? 0 : 1}">${inner}</a>`
            : `<div class="notif ${n.is_read ? "" : "unread"}">${inner}</div>`;
    }

    async function load() {
        listEl.innerHTML = skeletonRows(3);
        paginationEl.innerHTML = "";
        hideMessage(messageEl);
        try {
            const data = await api.get(`/notifications?page=${page}&page_size=15`);
            countText.textContent = `${fmt.number(data.total)} اعلان`;
            if (!data.items.length) {
                listEl.innerHTML = stateBox("هنوز اعلانی نداری", "وقتی پیشنهاد، پیام یا تحویل جدیدی برسد، اینجا نشان داده می‌شود.", "", "bell");
                return;
            }
            listEl.innerHTML = data.items.map(item).join("");
            renderPagination(paginationEl, data, (next) => { page = next; load(); });
        } catch (error) {
            listEl.innerHTML = "";
            showMessage(messageEl, error.message);
        }
    }

    // کلیک روی اعلان: خوانده می‌شود، سپس به لینکش می‌رود
    listEl.addEventListener("click", (event) => {
        const link = event.target.closest("a.notif[data-id]");
        if (!link || link.dataset.unread !== "1") return;
        event.preventDefault();
        const go = () => { location.href = link.getAttribute("href"); };
        api.patch(`/notifications/${link.dataset.id}/read`).then(go, go);
    });

    document.getElementById("readAll").addEventListener("click", async (event) => {
        event.currentTarget.disabled = true;
        try {
            await api.post("/notifications/read-all");
            toast("همهٔ اعلان‌ها خوانده شد.");
            await load();
            refreshBell();
        } catch (error) {
            showMessage(messageEl, error.message);
        } finally {
            event.currentTarget.disabled = false;
        }
    });

    load();
})();
