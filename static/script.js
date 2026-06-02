let currentAuthStep = "send";
let currentAuthMode = "password";
let pendingPasswordResetEmail = "";

function getDigits(value) {
  return (value || "").replace(/\D/g, "");
}

function formatMoney(value) {
  const digits = getDigits(value).slice(0, 15);
  return digits ? Number(digits).toLocaleString("ru-RU") : "";
}

function formatAdminPrice(value) {
  const formatted = formatMoney(value);
  return formatted ? formatted + " ₽" : "";
}

function getShortMoney(value, prefix) {
  const digits = getDigits(value);
  if (!digits) return "";

  const number = Number(digits);
  let formatted;
  if (number >= 1000000000000) {
    const trillions = number / 1000000000000;
    formatted = (Number.isInteger(trillions) ? trillions : trillions.toFixed(1).replace(".", ",")) + " трлн";
  } else if (number >= 1000000000) {
    const billions = number / 1000000000;
    formatted = (Number.isInteger(billions) ? billions : billions.toFixed(1).replace(".", ",")) + " млрд";
  } else if (number >= 1000000) {
    const millions = number / 1000000;
    formatted = (Number.isInteger(millions) ? millions : millions.toFixed(1).replace(".", ",")) + " млн";
  } else if (number >= 1000) {
    formatted = Math.round(number / 1000) + " тыс";
  } else {
    formatted = number.toLocaleString("ru-RU");
  }

  return (prefix ? prefix + " " : "") + formatted + " ₽";
}

function getPriceInputPrefix(input) {
  return input.name === "price" || input.name === "price_to" ? "до" : "от";
}

function setAuthMessage(text, color) {
  const statusMessage = document.getElementById("auth-status-message");
  if (!statusMessage) return;

  statusMessage.textContent = text || "";
  statusMessage.style.color = color || "#28a745";
}

function setAuthHeader(title, subtitle) {
  const modalTitle = document.getElementById("auth-modal-title");
  const modalSubtitle = document.getElementById("auth-modal-subtitle");

  if (modalTitle) modalTitle.textContent = title;
  if (modalSubtitle) modalSubtitle.textContent = subtitle;
}

function getPasswordStrength(password) {
  const checks = [
    { ok: password.length >= 8, text: "минимум 8 символов" },
    { ok: /[a-zа-я]/.test(password), text: "строчную букву" },
    { ok: /[A-ZА-Я]/.test(password), text: "заглавную букву" },
    { ok: /\d/.test(password), text: "цифру" },
    { ok: /[^A-Za-zА-Яа-я0-9]/.test(password), text: "спецсимвол" }
  ];
  const score = checks.filter((check) => check.ok).length;
  const missing = checks.filter((check) => !check.ok).map((check) => check.text);

  if (!password) {
    return { level: "weak", label: "Введите пароль", hint: "Минимум 8 символов, цифра и буквы разного регистра." };
  }
  if (score <= 2) {
    return { level: "weak", label: "Ненадежный пароль", hint: "Добавьте: " + missing.slice(0, 3).join(", ") + "." };
  }
  if (score === 3) {
    return { level: "fair", label: "Средний пароль", hint: "Лучше добавить: " + missing.slice(0, 2).join(", ") + "." };
  }
  if (score === 4) {
    return { level: "good", label: "Хороший пароль", hint: missing.length ? "Для максимальной защиты добавьте: " + missing[0] + "." : "Пароль выглядит хорошо." };
  }
  return { level: "strong", label: "Отличный пароль", hint: "Пароль выглядит надежно." };
}

function updatePasswordStrength() {
  const passwordInput = document.getElementById("auth-password");
  const strengthBox = document.getElementById("auth-password-strength");
  const strengthLabel = document.getElementById("auth-password-strength-label");
  const strengthHint = document.getElementById("auth-password-strength-hint");

  if (!passwordInput || !strengthBox) return;

  const strength = getPasswordStrength(passwordInput.value || "");
  strengthBox.className = "password-strength " + strength.level;
  if (strengthLabel) strengthLabel.textContent = strength.label;
  if (strengthHint) strengthHint.textContent = strength.hint;
}

function setPasswordStrengthVisible(isVisible) {
  const strengthBox = document.getElementById("auth-password-strength");
  if (!strengthBox) return;
  strengthBox.style.display = isVisible ? "grid" : "none";
  if (isVisible) updatePasswordStrength();
}

function startAuthCooldown(seconds) {
  const actionBtn = document.getElementById("auth-action-btn");
  if (!actionBtn || !seconds) return;

  let remaining = seconds;
  actionBtn.disabled = true;
  actionBtn.textContent = "Повторить через " + remaining + " сек";

  const timer = setInterval(function () {
    remaining -= 1;

    if (remaining <= 0) {
      clearInterval(timer);
      actionBtn.disabled = false;
      actionBtn.textContent = currentAuthMode === "password" || currentAuthStep === "verify" ? "Войти" : "Получить код";
      return;
    }

    actionBtn.textContent = "Повторить через " + remaining + " сек";
  }, 1000);
}

