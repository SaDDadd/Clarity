// Файл для управления модальными окнами (задачи, проекты, участники)

// Отрисовка результатов поиска пользователей для добавления в проект
let memberSearchVersion = 0;
async function renderProjectMemberSearchResults(projectId, query) {
    const version = ++memberSearchVersion, generation = sessionGeneration;
    const isCurrent = () => generation === sessionGeneration && version === memberSearchVersion && Number(elements.projectForm.dataset.editingId) === Number(projectId) && normalizeNickname(elements.projectMemberSearch.value) === normalizeNickname(query);
    const project = getProject(projectId);
    if (!project || !canManageProject(project)) return;

    const normalizedQuery = normalizeNickname(query);
    elements.projectMemberSearchResults.innerHTML = "";
    if (normalizedQuery.length < 2) return;

    try {
        const accounts = await searchUsers(normalizedQuery);
        if (!isCurrent()) return;
        const filtered = accounts
            .filter(account => Number(account.id) !== Number(project.adminId))
            .slice(0, 8);

        filtered.forEach(account => userCache.set(Number(account.id), account.username));

        if (!filtered.length) {
            elements.projectMemberSearchResults.innerHTML = `<div class="member-search-empty">Пользователи не найдены.</div>`;
            return;
        }

        filtered.forEach(account => {
            const isMember = project.memberIds.some(id => Number(id) === Number(account.id));
            const row = document.createElement("div");
            row.className = "project-member-result";
            row.innerHTML = `
                <div class="project-member-identity">
                    <div class="member-avatar">${escapeHTML(getInitials(account.username))}</div>
                    <div class="project-member-copy">
                        <strong>@${escapeHTML(account.username)}</strong>
                        <span>${escapeHTML(account.email)}</span>
                    </div>
                </div>
                ${isMember
                    ? `<span class="role-badge member">Уже участник</span>`
                    : `<button class="member-add-button" type="button">Пригласить</button>`}
            `;

            row.querySelector(".member-add-button")?.addEventListener("click", async event => {
                const button = event.currentTarget;
                if (button.disabled) return;
                button.disabled = true;
                try {
                    if (await inviteProjectMember(project.id, account.id, document.getElementById("inviteMessageInput").value)) button.textContent = "Отправлено";
                    else button.disabled = false;
                } catch (error) {
                    button.disabled = false;
                    showToast(getErrorMessage(error));
                }
            });
            elements.projectMemberSearchResults.appendChild(row);
        });
    } catch (error) {
        if (isCurrent()) elements.projectMemberSearchResults.innerHTML = `<div class="member-search-empty">${escapeHTML(getErrorMessage(error))}</div>`;
    }
}

// Отрисовка списка участников проекта в модальном окне управления
function renderProjectMembers(projectId) {
    const project = getProject(projectId);
    if (!project) return;

    const admin = canManageProject(project);
    elements.projectMembersSection.classList.remove("hidden");
    updateProjectFormAccess(project);
    elements.projectRoleBadge.textContent = ROLE[getProjectRole(project)] || "Нет доступа";
    elements.projectRoleBadge.classList.toggle("member", getProjectRole(project) === "member");
    elements.projectRoleBadge.classList.toggle("curator", getProjectRole(project) === "curator");
    elements.projectMemberSearchWrap.classList.toggle("hidden", !admin);
    // Не показываем отправленные приглашения после потери прав управления
    document.getElementById("projectInvitationsSection")?.classList.toggle("hidden", !admin);
    if (!admin) invitationRenderVersion++;

    const accounts = getProjectAccounts(projectId);
    elements.projectMembersList.innerHTML = "";

    accounts.forEach(account => {
        const isAdminAccount = account.role === "admin";
        const row = document.createElement("div");
        row.className = "project-member-row";
        row.innerHTML = `
            <div class="project-member-identity">
                <div class="member-avatar">${escapeHTML(getInitials(account.nickname || account.name))}</div>
                <div class="project-member-copy">
                    <strong>@${escapeHTML(account.nickname || account.name)}</strong>
                    <span>${escapeHTML(account.email)}</span>
                </div>
            </div>
            <div class="member-actions">
                <span class="role-badge ${isAdminAccount ? "" : account.role === "curator" ? "curator" : "member"}">${escapeHTML(ROLE[account.role] || account.role)}</span>
                ${admin && !isAdminAccount && account.id !== currentUser?.id && project.members.some(m => Number(m.user_id) === account.id) ? `
                    <button class="small-action member-role-button" type="button">${account.role === "curator" ? "Сделать участником" : "Сделать куратором"}</button>
                    ${isProjectAdmin(project) ? '<button class="small-action member-transfer-button" type="button">Передать администрирование</button>' : ""}
                    <button class="member-remove-button" type="button">Удалить</button>` : ""}
            </div>
        `;

        row.querySelector(".member-role-button")?.addEventListener("click", async event => {
            await runButtonAction(event.currentTarget, () => changeMemberRole(project.id, account.id, account.role === "curator" ? "member" : "curator"));
        });
        row.querySelector(".member-transfer-button")?.addEventListener("click", async event => {
            await runButtonAction(event.currentTarget, () => transferProjectAdmin(project.id, account.id));
        });
        row.querySelector(".member-remove-button")?.addEventListener("click", async () => {
            try {
                await removeProjectMember(project.id, account.id);
            } catch (error) {
                showToast(getErrorMessage(error));
            }
        });
        elements.projectMembersList.appendChild(row);
        updateMemberRowName(row, account.id);
    });

    if (admin) {
        renderProjectMemberSearchResults(project.id, elements.projectMemberSearch.value);
        renderProjectInvitations(project.id);
    }
}

