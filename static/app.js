document.addEventListener("DOMContentLoaded", () => {
  const questionList = document.querySelector("#question-list");
  const questionTemplate = document.querySelector("#question-template");
  const addQuestionButton = document.querySelector("[data-add-question]");

  function refreshQuestionNumbers() {
    if (!questionList) return;
    questionList.querySelectorAll(".question-editor").forEach((card, index) => {
      const number = card.querySelector(".question-number");
      if (number) number.textContent = String(index + 1);
    });
  }

  if (addQuestionButton && questionTemplate && questionList) {
    addQuestionButton.addEventListener("click", () => {
      questionList.append(questionTemplate.content.cloneNode(true));
      refreshQuestionNumbers();
      questionList.lastElementChild?.querySelector("textarea")?.focus();
    });
    questionList.addEventListener("click", (event) => {
      const removeButton = event.target.closest("[data-remove-question]");
      if (!removeButton) return;
      removeButton.closest(".question-editor").remove();
      refreshQuestionNumbers();
    });
  }

  document.querySelectorAll("[data-dashboard-filter]").forEach((input) => {
    const list = document.querySelector(
      `[data-filter-list="${input.dataset.dashboardFilter}"]`
    );
    if (!list) return;
    const items = Array.from(list.querySelectorAll("[data-filter-item]"));
    const emptyState = list.querySelector("[data-filter-empty]");
    input.addEventListener("input", () => {
      const query = input.value.trim().toLocaleLowerCase();
      let visibleCount = 0;
      items.forEach((item) => {
        const matches = item.dataset.search.toLocaleLowerCase().includes(query);
        item.hidden = !matches;
        if (matches) visibleCount += 1;
      });
      if (emptyState) emptyState.hidden = visibleCount > 0;
    });
  });

  const exam = document.querySelector("[data-exam]");
  if (!exam) return;

  let answers = {};
  let flagged = new Set();
  try {
    answers = JSON.parse(exam.dataset.answers || "{}");
    flagged = new Set(JSON.parse(exam.dataset.flagged || "[]").map(String));
  } catch {
    answers = {};
    flagged = new Set();
  }

  const panels = Array.from(exam.querySelectorAll("[data-question-panel]"));
  const palette = Array.from(exam.querySelectorAll("[data-question-index]"));
  const answerCount = exam.querySelector("[data-answered-count]");
  const status = exam.querySelector("[data-save-status]");
  const error = exam.querySelector("[data-exam-error]");
  const previous = exam.querySelector("[data-previous]");
  const next = exam.querySelector("[data-next]");
  const submitButton = exam.querySelector("[data-submit-exam]");
  const submitModal = document.querySelector("[data-submit-modal]");
  let activeIndex = 0;
  let remaining = Number(document.querySelector("[data-exam-timer]")?.dataset.remaining || 0);
  let saveTimeout;
  let submitting = false;

  function countAnswers() {
    return Object.keys(answers).length;
  }

  function renderQuestion() {
    panels.forEach((panel, index) => {
      panel.hidden = index !== activeIndex;
      panel.querySelectorAll("[data-question-id]").forEach((input) => {
        input.checked = answers[String(input.dataset.questionId)] === input.value;
      });
      palette[index].classList.toggle("palette-current", index === activeIndex);
      palette[index].classList.toggle(
        "palette-answered",
        Boolean(answers[panel.querySelector("[data-question-id]")?.dataset.questionId])
      );
      const questionId = panel.querySelector("[data-question-id]")?.dataset.questionId;
      palette[index].classList.toggle("palette-flagged", flagged.has(String(questionId)));
      const flagButton = panel.querySelector("[data-flag-question]");
      const isFlagged = flagged.has(String(questionId));
      flagButton.setAttribute("aria-pressed", String(isFlagged));
      flagButton.classList.toggle("is-flagged", isFlagged);
      flagButton.querySelector("span").textContent = isFlagged ? "Remove review flag" : "Mark for review";
    });
    answerCount.textContent = String(countAnswers());
    previous.disabled = activeIndex === 0;
    next.disabled = activeIndex === panels.length - 1;
  }

  function payload() {
    return { answers, flagged: Array.from(flagged) };
  }

  async function saveAnswers() {
    status.textContent = "Saving answers…";
    try {
      const response = await fetch(exam.dataset.saveUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload()),
      });
      const result = await response.json();
      if (result.score_url) {
        window.location.assign(result.score_url);
        return;
      }
      if (!response.ok) throw new Error(result.error || "Could not save your answers.");
      status.textContent = "All changes saved.";
      status.classList.remove("save-error");
    } catch (saveError) {
      status.textContent = saveError.message || "Could not save your answers. Please retry.";
      status.classList.add("save-error");
    }
  }

  function scheduleSave() {
    status.textContent = "Unsaved changes";
    window.clearTimeout(saveTimeout);
    saveTimeout = window.setTimeout(saveAnswers, 250);
  }

  async function submitExam(automatic) {
    if (submitting) return;
    submitting = true;
    window.clearTimeout(saveTimeout);
    submitButton.disabled = true;
    if (automatic) status.textContent = "Time is up. Submitting your answers…";
    try {
      const response = await fetch(exam.dataset.submitUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload()),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Your quiz could not be submitted.");
      window.location.assign(result.score_url || exam.dataset.scoreUrl);
    } catch (submitError) {
      submitting = false;
      submitButton.disabled = false;
      if (error) {
        error.hidden = false;
        error.textContent = `${submitError.message} Check your connection and try submitting again.`;
      }
      if (automatic) status.textContent = "Submission did not complete. Please submit again.";
    }
  }

  exam.addEventListener("change", (event) => {
    const radio = event.target.closest("[data-question-id]");
    if (!radio) return;
    answers[String(radio.dataset.questionId)] = radio.value;
    renderQuestion();
    scheduleSave();
  });

  palette.forEach((button) => {
    button.addEventListener("click", () => {
      activeIndex = Number(button.dataset.questionIndex);
      renderQuestion();
    });
  });
  previous.addEventListener("click", () => {
    activeIndex = Math.max(0, activeIndex - 1);
    renderQuestion();
  });
  next.addEventListener("click", () => {
    activeIndex = Math.min(panels.length - 1, activeIndex + 1);
    renderQuestion();
  });
  exam.querySelectorAll("[data-flag-question]").forEach((button) => {
    button.addEventListener("click", () => {
      const questionId = panels[Number(button.dataset.flagQuestion)]
        .querySelector("[data-question-id]").dataset.questionId;
      if (flagged.has(String(questionId))) flagged.delete(String(questionId));
      else flagged.add(String(questionId));
      renderQuestion();
      scheduleSave();
    });
  });
  submitButton.addEventListener("click", () => {
    document.querySelector("[data-modal-answered]").textContent = String(countAnswers());
    submitModal.hidden = false;
    submitModal.querySelector("[data-confirm-submit]").focus();
  });
  submitModal.querySelector("[data-cancel-submit]").addEventListener("click", () => {
    submitModal.hidden = true;
    submitButton.focus();
  });
  submitModal.querySelector("[data-confirm-submit]").addEventListener("click", () => {
    submitModal.hidden = true;
    submitExam(false);
  });
  document.querySelector("[data-timer-display]").textContent = formatTime(remaining);
  renderQuestion();

  const timer = window.setInterval(() => {
    remaining = Math.max(0, remaining - 1);
    document.querySelector("[data-timer-display]").textContent = formatTime(remaining);
    document.querySelector("[data-exam-timer]").classList.toggle("timer-warning", remaining <= 60);
    if (remaining === 0) {
      window.clearInterval(timer);
      submitExam(true);
    }
  }, 1000);
});

function formatTime(seconds) {
  const minutes = Math.floor(seconds / 60);
  const remainder = seconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
}