function resetAuthModal() {
  const phoneInput = document.getElementById("auth-phone");
  const emailInput = document.getElementById("auth-email");
  const passwordLoginInput = document.getElementById("auth-password-login");
  const passwordInput = document.getElementById("auth-password");
  const registerConfirmInput = document.getElementById("auth-register-confirm");
  const codeInput = document.getElementById("auth-code");
  const actionBtn = document.getElementById("auth-action-btn");
  const toggleBtn = document.getElementById("auth-toggle-btn");
  const createAccountBtn = document.getElementById("auth-create-account-btn");
  const forgotBtn = document.getElementById("auth-forgot-btn");

  currentAuthStep = "send";
  currentAuthMode = "password";
  pendingPasswordResetEmail = "";
  setAuthMessage("");
  setAuthHeader("Вход в аккаунт", "Введите данные для авторизации");

  if (phoneInput) {
    phoneInput.style.display = "none";
    phoneInput.value = "";
  }
  if (emailInput) {
    emailInput.style.display = "none";
    emailInput.value = "";
  }
  if (passwordLoginInput) {
    passwordLoginInput.style.display = "block";
    passwordLoginInput.type = "text";
    passwordLoginInput.placeholder = "Email или логин";
    passwordLoginInput.autocomplete = "username";
    passwordLoginInput.value = "";
  }
  if (passwordInput) {
    passwordInput.style.display = "block";
    passwordInput.placeholder = "Пароль";
    passwordInput.autocomplete = "current-password";
    passwordInput.value = "";
  }
  if (registerConfirmInput) {
    registerConfirmInput.style.display = "none";
    registerConfirmInput.placeholder = "Повторите пароль";
    registerConfirmInput.value = "";
  }
  if (codeInput) {
    codeInput.style.display = "none";
    codeInput.value = "";
  }
  if (actionBtn) {
    actionBtn.disabled = false;
    actionBtn.textContent = "Войти";
  }
  if (toggleBtn) {
    toggleBtn.textContent = "Вернуться к паролю";
    toggleBtn.style.display = "none";
  }
  if (createAccountBtn) {
    createAccountBtn.textContent = "Создать аккаунт";
    createAccountBtn.style.display = "flex";
  }
  if (forgotBtn) {
    forgotBtn.style.display = "inline-flex";
  }
  setPasswordStrengthVisible(false);
}

function openAuth() {
  const authModal = document.getElementById("auth-modal");
  if (!authModal) return;

  resetAuthModal();
  authModal.style.display = "flex";
}

async function openAccountPasswordChange() {
  const authModal = document.getElementById("auth-modal");
  const emailInput = document.getElementById("auth-email");
  const phoneInput = document.getElementById("auth-phone");
  const passwordLoginInput = document.getElementById("auth-password-login");
  const passwordInput = document.getElementById("auth-password");
  const registerConfirmInput = document.getElementById("auth-register-confirm");
  const codeInput = document.getElementById("auth-code");
  const actionBtn = document.getElementById("auth-action-btn");
  const toggleBtn = document.getElementById("auth-toggle-btn");
  const createAccountBtn = document.getElementById("auth-create-account-btn");
  const forgotBtn = document.getElementById("auth-forgot-btn");

  if (!authModal) return;

  resetAuthModal();
  authModal.style.display = "flex";
  currentAuthMode = "code";
  currentAuthStep = "send";
  setAuthHeader("Смена пароля", "Отправляем код на привязанную почту.");
  setAuthMessage("");

  if (phoneInput) phoneInput.style.display = "none";
  if (passwordLoginInput) passwordLoginInput.style.display = "none";
  if (passwordInput) passwordInput.style.display = "none";
  if (registerConfirmInput) registerConfirmInput.style.display = "none";
  if (codeInput) codeInput.style.display = "none";
  if (emailInput) emailInput.style.display = "none";
  if (toggleBtn) {
    toggleBtn.textContent = "Вернуться ко входу";
    toggleBtn.style.display = "block";
  }
  if (createAccountBtn) createAccountBtn.style.display = "none";
  if (forgotBtn) forgotBtn.style.display = "none";
  if (actionBtn) {
    actionBtn.disabled = true;
    actionBtn.textContent = "Отправляем код...";
  }

  try {
    const response = await fetch("/api/account/password-code", {
      method: "POST",
      headers: { "Content-Type": "application/json" }
    });
    const result = await response.json();

    if (!result.success) {
      if (actionBtn) {
        actionBtn.disabled = false;
        actionBtn.textContent = "Получить код";
      }
      setAuthMessage(result.message || "Не удалось отправить код", "#dc3545");
      if (result.retry_after) startAuthCooldown(result.retry_after);
      return;
    }

    if (emailInput) {
      emailInput.dataset.authIdentifier = result.email || "";
      emailInput.value = result.email || "";
    }
    if (codeInput) codeInput.style.display = "block";
    if (actionBtn) {
      actionBtn.disabled = false;
      actionBtn.textContent = "Подтвердить код";
    }
    currentAuthStep = "verify";
    setAuthHeader("Подтверждение кода", "Введите код, который мы отправили на привязанную почту.");
    setAuthMessage(result.message || "Код отправлен на email", "#28a745");
  } catch (error) {
    if (actionBtn) {
      actionBtn.disabled = false;
      actionBtn.textContent = "Получить код";
    }
    setAuthMessage("Сервер восстановления временно недоступен", "#dc3545");
  }
}

function closeAuth() {
  const authModal = document.getElementById("auth-modal");
  if (authModal) authModal.style.display = "none";
}

function openRequestModal() {
  const requestModal = document.getElementById("request-modal");
  preparePhoneInputs(requestModal);

  if (requestModal) requestModal.style.display = "flex";
}

function closeRequestModal() {
  const requestModal = document.getElementById("request-modal");
  if (requestModal) requestModal.style.display = "none";
}

