/* فضای کاری پروژه: اطلاعات، پیام‌ها، تحویل کار، اصلاح، تکمیل و ثبت نظر
   (فقط کارفرمای مالک و فریلنسر منتخب؛ همهٔ کنترل‌های دسترسی در Backend است) */

(async function () {
    const { api, esc, fmt, icon, badge, PROJECT_STATUS, DELIVERY_STATUS, ratingHTML, stateBox, skeletonRows,
        showMessage, hideMessage, onSubmit, busy, toast, confirmDialog, setFieldError, clearFieldErrors } = App;

    await App.initPage({ active: "my-projects", regularOnly: true });

    const content = document.getElementById("content");
    const messageEl = document.getElementById("pageMessage");
    const projectId = App.queryParam("id");

    if (!/^\d+$/.test(projectId || "")) {
        content.innerHTML = stateBox("شناسهٔ پروژه نامعتبر است", "از «پروژه‌های من» یا «پیشنهادهای من» وارد شو.", "", "briefcase");
        return;
    }

    const MAX_FILES = 10;
    const LIMITS = { image: 5, pdf: 5, zip: 20 };
    const ALLOWED = /\.(jpe?g|png|pdf|zip)$/i;
    const LINK = /^https?:\/\/\S+$/i;

    let ws = null;          // اطلاعات فضای کاری
    let deliveries = [];
    let pollTimer = null;

    // ---------- اجزای نمایشی ----------

    const STEPS = [["In Progress", "در حال انجام"], ["Submitted", "تحویل و بررسی"], ["Completed", "تکمیل"]];

    function stepper(status) {
        if (status === "Cancelled") return "";
        const current = status === "Revision Requested" ? 0 : STEPS.findIndex(([key]) => key === status);
        return `<ol class="stepper" aria-label="مراحل پروژه">${STEPS.map(([key, label], i) => {
            const text = i === 0 && status === "Revision Requested" ? "نیازمند اصلاح" : label;
            const cls = i < current || status === "Completed" ? "done" : i === current ? "current" : "";
            return `<li class="${cls}"${i === current ? ' aria-current="step"' : ""}><span class="step-dot">${cls === "done" ? icon("check", 12) : ""}</span>${text}</li>`;
        }).join("")}</ol>`;
    }

    const starsRow = (n) => `<span class="stars" aria-label="${fmt.number(n)} از ۵">${[1, 2, 3, 4, 5].map((i) => `<span class="${i <= n ? "on" : ""}">${icon("star", 16)}</span>`).join("")}</span>`;

    function person(label, p) {
        const sub = [p.professional_title, p.location].filter(Boolean).map(esc).join(" · ");
        return `
            <div class="info-item person">
                <span>${label}</span>
                <div class="person-head">${App.avatarHTML(p.name, p.avatar_url, "sm")}<strong><a href="user-profile.html?id=${p.id}">${esc(p.name)}</a></strong></div>
                ${sub ? `<small>${sub}</small>` : ""}
                <small>${ratingHTML(p.rating)}</small>
            </div>`;
    }

    function checkFile(file) {
        if (!ALLOWED.test(file.name)) return `فایل «${file.name}» مجاز نیست (فقط JPG، PNG، PDF یا ZIP).`;
        const kind = /\.zip$/i.test(file.name) ? "zip" : /\.pdf$/i.test(file.name) ? "pdf" : "image";
        if (file.size > LIMITS[kind] * 1024 * 1024) return `حجم «${file.name}» بیشتر از ${fmt.number(LIMITS[kind])} مگابایت است.`;
        return "";
    }

    // ---------- تحویل‌ها ----------

    function deliveryCard(d) {
        const link = d.link_url ? `<a class="pf-link" href="${esc(d.link_url)}" target="_blank" rel="noopener noreferrer">${icon("link", 15)}${esc(d.link_url)}</a>` : "";
        const note = d.revision_note ? `<div class="callout danger"><strong>درخواست اصلاح کارفرما${d.reviewed_at ? ` (${fmt.datetime(d.reviewed_at)})` : ""}:</strong><p>${esc(d.revision_note)}</p></div>` : "";
        const approved = d.status === "Approved" && d.reviewed_at ? `<div class="meta-line">${icon("check", 14)}تأیید شده در ${fmt.datetime(d.reviewed_at)}</div>` : "";

        return `
            <article class="item delivery" data-tone="${DELIVERY_STATUS[d.status]?.[1] || "neutral"}">
                <div class="item-head"><h3>نسخهٔ ${fmt.number(d.version)}</h3>${badge(DELIVERY_STATUS, d.status)}</div>
                <div class="meta-line">${icon("calendar", 14)}تحویل: ${fmt.datetime(d.submitted_at)}</div>
                ${d.description ? `<p class="doc-text">${esc(d.description)}</p>` : ""}
                ${link}
                ${MediaView.filesBlock(d.files, `d${d.id}`)}
                ${approved}${note}
            </article>`;
    }

    // ---------- پنل عملیات (متناسب با نقش و وضعیت) ----------

    function actionPanel() {
        const { status } = ws.project;
        const a = ws.actions;
        const latest = deliveries[0];
        const parts = [];

        if (status === "Cancelled") {
            parts.push('<div class="callout">این پروژه لغو شده است. فضای کاری فقط‌خواندنی است.</div>');
        } else if (status === "Completed") {
            parts.push('<div class="callout success">این پروژه با تأیید کارفرما تکمیل شد.</div>');
        } else if (ws.role === "freelancer") {
            if (status === "Submitted") parts.push('<div class="callout info">نتیجهٔ کار تحویل داده شد و منتظر بررسی کارفرما هستی.</div>');
            if (a.can_deliver) {
                if (status === "Revision Requested" && latest?.revision_note) {
                    parts.push(`<div class="callout danger"><strong>درخواست اصلاح کارفرما:</strong><p>${esc(latest.revision_note)}</p></div>`);
                }
                parts.push(deliveryForm());
            }
        } else {
            if (status === "In Progress") parts.push('<div class="callout info">منتظر تحویل نتیجهٔ کار توسط فریلنسر هستی.</div>');
            if (status === "Revision Requested") parts.push('<div class="callout info">درخواست اصلاح ثبت شده؛ منتظر نسخهٔ جدید فریلنسر هستی.</div>');
            if (a.can_review_delivery && latest) parts.push(reviewDeliveryPanel(latest));
        }

        // بعد از پذیرش پیشنهاد، پروژه تا زمان تکمیل نه حذف می‌شود و نه لغو
        if (ws.role === "client" && ["In Progress", "Submitted", "Revision Requested"].includes(status)) {
            parts.push('<p class="field-hint">بعد از پذیرش پیشنهاد، پروژه تا زمان تکمیل قابل حذف یا لغو نیست.</p>');
        }
        return parts.join("");
    }

    function deliveryForm() {
        const revision = ws.project.status === "Revision Requested";
        return `
            <form id="deliveryForm" class="inline-form" novalidate>
                <h3>${revision ? "ارسال نسخهٔ اصلاح‌شده" : "تحویل نتیجهٔ کار"}</h3>
                <div id="deliveryMessage" class="message" role="alert" hidden></div>
                <div class="field">
                    <label for="dvDescription">توضیحات کار انجام‌شده</label>
                    <textarea class="input" id="dvDescription" rows="5" maxlength="4000" placeholder="چه کارهایی انجام شد؟ نکات مهم برای کارفرما"></textarea>
                </div>
                <div class="field">
                    <label for="dvLink">لینک دسترسی به نتیجه <span class="optional">(اختیاری)</span></label>
                    <input class="input ltr" type="url" id="dvLink" maxlength="500" placeholder="https://">
                </div>
                <div class="field">
                    <label for="dvFiles">فایل خروجی <span class="optional">(JPG، PNG، PDF یا ZIP؛ حداکثر ${fmt.number(MAX_FILES)} فایل)</span></label>
                    <input class="input file-input" type="file" id="dvFiles" accept=".jpg,.jpeg,.png,.pdf,.zip" multiple>
                </div>
                <p class="field-hint">حداقل یکی از توضیحات، لینک یا فایل لازم است.</p>
                <div class="form-actions"><button type="submit" class="btn btn-primary" id="dvSubmit">${icon("upload", 15)}<span>${revision ? "ارسال نسخهٔ جدید" : "تحویل کار"}</span></button></div>
            </form>`;
    }

    function reviewDeliveryPanel(latest) {
        return `
            <div class="inline-form">
                <h3>بررسی نتیجهٔ کار (نسخهٔ ${fmt.number(latest.version)})</h3>
                <p class="field-hint" style="margin-bottom:12px">نتیجه را در بخش «تاریخچهٔ تحویل‌ها» ببین و سپس تصمیم بگیر.</p>
                <div id="revisionMessage" class="message" role="alert" hidden></div>
                <div class="item-actions">
                    <button type="button" class="btn btn-primary" id="approveButton" data-id="${latest.id}">${icon("check", 15)}<span>تأیید نتیجه</span></button>
                    <button type="button" class="btn btn-secondary" id="revisionToggle">${icon("edit", 15)}<span>درخواست اصلاح</span></button>
                </div>
                <form id="revisionForm" hidden novalidate style="margin-top:14px">
                    <div class="field">
                        <label for="rvNote">توضیح اصلاحات موردنیاز</label>
                        <textarea class="input" id="rvNote" rows="4" maxlength="2000" required></textarea>
                    </div>
                    <button type="submit" class="btn btn-primary btn-sm" id="rvSubmit" data-id="${latest.id}">ثبت درخواست اصلاح</button>
                </form>
            </div>`;
    }

    // ---------- نظر و امتیاز ----------

    function reviewPanel() {
        if (ws.project.status !== "Completed") return "";
        const otherName = esc(ws.role === "client" ? ws.freelancer.name : ws.client.name);

        const card = (title, r) => r ? `
            <div class="review-card">
                <div class="pf-title"><h3>${title}</h3>${starsRow(r.rating)}</div>
                ${r.comment ? `<p class="doc-text">${esc(r.comment)}</p>` : ""}
                <div class="meta-line">${icon("calendar", 14)}${fmt.datetime(r.created_at)}</div>
            </div>` : "";

        const form = ws.actions.can_review ? `
            <form id="reviewForm" class="inline-form" novalidate>
                <h3>ثبت نظر و امتیاز برای ${otherName}</h3>
                <div id="reviewMessage" class="message" role="alert" hidden></div>
                <fieldset class="field star-input">
                    <legend class="field-label">امتیاز (از ۱ تا ۵)</legend>
                    <div class="star-options">${[1, 2, 3, 4, 5].map((i) => `
                        <label class="star-opt"><input type="radio" name="rating" value="${i}"><span aria-label="${fmt.number(i)} ستاره">${icon("star", 26)}</span></label>`).join("")}</div>
                    <p class="star-caption" id="starCaption" aria-live="polite">امتیازی انتخاب نشده است.</p>
                </fieldset>
                <div class="field">
                    <label for="rvComment">نظر شما <span class="optional">(اختیاری)</span></label>
                    <textarea class="input" id="rvComment" rows="3" maxlength="1000" placeholder="تجربهٔ همکاری‌ات را بنویس"></textarea>
                </div>
                <button type="submit" class="btn btn-primary" id="reviewSubmit">ثبت نظر</button>
            </form>` : "";

        return `
            <section class="card">
                <h2>نظر و امتیاز</h2>
                ${form}
                <div class="review-grid">
                    ${card("نظر تو", ws.my_review)}
                    ${card(`نظر ${otherName}`, ws.their_review)}
                </div>
                ${!ws.their_review ? '<p class="field-hint">طرف مقابل هنوز نظری ثبت نکرده است.</p>' : ""}
            </section>`;
    }

    // ---------- چیدمان اصلی ----------

    function renderAll() {
        const p = ws.project;
        const statusLabel = PROJECT_STATUS[p.status]?.[0] || p.status;
        const unit = p.pricing_type === "Hourly" ? " / ساعت" : "";

        content.innerHTML = `
            <section class="card ws-head">
                <div class="details-title">
                    <div>
                        <h1>${esc(p.title)}</h1>
                        <div class="meta-line"><a href="project-details.html?id=${p.id}">مشاهدهٔ صفحهٔ پروژه</a> · نقش تو: <strong>${ws.role === "client" ? "کارفرما" : "فریلنسر"}</strong></div>
                    </div>
                    <div class="title-actions">${badge(PROJECT_STATUS, p.status)}</div>
                </div>
                ${stepper(p.status)}
                <div class="info-grid ws-info">
                    ${person("کارفرما", ws.client)}
                    ${person("فریلنسر منتخب", ws.freelancer)}
                    <div class="info-item"><span>${icon("wallet", 14)}${p.pricing_type === "Hourly" ? "نرخ توافق‌شده" : "مبلغ توافق‌شده"}</span><strong>${fmt.number(ws.agreement.budget)} تومان${unit}</strong></div>
                    <div class="info-item"><span>${icon("clock", 14)}زمان تخمینی</span><strong>${fmt.number(ws.agreement.estimated_duration_days)} روز${ws.agreement.estimated_hours ? ` · ${fmt.number(ws.agreement.estimated_hours)} ساعت` : ""}</strong></div>
                    <div class="info-item"><span>${icon("briefcase", 14)}وضعیت فعلی</span><strong>${esc(statusLabel)}</strong></div>
                    <div class="info-item"><span>${icon("calendar", 14)}مهلت پروژه</span><strong>${fmt.date(p.deadline)}</strong></div>
                </div>
            </section>

            <div class="workspace-layout">
                <div class="ws-main">
                    <section class="card"><h2>عملیات</h2><div id="actionArea">${actionPanel()}</div></section>
                    <section class="card">
                        <h2>تاریخچهٔ تحویل‌ها</h2>
                        <div class="item-list" id="deliveryList">${deliveries.length
                            ? deliveries.map(deliveryCard).join("")
                            : stateBox("هنوز کاری تحویل داده نشده", ws.role === "freelancer" ? "بعد از انجام کار، نتیجه را از بخش «عملیات» تحویل بده." : "وقتی فریلنسر نتیجهٔ کار را تحویل دهد، اینجا می‌بینی.", "", "upload")}</div>
                    </section>
                    <div id="reviewArea">${reviewPanel()}</div>
                </div>

                <aside class="card chat" aria-label="گفتگو">
                    <div class="chat-head"><h2>${icon("chat", 18)}گفتگو</h2><span class="badge info" id="newBadge" hidden></span></div>
                    <div class="chat-messages" id="chatMessages" role="log" aria-live="polite" tabindex="0"></div>
                    <form class="chat-form" id="chatForm" ${ws.actions.can_message ? "" : "hidden"}>
                        <label class="sr-only" for="chatInput">متن پیام</label>
                        <textarea class="input" id="chatInput" rows="2" maxlength="2000" placeholder="پیام بنویس... (Enter = ارسال، Shift+Enter = خط جدید)"></textarea>
                        <button type="submit" class="btn btn-primary" id="chatSend" aria-label="ارسال پیام">${icon("send", 16)}</button>
                    </form>
                    ${ws.actions.can_message ? "" : '<p class="field-hint" style="padding:10px 14px">پروژه لغو شده و پیام جدید پذیرفته نمی‌شود.</p>'}
                </aside>
            </div>`;

        MediaView.bindLightbox(document.getElementById("deliveryList"));
        bindActions();
        bindReview();
        Chat.mount();
    }

    // ---------- عملیات ----------

    function bindActions() {
        const form = document.getElementById("deliveryForm");
        if (form) {
            const box = document.getElementById("deliveryMessage");
            onSubmit(form, async () => {
                hideMessage(box);
                const description = document.getElementById("dvDescription").value.trim();
                const link = document.getElementById("dvLink").value.trim();
                const files = [...document.getElementById("dvFiles").files];

                if (!description && !link && !files.length) return showMessage(box, "توضیحات، لینک یا حداقل یک فایل لازم است.");
                if (link && !LINK.test(link)) return showMessage(box, "لینک باید با http:// یا https:// شروع شود.");
                if (files.length > MAX_FILES) return showMessage(box, `حداکثر ${fmt.number(MAX_FILES)} فایل می‌توانی بفرستی.`);
                for (const file of files) { const bad = checkFile(file); if (bad) return showMessage(box, bad); }

                const button = document.getElementById("dvSubmit");
                busy(button, true, "در حال ارسال...");
                let draft = null;
                try {
                    // ۱) ساخت تحویل  ۲) آپلود فایل‌ها  ۳) ارسال نهایی (کارفرما فقط بعد از مرحلهٔ ۳ می‌بیند)
                    draft = (await api.post(`/projects/${projectId}/deliveries`, { description, link_url: link || null })).item;
                    for (const [index, file] of files.entries()) {
                        button.textContent = `آپلود فایل ${fmt.number(index + 1)} از ${fmt.number(files.length)}...`;
                        await api.upload(`/deliveries/${draft.id}/files`, file);
                    }
                    const result = await api.post(`/deliveries/${draft.id}/submit`);
                    toast(result.message);
                    await refresh(true);
                } catch (error) {
                    if (draft) { try { await api.del(`/deliveries/${draft.id}`); } catch { /* ignore */ } }
                    showMessage(box, error.message);
                    busy(button, false);
                }
            });
        }

        const approve = document.getElementById("approveButton");
        if (approve) {
            approve.addEventListener("click", async () => {
                const ok = await confirmDialog("با تأیید نهایی، پروژه «تکمیل‌شده» می‌شود و دیگر قابل ویرایش، تحویل یا اصلاح نیست.",
                    { title: "تأیید نهایی پروژه", confirmText: "تأیید و تکمیل پروژه" });
                if (!ok) return;
                approve.disabled = true;
                try {
                    toast((await api.post(`/deliveries/${approve.dataset.id}/approve`)).message);
                    await refresh(true);
                } catch (error) {
                    approve.disabled = false;
                    showMessage(document.getElementById("revisionMessage"), error.message);
                }
            });
        }

        const toggle = document.getElementById("revisionToggle");
        if (toggle) {
            const revisionForm = document.getElementById("revisionForm");
            toggle.addEventListener("click", () => { revisionForm.hidden = !revisionForm.hidden; if (!revisionForm.hidden) document.getElementById("rvNote").focus(); });
            onSubmit(revisionForm, async () => {
                clearFieldErrors(revisionForm);
                const note = document.getElementById("rvNote");
                if (!note.value.trim()) return setFieldError(note, "توضیح اصلاحات را بنویس.");
                const button = document.getElementById("rvSubmit");
                busy(button, true, "در حال ثبت...");
                try {
                    toast((await api.post(`/deliveries/${button.dataset.id}/request-revision`, { note: note.value.trim() })).message);
                    await refresh(true);
                } catch (error) {
                    busy(button, false);
                    showMessage(document.getElementById("revisionMessage"), error.message);
                }
            });
        }
    }

    function bindReview() {
        const form = document.getElementById("reviewForm");
        if (!form) return;
        const box = document.getElementById("reviewMessage");

        // ستاره‌ها فقط تا ستارهٔ انتخاب‌شده (یا ستارهٔ زیر ماوس) پررنگ می‌شوند و جملهٔ امتیاز هم‌زمان عوض می‌شود
        const options = [...form.querySelectorAll(".star-opt")];
        const caption = document.getElementById("starCaption");
        const LABELS = ["", "خیلی ضعیف", "ضعیف", "متوسط", "خوب", "عالی"];
        const selected = () => Number(form.querySelector('input[name="rating"]:checked')?.value || 0);

        function paint(value, preview = false) {
            options.forEach((option, index) => option.classList.toggle("on", index < value));
            caption.textContent = value
                ? `${preview ? "پیش‌نمایش: " : ""}امتیاز ${fmt.number(value)} از ${fmt.number(5)} — ${LABELS[value]}`
                : "امتیازی انتخاب نشده است.";
        }

        options.forEach((option, index) => {
            option.addEventListener("mouseenter", () => paint(index + 1, true));
            option.addEventListener("mouseleave", () => paint(selected()));
        });
        form.addEventListener("change", () => paint(selected()));
        paint(selected());

        onSubmit(form, async () => {
            hideMessage(box);
            const rating = form.querySelector('input[name="rating"]:checked');
            if (!rating) return showMessage(box, "امتیاز را (از ۱ تا ۵) انتخاب کن.");
            const button = document.getElementById("reviewSubmit");
            busy(button, true, "در حال ثبت...");
            try {
                toast((await api.post(`/projects/${projectId}/reviews`, { rating: Number(rating.value), comment: document.getElementById("rvComment").value })).message);
                await refresh(true);
            } catch (error) {
                busy(button, false);
                showMessage(box, error.message);
            }
        });
    }

    // ---------- پیام‌ها ----------

    const Chat = (() => {
        let messages = [];
        let hasMore = false;
        let firstNewId = null;
        let initialUnread = 0;
        let pollTimer = null;
        let sending = false;

        const box = () => document.getElementById("chatMessages");
        const lastId = () => (messages.length ? messages[messages.length - 1].id : 0);
        const nearBottom = () => { const el = box(); return el.scrollHeight - el.scrollTop - el.clientHeight < 80; };
        const scrollDown = () => { const el = box(); el.scrollTop = el.scrollHeight; };

        function bubble(m) {
            const ticks = m.is_mine ? `<span class="ticks ${m.read_at ? "read" : ""}" data-ticks="${m.id}" title="${m.read_at ? "خوانده شد" : "ارسال شد"}">${m.read_at ? "✓✓ خوانده شد" : "✓ ارسال شد"}</span>` : "";
            return `
                ${m.id === firstNewId ? '<div class="new-divider"><span>پیام‌های جدید</span></div>' : ""}
                <div class="msg ${m.is_mine ? "mine" : "theirs"}" data-id="${m.id}">
                    ${m.is_mine ? "" : `<div class="msg-sender">${esc(m.sender.name)}</div>`}
                    <div class="msg-body">${esc(m.body)}</div>
                    <div class="msg-meta"><span>${fmt.datetime(m.created_at)}</span>${ticks}</div>
                </div>`;
        }

        function render(keepScroll = false) {
            const el = box();
            if (!el) return;
            const previousHeight = el.scrollHeight;
            el.innerHTML = (hasMore ? '<button type="button" class="btn btn-secondary btn-sm load-older" id="loadOlder">نمایش پیام‌های قدیمی‌تر</button>' : "")
                + (messages.length ? messages.map(bubble).join("") : stateBox("هنوز پیامی نیست", "اولین پیام را بفرست.", "", "chat"));
            if (keepScroll) el.scrollTop = el.scrollHeight - previousHeight;
        }

        async function markRead() {
            if (document.hidden) return;
            try { await api.post(`/projects/${projectId}/messages/read`); App.refreshBell(); } catch { /* ignore */ }
        }

        async function mount() {
            clearInterval(pollTimer);
            messages = [];
            const el = box();
            if (!el) return;
            el.innerHTML = skeletonRows(1);

            try {
                const data = await api.get(`/projects/${projectId}/messages?limit=50`);
                messages = data.items;
                hasMore = data.has_more;
                initialUnread = messages.filter((m) => !m.is_mine && !m.read_at).length;
                firstNewId = initialUnread ? messages.find((m) => !m.is_mine && !m.read_at).id : null;

                const badgeEl = document.getElementById("newBadge");
                if (initialUnread) { badgeEl.hidden = false; badgeEl.textContent = `${fmt.number(initialUnread)} پیام جدید`; }

                render();
                scrollDown();
                if (initialUnread) markRead();
            } catch (error) {
                el.innerHTML = stateBox("دریافت پیام‌ها ممکن نشد", error.message, "", "chat");
            }

            el.addEventListener("click", async (event) => {
                if (!event.target.closest("#loadOlder")) return;
                try {
                    const data = await api.get(`/projects/${projectId}/messages?before_id=${messages[0].id}&limit=50`);
                    messages = [...data.items, ...messages];
                    hasMore = data.has_more;
                    render(true);
                } catch (error) { toast(error.message, "error"); }
            });

            const form = document.getElementById("chatForm");
            const input = document.getElementById("chatInput");
            if (form) {
                input.addEventListener("keydown", (event) => {
                    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); form.requestSubmit(); }
                });
                form.addEventListener("submit", async (event) => {
                    event.preventDefault();
                    const body = input.value.trim();
                    if (!body || sending) return;
                    sending = true;
                    const send = document.getElementById("chatSend");
                    send.disabled = true;
                    try {
                        const data = await api.post(`/projects/${projectId}/messages`, { body });
                        input.value = "";
                        messages.push(data.item);
                        render();
                        scrollDown();
                    } catch (error) {
                        toast(error.message, "error");
                    } finally {
                        sending = false;
                        send.disabled = false;
                        input.focus();
                    }
                });
            }

            pollTimer = setInterval(poll, 5000);
        }

        // دریافت پیام‌های جدید و به‌روزرسانی وضعیت «خوانده شد» پیام‌های خودم
        async function poll() {
            if (document.hidden || !box()) return;
            try {
                const data = await api.get(`/projects/${projectId}/messages?after_id=${lastId()}`);
                if (data.items.length) {
                    const stick = nearBottom();
                    messages.push(...data.items);
                    render();
                    if (stick) scrollDown();
                    if (data.items.some((m) => !m.is_mine)) markRead();
                }

                const waiting = messages.some((m) => m.is_mine && !m.read_at);
                if (waiting) {
                    const latest = await api.get(`/projects/${projectId}/messages?limit=100`);
                    const readMap = new Map(latest.items.map((m) => [m.id, m.read_at]));
                    messages.forEach((m) => { if (m.is_mine && !m.read_at && readMap.get(m.id)) m.read_at = readMap.get(m.id); });
                    messages.filter((m) => m.is_mine && m.read_at).forEach((m) => {
                        const tick = document.querySelector(`[data-ticks="${m.id}"]`);
                        if (tick && !tick.classList.contains("read")) { tick.classList.add("read"); tick.textContent = "✓✓ خوانده شد"; tick.title = "خوانده شد"; }
                    });
                }
            } catch { /* خطای موقت شبکه؛ دور بعد دوباره تلاش می‌شود */ }
        }

        return { mount, stop: () => clearInterval(pollTimer) };
    })();

    // ---------- بارگذاری و به‌روزرسانی ----------

    async function fetchState() {
        const [info, list] = await Promise.all([
            api.get(`/projects/${projectId}/workspace`),
            api.get(`/projects/${projectId}/deliveries`),
        ]);
        ws = info;
        deliveries = list.items;
    }

    async function refresh(full = false) {
        try {
            await fetchState();
            if (full) renderAll();
        } catch (error) {
            showMessage(messageEl, error.message);
        }
    }

    // اگر طرف مقابل وضعیت را تغییر داد (تحویل، اصلاح، تأیید، لغو)، صفحه به‌روز می‌شود
    function watchState() {
        pollTimer = setInterval(async () => {
            if (document.hidden) return;
            const before = `${ws.project.status}|${deliveries.length}|${ws.my_review ? 1 : 0}|${ws.their_review ? 1 : 0}`;
            try {
                await fetchState();
                const after = `${ws.project.status}|${deliveries.length}|${ws.my_review ? 1 : 0}|${ws.their_review ? 1 : 0}`;
                if (before !== after) {
                    const typing = document.activeElement && document.activeElement.closest(".ws-main form");
                    if (!typing) renderAll(); // وسط پر کردن فرم، صفحه دوباره رسم نمی‌شود
                }
            } catch { /* ignore */ }
        }, 10000);
    }

    content.innerHTML = skeletonRows(2);
    try {
        await fetchState();
        document.getElementById("backLink").href = ws.role === "client" ? "my-projects.html" : "my-proposals.html";
        document.title = `${ws.project.title} | فضای کاری`;
        renderAll();
        watchState();
        window.addEventListener("pagehide", () => { Chat.stop(); clearInterval(pollTimer); });
    } catch (error) {
        content.innerHTML = "";
        if (error.status === 403) {
            content.innerHTML = stateBox("دسترسی غیرمجاز", error.message, '<a class="btn btn-primary" href="home.html">بازگشت به پروژه‌ها</a>', "lock");
        } else {
            showMessage(messageEl, error.message);
        }
    }
})();
