/* فهرست پروژه‌های باز: جست‌وجو، فیلتر پیشرفته و مرتب‌سازی (همه در Backend و SQL انجام می‌شوند) */

(async function () {
    const { api, esc, fmt, priceHTML, pricingLabel, tagsHTML, stateBox, skeletonRows, icon, renderPagination,
        bindMoney, readNumber, toast, showMessage, hideMessage, deleteProject } = App;

    const user = await App.initPage({ active: "projects" });

    const $ = (id) => document.getElementById(id);
    const searchInput = $("searchInput");
    const filterToggle = $("filterToggle");
    const filterPanel = $("filterPanel");
    const filterCount = $("filterCount");
    const listEl = $("projectList");
    const paginationEl = $("pagination");
    const sortSelect = $("sortSelect");
    const messageEl = $("filterMessage");
    const numberInputs = ["minBudget", "maxBudget", "maxDays", "minHours", "maxHours"].map($);

    $("filterIcon").innerHTML = icon("filter", 16);
    numberInputs.forEach(bindMoney);

    let categories = [];
    let skills = [];
    let page = 1;

    // ---------- خواندن و نوشتن وضعیت فیلترها ----------

    const radioValue = () => document.querySelector('input[name="pricing"]:checked').value;
    const checkedIds = (container) => [...container.querySelectorAll("input:checked")].map((el) => Number(el.value));
    const numberOrNull = (input) => { const n = readNumber(input); return Number.isNaN(n) ? null : n; };

    function readFilters() {
        const allCategories = $("categoryChoices").querySelectorAll("input").length;
        let categoryIds = checkedIds($("categoryChoices"));
        if (categoryIds.length === allCategories) categoryIds = []; // همه انتخاب شده = بدون فیلتر

        const pricing = radioValue();
        return {
            search: searchInput.value.trim(),
            pricing,
            minBudget: pricing ? numberOrNull($("minBudget")) : null,
            maxBudget: pricing ? numberOrNull($("maxBudget")) : null,
            maxDays: numberOrNull($("maxDays")),
            minHours: pricing === "Hourly" ? numberOrNull($("minHours")) : null,
            maxHours: pricing === "Hourly" ? numberOrNull($("maxHours")) : null,
            categoryIds,
            skillIds: checkedIds($("skillChoices")),
            sort: sortSelect.value,
        };
    }

    function activeFilterCount(f) {
        return [
            f.pricing,
            f.minBudget !== null || f.maxBudget !== null,
            f.maxDays !== null,
            f.minHours !== null || f.maxHours !== null,
            f.categoryIds.length,
            f.skillIds.length,
        ].filter(Boolean).length;
    }

    function toParams(f, pageNumber) {
        const params = new URLSearchParams({ page: pageNumber, page_size: 10, sort: f.sort });
        if (f.search) params.set("search", f.search);
        if (f.pricing) params.set("pricing_type", f.pricing);
        if (f.minBudget !== null) params.set("min_budget", f.minBudget);
        if (f.maxBudget !== null) params.set("max_budget", f.maxBudget);
        if (f.maxDays !== null) params.set("max_delivery_days", f.maxDays);
        if (f.minHours !== null) params.set("min_hours", f.minHours);
        if (f.maxHours !== null) params.set("max_hours", f.maxHours);
        f.categoryIds.forEach((id) => params.append("category_ids", id));
        f.skillIds.forEach((id) => params.append("skill_ids", id));
        return params;
    }

    // فیلترها در آدرس صفحه ذخیره می‌شوند تا بعد از بازگشت از جزئیات پروژه حفظ شوند
    function writeToUrl(params) {
        history.replaceState(null, "", `${location.pathname}?${params}`);
    }

    function restoreFromUrl() {
        const q = new URLSearchParams(location.search);
        searchInput.value = q.get("search") || "";
        sortSelect.value = q.get("sort") || "newest";
        page = Math.max(1, Number(q.get("page")) || 1);

        const pricing = q.get("pricing_type") || "";
        const radio = document.querySelector(`input[name="pricing"][value="${pricing}"]`);
        if (radio) radio.checked = true;

        const setNumber = (id, key) => { if (q.get(key)) $(id).value = Number(q.get(key)).toLocaleString("en-US"); };
        setNumber("minBudget", "min_budget"); setNumber("maxBudget", "max_budget");
        setNumber("maxDays", "max_delivery_days");
        setNumber("minHours", "min_hours"); setNumber("maxHours", "max_hours");

        const mark = (container, values) => container.querySelectorAll("input").forEach((el) => { el.checked = values.includes(el.value); });
        mark($("categoryChoices"), q.getAll("category_ids"));
        mark($("skillChoices"), q.getAll("skill_ids"));
    }

    // ---------- به‌روزرسانی ظاهر پنل ----------

    function syncPanelState() {
        const pricing = radioValue();
        const hourly = pricing === "Hourly";

        ["minBudget", "maxBudget"].forEach((id) => { $(id).disabled = !pricing; });
        ["minHours", "maxHours"].forEach((id) => { $(id).disabled = !hourly; });

        $("budgetUnit").textContent = hourly ? "(تومان در ساعت)" : pricing ? "(تومان)" : "";
        $("budgetHint").hidden = Boolean(pricing);
        $("hoursHint").hidden = hourly;

        const days = numberOrNull($("maxDays"));
        $("deliveryQuick").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.days) === days)));

        const total = $("categoryChoices").querySelectorAll("input").length;
        $("allCategories").checked = total > 0 && checkedIds($("categoryChoices")).length === total;
    }

    function updateFilterBadge(count) {
        filterCount.hidden = count === 0;
        filterCount.textContent = fmt.number(count);
        filterToggle.classList.toggle("has-filters", count > 0);
    }

    function setPanelOpen(open) {
        filterPanel.hidden = !open;
        filterToggle.setAttribute("aria-expanded", String(open));
    }

    function renderChoices(container, items, labelField, name) {
        container.innerHTML = items.length
            ? items.map((item) => `
                <label class="choice"><input type="checkbox" name="${name}" value="${item.id}"><span>${esc(item[labelField])}</span></label>`).join("")
            : '<span class="field-hint">موردی تعریف نشده است.</span>';
    }

    // ---------- کارت پروژه ----------

    function ownerActions(p) {
        const edit = p.can_edit
            ? `<a class="icon-btn" href="project-form.html?id=${p.id}" aria-label="ویرایش پروژه" title="ویرایش پروژه">${icon("edit", 16)}</a>` : "";
        return `<div class="owner-actions">${edit}
            <button type="button" class="icon-btn danger" data-delete="${p.id}" data-proposals="${p.proposal_count}" aria-label="حذف پروژه" title="حذف پروژه">${icon("trash", 16)}</button></div>`;
    }

    function projectRow(p) {
        const canSave = !user.is_admin && !p.is_owner;
        const deadline = p.deadline ? `مهلت: ${fmt.date(p.deadline)}` : "بدون مهلت مشخص";
        const hours = p.pricing_type === "Hourly" && p.estimated_hours ? `<span class="meta-line">${icon("clock", 14)}${fmt.number(p.estimated_hours)} ساعت تخمینی</span>` : "";

        return `
            <article class="project-row">
                <div>
                    <h3><a class="stretched-link" href="project-details.html?id=${p.id}">${esc(p.title)}</a></h3>
                    <p class="excerpt">${esc(p.description)}</p>
                    <div class="tags">${tagsHTML(p.categories, "title", "category")}${tagsHTML(p.skills, "name")}</div>
                </div>
                <div class="project-side">
                    ${priceHTML(p.budget, p.pricing_type)}
                    <span class="pill">${pricingLabel(p.pricing_type)}</span>
                    ${hours}
                    <span class="meta-line">${icon("calendar", 14)}${deadline}</span>
                    <span class="meta-line">${icon("inbox", 14)}${fmt.number(p.proposal_count)} پیشنهاد</span>
                </div>
                ${canSave ? saveButton(p) : ""}${p.is_owner ? ownerActions(p) : ""}
            </article>`;
    }

    function saveButton(p) {
        return `<button type="button" class="save-btn ${p.is_saved ? "is-saved" : ""}" data-save="${p.id}" aria-pressed="${p.is_saved}"
                    aria-label="${p.is_saved ? "حذف از ذخیره‌شده‌ها" : "ذخیره پروژه"}" title="${p.is_saved ? "حذف از ذخیره‌شده‌ها" : "ذخیره پروژه"}">${icon("heart", 18)}</button>`;
    }

    // ---------- بارگذاری نتایج ----------

    let requestId = 0;

    async function load() {
        const filters = readFilters();
        const params = toParams(filters, page);
        const current = ++requestId;

        updateFilterBadge(activeFilterCount(filters));
        writeToUrl(params);
        $("sortNote").hidden = !(!filters.pricing && (filters.sort === "cheapest" || filters.sort === "expensive"));
        hideMessage(messageEl);

        // هنگام تایپ، فهرست قبلی تا رسیدن نتیجه (کم‌رنگ) می‌ماند تا صفحه نپرد
        const hasRows = listEl.querySelector(".project-row") !== null;
        listEl.setAttribute("aria-busy", "true");
        listEl.classList.toggle("is-loading", hasRows);
        if (!hasRows) listEl.innerHTML = skeletonRows(4);
        paginationEl.innerHTML = "";

        try {
            const data = await api.get(`/projects?${params}`);
            if (current !== requestId) return; // پاسخ قدیمی نادیده گرفته می‌شود
            listEl.classList.remove("is-loading");
            listEl.removeAttribute("aria-busy");

            $("resultCount").textContent = `${fmt.number(data.total)} پروژه`;

            if (!data.items.length) {
                const filtered = filters.search || activeFilterCount(filters) > 0;
                listEl.innerHTML = filtered
                    ? stateBox("پروژه‌ای با این مشخصات پیدا نشد", "عبارت جست‌وجو یا فیلترها را تغییر بده.", '<button type="button" class="btn btn-secondary" data-clear>پاک کردن جست‌وجو و فیلترها</button>', "search")
                    : stateBox("هنوز پروژهٔ بازی ثبت نشده", "اولین پروژه را خودت ثبت کن.", user.is_admin ? "" : '<a class="btn btn-primary" href="project-form.html">ثبت پروژه</a>');
                return;
            }

            listEl.innerHTML = data.items.map(projectRow).join("");
            renderPagination(paginationEl, data, (next) => { page = next; load(); window.scrollTo({ top: 0, behavior: "smooth" }); });
        } catch (error) {
            if (current !== requestId) return;
            listEl.classList.remove("is-loading");
            listEl.removeAttribute("aria-busy");
            $("resultCount").textContent = "";
            listEl.innerHTML = "";
            if (error.status === 400 || error.status === 422) {
                setPanelOpen(true);
                showMessage(messageEl, error.message, "error");
                listEl.innerHTML = stateBox("فیلترها معتبر نیستند", error.message, "", "filter");
            } else {
                listEl.innerHTML = stateBox("دریافت پروژه‌ها ممکن نشد", error.message, "", "inbox");
            }
        }
    }

    function applyAll() { page = 1; load(); }

    function clearAll() {
        searchInput.value = "";
        document.querySelector('input[name="pricing"][value=""]').checked = true;
        numberInputs.forEach((input) => { input.value = ""; });
        document.querySelectorAll("#categoryChoices input, #skillChoices input").forEach((el) => { el.checked = false; });
        syncPanelState();
        applyAll();
    }

    // ---------- رویدادها ----------

    // جست‌وجوی زنده: ۳۰۰ میلی‌ثانیه بعد از آخرین تایپ (و فوراً با Enter)
    let searchTimer;
    searchInput.addEventListener("input", (event) => {
        if (event.isComposing) return;
        clearTimeout(searchTimer);
        searchTimer = setTimeout(applyAll, 300);
    });
    $("searchForm").addEventListener("submit", (event) => { event.preventDefault(); clearTimeout(searchTimer); applyAll(); });
    filterToggle.addEventListener("click", () => setPanelOpen(filterPanel.hidden));
    $("applyFilters").addEventListener("click", applyAll);
    $("clearFilters").addEventListener("click", clearAll);
    sortSelect.addEventListener("change", applyAll);

    document.querySelectorAll('input[name="pricing"]').forEach((el) => el.addEventListener("change", syncPanelState));
    $("maxDays").addEventListener("input", syncPanelState);
    $("deliveryQuick").addEventListener("click", (event) => {
        const button = event.target.closest("button[data-days]");
        if (!button) return;
        const same = numberOrNull($("maxDays")) === Number(button.dataset.days);
        $("maxDays").value = same ? "" : button.dataset.days;
        syncPanelState();
    });

    $("allCategories").addEventListener("change", (event) => {
        $("categoryChoices").querySelectorAll("input").forEach((el) => { el.checked = event.target.checked; });
    });
    $("categoryChoices").addEventListener("change", syncPanelState);

    listEl.addEventListener("click", async (event) => {
        if (event.target.closest("[data-clear]")) return clearAll();

        const del = event.target.closest("[data-delete]");
        if (del) {
            del.disabled = true;
            try {
                const done = await deleteProject(del.dataset.delete, Number(del.dataset.proposals));
                if (done) { toast("پروژه حذف شد."); load(); return; }
            } catch (error) {
                toast(error.message, "error");
            }
            del.disabled = false;
            return;
        }

        const button = event.target.closest("[data-save]");
        if (!button) return;

        const wasSaved = button.getAttribute("aria-pressed") === "true";
        button.disabled = true;
        try {
            await (wasSaved ? api.del(`/projects/${button.dataset.save}/save`) : api.post(`/projects/${button.dataset.save}/save`));
            button.classList.toggle("is-saved", !wasSaved);
            button.setAttribute("aria-pressed", String(!wasSaved));
            const label = wasSaved ? "ذخیره پروژه" : "حذف از ذخیره‌شده‌ها";
            button.setAttribute("aria-label", label);
            button.title = label;
            toast(wasSaved ? "از ذخیره‌شده‌ها حذف شد." : "پروژه ذخیره شد.");
        } catch (error) {
            toast(error.message, "error");
        } finally {
            button.disabled = false;
        }
    });

    // ---------- پیشنهاد خودکار (Autocomplete) ----------

    const suggestList = $("suggestList");
    let suggestions = [];
    let activeIndex = -1;
    let suggestToken = 0;

    function closeSuggestions() {
        suggestList.hidden = true;
        suggestList.innerHTML = "";
        suggestions = [];
        activeIndex = -1;
        searchInput.setAttribute("aria-expanded", "false");
        searchInput.removeAttribute("aria-activedescendant");
    }

    function highlight(title, term) {
        const at = title.toLowerCase().indexOf(term.toLowerCase());
        if (at < 0) return esc(title);
        return `${esc(title.slice(0, at))}<mark>${esc(title.slice(at, at + term.length))}</mark>${esc(title.slice(at + term.length))}`;
    }

    function setActive(index) {
        activeIndex = index;
        suggestList.querySelectorAll("li").forEach((li, i) => li.setAttribute("aria-selected", String(i === index)));
        if (index >= 0) searchInput.setAttribute("aria-activedescendant", `suggest-${index}`);
        else searchInput.removeAttribute("aria-activedescendant");
    }

    function chooseSuggestion(index) {
        const picked = suggestions[index];
        if (!picked) return;
        searchInput.value = picked.title;
        closeSuggestions();
        clearTimeout(searchTimer);
        applyAll();
    }

    async function loadSuggestions() {
        const term = searchInput.value.trim();
        if (term.length < 2) return closeSuggestions();

        const token = ++suggestToken;
        try {
            const data = await api.get(`/projects/suggestions?q=${encodeURIComponent(term)}`);
            if (token !== suggestToken || searchInput.value.trim() !== term) return; // پاسخ قدیمی
            suggestions = data.items;
            if (!suggestions.length) return closeSuggestions();

            suggestList.innerHTML = suggestions.map((item, i) =>
                `<li role="option" id="suggest-${i}" data-index="${i}" aria-selected="false">${icon("search", 14)}<span>${highlight(item.title, term)}</span></li>`
            ).join("");
            suggestList.hidden = false;
            searchInput.setAttribute("aria-expanded", "true");
            activeIndex = -1;
        } catch { closeSuggestions(); }
    }

    const debouncedSuggest = App.debounce(loadSuggestions, 200);
    searchInput.addEventListener("input", (event) => { if (!event.isComposing) debouncedSuggest(); });

    searchInput.addEventListener("keydown", (event) => {
        if (suggestList.hidden) return;
        if (event.key === "ArrowDown") { event.preventDefault(); setActive((activeIndex + 1) % suggestions.length); }
        else if (event.key === "ArrowUp") { event.preventDefault(); setActive((activeIndex - 1 + suggestions.length) % suggestions.length); }
        else if (event.key === "Enter" && activeIndex >= 0) { event.preventDefault(); chooseSuggestion(activeIndex); }
        else if (event.key === "Escape") { closeSuggestions(); }
    });
    // mousedown (نه click) تا قبل از blur ورودی انتخاب شود
    suggestList.addEventListener("mousedown", (event) => {
        const li = event.target.closest("li[data-index]");
        if (li) { event.preventDefault(); chooseSuggestion(Number(li.dataset.index)); }
    });
    searchInput.addEventListener("blur", () => setTimeout(closeSuggestions, 120));
    $("searchForm").addEventListener("submit", closeSuggestions);

    // ---------- شروع ----------

    try {
        [categories, skills] = await Promise.all([api.get("/categories"), api.get("/skills")]);
    } catch { /* فهرست پروژه‌ها بدون فیلتر دسته و مهارت هم کار می‌کند */ }

    renderChoices($("categoryChoices"), categories, "title", "category");
    renderChoices($("skillChoices"), skills, "name", "skill");
    restoreFromUrl();
    syncPanelState();

    const startFilters = readFilters();
    if (activeFilterCount(startFilters) > 0) setPanelOpen(true);
    load();
})();