function openPropertyRequestModal() {
  const propertyRequestModal = document.getElementById("property-request-modal");
  preparePhoneInputs(propertyRequestModal);

  if (propertyRequestModal) propertyRequestModal.style.display = "flex";
}

function closePropertyRequestModal() {
  const propertyRequestModal = document.getElementById("property-request-modal");
  if (propertyRequestModal) propertyRequestModal.style.display = "none";
}

function showPropertyPhone() {
  const panel = document.getElementById("property-phone-panel");
  if (!panel) return;

  panel.hidden = false;
  panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function startPageTransition(callback) {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (reduceMotion) {
    callback();
    return;
  }

  document.body.classList.add("page-leaving");
  window.setTimeout(callback, 180);
}

function isSamePageHashLink(link) {
  const url = new URL(link.href, window.location.href);
  return url.pathname === window.location.pathname && url.search === window.location.search && url.hash;
}

function shouldAnimateLink(link, event) {
  if (!link || event.defaultPrevented) return false;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false;
  if (link.target && link.target !== "_self") return false;
  if (link.hasAttribute("download")) return false;

  const href = link.getAttribute("href") || "";
  if (!href || href.startsWith("#") || href.startsWith("javascript:")) return false;

  const url = new URL(link.href, window.location.href);
  if (url.origin !== window.location.origin) return false;
  if (isSamePageHashLink(link)) return false;

  return true;
}

function shouldAnimateForm(form, event) {
  if (!form || event.defaultPrevented) return false;
  if (form.classList.contains("favorite-heart-form")) return false;
  if (form.dataset.liveCatalogForm !== undefined) return false;
  if (form.dataset.adminApplicationSearch === "true") return false;
  if (form.dataset.noPageTransition === "true") return false;
  return true;
}

function formatRussianPhone(value) {
  let digits = getDigits(value);
  if (!digits) return "+7";

  if (digits[0] === "8") digits = "7" + digits.slice(1);
  if (digits[0] !== "7") digits = "7" + digits;
  digits = digits.slice(0, 11);

  const code = digits.slice(1, 4);
  const first = digits.slice(4, 7);
  const second = digits.slice(7, 9);
  const third = digits.slice(9, 11);
  let formatted = "+7";

  if (code) formatted += " (" + code;
  if (first) formatted += ") " + first;
  if (second) formatted += "-" + second;
  if (third) formatted += "-" + third;

  return formatted;
}

function preparePhoneInputs(root) {
  if (!root) return;

  root.querySelectorAll("[data-russian-phone]").forEach(function (input) {
    input.value = formatRussianPhone(input.value);
    updatePhoneCompleteState(input);
  });
}

function updatePhoneCompleteState(input) {
  if (!input) return;

  input.classList.toggle("phone-complete", getDigits(input.value).length === 11);
}

function bindFavoriteHeartForms(root) {
  (root || document).querySelectorAll(".favorite-heart-form").forEach(function (form) {
    if (form.dataset.favoriteBound === "true") return;
    form.dataset.favoriteBound = "true";

    form.addEventListener("submit", async function (event) {
      event.preventDefault();

      const button = form.querySelector(".favorite-heart-button");
      if (!button) return;

      button.disabled = true;

      try {
        const response = await fetch(form.action, {
          method: "POST",
          headers: { "X-Requested-With": "XMLHttpRequest" }
        });
        const result = await response.json();

        if (result.success) {
          button.classList.toggle("active", result.is_favorite);
          button.setAttribute(
            "aria-label",
            result.is_favorite ? "Убрать из избранного" : "Добавить в избранное"
          );
        }
      } finally {
        button.disabled = false;
      }
    });
  });
}

function initLiveCatalogFilters() {
  const form = document.querySelector("[data-live-catalog-form]");
  const results = document.querySelector("[data-catalog-results]");
  if (!form || !results) return;

  let debounceTimer = null;
  let requestController = null;

  const normalizeBeforeRequest = function () {
    form.querySelectorAll("[data-price-input]").forEach(function (input) {
      input.value = input.dataset.rawValue || getDigits(input.value);
    });
  };

  const restorePriceLabels = function () {
    form.querySelectorAll("[data-price-input]").forEach(function (input) {
      const prefix = getPriceInputPrefix(input);
      input.dataset.rawValue = getDigits(input.value || input.dataset.rawValue).slice(0, 15);
      input.value = getShortMoney(input.dataset.rawValue, prefix);
    });
  };

  const updateCatalog = async function (pageUrl) {
    if (requestController) requestController.abort();
    requestController = new AbortController();

    const formData = new FormData(form);
    const url = new URL(pageUrl || form.action, window.location.href);
    const sourceParams = pageUrl ? new URL(pageUrl, window.location.href).searchParams : null;

    for (const [key, value] of formData.entries()) {
      if (value) {
        url.searchParams.set(key, value);
      } else {
        url.searchParams.delete(key);
      }
    }
    if (sourceParams && sourceParams.get("page")) {
      url.searchParams.set("page", sourceParams.get("page"));
    } else {
      url.searchParams.delete("page");
    }

    form.classList.add("is-loading");
    try {
      const response = await fetch(url.toString(), {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        signal: requestController.signal
      });
      const result = await response.json();
      results.innerHTML = result.html;
      bindFavoriteHeartForms(results);
      window.history.replaceState({}, "", result.url + "#catalog");
    } catch (error) {
      if (error.name !== "AbortError") {
        console.error("Не удалось обновить каталог", error);
      }
    } finally {
      form.classList.remove("is-loading");
      restorePriceLabels();
    }
  };

  const scheduleUpdate = function () {
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(function () {
      normalizeBeforeRequest();
      updateCatalog();
    }, 260);
  };

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    normalizeBeforeRequest();
    updateCatalog();
  });

  form.querySelectorAll("select, input[name='location']").forEach(function (input) {
    input.addEventListener(input.tagName === "SELECT" ? "change" : "input", scheduleUpdate);
  });

  form.querySelectorAll("[data-price-input]").forEach(function (input) {
    input.addEventListener("blur", scheduleUpdate);
  });

  form.querySelectorAll("[data-deal-type-option]").forEach(function (tab) {
    tab.addEventListener("click", function (event) {
      event.preventDefault();
      const value = tab.dataset.dealTypeOption || "all";
      const hiddenInput = form.querySelector("[data-deal-type-input]");
      if (hiddenInput) hiddenInput.value = value;
      form.querySelectorAll("[data-deal-type-option]").forEach(function (item) {
        item.classList.toggle("active", item === tab);
      });
      normalizeBeforeRequest();
      updateCatalog();
    });
  });

  results.addEventListener("click", function (event) {
    const pageLink = event.target.closest(".pagination a");
    if (!pageLink) return;
    event.preventDefault();
    normalizeBeforeRequest();
    updateCatalog(pageLink.href);
  });
}

