/* Service worker do finbolso (escrito à mão).
 * Template: o plugin do Vite (vite.config.ts) preenche a versão e a lista de pré-cache no build e emite dist/sw.js.
 * - Casca do app (HTML, CSS, JS, ícones): pré-cache, versão nova a cada build.
 * - GET /api/*: network-first; sem rede (ou servidor 5xx) usa o último cache, marcado com X-Finbolso-Cache.
 * - Cache da API guarda só os 3 meses abertos mais recentemente.
 * - NUNCA guarda POST/PUT/DELETE nem /api/backup*.
 * - Nova versão espera o aviso "atualizar" (SKIP_WAITING), não troca sozinha.
 */
const VERSAO = "__VERSAO__";
const PRECACHE = __PRECACHE__;
const CACHE_APP = `finbolso-app-${VERSAO}`;
const CACHE_API = "finbolso-api";
const MAX_MESES = 3;

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_APP).then((c) => c.addAll(PRECACHE.map((u) => new Request(u, { cache: "reload" })))),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const k of await caches.keys()) {
        if (k.startsWith("finbolso-app-") && k !== CACHE_APP) await caches.delete(k);
      }
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.tipo === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return; // POST/PUT/DELETE passam direto, nunca em cache
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/backup")) return; // backup nunca em cache
  if (url.pathname.startsWith("/api/")) return event.respondWith(apiNetworkFirst(req));
  if (req.mode === "navigate") return event.respondWith(navegacao(req));
  event.respondWith(estatico(req));
});

const indisponivel = (resp) => resp.status >= 500; // ex.: 502 do tailscale serve com o backend parado

async function apiNetworkFirst(req) {
  const cache = await caches.open(CACHE_API);
  try {
    const resp = await fetch(req);
    if (indisponivel(resp)) throw new Error("servidor indisponível");
    if (resp.ok) {
      await cache.put(req, resp.clone());
      await limparMesesAntigos(cache);
    }
    return resp;
  } catch {
    const guardada = await cache.match(req);
    return guardada ? marcarCache(guardada) : Response.error();
  }
}

function marcarCache(resp) {
  const headers = new Headers(resp.headers);
  headers.set("X-Finbolso-Cache", "1");
  return new Response(resp.body, { status: resp.status, statusText: resp.statusText, headers });
}

const mesDe = (path) => (/^\/api\/meses\/(\d{4}-\d{2})/.exec(path) || [])[1];

/** Mantém no cache da API só os MAX_MESES meses gravados mais recentemente. */
async function limparMesesAntigos(cache) {
  const chaves = await cache.keys(); // ordem de gravação (put reinsere no fim)
  const ordem = [];
  for (const k of chaves) {
    const m = mesDe(new URL(k.url).pathname);
    if (!m) continue;
    const i = ordem.indexOf(m);
    if (i >= 0) ordem.splice(i, 1);
    ordem.push(m);
  }
  const manter = new Set(ordem.slice(-MAX_MESES));
  await Promise.all(
    chaves
      .filter((k) => {
        const m = mesDe(new URL(k.url).pathname);
        return m && !manter.has(m);
      })
      .map((k) => cache.delete(k)),
  );
}

async function navegacao(req) {
  try {
    const resp = await fetch(req);
    if (!indisponivel(resp)) return resp;
  } catch {
    /* sem rede: cai para a casca em cache */
  }
  const cache = await caches.open(CACHE_APP);
  return (await cache.match("/")) || Response.error();
}

async function estatico(req) {
  const cache = await caches.open(CACHE_APP);
  const guardado = await cache.match(req);
  if (guardado) return guardado;
  try {
    const resp = await fetch(req);
    if (resp.ok) cache.put(req, resp.clone());
    return resp;
  } catch {
    return Response.error();
  }
}
