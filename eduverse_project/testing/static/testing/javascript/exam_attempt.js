(() => {
    const hub = document.getElementById("examHub");
    if (!hub) {
        return;
    }

    const picker = document.getElementById("examPickerList");
    const emptyState = document.getElementById("examSessionEmpty");
    const session = document.getElementById("examSessionContent");
    const csrfToken = document.getElementById("examCsrfToken").value;
    const scheduleFormatter = new Intl.DateTimeFormat("en-IN", {
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
        timeZone: "Asia/Kolkata",
        timeZoneName: "short",
    });
    let activeAttemptId = null;
    let activeAnswers = {};
    let saveQueue = Promise.resolve();
    let saveTimer = null;
    let clockTimer = null;
    let submitting = false;
    let activeAttemptQuestions = [];

    const element = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) {
            node.className = className;
        }
        if (text !== undefined) {
            node.textContent = text;
        }
        return node;
    };

    const endpoint = (template, id) => template.replace("/0/", `/${id}/`);

    async function requestJson(url, options = {}) {
        const response = await fetch(url, {
            credentials: "same-origin",
            ...options,
            headers: {
                "X-CSRFToken": csrfToken,
                ...(options.headers || {}),
            },
        });
        const data = await response.json();
        if (!response.ok) {
            const error = new Error(data.error || "The request could not be completed.");
            error.data = data;
            throw error;
        }
        return data;
    }

    function showMessage(message, type = "error") {
        session.replaceChildren(element("div", `exam-hub-notice notice-${type}`, message));
        session.hidden = false;
        emptyState.hidden = true;
    }

    function updateSaveStatus(message, failed = false) {
        const status = session.querySelector("[data-save-status]");
        if (status) {
            status.textContent = message;
            status.classList.toggle("save-failed", failed);
        }
    }

    function currentAnswerPayload() {
        return { answers: { ...activeAnswers } };
    }

    function queueSave() {
        if (!activeAttemptId || submitting) {
            return Promise.resolve();
        }
        updateSaveStatus("Saving answers...");
        const url = endpoint(hub.dataset.saveUrlTemplate, activeAttemptId);
        const payload = JSON.stringify(currentAnswerPayload());
        saveQueue = saveQueue
            .catch(() => undefined)
            .then(() => requestJson(url, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: payload,
            }))
            .then((data) => {
                if (data.submitted) {
                    renderResult(data.result, data.message || "Time ended. Your saved answers were submitted.");
                    return;
                }
                updateSaveStatus("All answers saved");
            })
            .catch((error) => {
                updateSaveStatus(error.message, true);
                throw error;
            });
        return saveQueue;
    }

    function scheduleSave() {
        window.clearTimeout(saveTimer);
        saveTimer = window.setTimeout(() => {
            queueSave().catch(() => undefined);
        }, 350);
    }

    function formatDuration(seconds) {
        const minutes = Math.floor(seconds / 60);
        const remainder = seconds % 60;
        return `${minutes}m ${String(remainder).padStart(2, "0")}s`;
    }

    function renderResult(result, message = "Your result is ready.") {
        window.clearInterval(clockTimer);
        document.body.classList.remove("exam-attempt-active");
        activeAttemptId = null;
        activeAttemptQuestions = [];
        submitting = false;
        session.replaceChildren();
        const wrapper = element("div", "exam-result-view");
        const passed = result.passed;
        const statusText = !result.is_graded
            ? "Awaiting teacher review"
            : passed ? "Assessment passed" : "Keep practicing";
        wrapper.append(element("span", `exam-result-status ${!result.is_graded ? "result-pending" : passed ? "result-passed" : "result-failed"}`,
            statusText));
        wrapper.append(element("h2", "exam-result-title", "Exam submitted"));
        wrapper.append(element("p", "exam-result-message", message));

        const summary = element("div", "exam-result-summary");
        [
            [result.is_graded ? "Your score" : "Auto-graded score", `${result.score} / ${result.total_marks}`],
            ["Attempt", `#${result.attempt_number}`],
            ["Time used", formatDuration(result.duration_seconds)],
        ].forEach(([label, value]) => {
            const card = element("div", "exam-result-stat");
            card.append(element("small", "", label), element("strong", "", value));
            summary.append(card);
        });
        wrapper.append(summary, element("h3", "exam-review-heading", "Question-by-question review"));
        if (result.tab_switches) {
            wrapper.append(element(
                "p",
                "exam-result-message",
                `Tab switches recorded: ${result.tab_switches}.`,
            ));
        }
        const reviewList = element("div", "exam-review-list");
        result.questions.forEach((question, index) => {
            const reviewClass = question.awarded_marks === null
                ? "answer-pending"
                : question.is_correct ? "answer-correct" : "answer-incorrect";
            const card = element("article", `exam-review-card ${reviewClass}`);
            const marksText = question.awarded_marks === null
                ? `Question ${index + 1} · Awaiting review`
                : `Question ${index + 1} · ${question.awarded_marks}/${question.max_marks} marks`;
            card.append(element("span", "exam-question-number", marksText));
            card.append(element("p", "exam-question-text", question.question));
            card.append(element("p", "exam-review-answer", `Your answer: ${question.selected_answer || "Not answered"}`));
            if (question.correct_answer) {
                card.append(element("p", "exam-review-answer", `Correct answer: ${question.correct_answer}`));
            }
            if (question.question_type === "desc") {
                card.append(element("strong", "exam-review-correctness review-pending", "Your descriptive answer is awaiting teacher review."));
            } else {
                card.append(element("strong", "exam-review-correctness",
                    question.is_correct ? "Correct" : "Incorrect"));
            }
            reviewList.append(card);
        });
        wrapper.append(reviewList);
        const back = element("button", "exam-session-secondary", "Back to available exams");
        back.type = "button";
        back.addEventListener("click", () => {
            session.hidden = true;
            emptyState.hidden = false;
            loadExams();
        });
        wrapper.append(back);
        session.append(wrapper);
        session.hidden = false;
        emptyState.hidden = true;
        loadExams();
    }

    function renderQuestions(attempt) {
        activeAttemptId = attempt.attempt_id;
        activeAnswers = {};
        submitting = false;
        document.body.classList.add("exam-attempt-active");
        attempt.questions.forEach((question) => {
            activeAnswers[question.id] = question.question_type === "desc"
                ? question.descriptive_text
                : question.selected_option_id;
        });
        session.replaceChildren();

        const header = element("section", "exam-session-header");
        const headingGroup = element("div");
        const typeLabel = attempt.exam.exam_type === "mix"
            ? "MCQ + descriptive"
            : attempt.exam.exam_type === "desc" ? "Descriptive" : "MCQ";
        const modeLabel = attempt.exam.delivery_mode === "live"
            ? "Live · one attempt"
            : "Practice";
        headingGroup.append(
            element("span", "exam-attempt-kicker", `ATTEMPT #${attempt.attempt_number}`),
            element("h2", "", attempt.exam.title),
            element("p", "", `${typeLabel} · ${modeLabel}`),
            element("p", "", `${attempt.questions.length} questions · ${attempt.exam.total_marks} marks`),
        );
        headingGroup.append(element(
            "p",
            "exam-focus-warning",
            "Stay on this tab. Leaving it will submit your attempt automatically.",
        ));
        header.append(headingGroup);
        const timer = element("div", "exam-attempt-timer");
        timer.append(element("i", "bi bi-clock"));
        const timerText = element("strong", "", "--:--");
        timerText.id = "examTimer";
        timer.append(timerText);
        header.append(timer);
        session.append(header);
        if (attempt.exam.instructions) {
            session.append(element("p", "exam-session-instructions", attempt.exam.instructions));
        }

        activeAttemptQuestions = attempt.questions;
        const navigation = element("section", "exam-question-navigation");
        const navigationHeading = element("div", "exam-question-navigation-heading");
        navigationHeading.append(
            element("strong", "", "Question navigator"),
            element("span", "", "Select a number to jump to that question"),
        );
        const progress = element("p", "exam-question-progress", "");
        progress.dataset.questionProgress = "true";
        const palette = element("div", "exam-question-palette");
        attempt.questions.forEach((question, index) => {
            const jumpButton = element("button", "exam-question-jump", String(index + 1));
            jumpButton.type = "button";
            jumpButton.dataset.questionTarget = String(question.id);
            jumpButton.setAttribute("aria-label", `Go to question ${index + 1}`);
            jumpButton.addEventListener("click", () => {
                const target = document.getElementById(`exam-question-${question.id}`);
                if (target) {
                    target.scrollIntoView({ behavior: "smooth", block: "center" });
                    target.focus({ preventScroll: true });
                }
            });
            palette.append(jumpButton);
        });
        navigation.append(navigationHeading, progress, palette);
        session.append(navigation);

        const status = element("p", "exam-save-status", "All answers saved");
        status.dataset.saveStatus = "true";
        session.append(status);

        const form = element("div", "exam-question-list");
        attempt.questions.forEach((question, index) => {
            const card = element("fieldset", "exam-question-card");
            card.id = `exam-question-${question.id}`;
            card.tabIndex = -1;
            const legend = element("legend");
            legend.append(
                element("span", "exam-question-number", `Question ${index + 1}`),
                element("span", "exam-question-marks", `${question.marks} mark${question.marks === 1 ? "" : "s"}`),
            );
            card.append(legend, element("p", "exam-question-text", question.text));
            if (question.question_type === "desc") {
                const answer = element("textarea", "exam-answer-textarea");
                answer.name = `answer_${question.id}`;
                answer.rows = 5;
                answer.maxLength = 10000;
                answer.placeholder = "Write your answer here...";
                answer.value = activeAnswers[question.id] || "";
                answer.addEventListener("input", () => {
                    activeAnswers[question.id] = answer.value;
                    refreshQuestionNavigation();
                    scheduleSave();
                });
                card.append(answer);
            } else {
                const options = element("div", "exam-answer-options");
                question.options.forEach((option) => {
                    const label = element("label", "exam-answer-option");
                    const input = element("input");
                    input.type = "radio";
                    input.name = `answer_${question.id}`;
                    input.value = String(option.id);
                    input.checked = String(activeAnswers[question.id]) === String(option.id);
                    input.addEventListener("change", () => {
                        activeAnswers[question.id] = option.id;
                        refreshQuestionNavigation();
                        scheduleSave();
                    });
                    label.append(input, element("span", "", option.text));
                    options.append(label);
                });
                card.append(options);
            }
            form.append(card);
        });
        session.append(form);
        refreshQuestionNavigation();

        const footer = element("div", "exam-session-actions");
        const saveButton = element("button", "exam-session-secondary", "Save now");
        saveButton.type = "button";
        saveButton.addEventListener("click", () => queueSave().catch(() => undefined));
        const submitButton = element("button", "exam-session-submit", "Submit exam");
        submitButton.type = "button";
        submitButton.addEventListener("click", () => submitExam(false));
        footer.append(saveButton, submitButton);
        session.append(footer);

        emptyState.hidden = true;
        session.hidden = false;
        const deadline = Date.parse(attempt.deadline);
        let fallbackSeconds = Math.max(0, attempt.remaining_seconds);
        function tick() {
            const seconds = Number.isNaN(deadline)
                ? fallbackSeconds
                : Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
            const minutes = Math.floor(seconds / 60);
            const remainder = seconds % 60;
            timerText.textContent = `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
            const warningThreshold = Math.min(
                300,
                Math.max(60, attempt.exam.duration_minutes * 6),
            );
            timer.classList.toggle("timer-warning", seconds <= warningThreshold);
            if (seconds <= 0) {
                submitExam(true);
                return;
            }
            if (Number.isNaN(deadline)) {
                fallbackSeconds -= 1;
            }
        }
        window.clearInterval(clockTimer);
        tick();
        clockTimer = window.setInterval(tick, 1000);
    }

    async function submitExam(isTimedOut, isTabSwitch = false) {
        if (!activeAttemptId || submitting) {
            return;
        }
        if (!isTimedOut && !isTabSwitch) {
            const unanswered = activeAttemptQuestions.filter((question) => {
                const answer = activeAnswers[question.id];
                return question.question_type === "desc"
                    ? !String(answer || "").trim()
                    : answer === null || answer === undefined || answer === "";
            }).length;
            const confirmation = unanswered
                ? `You have ${unanswered} unanswered question${unanswered === 1 ? "" : "s"}. Submit anyway? You cannot change answers after submission.`
                : "Submit this exam now? You cannot change answers after submission.";
            if (!window.confirm(confirmation)) {
                return;
            }
        }
        submitting = true;
        window.clearInterval(clockTimer);
        const submitButton = session.querySelector(".exam-session-submit");
        if (submitButton) {
            submitButton.disabled = true;
            submitButton.textContent = isTimedOut ? "Time ended. Submitting..." : "Submitting...";
        }
        try {
            const result = await requestJson(
                endpoint(hub.dataset.submitUrlTemplate, activeAttemptId),
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        ...(isTabSwitch ? { "X-Exam-Tab-Switch": "true" } : {}),
                    },
                    body: JSON.stringify(currentAnswerPayload()),
                },
            );
            const message = isTabSwitch
                ? "You left the exam tab. Your attempt was submitted automatically."
                : isTimedOut || result.timed_out
                ? "Time ended. Your saved answers were submitted."
                : result.result.is_graded
                    ? "Your answers were checked immediately."
                    : "MCQ answers were checked. Descriptive answers are awaiting teacher review.";
            renderResult(result.result, message);
        } catch (error) {
            submitting = false;
            if (submitButton) {
                submitButton.disabled = false;
                submitButton.textContent = "Submit exam";
            }
            showMessage(error.message);
        }
    }

    async function openExam(examId) {
        if (activeAttemptId) {
            try {
                await queueSave();
            } catch {
                showMessage("Answers could not be saved. Check your connection before switching exams.");
                return;
            }
        }
        session.replaceChildren(element("p", "exam-hub-message", "Loading exam questions..."));
        session.hidden = false;
        emptyState.hidden = true;
        try {
            const attempt = await requestJson(
                endpoint(hub.dataset.startUrlTemplate, examId),
                { method: "POST" },
            );
            if (attempt.submitted) {
                renderResult(attempt.result, attempt.message);
                return;
            }
            renderQuestions(attempt);
        } catch (error) {
            if (error.data && error.data.result) {
                renderResult(error.data.result, error.message);
            } else {
                showMessage(error.message);
            }
        }
    }

    async function viewLatestResult(attemptId) {
        try {
            const data = await requestJson(endpoint(hub.dataset.resultUrlTemplate, attemptId));
            renderResult(data.result, "This is your latest submitted result.");
        } catch (error) {
            showMessage(error.message);
        }
    }

    function renderExamCards(exams) {
        picker.replaceChildren();
        if (!exams.length) {
            picker.append(element("p", "exam-hub-message", "No online exams are available yet."));
            return;
        }

        exams.forEach((exam) => {
            const card = element("article", "exam-picker-card");
            const details = element("div", "exam-picker-card-details");
            const typeLabel = exam.exam_type === "mix"
                ? "MCQ + descriptive"
                : exam.exam_type === "desc" ? "Descriptive" : "MCQ";
            const modeLabel = exam.delivery_mode === "live"
                ? "Live · one attempt"
                : "Practice";
            details.append(
                element("span", "exam-picker-subject", exam.subject),
                element("h3", "", exam.title),
                ...(exam.target_class ? [element("p", "exam-picker-class", exam.target_class)] : []),
                element("p", "", `${typeLabel} · ${modeLabel}`),
                element("p", "", `${exam.question_count} questions · ${exam.duration_minutes} min · ${exam.total_marks} marks`),
            );
            if (exam.scheduled_start) {
                const schedule = scheduleFormatter.format(new Date(exam.scheduled_start));
                details.append(element(
                    "p",
                    "exam-picker-schedule",
                    `${exam.is_scheduled ? "Opens" : "Scheduled"} · ${schedule}`,
                ));
            }
            const attemptsText = exam.attempt_limit === null
                ? `${exam.attempt_count} attempt${exam.attempt_count === 1 ? "" : "s"} · Unlimited`
                : `${exam.attempt_count} of ${exam.attempt_limit} attempts used`;
            details.append(element("small", "exam-picker-attempts", attemptsText));

            const button = element("button", "exam-picker-action");
            button.type = "button";
            if (exam.in_progress) {
                button.textContent = "Resume exam";
                button.addEventListener("click", () => openExam(exam.id));
            } else if (exam.is_scheduled && !exam.attempt_limit_reached) {
                button.textContent = "Opens at scheduled time";
                button.disabled = true;
            } else if (exam.can_attempt) {
                button.textContent = exam.attempt_count ? "Start next attempt" : "Start exam";
                button.addEventListener("click", () => openExam(exam.id));
            } else if (exam.latest_attempt_id) {
                button.textContent = "View latest result";
                button.addEventListener("click", () => viewLatestResult(exam.latest_attempt_id));
            } else {
                button.textContent = "Attempts used";
                button.disabled = true;
            }
            card.append(details, button);
            picker.append(card);
        });
    }

    async function loadExams() {
        picker.replaceChildren(element("p", "exam-hub-message", "Loading exams..."));
        try {
            const data = await requestJson(hub.dataset.listUrl);
            renderExamCards(data.exams);
            const selectedExamId = hub.dataset.selectedExam;
            if (selectedExamId && data.exams.some((exam) => String(exam.id) === selectedExamId)) {
                hub.dataset.selectedExam = "";
                openExam(selectedExamId);
            }
        } catch (error) {
            picker.replaceChildren(element("p", "exam-hub-message notice-error", error.message));
        }
    }

    function refreshQuestionNavigation() {
        const buttons = session.querySelectorAll("[data-question-target]");
        let answeredCount = 0;
        activeAttemptQuestions.forEach((question, index) => {
            const answer = activeAnswers[question.id];
            const answered = question.question_type === "desc"
                ? Boolean(String(answer || "").trim())
                : answer !== null && answer !== undefined && answer !== "";
            if (answered) {
                answeredCount += 1;
            }
            const button = buttons[index];
            if (button) {
                button.classList.toggle("question-answered", answered);
                button.setAttribute(
                    "aria-label",
                    `Question ${index + 1}, ${answered ? "answered" : "not answered"}`,
                );
            }
        });
        const progress = session.querySelector("[data-question-progress]");
        if (progress) {
            progress.textContent = `${answeredCount} of ${activeAttemptQuestions.length} answered`;
        }
    }

    window.addEventListener("beforeunload", (event) => {
        if (activeAttemptId && !submitting) {
            event.preventDefault();
            event.returnValue = "";
        }
    });

    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "hidden" && activeAttemptId && !submitting) {
            window.clearTimeout(saveTimer);
            submitExam(false, true);
        }
    });

    loadExams();
})();
