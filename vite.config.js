import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

// Forward /api/* to the Flask backend so the frontend can call it
// without CORS or hard-coded URLs. The target is configurable via the
// VITE_BACKEND_URL env var so docker-compose can point it at the
// `backend` service instead of localhost.
const backendTarget = process.env.VITE_BACKEND_URL || 'http://localhost:5001';

export default defineConfig({
  plugins: [
    {
      name: 'research-clean-urls',
      configureServer(server) {
        server.middlewares.use((req, _res, next) => {
          if (req.url && /^\/research(\/[a-z0-9-]+)?\/?(\?.*)?$/.test(req.url)) {
            const [pathname, query = ''] = req.url.split('?');
            const clean = pathname.replace(/\/$/, '');
            req.url = `${clean}/index.html${query ? `?${query}` : ''}`;
          }
          next();
        });
      },
    },
  ],
  resolve: {
    // 3d-force-graph + three-spritetext + three-render-objects each pull
    // their own `three` import — without dedupe Vite ends up shipping two
    // copies and `Timer` goes missing on the duplicate ("three$1.Timer
    // is not a constructor").
    dedupe: ['three'],
  },
  optimizeDeps: {
    include: ['three', '3d-force-graph', 'three-spritetext'],
  },
  build: {
    rollupOptions: {
      // Multi-page build: prototypes/*.html are served by the dev server
      // automatically, but `vite build` only emits pages listed here.
      input: {
        main: fileURLToPath(new URL('./index.html', import.meta.url)),
        arenaWorldMap: fileURLToPath(new URL('./prototypes/arena-world-map.html', import.meta.url)),
        civSimNetwork: fileURLToPath(new URL('./prototypes/civ-sim-network.html', import.meta.url)),
        lokaWorld: fileURLToPath(new URL('./prototypes/lokaworld/world.html', import.meta.url)),
        lokaOrg: fileURLToPath(new URL('./prototypes/lokaworld/org.html', import.meta.url)),
        lokaCreate: fileURLToPath(new URL('./prototypes/lokaworld/create.html', import.meta.url)),
        lokaPoster: fileURLToPath(new URL('./prototypes/lokaworld/poster.html', import.meta.url)),
        lokaExchange: fileURLToPath(new URL('./prototypes/lokaworld/exchange.html', import.meta.url)),
        lokaV2World: fileURLToPath(new URL('./prototypes/lokaworld-v2/world.html', import.meta.url)),
        lokaV2Org: fileURLToPath(new URL('./prototypes/lokaworld-v2/org.html', import.meta.url)),
        lokaV2Create: fileURLToPath(new URL('./prototypes/lokaworld-v2/create.html', import.meta.url)),
        lokaV2Poster: fileURLToPath(new URL('./prototypes/lokaworld-v2/poster.html', import.meta.url)),
        lokaV2Exchange: fileURLToPath(new URL('./prototypes/lokaworld-v2/exchange.html', import.meta.url)),
        lokaV4World: fileURLToPath(new URL('./prototypes/lokaworld-v4/world.html', import.meta.url)),
        lokaV4Org: fileURLToPath(new URL('./prototypes/lokaworld-v4/org.html', import.meta.url)),
        lokaV4Create: fileURLToPath(new URL('./prototypes/lokaworld-v4/create.html', import.meta.url)),
        lokaV4Poster: fileURLToPath(new URL('./prototypes/lokaworld-v4/poster.html', import.meta.url)),
        lokaV4Exchange: fileURLToPath(new URL('./prototypes/lokaworld-v4/exchange.html', import.meta.url)),
        lokaV5World: fileURLToPath(new URL('./prototypes/lokaworld-v5/world.html', import.meta.url)),
        lokaV5Org: fileURLToPath(new URL('./prototypes/lokaworld-v5/org.html', import.meta.url)),
        lokaV5Me: fileURLToPath(new URL('./prototypes/lokaworld-v5/me.html', import.meta.url)),
        lokaV5Poster: fileURLToPath(new URL('./prototypes/lokaworld-v5/poster.html', import.meta.url)),
        lokaV5Exchange: fileURLToPath(new URL('./prototypes/lokaworld-v5/exchange.html', import.meta.url)),
        lokaV5LiteMe: fileURLToPath(new URL('./prototypes/lokaworld-v5-lite/me.html', import.meta.url)),
        lokaV5LitePosts: fileURLToPath(new URL('./prototypes/lokaworld-v5-lite/posts.html', import.meta.url)),
        lokaV5LiteCreateOrg: fileURLToPath(new URL('./prototypes/lokaworld-v5-lite/create-org.html', import.meta.url)),
        lokaV5LiteMap: fileURLToPath(new URL('./prototypes/lokaworld-v5-lite/map.html', import.meta.url)),
      },
    },
  },
  server: {
    // Fixed to 5173 to match the Docker port mapping (docker-compose.yml maps
    // host 5173 → container 5173). A teammate had changed this to 3000 +
    // strictPort on feat/benchmark, which made `localhost:5173` return
    // ERR_EMPTY_RESPONSE in Docker (Vite was listening on 3000). Keep it 5173.
    port: 5173,
    proxy: {
      '/api': {
        target: backendTarget,
        changeOrigin: true,
      },
    },
  },
});
