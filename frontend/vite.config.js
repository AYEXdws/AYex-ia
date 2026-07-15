import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          animation: ['framer-motion'],
          framework: ['react', 'react-dom'],
          markdown: ['react-markdown']
        }
      }
    }
  },
  server: {
    port: 5173,
    host: true,
    proxy: {
      '/actions': 'http://127.0.0.1:8000',
      '/auth': 'http://127.0.0.1:8000',
      '/chat': 'http://127.0.0.1:8000',
      '/action': 'http://127.0.0.1:8000',
      '/audio': 'http://127.0.0.1:8000',
      '/events': 'http://127.0.0.1:8000',
      '/event': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
      '/insights': 'http://127.0.0.1:8000',
      '/intel': 'http://127.0.0.1:8000',
      '/memory': 'http://127.0.0.1:8000',
      '/operator': 'http://127.0.0.1:8000',
      '/profile': 'http://127.0.0.1:8000',
      '/projects': 'http://127.0.0.1:8000',
      '/public': 'http://127.0.0.1:8000',
      '/self': 'http://127.0.0.1:8000',
      '/sessions': 'http://127.0.0.1:8000',
      '/tts': 'http://127.0.0.1:8000',
      '/usage': 'http://127.0.0.1:8000',
      '/voice': 'http://127.0.0.1:8000'
    }
  }
});
