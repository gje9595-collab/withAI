import { defineConfig, devices } from '@playwright/test';

// src.jsx가 API 주소(http://localhost:8000)를 하드코딩하므로 포트를 바꾸지 않는다.
export default defineConfig({
  testDir: './e2e',
  // 모든 테스트가 같은 DB 테이블을 쓰므로 순서대로 실행한다.
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: 'http://localhost:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    // API 대역(page.route) 사용. Backend·DB 없이 실행된다.
    { name: 'integration', testMatch: /bug-repro\.spec\.js/, use: { ...devices['Desktop Chrome'] } },
    // 실제 Backend + Supabase 필요.
    { name: 'e2e', testMatch: /todo\.spec\.js/, use: { ...devices['Desktop Chrome'] } },
  ],
  webServer: [
    {
      // /docs는 DB 없이도 200을 돌려주므로 서버 기동 확인용으로 쓴다.
      command: 'python -m uvicorn main:app --port 8000',
      cwd: '../backend',
      url: 'http://localhost:8000/docs',
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      // CORS 허용 origin이 http://localhost:5173 하나뿐이라 포트를 고정한다.
      command: 'npm run dev -- --port 5173 --strictPort',
      url: 'http://localhost:5173',
      reuseExistingServer: true,
      timeout: 60_000,
    },
  ],
});
