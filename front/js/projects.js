// Файл для работы с проектами (права, загрузка, создание, удаление)

// Получение проекта из массива без проверки прав
function getProjectRaw(projectId) {
    const id = Number(projectId);
    return projects.find(project => Number(project.id) === id) || null;
}

// Проверка, является ли пользователь администратором проекта
function isProjectAdmin(project, userId = currentUser?.id) {
    return Boolean(project && userId != null && Number(project.adminId) === Number(userId));
}

// Проверка, может ли пользователь управлять проектом (админ или куратор)
function canManageProject(project) {
    return Boolean(currentUser?.id != null && (isProjectAdmin(project) ||
        (isProjectMember(project) && project.role === "curator")));
}

// Получение роли текущего пользователя в проекте
function getProjectRole(project) {
    if (isProjectAdmin(project)) return "admin";
    if (!isProjectMember(project)) return null;
    return project.role === "curator" ? "curator" : "member";
}

// Проверка, является ли пользователь участником проекта
function isProjectMember(project, userId = currentUser?.id) {
    return Boolean(
        project &&
        userId != null &&
        Array.isArray(project.memberIds) &&
        project.memberIds.some(id => Number(id) === Number(userId))
    );
}

// Проверка доступа к проекту
function canAccessProject(project, userId = currentUser?.id) {
    return isProjectAdmin(project, userId) || isProjectMember(project, userId);
}

// Получение списка доступных проектов
function getAccessibleProjects() {
    return projects.filter(project => canAccessProject(project));
}

// Получение списка проектов, которыми можно управлять
function getAdminProjects() {
    return projects.filter(project => canManageProject(project));
}

// Получение проекта, если есть доступ
function getProject(projectId) {
    const project = getProjectRaw(projectId);
    return project && canAccessProject(project) ? project : null;
}

// Получение списка аккаунтов участников проекта
function getProjectAccounts(projectId) {
    const project = getProject(projectId);
    if (!project) return [];
    const members = Array.isArray(project.members) ? project.members : [];
    const ids = [project.adminId, ...(project.memberIds || [])].filter(id => Number.isInteger(Number(id)));
    const result = [];
    const seen = new Set();

    ids.forEach(id => {
        const numberId = Number(id);
        if (seen.has(numberId)) return;
        seen.add(numberId);
        const member = members.find(item => Number(item?.user_id ?? item?.id) === numberId);
        const knownName = numberId === Number(currentUser?.id)
            ? currentUser.username
            : cleanNickname(member?.username || member?.nickname || member?.name);
        if (knownName) userCache.set(numberId, knownName);
        const nickname = knownName || userCache.get(numberId);
        const email = String(member?.email || "");

        // Даже при устаревшем кэше у проекта отображается только один администратор
        const role = numberId === Number(project.adminId) ? "admin"
            : (numberId === Number(currentUser?.id) ? getProjectRole(project) : member?.role) === "curator" ? "curator" : "member";
        result.push({
            id: numberId,
            nickname: nickname || `Пользователь #${numberId}`,
            name: nickname || `Пользователь #${numberId}`,
            email,
            role
        });
    });
    return result;
}

// Получение текущего выбранного проекта
function getCurrentProject() {
    return getProject(currentProjectId);
}

// Получение задач текущего проекта
function getProjectTasks(projectId = currentProjectId) {
    const id = Number(projectId);
    if (!getProject(id)) return [];
    return tasks.filter(task => Number(task.projectId) === id);
}

// Получение названия проекта по ID
function getProjectName(projectId) {
    return getProject(projectId)?.name || "Без проекта";
}

// Загрузка всех проектов и задач с сервера
let workspaceRequest = 0;
const projectRequests = new Map();
// Подтверждённые PATCH изменения ролей, которые GET ещё может не увидеть из-за кэша.
const confirmedMemberRoles = new Map();
const MEMBER_ROLE_SYNC_TTL = 125000; // TTL кэша проекта на сервере (120 с) + запас

