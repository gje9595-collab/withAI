import { test, expect } from '@playwright/test';
import { heading, todoRow, rowCheckbox, rowDeleteButton } from './support/locators.js';

/*
 * 회귀 테스트 REG-005, REG-007 (E2E 보강). todo.spec.js에 없는 부분만 다룬다.
 *
 * 수준: [E2E]: 실제 브라우저 + 실제 Backend + 테스트 DB(SUPABASE_URL).
 *       파일 이름이 playwright.config.js의 e2e 프로젝트(testMatch: /todo\.spec\.js/)에 맞도록 지었다.
 *
 * 재사용 (todo.spec.js, 중복 작성하지 않음)
 *   REG-001 '정상적인 ToDo 등록' / REG-004 '완료 처리' describe / REG-003 '제목 수정' / REG-005 'ToDo 삭제'
 *
 * 테스트 데이터: RUN_TAG 접두어가 붙은 행만 만들고, afterEach에서 그 행만 지운다.
 */

const API = 'http://localhost:8000/api/todos';
const RUN_TAG = `[REG-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}]`;

const isApiCall = (method, id) => (res) =>
  res.request().method() === method && res.url() === (id ? `${API}/${id}` : API);

async function createTodo(request, label) {
  const res = await request.post(API, { data: { title: `${RUN_TAG} ${label}` } });
  expect(res.status(), await res.text()).toBe(201);
  return res.json();
}

async function myTodosInDb(request) {
  const res = await request.get(API);
  expect(res.ok()).toBeTruthy();
  return (await res.json()).filter((t) => t.title.startsWith(RUN_TAG));
}

async function openApp(page) {
  const loaded = page.waitForResponse(isApiCall('GET'));
  await page.goto('/');
  expect((await loaded).ok()).toBeTruthy();
  await expect(heading(page)).toBeVisible();
}

async function reloadApp(page) {
  // 목록 응답 전의 빈 화면으로 판정하지 않도록 GET 응답을 기다린다.
  const loaded = page.waitForResponse(isApiCall('GET'));
  await page.reload();
  expect((await loaded).ok()).toBeTruthy();
}

// 화면의 이 테스트 행들이 DB 상태(순서, 제목, 완료 여부)와 같은지 확인한다.
async function expectUiMatchesDb(page, request) {
  const db = await myTodosInDb(request);
  const uiRows = page.getByRole('main').getByText(RUN_TAG);
  await expect(uiRows).toHaveCount(db.length);
  const texts = await uiRows.allTextContents(); // 행 텍스트 = 제목 + "삭제" 버튼 글자
  expect(texts.map((t) => t.replace(/삭제$/, ''))).toEqual(db.map((t) => t.title));
  for (const t of db) {
    if (t.completed) await expect(rowCheckbox(page, t.title)).toBeChecked();
    else await expect(rowCheckbox(page, t.title)).not.toBeChecked();
  }
  return db;
}

test.beforeAll(async ({ request }) => {
  const res = await request.get(API).catch((e) => e);
  if (!(res && typeof res.ok === 'function' && res.ok())) {
    throw new Error(`Backend(${API})에 접근할 수 없거나 DB 조회가 실패합니다. 테스트 DB 설정을 확인하세요.`);
  }
});

test.afterEach(async ({ request }) => {
  for (const t of await myTodosInDb(request)) {
    const del = await request.delete(`${API}/${t.id}`);
    expect([200, 404]).toContain(del.status());
  }
});

// [E2E][REG-005] 화면에서 하나를 삭제하면 그 항목만 사라지고 나머지는 화면·DB에 남는다
test('[REG-005] 삭제하면 해당 항목만 지워진다', async ({ page, request }) => {
  const [a, b, c] = [await createTodo(request, 'A'), await createTodo(request, 'B'), await createTodo(request, 'C')];
  await openApp(page);

  await Promise.all([page.waitForResponse(isApiCall('DELETE', b.id)), rowDeleteButton(page, b.title).click()]);
  await expect(todoRow(page, b.title)).toHaveCount(0);

  expect((await myTodosInDb(request)).map((t) => t.id)).toEqual([a.id, c.id]);
  await expectUiMatchesDb(page, request);
});

// [E2E][REG-007] 화면 조작(토글·삭제)과 API 수정(제목) 뒤 새로고침하면 화면이 DB와 일치한다
test('[REG-007] 새로고침 후 화면이 DB 상태와 일치한다', async ({ page, request }) => {
  const [a, b, c] = [await createTodo(request, '토글'), await createTodo(request, '제목'), await createTodo(request, '삭제대상')];
  await openApp(page);
  await expectUiMatchesDb(page, request);

  // 화면에서 완료 처리
  await Promise.all([page.waitForResponse(isApiCall('PATCH', a.id)), rowCheckbox(page, a.title).click()]);
  await expect(rowCheckbox(page, a.title)).toBeChecked();
  // 화면에 제목 수정 수단이 없으므로 API로 수정한다 (REG-003 제한)
  const renamed = await request.patch(`${API}/${b.id}`, { data: { title: `${RUN_TAG} 제목 수정됨` } });
  expect(renamed.status()).toBe(200);
  // 화면에서 삭제
  await Promise.all([page.waitForResponse(isApiCall('DELETE', c.id)), rowDeleteButton(page, c.title).click()]);

  await reloadApp(page);
  const db = await expectUiMatchesDb(page, request);
  expect(db.map((t) => [t.title, t.completed])).toEqual([
    [a.title, true],
    [`${RUN_TAG} 제목 수정됨`, false],
  ]);
});
