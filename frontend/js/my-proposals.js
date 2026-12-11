/* پیشنهادهای من (فریلنسر) */

(async function () {
    const { api, esc, fmt, priceHTML, amountLabel, badge, PROPOSAL_STATUS, PROJECT_STATUS, stateBox, skeletonRows, icon, renderPagination, showMessage, hideMessage, confirmDialog, toast } = App;

    await App.initPage({ active: "my-proposals", regularOnly: true });

    const listEl = document.getElementById("list");
    const countText = document.getElementById("countText");
    const paginationEl = document.getElementById("pagination");
    const messageEl = document.getElementById("pageMessage");
    let page = 1;

    // پیشنهادِ پذیرفته‌شده وارد مرحلهٔ اجرای پروژه می‌شود؛ پس به‌جای «پذیرفته‌شده»
    // وضعیت واقعی پروژه (در حال انجام، تحویل‌شده، نیازمند اصلاح، تکمیل‌شده و ...) نمایش داده می‌شود.
    const statusBadge = (p) => (p.status === "Accepted" ? badge(PROJECT_STATUS, p.project.status) : badge(PROPOSAL_STATUS, p.status));
    const statusTone = (p) => (p.status === "Accepted" ? PROJECT_STATUS[p.project.status]?.[1] : PROPOSAL_STATUS[p.status]?.[1]) || "neutral";

    function card(p) {
        const hours = p.estimated_hours ? `<span>ساعات تخمینی: <strong>${fmt.number(p.estimated_hours)}</strong></span>` : "";
        const withdraw = p.status === "Pending"
            ? `<button type="button" class="btn btn-danger btn-sm" data-withdraw="${p.id}">پس گرفتن پیشنهاد</button>` : "";

        return `
            <article class="item" data-tone="${statusTone(p)}">
                <div class="item-head"><h3>${esc(p.project.title)}</h3>${statusBadge(p)}</div>
                <div class="item-meta">
                    <span>${icon("wallet", 15)}${amountLabel(p.project.pricing_type)} پیشنهادی: ${priceHTML(p.budget, p.project.pricing_type)}</span>
                    <span>${icon("clock", 15)}زمان تخمینی: <strong>${fmt.number(p.estimated_duration_days)} روز</strong></span>
                    ${hours}
                    <span>${icon("calendar", 15)}تاریخ ارسال: <strong>${fmt.date(p.created_at)}</strong></span>
                </div>
                <div class="item-actions">
                    ${p.has_workspace ? `<a class="btn btn-primary btn-sm" href="workspace.html?id=${p.project.id}">${icon("chat", 15)}<span>فضای کاری</span>${p.unread_messages ? `<span class="count-badge" aria-label="${fmt.number(p.unread_messages)} پیام خوانده‌نشده">${fmt.number(p.unread_messages)}</span>` : ""}</a>` : ""}
                    <a class="btn btn-secondary btn-sm" href="project-details.html?id=${p.project.id}">مشاهده پروژه</a>
                    ${withdraw}
                </div>
            </article>`;
    }

    async function load() {
        listEl.innerHTML = skeletonRows(3);
        paginationEl.innerHTML = "";
        hideMessage(messageEl);
        try {
            const data = await api.get(`/my-proposals?page=${page}&page_size=10`);
            countText.textContent = `${fmt.number(data.total)} پیشنهاد`;
            if (!data.items.length) {
                listEl.innerHTML = stateBox("هنوز پیشنهادی نفرستاده‌ای", "پروژه‌های باز را ببین و برای مورد مناسب پیشنهاد بفرست.", '<a class="btn btn-primary" href="home.html">مشاهدهٔ پروژه‌ها</a>');
                return;
            }
            listEl.innerHTML = data.items.map(card).join("");
            renderPagination(paginationEl, data, (p) => { page = p; load(); });
        } catch (error) {
            listEl.innerHTML = "";
            showMessage(messageEl, error.message);
        }
    }

    listEl.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-withdraw]");
        if (!button) return;
        const ok = await confirmDialog("بعد از پس گرفتن، دیگر نمی‌توانی برای همین پروژه پیشنهاد جدید بفرستی.", { title: "پس گرفتن پیشنهاد", confirmText: "پس می‌گیرم", danger: true });
        if (!ok) return;

        button.disabled = true;
        try {
            const data = await api.patch(`/proposals/${button.dataset.withdraw}/withdraw`);
            toast(data.message);
            load();
        } catch (error) {
            button.disabled = false;
            showMessage(messageEl, error.message);
        }
    });

    load();
})();