async function handleAuthAction() {
  if (currentAuthMode === "register") {
    await registerAccount();
    return;
  }

  if (currentAuthMode === "register_verify") {
    await verifyCode({ reloadOnSuccess: true });
    return;
  }

  if (currentAuthMode === "reset_password") {
    await resetPassword();
    return;
  }

  if (currentAuthMode === "password") {
    await loginWithPassword();
    return;
  }

  if (currentAuthStep === "send") {
    await sendCode();
    return;
  }

  await verifyCode({
    reloadOnSuccess: currentAuthMode !== "code",
    onSuccess: currentAuthMode === "code" ? showResetPasswordForm : null
  });
}

async function loginWithPassword() {
  const loginInput = document.getElementById("auth-password-login");
  const passwordInput = document.getElementById("auth-password");
  const login = loginInput ? loginInput.value.trim() : "";
  const password = passwordInput ? passwordInput.value : "";

  if (!login || !password) {
    setAuthMessage("Введите email и пароль", "#dc3545");
    return;
  }

  try {
    const response = await fetch("/api/password-login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ login, password })
    });
    const result = await response.json();

    if (result.success) {
      location.reload();
      return;
    }

    setAuthMessage(result.message || "Не удалось войти по паролю", "#dc3545");
  } catch (error) {
    setAuthMessage("Сервер авторизации временно недоступен", "#dc3545");
  }
}

async function registerAccount() {
  const loginInput = document.getElementById("auth-password-login");
  const passwordInput = document.getElementById("auth-password");
  const confirmInput = document.getElementById("auth-register-confirm");
  const actionBtn = document.getElementById("auth-action-btn");
  const email = loginInput ? loginInput.value.trim() : "";
  const password = passwordInput ? passwordInput.value : "";
  const confirmPassword = confirmInput ? confirmInput.value : "";

  if (!email || !email.includes("@") || !email.includes(".")) {
    setAuthMessage("Введите корректный email", "#dc3545");
    return;
  }

  if (!password || !confirmPassword) {
    setAuthMessage("Заполните оба поля пароля", "#dc3545");
    return;
  }

  try {
    if (actionBtn) {
      actionBtn.disabled = true;
      actionBtn.textContent = "Отправляем код...";
    }
    const response = await fetch("/api/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, confirm_password: confirmPassword })
    });
    const result = await response.json();

    if (result.success) {
      showRegisterCodeConfirmation(email);
      setAuthMessage(result.message || "Код подтверждения отправлен на email", "#28a745");
      return;
    }

    if (actionBtn) {
      actionBtn.disabled = false;
      actionBtn.textContent = "Создать аккаунт";
    }
    setAuthMessage(result.message || "Не удалось создать аккаунт", "#dc3545");
  } catch (error) {
    if (actionBtn) {
      actionBtn.disabled = false;
      actionBtn.textContent = "Создать аккаунт";
    }
    setAuthMessage("Сервер регистрации временно недоступен", "#dc3545");
  }
}

function showRegisterCodeConfirmation(email) {
  const emailInput = document.getElementById("auth-email");
  const passwordLoginInput = document.getElementById("auth-password-login");
  const passwordInput = document.getElementById("auth-password");
  const registerConfirmInput = document.getElementById("auth-register-confirm");
  const codeInput = document.getElementById("auth-code");
  const actionBtn = document.getElementById("auth-action-btn");
  const toggleBtn = document.getElementById("auth-toggle-btn");

  currentAuthMode = "register_verify";
  currentAuthStep = "verify";
  setAuthHeader("Подтверждение email", "Введите код, который мы отправили на почту.");

  if (emailInput) {
    emailInput.style.display = "none";
    emailInput.value = email;
    emailInput.dataset.authIdentifier = email;
  }
  if (passwordLoginInput) passwordLoginInput.style.display = "none";
  if (passwordInput) {
    passwordInput.style.display = "none";
    passwordInput.value = "";
  }
  if (registerConfirmInput) {
    registerConfirmInput.style.display = "none";
    registerConfirmInput.value = "";
  }
  setPasswordStrengthVisible(false);
  if (codeInput) {
    codeInput.style.display = "block";
    codeInput.value = "";
  }
  if (actionBtn) {
    actionBtn.disabled = false;
    actionBtn.textContent = "Подтвердить";
  }
  if (toggleBtn) {
    toggleBtn.textContent = "Вернуться ко входу";
    toggleBtn.style.display = "block";
  }
}