// Согласование подтверждённых изменений с очередным ответом сервера
function reconcileMemberRoles(project, freshRoles = new Map()) {
    const changes = confirmedMemberRoles.get(project.id);
    if (!changes) return;

    for (const [userId, change] of changes) {
        if (change.generation !== sessionGeneration || change.adminId !== project.adminId ||
            userId === project.adminId || !project.memberIds.includes(userId) ||
            Date.now() >= change.expiresAt) {
            changes.delete(userId);
            continue;
        }
        const freshRole = freshRoles.get(userId);
        if (freshRole === change.role) change.confirmed = true;
        else if (freshRole && change.confirmed) {
            changes.delete(userId);
            continue;
        }
        const member = project.members.find(item => Number(item.user_id ?? item.id) === userId);
        if (member) member.role = change.role;
        else project.members.push({ user_id: userId, role: change.role });
    }
    if (!changes.size) confirmedMemberRoles.delete(project.id);
}

// Согласование кэшированных деталей проекта со списком участников из отдельного API.
function mergeProjectMembers(project, accounts) {
    const freshRoles = new Map();
    for (const account of accounts) {
        const uid = Number(account.user_id ?? account.id);
        if (!Number.isInteger(uid) || uid <= 0) continue;
        const role = account.role_project ?? account.role;
        let member = project.members.find(item => Number(item.user_id ?? item.id) === uid);
        if (!member) {
            member = { user_id: uid };
            project.members.push(member);
        }
        if (account.username != null) {
            member.username = Array.isArray(account.username) ? account.username.join("") : account.username;
            if (member.username) userCache.set(uid, cleanNickname(member.username));
        }
        if (account.email != null) member.email = account.email;
        if (["admin", "curator", "member"].includes(role)) {
            freshRoles.set(uid, role);
            member.role = uid === project.adminId ? "admin" : role === "curator" ? "curator" : "member";
        } else if (!member.role) member.role = uid === project.adminId ? "admin" : "member";
        if (uid !== project.adminId && !project.memberIds.includes(uid)) project.memberIds.push(uid);
    }
    return freshRoles;
}
// Отмена применения устаревших данных проекта
function invalidateProjectReads(projectId) {
    workspaceRequest++;
    projectRequests.delete(Number(projectId));
}
// Проверка названия и описания проекта
function validateProjectData(name, description) {
    if (!name.trim() || name.trim().length > 100) throw new Error("Название проекта: от 1 до 100 символов");
    if (description.trim().length > 1000) throw new Error("Описание проекта: не более 1000 символов");
}
// Обновление данных после подтверждения записи сервером
async function refreshProjectAfterWrite(projectId, generation) {
    try { await loadProjectDetails(projectId); }
    catch (error) {
        if (generation === sessionGeneration) showToast("Изменения сохранены, но не удалось обновить данные: " + getErrorMessage(error));
    }
}
// Загрузка доступных проектов и задач с учётом личного избранного
async function loadWorkspaceFromServer() {
    const request = ++workspaceRequest;
    const generation = sessionGeneration;
    const [projectResult, allTasks, personalTasks, favorites] = await Promise.all([
        apiAll("/projects/all"),
        apiAll("/tasks/all"),
        apiAll("/tasks"),
        apiAll("/tasks/favorites")
    ]);

    assertSession(generation);
    if (request !== workspaceRequest) return false;
    const rawProjects = projectResult;
    const favoriteIds = new Set(favorites.map(task => Number(task.task_id)));
    const combined = new Map([...favorites, ...personalTasks, ...allTasks].map(task => [Number(task.task_id), task]));
    const rawTasks = [...combined.values()].map(task => ({ ...task, is_favorite: favoriteIds.has(Number(task.task_id)) }));


    const oldProjects = new Map(projects.map(project => [project.id, project]));
    projects = rawProjects
        .map(mapProjectFromServer)
        .filter(project => Number.isInteger(project.id) && project.id > 0)
        .map(project => {
            const previous = oldProjects.get(project.id);
            if (!project.members.length && previous) {
                const ids = new Set([project.adminId, ...project.memberIds]);
                project.members = previous.members.filter(member => ids.has(Number(member.user_id))).map(member => ({
                    ...member, role: Number(member.user_id) === project.adminId ? "admin" : member.role === "curator" ? "curator" : "member"
                }));
            }
            reconcileMemberRoles(project);
            return project;
        });

    // Список проектов не содержит ролей остальных участников, но подтверждает их состав.
    for (const [projectId, changes] of confirmedMemberRoles) {
        const project = getProjectRaw(projectId);
        for (const [userId, change] of changes) {
            if (!project || !project.memberIds.includes(userId) || project.adminId !== change.adminId ||
                change.generation !== generation || Date.now() >= change.expiresAt) changes.delete(userId);
        }
        if (!changes.size) confirmedMemberRoles.delete(projectId);
    }

    tasks = rawTasks
        .map(mapTaskFromServer)
        .filter(task => Number.isInteger(task.id) && getProject(task.projectId));

    const ids = new Set([...projects.flatMap(project => [project.adminId, ...project.memberIds]), ...tasks.map(task => task.assigneeId)]);
    for (const id of ids) if (id) ensureUserCached(id);

    currentProjectDetails = getCurrentProject();
    projectTaskCache.clear();
    projects.forEach(project => projectTaskCache.set(project.id, []));
    tasks.forEach(task => {
        const id = Number(task.projectId);
        if (!projectTaskCache.has(id)) projectTaskCache.set(id, []);
        projectTaskCache.get(id).push(task);
    });

    validateCurrentProject();
    return true;
}

