import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { VitePWA } from 'vite-plugin-pwa';

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icon.svg'],
      manifest: {
        name: 'Rural Freight Pooling & Smart Logistics Platform',
        short_name: 'RuralFreight',
        description: 'Low-bandwidth rural freight pooling PWA for the Bhopal-Indore corridor',
        start_url: '/',
        scope: '/',
        theme_color: '#173d2f',
        background_color: '#f3f6f4',
        display: 'standalone',
        icons: [
          {
            src: '/icon.svg',
            sizes: 'any',
            type: 'image/svg+xml',
            purpose: 'any maskable',
          },
        ],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,webmanifest}'],
        runtimeCaching: [
          {
            urlPattern: ({ url }) =>
              url.pathname === '/api/trips' || url.pathname === '/api/loads',
            handler: 'NetworkFirst',
            options: {
              cacheName: 'rural-freight-api-cache',
              networkTimeoutSeconds: 5,
            },
          },
        ],
      },
    }),
  ],
  server: {
    host: '127.0.0.1',
    port: 5173,
  },
});