async function sendCode() {
  const phoneInput = document.getElementById("auth-phone");
  const emailInput = document.getElementById("auth-email");
  const codeInput = document.getElementById("auth-code");
  const actionBtn = document.getElementById("auth-action-btn");
  const toggleBtn = document.getElementById("auth-toggle-btn");
  const identifier = emailInput ? emailInput.value.trim() : "";

  if (actionBtn && actionBtn.disabled) return;

  if (!identifier || !identifier.includes("@") || !identifier.includes(".")) {
    setAuthMessage("Введите email, на который отправить код", "#dc3545");
    return;
  }

  try {
    if (actionBtn) {
      actionBtn.disabled = true;
      actionBtn.textContent = "Отправляем...";
    }
    const response = await fetch("/api/send-code", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        identifier,
        purpose: currentAuthMode === "code" ? "password_reset" : ""
      })
    });
    const result = await response.json();

    if (!result.success) {
      if (actionBtn) {
        actionBtn.disabled = false;
        actionBtn.textContent = "Получить код";
      }
      setAuthMessage(result.message || "Не удалось отправить код", "#dc3545");
      if (result.retry_after) startAuthCooldown(result.retry_after);
      return;
    }

    setAuthMessage("Код отправлен на " + identifier, "#28a745");
    if (phoneInput) phoneInput.style.display = "none";
    if (emailInput) {
      emailInput.style.display = "none";
      emailInput.dataset.authIdentifier = identifier;
    }
    if (codeInput) codeInput.style.display = "block";
    if (actionBtn) {
      actionBtn.disabled = false;
      actionBtn.textContent = currentAuthMode === "code" ? "Подтвердить код" : "Войти";
    }
    if (toggleBtn) toggleBtn.textContent = "Вернуться к паролю";
    currentAuthStep = "verify";
  } catch (error) {
    if (actionBtn) {
      actionBtn.disabled = false;
      actionBtn.textContent = "Получить код";
    }
    setAuthMessage("Сервер авторизации временно недоступен", "#dc3545");
  }
}

async function verifyCode(options) {
  const settings = options || {};
  const phoneInput = document.getElementById("auth-phone");
  const emailInput = document.getElementById("auth-email");
  const codeInput = document.getElementById("auth-code");
  const identifier = emailInput ? (emailInput.dataset.authIdentifier || emailInput.value.trim()) : phoneInput.value.trim();
  const code = codeInput ? codeInput.value.trim() : "";

  if (!code) {
    setAuthMessage("Пожалуйста, введите код", "#dc3545");
    return;
  }

  try {
    const response = await fetch("/api/verify-code", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        identifier,
        code,
        purpose: currentAuthMode === "code" ? "password_reset" : ""
      })
    });
    const result = await response.json();

    if (result.success) {
      if (settings.onSuccess) {
        settings.onSuccess(identifier);
        return;
      }
      if (settings.reloadOnSuccess !== false) {
        location.reload();
      }
      return;
    }

    setAuthMessage(result.message || "Неверный код", "#dc3545");
  } catch (error) {
    setAuthMessage("Сервер авторизации временно недоступен", "#dc3545");
  }
}

function showResetPasswordForm(email) {
  const emailInput = document.getElementById("auth-email");
  const passwordLoginInput = document.getElementById("auth-password-login");
  const passwordInput = document.getElementById("auth-password");
  const registerConfirmInput = document.getElementById("auth-register-confirm");
  const codeInput = document.getElementById("auth-code");
  const actionBtn = document.getElementById("auth-action-btn");
  const toggleBtn = document.getElementById("auth-toggle-btn");

  currentAuthMode = "reset_password";
  currentAuthStep = "send";
  pendingPasswordResetEmail = email;
  setAuthMessage("");
  setAuthHeader("Смена пароля", "Придумайте новый пароль для входа в аккаунт.");

  if (emailInput) {
    emailInput.style.display = "none";
    emailInput.dataset.authIdentifier = email;
  }
  if (passwordLoginInput) passwordLoginInput.style.display = "none";
  if (codeInput) {
    codeInput.style.display = "none";
    codeInput.value = "";
  }
  if (passwordInput) {
    passwordInput.style.display = "block";
    passwordInput.value = "";
    passwordInput.placeholder = "Новый пароль";
    passwordInput.autocomplete = "new-password";
  }
  if (registerConfirmInput) {
    registerConfirmInput.style.display = "block";
    registerConfirmInput.value = "";
    registerConfirmInput.placeholder = "Повторите новый пароль";
  }
  setPasswordStrengthVisible(true);
  if (actionBtn) {
    actionBtn.disabled = false;
    actionBtn.textContent = "Сохранить пароль";
  }
  if (toggleBtn) {
    toggleBtn.textContent = "Вернуться ко входу";
    toggleBtn.style.display = "block";
  }
}