// Загрузка деталей конкретного проекта и его задач
async function loadProjectDetails(projectId) {
    const id = Number(projectId);
    const generation = sessionGeneration;
    const request = Symbol();
    projectRequests.set(id, request);
    const [detailsResult, taskResult, memberResult] = await Promise.all([
        api("GET", `/projects/${id}`),
        apiAll(`/projects/${id}/tasks`),
        apiAll(`/projects/${id}/members`).catch(() => [])
    ]);

    if (generation !== sessionGeneration || projectRequests.get(id) !== request || !getProject(id)) return;
    const mappedProject = mapProjectFromServer(detailsResult);
    const freshRoles = mergeProjectMembers(mappedProject, memberResult);
    for (const member of mappedProject.members) {
        if (member.username) userCache.set(Number(member.user_id), cleanNickname(member.username));
    }
    if (mappedProject.id !== id) throw new Error("Сервер вернул другой проект");
    reconcileMemberRoles(mappedProject, freshRoles);
    const index = projects.findIndex(project => Number(project.id) === id);
    if (index >= 0) projects[index] = mappedProject;
    else projects.push(mappedProject);

    // Бэкенд FastAPI возвращает объект с массивом внутри поля items
    const rawTasks = taskResult;
    const mappedTasks = rawTasks.map(mapTaskFromServer).filter(task => Number(task.projectId) == id);

    projectTaskCache.set(id, mappedTasks);
    tasks = tasks.filter(task => Number(task.projectId) !== id);
    tasks.push(...mappedTasks);

    if (Number(currentProjectId) === id) currentProjectDetails = mappedProject;
    mappedTasks.forEach(task => {
        if (task.assigneeId) ensureUserCached(task.assigneeId);
    });

    if (Number(elements.projectForm.dataset.editingId) === id) renderProjectMembers(id);
    if (!elements.membersModal.classList.contains("hidden") && Number(currentProjectId) === id) renderMembersModal();
    if (currentPage !== "settings") render();
    return mappedProject;
}

// Создание нового проекта
async function createProject(name, description) {
    if (!currentUser) return false;
    validateProjectData(name, description);
    return withWriteLock("project:create", async generation => {
        const result = await api("POST", "/projects", {
            project_name: name.trim(), project_description: description.trim()
        });
        assertSession(generation);
        const project = mapProjectFromServer(result);
        invalidateProjectReads(project.id);
        if (!Number.isInteger(project.id) || project.id <= 0) {
            try {
                await loadWorkspaceFromServer();
                assertSession(generation);
                render();
            } catch (error) {
                assertSession(generation);
                showToast("Проект создан, но не удалось обновить список: " + getErrorMessage(error));
            }
            return true;
        }
        projects = projects.filter(item => item.id !== project.id);
        projects.push(project);
        projectTaskCache.set(project.id, []);
        currentProjectId = project.id;
        currentPage = "overview";
        saveSettings(); render();
        await refreshProjectAfterWrite(project.id, generation);
        assertSession(generation); showToast("✓ Проект создан — вы администратор");
        return true;
    });
}

