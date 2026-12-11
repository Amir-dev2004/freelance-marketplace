/* مدیریت کاربران (فقط Admin): جست‌وجو، فیلتر وضعیت، مسدود کردن و رفع مسدودیت */

(async function () {
    const { api, esc, fmt, icon, badge, stateBox, skeletonRows, renderPagination, showMessage, hideMessage,
        confirmDialog, toast, debounce } = App;

    const me = await App.initPage({ active: "admin-users", adminOnly: true });

    const listEl = document.getElementById("list");
    const countText = document.getElementById("countText");
    const paginationEl = document.getElementById("pagination");
    const messageEl = document.getElementById("pageMessage");
    const searchInput = document.getElementById("searchInput");
    const statusSelect = document.getElementById("statusSelect");
    let page = 1;
    let requestId = 0;

    const STATUS = { Active: ["فعال", "success"], Blocked: ["مسدود", "danger"], Inactive: ["غیرفعال", "neutral"] };

    function row(u) {
        const role = u.is_admin ? '<span class="badge info">مدیر</span>' : "کاربر";
        let action = '<span class="meta-line">—</span>';
        if (!u.is_admin && u.id !== me.id) {
            action = u.account_status === "Blocked"
                ? `<button type="button" class="btn btn-secondary btn-sm" data-unblock="${u.id}">${icon("check", 15)}<span>رفع مسدودیت</span></button>`
                : `<button type="button" class="btn btn-danger btn-sm" data-block="${u.id}" data-name="${esc(u.name)}">${icon("ban", 15)}<span>مسدود کردن</span></button>`;
        }
        return `
            <tr>
                <td data-label="نام"><strong>${esc(u.name)}</strong></td>
                <td data-label="ایمیل" class="ltr-cell">${esc(u.email)}</td>
                <td data-label="نقش">${role}</td>
                <td data-label="وضعیت">${badge(STATUS, u.account_status)}</td>
                <td data-label="پروژه‌ها">${fmt.number(u.project_count)}</td>
                <td data-label="پیشنهادها">${fmt.number(u.proposal_count)}</td>
                <td data-label="ثبت‌نام">${fmt.date(u.created_at)}</td>
                <td data-label="عملیات">${action}</td>
            </tr>`;
    }

    async function load() {
        const current = ++requestId;
        hideMessage(messageEl);
        const hasRows = listEl.querySelector("tbody") !== null;
        listEl.classList.toggle("is-loading", hasRows);
        if (!hasRows) listEl.innerHTML = skeletonRows(3);

        const params = new URLSearchParams({ page, page_size: 10 });
        if (searchInput.value.trim()) params.set("search", searchInput.value.trim());
        if (statusSelect.value) params.set("status", statusSelect.value);

        try {
            const data = await api.get(`/admin/users?${params}`);
            if (current !== requestId) return;
            listEl.classList.remove("is-loading");
            countText.textContent = `${fmt.number(data.total)} کاربر`;

            if (!data.items.length) {
                listEl.innerHTML = stateBox("کاربری پیدا نشد", "عبارت جست‌وجو یا فیلتر وضعیت را تغییر بده.", "", "user");
                paginationEl.innerHTML = "";
                return;
            }

            listEl.innerHTML = `
                <div class="table-wrap"><table class="data-table">
                    <thead><tr><th>نام</th><th>ایمیل</th><th>نقش</th><th>وضعیت</th><th>پروژه‌ها</th><th>پیشنهادها</th><th>ثبت‌نام</th><th>عملیات</th></tr></thead>
                    <tbody>${data.items.map(row).join("")}</tbody>
                </table></div>`;
            renderPagination(paginationEl, data, (next) => { page = next; load(); });
        } catch (error) {
            if (current !== requestId) return;
            listEl.classList.remove("is-loading");
            listEl.innerHTML = "";
            showMessage(messageEl, error.message);
        }
    }

    searchInput.addEventListener("input", debounce(() => { page = 1; load(); }, 300));
    statusSelect.addEventListener("change", () => { page = 1; load(); });

    listEl.addEventListener("click", async (event) => {
        const block = event.target.closest("[data-block]");
        const unblock = event.target.closest("[data-unblock]");
        const button = block || unblock;
        if (!button) return;

        if (block) {
            const ok = await confirmDialog(`«${block.dataset.name}» دیگر نمی‌تواند وارد شود و نشست‌های فعالش هم بسته می‌شود. پروژه‌های بازش در فهرست عمومی نمایش داده نمی‌شوند.`,
                { title: "مسدود کردن کاربر", confirmText: "مسدود کن", danger: true });
            if (!ok) return;
        }

        button.disabled = true;
        try {
            const data = await api.patch(`/admin/users/${block ? block.dataset.block : unblock.dataset.unblock}/${block ? "block" : "unblock"}`);
            toast(data.message);
            load();
        } catch (error) {
            button.disabled = false;
            showMessage(messageEl, error.message);
        }
    });

    load();
})();