async function resetPassword() {
  const passwordInput = document.getElementById("auth-password");
  const confirmInput = document.getElementById("auth-register-confirm");
  const password = passwordInput ? passwordInput.value : "";
  const confirmPassword = confirmInput ? confirmInput.value : "";

  if (!password || !confirmPassword) {
    setAuthMessage("Заполните оба поля пароля", "#dc3545");
    return;
  }

  try {
    const response = await fetch("/api/reset-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: pendingPasswordResetEmail,
        password,
        confirm_password: confirmPassword
      })
    });
    const result = await response.json();

    if (result.success) {
      location.reload();
      return;
    }

    setAuthMessage(result.message || "Не удалось сменить пароль", "#dc3545");
  } catch (error) {
    setAuthMessage("Сервер восстановления временно недоступен", "#dc3545");
  }
}

function showForgotPassword() {
  if (currentAuthMode === "code" && currentAuthStep === "verify") {
    showPasswordLogin();
    return;
  }

  const phoneInput = document.getElementById("auth-phone");
  const emailInput = document.getElementById("auth-email");
  const passwordLoginInput = document.getElementById("auth-password-login");
  const passwordInput = document.getElementById("auth-password");
  const registerConfirmInput = document.getElementById("auth-register-confirm");
  const codeInput = document.getElementById("auth-code");
  const actionBtn = document.getElementById("auth-action-btn");
  const toggleBtn = document.getElementById("auth-toggle-btn");
  const createAccountBtn = document.getElementById("auth-create-account-btn");
  const forgotBtn = document.getElementById("auth-forgot-btn");
  const loginValue = passwordLoginInput ? passwordLoginInput.value.trim() : "";

  setAuthMessage("");
  setAuthHeader("Восстановление доступа", "Введите email, и мы отправим одноразовый код для входа.");
  currentAuthMode = "code";
  currentAuthStep = "send";
  pendingPasswordResetEmail = "";
  if (phoneInput) phoneInput.style.display = "none";
  if (emailInput) {
    emailInput.style.display = "block";
    if (loginValue.includes("@")) emailInput.value = loginValue;
    emailInput.dataset.authIdentifier = "";
  }
  if (passwordLoginInput) passwordLoginInput.style.display = "none";
  if (passwordInput) passwordInput.style.display = "none";
  if (registerConfirmInput) registerConfirmInput.style.display = "none";
  if (codeInput) {
    codeInput.style.display = "none";
    codeInput.value = "";
  }
  if (actionBtn) {
    actionBtn.disabled = false;
    actionBtn.textContent = "Получить код";
  }
  if (toggleBtn) {
    toggleBtn.textContent = "Вернуться к паролю";
    toggleBtn.style.display = "block";
  }
  if (createAccountBtn) createAccountBtn.style.display = "none";
  if (forgotBtn) forgotBtn.style.display = "none";
}

function showPasswordLogin() {
  const phoneInput = document.getElementById("auth-phone");
  const emailInput = document.getElementById("auth-email");
  const passwordLoginInput = document.getElementById("auth-password-login");
  const passwordInput = document.getElementById("auth-password");
  const registerConfirmInput = document.getElementById("auth-register-confirm");
  const codeInput = document.getElementById("auth-code");
  const actionBtn = document.getElementById("auth-action-btn");
  const toggleBtn = document.getElementById("auth-toggle-btn");
  const createAccountBtn = document.getElementById("auth-create-account-btn");
  const forgotBtn = document.getElementById("auth-forgot-btn");

  currentAuthMode = "password";
  currentAuthStep = "send";
  pendingPasswordResetEmail = "";
  setAuthMessage("");
  setAuthHeader("Вход в аккаунт", "Введите данные для авторизации");

  if (phoneInput) phoneInput.style.display = "none";
  if (emailInput) {
    emailInput.style.display = "none";
    emailInput.dataset.authIdentifier = "";
  }
  if (codeInput) {
    codeInput.style.display = "none";
    codeInput.value = "";
  }
  if (registerConfirmInput) {
    registerConfirmInput.style.display = "none";
    registerConfirmInput.placeholder = "Повторите пароль";
    registerConfirmInput.value = "";
  }
  setPasswordStrengthVisible(false);
  if (passwordLoginInput) {
    passwordLoginInput.style.display = "block";
    passwordLoginInput.type = "text";
    passwordLoginInput.placeholder = "Email или логин";
    passwordLoginInput.autocomplete = "username";
  }
  if (passwordInput) {
    passwordInput.style.display = "block";
    passwordInput.placeholder = "Пароль";
    passwordInput.autocomplete = "current-password";
  }
  if (actionBtn) {
    actionBtn.disabled = false;
    actionBtn.textContent = "Войти";
  }
  if (toggleBtn) {
    toggleBtn.textContent = "Вернуться к паролю";
    toggleBtn.style.display = "none";
  }
  if (createAccountBtn) {
    createAccountBtn.textContent = "Создать аккаунт";
    createAccountBtn.style.display = "flex";
  }
  if (forgotBtn) forgotBtn.style.display = "inline-flex";
}