// Заполнение селекта проектов в модалке задачи
function populateTaskProjectSelect(selectedId = currentProjectId, adminOnly = true) {
    const source = adminOnly ? getAdminProjects() : getAccessibleProjects();
    elements.taskProjectInput.innerHTML = source.map(project =>
        `<option value="${project.id}">${escapeHTML(project.name)}</option>`
    ).join("");

    if (selectedId != null && source.some(project => Number(project.id) === Number(selectedId))) {
        elements.taskProjectInput.value = String(selectedId);
    }
}

// Заполнение селекта исполнителей в модалке задачи
function populateTaskAssigneeSelect(projectId, selectedId = "") {
    const project = getProject(projectId);
    const accounts = project ? getProjectAccounts(project.id) : [];
    elements.taskAssigneeInput.innerHTML =
        `<option value="">Не назначен</option>` +
        accounts.map(account => {
            const role = ROLE[account.role] || account.role;
            return `<option value="${escapeAttribute(account.id)}">@${escapeHTML(account.nickname || account.name)} — ${escapeHTML(role)}</option>`;
        }).join("");

    if (selectedId != null && accounts.some(account => Number(account.id) === Number(selectedId))) {
        elements.taskAssigneeInput.value = String(selectedId);
    } else {
        elements.taskAssigneeInput.value = "";
    }
    const version = taskFormVersion, generation = sessionGeneration;
    accounts.forEach(account => {
        ensureUserCached(account.id).then(name => {
            if (!name || generation !== sessionGeneration || version !== taskFormVersion || Number(elements.taskProjectInput.value) !== Number(projectId)) return;
            const option = [...elements.taskAssigneeInput.options].find(item => Number(item.value) === account.id);
            if (option) option.textContent = `@${name} — ${ROLE[account.role] || account.role}`;
        });
    });
}

// Установка прав доступа (readonly) для формы задачи
function setTaskFormAccess(mode) {
    const fullEdit = mode === "admin" || mode === "create";
    const statusOnly = mode === "status";
    const performer = mode === "performer";
    elements.taskForm.classList.toggle("form-readonly", mode === "view");

    [
        elements.taskTitleInput,
        elements.taskDescriptionInput,
        elements.taskProjectInput,
        elements.taskAssigneeInput,
        elements.taskPriorityInput,
        elements.taskDateInput,
        elements.taskFavoriteInput
    ].forEach(control => control.disabled = !fullEdit);

    if (performer) [elements.taskTitleInput, elements.taskDescriptionInput, elements.taskFavoriteInput].forEach(control => control.disabled = false);
    elements.taskProjectInput.disabled = mode !== "create";
    elements.taskFavoriteInput.closest("label").classList.remove("hidden");
    elements.taskFavoriteInput.disabled = false;
    elements.taskStatusInput.disabled = !(fullEdit || statusOnly || performer);
    elements.taskSubmitButton.classList.toggle("hidden", mode === "view");
}

