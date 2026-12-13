import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({
  base: '/preview/cerato_lux/',
  plugins: [react()],
  server: {
    host: '127.0.0.1', port: 5173, strictPort: true,
    allowedHosts: ['dev.ceratosystems.com'],
    hmr: { host: 'dev.ceratosystems.com', protocol: 'wss', clientPort: 443, path: '/preview/cerato_lux/' }
  }
});
