/* ثبت و ویرایش پروژه (یک فرم برای هر دو حالت) */

(async function () {
    const { api, esc, showMessage, hideMessage, onSubmit, busy, setFieldError, clearFieldErrors, bindMoney, readNumber, flash } = App;

    await App.initPage({ active: "my-projects", regularOnly: true });

    const projectId = App.queryParam("id");
    const editing = Boolean(projectId);

    const form = document.getElementById("projectForm");
    const messageEl = document.getElementById("formMessage");
    const titleInput = document.getElementById("title");
    const descriptionInput = document.getElementById("description");
    const budgetInput = document.getElementById("budget");
    const deadlineInput = document.getElementById("deadline");
    const hoursInput = document.getElementById("estimatedHours");
    const actionsEl = document.getElementById("formActions");

    let currentStatus = "Draft";

    // ---------- اجزای فرم ----------

    const pricingType = () => form.querySelector('input[name="pricing"]:checked').value;

    function updatePricingLabels() {
        const hourly = pricingType() === "Hourly";
        document.getElementById("budgetLabel").textContent = hourly ? "نرخ ساعتی (تومان)" : "بودجهٔ کل (تومان)";
        document.getElementById("budgetSuffix").textContent = hourly ? "در ساعت" : "تومان";
        document.getElementById("hoursField").hidden = !hourly;
    }

    function renderChoices(container, items, name, labelField, checkedIds = []) {
        container.innerHTML = items.length
            ? items.map((item) => `
                <label class="choice">
                    <input type="checkbox" name="${name}" value="${item.id}" ${checkedIds.includes(item.id) ? "checked" : ""}>
                    <span>${esc(item[labelField])}</span>
                </label>`).join("")
            : '<span class="field-hint">موردی تعریف نشده است.</span>';
    }

    const selected = (name) => [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((el) => Number(el.value));

    function renderActions() {
        if (editing && currentStatus === "Open") {
            actionsEl.innerHTML = '<button type="submit" class="btn btn-primary" data-status="Open">ذخیره تغییرات</button>';
        } else {
            actionsEl.innerHTML = `
                <button type="submit" class="btn btn-secondary" data-status="Draft">ذخیره پیش‌نویس</button>
                <button type="submit" class="btn btn-primary" data-status="Open">انتشار پروژه</button>`;
        }
    }

    // ---------- بارگذاری ----------

    try {
        const [categories, skills, project] = await Promise.all([
            api.get("/categories"),
            api.get("/skills"),
            editing ? api.get(`/projects/${projectId}`) : Promise.resolve(null),
        ]);

        if (project) {
            if (!project.is_owner || !project.can_edit) {
                showMessage(messageEl, !project.is_owner
                    ? "این پروژه متعلق به تو نیست."
                    : "این پروژه در وضعیت فعلی قابل ویرایش نیست (بعد از دریافت پیشنهاد یا شروع کار، ویرایش بسته می‌شود).");
                return;
            }
            currentStatus = project.status;
            document.getElementById("formTitle").textContent = "ویرایش پروژه";
            titleInput.value = project.title;
            descriptionInput.value = project.description;
            budgetInput.value = Number(project.budget).toLocaleString("en-US");
            deadlineInput.value = project.deadline ? String(project.deadline).slice(0, 10) : "";
            hoursInput.value = project.estimated_hours ? String(project.estimated_hours) : "";
            form.querySelector(`input[name="pricing"][value="${project.pricing_type}"]`).checked = true;
        }

        renderChoices(document.getElementById("categories"), categories, "category", "title", project ? project.categories.map((c) => c.id) : []);
        renderChoices(document.getElementById("skills"), skills, "skill", "name", project ? project.skills.map((s) => s.id) : []);
        renderActions();
        updatePricingLabels();
        form.hidden = false;
    } catch (error) {
        showMessage(messageEl, error.message);
        return;
    }

    deadlineInput.min = new Date().toISOString().slice(0, 10);
    bindMoney(budgetInput);
    bindMoney(hoursInput);
    form.querySelectorAll('input[name="pricing"]').forEach((el) => el.addEventListener("change", updatePricingLabels));

    const counter = document.getElementById("titleCounter");
    const updateCounter = () => { counter.textContent = `${titleInput.value.length.toLocaleString("fa-IR")} / ${(50).toLocaleString("fa-IR")}`; };
    titleInput.addEventListener("input", updateCounter);
    updateCounter();

    // ---------- ذخیره ----------

    onSubmit(form, async (event) => {
        const submitter = event.submitter || actionsEl.querySelector("button");
        const status = submitter.dataset.status;
        const publishing = status === "Open";

        clearFieldErrors(form);
        hideMessage(messageEl);

        const budget = readNumber(budgetInput);
        const categoryIds = selected("category");
        const skillIds = selected("skill");
        let valid = true;
        let firstInvalid = null;
        const fail = (input, text) => { setFieldError(input, text); valid = false; firstInvalid ||= input; };

        if (!titleInput.value.trim()) fail(titleInput, "عنوان پروژه را وارد کن.");
        if (!descriptionInput.value.trim()) fail(descriptionInput, "توضیحات پروژه را وارد کن.");
        if (!(budget > 0)) fail(budgetInput, "مبلغ باید یک عدد صحیح و بزرگ‌تر از صفر باشد.");
        if (budget > 2000000000) fail(budgetInput, "مبلغ از حد مجاز بیشتر است.");
        if (deadlineInput.value && deadlineInput.value < deadlineInput.min) fail(deadlineInput, "مهلت تحویل نمی‌تواند در گذشته باشد.");

        const hours = readNumber(hoursInput);
        const sendHours = pricingType() === "Hourly" && hoursInput.value.trim() !== "";
        if (sendHours && !(hours > 0)) fail(hoursInput, "ساعات تخمینی باید یک عدد مثبت باشد.");

        if (publishing && (!categoryIds.length || !skillIds.length)) {
            showMessage(messageEl, "برای انتشار پروژه، حداقل یک دسته‌بندی و یک مهارت انتخاب کن.");
            valid = false;
        }
        if (!valid) { firstInvalid?.focus(); return; }

        const buttons = [...actionsEl.querySelectorAll("button")];
        buttons.forEach((b) => (b.disabled = true));
        busy(submitter, true, "در حال ذخیره...");

        const payload = {
            title: titleInput.value.trim(),
            description: descriptionInput.value.trim(),
            pricing_type: pricingType(),
            budget,
            deadline: deadlineInput.value || null,
            estimated_hours: sendHours ? hours : null,
            status,
            category_ids: categoryIds,
            skill_ids: skillIds,
        };

        try {
            const data = editing
                ? await api.put(`/projects/${projectId}`, payload)
                : await api.post("/projects", payload);
            flash(data.message);
            location.href = "my-projects.html";
        } catch (error) {
            busy(submitter, false);
            buttons.forEach((b) => (b.disabled = false));
            showMessage(messageEl, error.message);
        }
    });
})();
