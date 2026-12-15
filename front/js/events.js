// Файл для обработки всех пользовательских событий (клики, ввод и т.д.)

// ==========================================
// СЕКЦИЯ: Авторизация
// ==========================================
elements.loginTab.addEventListener("click", () => setAuthMode("login"));
elements.registerTab.addEventListener("click", () => setAuthMode("register"));
[elements.loginTab, elements.registerTab].forEach(tab => tab.addEventListener("keydown", event => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const target = event.key === "Home" ? elements.loginTab : event.key === "End" ? elements.registerTab : tab === elements.loginTab ? elements.registerTab : elements.loginTab;
    target.click(); target.focus();
}));

elements.authForm.addEventListener("submit", async event => {
    event.preventDefault();
    if (elements.authSubmitButton.disabled) return;

    setAuthMessage();
    elements.authSubmitButton.disabled = true;
    try {
        if (authMode === "register") await registerAccount();
        else await signInAccount();
    } catch (error) {
        setAuthMessage(getErrorMessage(error));
    } finally {
        elements.authSubmitButton.disabled = false;
    }
});

elements.logoutButton.addEventListener("click", signOutAccount);

// ==========================================
// СЕКЦИЯ: Навигация и вкладки
// ==========================================
document.querySelectorAll("[data-page]").forEach(item => {
    item.addEventListener("click", event => {
        event.preventDefault();
        setPage(item.dataset.page);
    });
});

elements.projectsPageButton.addEventListener("click", () => setPage("projects"));

elements.addProjectButton.addEventListener("click", () => openProjectModal());

elements.createTaskButton.addEventListener("click", () => {
    if (currentPage === "projects") openProjectModal();
    else openTaskModal();
});

document.querySelectorAll("[data-view]").forEach(button => {
    button.addEventListener("click", () => {
        currentView = button.dataset.view;
        saveSettings();
        renderViewButtons();
        renderContent();
    });
});

// ==========================================
// СЕКЦИЯ: Модальные окна и формы
// ==========================================
elements.closeTaskModal.addEventListener("click", closeTaskModal);
elements.cancelTaskButton.addEventListener("click", closeTaskModal);
elements.closeProjectModal.addEventListener("click", closeProjectModal);
elements.cancelProjectButton.addEventListener("click", closeProjectModal);

// Проверка изменённого дедлайна по локальной календарной дате
elements.taskDateInput.addEventListener("change", () => {
    const field = elements.taskDateInput;
    const unchanged = field.value === field.dataset.originalDate;
    field.setCustomValidity(field.value && !unchanged && field.value < getTodayISO() ? "Дедлайн не может быть в прошлом" : "");
});

elements.taskProjectInput.addEventListener("change", () => {
    populateTaskAssigneeSelect(elements.taskProjectInput.value, "");
});

let memberSearchTimer = null;
elements.projectMemberSearch.addEventListener("input", () => {
    const projectId = elements.projectForm.dataset.editingId;
    if (!projectId) return;
    clearTimeout(memberSearchTimer);
    memberSearchVersion++;
    memberSearchTimer = setTimeout(() => {
        renderProjectMemberSearchResults(projectId, elements.projectMemberSearch.value);
    }, 250);
});

// Изменение личного избранного отдельно от редактирования задачи
elements.taskFavoriteInput.addEventListener("change", async () => {
    const id = Number(elements.taskForm.dataset.editingId);
    if (!id) return;
    const version = taskFormVersion;
    const control = elements.taskFavoriteInput;
    control.disabled = true;
    try { await toggleFavorite(id); }
    catch (error) { showToast(getErrorMessage(error)); }
    finally {
        if (version === taskFormVersion) {
            control.checked = Boolean(tasks.find(task => task.id === id)?.favorite);
            control.disabled = false;
        }
    }
});

