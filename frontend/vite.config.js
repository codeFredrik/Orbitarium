import { defineConfig, loadEnv } from 'vite';

const backend = 'http://127.0.0.1:7860';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_');
  return {
    // Set VITE_BASE to deploy under a sub-path (e.g. "/Orbitarium/").
    base: env.VITE_BASE || process.env.VITE_BASE || '/',
    build: {
      outDir: 'dist',
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (id.includes('/node_modules/three/') || id.includes('\\node_modules\\three\\')) {
              return 'three';
            }
          },
        },
      },
    },
    server: {
      proxy: {
        '/api': backend,
        '/healthz': backend,
      },
    },
  };
});
