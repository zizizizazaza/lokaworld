import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

// Forward /api/* to the Flask backend so the frontend can call it
// without CORS or hard-coded URLs. The target is configurable via the
// VITE_BACKEND_URL env var so docker-compose can point it at the
// `backend` service instead of localhost.
const backendTarget = process.env.VITE_BACKEND_URL || 'http://localhost:5001';

export default defineConfig({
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
