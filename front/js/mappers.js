// Файл для преобразования данных между форматами бэкенда и фронтенда

// Преобразование профиля пользователя
function mapProfileFromServer(profile) {
    const nickname = cleanNickname(profile?.username || "Пользователь");
    const mapped = {
        id: Number(profile?.user_id ?? profile?.id),
        username: nickname,
        nickname,
        name: nickname,
        email: String(profile?.email || ""),
        createdAt: profile?.created_date || profile?.createdAt || null
    };
    if (!Number.isInteger(mapped.id) || mapped.id <= 0) throw new Error("Некорректный ID пользователя");
    currentUser = mapped;
    user = { ...DEFAULT_USER, ...mapped };
    userCache.set(mapped.id, nickname);
    return mapped;
}

// Преобразование задачи с сервера
function mapTaskFromServer(task) {
    const rawStatus = String(task?.task_status || task?.status || "pending");
    return {
        id: Number(task?.task_id ?? task?.id),
        projectId: Number(task?.project_id ?? task?.projectId),
        assigneeId: task?.assigned_to == null ? null : Number(task.assigned_to),
        title: String(task?.title || "Без названия"),
        description: String(task?.task_description ?? task?.description ?? ""),
        priority: ["high", "medium", "low"].includes(task?.task_priority) ? task.task_priority : "medium",
        date: task?.deadline ? String(task.deadline).slice(0, 10) : "",
        status: statusFromBackend[rawStatus] || "todo",
        favorite: Boolean(task?.is_favorite),
        createdAt: task?.created_date || null,
        updatedAt: task?.update_date || task?.created_date || null
    };
}

// Преобразование задачи для отправки на сервер
function mapTaskToServer(payload) {
    const result = {
        title: String(payload.title || "").trim(),
        task_description: String(payload.description || "").trim(),
        task_status: statusToBackend[payload.status] || payload.status || "pending",
        task_priority: ["low", "medium", "high"].includes(payload.priority) ? payload.priority : "medium",
        assigned_to: payload.assigneeId === "" || payload.assigneeId == null ? null : Number(payload.assigneeId),
        deadline: payload.date ? String(payload.date).slice(0, 10) : null
    };
    return result;
}

// Преобразование проекта с сервера
function mapProjectFromServer(project) {
    const adminId = Number(project?.admin_id ?? project?.owner_id ?? project?.adminId);
    const rawMembers = Array.isArray(project?.members) ? project.members : [];
    // Владелец определяется по admin_id. Несогласованные роли не дают прав администратора.
    const roleConflicts = rawMembers.filter(member => {
        const id = Number(member?.user_id ?? member?.id);
        const role = member?.role ?? member?.role_project;
        return (role === "admin" && id !== adminId) || (id === adminId && role !== "admin");
    }).map(member => Number(member.user_id ?? member.id));
    const members = rawMembers.map(member => {
        const id = Number(member?.user_id ?? member?.id);
        const role = member?.role ?? member?.role_project;
        return { ...member, role: id === adminId ? "admin" : role === "curator" ? "curator" : "member" };
    });
    const userId = Number(currentUser?.id);
    const ownRole = project?.role ?? rawMembers.find(member => Number(member?.user_id ?? member?.id) === userId)?.role;
    if (ownRole === "admin" && userId !== adminId && !roleConflicts.includes(userId)) roleConflicts.push(userId);
    if (userId === adminId && ownRole && ownRole !== "admin" && !roleConflicts.includes(userId)) roleConflicts.push(userId);
    const memberIds = [
        ...(Array.isArray(project?.member_ids) ? project.member_ids : []),
        ...members.map(member => member?.user_id ?? member?.id)
    ].map(Number)
        .filter(id => Number.isInteger(id) && id > 0 && id !== adminId);

    return {
        id: Number(project?.project_id ?? project?.id),
        adminId,
        ownerId: adminId,
        name: String(project?.project_name ?? project?.name ?? "Без названия"),
        description: String(project?.project_description ?? project?.description ?? ""),
        memberIds: [...new Set(memberIds)],
        role: userId === adminId ? "admin" : ownRole === "curator" ? "curator" : "member",
        roleConflicts,
        createdAt: project?.created_date || null,
        members
    };
}

// Получение ID приглашения
function getInvitationId(invitation) {
    return Number(invitation?.invitation_id ?? invitation?.id);
}

// Преобразование приглашения с сервера
function mapInvitation(invitation) {
    return {
        id: getInvitationId(invitation),
        projectId: Number(invitation?.project_id ?? invitation?.project?.project_id),
        projectName: String(invitation?.project_name ?? invitation?.project?.project_name ?? "Проект"),
        inviterId: invitation?.inviter_id == null ? null : Number(invitation.inviter_id),
        message: String(invitation?.message || ""),
        createdAt: invitation?.created_date || invitation?.createdAt || null,
        raw: invitation
    };
}