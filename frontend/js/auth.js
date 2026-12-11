/* صفحه‌های ورود، ثبت‌نام، فراموشی و تغییر رمز عبور */

(function () {
    const { api, onSubmit, busy, showMessage, hideMessage, setFieldError, clearFieldErrors, flash } = App;

    const messageBox = document.getElementById("formMessage");
    const submitButton = document.getElementById("submitButton");
    const PERSIAN = /[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]/;

    // ---------- نمایش/مخفی کردن رمز عبور ----------
    document.querySelectorAll(".toggle-password").forEach((button) => {
        button.addEventListener("click", () => {
            const input = document.getElementById(button.dataset.target);
            const show = input.type === "password";
            input.type = show ? "text" : "password";
            button.setAttribute("aria-label", show ? "مخفی کردن رمز عبور" : "نمایش رمز عبور");
        });
    });

    // ---------- قدرت رمز عبور (فقط در فرم‌هایی که نوار دارند) ----------
    const strengthFill = document.getElementById("strengthFill");
    if (strengthFill) {
        const label = document.getElementById("strengthLabel");
        document.getElementById("password").addEventListener("input", (event) => {
            const input = event.target;
            input.value = input.value.replace(new RegExp(PERSIAN.source, "g"), ""); // حروف فارسی مجاز نیست
            const value = input.value;
            const strong = value.length >= 8 && /[A-Za-z]/.test(value);
            const level = !value ? "" : value.length < 4 ? "weak" : strong ? "strong" : "medium";
            strengthFill.className = `strength-fill ${level}`;
            label.textContent = { "": "", weak: "ضعیف", medium: "متوسط", strong: "قوی" }[level];
        });
    }

    function passwordError(value) {
        if (value.length < 8 || !/[A-Za-z]/.test(value)) return "رمز عبور باید حداقل ۸ کاراکتر و شامل حداقل یک حرف انگلیسی باشد.";
        if (PERSIAN.test(value)) return "رمز عبور نباید شامل حروف فارسی یا عربی باشد.";
        return "";
    }

    // اجرای مشترک: دکمه در حال پردازش، نمایش خطا
    async function run(task, busyText) {
        hideMessage(messageBox);
        busy(submitButton, true, busyText);
        try {
            await task();
        } catch (error) {
            showMessage(messageBox, error.message, "error");
        } finally {
            busy(submitButton, false);
        }
    }

    const value = (id) => document.getElementById(id).value.trim();

    // ---------- ورود ----------
    const loginForm = document.getElementById("loginForm");
    if (loginForm) {
        onSubmit(loginForm, () => run(async () => {
            await api.post("/login", { email: value("email"), password: document.getElementById("password").value }, { redirectOn401: false });
            location.href = "home.html";
        }, "در حال ورود..."));
    }

    // ---------- ثبت‌نام ----------
    const signupForm = document.getElementById("signupForm");
    if (signupForm) {
        onSubmit(signupForm, () => run(async () => {
            clearFieldErrors(signupForm);
            const password = document.getElementById("password");
            const confirm = document.getElementById("confirmPassword");
            const email = document.getElementById("email");
            const codemeli = document.getElementById("codemeli");
            let valid = true;

            if (!/^[^\s@]+@[^\s@]+\.[A-Za-z]{2,}$/.test(email.value.trim())) { setFieldError(email, "ایمیل معتبر نیست."); valid = false; }
            if (!/^\d{10}$/.test(App.toLatinDigits(codemeli.value.trim()))) { setFieldError(codemeli, "کد ملی باید ۱۰ رقم باشد."); valid = false; }
            const phone = App.toLatinDigits(value("phone"));
            if (phone && !/^09\d{9}$/.test(phone)) { setFieldError(document.getElementById("phone"), "شماره موبایل معتبر نیست."); valid = false; }
            const pwError = passwordError(password.value);
            if (pwError) { setFieldError(password, pwError); valid = false; }
            if (password.value !== confirm.value) { setFieldError(confirm, "رمز عبور و تکرار آن یکسان نیستند."); valid = false; }
            if (!valid) return;

            await api.post("/signup", {
                name: value("name"),
                email: value("email"),
                phone: phone || null,
                codemeli: App.toLatinDigits(codemeli.value.trim()),
                address: value("address"),
                password: password.value,
                confirm_password: confirm.value,
            }, { redirectOn401: false });

            flash("ثبت‌نام انجام شد. حالا وارد شو.");
            location.href = "index.html";
        }, "در حال ثبت‌نام..."));
    }

    // ---------- فراموشی رمز عبور ----------
    const forgotForm = document.getElementById("forgotForm");
    if (forgotForm) {
        onSubmit(forgotForm, () => run(async () => {
            await api.post("/forgot-password", { email: value("email") }, { redirectOn401: false });
            showMessage(messageBox, "اگر این ایمیل ثبت شده باشد، لینک بازیابی ساخته شد. (در محیط توسعه لینک در ترمینال Backend چاپ می‌شود.)", "success");
        }, "در حال ارسال..."));
    }

    // ---------- تغییر رمز عبور ----------
    const resetForm = document.getElementById("resetForm");
    if (resetForm) {
        const token = App.queryParam("token");
        if (!token) {
            showMessage(messageBox, "لینک بازیابی نامعتبر است. دوباره درخواست بده.", "error");
            submitButton.disabled = true;
        }

        onSubmit(resetForm, () => run(async () => {
            clearFieldErrors(resetForm);
            const password = document.getElementById("password");
            const confirm = document.getElementById("confirmPassword");
            const pwError = passwordError(password.value);
            if (pwError) return setFieldError(password, pwError);
            if (password.value !== confirm.value) return setFieldError(confirm, "رمز عبور و تکرار آن یکسان نیستند.");

            await api.post("/reset-password", { token, new_password: password.value, confirm_password: confirm.value }, { redirectOn401: false });
            flash("رمز عبور تغییر کرد. با رمز جدید وارد شو.");
            location.href = "index.html";
        }, "در حال ذخیره..."));
    }

    // پیام انتقال (مثلاً بعد از ثبت‌نام) روی صفحهٔ ورود
    const raw = sessionStorage.getItem("flash");
    if (raw && loginForm) {
        sessionStorage.removeItem("flash");
        try { showMessage(messageBox, JSON.parse(raw).message, "success"); } catch { /* ignore */ }
    }
})();
