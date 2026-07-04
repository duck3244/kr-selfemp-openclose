/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js}'],
  theme: {
    extend: {
      colors: {
        // 기존 정적 대시보드와 동일 계열 다크 팔레트.
        ink: '#0d1117',
        panel: '#161b22',
        line: '#30363d',
        muted: '#8b97a7',
        accent: '#4da3ff',
        good: '#3fb950',
        warn: '#d29922',
        bad: '#f85149',
      },
    },
  },
  plugins: [],
}
