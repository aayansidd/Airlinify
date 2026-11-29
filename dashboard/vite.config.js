import { defineConfig } from 'vite';

const paths = ['/routes', '/market-prices', '/competitors', '/recommend', '/decisions', '/price-history', '/model-info', '/health', '/data-info'];
export default defineConfig({
  server: { proxy: Object.fromEntries(paths.map(path => [path, 'http://127.0.0.1:8010'])) },
});
