/* پروژه‌های من (داشبورد کارفرما) */

(async function () {
    const { api, esc, fmt, priceHTML, pricingLabel, badge, PROJECT_STATUS, stateBox, skeletonRows, icon, renderPagination, showMessage, hideMessage, confirmDialog, toast } = App;

    await App.initPage({ active: "my-projects", regularOnly: true });

    const listEl = document.getElementById("list");
    const countText = document.getElementById("countText");
    const paginationEl = document.getElementById("pagination");
    const messageEl = document.getElementById("pageMessage");
    let page = 1;

    function card(p) {
        const actions = [`<a class="btn btn-secondary btn-sm" href="project-details.html?id=${p.id}">مشاهده جزئیات</a>`];
        actions.push(`<a class="btn btn-secondary btn-sm" href="project-proposals.html?id=${p.id}">پیشنهادهای دریافتی (${fmt.number(p.proposal_count)})</a>`);
        if (p.has_workspace) {
            const unread = p.unread_messages ? `<span class="count-badge" aria-label="${fmt.number(p.unread_messages)} پیام خوانده‌نشده">${fmt.number(p.unread_messages)}</span>` : "";
            actions.unshift(`<a class="btn btn-primary btn-sm" href="workspace.html?id=${p.id}">${icon("chat", 15)}<span>فضای کاری</span>${unread}</a>`);
        }
        if (p.can_edit) actions.push(`<a class="btn btn-secondary btn-sm" href="project-form.html?id=${p.id}">ویرایش</a>`);
        if (p.status === "Draft") actions.push(`<button type="button" class="btn btn-primary btn-sm" data-publish="${p.id}">انتشار</button>`);
        if (p.status === "Draft" || p.status === "Open") actions.push(`<button type="button" class="btn btn-danger btn-sm" data-delete="${p.id}" data-proposals="${p.proposal_count}">${icon("trash", 15)}<span>حذف</span></button>`);
        const note = !p.can_edit && p.status === "Open" ? '<p class="field-hint" style="margin-top:10px">ویرایش پروژه بعد از دریافت پیشنهاد ممکن نیست؛ در صورت نیاز می‌توانی آن را حذف کنی.</p>' : "";

        return `
            <article class="item" data-tone="${(PROJECT_STATUS[p.status] || [0, "neutral"])[1]}">
                <div class="item-head"><h3>${esc(p.title)}</h3>${badge(PROJECT_STATUS, p.status)}</div>
                <div class="item-meta">
                    <span>${icon("wallet", 15)}${pricingLabel(p.pricing_type)}: ${priceHTML(p.budget, p.pricing_type)}</span>
                    <span>${icon("inbox", 15)}پیشنهاد دریافتی: <strong>${fmt.number(p.proposal_count)}</strong></span>
                    <span>${icon("calendar", 15)}تاریخ ثبت: <strong>${fmt.date(p.created_at)}</strong></span>
                    <span>${icon("clock", 15)}مهلت: <strong>${fmt.date(p.deadline)}</strong></span>
                </div>
                <div class="item-actions">${actions.join("")}</div>${note}
            </article>`;
    }

    async function load() {
        listEl.innerHTML = skeletonRows(3);
        paginationEl.innerHTML = "";
        hideMessage(messageEl);
        try {
            const data = await api.get(`/my-projects?page=${page}&page_size=10`);
            countText.textContent = `${fmt.number(data.total)} پروژه`;
            if (!data.items.length) {
                listEl.innerHTML = stateBox("هنوز پروژه‌ای ثبت نکرده‌ای", "اولین پروژه‌ات را ثبت کن تا فریلنسرها برایش پیشنهاد بفرستند.", '<a class="btn btn-primary" href="project-form.html">ثبت پروژه</a>');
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
        const del = event.target.closest("[data-delete]");
        if (del) {
            del.disabled = true;
            try {
                if (await App.deleteProject(del.dataset.delete, Number(del.dataset.proposals))) { toast("پروژه حذف شد."); return load(); }
            } catch (error) {
                showMessage(messageEl, error.message);
            }
            del.disabled = false;
            return;
        }

        const button = event.target.closest("[data-publish]");
        if (!button) return;
        if (!(await confirmDialog("پروژه منتشر می‌شود و فریلنسرها می‌توانند برایش پیشنهاد بفرستند.", { title: "انتشار پروژه", confirmText: "انتشار" }))) return;

        button.disabled = true;
        try {
            const data = await api.patch(`/projects/${button.dataset.publish}/publish`);
            toast(data.message);
            load();
        } catch (error) {
            button.disabled = false;
            showMessage(messageEl, error.message);
        }
    });

    load();
})();
