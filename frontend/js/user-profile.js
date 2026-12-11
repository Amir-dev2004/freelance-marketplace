/* پروفایل عمومی کاربر: اطلاعات، مهارت‌ها، نمونه‌کارها و مدارک عمومی (فقط مشاهده) */

(async function () {
    const { api, esc, fmt, icon, ratingHTML, stateBox, skeletonRows, showMessage } = App;

    const me = await App.initPage({ active: "profile" });

    const content = document.getElementById("content");
    const messageEl = document.getElementById("pageMessage");

    document.getElementById("backLink").addEventListener("click", (event) => {
        event.preventDefault();
        App.backTo("home.html");
    });

    const requested = App.queryParam("id");
    const userId = requested === null ? me.id : requested;

    if (!/^\d+$/.test(String(userId))) {
        content.innerHTML = stateBox("شناسهٔ کاربر نامعتبر است", "از یک پروژه یا پیشنهاد وارد شو.");
        return;
    }

    content.innerHTML = skeletonRows(2);

    try {
        const p = await api.get(`/users/${userId}/profile`);
        document.title = `${p.name} | Freelancer`;

        const sub = [p.professional_title, p.location].filter(Boolean).map(esc).join(" · ");

        content.innerHTML = `
            <section class="card profile-head">
                ${App.avatarHTML(p.name, p.avatar_url, "big")}
                <div>
                    <h1>${esc(p.name)}</h1>
                    ${sub ? `<div class="meta-line">${sub}</div>` : ""}
                    <div class="meta-line profile-stats">${ratingHTML(p.rating)}
                        <span>${icon("check", 14)}${fmt.number(p.completed_as_freelancer)} پروژهٔ تکمیل‌شده به‌عنوان فریلنسر</span>
                        <span>${icon("briefcase", 14)}${fmt.number(p.completed_as_client)} پروژهٔ تکمیل‌شده به‌عنوان کارفرما</span></div>
                    ${p.bio ? `<p class="description" style="margin:12px 0 0">${esc(p.bio)}</p>` : ""}
                    <div class="tags" style="margin-top:12px">${p.skills.map((s) => `<span class="tag">${esc(s.name)}</span>`).join("") || '<span class="meta-line">مهارتی ثبت نشده</span>'}</div>
                </div>
                ${p.is_self ? `<a class="btn btn-secondary" href="profile.html">${icon("edit", 15)}<span>ویرایش پروفایل</span></a>` : ""}
            </section>

            <section class="card">
                <h2>نظرات و امتیازها</h2>
                <div class="review-list">${p.reviews.length ? p.reviews.map((r) => `
                    <article class="review-card">
                        <div class="pf-title"><h3>${esc(r.reviewer.name)}</h3>
                            <span class="stars" aria-label="${fmt.number(r.rating)} از ۵">${[1, 2, 3, 4, 5].map((i) => `<span class="${i <= r.rating ? "on" : ""}">${icon("star", 16)}</span>`).join("")}</span></div>
                        <div class="meta-line">پروژهٔ «${esc(r.project.title)}» · ${fmt.date(r.created_at)}</div>
                        ${r.comment ? `<p class="doc-text">${esc(r.comment)}</p>` : ""}
                    </article>`).join("") : stateBox("هنوز نظری دریافت نشده", "", "", "star")}</div>
            </section>

            <section class="card">
                <h2>رزومه‌ها</h2>
                <div class="cert-list" id="resumeList">${p.resumes.length
                    ? p.resumes.map((r) => MediaView.resumeCard(r, { editable: false })).join("")
                    : stateBox("رزومه‌ای ثبت نشده", "", "", "file")}</div>
            </section>

            <section class="card">
                <h2>نمونه‌کارها</h2>
                <div class="pf-grid" id="portfolioList">${p.portfolio.length
                    ? p.portfolio.map((item) => MediaView.portfolioCard(item, { editable: false })).join("")
                    : stateBox("نمونه‌کاری ثبت نشده", "", "", "image")}</div>
            </section>

            <section class="card">
                <h2>گواهینامه‌ها و مدارک</h2>
                <div class="cert-list">${p.certificates.length
                    ? p.certificates.map((c) => MediaView.certificateCard(c, { editable: false })).join("")
                    : stateBox("گواهینامه‌ای ثبت نشده", "", "", "award")}</div>
            </section>`;

        // یک بار برای هر ظرف (نمونه‌کارها، رزومه‌ها، گواهینامه‌ها)
        [document.getElementById("portfolioList"), ...document.querySelectorAll(".cert-list")].forEach((el) => MediaView.bindLightbox(el));
    } catch (error) {
        content.innerHTML = "";
        showMessage(messageEl, error.status === 404 ? "این کاربر پیدا نشد." : error.message);
    }
})();
