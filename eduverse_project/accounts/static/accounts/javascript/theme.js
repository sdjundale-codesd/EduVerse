(function () {
    const themeKey = "eduverse-theme";
    const textSizeKey = "eduverse-text-size";
    const textScales = {
        normal: "1",
        large: "1.1",
        larger: "1.2",
    };

    function applySavedTheme(value) {
        const isDark = value === "dark";
        document.body.classList.toggle("theme-dark", isDark);
        document.documentElement.style.colorScheme = isDark ? "dark" : "light";
    }

    function applySavedTextSize(value) {
        const size = Object.prototype.hasOwnProperty.call(textScales, value)
            ? value
            : "normal";
        document.documentElement.style.setProperty("--ui-scale", textScales[size]);
    }

    try {
        applySavedTheme(window.localStorage.getItem(themeKey));
        applySavedTextSize(window.localStorage.getItem(textSizeKey));
    } catch (error) {
        applySavedTheme("light");
        applySavedTextSize("normal");
    }

    window.addEventListener("storage", function (event) {
        if (event.key === themeKey) {
            applySavedTheme(event.newValue);
        } else if (event.key === textSizeKey) {
            applySavedTextSize(event.newValue);
        }
    });
})();
