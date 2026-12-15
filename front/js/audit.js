// История проекта: только чтение серверного журнала аудита.
const auditList = document.getElementById("auditList");
const auditMoreButton = document.getElementById("auditMoreButton");
let auditView = null;

// Доступность истории определяется ролью в текущем проекте.
function canViewAudit(project) {
    return currentPage === "overview" && Boolean(project) && canManageProject(project);
}

// Проверка видимости кнопки и закрытие истории при потере доступа.
function updateAuditButton() {
    const project = getCurrentProject();
    const allowed = canViewAudit(project);
    elements.auditButton.classList.toggle("hidden", !allowed);
    if (auditView && (!allowed || auditView.projectId !== Number(project.id) ||
        auditView.generation !== sessionGeneration)) closeAuditModal();
}

// Проверка актуальности окна после асинхронного запроса.
function isAuditView(view) {
    const project = getCurrentProject();
    return auditView === view && view.generation === sessionGeneration &&
        canViewAudit(project) && Number(project.id) === view.projectId;
}

// Перевод известной комбинации действия и сущности без догадок о недостающих полях.
function auditActionText(log) {
    const key = `${log.essence}:${log.action}`;
    const labels = {
        "project:create": "Создание проекта",
        "project:changes": "Изменение проекта",
        "task:create": "Создание задачи",
        "task:changes": "Изменение задачи",
        "task:delete": "Удаление задачи",
        "user:changes": "Изменение роли участника",
        "user:add": "Добавление участника",
        "user:delete": "Удаление участника или приглашения",
        "user:exit": "Выход из проекта",
        "user:sent": "Отправка приглашения",
        "user:expire": "Истечение срока приглашения",
        "comment:create": "Создание комментария",
        "comment:changes": "Изменение комментария",
        "comment:delete": "Удаление комментария"
    };
    if (key === "task:changes" && log.old_value == null && log.new_value == null)
        return "Действие с задачей (создание или изменение)";
    if (key === "task:changes" && Object.hasOwn(statusFromBackend, log.old_value) && Object.hasOwn(statusFromBackend, log.new_value))
        return "Изменение статуса задачи";
    if (key === "user:changes" && log.new_value === "admin") return "Передача прав администратора";
    if (key === "user:exit" && log.assignee_name) return "Выход из проекта с передачей прав";
    return Object.hasOwn(labels, key) ? labels[key] : `${log.action || "Действие"} · ${log.essence || "Сущность"}`;
}

// Преобразование UTC-времени сервера в локальное время браузера.
function formatAuditDate(value) {
    if (!value) return "Дата неизвестна";
    const raw = String(value);
    const date = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw) ? raw : raw + "Z");
    return Number.isNaN(date.getTime()) ? raw : date.toLocaleString("ru-RU");
}

// Перевод ролей и статусов;
function formatAuditValue(log, value) {
    if (value == null || value === "") return "—";
    if (log.essence === "user" && log.action === "changes" && Object.hasOwn(ROLE, value)) return ROLE[value];
    if (log.essence === "task" && Object.hasOwn(statusFromBackend, value)) return STATUS[statusFromBackend[value]];
    return String(value);
}

const AUDIT_TASK_FIELDS = {
    title: "Название",
    task_description: "Описание",
    task_status: "Статус",
    task_priority: "Приоритет",
    assigned_to: "Исполнитель",
    deadline: "Дедлайн"
};

// Разбор JSON
function readAuditTaskFields(value) {
    if (value == null) return null;
    try {
        const data = typeof value === "string" ? JSON.parse(value) : value;
        return data && typeof data === "object" && !Array.isArray(data) ? data : null;
    } catch { return null; }
}

// Отображение значения
function formatAuditTaskField(log, field, value, isNew) {
    if (field === "assigned_to") {
        if (value == null || value === "") return "Не назначен";
        if (isNew && log.assignee_name) return `@${log.assignee_name}`;
        const name = getNicknameById(value);
        return name.startsWith("Пользователь #") ? name : `@${name}`;
    }
    if (field === "deadline") return value ? formatDate(value) : "Без срока";
    if (value == null || value === "") return "—";
    if (field === "task_status" && Object.hasOwn(statusFromBackend, value)) return STATUS[statusFromBackend[value]];
    if (field === "task_priority" && Object.hasOwn(PRIORITY, value)) return PRIORITY[value];
    return String(value);
}

// Добавление читаемой строки истории без HTML-разметки из пользовательских данных.
function appendAuditValue(row, text) {
    const line = document.createElement("p");
    line.className = "audit-value";
    line.textContent = text;
    row.appendChild(line);
}

// Работа со старыми записями
function isAuditObjectReference(value) {
    if (typeof value !== "string") return false;
    let decoded = value;
    try { decoded = JSON.parse(value); } catch { /* Обычная строка. */ }
    return typeof decoded === "string" && /^<[\w.]+ object at 0x[0-9a-f]+>$/i.test(decoded.trim());
}

