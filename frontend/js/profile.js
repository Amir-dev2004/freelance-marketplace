/* پروفایل کاربر: تب‌ها، اطلاعات شخصی، مهارت‌ها و تغییر رمز عبور */

let resolveProfileReady;
window.ProfilePage = { ready: new Promise((resolve) => { resolveProfileReady = resolve; }) };

(async function () {
    const { api, esc, showMessage, hideMessage, onSubmit, busy, setFieldError, clearFieldErrors, toast } = App;

    const user = await App.initPage({ active: "profile" });
    resolveProfileReady(user);

    const $ = (id) => document.getElementById(id);
    const messageEl = $("formMessage");

    // ---------- تب‌ها ----------

    const allTabs = [...document.querySelectorAll('[role="tab"]')];
    // نمونه‌کار و گواهینامه فقط برای کاربران عادی است
    if (user.is_admin) {
        document.querySelectorAll("[data-regular]").forEach((tab) => {
            tab.remove();
            $(tab.getAttribute("aria-controls")).remove();
        });
        $("publicLink").remove();
    } else {
        $("publicLink").href = `user-profile.html?id=${user.id}`;
    }
    const tabs = allTabs.filter((tab) => tab.isConnected);
    const nameOf = (tab) => tab.id.replace("tab-", "");

    function selectTab(name, { focus = false } = {}) {
        const target = tabs.find((tab) => nameOf(tab) === name) || tabs[0];
        tabs.forEach((tab) => {
            const active = tab === target;
            tab.setAttribute("aria-selected", String(active));
            tab.tabIndex = active ? 0 : -1;
            $(tab.getAttribute("aria-controls")).hidden = !active;
        });
        if (focus) target.focus();
        history.replaceState(null, "", `#${nameOf(target)}`);
        hideMessage(messageEl);
        document.dispatchEvent(new CustomEvent("profile:tab", { detail: { name: nameOf(target) } }));
    }

    tabs.forEach((tab, index) => {
        tab.addEventListener("click", () => selectTab(nameOf(tab)));
        tab.addEventListener("keydown", (event) => {
            // صفحه راست‌چین است: ←  تب بعدی، →  تب قبلی
            const step = { ArrowLeft: 1, ArrowRight: -1 }[event.key];
            if (event.key === "Home") return selectTab(nameOf(tabs[0]), { focus: true });
            if (event.key === "End") return selectTab(nameOf(tabs[tabs.length - 1]), { focus: true });
            if (!step) return;
            event.preventDefault();
            selectTab(nameOf(tabs[(index + step + tabs.length) % tabs.length]), { focus: true });
        });
    });

    // ---------- بارگذاری پروفایل ----------

    let profile;

    try {
        const [loaded, skills] = await Promise.all([api.get("/profile"), api.get("/skills")]);
        profile = loaded;

        $("skills").innerHTML = skills.length
            ? skills.map((s) => `
                <label class="choice">
                    <input type="checkbox" name="skill" value="${s.id}" ${profile.skills.some((x) => x.id === s.id) ? "checked" : ""}>
                    <span>${esc(s.name)}</span>
                </label>`).join("")
            : '<span class="field-hint">مهارتی تعریف نشده است.</span>';
    } catch (error) {
        showMessage(messageEl, error.message);
        return;
    }

    // ---------- عکس پروفایل ----------

    const avatarMessage = $("avatarMessage");
    const AVATAR_MAX_MB = 2; // فقط برای پیام سریع؛ سقف واقعی را سرور اعمال می‌کند

    function setHeaderAvatar() {
        const current = document.querySelector(".site-header .avatar");
        if (current) current.outerHTML = App.avatarHTML(profile.name, profile.avatar_url);
    }

    function renderAvatar() {
        $("avatarPreview").innerHTML = App.avatarHTML(profile.name, profile.avatar_url, "xl");
        $("avatarRemove").hidden = !profile.avatar_url;
        $("avatarChange").textContent = profile.avatar_url ? "تغییر عکس" : "انتخاب عکس";
    }

    $("avatarChange").addEventListener("click", () => $("avatarFile").click());

    $("avatarFile").addEventListener("change", async (event) => {
        const file = event.target.files[0];
        event.target.value = ""; // انتخاب دوبارهٔ همان فایل هم کار کند
        hideMessage(avatarMessage);
        if (!file) return;

        if (!/\.(jpe?g|png)$/i.test(file.name)) return showMessage(avatarMessage, "فقط عکس JPG یا PNG مجاز است.");
        if (file.size > AVATAR_MAX_MB * 1024 * 1024) return showMessage(avatarMessage, `حجم عکس نباید بیشتر از ${App.fmt.number(AVATAR_MAX_MB)} مگابایت باشد.`);

        const button = $("avatarChange");
        busy(button, true, "در حال آپلود...");
        try {
            const data = await api.upload("/profile/avatar", file);
            profile.avatar_url = data.avatar_url;
            renderAvatar();
            setHeaderAvatar();
            toast(data.message);
        } catch (error) {
            showMessage(avatarMessage, error.message);
        } finally {
            busy(button, false);
            renderAvatar();
        }
    });

    $("avatarRemove").addEventListener("click", async () => {
        const ok = await App.confirmDialog("عکس پروفایل حذف می‌شود و به‌جای آن حرف اول نامت نمایش داده می‌شود.",
            { title: "حذف عکس پروفایل", confirmText: "حذف عکس", danger: true });
        if (!ok) return;
        hideMessage(avatarMessage);
        try {
            const data = await api.del("/profile/avatar");
            profile.avatar_url = null;
            renderAvatar();
            setHeaderAvatar();
            toast(data.message);
        } catch (error) {
            showMessage(avatarMessage, error.message);
        }
    });

    function fillPersonal() {
        $("name").value = profile.name;
        $("email").value = profile.email;
        $("professionalTitle").value = profile.professional_title || "";
        $("location").value = profile.location || "";
        $("bio").value = profile.bio || "";
    }
    fillPersonal();
    renderAvatar();

    // هر دو فرم (اطلاعات شخصی و مهارت‌ها) از همان API پروفایل استفاده می‌کنند
    async function saveProfile(overrides, button, busyText) {
        busy(button, true, busyText);
        try {
            const data = await api.put("/profile", {
                name: profile.name,
                professional_title: profile.professional_title,
                location: profile.location,
                bio: profile.bio,
                skill_ids: profile.skills.map((s) => s.id),
                ...overrides,
            });
            profile = data.profile;
            toast(data.message);
            document.querySelector(".user-chip div").firstChild.textContent = profile.name;
            setHeaderAvatar();
        } catch (error) {
            showMessage(messageEl, error.message);
        } finally {
            busy(button, false);
        }
    }

    const personalForm = $("personalForm");
    onSubmit(personalForm, async () => {
        clearFieldErrors(personalForm);
        hideMessage(messageEl);
        if ($("name").value.trim().length < 2) return setFieldError($("name"), "نام و نام خانوادگی را وارد کن.");

        await saveProfile({
            name: $("name").value.trim(),
            professional_title: $("professionalTitle").value,
            location: $("location").value,
            bio: $("bio").value,
        }, $("personalSave"), "در حال ذخیره...");
    });

    onSubmit($("skillsForm"), async () => {
        hideMessage(messageEl);
        const ids = [...document.querySelectorAll('input[name="skill"]:checked')].map((el) => Number(el.value));
        await saveProfile({ skill_ids: ids }, $("skillsSave"), "در حال ذخیره...");
    });

    // ---------- تغییر رمز عبور ----------

    document.querySelectorAll(".toggle-password").forEach((button) => {
        button.addEventListener("click", () => {
            const input = $(button.dataset.target);
            const show = input.type === "password";
            input.type = show ? "text" : "password";
            button.setAttribute("aria-label", show ? "مخفی کردن رمز عبور" : "نمایش رمز عبور");
        });
    });

    const passwordForm = $("passwordForm");
    onSubmit(passwordForm, async () => {
        clearFieldErrors(passwordForm);
        const box = $("passwordMessage");
        hideMessage(box);

        const current = $("currentPassword");
        const next = $("newPassword");
        const confirm = $("confirmNewPassword");
        let valid = true;

        if (!current.value) { setFieldError(current, "رمز عبور فعلی را وارد کن."); valid = false; }
        if (next.value.length < 8 || !/[A-Za-z]/.test(next.value)) { setFieldError(next, "رمز عبور باید حداقل ۸ کاراکتر و شامل حداقل یک حرف انگلیسی باشد."); valid = false; }
        else if (/[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]/.test(next.value)) { setFieldError(next, "رمز عبور نباید شامل حروف فارسی یا عربی باشد."); valid = false; }
        else if (next.value === current.value) { setFieldError(next, "رمز عبور جدید باید با رمز فعلی متفاوت باشد."); valid = false; }
        if (next.value !== confirm.value) { setFieldError(confirm, "رمز عبور جدید و تکرار آن یکسان نیستند."); valid = false; }
        if (!valid) return;

        const button = $("passwordSave");
        busy(button, true, "در حال تغییر...");
        try {
            const data = await api.post("/change-password", {
                current_password: current.value,
                new_password: next.value,
                confirm_password: confirm.value,
            });
            passwordForm.reset();
            showMessage(box, data.message, "success");
        } catch (error) {
            showMessage(box, error.message, "error");
        } finally {
            busy(button, false);
        }
    });

    selectTab(location.hash.replace("#", "") || "personal");
})();
