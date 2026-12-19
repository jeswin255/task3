document.addEventListener("click", (event) => {
  const closeButton = event.target.closest(".message-close");
  if (closeButton) {
    closeButton.closest(".message").remove();
  }
});

document.addEventListener("submit", (event) => {
  const form = event.target;
  if (form.matches("[data-confirm]") && !window.confirm(form.dataset.confirm)) {
    event.preventDefault();
    return;
  }
  if (form.method.toLowerCase() !== "post") return;
  if (form.dataset.submitting === "true") {
    event.preventDefault();
    return;
  }
  form.dataset.submitting = "true";
  form.setAttribute("aria-busy", "true");
  if (event.submitter) {
    event.submitter.disabled = true;
    event.submitter.classList.add("is-loading");
  }
});

document.querySelectorAll(".message").forEach((message) => {
  window.setTimeout(() => {
    if (message.isConnected) message.classList.add("message-fade");
  }, 6500);
});
