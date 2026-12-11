/* مدیریت نمونه‌کارها و گواهینامه‌ها در پروفایل (فقط مالک؛ کنترل اصلی دسترسی در Backend است) */

(async function () {
    const user = await ProfilePage.ready;
    if (user.is_admin) return;

    const { api, esc, icon, stateBox, skeletonRows, showMessage, hideMessage, onSubmit, busy, toast, confirmDialog } = App;
    const $ = (id) => document.getElementById(id);

    const MAX_FILE_MB = 5;          // فقط برای پیام سریع؛ سقف واقعی را سرور اعمال می‌کند
    const MAX_IMAGES = 6;
    const IMAGE_TYPES = ["image/jpeg", "image/png"];

    function checkFile(file, allowed) {
        if (!allowed.includes(file.type)) return `فایل «${file.name}» مجاز نیست (فقط JPG، PNG${allowed.length > 2 ? " یا PDF" : ""}).`;
        if (file.size > MAX_FILE_MB * 1024 * 1024) return `حجم «${file.name}» بیشتر از ${MAX_FILE_MB} مگابایت است.`;
        return "";
    }

    $("newPortfolio").innerHTML = `${icon("plus", 15)}<span>نمونه‌کار جدید</span>`;

    // =====================================================================
    // نمونه‌کارها
    // =====================================================================

    const portfolioList = $("portfolioList");
    const portfolioForm = $("portfolioForm");
    const portfolioMessage = $("portfolioMessage");
    let portfolio = [];
    let editingId = null;

    MediaView.bindLightbox(portfolioList);

    function renderPortfolio() {
        portfolioList.innerHTML = portfolio.length
            ? portfolio.map((item) => MediaView.portfolioCard(item, { editable: true })).join("")
            : stateBox("هنوز نمونه‌کاری ثبت نکرده‌ای", "کارهای قبلی‌ات را اضافه کن تا کارفرماها تخصصت را ببینند.", "", "image");
    }

    async function loadPortfolio() {
        portfolioList.innerHTML = skeletonRows(2);
        try {
            portfolio = (await api.get("/portfolio")).items;
            renderPortfolio();
        } catch (error) {
            portfolioList.innerHTML = "";
            showMessage(portfolioMessage, error.message);
            portfolioForm.hidden = false;
        }
    }

    function renderExistingImages(item) {
        const box = $("pfExisting");
        box.innerHTML = (item?.images || []).map((image) => `
            <div class="existing-image">
                <img src="${App.fileUrl(image.url)}" alt="${esc(image.name)}">
                <button type="button" class="remove-image" data-remove-image="${image.id}" aria-label="حذف تصویر ${esc(image.name)}">${icon("x", 14)}</button>
            </div>`).join("");
    }

    function openPortfolioForm(item = null) {
        editingId = item ? item.id : null;
        portfolioForm.reset();
        hideMessage(portfolioMessage);
        $("portfolioFormTitle").textContent = item ? "ویرایش نمونه‌کار" : "نمونه‌کار جدید";
        $("pfTitle").value = item?.title || "";
        $("pfDescription").value = item?.description || "";
        $("pfUrl").value = item?.url || "";
        $("pfPublic").checked = item ? item.is_public : true;
        renderExistingImages(item);
        portfolioForm.hidden = false;
        $("pfTitle").focus();
    }

    const closePortfolioForm = () => { portfolioForm.hidden = true; editingId = null; };

    $("newPortfolio").addEventListener("click", () => openPortfolioForm());
    $("pfCancel").addEventListener("click", closePortfolioForm);

    portfolioList.addEventListener("click", async (event) => {
        const edit = event.target.closest("[data-edit-portfolio]");
        if (edit) {
            openPortfolioForm(portfolio.find((p) => p.id === Number(edit.dataset.editPortfolio)));
            return portfolioForm.scrollIntoView({ behavior: "smooth", block: "start" });
        }

        const remove = event.target.closest("[data-delete-portfolio]");
        if (!remove) return;
        if (!(await confirmDialog("این نمونه‌کار و همهٔ تصاویرش برای همیشه حذف می‌شود.", { title: "حذف نمونه‌کار", confirmText: "حذف", danger: true }))) return;

        remove.disabled = true;
        try {
            toast((await api.del(`/portfolio/${remove.dataset.deletePortfolio}`)).message);
            if (editingId === Number(remove.dataset.deletePortfolio)) closePortfolioForm();
            loadPortfolio();
        } catch (error) {
            remove.disabled = false;
            toast(error.message, "error");
        }
    });

    // حذف تصویر داخل فرم ویرایش
    $("pfExisting").addEventListener("click", async (event) => {
        const button = event.target.closest("[data-remove-image]");
        if (!button || editingId === null) return;
        button.disabled = true;
        try {
            const data = await api.del(`/portfolio/${editingId}/images/${button.dataset.removeImage}`);
            portfolio = portfolio.map((p) => (p.id === editingId ? data.item : p));
            renderExistingImages(data.item);
            renderPortfolio();
        } catch (error) {
            button.disabled = false;
            showMessage(portfolioMessage, error.message);
        }
    });

    onSubmit(portfolioForm, async () => {
        hideMessage(portfolioMessage);

        const title = $("pfTitle").value.trim();
        if (!title) return showMessage(portfolioMessage, "عنوان نمونه‌کار را وارد کن.");

        const url = $("pfUrl").value.trim();
        if (url && !/^https?:\/\/\S+$/i.test(url)) return showMessage(portfolioMessage, "لینک باید با http:// یا https:// شروع شود.");

        const files = [...$("pfFiles").files];
        const existing = editingId === null ? 0 : portfolio.find((p) => p.id === editingId).images.length;
        if (existing + files.length > MAX_IMAGES) return showMessage(portfolioMessage, `هر نمونه‌کار حداکثر ${MAX_IMAGES} تصویر دارد.`);
        for (const file of files) {
            const problem = checkFile(file, IMAGE_TYPES);
            if (problem) return showMessage(portfolioMessage, problem);
        }

        const save = $("pfSave");
        busy(save, true, "در حال ذخیره...");
        const payload = { title, description: $("pfDescription").value, url: url || null, is_public: $("pfPublic").checked };
        const failures = [];

        try {
            const saved = editingId === null
                ? await api.post("/portfolio", payload)
                : await api.put(`/portfolio/${editingId}`, payload);
            const itemId = saved.item.id;

            for (const [index, file] of files.entries()) {
                save.textContent = `آپلود تصویر ${App.fmt.number(index + 1)} از ${App.fmt.number(files.length)}...`;
                try {
                    await api.upload(`/portfolio/${itemId}/images`, file);
                } catch (error) {
                    failures.push(`${file.name}: ${error.message}`);
                }
            }

            await loadPortfolio();
            if (failures.length) {
                // نمونه‌کار ذخیره شده؛ فقط بعضی تصاویر آپلود نشده‌اند
                openPortfolioForm(portfolio.find((p) => p.id === itemId));
                showMessage(portfolioMessage, `نمونه‌کار ذخیره شد، اما این تصاویر آپلود نشدند: ${failures.join(" | ")}`);
            } else {
                toast(saved.message);
                closePortfolioForm();
            }
        } catch (error) {
            showMessage(portfolioMessage, error.message);
        } finally {
            busy(save, false);
        }
    });

    // بارگذاری تنبل: فقط بار اول که تب باز می‌شود دریافت می‌شود
    let loaded = false;
    function onTab(name) {
        if (name === "portfolio" && !loaded) { loaded = true; loadPortfolio(); }
    }
    document.addEventListener("profile:tab", (event) => onTab(event.detail.name));
    onTab(location.hash.replace("#", ""));
})();
