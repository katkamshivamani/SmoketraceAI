import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, 'src'),
    },
  },
  build: {
    rollupOptions: {
      output: {
        assetFileNames: (assetInfo) => {
          let info = path.parse(assetInfo.name ?? 'unknown');
          let extType = info.ext ? '.' + info.ext.slice(1) : info.name.slice(-3);
          return 'assets/[name]-[hash]' + extType;
        },
      },
    },
  },
})