import { defineConfig } from '@playwright/test';

// 이미 떠 있는 화면·서버에 붙이려면 E2E_BASE_URL과 E2E_API_URL을 함께 줘요(그러면 아무것도 띄우지 않아요).
export const API_URL = process.env.E2E_API_URL ?? 'http://127.0.0.1:8010';
const BASE_URL = process.env.E2E_BASE_URL ?? 'http://127.0.0.1:4173';
const CI = Boolean(process.env.CI);

export default defineConfig({
  testDir: './tests',
  timeout: 60_000,
  expect: { timeout: 8_000 },
  fullyParallel: true,
  workers: CI ? 2 : 3,
  // 다시 시도하지 않아요. 가끔 실패하는 테스트를 통과로 숨기지 않으려고요.
  retries: 0,
  forbidOnly: CI,
  reporter: [['list'], ['html', { open: 'never' }], ['json', { outputFile: 'test-results/results.json' }]],
  use: {
    baseURL: BASE_URL,
    // 기본 헤드리스(headless shell)는 알림 권한을 줘도 알림을 띄우지 못해서, 일반 Chromium을 화면 없이 돌려요.
    channel: process.env.E2E_CHANNEL || 'chromium',
    viewport: { width: 1280, height: 900 },
    locale: 'ko-KR',
    timezoneId: 'Asia/Seoul',
    actionTimeout: 8_000,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : [
        {
          command: 'uv run --no-sync uvicorn e2e.server.mock_app:app --host 127.0.0.1 --port 8010',
          cwd: '..',
          url: `${API_URL}/health`,
          timeout: 120_000,
          stdout: 'pipe',
        },
        {
          command: 'npx vite preview --host 127.0.0.1 --port 4173 --strictPort',
          cwd: '../frontend',
          env: { VITE_API_PROXY: API_URL },
          url: BASE_URL,
        },
      ],
});
