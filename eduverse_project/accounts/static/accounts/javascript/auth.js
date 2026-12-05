document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".password-toggle-icon").forEach(function (toggle) {
        toggle.addEventListener("click", function () {
            const inputWrap = toggle.closest(".input-wrap");
            const passwordInput = inputWrap && inputWrap.querySelector("input");
            const icon = toggle.querySelector("i");

            if (!passwordInput || !icon) {
                return;
            }

            const shouldShowPassword = passwordInput.type === "password";
            passwordInput.type = shouldShowPassword ? "text" : "password";
            icon.classList.toggle("bi-eye", !shouldShowPassword);
            icon.classList.toggle("bi-eye-slash", shouldShowPassword);
            toggle.setAttribute("aria-pressed", String(shouldShowPassword));
            toggle.setAttribute(
                "aria-label",
                shouldShowPassword ? "Hide password" : "Show password",
            );
        });
    });
});
