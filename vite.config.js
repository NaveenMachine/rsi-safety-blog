import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// base './' makes the built site work from any path (GitHub Pages project sites included).
export default defineConfig({
  plugins: [react()],
  base: './',
});
