/* پروژه‌های ذخیره‌شده (فقط برای کاربران عادی؛ هر کاربر فقط فهرست خودش را می‌بیند) */

(async function () {
    const { api, esc, fmt, priceHTML, pricingLabel, tagsHTML, badge, PROJECT_STATUS, stateBox, skeletonRows, icon,
        renderPagination, showMessage, hideMessage, toast } = App;

    await App.initPage({ active: "saved", regularOnly: true });

    const listEl = document.getElementById("list");
    const countText = document.getElementById("countText");
    const paginationEl = document.getElementById("pagination");
    const messageEl = document.getElementById("pageMessage");
    let page = 1;

    function card(p) {
        // پروژه‌ای که دیگر باز نیست قابل ورود نیست، ولی می‌شود از فهرست حذفش کرد
        const title = p.is_available
            ? `<a class="stretched-link" href="project-details.html?id=${p.id}">${esc(p.title)}</a>`
            : esc(p.title);
        const status = p.is_available ? "" : `<span class="meta-line">${badge(PROJECT_STATUS, p.status)} این پروژه دیگر پیشنهاد جدید نمی‌پذیرد.</span>`;

        return `
            <article class="project-row ${p.is_available ? "" : "is-unavailable"}">
                <div>
                    <h3>${title}</h3>
                    <p class="excerpt">${esc(p.description)}</p>
                    <div class="tags">${tagsHTML(p.categories, "title", "category")}${tagsHTML(p.skills, "name")}</div>
                    ${status}
                </div>
                <div class="project-side">
                    ${priceHTML(p.budget, p.pricing_type)}
                    <span class="pill">${pricingLabel(p.pricing_type)}</span>
                    <span class="meta-line">${icon("calendar", 14)}ذخیره: ${fmt.date(p.saved_at)}</span>
                    <span class="meta-line">${icon("user", 14)}${esc(p.client_name)}</span>
                </div>
                <button type="button" class="save-btn is-saved" data-unsave="${p.id}" aria-label="حذف از ذخیره‌شده‌ها" title="حذف از ذخیره‌شده‌ها">${icon("heart", 18)}</button>
            </article>`;
    }

    async function load() {
        listEl.innerHTML = skeletonRows(3);
        paginationEl.innerHTML = "";
        hideMessage(messageEl);
        try {
            const data = await api.get(`/saved-projects?page=${page}&page_size=10`);
            countText.textContent = `${fmt.number(data.total)} پروژهٔ ذخیره‌شده`;

            if (!data.items.length && page > 1) { page -= 1; return load(); }
            if (!data.items.length) {
                listEl.innerHTML = stateBox("هنوز پروژه‌ای ذخیره نکرده‌ای", "روی آیکون قلب کنار هر پروژه بزن تا اینجا نگهش داریم.", '<a class="btn btn-primary" href="home.html">مشاهدهٔ پروژه‌ها</a>', "heart");
                return;
            }
            listEl.innerHTML = data.items.map(card).join("");
            renderPagination(paginationEl, data, (next) => { page = next; load(); });
        } catch (error) {
            listEl.innerHTML = "";
            showMessage(messageEl, error.message);
        }
    }

    listEl.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-unsave]");
        if (!button) return;
        button.disabled = true;
        try {
            await api.del(`/projects/${button.dataset.unsave}/save`);
            toast("از ذخیره‌شده‌ها حذف شد.");
            load();
        } catch (error) {
            button.disabled = false;
            toast(error.message, "error");
        }
    });

    load();
})();
