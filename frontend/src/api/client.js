// 단일 API 클라이언트 — 동일 오리진 fetch 래퍼.
// 기본 base는 ''(동일 오리진). dev에서는 vite.config 프록시가 :8000으로 전달,
// prod에서는 FastAPI가 SPA와 API를 같은 오리진에서 서빙한다.
// 백엔드를 /api 프리픽스로 통합하면 VITE_API_BASE=/api 로 한 줄만 바꾸면 된다.
const BASE = import.meta.env.VITE_API_BASE ?? ''

async function req(path, opts) {
  const res = await fetch(BASE + path, opts)
  if (!res.ok) {
    const detail = await res.text().catch(() => '')
    throw new Error(`${path} → ${res.status} ${detail}`.trim())
  }
  return res.json()
}

const qs = (params) =>
  Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null)
    .map(([k, v]) => `${k}=${encodeURIComponent(v)}`)
    .join('&')

export const api = {
  health: () => req('/health'),
  industries: () => req('/industries'),
  top10: (metric, n = 10, ascending = false) =>
    req(`/industries/top10?${qs({ metric, n, ascending })}`),
  survival: (industry) => req(`/industries/${encodeURIComponent(industry)}/survival`),
  typology: (by) => req(`/typology?${qs({ by })}`),
  predict: (body) =>
    req('/predict/closure', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  compare: () => req('/models/compare'),
}