// Изменение названия и описания проекта
async function updateProject(projectId, name, description) {
    const project = getProject(projectId);
    if (!project || !canManageProject(project)) { showToast("Только администратор или куратор могут изменять проект"); return false; }
    validateProjectData(name, description);
    const patch = {};
    if (name.trim() !== project.name) patch.project_name = name.trim();
    if (description.trim() !== project.description) patch.project_description = description.trim();
    if (!Object.keys(patch).length) return true;
    return withWriteLock(`project:${project.id}`, async generation => {
        await api("PUT", `/projects/${project.id}`, patch);
        assertSession(generation); invalidateProjectReads(project.id);
        const live = getProjectRaw(project.id);
        if (live) { if (patch.project_name !== undefined) live.name = patch.project_name; if (patch.project_description !== undefined) live.description = patch.project_description; }
        render(); await refreshProjectAfterWrite(project.id, generation);
        assertSession(generation); showToast("✓ Проект обновлён");
        return true;
    });
}

// Удаление проекта из локального состояния
function removeLocalProject(projectId) {
    const id = Number(projectId);
    invalidateProjectReads(id);
    projects = projects.filter(item => item.id !== id);
    tasks = tasks.filter(task => task.projectId !== id);
    projectTaskCache.delete(id);
    confirmedMemberRoles.delete(id);
    if (Number(currentProjectId) === id) { currentProjectId = null; currentProjectDetails = null; }
    validateCurrentProject();
    if (Number(elements.projectForm.dataset.editingId) === id) closeProjectModal();
    closeMembersModal(); closeAllFloatingMenus();
    saveSettings(); render();
}

// Удаление проекта администратором
async function deleteProject(projectId) {
    const project = getProject(projectId);
    if (!project || !isProjectAdmin(project)) { showToast("Только администратор может удалить проект"); return false; }
    return withWriteLock(`project:${project.id}`, async generation => {
        if (!confirm(`Удалить проект "${project.name}"?`)) return false;
        await api("DELETE", `/projects/${project.id}`);
        assertSession(generation); removeLocalProject(project.id);
        showToast("✓ Проект удалён"); return true;
    });
}

// Выход пользователя из проекта
async function leaveProject(projectId) {
    const project = getProject(projectId);
    if (!project) return false;
    const extra = isProjectAdmin(project) ? " Если других участников нет, сервер удалит проект; иначе назначит нового администратора." : " Ваши задачи будут сняты с вас.";
    return withWriteLock(`project:${project.id}`, async generation => {
        if (!confirm(`Выйти из проекта «${project.name}»?${extra}`)) return false;
        await api("DELETE", `/projects/${project.id}/leave`);
        assertSession(generation); removeLocalProject(project.id);
        showToast("✓ Вы вышли из проекта"); return true;
    });
}

// Выбор проекта для просмотра
async function selectProject(projectId) {
    const project = getProject(projectId);
    if (!project) return;
    currentProjectId = Number(projectId);
    currentProjectDetails = null;
    currentPage = "overview";
    closeAllFloatingMenus();
    saveSettings();
    render();

    try {
        await loadProjectDetails(currentProjectId);
    } catch (error) {
        showToast(getErrorMessage(error));
    }
}

// Управление участниками и приглашениями
async function addProjectMember(projectId, userId) {
    const project = getProject(projectId);
    const id = Number(userId);
    if (!canManageProject(project) || !Number.isInteger(id) || id <= 0 || id === Number(currentUser?.id) || id === project.adminId || project.memberIds.includes(id)) return false;
    return withWriteLock(`project:${project.id}`, async generation => {
        await api("POST", `/projects/${project.id}/members`, { user_id: id });
        assertSession(generation); invalidateProjectReads(project.id);
        await refreshProjectAfterWrite(project.id, generation);
        assertSession(generation); showToast("✓ Участник добавлен"); return true;
    });
}

async function removeProjectMember(projectId, userId) {
    const project = getProject(projectId);
    const id = Number(userId);
    if (!canManageProject(project) || id === project.adminId || id === Number(currentUser?.id) || !project.memberIds.includes(id)) return false;
    return withWriteLock(`project:${project.id}`, async generation => {
        if (!confirm(`Удалить @${getNicknameById(id)} из проекта?`)) return false;
        await api("DELETE", `/projects/${project.id}/members/${id}`);
        assertSession(generation); invalidateProjectReads(project.id);
        const live = getProjectRaw(project.id);
        if (live) { live.memberIds = live.memberIds.filter(value => value !== id); live.members = live.members.filter(member => Number(member.user_id ?? member.id) !== id); }
        confirmedMemberRoles.get(project.id)?.delete(id);
        tasks.forEach(task => { if (task.projectId === project.id && task.assigneeId === id) task.assigneeId = null; });
        render(); await refreshProjectAfterWrite(project.id, generation);
        assertSession(generation); showToast("✓ Участник удалён"); return true;
    });
}

