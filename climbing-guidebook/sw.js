/* Только публичная оболочка веб-версии; данные приложения загружаются напрямую. */
const SHELL_CACHE = 'guidebook-shell-v114';
const HOME = '/index.html';
const CORE_ASSETS = new Map([
    ['/boot.js', 'script'],
    ['/app.js', 'script'],
    ['/styles.css', 'style'],
    ['/map-tiles.js', 'script'],
]);
const EXTRA_ASSETS = new Map([
    ['/telegram-web-app.js', 'script'],
    ['/noise.png', 'image'],
    ['/icons/search-climber.png', 'image'],
    ['/icons/welcome-crag.jpg', 'image'],
]);
const ASSETS = new Map([...CORE_ASSETS, ...EXTRA_ASSETS]);
const CONTENT_TYPE = {
    document: /^text\/html\b/i,
    script: /^(?:application|text)\/(?:x-)?(?:javascript|ecmascript)\b/i,
    style: /^text\/css\b/i,
    image: /^image\/(?:png|jpeg)\b/i,
};
const PUBLIC_FETCH = { credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer' };

async function savePublicResponse(path, response) {
    const type = path === HOME ? 'document' : ASSETS.get(path);
    if (response.status !== 200 || response.redirected || response.url !== new URL(path, self.location.origin).href ||
        !CONTENT_TYPE[type].test(response.headers.get('Content-Type') || '') ||
        /\bprivate\b/i.test(response.headers.get('Cache-Control') || '') ||
        /(?:^|,)\s*(?:cookie|authorization|\*)\s*(?:,|$)/i.test(response.headers.get('Vary') || '')) return false;
    const copy = response.clone();
    const cache = await caches.open(SHELL_CACHE);
    await cache.put(path, copy);
    return true;
}

async function warmPublicFile(path) {
    const response = await fetch(path, { ...PUBLIC_FETCH, redirect: 'error' });
    if (!await savePublicResponse(path, response)) throw new Error(`Not a public shell file: ${path}`);
}

function cachedFile(path) {
    return caches.match(path, { cacheName: SHELL_CACHE }).catch(() => undefined);
}

async function networkFirst(path, network) {
    let response;
    try {
        response = await network;
    } catch (error) {
        const cached = await cachedFile(path);
        if (cached) return cached;
        throw error;
    }
    return response.status >= 500 && response.status < 600 ? (await cachedFile(path)) || response : response;
}

self.addEventListener('install', (event) => {
    // Не активируем новую версию, пока не загружены все компоненты холодного старта.
    event.waitUntil((async () => {
        await Promise.all([HOME, ...CORE_ASSETS.keys()].map(warmPublicFile));
        await Promise.allSettled([...EXTRA_ASSETS.keys()].map(warmPublicFile));
        await self.skipWaiting();
    })());
});

self.addEventListener('activate', (event) => {
    event.waitUntil((async () => {
        const keys = await caches.keys();
        await Promise.all(keys.filter((key) => key !== SHELL_CACHE &&
            (/^guidebook-shell-v\d+$/.test(key) || key === 'guidebook-api-v1')).map((key) => caches.delete(key)));
        await self.clients.claim();
    })());
});

self.addEventListener('fetch', (event) => {
    const { request } = event;
    if (request.method !== 'GET' || request.headers.has('Authorization') || request.headers.has('Range')) return;
    const url = new URL(request.url);
    if (url.origin !== self.location.origin) return;

    if (request.mode === 'navigate' && (url.pathname === '/' || url.pathname === HOME)) {
        // Запуски WebView и auth callbacks, включая варианты на главной, идут напрямую.
        if (url.searchParams.get('app') === 'android' || url.searchParams.get('standalone') === '1' ||
            [...url.searchParams.keys()].some((key) => /^(?:tgwebappdata|code|state|error|token|access_token|id_token|refresh_token|oauth_token|oauth_verifier)$/i.test(key))) return;
        const network = fetch(request);
        event.respondWith(networkFirst(HOME, network));
        // Оригинальный ответ не сохраняем: он может учитывать cookies или query.
        // Отдельно обновляем только анонимный канонический файл.
        event.waitUntil(network.then((response) => response.ok && warmPublicFile(HOME)).catch(() => {}));
        return;
    }

    if (url.search || ASSETS.get(url.pathname) !== request.destination) return;
    const network = fetch(request, PUBLIC_FETCH);
    event.waitUntil(network.then((response) => savePublicResponse(url.pathname, response)).catch(() => {}));
    event.respondWith(networkFirst(url.pathname, network));
});
