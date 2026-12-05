document.addEventListener("DOMContentLoaded", function () {
    const themeKey = "eduverse-theme";
    const textSizeKey = "eduverse-text-size";
    const themeButtons = document.querySelectorAll(".theme-toggle, [data-theme-switch]");
    const textSizeButtons = document.querySelectorAll("[data-text-size]");
    const profileToggle = document.getElementById("globalProfileToggle");
    const profileMenu = document.getElementById("globalProfileMenu");
    const sidebar = document.getElementById("dashboardSidebar");
    const sidebarToggle = document.getElementById("dashboardSidebarToggle");
    const sidebarScrim = document.getElementById("dashboardSidebarScrim");
    const mobileSidebarQuery = window.matchMedia("(max-width: 900px)");

    function setSidebarOpen(isOpen) {
        if (!sidebar || !sidebarToggle || !sidebarScrim) {
            return;
        }

        if (mobileSidebarQuery.matches) {
            document.body.classList.toggle("dashboard-sidebar-open", isOpen);
            sidebarScrim.hidden = !isOpen;
            sidebarToggle.setAttribute("aria-expanded", String(isOpen));
            sidebarToggle.setAttribute(
                "aria-label",
                isOpen ? "Close navigation" : "Open navigation"
            );
            document.body.style.overflow = isOpen ? "hidden" : "";
        } else {
            document.body.classList.toggle("dashboard-sidebar-collapsed", !isOpen);
            sidebarToggle.setAttribute("aria-expanded", String(isOpen));
            sidebarToggle.setAttribute(
                "aria-label",
                isOpen ? "Collapse sidebar" : "Expand sidebar"
            );
            sidebarScrim.hidden = true;
            document.body.style.overflow = "";
        }

        const toggleIcon = sidebarToggle.querySelector("i");
        if (toggleIcon) {
            const showCloseIcon = mobileSidebarQuery.matches && isOpen;
            toggleIcon.classList.toggle("bi-list", !showCloseIcon);
            toggleIcon.classList.toggle("bi-x-lg", showCloseIcon);
        }
    }

    if (sidebar && sidebarToggle && sidebarScrim) {
        setSidebarOpen(!mobileSidebarQuery.matches);

        sidebarToggle.addEventListener("click", function () {
            const isOpen = mobileSidebarQuery.matches
                ? !document.body.classList.contains("dashboard-sidebar-open")
                : document.body.classList.contains("dashboard-sidebar-collapsed");
            setSidebarOpen(isOpen);
        });

        sidebarScrim.addEventListener("click", function () {
            setSidebarOpen(false);
        });

        sidebar.querySelectorAll("a").forEach(function (link) {
            link.addEventListener("click", function () {
                if (mobileSidebarQuery.matches) {
                    setSidebarOpen(false);
                }
            });
        });

        (() => {
                const form = document.getElementById("paperDesignerForm");
                const sourcePool = document.getElementById("generatedQuestionPool");
                const finalPaper = document.getElementById("finalQuestionPaper");
                const questionIds = document.getElementById("paperQuestionIds");
                if (!form || !sourcePool || !finalPaper || !questionIds) {
                    return;
                }

                let draggedCard = null;
                let isSaving = false;
                const isLocked = form.dataset.paperLocked === "true";
                const saveButton = document.getElementById("savePaperButton");
                const saveStatus = document.getElementById("paperSaveStatus");
                let savedOrder = [];

                function cardsIn(container) {
                    return Array.from(container.querySelectorAll(":scope > .paper-question-card"));
                }

                function currentOrder() {
                    return cardsIn(finalPaper).map(function (card) {
                        return card.dataset.questionId;
                    });
                }

                function hasUnsavedChanges() {
                    const order = currentOrder();
                    return order.length !== savedOrder.length
                        || order.some(function (questionId, index) {
                            return questionId !== savedOrder[index];
                        });
                }

                function refreshSaveState() {
                    const isDirty = hasUnsavedChanges();
                    const hasQuestions = cardsIn(finalPaper).length > 0;
                    if (saveButton) {
                        saveButton.disabled = isLocked || !isDirty || !hasQuestions;
                    }
                    if (saveStatus) {
                        saveStatus.innerHTML = isLocked
                            ? '<i class="bi bi-lock"></i> Paper editing is locked after student attempts begin.'
                            : isDirty && !hasQuestions
                                ? '<i class="bi bi-exclamation-circle"></i> Keep at least one question in the final paper.'
                            : isDirty
                                ? '<i class="bi bi-exclamation-circle"></i> Unsaved paper changes. Save to apply them.'
                                : '<i class="bi bi-check-circle"></i> Paper is saved. Make changes to enable Save Paper.';
                        saveStatus.classList.toggle("is-unsaved", isDirty && !isLocked);
                    }
                }

                function refreshPaperSummary() {
                    const finalCards = cardsIn(finalPaper);
                    const sourceCards = sourcePool.querySelectorAll(".paper-question-card");
                    const poolEmpty = document.getElementById("paperPoolEmpty");
                    const paperEmpty = document.getElementById("finalPaperEmpty");
                    const selectedCount = document.getElementById("finalQuestionCount");
                    const questionCount = document.getElementById("paperTotalMarks");
                    const totalMarks = document.getElementById("paperMarksSum");
                    const availableCount = document.getElementById("paperPoolCount");

                    if (poolEmpty) {
                        poolEmpty.hidden = sourceCards.length > 0;
                    }
                    sourcePool.querySelectorAll(".paper-source-group").forEach(function (group) {
                        const list = group.querySelector("[data-source-list]");
                        const count = list ? cardsIn(list).length : 0;
                        const countLabel = group.querySelector("[data-source-count]");
                        group.hidden = count === 0;
                        if (countLabel) {
                            countLabel.textContent = String(count);
                        }
                    });
                    if (availableCount) {
                        availableCount.textContent = String(sourceCards.length);
                    }
                    if (paperEmpty) {
                        paperEmpty.hidden = finalCards.length > 0;
                    }
                    if (selectedCount) {
                        selectedCount.textContent = String(finalCards.length);
                    }
                    if (questionCount) {
                        questionCount.textContent = String(finalCards.length);
                    }
                    if (totalMarks) {
                        totalMarks.textContent = String(finalCards.reduce(function (total, card) {
                            return total + Number(card.dataset.marks || 0);
                        }, 0));
                    }
                    const addAllButton = form.querySelector("[data-paper-add-all]");
                    if (addAllButton) {
                        addAllButton.disabled = isLocked || sourceCards.length === 0;
                    }
                    finalPaper.querySelectorAll(".paper-question-card").forEach(function (card, index, cards) {
                        const upButton = card.querySelector('[data-paper-action="up"]');
                        const downButton = card.querySelector('[data-paper-action="down"]');
                        if (upButton) {
                            upButton.disabled = isLocked || index === 0;
                        }
                        if (downButton) {
                            downButton.disabled = isLocked || index === cards.length - 1;
                        }
                    });
                    refreshSaveState();
                }

                function appendQuestionIdInputs() {
                    questionIds.replaceChildren();
                    cardsIn(finalPaper).forEach(function (card) {
                        const input = document.createElement("input");
                        input.type = "hidden";
                        input.name = "question_ids";
                        input.value = card.dataset.questionId;
                        questionIds.appendChild(input);
                    });
                }

                function setPaperSelection(card, isSelected) {
                    const checkbox = card.querySelector("[data-paper-select]");
                    if (!checkbox) {
                        return;
                    }
                    checkbox.checked = isSelected;
                    checkbox.setAttribute(
                        "aria-label",
                        isSelected
                            ? "Remove question from final paper"
                            : "Add question to final paper"
                    );
                    const label = card.querySelector("[data-paper-select-label]");
                    if (label) {
                        label.textContent = isSelected ? "In final paper" : "Add to final paper";
                    }
                    card.querySelectorAll("[data-paper-action]").forEach(function (button) {
                        button.hidden = !isSelected;
                    });
                }

                form.addEventListener("change", function (event) {
                    const checkbox = event.target.closest("[data-paper-select]");
                    if (!checkbox || isLocked) {
                        return;
                    }
                    const card = checkbox.closest(".paper-question-card");
                    if (!card) {
                        return;
                    }
                    if (checkbox.checked) {
                        finalPaper.appendChild(card);
                        setPaperSelection(card, true);
                    } else if (card.dataset.questionSource !== "manual") {
                        const sourceList = sourcePool.querySelector(
                            `[data-source-list="${card.dataset.sourceList}"]`
                        );
                        if (sourceList) {
                            sourceList.appendChild(card);
                            setPaperSelection(card, false);
                        } else {
                            setPaperSelection(card, true);
                        }
                    } else {
                        setPaperSelection(card, true);
                    }
                    refreshPaperSummary();
                });

                form.addEventListener("click", function (event) {
                    const addAllButton = event.target.closest("[data-paper-add-all]");
                    if (!addAllButton || isLocked) {
                        return;
                    }
                    sourcePool.querySelectorAll(".paper-question-card").forEach(function (card) {
                        const sourceList = sourcePool.querySelector(
                            `[data-source-list="${card.dataset.sourceList}"]`
                        );
                        if (sourceList) {
                            finalPaper.appendChild(card);
                            setPaperSelection(card, true);
                        }
                    });
                    refreshPaperSummary();
                });

                form.addEventListener("click", function (event) {
                    const button = event.target.closest("[data-paper-action]");
                    if (!button || isLocked || button.disabled) {
                        return;
                    }
                    const card = button.closest(".paper-question-card");
                    if (!card) {
                        return;
                    }
                    const action = button.dataset.paperAction;

                    if (action === "up" && card.previousElementSibling
                        && card.previousElementSibling.classList.contains("paper-question-card")) {
                        card.parentElement.insertBefore(card, card.previousElementSibling);
                    } else if (action === "down" && card.nextElementSibling
                        && card.nextElementSibling.classList.contains("paper-question-card")) {
                        card.parentElement.insertBefore(card.nextElementSibling, card);
                    }

                    refreshPaperSummary();
                });

                [sourcePool, finalPaper].forEach(function (dropZone) {
                    dropZone.addEventListener("dragstart", function (event) {
                        if (isLocked) {
                            event.preventDefault();
                            return;
                        }
                        const card = event.target.closest(".paper-question-card");
                        if (!card) {
                            event.preventDefault();
                            return;
                        }
                        draggedCard = card;
                        card.classList.add("is-dragging");
                        if (event.dataTransfer) {
                            event.dataTransfer.effectAllowed = "move";
                            event.dataTransfer.setData("text/plain", card.dataset.questionId);
                        }
                    });

                    dropZone.addEventListener("dragover", function (event) {
                        if (isLocked || !draggedCard) {
                            return;
                        }
                        const target = event.target.closest(".paper-question-card");
                        if (dropZone === sourcePool && draggedCard.dataset.questionSource === "manual") {
                            return;
                        }
                        event.preventDefault();
                        if (event.dataTransfer) {
                            event.dataTransfer.dropEffect = "move";
                        }
                        dropZone.querySelectorAll(".is-drop-target").forEach(function (card) {
                            card.classList.remove("is-drop-target");
                        });
                        if (target && target !== draggedCard && target.parentElement === dropZone) {
                            target.classList.add("is-drop-target");
                        }
                    });

                    dropZone.addEventListener("drop", function (event) {
                        if (isLocked || !draggedCard) {
                            return;
                        }
                        if (dropZone === sourcePool && draggedCard.dataset.questionSource === "manual") {
                            return;
                        }
                        event.preventDefault();
                        const target = event.target.closest(".paper-question-card");
                        if (target && target !== draggedCard && target.parentElement === dropZone) {
                            dropZone.insertBefore(draggedCard, target);
                        } else if (dropZone === sourcePool) {
                            const sourceList = sourcePool.querySelector(
                                `[data-source-list="${draggedCard.dataset.sourceList}"]`
                            );
                            if (sourceList) {
                                sourceList.appendChild(draggedCard);
                            }
                            setPaperSelection(draggedCard, false);
                        } else {
                            finalPaper.appendChild(draggedCard);
                        }
                        setPaperSelection(draggedCard, dropZone === finalPaper);
                        draggedCard.classList.remove("is-dragging");
                        dropZone.querySelectorAll(".is-drop-target").forEach(function (card) {
                            card.classList.remove("is-drop-target");
                        });
                        draggedCard = null;
                        refreshPaperSummary();
                    });

                    dropZone.addEventListener("dragend", function () {
                        if (draggedCard) {
                            draggedCard.classList.remove("is-dragging");
                            draggedCard = null;
                        }
                        document.querySelectorAll(".is-drop-target").forEach(function (card) {
                            card.classList.remove("is-drop-target");
                        });
                    });
                });

                form.addEventListener("submit", function (event) {
                    if (isLocked || !hasUnsavedChanges()) {
                        event.preventDefault();
                        refreshSaveState();
                        return;
                    }
                    isSaving = true;
                    appendQuestionIdInputs();
                    if (saveButton) {
                        saveButton.disabled = true;
                    }
                    if (saveStatus) {
                        saveStatus.textContent = "Saving paper changes…";
                    }
                });
                savedOrder = currentOrder();
                refreshPaperSummary();
                window.addEventListener("beforeunload", function (event) {
                    if (!isSaving && !isLocked && hasUnsavedChanges()) {
                        event.preventDefault();
                        event.returnValue = "";
                    }
                });
        })();

        document.addEventListener("keydown", function (event) {
            if (event.key === "Escape" && document.body.classList.contains("dashboard-sidebar-open")) {
                setSidebarOpen(false);
                sidebarToggle.focus();
            }
        });

        mobileSidebarQuery.addEventListener("change", function () {
            setSidebarOpen(!mobileSidebarQuery.matches);
        });
    }

    const sectionLinks = Array.from(
        document.querySelectorAll(".student-dashboard-page [data-dashboard-section]")
    );
    const observedSections = ["available-exams", "results"]
        .map(function (sectionId) {
            return document.getElementById(sectionId);
        })
        .filter(Boolean);

    function setActiveDashboardSection(sectionId) {
        sectionLinks.forEach(function (link) {
            const isActive = link.dataset.dashboardSection === sectionId;
            link.classList.toggle("active", isActive);
            if (isActive) {
                link.setAttribute("aria-current", sectionId === "overview" ? "page" : "location");
            } else {
                link.removeAttribute("aria-current");
            }
        });
    }

    if (sectionLinks.length) {
        setActiveDashboardSection("overview");
    }

    if (sectionLinks.length && observedSections.length) {
        function updateActiveDashboardSection() {
            const marker = window.innerHeight * 0.4;
            const activeSection = observedSections.slice().reverse().find(function (section) {
                return section.getBoundingClientRect().top <= marker;
            });

            setActiveDashboardSection(activeSection ? activeSection.id : "overview");
        }

        document.addEventListener("scroll", updateActiveDashboardSection, {
            passive: true,
            capture: true
        });
        window.addEventListener("scroll", updateActiveDashboardSection, { passive: true });
        window.addEventListener("resize", updateActiveDashboardSection);
        window.addEventListener("hashchange", updateActiveDashboardSection);
        sectionLinks.forEach(function (link) {
            link.addEventListener("click", function () {
                setActiveDashboardSection(link.dataset.dashboardSection);
            });
        });
        updateActiveDashboardSection();
    }

    function setTheme(isDark) {
        document.body.classList.toggle("theme-dark", isDark);
        document.documentElement.style.colorScheme = isDark ? "dark" : "light";
        themeButtons.forEach(function (button) {
            const themeValue = button.dataset.themeSwitch;
            if (!themeValue) {
                button.setAttribute(
                    "aria-label",
                    isDark ? "Switch to light theme" : "Switch to dark theme"
                );
            }
            button.setAttribute(
                "aria-pressed",
                String(themeValue ? (themeValue === "dark") === isDark : isDark)
            );
            const icon = button.querySelector("i");
            if (icon) {
                icon.classList.toggle("bi-moon-stars", !isDark);
                icon.classList.toggle("bi-sun", isDark);
            }
            const themeState = button.querySelector("[data-theme-state]");
            if (themeState) {
                themeState.textContent = isDark ? "On" : "Off";
            }
        });
    }

    function setTextSize(size) {
        const scales = { normal: "1", large: "1.1", larger: "1.2" };
        const selectedSize = Object.prototype.hasOwnProperty.call(scales, size)
            ? size
            : "normal";
        document.documentElement.style.setProperty("--ui-scale", scales[selectedSize]);
        textSizeButtons.forEach(function (button) {
            button.setAttribute(
                "aria-pressed",
                String(button.dataset.textSize === selectedSize)
            );
        });
        return selectedSize;
    }

    let isDark = false;
    let textSize = "normal";
    try {
        isDark = window.localStorage.getItem(themeKey) === "dark";
        textSize = window.localStorage.getItem(textSizeKey) || "normal";
    } catch (error) {
        console.warn("Could not read saved EduVerse display preferences.", error);
    }
    setTheme(isDark);
    textSize = setTextSize(textSize);

    themeButtons.forEach(function (button) {
        button.addEventListener("click", function () {
            isDark = button.dataset.themeSwitch
                ? button.dataset.themeSwitch === "dark"
                : !document.body.classList.contains("theme-dark");
            setTheme(isDark);
            try {
                window.localStorage.setItem(themeKey, isDark ? "dark" : "light");
            } catch (error) {
                console.warn("Could not save the EduVerse theme.", error);
            }
        });
    });

    textSizeButtons.forEach(function (button) {
        button.addEventListener("click", function () {
            textSize = setTextSize(button.dataset.textSize);
            try {
                window.localStorage.setItem(textSizeKey, textSize);
            } catch (error) {
                console.warn("Could not save the EduVerse text size.", error);
            }
        });
    });

    window.addEventListener("storage", function (event) {
        if (event.key === themeKey) {
            setTheme(event.newValue === "dark");
        } else if (event.key === textSizeKey) {
            textSize = setTextSize(event.newValue);
        }
    });

    function setProfileMenuOpen(isOpen) {
        if (!profileToggle || !profileMenu) {
            return;
        }
        profileMenu.hidden = !isOpen;
        profileToggle.setAttribute("aria-expanded", String(isOpen));
    }

    if (profileToggle && profileMenu) {
        profileToggle.addEventListener("click", function (event) {
            event.stopPropagation();
            setProfileMenuOpen(profileMenu.hidden);
        });

        document.addEventListener("click", function (event) {
            if (!profileMenu.contains(event.target) && !profileToggle.contains(event.target)) {
                setProfileMenuOpen(false);
            }
        });

        document.addEventListener("keydown", function (event) {
            if (event.key === "Escape") {
                setProfileMenuOpen(false);
            }
        });
    }
});

