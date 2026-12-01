(() => {
  document.querySelectorAll(".logout-form").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (form.dataset.logoutConfirmed === "true") {
        delete form.dataset.logoutConfirmed;
        return;
      }

      event.preventDefault();
      const returnFocus = document.activeElement;
      const backdrop = document.createElement("div");
      backdrop.className = "logout-dialog-backdrop";
      backdrop.innerHTML = `
        <section class="logout-dialog" role="alertdialog" aria-modal="true" aria-labelledby="logout-dialog-title" aria-describedby="logout-dialog-description">
          <button class="logout-dialog-close" type="button" aria-label="Tutup dialog">×</button>
          <div class="logout-dialog-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" focusable="false">
              <path d="M10.27 3.85a2 2 0 0 1 3.46 0l8.02 13.9A2 2 0 0 1 20.02 20H3.98a2 2 0 0 1-1.73-3l8.02-13.15Z" fill="currentColor"/>
              <path d="M12 8v5" stroke="white" stroke-width="2" stroke-linecap="round"/>
              <circle cx="12" cy="16.5" r="1" fill="white"/>
            </svg>
          </div>
          <h2 id="logout-dialog-title">Yakin ingin keluar?</h2>
          <p class="logout-dialog-description" id="logout-dialog-description">Sesi akunmu akan diakhiri. Kamu bisa masuk kembali kapan saja.</p>
          <div class="logout-dialog-actions">
            <button class="logout-dialog-confirm" type="button">Ya</button>
            <button class="logout-dialog-cancel" type="button">Tidak</button>
          </div>
        </section>`;
      document.body.append(backdrop);
      document.body.classList.add("logout-dialog-open");

      const closeButton = backdrop.querySelector(".logout-dialog-close");
      const cancelButton = backdrop.querySelector(".logout-dialog-cancel");
      const confirmButton = backdrop.querySelector(".logout-dialog-confirm");
      const focusableButtons = [closeButton, confirmButton, cancelButton];

      const closeDialog = () => {
        backdrop.remove();
        document.body.classList.remove("logout-dialog-open");
        document.removeEventListener("keydown", handleKeydown);
        returnFocus.focus();
      };
      const handleKeydown = (keyEvent) => {
        if (keyEvent.key === "Escape") {
          closeDialog();
          return;
        }
        if (keyEvent.key !== "Tab") return;
        const firstButton = focusableButtons[0];
        const lastButton = focusableButtons[focusableButtons.length - 1];
        if (keyEvent.shiftKey && document.activeElement === firstButton) {
          keyEvent.preventDefault();
          lastButton.focus();
        } else if (!keyEvent.shiftKey && document.activeElement === lastButton) {
          keyEvent.preventDefault();
          firstButton.focus();
        }
      };

      closeButton.addEventListener("click", closeDialog);
      cancelButton.addEventListener("click", closeDialog);
      backdrop.addEventListener("click", (clickEvent) => {
        if (clickEvent.target === backdrop) closeDialog();
      });
      confirmButton.addEventListener("click", () => {
        closeDialog();
        form.dataset.logoutConfirmed = "true";
        form.requestSubmit();
      });
      document.addEventListener("keydown", handleKeydown);
      cancelButton.focus();
    });
  });
})();
