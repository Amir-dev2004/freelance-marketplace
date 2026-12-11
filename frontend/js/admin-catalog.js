/* مدیریت دسته‌بندی‌ها و مهارت‌ها (فقط Admin): افزودن، ویرایش و حذف */

(async function () {
    const { api, esc, fmt, icon, stateBox, skeletonRows, showMessage, hideMessage, confirmDialog, toast, busy } = App;

    await App.initPage({ active: "admin-catalog", adminOnly: true });

    const messageEl = document.getElementById("pageMessage");

    const KINDS = {
        categories: { singular: "دسته‌بندی", usage: (i) => `${fmt.number(i.usage_projects)} پروژه` },
        skills: { singular: "مهارت", usage: (i) => `${fmt.number(i.usage_projects)} پروژه · ${fmt.number(i.usage_users)} پروفایل` },
    };
    const data = { categories: [], skills: [] };
    const editing = { categories: null, skills: null };

    function render(kind) {
        const box = document.getElementById(`list-${kind}`);
        const items = data[kind];

        if (!items.length) {
            box.innerHTML = stateBox(`هنوز ${KINDS[kind].singular}ی ثبت نشده`, "از فرم بالا اولین مورد را اضافه کن.", "", "inbox");
            return;
        }

        box.innerHTML = items.map((item) => {
            const used = item.usage_projects + item.usage_users > 0;
            if (editing[kind] === item.id) {
                return `
                    <div class="catalog-row editing" data-id="${item.id}">
                        <input class="input" type="text" value="${esc(item.name)}" maxlength="100" aria-label="نام ${KINDS[kind].singular}" data-edit-input>
                        <button type="button" class="btn btn-primary btn-sm" data-save="${item.id}">ذخیره</button>
                        <button type="button" class="btn btn-secondary btn-sm" data-cancel>انصراف</button>
                    </div>`;
            }
            return `
                <div class="catalog-row" data-id="${item.id}">
                    <div class="catalog-name"><strong>${esc(item.name)}</strong><span class="meta-line">${used ? KINDS[kind].usage(item) : "استفاده نشده"}</span></div>
                    <div class="item-actions">
                        <button type="button" class="btn btn-secondary btn-sm" data-edit="${item.id}">${icon("edit", 15)}<span>ویرایش</span></button>
                        <button type="button" class="btn btn-danger btn-sm" data-delete="${item.id}">${icon("trash", 15)}<span>حذف</span></button>
                    </div>
                </div>`;
        }).join("");

        const input = box.querySelector("[data-edit-input]");
        if (input) { input.focus(); input.select(); }
    }

    async function load(kind) {
        document.getElementById(`list-${kind}`).innerHTML = skeletonRows(2);
        try {
            data[kind] = (await api.get(`/admin/${kind}`)).items;
            render(kind);
        } catch (error) {
            document.getElementById(`list-${kind}`).innerHTML = "";
            showMessage(messageEl, error.message);
        }
    }

    // ---------- افزودن ----------
    document.querySelectorAll(".add-row").forEach((form) => {
        const kind = form.dataset.kind;
        let running = false;
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            if (running) return;
            hideMessage(messageEl);

            const input = form.querySelector("input");
            const name = input.value.trim();
            if (!name) return showMessage(messageEl, `نام ${KINDS[kind].singular} را وارد کن.`);

            running = true;
            const button = form.querySelector("button");
            busy(button, true, "در حال افزودن...");
            try {
                const result = await api.post(`/admin/${kind}`, { name });
                toast(result.message);
                input.value = "";
                await load(kind);
            } catch (error) {
                showMessage(messageEl, error.message);
            } finally {
                busy(button, false);
                running = false;
            }
        });
    });

    // ---------- ویرایش و حذف ----------
    Object.keys(KINDS).forEach((kind) => {
        const box = document.getElementById(`list-${kind}`);

        async function save(id) {
            const input = box.querySelector("[data-edit-input]");
            const name = input.value.trim();
            if (!name) return showMessage(messageEl, "نام نمی‌تواند خالی باشد.");
            hideMessage(messageEl);
            try {
                toast((await api.put(`/admin/${kind}/${id}`, { name })).message);
                editing[kind] = null;
                load(kind);
            } catch (error) {
                showMessage(messageEl, error.message);
            }
        }

        box.addEventListener("click", async (event) => {
            hideMessage(messageEl);
            const edit = event.target.closest("[data-edit]");
            if (edit) { editing[kind] = Number(edit.dataset.edit); return render(kind); }
            if (event.target.closest("[data-cancel]")) { editing[kind] = null; return render(kind); }

            const saveButton = event.target.closest("[data-save]");
            if (saveButton) return save(Number(saveButton.dataset.save));

            const del = event.target.closest("[data-delete]");
            if (!del) return;

            const item = data[kind].find((i) => i.id === Number(del.dataset.delete));
            const used = item.usage_projects + item.usage_users > 0;
            const message = used
                ? `«${item.name}» در ${KINDS[kind].usage(item)} استفاده شده است. با حذف، از همهٔ آن‌ها برداشته می‌شود. این کار قابل بازگشت نیست.`
                : `«${item.name}» برای همیشه حذف می‌شود.`;
            if (!(await confirmDialog(message, { title: `حذف ${KINDS[kind].singular}`, confirmText: "حذف", danger: true }))) return;

            del.disabled = true;
            try {
                toast((await api.del(`/admin/${kind}/${item.id}${used ? "?force=true" : ""}`)).message);
                load(kind);
            } catch (error) {
                del.disabled = false;
                showMessage(messageEl, error.message);
            }
        });

        box.addEventListener("keydown", (event) => {
            if (event.target.matches("[data-edit-input]")) {
                if (event.key === "Enter") { event.preventDefault(); save(editing[kind]); }
                if (event.key === "Escape") { editing[kind] = null; render(kind); }
            }
        });
    });

    // ---------- تب‌ها ----------
    const tabs = [...document.querySelectorAll('[role="tab"]')];
    function selectTab(kind) {
        tabs.forEach((tab) => {
            const active = tab.id === `tab-${kind}`;
            tab.setAttribute("aria-selected", String(active));
            tab.tabIndex = active ? 0 : -1;
            document.getElementById(tab.getAttribute("aria-controls")).hidden = !active;
        });
        history.replaceState(null, "", `#${kind}`);
        hideMessage(messageEl);
    }
    tabs.forEach((tab) => tab.addEventListener("click", () => selectTab(tab.id.replace("tab-", ""))));
    tabs.forEach((tab, index) => tab.addEventListener("keydown", (event) => {
        const step = { ArrowLeft: 1, ArrowRight: -1 }[event.key];
        if (!step) return;
        event.preventDefault();
        const next = tabs[(index + step + tabs.length) % tabs.length];
        selectTab(next.id.replace("tab-", ""));
        next.focus();
    }));

    selectTab(location.hash === "#skills" ? "skills" : "categories");
    load("categories");
    load("skills");
})();
