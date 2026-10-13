import { defineConfig } from 'vite';
import { fileURLToPath } from 'node:url';

const page = (name) => fileURLToPath(new URL(`./${name}`, import.meta.url));

// A static multi-page site: every page is its own entry.
export default defineConfig({
  build: {
    rollupOptions: {
      input: {
        index: page('index.html'),
        map: page('map.html'),
        posts: page('posts.html'),
        me: page('me.html'),
        createOrg: page('create-org.html'),
      },
    },
  },
});