/* Consolidated from student_dashboard.js */
document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-progress]").forEach(function (element) {
        const progressValue = Number(element.dataset.progress);
        const progress = Number.isFinite(progressValue)
            ? Math.min(100, Math.max(0, progressValue))
            : 0;
        const percentage = progress + "%";

        if (element.classList.contains("journey-ring")) {
            element.style.setProperty("--progress", percentage);
        } else {
            element.style.width = percentage;
        }
    });

    const sidebar = document.getElementById("studentSidebar");
    const sidebarToggle = document.getElementById("menuToggle");
    const sidebarScrim = document.getElementById("sidebarScrim");
    const searchInput = document.getElementById("dashboardSearch");
    const searchToggle = document.getElementById("searchToggle");
    const examCards = document.querySelectorAll("#examCards .searchable-card");
    const examSearchEmpty = document.getElementById("examSearchEmpty");

    function setPanelState(button, panel, isOpen) {
        if (!button || !panel) {
            return;
        }
        panel.hidden = !isOpen;
        button.setAttribute("aria-expanded", String(isOpen));
    }

    const profileToggle = document.getElementById("profileToggle");
    const profilePanel = document.getElementById("profilePanel");
    const notificationToggle = document.getElementById("notificationToggle");
    const notificationPanel = document.getElementById("notificationPanel");

    if (profileToggle && profilePanel) {
        profileToggle.addEventListener("click", function (event) {
            event.stopPropagation();
            const shouldOpen = profilePanel.hidden;
            setPanelState(notificationToggle, notificationPanel, false);
            setPanelState(profileToggle, profilePanel, shouldOpen);
        });
    }

    if (notificationToggle && notificationPanel) {
        notificationToggle.addEventListener("click", function (event) {
            event.stopPropagation();
            const shouldOpen = notificationPanel.hidden;
            setPanelState(profileToggle, profilePanel, false);
            setPanelState(notificationToggle, notificationPanel, shouldOpen);
        });
    }

    document.addEventListener("click", function (event) {
        if (profilePanel && !profilePanel.hidden
            && !profilePanel.contains(event.target)
            && profileToggle && !profileToggle.contains(event.target)) {
            setPanelState(profileToggle, profilePanel, false);
        }
        if (notificationPanel && !notificationPanel.hidden
            && !notificationPanel.contains(event.target)
            && notificationToggle && !notificationToggle.contains(event.target)) {
            setPanelState(notificationToggle, notificationPanel, false);
        }
    });

    function closeSidebar() {
        if (!sidebar || !sidebarToggle || !sidebarScrim) {
            return;
        }
        sidebar.classList.remove("open");
        sidebarScrim.classList.remove("show");
        sidebarToggle.setAttribute("aria-expanded", "false");
        document.body.style.overflow = "";
    }

    if (sidebar && sidebarToggle && sidebarScrim) {
        sidebarToggle.addEventListener("click", function () {
            const isOpen = sidebar.classList.toggle("open");
            sidebarScrim.classList.toggle("show", isOpen);
            sidebarToggle.setAttribute("aria-expanded", String(isOpen));
            document.body.style.overflow = isOpen ? "hidden" : "";
        });
        sidebarScrim.addEventListener("click", closeSidebar);
        sidebar.querySelectorAll("a").forEach(function (link) {
            link.addEventListener("click", function () {
                if (window.innerWidth <= 900) {
                    closeSidebar();
                }
            });
        });
        window.addEventListener("resize", function () {
            if (window.innerWidth > 900) {
                closeSidebar();
            }
        });
    }

    function filterCards() {
        const query = searchInput ? searchInput.value.trim().toLocaleLowerCase() : "";
        let visibleExams = 0;
        examCards.forEach(function (card) {
            const matches = (card.dataset.search || "").includes(query);
            card.hidden = !matches;
            if (matches) {
                visibleExams += 1;
            }
        });

        if (examSearchEmpty) {
            examSearchEmpty.hidden = visibleExams > 0 || !query;
        }
    }

    if (searchInput) {
        searchInput.addEventListener("input", filterCards);
    }

    if (searchToggle && searchInput) {
        searchToggle.addEventListener("click", function () {
            const isOpen = searchInput.classList.toggle("search-open");
            searchToggle.setAttribute("aria-expanded", String(isOpen));
            if (isOpen) {
                searchInput.querySelector("input").focus();
            }
        });
    }

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            setPanelState(profileToggle, profilePanel, false);
            setPanelState(notificationToggle, notificationPanel, false);
            if (searchInput) {
                searchInput.classList.remove("search-open");
            }
            if (searchToggle) {
                searchToggle.setAttribute("aria-expanded", "false");
            }
            closeSidebar();
        }

        if (event.key === "/" && searchInput
            && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) {
            event.preventDefault();
            if (window.innerWidth <= 640) {
                searchInput.classList.add("search-open");
                if (searchToggle) {
                    searchToggle.setAttribute("aria-expanded", "true");
                }
            }
            searchInput.querySelector("input").focus();
        }
    });

    document.querySelectorAll(".bookmark-button").forEach(function (button) {
        button.addEventListener("click", function () {
            const isSaved = button.getAttribute("aria-pressed") !== "true";
            button.setAttribute("aria-pressed", String(isSaved));
            const icon = button.querySelector("i");
            if (icon) {
                icon.classList.toggle("bi-bookmark", !isSaved);
                icon.classList.toggle("bi-bookmark-fill", isSaved);
            }
        });
    });

    document.querySelectorAll('a[href^="#"]').forEach(function (link) {
        link.addEventListener("click", function (event) {
            const target = document.querySelector(link.getAttribute("href"));
            if (!target) {
                return;
            }
            event.preventDefault();
            target.scrollIntoView({
                behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
                block: "start",
            });
            if (link.getAttribute("href") === "#overview") {
                history.replaceState(null, "", "#overview");
            } else {
                history.replaceState(null, "", link.getAttribute("href"));
            }
        });
    });
});


