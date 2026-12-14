const CACHE_NAME = 'fm-uqqc-pwa-v66';
const ASSET_ROOT = '/assets/factory_management/uqqc/';
const FRAPPE_ASSET_ROOT = '/assets/frappe/dist/';
const KNOWLEDGE_ASSETS = ['/assets/factory_management/js/qc-knowledge.js?v=1', '/assets/factory_management/css/qc-knowledge.css?v=1'];
const SHELL = ['/uqqc', ...KNOWLEDGE_ASSETS, ...['client.js?v=59', 'i18n.js?v=44', 'brand.css?v=49', 'manifest.json', 'logo.png', 'icon.svg'].map(name => ASSET_ROOT + name)];

self.addEventListener('install', event => {
    event.waitUntil((async () => {
        const cache = await caches.open(CACHE_NAME);
        await cache.addAll(SHELL);
        const page = await cache.match('/uqqc');
        const html = await page.text();
        const assets = [...html.matchAll(/(?:href|src)=["'](\/assets\/frappe\/dist\/[^"']+)["']/g)]
            .map(match => match[1]);
        await cache.addAll([...new Set(assets)]);
        await self.skipWaiting();
    })());
});
self.addEventListener('activate', event => {
    event.waitUntil(caches.keys().then(keys => Promise.all(
        keys.filter(key => key.startsWith('fm-uqqc-') && key !== CACHE_NAME).map(key => caches.delete(key))
    )).then(() => self.clients.claim()));
});
self.addEventListener('message', event => {
    if (event.data?.type === 'SKIP_WAITING') self.skipWaiting();
});
self.addEventListener('fetch', event => {
    const request = event.request;
    const url = new URL(request.url);
    if (request.method !== 'GET' || url.origin !== self.location.origin) return;
    const isPage = url.pathname.replace(/\/$/, '') === '/uqqc';
    // Only pages under this worker's /uqqc scope use this native asset cache.
    if (!isPage && !KNOWLEDGE_ASSETS.includes(url.pathname + url.search) && !url.pathname.startsWith(ASSET_ROOT) && !url.pathname.startsWith(FRAPPE_ASSET_ROOT)) return;
    event.respondWith((async () => {
        const cache = await caches.open(CACHE_NAME);
        if (!isPage) {
            const asset = await cache.match(request);
            if (asset) return asset;
        }
        try {
            const response = await fetch(request);
            if (response.ok) await cache.put(isPage ? '/uqqc' : request, response.clone()).catch(() => {});
            return response;
        } catch {
            return await cache.match(isPage ? '/uqqc' : request) || Response.error();
        }
    })());
});
