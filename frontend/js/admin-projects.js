/* مدیریت پروژه‌ها (فقط Admin): مشاهده و حذف */

(async function () {
    const { api, esc, fmt, icon, badge, PROJECT_STATUS, stateBox, skeletonRows, renderPagination, showMessage,
        hideMessage, confirmDialog, toast, debounce, pricingLabel } = App;

    await App.initPage({ active: "admin-projects", adminOnly: true });

    const listEl = document.getElementById("list");
    const countText = document.getElementById("countText");
    const paginationEl = document.getElementById("pagination");
    const messageEl = document.getElementById("pageMessage");
    const searchInput = document.getElementById("searchInput");
    const statusSelect = document.getElementById("statusSelect");
    let page = 1;
    let requestId = 0;

    function row(p) {
        const blocked = p.client.account_status === "Blocked" ? ' <span class="badge danger">مسدود</span>' : "";
        const unit = p.pricing_type === "Hourly" ? " / ساعت" : "";
        return `
            <tr>
                <td data-label="عنوان"><a href="project-details.html?id=${p.id}"><strong>${esc(p.title)}</strong></a></td>
                <td data-label="کارفرما"><a href="user-profile.html?id=${p.client.id}">${esc(p.client.name)}</a>${blocked}</td>
                <td data-label="وضعیت">${badge(PROJECT_STATUS, p.status)}</td>
                <td data-label="قیمت">${fmt.number(p.budget)} تومان${unit}<br><span class="meta-line">${pricingLabel(p.pricing_type)}</span></td>
                <td data-label="پیشنهادها">${fmt.number(p.proposal_count)}</td>
                <td data-label="ثبت">${fmt.date(p.created_at)}</td>
                <td data-label="عملیات"><button type="button" class="btn btn-danger btn-sm" data-delete="${p.id}" data-status="${p.status}" data-proposals="${p.proposal_count}" data-title="${esc(p.title)}">${icon("trash", 15)}<span>حذف</span></button></td>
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
            const data = await api.get(`/admin/projects?${params}`);
            if (current !== requestId) return;
            listEl.classList.remove("is-loading");
            countText.textContent = `${fmt.number(data.total)} پروژه`;

            if (!data.items.length && page > 1) { page -= 1; return load(); }
            if (!data.items.length) {
                listEl.innerHTML = stateBox("پروژه‌ای پیدا نشد", "عبارت جست‌وجو یا فیلتر وضعیت را تغییر بده.", "", "briefcase");
                paginationEl.innerHTML = "";
                return;
            }

            listEl.innerHTML = `
                <div class="table-wrap"><table class="data-table">
                    <thead><tr><th>عنوان</th><th>کارفرما</th><th>وضعیت</th><th>قیمت</th><th>پیشنهادها</th><th>ثبت</th><th>عملیات</th></tr></thead>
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
        const button = event.target.closest("[data-delete]");
        if (!button) return;

        const warnings = [];
        if (button.dataset.status === "In Progress") warnings.push("این پروژه در حال انجام است و کارفرما پیشنهادی را پذیرفته است.");
        if (Number(button.dataset.proposals) > 0) warnings.push(`${fmt.number(button.dataset.proposals)} پیشنهاد هم حذف می‌شود.`);

        const ok = await confirmDialog(`پروژهٔ «${button.dataset.title}» برای همیشه حذف می‌شود. ${warnings.join(" ")} این کار قابل بازگشت نیست.`,
            { title: "حذف پروژه توسط مدیر", confirmText: "حذف پروژه", danger: true });
        if (!ok) return;

        button.disabled = true;
        try {
            toast((await api.del(`/admin/projects/${button.dataset.delete}`)).message);
            load();
        } catch (error) {
            button.disabled = false;
            showMessage(messageEl, error.message);
        }
    });

    load();
})();
