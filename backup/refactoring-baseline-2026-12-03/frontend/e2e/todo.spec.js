import { test, expect } from '@playwright/test';
import {
  todoInput,
  addButton,
  todoRow,
  rowCheckbox,
  rowDeleteButton,
} from './support/locators.js';

/*
 * Legacy ToDo E2E 테스트
 *
 * 수준: [E2E]: 실제 브라우저 + 실제 Backend + 실제 Supabase.
 * Locator: ./support/locators.js (src.jsx의 실제 마크업 기준, CSS 선택자 없음)
 *
 * 테스트 데이터: 실행마다 고유한 RUN_TAG를 제목 앞에 붙인다.
 * 정리: 각 테스트가 끝나면 RUN_TAG로 시작하는 행을 API로 모두 삭제한다.
 *       (테스트가 중간에 실패해도 정리된다)
 */

const API = 'http://localhost:8000/api/todos';
const RUN_TAG = `[E2E-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}]`;

// ---------- 테스트 데이터 ----------

function uniqueTitle(label) {
  return `${RUN_TAG} ${label} ${Math.random().toString(36).slice(2, 8)}`;
}

async function createTodoViaApi(request, title) {
  const res = await request.post(API, { data: { title } });
  expect(res.status(), `테스트 데이터 생성 실패: ${await res.text()}`).toBe(201);
  return res.json();
}

async function getTodoViaApi(request, id) {
  const res = await request.get(API);
  expect(res.ok()).toBeTruthy();
  return (await res.json()).find((t) => t.id === id);
}

async function cleanupTestData(request) {
  const res = await request.get(API);
  if (!res.ok()) return;
  const mine = (await res.json()).filter((t) => t.title.startsWith(RUN_TAG));
  for (const t of mine) {
    const del = await request.delete(`${API}/${t.id}`);
    // 테스트 안에서 이미 삭제된 행은 404가 정상이다.
    expect([200, 404]).toContain(del.status());
  }
}

// ---------- 네트워크 대기 ----------

const isApiCall = (method, id) => (res) =>
  res.request().method() === method &&
  res.url() === (id ? `${API}/${id}` : API);

async function openApp(page) {
  const loaded = page.waitForResponse(isApiCall('GET'));
  await page.goto('/');
  expect((await loaded).ok()).toBeTruthy();
  await expect(page.getByRole('heading', { name: 'Legacy ToDo' })).toBeVisible();
}

// ---------- 공통 설정 ----------

test.beforeAll(async ({ request }) => {
  const res = await request.get(API).catch((e) => e);
  if (!(res && typeof res.ok === 'function' && res.ok())) {
    throw new Error(
      `Backend(${API})에 접근할 수 없거나 DB 조회가 실패합니다. ` +
        'backend/.env의 테스트용 Supabase 설정과 uvicorn 실행 상태를 확인하세요.',
    );
  }
});

test.afterEach(async ({ request }) => {
  await cleanupTestData(request);
});

// ---------- 시나리오 ----------

// [E2E][R14] 회귀: 등록 → 화면·DB 일치
test('정상적인 ToDo 등록', async ({ page, request }) => {
  const title = uniqueTitle('등록');
  await openApp(page);

  await todoInput(page).fill(title);
  const [created] = await Promise.all([
    page.waitForResponse(isApiCall('POST')),
    addButton(page).click(),
  ]);

  expect(created.status()).toBe(201);
  const body = await created.json();
  expect(body).toMatchObject({ title, completed: false });

  await expect(todoRow(page, title)).toBeVisible();
  await expect(rowCheckbox(page, title)).not.toBeChecked();
  await expect(todoInput(page)).toHaveValue('');

  // 저장 확인: 새로고침해도 남아 있고, 서버에도 있다.
  await page.reload();
  await expect(todoRow(page, title)).toBeVisible();
  expect(await getTodoViaApi(request, body.id)).toMatchObject({ title, completed: false });
});

