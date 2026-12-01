(() => {
  document.querySelectorAll('input[type="password"]').forEach((input) => {
    const wrapper = document.createElement("div");
    wrapper.className = "password-input-wrap";
    input.before(wrapper);
    wrapper.append(input);

    const button = document.createElement("button");
    button.type = "button";
    button.className = "password-toggle";
    button.setAttribute("aria-label", "Tampilkan kata sandi");
    button.setAttribute("title", "Tampilkan kata sandi");
    button.textContent = "◉";
    button.hidden = input.value.length === 0;
    wrapper.append(button);

    input.addEventListener("input", () => {
      button.hidden = input.value.length === 0;
    });

    button.addEventListener("click", () => {
      const visible = input.type === "text";
      input.type = visible ? "password" : "text";
      button.setAttribute("aria-label", visible ? "Tampilkan kata sandi" : "Sembunyikan kata sandi");
      button.setAttribute("title", visible ? "Tampilkan kata sandi" : "Sembunyikan kata sandi");
      button.textContent = visible ? "◉" : "○";
      input.focus();
    });
  });
})();