elements.taskForm.addEventListener("submit", async event => {
    event.preventDefault();
    if (elements.taskSubmitButton.disabled) return;

    const editingId = elements.taskForm.dataset.editingId;
    const formVersion = taskFormVersion;
    const accessMode = elements.taskForm.dataset.accessMode;

    if (editingId && accessMode === "view") return;

    elements.taskSubmitButton.disabled = true;
    try {
        if (editingId && accessMode === "status") {
            if (await changeTaskStatus(editingId, elements.taskStatusInput.value) && formVersion === taskFormVersion) closeTaskModal();
            return;
        }

        const title = elements.taskTitleInput.value.trim();
        if (!title) throw new Error("Введите название задачи.");

        const data = {
            title,
            description: elements.taskDescriptionInput.value.trim(),
            projectId: Number(elements.taskProjectInput.value),
            assigneeId: elements.taskAssigneeInput.value ? Number(elements.taskAssigneeInput.value) : null,
            status: elements.taskStatusInput.value,
            priority: elements.taskPriorityInput.value,
            date: elements.taskDateInput.value || null,
            favorite: elements.taskFavoriteInput.checked
        };

        const saved = editingId ? await updateTask(Number(editingId), data) : await createTask(data);
        if (saved && formVersion === taskFormVersion) closeTaskModal();
    } catch (error) {
        showToast(getErrorMessage(error));
    } finally {
        elements.taskSubmitButton.disabled = false;
    }
});

elements.deleteTaskButton.addEventListener("click", async () => {
    if (elements.deleteTaskButton.disabled) return;
    const taskId = elements.taskForm.dataset.editingId;
    if (!taskId) return;

    elements.deleteTaskButton.disabled = true;
    try {
        await deleteTask(Number(taskId));
    } catch (error) {
        showToast(getErrorMessage(error));
    } finally {
        elements.deleteTaskButton.disabled = false;
    }
});

elements.projectForm.addEventListener("submit", async event => {
    event.preventDefault();
    if (elements.projectSubmitButton.disabled) return;

    const name = elements.projectNameInput.value.trim();
    if (!name) { showToast("Введите название проекта"); return; }

    const description = elements.projectDescriptionInput.value.trim();
    const editingId = elements.projectForm.dataset.editingId;
    if (editingId && !canManageProject(getProject(Number(editingId)))) return;
    const formVersion = projectFormVersion;
    elements.projectSubmitButton.disabled = true;

    try {
        const saved = editingId ? await updateProject(Number(editingId), name, description) : await createProject(name, description);
        if (saved && formVersion === projectFormVersion) closeProjectModal();
    } catch (error) {
        showToast(getErrorMessage(error));
    } finally {
        elements.projectSubmitButton.disabled = false;
    }
});

elements.deleteProjectButton.addEventListener("click", async () => {
    if (elements.deleteProjectButton.disabled) return;
    const projectId = elements.projectForm.dataset.editingId;
    if (!projectId) return;

    elements.deleteProjectButton.disabled = true;
    try {
        await deleteProject(Number(projectId));
    } catch (error) {
        showToast(getErrorMessage(error));
    } finally {
        elements.deleteProjectButton.disabled = false;
    }
});

// ==========================================
// СЕКЦИЯ: Поиск, фильтры и сортировка
// ==========================================
elements.searchInput.addEventListener("input", () => {
    if (["overview", "my-tasks", "favorites"].includes(currentPage)) renderContent();
});

elements.filterButton.addEventListener("click", event => {
    event.stopPropagation();
    const willOpen = elements.filterMenu.classList.contains("hidden");
    closeAllFloatingMenus();
    if (willOpen) positionFloatingMenu(elements.filterMenu, elements.filterButton);
});

elements.sortButton.addEventListener("click", event => {
    event.stopPropagation();
    const willOpen = elements.sortMenu.classList.contains("hidden");
    closeAllFloatingMenus();
    if (willOpen) positionFloatingMenu(elements.sortMenu, elements.sortButton);
});

elements.filterStatus.addEventListener("change", () => {
    filters.status = elements.filterStatus.value;
    renderContent();
});

elements.filterPriority.addEventListener("change", () => {
    filters.priority = elements.filterPriority.value;
    renderContent();
});

elements.filterProject.addEventListener("change", () => {
    filters.project = elements.filterProject.value;
    renderContent();
});

elements.filterOverdue.addEventListener("change", () => {
    filters.overdue = elements.filterOverdue.checked;
    renderContent();
});

