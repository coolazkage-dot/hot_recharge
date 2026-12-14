import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import legacy from '@vitejs/plugin-legacy';

export default defineConfig(({ mode }) => ({
  // '/app/' for Python backend web serving; './' for standalone Android Capacitor APK
  base: mode === 'mobile' ? './' : '/app/',
  plugins: [
    react(),
    legacy({
      targets: ['Android >= 7', 'Chrome >= 51'],
      modernPolyfills: true,
    }),
  ],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: mode === 'mobile' ? 'dist-mobile' : '../static/dist',
    emptyOutDir: true,
    target: 'es2015',
    cssTarget: 'chrome51',
    sourcemap: false,
  },
}));