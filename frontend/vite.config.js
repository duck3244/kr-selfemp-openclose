import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 동일 오리진 전략(단일 사용자 MVP):
//  - dev : Vite(:5173)가 아래 API 프리픽스를 FastAPI(:8000)로 프록시 → CORS 불필요.
//  - prod: `vite build` 산출물을 backend/src/api/static_vue/ 로 떨궈 FastAPI가 같은 오리진 서빙.
// 현재 백엔드 라우트가 루트(/health, /industries ...)에 있어 프리픽스를 그대로 프록시한다.
// 백엔드를 /api 프리픽스로 통합하면(권장, 검토문서 참고) 아래를 ['/api']로 단순화.
const API_PREFIXES = ['/health', '/industries', '/typology', '/predict', '/models']
const BACKEND = process.env.VITE_BACKEND_ORIGIN || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    proxy: Object.fromEntries(
      API_PREFIXES.map((p) => [p, { target: BACKEND, changeOrigin: true }]),
    ),
  },
  build: {
    // FastAPI가 같은 오리진에서 SPA를 서빙하도록 백엔드 정적 디렉토리로 빌드.
    outDir: '../backend/src/api/static_vue',
    emptyOutDir: true,
  },
})