elements.resetFiltersButton.addEventListener("click", resetFilters);

elements.sortSelect.addEventListener("change", () => {
    settings.sort = elements.sortSelect.value;
    saveSettings();
    renderContent();
});

// ==========================================
// СЕКЦИЯ: Контекстное меню задачи
// ==========================================
elements.taskMenu.querySelectorAll("button").forEach(button => {
    button.addEventListener("click", async () => {
        const taskId = currentTaskMenuId;
        if (taskId == null) return;
        const action = button.dataset.action;

        try {
            if (action === "edit") openTaskModal("todo", taskId);
            else if (action === "favorite") await toggleFavorite(taskId);
            else if (action === "delete") await deleteTask(taskId);
            else if (STATUS[action]) await changeTaskStatus(taskId, action);
        } catch (error) {
            showToast(getErrorMessage(error));
        }
    });
});

// ==========================================
// СЕКЦИЯ: Глобальные обработчики
// ==========================================
document.addEventListener("click", event => {
    if (!elements.taskMenu.contains(event.target)) closeTaskMenu();
    if (!elements.filterMenu.contains(event.target) && event.target !== elements.filterButton) {
        elements.filterMenu.classList.add("hidden");
    }
    if (!elements.sortMenu.contains(event.target) && event.target !== elements.sortButton) {
        elements.sortMenu.classList.add("hidden");
    }
});

elements.taskModal.addEventListener("click", event => {
    if (event.target === elements.taskModal) closeTaskModal();
});

elements.projectModal.addEventListener("click", event => {
    if (event.target === elements.projectModal) closeProjectModal();
});

document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
        if (!elements.auditModal.classList.contains("hidden")) { closeAuditModal(); return; }
        if (!elements.taskModal.classList.contains("hidden") && !commentsSection.classList.contains("hidden")) {
            hideTaskComments();
            return;
        }
        closeTaskModal();
        closeProjectModal();
        closeMembersModal();
        closeAllFloatingMenus();
    }

    if (!activeDialog() && currentUser && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "p") {
        event.preventDefault();
        elements.searchInput.focus();
    }
});

// ==========================================
// СЕКЦИЯ: Вспомогательные кнопки
// ==========================================
elements.helpButton.addEventListener("click", () => {
    alert("Clarity: создавайте проекты и задачи, перетаскивайте карточки между колонками и используйте Ctrl+p для поиска.");
});

elements.notificationButton.addEventListener("click", async () => {
    try {
        await loadInvitations();
        if (invitations.length) {
            setPage("invitations");
        } else {
            const overdue = tasks.filter(task =>
                Number(task.assigneeId) === Number(currentUser?.id) &&
                Boolean(getProject(task.projectId)) &&
                isOverdue(task)
            ).length;
            alert(overdue ? `Ваших просроченных задач: ${overdue}` : "У вас нет новых приглашений и просроченных задач.");
        }
    } catch (error) {
        showToast(getErrorMessage(error));
    }
});

if (window.matchMedia) {
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", () => {
        if (settings.theme === "system") applyTheme();
    });
}

window.addEventListener("clarity:unauthorized", () => {
    clearAccountSession();
    showToast("Сессия истекла. Войдите снова.");
});

// ==========================================
// СЕКЦИЯ: Окно участников проекта
// ==========================================
elements.membersFab.addEventListener("click", openMembersModal);
elements.closeMembersModal.addEventListener("click", closeMembersModal);
elements.membersCloseButton.addEventListener("click", closeMembersModal);

// Выход из проекта прямо из списка участников
elements.membersLeaveButton.addEventListener("click", event => {
    const project = getCurrentProject();
    if (!project) return;
    runButtonAction(event.currentTarget, () => leaveProject(project.id));
});

elements.membersModal.addEventListener("click", event => {
    if (event.target === elements.membersModal) closeMembersModal();
});

elements.membersAddButton.addEventListener("click", () => {
    const project = getCurrentProject();
    if (!project || !canManageProject(project)) return;
    closeMembersModal();
    openProjectModal(project.id);
});

setAuthMode("login");
initializeAuth();