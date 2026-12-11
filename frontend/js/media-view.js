/* نمایش نمونه‌کارها و گواهینامه‌ها (مشترک بین پروفایل من و پروفایل عمومی) + نمایش بزرگ تصاویر */

(function () {
    const { esc, fmt, icon, fileUrl } = App;

    const galleries = new Map(); // کلید مجموعه → تصاویر (برای نمایش بزرگ)

    function portfolioCard(item, { editable = false } = {}) {
        galleries.set(`p${item.id}`, item.images);

        const images = item.images.length
            ? `<div class="pf-gallery count-${Math.min(item.images.length, 3)}">${item.images.slice(0, 3).map((image, index) => `
                <button type="button" class="pf-thumb" data-gallery="p${item.id}" data-index="${index}" aria-label="نمایش تصویر ${esc(item.title)}">
                    <img src="${fileUrl(image.url)}" alt="${esc(item.title)}" loading="lazy">
                    ${index === 2 && item.images.length > 3 ? `<span class="pf-more" dir="ltr">+${fmt.number(item.images.length - 3)}</span>` : ""}
                </button>`).join("")}</div>`
            : `<div class="pf-empty">${icon("image", 28)}<span>بدون تصویر</span></div>`;

        const link = item.url
            ? `<a class="pf-link" href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">${icon("link", 15)}مشاهدهٔ پروژه</a>` : "";

        const visibility = editable
            ? `<span class="badge ${item.is_public ? "info" : "neutral"}">${item.is_public ? "عمومی" : "خصوصی"}</span>` : "";

        const actions = editable ? `
            <div class="item-actions">
                <button type="button" class="btn btn-secondary btn-sm" data-edit-portfolio="${item.id}">${icon("edit", 15)}<span>ویرایش</span></button>
                <button type="button" class="btn btn-danger btn-sm" data-delete-portfolio="${item.id}">${icon("trash", 15)}<span>حذف</span></button>
            </div>` : "";

        return `
            <article class="pf-card">
                ${images}
                <div class="pf-body">
                    <div class="pf-title"><h3>${esc(item.title)}</h3>${visibility}</div>
                    ${item.description ? `<p class="pf-desc">${esc(item.description)}</p>` : ""}
                    <div class="meta-line">${icon("calendar", 14)}${fmt.date(item.created_at)}</div>
                    ${link}
                    ${actions}
                </div>
            </article>`;
    }

    // فایل‌های ضمیمه: عکس‌ها کوچک‌نما (با نمایش بزرگ) و بقیه (PDF، ZIP) به‌صورت لینک
    function filesBlock(files, key) {
        if (!files.length) return "";
        const images = files.filter((f) => f.type.startsWith("image/"));
        const others = files.filter((f) => !f.type.startsWith("image/"));
        galleries.set(key, images);

        const thumbs = images.length ? `<div class="doc-thumbs">${images.map((f, index) => `
            <button type="button" class="doc-thumb" data-gallery="${key}" data-index="${index}" aria-label="نمایش ${esc(f.name)}">
                <img src="${fileUrl(f.url)}" alt="${esc(f.name)}" loading="lazy">
            </button>`).join("")}</div>` : "";

        const chips = others.length ? `<div class="file-chips">${others.map((f) => {
            const zip = f.type === "application/zip";
            return `<a class="file-chip" href="${fileUrl(f.url, zip)}" ${zip ? "" : 'target="_blank" rel="noopener noreferrer"'}>
                ${icon(zip ? "download" : "file", 15)}<span>${esc(f.name)}</span><small>${fmt.size(f.size)}</small></a>`;
        }).join("")}</div>` : "";

        return thumbs + chips;
    }

    const visibilityBadge = (item) =>
        `<span class="badge ${item.is_public ? "info" : "neutral"}">${item.is_public ? "عمومی" : "خصوصی"}</span>`;

    const ownerActions = (editAttr, deleteAttr, id) => `
        <div class="item-actions">
            <button type="button" class="btn btn-secondary btn-sm" ${editAttr}="${id}">${icon("edit", 15)}<span>ویرایش</span></button>
            <button type="button" class="btn btn-danger btn-sm" ${deleteAttr}="${id}">${icon("trash", 15)}<span>حذف</span></button>
        </div>`;

    function resumeCard(r, { editable = false } = {}) {
        return `
            <article class="cert-card">
                <span class="cert-icon">${icon("file", 22)}</span>
                <div class="cert-body">
                    <div class="pf-title"><h3>${esc(r.title)}</h3>${editable ? visibilityBadge(r) : ""}</div>
                    <div class="meta-line">${icon("calendar", 14)}${fmt.date(r.created_at)}</div>
                    ${r.content ? `<p class="doc-text">${esc(r.content)}</p>` : ""}
                    ${filesBlock(r.files, `r${r.id}`)}
                    ${editable ? ownerActions("data-edit-resume", "data-delete-resume", r.id) : ""}
                </div>
            </article>`;
    }

    function certificateCard(c, { editable = false } = {}) {
        const dates = [
            c.issue_date ? `دریافت: ${fmt.date(c.issue_date)}` : "",
            c.expiry_date ? `انقضا: ${fmt.date(c.expiry_date)}` : "",
        ].filter(Boolean).join(" · ");

        return `
            <article class="cert-card">
                <span class="cert-icon">${icon("award", 22)}</span>
                <div class="cert-body">
                    <div class="pf-title"><h3>${esc(c.title)}</h3>${editable ? visibilityBadge(c) : ""}</div>
                    ${c.issuer ? `<div class="meta-line">${esc(c.issuer)}</div>` : ""}
                    ${dates ? `<div class="meta-line">${icon("calendar", 14)}${dates}</div>` : ""}
                    ${c.description ? `<p class="doc-text">${esc(c.description)}</p>` : ""}
                    ${filesBlock(c.files, `c${c.id}`)}
                    ${editable ? ownerActions("data-edit-certificate", "data-delete-certificate", c.id) : ""}
                </div>
            </article>`;
    }

    // ---------- نمایش بزرگ تصاویر ----------

    function openLightbox(key, startIndex) {
        const images = galleries.get(key) || [];
        if (!images.length) return;
        let index = startIndex;

        const dialog = document.createElement("dialog");
        dialog.className = "lightbox";
        dialog.innerHTML = `
            <button type="button" class="lb-close" aria-label="بستن">${icon("x", 20)}</button>
            ${images.length > 1 ? '<button type="button" class="lb-nav lb-prev" aria-label="تصویر بعدی">‹</button><button type="button" class="lb-nav lb-next" aria-label="تصویر قبلی">›</button>' : ""}
            <img alt="">
            <div class="lb-count"></div>`;
        document.body.appendChild(dialog);

        const img = dialog.querySelector("img");
        const counter = dialog.querySelector(".lb-count");
        const show = () => {
            img.src = fileUrl(images[index].url);
            counter.textContent = `${fmt.number(index + 1)} از ${fmt.number(images.length)}`;
        };
        const move = (step) => { index = (index + step + images.length) % images.length; show(); };
        const close = () => { dialog.close(); dialog.remove(); };

        dialog.querySelector(".lb-close").addEventListener("click", close);
        dialog.querySelector(".lb-next")?.addEventListener("click", () => move(-1));
        dialog.querySelector(".lb-prev")?.addEventListener("click", () => move(1));
        dialog.addEventListener("click", (event) => { if (event.target === dialog) close(); });
        dialog.addEventListener("cancel", (event) => { event.preventDefault(); close(); });
        dialog.addEventListener("keydown", (event) => {
            if (event.key === "ArrowLeft") move(1);
            if (event.key === "ArrowRight") move(-1);
        });

        show();
        dialog.showModal();
    }

    // یک بار روی container قرار می‌گیرد و برای همهٔ کارت‌های داخلش کار می‌کند
    function bindLightbox(container) {
        container.addEventListener("click", (event) => {
            const thumb = event.target.closest("[data-gallery]");
            if (thumb) openLightbox(thumb.dataset.gallery, Number(thumb.dataset.index));
        });
    }

    window.MediaView = { portfolioCard, resumeCard, certificateCard, filesBlock, bindLightbox };
})();