// Открытие модального окна задачи
function openTaskModal(status = "todo", taskId = null) {
    taskFormVersion++;
    closeTaskComments();
    commentsToggle.classList.add("hidden");
    const adminProjects = getAdminProjects();
    if (!taskId && !adminProjects.length) {
        showToast("Создавать задачи может администратор или куратор проекта");
        return;
    }

    closeAllFloatingMenus();
    elements.taskForm.reset();
    delete elements.taskForm.dataset.editingId;
    delete elements.taskForm.dataset.accessMode;
    elements.deleteTaskButton.classList.add("hidden");

    if (taskId) {
        const task = tasks.find(item => Number(item.id) === Number(taskId));
        if (!task || !getProject(task.projectId)) return;

        const admin = canManageTask(task);
        const statusOnly = !admin && isTaskPerformer(task);
        const mode = admin ? "admin" : (statusOnly ? "performer" : "view");

        elements.taskForm.dataset.editingId = String(task.id);
        elements.taskForm.dataset.accessMode = mode;
        elements.taskModalTitle.textContent = canEditTask(task) ? "Редактировать задачу" : "Задача";
        elements.taskModalSubtitle.textContent = admin
            ? "Измените параметры и назначьте исполнителя"
            : (statusOnly ? "Вы назначены исполнителем и можете изменить название, описание и статус" : "Просмотр задачи проекта и личное избранное");
        elements.taskSubmitButton.textContent = "Сохранить";
        elements.deleteTaskButton.classList.toggle("hidden", !admin);

        populateTaskProjectSelect(task.projectId, admin);
        if (!Array.from(elements.taskProjectInput.options).some(option => Number(option.value) === Number(task.projectId))) {
            elements.taskProjectInput.innerHTML = `<option value="${task.projectId}">${escapeHTML(getProjectName(task.projectId))}</option>`;
        }
        elements.taskProjectInput.value = String(task.projectId);
        populateTaskAssigneeSelect(task.projectId, task.assigneeId);

        elements.taskTitleInput.value = task.title;
        elements.taskDescriptionInput.value = task.description;
        elements.taskStatusInput.value = task.status;
        elements.taskPriorityInput.value = task.priority;
        elements.taskDateInput.value = task.date || "";
        elements.taskFavoriteInput.checked = task.favorite;
        setTaskFormAccess(mode);
    } else {
        const selectedProject = getProject(currentProjectId);
        const projectId = selectedProject && canManageProject(selectedProject)
            ? selectedProject.id
            : adminProjects[0].id;

        elements.taskForm.dataset.accessMode = "create";
        elements.taskModalTitle.textContent = "Новая задача";
        elements.taskModalSubtitle.textContent = "Создайте задачу и назначьте исполнителя из участников проекта";
        elements.taskSubmitButton.textContent = "Создать задачу";
        populateTaskProjectSelect(projectId, true);
        elements.taskProjectInput.value = String(projectId);
        populateTaskAssigneeSelect(projectId, "");
        elements.taskStatusInput.value = status;
        elements.taskPriorityInput.value = "medium";
        elements.taskFavoriteInput.checked = false;
        setTaskFormAccess("create");
    }

    // Старый просроченный срок можно сохранить без изменения.
    elements.taskDateInput.dataset.originalDate = elements.taskDateInput.value;
    elements.taskDateInput.min = elements.taskDateInput.value && elements.taskDateInput.value < getTodayISO() ? elements.taskDateInput.value : getTodayISO();
    elements.taskDateInput.setCustomValidity("");
    showDialog(elements.taskModal, elements.taskTitleInput);
    // Комментарии доступны только для уже созданной задачи.
    commentsToggle.classList.toggle("hidden", !taskId);
    const version = taskFormVersion, generation = sessionGeneration;
    const projectId = Number(elements.taskProjectInput.value);
    const project = getProject(projectId);
    if (project && !project.members.length) {
        api("GET", `/projects/${projectId}`).then(raw => {
            if (generation !== sessionGeneration || version !== taskFormVersion || Number(elements.taskProjectInput.value) !== projectId) return;
            const live = getProjectRaw(projectId);
            const mapped = mapProjectFromServer(raw);
            if (!live || mapped.id !== projectId) return;
            Object.assign(live, mapped);
            populateTaskAssigneeSelect(projectId, elements.taskAssigneeInput.value);
        }).catch(error => { if (generation === sessionGeneration && version === taskFormVersion) showToast(getErrorMessage(error)); });
    }
}