async function inviteProjectMember(projectId, userId, message = "") {
    if (message.length > 1000) throw new Error("Комментарий: не более 1000 символов");
    const project = getProject(projectId);
    const id = Number(userId);
    if (!canManageProject(project) || !Number.isInteger(id) || id <= 0 || id === Number(currentUser?.id) || id === project.adminId || project.memberIds.includes(id)) return false;
    return withWriteLock(`invite:${project.id}:${id}`, async generation => {
        await api("POST", `/projects/${project.id}/invitations`, { user_id: id, message: message.trim() || null });
        assertSession(generation);
        showToast("✓ Приглашение отправлено");
        if (Number(elements.projectForm.dataset.editingId) === project.id) await renderProjectInvitations(project.id);
        return true;
    });
}

// Изменение роли участника и обновление интерфейса
async function changeMemberRole(projectId, userId, role) {
    const project = getProject(projectId);
    const id = Number(userId);
    if (!canManageProject(project) || !["member", "curator"].includes(role) || id === project.adminId || id === Number(currentUser?.id) || !project.memberIds.includes(id)) return false;
    return withWriteLock(`project:${project.id}`, async generation => {
        await api("PATCH", `/projects/${project.id}/members/${id}/role?role=${encodeURIComponent(role)}`);
        assertSession(generation); invalidateProjectReads(project.id);
        const live = getProjectRaw(project.id);
        if (!live || live.adminId !== project.adminId || !live.memberIds.includes(id)) return false;
        const member = live.members.find(item => Number(item.user_id ?? item.id) === id);
        if (member) member.role = role;
        else live.members.push({ user_id: id, role });

        // Сохраняем новую роль до её подтверждения свежими деталями проекта.
        if (!confirmedMemberRoles.has(project.id)) confirmedMemberRoles.set(project.id, new Map());
        confirmedMemberRoles.get(project.id).set(id, {
            role, generation, adminId: live.adminId, expiresAt: Date.now() + MEMBER_ROLE_SYNC_TTL
        });
        if (Number(currentProjectId) === project.id) currentProjectDetails = live;
        if (Number(elements.projectForm.dataset.editingId) === project.id) renderProjectMembers(project.id);
        if (!elements.membersModal.classList.contains("hidden") && Number(currentProjectId) === project.id) renderMembersModal();
        await refreshProjectAfterWrite(project.id, generation);
        assertSession(generation); showToast("✓ Роль обновлена"); return true;
    });
}

// Передача прав администратора
async function transferProjectAdmin(projectId, userId) {
    const project = getProject(projectId);
    const id = Number(userId);
    if (!isProjectAdmin(project) || id === project.adminId || !project.memberIds.includes(id)) return false;
    return withWriteLock(`project:${project.id}`, async generation => {
        if (!confirm(`Передать администрирование @${getNicknameById(id)}? Вы станете куратором.`)) return false;
        const old = Number(project.adminId);
        await api("PATCH", `/projects/${project.id}/admin`, { new_admin_id: id });
        assertSession(generation); invalidateProjectReads(project.id);

        let updated;
        try {
            updated = await loadProjectDetails(project.id);
            assertSession(generation);
        } catch (error) {
            assertSession(generation);
            showToast("Запрос передачи выполнен, но роли не удалось проверить: " + getErrorMessage(error));
            return false;
        }
        const previousAdmin = updated?.members.find(member => Number(member.user_id ?? member.id) === old);
        const newAdmin = updated?.members.find(member => Number(member.user_id ?? member.id) === id);
        if (!updated || updated.adminId !== id || updated.roleConflicts.length || previousAdmin?.role !== "curator" || newAdmin?.role !== "admin") {
            showToast("Сервер не подтвердил корректную передачу роли. Обновите проект и обратитесь к разработчику backend.");
            return false;
        }
        showToast("✓ Администрирование передано");
        return true;
    });
}
