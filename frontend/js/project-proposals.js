/* بررسی پیشنهادهای دریافتی یک پروژه (فقط مالک پروژه) */

(async function () {
    const { api, esc, fmt, ratingHTML, priceHTML, amountLabel, badge, PROPOSAL_STATUS, PROJECT_STATUS, stateBox, skeletonRows, icon, showMessage, hideMessage, confirmDialog, toast } = App;

    await App.initPage({ active: "my-projects", regularOnly: true });

    const projectId = App.queryParam("id");
    const listEl = document.getElementById("list");
    const messageEl = document.getElementById("pageMessage");
    const projectLink = document.getElementById("projectLink");
    const workspaceLink = document.getElementById("workspaceLink");

    if (!/^\d+$/.test(projectId || "")) {
        listEl.innerHTML = stateBox("شناسهٔ پروژه نامعتبر است", "از صفحهٔ پروژه‌های من وارد شو.");
        return;
    }

    function card(p, project) {
        const f = p.freelancer;
        const initial = esc((f.name || "؟").trim().charAt(0));
        const sub = [f.professional_title, f.location].filter(Boolean).map(esc).join(" · ") || "عنوان حرفه‌ای ثبت نشده";
        const hours = p.estimated_hours ? `<span>ساعات تخمینی: <strong>${fmt.number(p.estimated_hours)}</strong></span>` : "";
        const canDecide = p.status === "Pending" && project.status === "Open";

        return `
            <article class="item ${p.status === "Accepted" ? "item-accepted" : ""}" data-tone="${PROPOSAL_STATUS[p.status][1]}">
                <div class="item-head">
                    <div class="proposal-person">
                        ${App.avatarHTML(f.name, f.avatar_url)}
                        <div><h3><a href="user-profile.html?id=${f.id}">${esc(f.name)}</a></h3><small>${sub}</small><small>${ratingHTML(f.rating)}</small></div>
                    </div>
                    ${badge(PROPOSAL_STATUS, p.status)}
                </div>
                ${f.bio ? `<p class="meta-line">${esc(f.bio)}</p>` : ""}
                <div class="tags" aria-label="مهارت‌ها">${f.skills.map((s) => `<span class="tag">${esc(s)}</span>`).join("") || '<span class="meta-line">مهارتی ثبت نشده</span>'}</div>
                <div class="item-meta">
                    <span>${icon("wallet", 15)}${amountLabel(project.pricing_type)} پیشنهادی: ${priceHTML(p.budget, project.pricing_type)}</span>
                    <span>${icon("clock", 15)}زمان تخمینی: <strong>${fmt.number(p.estimated_duration_days)} روز</strong></span>
                    ${hours}
                    <span>${icon("calendar", 15)}تاریخ ارسال: <strong>${fmt.date(p.created_at)}</strong></span>
                </div>
                <div class="cover-letter">${esc(p.cover_letter)}</div>
                ${canDecide ? `<div class="item-actions">
                    <button type="button" class="btn btn-primary btn-sm" data-accept="${p.id}">پذیرش پیشنهاد</button>
                    <button type="button" class="btn btn-danger btn-sm" data-reject="${p.id}">رد پیشنهاد</button>
                </div>` : ""}
            </article>`;
    }

    async function load() {
        listEl.innerHTML = skeletonRows(3);
        hideMessage(messageEl);
        try {
            const data = await api.get(`/projects/${projectId}/proposals`);
            const { project } = data;

            document.getElementById("pageTitle").textContent = `پیشنهادهای پروژهٔ «${project.title}»`;
            document.getElementById("countText").innerHTML =
                `${fmt.number(data.total)} پیشنهاد · وضعیت پروژه: ${badge(PROJECT_STATUS, project.status)}`;
            projectLink.href = `project-details.html?id=${project.id}`;
            projectLink.hidden = false;

            if (["In Progress", "Submitted", "Revision Requested", "Completed"].includes(project.status)) {
                workspaceLink.href = `workspace.html?id=${project.id}`;
                workspaceLink.hidden = false;
            }

            listEl.innerHTML = data.items.length
                ? data.items.map((p) => card(p, project)).join("")
                : stateBox("هنوز پیشنهادی نرسیده", "وقتی فریلنسرها برای این پروژه پیشنهاد بفرستند، اینجا می‌بینی.");
        } catch (error) {
            listEl.innerHTML = "";
            showMessage(messageEl, error.message);
        }
    }

    listEl.addEventListener("click", async (event) => {
        const accept = event.target.closest("[data-accept]");
        const reject = event.target.closest("[data-reject]");
        const button = accept || reject;
        if (!button) return;

        const ok = accept
            ? await confirmDialog("با پذیرش این پیشنهاد، پروژه «در حال انجام» می‌شود و بقیهٔ پیشنهادهای در انتظار رد می‌شوند.", { title: "پذیرش پیشنهاد", confirmText: "پذیرش" })
            : await confirmDialog("این پیشنهاد رد می‌شود.", { title: "رد پیشنهاد", confirmText: "رد می‌کنم", danger: true });
        if (!ok) return;

        button.disabled = true;
        try {
            const id = (accept || reject).dataset[accept ? "accept" : "reject"];
            const data = await api.patch(`/proposals/${id}/${accept ? "accept" : "reject"}`);
            toast(data.message);
        } catch (error) {
            showMessage(messageEl, error.message);
        }
        load();
    });

    load();
})();