// Закрытие модального окна задачи
function closeTaskModal() {
    taskFormVersion++;
    closeTaskComments();
    hideDialog(elements.taskModal);
    elements.taskForm.reset();
    elements.taskForm.classList.remove("form-readonly");
    [
        elements.taskTitleInput,
        elements.taskDescriptionInput,
        elements.taskProjectInput,
        elements.taskAssigneeInput,
        elements.taskStatusInput,
        elements.taskPriorityInput,
        elements.taskDateInput,
        elements.taskFavoriteInput
    ].forEach(control => control.disabled = false);
    delete elements.taskForm.dataset.editingId;
    delete elements.taskForm.dataset.accessMode;
}

// Добавление кнопки "Пригласить" в модалку проекта
function addInviteButtonToProjectModal(project) {
    let button = document.getElementById("inviteProjectButton");
    if (!button) {
        button = document.createElement("button");
        button.id = "inviteProjectButton";
        button.className = "small-action";
        button.type = "button";
        button.textContent = "Пригласить";
        elements.projectMembersSection.querySelector(".project-members-heading")?.appendChild(button);
    }

    button.classList.toggle("hidden", !project || !canManageProject(project));
    button.onclick = () => {
        elements.projectMemberSearch.focus();
        showToast("Найдите пользователя по нику и нажмите «Пригласить».");
    };
}

// Открытие модального окна проекта
function openProjectModal(projectId = null) {
    projectFormVersion++;
    closeAllFloatingMenus();
    elements.projectForm.reset();
    elements.projectNameInput.readOnly = false;
    elements.projectDescriptionInput.readOnly = false;
    elements.projectSubmitButton.classList.remove("hidden");
    elements.cancelProjectButton.textContent = "Отмена";
    delete elements.projectForm.dataset.editingId;
    elements.deleteProjectButton.classList.add("hidden");
    elements.projectMembersSection.classList.add("hidden");
    elements.projectMemberSearchResults.innerHTML = "";
    elements.projectMemberSearch.value = "";
    document.getElementById("inviteMessageInput").value = "";

    if (projectId) {
        const project = getProject(projectId);
        if (!project) return;
        elements.projectForm.dataset.editingId = String(project.id);
        elements.projectModalTitle.textContent = "Управление проектом";
        elements.projectModalSubtitle.textContent = "Название, описание, роли и участники проекта";
        updateProjectFormAccess(project);
        elements.projectSubmitButton.textContent = "Сохранить";
        elements.deleteProjectButton.classList.toggle("hidden", !isProjectAdmin(project));
        elements.projectNameInput.value = project.name;
        elements.projectDescriptionInput.value = project.description;
        renderProjectMembers(project.id);
        addInviteButtonToProjectModal(project);
    } else {
        elements.projectModalTitle.textContent = "Новый проект";
        elements.projectModalSubtitle.textContent = "После создания вы автоматически станете администратором";
        elements.projectSubmitButton.textContent = "Создать проект";
    }

    showDialog(elements.projectModal, elements.projectNameInput);
    if (projectId) loadProjectDetails(projectId).catch(error => {
        if (Number(elements.projectForm.dataset.editingId) === Number(projectId)) showToast(getErrorMessage(error));
    });
}

// Закрытие модального окна проекта
function closeProjectModal() {
    projectFormVersion++;
    clearTimeout(memberSearchTimer);
    memberSearchVersion++;
    invitationRenderVersion++;
    hideDialog(elements.projectModal);
    elements.projectForm.reset();
    elements.projectMembersSection.classList.add("hidden");
    elements.projectMemberSearchResults.innerHTML = "";
    elements.projectMemberSearch.value = "";
    document.getElementById("inviteMessageInput").value = "";
    delete elements.projectForm.dataset.editingId;
}

