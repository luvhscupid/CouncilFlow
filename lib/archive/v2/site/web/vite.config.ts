import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// Relative base so the built site works from any folder or GitHub Pages path.
// fs.allow: the evidence panel imports recorded run files from ../../reports at build time.
export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  server: { fs: { allow: ['../..'] } },
})
