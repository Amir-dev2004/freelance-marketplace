/* رزومه‌ها و گواهینامه‌ها در پروفایل: متن، چند عکس، PDF یا ZIP (کنترل نهایی در Backend است) */

(async function () {
    const user = await ProfilePage.ready;
    if (user.is_admin) return;

    const { api, esc, icon, stateBox, skeletonRows, showMessage, hideMessage, onSubmit, busy, toast, confirmDialog, fmt } = App;
    const $ = (id) => document.getElementById(id);

    const MAX_FILES = 10;
    const LIMITS = { image: 5, pdf: 5, zip: 20 }; // مگابایت (فقط برای پیام سریع؛ سقف واقعی را سرور اعمال می‌کند)
    const ALLOWED = /\.(jpe?g|png|pdf|zip)$/i;

    function checkFile(file) {
        if (!ALLOWED.test(file.name)) return `فایل «${file.name}» مجاز نیست (فقط JPG، PNG، PDF یا ZIP).`;
        const kind = /\.zip$/i.test(file.name) ? "zip" : /\.pdf$/i.test(file.name) ? "pdf" : "image";
        if (file.size > LIMITS[kind] * 1024 * 1024) return `حجم «${file.name}» بیشتر از ${fmt.number(LIMITS[kind])} مگابایت است.`;
        return "";
    }

    $("newResume").innerHTML = `${icon("plus", 15)}<span>رزومهٔ جدید</span>`;
    $("newCertificate").innerHTML = `${icon("plus", 15)}<span>گواهینامهٔ جدید</span>`;

    /**
     * یک مدیر عمومی برای «رزومه» و «گواهینامه»: فرم، فهرست، ویرایش، حذف و آپلود چندفایلی.
     * هر نوع فقط فیلدهای خودش (read/fill/validate) را تعریف می‌کند.
     */
    function createManager(config) {
        const { kind, endpoint, listEl, formEl, messageEl, filesInput, existingEl, saveButton, textOf, card,
            emptyTitle, emptyText, emptyIcon, noun, deleteWarning, tab } = config;

        let items = [];
        let editingId = null;

        MediaView.bindLightbox(listEl);

        const render = () => {
            listEl.innerHTML = items.length
                ? items.map((item) => card(item, { editable: true })).join("")
                : stateBox(emptyTitle, emptyText, "", emptyIcon);
        };

        async function load() {
            listEl.innerHTML = skeletonRows(2);
            try {
                items = (await api.get(endpoint)).items;
                render();
            } catch (error) {
                listEl.innerHTML = "";
                showMessage(messageEl, error.message);
                formEl.hidden = false;
            }
        }

        function renderExisting(item) {
            existingEl.innerHTML = (item?.files || []).map((f) => `
                <div class="existing-file">
                    ${icon(f.type.startsWith("image/") ? "image" : f.type === "application/zip" ? "download" : "file", 15)}
                    <span>${esc(f.name)}</span><small>${fmt.size(f.size)}</small>
                    <button type="button" class="remove-file" data-remove-file="${f.id}" aria-label="حذف فایل ${esc(f.name)}">${icon("x", 14)}</button>
                </div>`).join("");
        }

        function open(item = null) {
            editingId = item ? item.id : null;
            formEl.reset();
            hideMessage(messageEl);
            config.fill(item);
            renderExisting(item);
            formEl.querySelector("h3").textContent = item ? `ویرایش ${noun}` : `${noun} جدید`;
            formEl.hidden = false;
            formEl.querySelector("input[type=text]").focus();
            if (item) formEl.scrollIntoView({ behavior: "smooth", block: "start" });
        }

        const close = () => { formEl.hidden = true; editingId = null; };

        config.newButton.addEventListener("click", () => open());
        config.cancelButton.addEventListener("click", close);

        listEl.addEventListener("click", async (event) => {
            const edit = event.target.closest(`[data-edit-${kind}]`);
            if (edit) return open(items.find((i) => i.id === Number(edit.dataset[`edit${kind[0].toUpperCase()}${kind.slice(1)}`])));

            const remove = event.target.closest(`[data-delete-${kind}]`);
            if (!remove) return;
            const id = Number(remove.dataset[`delete${kind[0].toUpperCase()}${kind.slice(1)}`]);
            if (!(await confirmDialog(deleteWarning, { title: `حذف ${noun}`, confirmText: "حذف", danger: true }))) return;

            remove.disabled = true;
            try {
                toast((await api.del(`${endpoint}/${id}`)).message);
                if (editingId === id) close();
                load();
            } catch (error) {
                remove.disabled = false;
                toast(error.message, "error");
            }
        });

        // حذف یکی از فایل‌های موجود داخل فرم ویرایش
        existingEl.addEventListener("click", async (event) => {
            const button = event.target.closest("[data-remove-file]");
            if (!button || editingId === null) return;
            button.disabled = true;
            try {
                const data = await api.del(`${endpoint}/${editingId}/files/${button.dataset.removeFile}`);
                items = items.map((i) => (i.id === editingId ? data.item : i));
                renderExisting(data.item);
                render();
            } catch (error) {
                button.disabled = false;
                showMessage(messageEl, error.message);
            }
        });

        onSubmit(formEl, async () => {
            hideMessage(messageEl);

            const problem = config.validate();
            if (problem) return showMessage(messageEl, problem);

            const files = [...filesInput.files];
            const existing = editingId === null ? 0 : items.find((i) => i.id === editingId).files.length;
            if (existing + files.length > MAX_FILES) return showMessage(messageEl, `حداکثر ${fmt.number(MAX_FILES)} فایل می‌توانی داشته باشی.`);
            for (const file of files) {
                const bad = checkFile(file);
                if (bad) return showMessage(messageEl, bad);
            }

            const payload = config.read();
            if (!textOf(payload) && existing + files.length === 0) {
                return showMessage(messageEl, `${noun} را به‌صورت متن بنویس یا حداقل یک فایل انتخاب کن.`);
            }

            busy(saveButton, true, "در حال ذخیره...");
            const failures = [];
            let uploaded = 0;
            let createdNow = false;
            let itemId = editingId;

            try {
                const saved = editingId === null ? await api.post(endpoint, payload) : await api.put(`${endpoint}/${editingId}`, payload);
                itemId = saved.item.id;
                createdNow = editingId === null;

                for (const [index, file] of files.entries()) {
                    saveButton.textContent = `آپلود فایل ${fmt.number(index + 1)} از ${fmt.number(files.length)}...`;
                    try {
                        await api.upload(`${endpoint}/${itemId}/files`, file);
                        uploaded += 1;
                    } catch (error) {
                        failures.push(`${file.name}: ${error.message}`);
                    }
                }

                // رکوردِ تازه‌ساخته‌شده‌ای که نه متن دارد و نه هیچ فایلی آپلود شده، نگه داشته نمی‌شود
                if (createdNow && !textOf(payload) && uploaded === 0) {
                    try { await api.del(`${endpoint}/${itemId}`); } catch { /* ignore */ }
                    return showMessage(messageEl, `آپلود فایل‌ها ناموفق بود: ${failures.join(" | ")}`);
                }

                await load();
                if (failures.length) {
                    open(items.find((i) => i.id === itemId));
                    showMessage(messageEl, `ذخیره شد، اما این فایل‌ها آپلود نشدند: ${failures.join(" | ")}`);
                } else {
                    toast(saved.message);
                    close();
                }
            } catch (error) {
                showMessage(messageEl, error.message);
            } finally {
                busy(saveButton, false);
            }
        });

        let loaded = false;
        const onTab = (name) => { if (name === tab && !loaded) { loaded = true; load(); } };
        document.addEventListener("profile:tab", (event) => onTab(event.detail.name));
        onTab(location.hash.replace("#", ""));
    }

    // ---------- رزومه ----------
    createManager({
        kind: "resume", tab: "resumes", noun: "رزومه", endpoint: "/resumes",
        listEl: $("resumeList"), formEl: $("resumeForm"), messageEl: $("resumeMessage"),
        filesInput: $("rsFiles"), existingEl: $("rsExisting"), saveButton: $("rsSave"),
        newButton: $("newResume"), cancelButton: $("rsCancel"),
        card: MediaView.resumeCard, textOf: (p) => p.content,
        emptyTitle: "هنوز رزومه‌ای ثبت نکرده‌ای", emptyText: "رزومه‌ات را بنویس یا فایلش را آپلود کن.", emptyIcon: "file",
        deleteWarning: "رزومه و همهٔ فایل‌هایش برای همیشه حذف می‌شود.",
        fill: (item) => {
            $("rsTitle").value = item?.title || "";
            $("rsContent").value = item?.content || "";
            $("rsPublic").checked = item ? item.is_public : true;
        },
        validate: () => ($("rsTitle").value.trim() ? "" : "عنوان رزومه را وارد کن."),
        read: () => ({ title: $("rsTitle").value.trim(), content: $("rsContent").value, is_public: $("rsPublic").checked }),
    });

    // ---------- گواهینامه ----------
    createManager({
        kind: "certificate", tab: "certificates", noun: "گواهینامه", endpoint: "/certificates",
        listEl: $("certificateList"), formEl: $("certificateForm"), messageEl: $("certificateMessage"),
        filesInput: $("ctFiles"), existingEl: $("ctExisting"), saveButton: $("ctSave"),
        newButton: $("newCertificate"), cancelButton: $("ctCancel"),
        card: MediaView.certificateCard, textOf: (p) => p.description,
        emptyTitle: "هنوز گواهینامه‌ای ثبت نکرده‌ای", emptyText: "گواهینامه‌ات را بنویس یا فایل (عکس، PDF، ZIP) آپلود کن.", emptyIcon: "award",
        deleteWarning: "گواهینامه و همهٔ فایل‌هایش برای همیشه حذف می‌شود.",
        fill: (item) => {
            $("ctTitle").value = item?.title || "";
            $("ctIssuer").value = item?.issuer || "";
            $("ctIssue").value = item?.issue_date ? String(item.issue_date).slice(0, 10) : "";
            $("ctExpiry").value = item?.expiry_date ? String(item.expiry_date).slice(0, 10) : "";
            $("ctDescription").value = item?.description || "";
            $("ctPublic").checked = item ? item.is_public : true;
        },
        validate: () => {
            if (!$("ctTitle").value.trim()) return "عنوان گواهینامه را وارد کن.";
            if ($("ctIssue").value && $("ctExpiry").value && $("ctExpiry").value < $("ctIssue").value) return "تاریخ انقضا نمی‌تواند قبل از تاریخ دریافت باشد.";
            return "";
        },
        read: () => ({
            title: $("ctTitle").value.trim(),
            issuer: $("ctIssuer").value,
            issue_date: $("ctIssue").value || null,
            expiry_date: $("ctExpiry").value || null,
            description: $("ctDescription").value,
            is_public: $("ctPublic").checked,
        }),
    });
})();