function renderAuditTaskChanges(row, log) {
    if (log.essence !== "task" || log.action !== "changes") return false;
    const oldFields = readAuditTaskFields(log.old_value);
    const newFields = readAuditTaskFields(log.new_value);
    if (!newFields) {
        if (oldFields) {
            for (const [field, label] of Object.entries(AUDIT_TASK_FIELDS)) {
                if (Object.hasOwn(oldFields, field)) appendAuditValue(row, `${label} (было): ${formatAuditTaskField(log, field, oldFields[field], false)}`);
            }
            appendAuditValue(row, "Новые значения недоступны или имеют неизвестный формат.");
            return true;
        }
        if (!isAuditObjectReference(log.old_value) && !isAuditObjectReference(log.new_value)) return false;
        appendAuditValue(row, "Предыдущие значения не сохранены.");
        if (isAuditObjectReference(log.new_value)) appendAuditValue(row, "Новые значения не сохранены.");
        else if (log.new_value != null) appendAuditValue(row, `Стало: ${formatAuditValue(log, log.new_value)}`);
        return true;
    }
    let count = 0;
    if (!oldFields) appendAuditValue(row, "Предыдущие значения не сохранены.");
    for (const [field, label] of Object.entries(AUDIT_TASK_FIELDS)) {
        if (!Object.hasOwn(newFields, field)) continue;
        const hasOld = oldFields && Object.hasOwn(oldFields, field);
        if (hasOld && oldFields[field] === newFields[field]) continue;
        const next = formatAuditTaskField(log, field, newFields[field], true);
        const previous = hasOld ? formatAuditTaskField(log, field, oldFields[field], false) : null;
        if (hasOld) appendAuditValue(row, `${label}: ${previous} → ${next}`);
        else appendAuditValue(row, `${label} (стало): ${next}`);
        count++;
    }
    if (!count) appendAuditValue(row, oldFields ? "Нет изменений в отображаемых полях." : "Нет доступных значений полей.");
    return true;
}

// Отрисовка записи безопасными текстовыми узлами, без вставки HTML из API.
function renderAuditEntry(log) {
    const row = document.createElement("article");
    row.className = "task-comment audit-entry";
    const author = document.createElement("strong");
    author.textContent = log.performer_name ? `@${log.performer_name}` : "Неизвестный пользователь";
    const date = document.createElement("small");
    date.textContent = ` · ${formatAuditDate(log.create_date)}`;
    const action = document.createElement("p");
    action.textContent = auditActionText(log) + (log.assignee_name ? ` · @${log.assignee_name}` : "");
    row.append(author, date, action);
    if (!renderAuditTaskChanges(row, log) && (log.old_value != null || log.new_value != null)) {
        for (const [label, value] of [["Было", log.old_value], ["Стало", log.new_value]]) {
            appendAuditValue(row, `${label}: ${formatAuditValue(log, value)}`);
        }
    }
    return row;
}

// Загрузка истории постранично через существующий HTTP-клиент.
async function loadAuditPage(view) {
    if (!isAuditView(view) || view.loading) return;
    view.loading = true;
    auditMoreButton.disabled = true;
    const status = document.createElement("p");
    status.className = "comments-empty";
    status.textContent = "Загрузка истории…";
    auditList.appendChild(status);
    try {
        const result = await api("GET", `/projects/${view.projectId}/audit?page=${view.page}&size=50`);
        if (!isAuditView(view)) return;
        if (!Array.isArray(result?.items) || !Number.isInteger(result.pages) || result.pages < 0 ||
            (view.page < result.pages && !result.items.length) || result.items.some(log => !log || typeof log !== "object"))
            throw new Error("Некорректный ответ журнала аудита");
        status.remove();
        for (const log of result.items) {
            if (log.id != null && view.seen.has(log.id)) continue;
            auditList.appendChild(renderAuditEntry(log));
            if (log.id != null) view.seen.add(log.id);
        }
        if (!auditList.children.length) {
            status.textContent = "История проекта пока пуста.";
            auditList.appendChild(status);
        }
        auditMoreButton.textContent = "Загрузить ещё";
        auditMoreButton.classList.toggle("hidden", view.page >= result.pages);
        view.page++;
    } catch (error) {
        if (!isAuditView(view)) return;
        status.textContent = error.status === 404 ? "История проекта недоступна на сервере (HTTP 404)." :
            `Не удалось загрузить историю: ${getErrorMessage(error)}`;
        auditMoreButton.textContent = "Повторить загрузку";
        auditMoreButton.classList.remove("hidden");
        // Повторная попытка удаляет сообщение об ошибке, не удаляя загруженные записи.
        view.errorStatus = status;
    } finally {
        view.loading = false;
        if (isAuditView(view)) auditMoreButton.disabled = false;
    }
}

// Открытие журнала выбранного проекта.
function openAuditModal() {
    const project = getCurrentProject();
    if (!canViewAudit(project) || auditView) return;
    closeAllFloatingMenus();
    auditView = { projectId: Number(project.id), generation: sessionGeneration, page: 1, loading: false, seen: new Set() };
    document.getElementById("auditProjectName").textContent = project.name;
    auditList.replaceChildren();
    auditMoreButton.classList.add("hidden");
    showDialog(elements.auditModal, document.getElementById("closeAuditModal"));
    loadAuditPage(auditView);
}

// Закрытие окна и сброс данных, в том числе при выходе из аккаунта.
function closeAuditModal() {
    auditView = null;
    auditList.replaceChildren();
    document.getElementById("auditProjectName").textContent = "";
    auditMoreButton.classList.add("hidden");
    hideDialog(elements.auditModal);
}

elements.auditButton.addEventListener("click", openAuditModal);
document.getElementById("closeAuditModal").addEventListener("click", closeAuditModal);
document.getElementById("auditCloseButton").addEventListener("click", closeAuditModal);
elements.auditModal.addEventListener("click", event => {
    if (event.target === elements.auditModal) closeAuditModal();
});
auditMoreButton.addEventListener("click", () => {
    if (!auditView || auditView.loading) return;
    auditView.errorStatus?.remove();
    auditView.errorStatus = null;
    loadAuditPage(auditView);
});
