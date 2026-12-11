// Retires the old Daily Log worker that ran at the site root.
// Phones that installed the Daily Log here fetch this file on their next visit:
// it clears the old offline copy, removes itself and reloads the page,
// so the new home page and the apps in daily-tracker/ and financial-tracker/ load.
// Entries are in localStorage, which is not touched.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => {
  e.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(k => k.startsWith('daily-log-')).map(k => caches.delete(k)));
    await self.registration.unregister();
    const clients = await self.clients.matchAll({ type: 'window' });
    clients.forEach(c => c.navigate(c.url));
  })());
});
