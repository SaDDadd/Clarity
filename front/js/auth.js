// Файл для управления авторизацией, регистрацией и сессией пользователя

// Вывод сообщения об ошибке или успехе на экране авторизации
function setAuthMessage(message = "", success = false) {
    elements.authMessage.textContent = message;
    elements.authMessage.classList.toggle("success", success);
}

// Переключение режимов "Вход" и "Регистрация"
function setAuthMode(mode) {
    authMode = mode === "register" ? "register" : "login";
    const registering = authMode === "register";

    elements.loginTab.classList.toggle("active", !registering);
    elements.registerTab.classList.toggle("active", registering);
    elements.loginTab.setAttribute("aria-selected", String(!registering));
    elements.registerTab.setAttribute("aria-selected", String(registering));
    elements.loginTab.tabIndex = registering ? -1 : 0;
    elements.registerTab.tabIndex = registering ? 0 : -1;
    elements.authForm.setAttribute("aria-labelledby", registering ? "registerTab" : "loginTab");
    elements.authNameField.classList.toggle("hidden", !registering);
    elements.authConfirmField.classList.toggle("hidden", !registering);
    elements.authNameInput.required = registering;
    elements.authConfirmInput.required = registering;
    elements.authPasswordInput.autocomplete = registering ? "new-password" : "current-password";
    elements.authLoginLabel.textContent = registering ? "E-mail" : "Ник или e-mail";
    elements.authEmailInput.type = registering ? "email" : "text";
    elements.authEmailInput.autocomplete = registering ? "email" : "username";
    elements.authEmailInput.placeholder = registering ? "name@example.com" : "@nickname или name@example.com";
    elements.authSubmitButton.textContent = registering ? "Создать аккаунт" : "Войти";
    setAuthMessage();
}

// Показ экрана авторизации и скрытие основного интерфейса
function showAuthScreen(mode = "login") {
    elements.app.classList.add("hidden");
    elements.authScreen.classList.remove("hidden");
    elements.authForm.reset();
    setAuthMode(mode);
    setTimeout(() => elements.authEmailInput.focus(), 30);
}

// Вход в аккаунт после успешной авторизации
async function enterAccount(profile) {
    const generation = sessionGeneration;
    mapProfileFromServer(profile);
    settings = loadSettings();

    const savedPage = localStorage.getItem(userStorageKey(STORAGE.currentPage));
    const savedView = localStorage.getItem(userStorageKey(STORAGE.currentView));
    const savedProject = localStorage.getItem(userStorageKey(STORAGE.currentProject));

    currentPage = ["overview", "my-tasks", "favorites", "projects", "settings", "invitations"].includes(savedPage)
        ? savedPage : "overview";
    currentView = ["board", "list", "calendar"].includes(savedView) ? savedView : "board";
    currentProjectId = savedProject ? Number(savedProject) : null;

    try {
        await loadWorkspaceFromServer();
        await loadInvitations();
        assertSession(generation);
    } catch (error) {
        if (generation === sessionGeneration) { clearLocalWorkspace(); currentUser = null; user = { ...DEFAULT_USER }; }
        throw error;
    }

    assertSession(generation);
    if (!getAccessibleProjects().some(project => Number(project.id) === Number(currentProjectId))) {
        currentProjectId = getAccessibleProjects()[0]?.id || null;
    }

    elements.authScreen.classList.add("hidden");
    elements.app.classList.remove("hidden");
    elements.searchInput.value = "";
    resetFilters(false);
    applyTheme();
    saveSettings();
    render();

    if (currentPage === "overview" && currentProjectId) {
        try { await loadProjectDetails(currentProjectId); } catch (error) { showToast(getErrorMessage(error)); }
    }
}

// Обработка формы регистрации
async function registerAccount() {
    const nickname = cleanNickname(elements.authNameInput.value);
    const email = elements.authEmailInput.value.trim();
    const password = elements.authPasswordInput.value;
    const confirmPassword = elements.authConfirmInput.value;

    if (!nickname) throw new Error("Введите ник.");
    validateNickname(nickname);
    if (!email) throw new Error("Введите e-mail.");
    if (!isValidEmail(email) || email.length > ACCOUNT_TEXT_LIMIT) throw new Error("Введите корректный e-mail длиной до 50 символов (например: name@example.com).")
    if (password.length < 8 || password.length > 50) throw new Error("Пароль должен содержать от 8 до 50 символов.");
    if (password !== confirmPassword) throw new Error("Пароли не совпадают.");

    await api("POST", "/auth/register", {
        username: nickname,
        email,
        password
    });

    showAuthScreen("login");
    elements.authEmailInput.value = nickname;
    setAuthMessage("Аккаунт создан. Войдите в систему.", true);
}

// Обработка формы входа
async function signInAccount() {
    const identifier = cleanNickname(elements.authEmailInput.value);
    const password = elements.authPasswordInput.value;
    if (!identifier || identifier.length > ACCOUNT_TEXT_LIMIT) throw new Error("Введите корректный ник или e-mail длиной до 50 символов.");
    if (password.length < 8 || password.length > 50) throw new Error("Пароль должен содержать от 8 до 50 символов.");

    const result = await api("POST", "/auth/login", {
        username_or_email: identifier,
        password
    });

    if (!result?.access_token) throw new Error("Сервер не вернул токен.");
    setToken(result.access_token);

    const profile = await api("GET", "/profile");
    await enterAccount(profile);
}

// Очистка локальных данных при завершении сессии
function clearAccountSession() {
    clearToken();
    clearLocalWorkspace();
    document.getElementById("toastContainer").replaceChildren();
    closeMobileMenu();
    currentUser = null;
    draggedTaskId = null;
    settings = { ...DEFAULT_SETTINGS };
    user = { ...DEFAULT_USER };
    closeTaskModal();
    closeProjectModal();
    closeMembersModal();
    closeAuditModal();
    updateAuditButton();
    closeAllFloatingMenus();
    applyTheme();
    showAuthScreen("login");
}

// Завершение серверной сессии и удаление Refresh Cookie
async function signOutAccount() {
    if (loggingOut) return;
    loggingOut = true;
    elements.logoutButton.disabled = true;
    try {
        if (refreshPending) await refreshPending.promise.catch(() => {});
        await requestApi("POST", "/auth/logout");
        clearAccountSession();
    } catch (error) {
        showToast("Не удалось завершить серверную сессию: " + getErrorMessage(error));
        return;
    } finally {
        loggingOut = false;
        elements.logoutButton.disabled = false;
    }
}

// Инициализация авторизации при загрузке страницы
async function initializeAuth() {
    const generation = sessionGeneration;
    elements.authSubmitButton.disabled = true;
    try {
        if (!getToken()) await refreshAccessToken();
        const profile = await api("GET", "/profile");
        await enterAccount(profile);
    } catch (error) {
        if (generation !== sessionGeneration) return;
        if ([401, 403].includes(error.status)) clearAccountSession();
        else {
            clearLocalWorkspace();
            currentUser = null;
            showAuthScreen("login");
            setAuthMessage(getErrorMessage(error));
        }
    } finally {
        elements.authSubmitButton.disabled = false;
    }
}