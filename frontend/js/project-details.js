/* جزئیات پروژه + ارسال پیشنهاد (فریلنسر) + دسترسی‌های مالک پروژه */

(async function () {
    const { api, esc, fmt, ratingHTML, priceHTML, pricingLabel, amountLabel, badge, tagsHTML, PROJECT_STATUS, PROPOSAL_STATUS,
        showMessage, hideMessage, onSubmit, busy, setFieldError, clearFieldErrors, bindMoney, readNumber, toast, skeletonRows, icon, confirmDialog } = App;

    const user = await App.initPage({ active: "projects" });

    const content = document.getElementById("content");
    const messageEl = document.getElementById("pageMessage");
    const projectId = App.queryParam("id");

    document.getElementById("backLink").addEventListener("click", (event) => {
        event.preventDefault();
        App.backTo("home.html");
    });

    if (!/^\d+$/.test(projectId || "")) {
        content.innerHTML = App.stateBox("شناسهٔ پروژه نامعتبر است", "از فهرست پروژه‌ها وارد شو.", '<a class="btn btn-primary" href="home.html">فهرست پروژه‌ها</a>');
        return;
    }

    const infoItem = (label, value, iconName) => `<div class="info-item"><span>${icon(iconName, 14)}${label}</span><strong>${value}</strong></div>`;

    const STEPS = [["Draft", "پیش‌نویس"], ["Open", "دریافت پیشنهاد"], ["In Progress", "در حال انجام"], ["Submitted", "تحویل و بررسی"], ["Completed", "تکمیل"]];

    // مراحل چرخهٔ پروژه؛ پروژهٔ لغوشده فقط با نشان وضعیت دیده می‌شود
    function stepper(status) {
        // «نیازمند اصلاح» همان مرحلهٔ «در حال انجام» است (فریلنسر باید نسخهٔ جدید بفرستد)
        const current = STEPS.findIndex(([key]) => key === (status === "Revision Requested" ? "In Progress" : status));
        if (current < 0) return "";
        return `<ol class="stepper" aria-label="مراحل پروژه">${STEPS.map(([, label], i) =>
            `<li class="${i < current ? "done" : i === current ? "current" : ""}"${i === current ? ' aria-current="step"' : ""}><span class="step-dot">${i < current ? icon("check", 12) : ""}</span>${label}</li>`
        ).join("")}</ol>`;
    }

    function proposalSummary(p, project) {
        return `
            <div class="card">
                <h2>پیشنهاد شما</h2>
                <ul class="summary-list">
                    <li><span>${p.status === "Accepted" ? "وضعیت پروژه" : "وضعیت پیشنهاد"}</span>${p.status === "Accepted" ? badge(PROJECT_STATUS, project.status) : badge(PROPOSAL_STATUS, p.status)}</li>
                    <li><span>${amountLabel(project.pricing_type)} پیشنهادی</span>${priceHTML(p.budget, project.pricing_type)}</li>
                    <li><span>زمان تخمینی</span><strong>${fmt.number(p.estimated_duration_days)} روز</strong></li>
                    ${p.estimated_hours ? `<li><span>ساعات تخمینی</span><strong>${fmt.number(p.estimated_hours)}</strong></li>` : ""}
                    <li><span>تاریخ ارسال</span><strong>${fmt.date(p.created_at)}</strong></li>
                </ul>
                <div class="cover-letter">${esc(p.cover_letter)}</div>
                <p class="field-hint" style="margin-top:12px">برای هر پروژه فقط یک پیشنهاد می‌شود فرستاد. <a href="my-proposals.html">پیشنهادهای من</a></p>
            </div>`;
    }

    function proposalForm(project) {
        const hourly = project.pricing_type === "Hourly";
        return `
            <div class="card">
                <h2>ارسال پیشنهاد</h2>
                <form id="proposalForm" novalidate>
                    <div id="proposalMessage" class="message" role="alert" hidden></div>
                    <div class="field">
                        <label for="pBudget">${hourly ? "نرخ ساعتی پیشنهادی (تومان)" : "مبلغ پیشنهادی (تومان)"}</label>
                        <input class="input ltr" type="text" inputmode="numeric" id="pBudget" autocomplete="off" required>
                    </div>
                    <div class="field">
                        <label for="pDays">زمان تخمینی انجام (روز)</label>
                        <input class="input ltr" type="text" inputmode="numeric" id="pDays" autocomplete="off" required>
                    </div>
                    ${hourly ? `<div class="field">
                        <label for="pHours">ساعات تخمینی <span class="optional">(اختیاری)</span></label>
                        <input class="input ltr" type="text" inputmode="numeric" id="pHours" autocomplete="off">
                    </div>` : ""}
                    <div class="field">
                        <label for="pCover">توضیحات پیشنهاد (Cover Letter)</label>
                        <textarea class="input" id="pCover" rows="6" maxlength="5000" placeholder="چرا مناسب این پروژه‌ای؟ چطور انجامش می‌دهی؟" required></textarea>
                    </div>
                    <button type="submit" class="btn btn-primary btn-block" id="proposalSubmit">ارسال پیشنهاد</button>
                </form>
            </div>`;
    }

    function ownerActions(project) {
        const buttons = [`<a class="btn btn-primary" href="project-proposals.html?id=${project.id}">بررسی پیشنهادها (${fmt.number(project.proposal_count)})</a>`];
        if (project.can_edit) buttons.push(`<a class="btn btn-secondary" href="project-form.html?id=${project.id}">ویرایش پروژه</a>`);
        else if (project.status === "Open") buttons.push('<p class="field-hint">ویرایش بعد از دریافت پیشنهاد ممکن نیست.</p>');
        if (project.status === "Draft") buttons.push('<button type="button" class="btn btn-secondary" id="publishButton">انتشار پروژه</button>');
        if (project.status === "Draft" || project.status === "Open") buttons.push(`<button type="button" class="btn btn-danger" id="deleteButton">${icon("trash", 15)}<span>حذف پروژه</span></button>`);
        return `<div class="card"><h2>مدیریت پروژه</h2><div class="stack">${buttons.join("")}</div></div>`;
    }

    function actionCard(project) {
        if (project.is_owner) return ownerActions(project);
        if (project.my_proposal) return proposalSummary(project.my_proposal, project);
        if (project.can_propose) return proposalForm(project);
        if (user.is_admin && project.status === "Open") return '<div class="card"><p class="field-hint">حساب مدیر نمی‌تواند پیشنهاد ارسال کند.</p></div>';
        if (project.status !== "Open") return '<div class="card"><p class="field-hint">این پروژه دیگر پیشنهاد جدید نمی‌پذیرد.</p></div>';
        return "";
    }

    const saveButton = (saved) => `<button type="button" class="save-btn static ${saved ? "is-saved" : ""}" id="saveButton" aria-pressed="${saved}"
        aria-label="${saved ? "حذف از ذخیره‌شده‌ها" : "ذخیره پروژه"}" title="${saved ? "حذف از ذخیره‌شده‌ها" : "ذخیره پروژه"}">${icon("heart", 18)}</button>`;

    function render(project) {
        document.title = `${project.title} | Freelancer`;
        const c = project.client;
        const clientSub = [c.professional_title, c.location].filter(Boolean).map(esc).join(" · ");
        const workspaceButton = project.can_open_workspace
            ? `<div class="card"><a class="btn btn-primary btn-block" href="workspace.html?id=${project.id}">${icon("chat", 16)}<span>ورود به فضای کاری پروژه</span></a></div>` : "";

        content.innerHTML = `
            <div class="details-layout">
                <article class="card">
                    <div class="details-title"><h1>${esc(project.title)}</h1><div class="title-actions">${badge(PROJECT_STATUS, project.status)}${project.can_save ? saveButton(project.is_saved) : ""}</div></div>
                    ${stepper(project.status)}
                    <p class="description">${esc(project.description)}</p>
                    <div class="info-grid">
                        ${infoItem("نوع قیمت‌گذاری", pricingLabel(project.pricing_type), "wallet")}
                        ${infoItem("تاریخ انتشار", fmt.date(project.created_at), "calendar")}
                        ${infoItem("مهلت تحویل", fmt.date(project.deadline), "clock")}
                        ${project.pricing_type === "Hourly" && project.estimated_hours ? infoItem("ساعات تخمینی", `${fmt.number(project.estimated_hours)} ساعت`, "clock") : ""}
                        ${infoItem("وضعیت فعلی", esc(PROJECT_STATUS[project.status]?.[0] || project.status), "briefcase")}
                    </div>
                    <h2 class="section-title">دسته‌بندی‌ها</h2>
                    <div class="tags">${tagsHTML(project.categories, "title", "category") || '<span class="meta-line">ثبت نشده</span>'}</div>
                    <h2 class="section-title">مهارت‌های موردنیاز</h2>
                    <div class="tags">${tagsHTML(project.skills, "name") || '<span class="meta-line">ثبت نشده</span>'}</div>
                </article>

                <div class="side-stack">
                    <div class="card budget-box">
                        <span class="meta-line">${project.pricing_type === "Hourly" ? "نرخ ساعتی" : "بودجهٔ ثابت"}</span>
                        ${priceHTML(project.budget, project.pricing_type)}
                    </div>
                    <div class="card">
                        <span class="meta-line">کارفرما</span>
                        <div class="client-name"><a href="user-profile.html?id=${c.id}">${esc(c.name)}</a></div>
                        ${clientSub ? `<div class="meta-line">${clientSub}</div>` : ""}
                        <div class="meta-line">${ratingHTML(c.rating)}</div>
                    </div>
                    ${workspaceButton}
                    ${actionCard(project)}
                </div>
            </div>`;

        bindActions(project);
    }

    function bindActions(project) {
        const save = document.getElementById("saveButton");
        if (save) {
            save.addEventListener("click", async () => {
                const wasSaved = save.getAttribute("aria-pressed") === "true";
                save.disabled = true;
                try {
                    await (wasSaved ? api.del(`/projects/${project.id}/save`) : api.post(`/projects/${project.id}/save`));
                    project.is_saved = !wasSaved;
                    save.classList.toggle("is-saved", project.is_saved);
                    save.setAttribute("aria-pressed", String(project.is_saved));
                    save.title = save.ariaLabel = project.is_saved ? "حذف از ذخیره‌شده‌ها" : "ذخیره پروژه";
                    toast(project.is_saved ? "پروژه ذخیره شد." : "از ذخیره‌شده‌ها حذف شد.");
                } catch (error) {
                    toast(error.message, "error");
                } finally {
                    save.disabled = false;
                }
            });
        }

        const deleteButton = document.getElementById("deleteButton");
        if (deleteButton) {
            deleteButton.addEventListener("click", async () => {
                deleteButton.disabled = true;
                try {
                    if (await App.deleteProject(project.id, project.proposal_count || 0)) {
                        App.flash("پروژه حذف شد.");
                        location.href = "my-projects.html";
                        return;
                    }
                } catch (error) {
                    showMessage(messageEl, error.message);
                }
                deleteButton.disabled = false;
            });
        }

        const publish = document.getElementById("publishButton");
        if (publish) {
            publish.addEventListener("click", async () => {
                if (!(await confirmDialog("پروژه منتشر می‌شود و فریلنسرها می‌توانند پیشنهاد بفرستند.", { title: "انتشار پروژه", confirmText: "انتشار" }))) return;
                busy(publish, true, "در حال انتشار...");
                try {
                    const data = await api.patch(`/projects/${project.id}/publish`);
                    toast(data.message);
                    load();
                } catch (error) {
                    busy(publish, false);
                    showMessage(messageEl, error.message);
                }
            });
        }

        const form = document.getElementById("proposalForm");
        if (!form) return;

        ["pBudget", "pDays", "pHours"].forEach((id) => { const el = document.getElementById(id); if (el) bindMoney(el); });

        onSubmit(form, async () => {
            clearFieldErrors(form);
            const formMessage = document.getElementById("proposalMessage");
            hideMessage(formMessage);

            const budget = document.getElementById("pBudget");
            const days = document.getElementById("pDays");
            const hours = document.getElementById("pHours");
            const cover = document.getElementById("pCover");
            let valid = true;

            if (!(readNumber(budget) > 0)) { setFieldError(budget, "مبلغ باید یک عدد مثبت باشد."); valid = false; }
            if (!(readNumber(days) > 0)) { setFieldError(days, "زمان تخمینی باید یک عدد مثبت باشد."); valid = false; }
            if (hours && hours.value && !(readNumber(hours) > 0)) { setFieldError(hours, "ساعات تخمینی باید یک عدد مثبت باشد."); valid = false; }
            if (!cover.value.trim()) { setFieldError(cover, "توضیحات پیشنهاد را بنویس."); valid = false; }
            if (!valid) return;

            const submit = document.getElementById("proposalSubmit");
            busy(submit, true, "در حال ارسال...");
            try {
                const data = await api.post(`/projects/${project.id}/proposals`, {
                    budget: readNumber(budget),
                    estimated_duration_days: readNumber(days),
                    estimated_hours: hours && hours.value ? readNumber(hours) : null,
                    cover_letter: cover.value.trim(),
                });
                toast(data.message);
                await load();
            } catch (error) {
                busy(submit, false);
                showMessage(formMessage, error.message);
            }
        });
    }

    async function load() {
        hideMessage(messageEl);
        try {
            render(await api.get(`/projects/${projectId}`));
        } catch (error) {
            content.innerHTML = "";
            showMessage(messageEl, error.status === 404 ? "این پروژه پیدا نشد یا اجازهٔ مشاهده‌اش را نداری." : error.message);
        }
    }

    content.innerHTML = skeletonRows(2);
    load();
})();
