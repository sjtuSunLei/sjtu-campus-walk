import { defineConfig } from 'vite';

// Browser traffic stays on the same origin; no LLM credentials reach Vite.
const proxy = { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } };
export default defineConfig({ server: { proxy }, preview: { proxy } });