/* Consolidated from exams_ui.js */
document.addEventListener("DOMContentLoaded", function () {
    const sidebar = document.getElementById("sidebar");
    const menuToggle = document.getElementById("menuToggle");
    const sidebarScrim = document.getElementById("sidebarScrim");

    function closeSidebar() {
        if (!sidebar || !menuToggle || !sidebarScrim) {
            return;
        }
        sidebar.classList.remove("open");
        sidebarScrim.classList.remove("show");
        menuToggle.setAttribute("aria-expanded", "false");
        document.body.style.overflow = "";
    }

    if (sidebar && menuToggle && sidebarScrim) {
        menuToggle.addEventListener("click", function () {
            const isOpen = sidebar.classList.toggle("open");
            sidebarScrim.classList.toggle("show", isOpen);
            menuToggle.setAttribute("aria-expanded", String(isOpen));
            document.body.style.overflow = isOpen ? "hidden" : "";
        });
        sidebarScrim.addEventListener("click", closeSidebar);
        document.addEventListener("keydown", function (event) {
            if (event.key === "Escape") {
                closeSidebar();
            }
        });
        window.addEventListener("resize", function () {
            if (window.innerWidth > 850) {
                closeSidebar();
            }
        });
    }

    document.querySelectorAll(".notice-dismiss").forEach(function (button) {
        button.addEventListener("click", function () {
            const notice = button.closest(".notice");
            if (notice) {
                notice.remove();
            }
        });
    });

    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
        form.addEventListener("submit", function (event) {
            if (!window.confirm(form.dataset.confirm)) {
                event.preventDefault();
            }
        });
    });

    const resultSearch = document.getElementById("resultsSearch");
    const examFilter = document.getElementById("examFilter");
    const statusFilter = document.getElementById("statusFilter");
    const resultRows = document.querySelectorAll("#resultRows tr[data-search]");
    const resultsNoMatch = document.getElementById("resultsNoMatch");

    function filterResults() {
        let visibleCount = 0;
        const query = resultSearch ? resultSearch.value.trim().toLocaleLowerCase() : "";
        const selectedExam = examFilter ? examFilter.value.toLocaleLowerCase() : "";
        const selectedStatus = statusFilter ? statusFilter.value.toLocaleLowerCase() : "";

        resultRows.forEach(function (row) {
            const matches = (row.dataset.search || "").includes(query)
                && (!selectedExam || row.dataset.exam === selectedExam)
                && (!selectedStatus || row.dataset.status === selectedStatus);
            row.hidden = !matches;
            if (matches) {
                visibleCount += 1;
            }
        });
        if (resultsNoMatch) {
            resultsNoMatch.hidden = visibleCount > 0;
        }
    }

    [resultSearch, examFilter, statusFilter].forEach(function (control) {
        if (control) {
            control.addEventListener("input", filterResults);
            control.addEventListener("change", filterResults);
        }
    });

    const questionType = document.getElementById("questionType");
    const optionsSection = document.getElementById("optionsSection");
    const correctAnswer = document.getElementById("id_correct_option");

    function updateQuestionType() {
        if (!questionType || !optionsSection) {
            return;
        }
        const isMcq = questionType.value === "mcq";
        optionsSection.hidden = !isMcq;
        optionsSection.querySelectorAll("input, select").forEach(function (field) {
            field.disabled = !isMcq;
        });
        if (correctAnswer) {
            correctAnswer.required = isMcq;
        }
    }

    if (questionType) {
        questionType.addEventListener("change", updateQuestionType);
        updateQuestionType();
    }

    const totalMarks = document.getElementById("id_total_marks");
    const passingMarks = document.getElementById("id_passing_marks");
    if (totalMarks && passingMarks) {
        function validatePassingMarks() {
            const total = Number(totalMarks.value);
            passingMarks.setCustomValidity(
                Number(passingMarks.value) > total
                    ? "Passing marks cannot exceed total marks."
                    : ""
            );
        }
        totalMarks.addEventListener("input", validatePassingMarks);
        passingMarks.addEventListener("input", validatePassingMarks);
    }
});