function showRegister() {
  const phoneInput = document.getElementById("auth-phone");
  const emailInput = document.getElementById("auth-email");
  const passwordLoginInput = document.getElementById("auth-password-login");
  const passwordInput = document.getElementById("auth-password");
  const registerConfirmInput = document.getElementById("auth-register-confirm");
  const codeInput = document.getElementById("auth-code");
  const actionBtn = document.getElementById("auth-action-btn");
  const toggleBtn = document.getElementById("auth-toggle-btn");
  const createAccountBtn = document.getElementById("auth-create-account-btn");
  const forgotBtn = document.getElementById("auth-forgot-btn");

  currentAuthMode = "register";
  currentAuthStep = "send";
  pendingPasswordResetEmail = "";
  setAuthMessage("");
  setAuthHeader("Создание аккаунта", "Укажите email и придумайте пароль.");

  if (phoneInput) phoneInput.style.display = "none";
  if (emailInput) emailInput.style.display = "none";
  if (codeInput) codeInput.style.display = "none";
  if (passwordLoginInput) {
    passwordLoginInput.style.display = "block";
    passwordLoginInput.type = "email";
    passwordLoginInput.placeholder = "Email";
    passwordLoginInput.autocomplete = "email";
  }
  if (passwordInput) {
    passwordInput.style.display = "block";
    passwordInput.placeholder = "Пароль";
    passwordInput.autocomplete = "new-password";
  }
  if (registerConfirmInput) {
    registerConfirmInput.style.display = "block";
    registerConfirmInput.placeholder = "Повторите пароль";
  }
  setPasswordStrengthVisible(true);
  if (actionBtn) {
    actionBtn.disabled = false;
    actionBtn.textContent = "Создать аккаунт";
  }
  if (toggleBtn) {
    toggleBtn.textContent = "Вернуться ко входу";
    toggleBtn.style.display = "block";
  }
  if (createAccountBtn) createAccountBtn.style.display = "none";
  if (forgotBtn) forgotBtn.style.display = "none";
}

document.addEventListener("DOMContentLoaded", function () {
  const closeModal = document.querySelector(".close-modal");
  const closeRequestModalButton = document.querySelector(".close-request-modal");
  const closePropertyRequestModalButton = document.querySelector(".close-property-request-modal");
  const phoneInput = document.getElementById("auth-phone");

  document.querySelectorAll("[data-admin-application-search='true']").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();

      const input = form.querySelector("[name='application_number']");
      const value = input ? input.value.trim() : "";
      const url = new URL(form.action, window.location.href);

      if (value) {
        url.searchParams.set("application_number", value);
      }

      url.hash = "admin-applications";
      window.location.href = url.toString();
    });
  });

  document.querySelectorAll(".flash-message").forEach(function (message) {
    window.setTimeout(function () {
      message.classList.add("flash-hiding");
      window.setTimeout(function () {
        message.remove();
      }, 380);
    }, 3200);
  });

  document.addEventListener("click", function (event) {
    const link = event.target.closest("a[href]");
    if (!shouldAnimateLink(link, event)) return;

    event.preventDefault();
    startPageTransition(function () {
      window.location.href = link.href;
    });
  });

  document.addEventListener("submit", function (event) {
    const form = event.target;
    if (!shouldAnimateForm(form, event)) return;
    if (form.dataset.confirmSubmit && !window.confirm(form.dataset.confirmSubmit)) {
      event.preventDefault();
      return;
    }

    event.preventDefault();
    startPageTransition(function () {
      form.submit();
    });
  });

  if (closeModal) closeModal.addEventListener("click", closeAuth);
  if (closeRequestModalButton) closeRequestModalButton.addEventListener("click", closeRequestModal);
  if (closePropertyRequestModalButton) closePropertyRequestModalButton.addEventListener("click", closePropertyRequestModal);

  window.addEventListener("click", function (event) {
    const requestModal = document.getElementById("request-modal");
    const propertyRequestModal = document.getElementById("property-request-modal");
    if (event.target === requestModal) closeRequestModal();
    if (event.target === propertyRequestModal) closePropertyRequestModal();
  });

  if (phoneInput) {
    phoneInput.addEventListener("input", function (event) {
      event.target.value = formatRussianPhone(event.target.value);
      updatePhoneCompleteState(event.target);
    });
  }

  const authPasswordInput = document.getElementById("auth-password");
  if (authPasswordInput) {
    authPasswordInput.addEventListener("input", updatePasswordStrength);
  }

  document.querySelectorAll("[data-russian-phone]").forEach(function (input) {
    updatePhoneCompleteState(input);

    input.addEventListener("focus", function () {
      if (!getDigits(input.value)) input.value = "+7";
      updatePhoneCompleteState(input);
    });

    input.addEventListener("input", function () {
      input.value = formatRussianPhone(input.value);
      updatePhoneCompleteState(input);
    });

    input.addEventListener("blur", function () {
      if (input.dataset.phoneOptional === "true" && getDigits(input.value).length <= 1) {
        input.value = "";
      }
      updatePhoneCompleteState(input);
    });
  });

  document.querySelectorAll("[data-price-input]").forEach(function (input) {
    const prefix = getPriceInputPrefix(input);

    input.dataset.rawValue = getDigits(input.value);

    const showFullPrice = function () {
      input.value = formatMoney(input.dataset.rawValue || input.value);
    };

    const showShortPrice = function () {
      const digits = getDigits(input.value || input.dataset.rawValue).slice(0, 15);
      input.dataset.rawValue = digits;
      input.value = getShortMoney(digits, prefix);
    };

    const updatePrice = function () {
      input.dataset.rawValue = getDigits(input.value).slice(0, 15);
      input.value = formatMoney(input.value);
    };

    showShortPrice();
    input.addEventListener("focus", showFullPrice);
    input.addEventListener("input", updatePrice);
    input.addEventListener("blur", showShortPrice);
  });

  document.querySelectorAll("[data-area-input]").forEach(function (input) {
    input.dataset.rawValue = getDigits(input.value).slice(0, 6);

    const showAreaValue = function () {
      input.value = input.dataset.rawValue || getDigits(input.value).slice(0, 6);
    };

    const showAreaLabel = function () {
      const digits = getDigits(input.value || input.dataset.rawValue).slice(0, 6);
      input.dataset.rawValue = digits;
      input.value = digits ? digits + " м2" : "";
    };

    const updateArea = function () {
      input.dataset.rawValue = getDigits(input.value).slice(0, 6);
      input.value = input.dataset.rawValue;
    };

    showAreaLabel();
    input.addEventListener("focus", showAreaValue);
    input.addEventListener("input", updateArea);
    input.addEventListener("blur", showAreaLabel);
  });

  document.querySelectorAll("[data-admin-price-input]").forEach(function (input) {
    const showDisplayPrice = function () {
      input.dataset.rawValue = getDigits(input.value).slice(0, 15);
      input.value = formatAdminPrice(input.dataset.rawValue);
    };

    const showEditablePrice = function () {
      input.dataset.rawValue = getDigits(input.value).slice(0, 15);
      input.value = formatMoney(input.dataset.rawValue);
    };

    const updateEditablePrice = function () {
      input.dataset.rawValue = getDigits(input.value).slice(0, 15);
      input.value = formatMoney(input.dataset.rawValue);
    };

    showDisplayPrice();
    input.addEventListener("focus", showEditablePrice);
    input.addEventListener("input", updateEditablePrice);
    input.addEventListener("blur", showDisplayPrice);
  });

  document.querySelectorAll(".search-panel").forEach(function (form) {
    form.addEventListener("submit", function () {
      form.querySelectorAll("[data-price-input]").forEach(function (input) {
        input.value = input.dataset.rawValue || getDigits(input.value);
      });
    });
  });

  document.querySelectorAll(".selection-form").forEach(function (form) {
    form.addEventListener("submit", function () {
      form.querySelectorAll("[data-price-input]").forEach(function (input) {
        input.value = input.dataset.rawValue || getDigits(input.value);
      });
      form.querySelectorAll("[data-area-input]").forEach(function (input) {
        input.value = input.dataset.rawValue || getDigits(input.value);
      });
    });
  });

  document.querySelectorAll(".admin-form").forEach(function (form) {
    form.addEventListener("submit", function () {
      form.querySelectorAll("[data-admin-price-input]").forEach(function (input) {
        input.value = input.dataset.rawValue || getDigits(input.value);
      });
    });
  });

  bindFavoriteHeartForms(document);
  initLiveCatalogFilters();
});

