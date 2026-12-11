document.addEventListener("DOMContentLoaded", () => {
  const panel = document.querySelector("[data-application-id]");
  if (!panel) return;
  const id = Number(panel.dataset.applicationId);
  const feedback = document.getElementById("admissions-feedback");

  function inform(text, error = false) {
    if (!feedback) return;
    feedback.textContent = text;
    feedback.style.color = error ? "#AB0520" : "#166534";
  }

  function serverError(body, status) {
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) {
      return body.detail.map(item => item.msg || "Invalid field").join("; ");
    }
    return "Request failed (HTTP " + status + ").";
  }

  async function send(path, options = {}) {
    const response = await fetch("/api/admissions/" + encodeURIComponent(id) + "/" + path, {
      method: "POST",
      credentials: "same-origin",
      ...options
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(serverError(body, response.status));
  }

  async function submitAction(button, pendingMessage, fallbackMessage, submit) {
    button.disabled = true;
    inform(pendingMessage);
    try {
      await submit();
      window.location.reload();
    } catch (error) {
      inform(error.message || fallbackMessage, true);
      button.disabled = false;
    }
  }

  function wireClick(selector, path, confirmation) {
    const button = document.querySelector(selector);
    if (!button) return;
    button.addEventListener("click", () => {
      if (confirmation && !window.confirm(confirmation)) return;
      return submitAction(
        button, "Saving changes...", "Unable to process request", () => send(path)
      );
    });
  }

  wireClick(
    "#send-official-notice",
    "official-notice",
    "Send the final admission decision email and prepare a printable letter? This action cannot be undone."
  );
  wireClick(
    "#process-intent",
    "process-intent",
    "Confirm the applicant officially notified Graduate College of acceptance? The application status will change to Intent to Matriculate."
  );

  const recordForm = document.getElementById("create-student-record-form");
  if (recordForm) recordForm.addEventListener("submit", event => {
    event.preventDefault();
    if (!recordForm.reportValidity()) return;
    const button = recordForm.querySelector("button[type='submit']");
    return submitAction(
      button,
      "Creating admitted student record...",
      "Student record could not be created",
      () => send("student-record", {
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          tuition_classification: new FormData(recordForm).get("tuition_classification")
        })
      })
    );
  });

  const transcriptForm = document.getElementById("official-transcript-form");
  if (transcriptForm) transcriptForm.addEventListener("submit", event => {
    event.preventDefault();
    if (!transcriptForm.reportValidity()) return;
    const button = transcriptForm.querySelector("button[type='submit']");
    const data = new FormData(transcriptForm);
    return submitAction(
      button,
      "Storing verified transcript...",
      "Transcript could not be saved",
      () => send("official-transcript", {body: data})
    );
  });
});
