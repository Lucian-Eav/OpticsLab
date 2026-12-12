import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()], base: './',
  build: { rollupOptions: { output: {
    manualChunks(id) {
      if (id.includes('/node_modules/three/')) return 'three-vendor';
      if (id.includes('/node_modules/katex/')) return 'katex-vendor';
      if (/\/node_modules\/react(-dom)?\//.test(id)) return 'react-vendor';
    },
  } } },
  resolve: { preserveSymlinks: true, dedupe: ['react', 'react-dom', 'three', 'katex'] },
  server: { port: 1420, strictPort: true, fs: { allow: ['..'] } },
});