function calculateMortgage() {
    const priceInput = document.getElementById('calc-price');
    const downPaymentInput = document.getElementById('calc-down-payment');
    const yearsInput = document.getElementById('calc-years');
    const rateInput = document.getElementById('calc-rate');
    const monthlyPaymentEl = document.getElementById('monthly-payment');
    const calcNote = document.getElementById('calc-note');

    if (!priceInput || !monthlyPaymentEl) return;

    const price = Number(getDigits(priceInput.value));
    const downPayment = Number(getDigits(downPaymentInput.value));
    const yearsValue = getDigits(yearsInput.value);
    const years = yearsValue ? Math.min(Math.max(parseInt(yearsValue, 10), 1), 50) : 0;
    const rate = parseFloat(rateInput.value) / 100 / 12;

    if (!price || !downPayment || !years) {
        monthlyPaymentEl.textContent = "0";
        if (calcNote) calcNote.textContent = "Заполните стоимость, первый взнос и срок кредита.";
        return;
    }

    if (downPayment >= price) {
        monthlyPaymentEl.textContent = "0";
        if (calcNote) calcNote.textContent = "Первый взнос должен быть меньше стоимости объекта.";
        return;
    }

    const loanAmount = price - downPayment;
    const months = years * 12;
    
    if (loanAmount <= 0 || months <= 0 || rate <= 0) {
        monthlyPaymentEl.textContent = "0";
        if (calcNote) calcNote.textContent = "Проверьте параметры ипотеки.";
        return;
    }

    const payment = loanAmount * (rate * Math.pow(1 + rate, months)) / (Math.pow(1 + rate, months) - 1);
    monthlyPaymentEl.textContent = Math.round(payment).toLocaleString('ru-RU');
    if (calcNote) calcNote.textContent = "Расчет предварительный и не является банковским предложением.";
}

document.addEventListener("DOMContentLoaded", function () {
  const calcPriceInput = document.getElementById("calc-price");
  const calcDownPaymentInput = document.getElementById("calc-down-payment");
  const calcYearsInput = document.getElementById("calc-years");
  const calcRateInput = document.getElementById("calc-rate");

  [calcPriceInput, calcDownPaymentInput].forEach(function (input) {
    if (!input) return;

    input.addEventListener("input", function () {
      input.value = formatMoney(input.value);
      calculateMortgage();
    });
  });

  if (calcYearsInput) {
    calcYearsInput.addEventListener("input", function () {
      calcYearsInput.value = getDigits(calcYearsInput.value).slice(0, 2);
      calculateMortgage();
    });
    calcYearsInput.addEventListener("blur", function () {
      const yearsValue = getDigits(calcYearsInput.value);
      if (!yearsValue) {
        calculateMortgage();
        return;
      }
      calcYearsInput.value = String(Math.min(Math.max(parseInt(yearsValue, 10), 1), 50));
      calculateMortgage();
    });
  }

  if (calcRateInput) {
    calcRateInput.addEventListener("input", calculateMortgage);
    calcRateInput.addEventListener("change", calculateMortgage);
  }

  if (calcPriceInput) calculateMortgage();
});
