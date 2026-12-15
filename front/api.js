// HTTP-клиент для FastAPI (Access Token и HttpOnly Refresh Cookie)
const API_BASE = String(window.CLARITY_API_BASE || window.TASKER_API_BASE || `${window.location.protocol}//${window.location.hostname}:8000/api/v1`).replace(/\/+$/, "");
const TOKEN_KEY = "clarity_access_token";

function migrateClarityStorage() {
    const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i));
    for (const oldKey of keys) {
        if (!oldKey || !/^tasker_(?:access_token|(?:settings|current_project|current_page|current_view)(?:::\d+)?)$/.test(oldKey)) continue;
        const newKey = oldKey.replace(/^tasker_/, "clarity_");
        if (localStorage.getItem(newKey) === null) localStorage.setItem(newKey, localStorage.getItem(oldKey));
        localStorage.removeItem(oldKey);
    }
}
migrateClarityStorage();
let sessionGeneration = 0;
const pendingRequests = new Set();
// Отмена запросов при смене аккаунта
function invalidateRequests() {
    sessionGeneration++;
    for (const controller of pendingRequests) controller.abort();
    pendingRequests.clear();
}
// Получение Access Token из локального хранилища
function getToken() { return localStorage.getItem(TOKEN_KEY); }
// Сохранение токена при входе в новый аккаунт
function setToken(token) { invalidateRequests(); localStorage.setItem(TOKEN_KEY, token); }
// Очистка токена и отмена запросов
function clearToken() { invalidateRequests(); localStorage.removeItem(TOKEN_KEY); }
// Проверка актуальности сессии
function assertSession(generation) {
    if (generation !== sessionGeneration) throw new DOMException("Сессия изменена", "AbortError");
}

// Выполнение HTTP-запроса без автоматического повтора
async function requestApi(method, path, body = undefined) {
    const generation = sessionGeneration;
    const controller = new AbortController();
    const token = getToken();
    const publicAuth = path.startsWith("/auth/");
    const options = { method, headers: { Accept: "application/json" }, signal: controller.signal, credentials: "include" };
    if (token && !publicAuth) options.headers.Authorization = `Bearer ${token}`;
    if (body !== undefined) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
    }
    pendingRequests.add(controller);
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
        const response = await fetch(`${API_BASE}${path}`, options);
        assertSession(generation);
        const content = await response.text();
        assertSession(generation);
        let data = null;
        if (content) {
            try { data = JSON.parse(content); }
            catch { if (response.ok) throw new Error("Сервер вернул некорректный JSON"); }
        }
        if (!response.ok) {
            const detail = Array.isArray(data?.detail)
                ? data.detail.map(item => item?.msg || String(item)).join("; ")
                : data?.detail;
            const error = new Error(typeof detail === "string" && detail ? detail : `Ошибка HTTP ${response.status}`);
            error.status = response.status;
            throw error;
        }
        return data;
    } catch (error) {
        if (generation !== sessionGeneration) {
            if (error.status === 401) throw error;
            throw new DOMException("Сессия изменена", "AbortError");
        }
        if (error.name === "AbortError") throw new Error("Превышено время ожидания сервера. Если операция изменяла данные, проверьте результат перед повтором.");
        if (error instanceof TypeError) throw new Error("Не удалось связаться с сервером");
        throw error;
    } finally {
        clearTimeout(timer);
        pendingRequests.delete(controller);
    }
}

// Один запрос обновления токена для всех параллельных операций
let refreshPending = null;
let loggingOut = false;
function refreshAccessToken() {
    if (loggingOut) return Promise.reject(new DOMException("Сессия изменена", "AbortError"));
    const generation = sessionGeneration;
    if (refreshPending?.generation === generation) return refreshPending.promise;
    const entry = { generation, promise: null };
    entry.promise = (async () => {
        try {
            const result = await requestApi("POST", "/auth/refresh");
            assertSession(generation);
            if (!result?.access_token) throw new Error("Сервер не вернул токен");
            // Обновление токена не меняет сессию и не отменяет другие запросы.
            localStorage.setItem(TOKEN_KEY, result.access_token);
            return result.access_token;
        } finally {
            if (refreshPending === entry) refreshPending = null;
        }
    })();
    refreshPending = entry;
    return entry.promise;
}

// Повтор защищённого запроса после обновления Access Token (не более одного раза)
async function api(method, path, body = undefined) {
    if (loggingOut) throw new DOMException("Сессия изменена", "AbortError");
    const generation = sessionGeneration;
    const token = getToken();
    try {
        return await requestApi(method, path, body);
    } catch (error) {
        if (error.status !== 401 || path.startsWith("/auth/")) throw error;
        assertSession(generation);
        try {
            if (!getToken() || getToken() === token) await refreshAccessToken();
        } catch (failure) {
            if (!loggingOut && generation === sessionGeneration && failure.status === 401) {
                window.dispatchEvent(new Event("clarity:unauthorized"));
            }
            throw failure;
        }
        assertSession(generation);
        if (loggingOut) throw new DOMException("Сессия изменена", "AbortError");
        try {
            return await requestApi(method, path, body);
        } catch (failure) {
            if (!loggingOut && generation === sessionGeneration && failure.status === 401) {
                window.dispatchEvent(new Event("clarity:unauthorized"));
            }
            throw failure;
        }
    }
}

// FastAPI допускает максимум 100 записей на страницу.
async function apiAll(path) {
    const generation = sessionGeneration;
    const items = [];
    const url = new URL(path, "http://clarity.local");
    url.searchParams.set("size", "100");
    for (let page = 1; ; page++) {
        url.searchParams.set("page", String(page));
        const result = await api("GET", url.pathname + url.search);
        assertSession(generation);
        if (!Array.isArray(result?.items) || !Number.isInteger(result.pages) || result.pages < 0) {
            throw new Error("Некорректный ответ пагинации");
        }
        items.push(...result.items);
        if (page >= result.pages) return items;
        if (!result.items.length) throw new Error("Сервер вернул пустую промежуточную страницу");
    }
}

// Единая блокировка одинаковых операций, независимо от количества кнопок.
const pendingWrites = new Set();
// Блокировка повторной отправки операций
async function withWriteLock(resource, operation) {
    const generation = sessionGeneration;
    if (loggingOut) return false;
    const key = `${generation}:${resource}`;
    if (pendingWrites.has(key)) return false;
    pendingWrites.add(key);
    try { return await operation(generation); }
    finally { pendingWrites.delete(key); }
}