test.describe('완료 처리', () => {
  let todo;

  test.beforeEach(async ({ page, request }) => {
    todo = await createTodoViaApi(request, uniqueTitle('완료'));
    await openApp(page);
    await expect(rowCheckbox(page, todo.title)).not.toBeChecked();
  });

  // [E2E][R14] 회귀: 토글 요청이 DB에 저장됨
  test('완료 체크박스 클릭 시 completed=true가 저장된다', async ({ page, request }) => {
    const [patched] = await Promise.all([
      page.waitForResponse(isApiCall('PATCH', todo.id)),
      rowCheckbox(page, todo.title).click(),
    ]);

    expect(patched.status()).toBe(200);
    expect(patched.request().postDataJSON()).toEqual({ completed: true });
    expect(await getTodoViaApi(request, todo.id)).toMatchObject({ completed: true });
  });

  // [E2E][B03] toggle 후 상태 미갱신 (수정 전 코드에서 실패)
  test('완료 상태가 새로고침 없이 즉시 화면에 반영된다', async ({ page }) => {
    await Promise.all([
      page.waitForResponse(isApiCall('PATCH', todo.id)),
      rowCheckbox(page, todo.title).click(),
    ]);

    await expect(rowCheckbox(page, todo.title)).toBeChecked();
  });

  // [E2E][R14] 회귀: 새로고침 후 화면이 DB 상태와 일치
  test('새로고침 후에도 완료 상태가 유지된다', async ({ page }) => {
    await Promise.all([
      page.waitForResponse(isApiCall('PATCH', todo.id)),
      rowCheckbox(page, todo.title).click(),
    ]);

    await page.reload();
    await expect(rowCheckbox(page, todo.title)).toBeChecked();
  });
});

test.describe('제목 수정', () => {
  // 현재 UI에는 제목 수정 수단이 없다. PATCH /api/todos/{id} {title}만 존재한다.
  // 그래서 수정 결과가 화면에 올바르게 표시되는지만 확인한다.
  // [E2E][R14] 회귀: 수정된 제목이 화면에 표시됨
  test('API로 수정한 제목이 새로고침 후 화면에 표시된다', async ({ page, request }) => {
    const todo = await createTodoViaApi(request, uniqueTitle('수정 전'));
    const newTitle = uniqueTitle('수정 후');
    await openApp(page);
    await expect(todoRow(page, todo.title)).toBeVisible();

    const res = await request.patch(`${API}/${todo.id}`, { data: { title: newTitle } });
    expect(res.status()).toBe(200);
    expect(await res.json()).toMatchObject({ id: todo.id, title: newTitle });

    await page.reload();
    await expect(todoRow(page, newTitle)).toBeVisible();
    await expect(todoRow(page, todo.title)).toHaveCount(0);
  });

  test.fixme('화면에서 제목을 수정한다', async () => {
    // 제목 수정 UI(편집 버튼, 입력창 등)가 생기면 그 실제 마크업 기준으로 작성한다.
  });
});

// [E2E][R14] 회귀: 삭제 → 화면·DB 일치
test('ToDo 삭제', async ({ page, request }) => {
  const todo = await createTodoViaApi(request, uniqueTitle('삭제'));
  await openApp(page);
  await expect(todoRow(page, todo.title)).toBeVisible();

  const [deleted] = await Promise.all([
    page.waitForResponse(isApiCall('DELETE', todo.id)),
    rowDeleteButton(page, todo.title).click(),
  ]);

  expect(deleted.status()).toBe(200);
  await expect(todoRow(page, todo.title)).toHaveCount(0);

  // 목록 로딩이 끝나기 전의 빈 화면으로 통과하지 않도록 GET 응답을 기다린다.
  const reloaded = page.waitForResponse(isApiCall('GET'));
  await page.reload();
  expect((await reloaded).ok()).toBeTruthy();
  await expect(todoRow(page, todo.title)).toHaveCount(0);
  expect(await getTodoViaApi(request, todo.id)).toBeUndefined();
});