// Отрисовка модального окна со списком участников (вызывается по FAB)
function renderMembersModal() {
    const project = getCurrentProject();
    if (!project) {
        closeMembersModal();
        return;
    }

    const admin = canManageProject(project);
    const total = (project.memberIds || []).length + 1;

    elements.membersModalSubtitle.textContent = `Роль: ${ROLE[getProjectRole(project)] || "Нет доступа"} · участников: ${total}`;
    if (project.roleConflicts?.length) elements.membersModalSubtitle.textContent += " · роли на сервере не согласованы";

    elements.membersAddButton.classList.toggle("hidden", !admin);
    elements.membersLeaveButton.classList.toggle("hidden", !canAccessProject(project));

    const accounts = getProjectAccounts(project.id);
    elements.membersModalList.innerHTML = "";

    if (!accounts.length) {
        elements.membersModalList.innerHTML = `<div class="member-search-empty">В проекте пока нет участников.</div>`;
        return;
    }

    accounts.forEach(account => {
        const isAdminAccount = account.role === "admin";
        const row = document.createElement("div");
        row.className = "project-member-row";
        row.innerHTML = `
            <div class="project-member-identity">
                <div class="member-avatar">${escapeHTML(getInitials(account.nickname || account.name))}</div>
                <div class="project-member-copy">
                    <strong>@${escapeHTML(account.nickname || account.name)}</strong>
                    <span>${escapeHTML(account.email || "—")}</span>
                </div>
            </div>
            <div class="member-actions">
                <span class="role-badge ${isAdminAccount ? "" : account.role === "curator" ? "curator" : "member"}">${escapeHTML(ROLE[account.role] || account.role)}</span>
                ${admin && !isAdminAccount && account.id !== currentUser?.id && project.members.some(m => Number(m.user_id) === account.id) ? `<button class="small-action member-role-button" type="button">${account.role === "curator" ? "Сделать участником" : "Сделать куратором"}</button>` : ""}
            </div>
        `;
        row.querySelector(".member-role-button")?.addEventListener("click", event => {
            runButtonAction(event.currentTarget, () => changeMemberRole(project.id, account.id, account.role === "curator" ? "member" : "curator"));
        });
        elements.membersModalList.appendChild(row);
        updateMemberRowName(row, account.id);
    });
}

// Подстановка имени участника после асинхронной загрузки
function updateMemberRowName(row, userId) {
    const generation = sessionGeneration;
    ensureUserCached(userId).then(name => {
        if (!name || generation !== sessionGeneration || !row.isConnected) return;
        const nameEl = row.querySelector(".project-member-copy strong");
        const avatarEl = row.querySelector(".member-avatar");
        if (nameEl) nameEl.textContent = `@${name}`;
        if (avatarEl) avatarEl.textContent = getInitials(name);
    });
}

// Открытие модального окна участников
function openMembersModal() {
    const project = getCurrentProject();
    if (!project) {
        showToast("Сначала выберите проект");
        return;
    }
    closeAllFloatingMenus();
    renderMembersModal();
    showDialog(elements.membersModal, elements.closeMembersModal);
    loadProjectDetails(project.id).catch(error => { if (!elements.membersModal.classList.contains("hidden")) showToast(getErrorMessage(error)); });
}

// Закрытие модального окна участников
function closeMembersModal() {
    hideDialog(elements.membersModal);
    elements.membersModalList.innerHTML = "";
}
// Настройки доступны участнику для чтения; редактирование остаётся у администратора и куратора
function updateProjectFormAccess(project) {
    const editable = canManageProject(project);
    elements.projectNameInput.readOnly = !editable;
    elements.projectDescriptionInput.readOnly = !editable;
    elements.projectSubmitButton.classList.toggle("hidden", !editable);
    elements.deleteProjectButton.classList.toggle("hidden", !isProjectAdmin(project));
    elements.cancelProjectButton.textContent = editable ? "Отмена" : "Закрыть";
    elements.projectModalTitle.textContent = editable ? "Управление проектом" : "Сведения о проекте";
    const inviteButton = document.getElementById("inviteProjectButton");
    if (inviteButton) inviteButton.classList.toggle("hidden", !editable);
}
