import { test, expect } from '@playwright/test';
import { mockTodoApi, isApiResponse } from './support/mock-api.js';
import {
  heading,
  todoInput,
  addButton,
  todoRow,
  rowCheckbox,
  rowDeleteButton,
} from './support/locators.js';

/*
 * Frontend 버그 재현 테스트 (docs/bug-report.md B03, B07, B11 / docs/fix-plan.md §4)
 *
 * 수준: [Integration]: 실제 브라우저 + 실제 React 앱 + API 대역(page.route).
 *        Frontend에 단위 테스트 도구가 없으므로 이것이 재현 가능한 가장 낮은 수준이다.
 *        실제 Backend·DB와 함께 도는 [E2E]는 todo.spec.js에 있다.
 *
 * 오류 표시 계약: fix-plan B07의 "오류 표시"는 접근성 역할 alert(role="alert")로
 *                노출되는 것을 기대값으로 삼는다.
 */

async function openApp(page) {
  const loaded = page.waitForResponse(isApiResponse('GET'));
  await page.goto('/');
  await loaded;
  await expect(heading(page)).toBeVisible();
}

// ---------------------------------------------------------------- B03

test.describe('B03 완료 토글 후 화면 갱신', () => {
  // [Integration][B03] PATCH 성공 후에도 체크 표시가 바뀌지 않는다
  test('[B03] 체크박스를 클릭하면 새로고침 없이 완료 표시로 바뀐다', async ({ page }) => {
    await mockTodoApi(page, { todos: [{ title: '장보기' }] });
    await openApp(page);

    await Promise.all([
      page.waitForResponse(isApiResponse('PATCH')),
      rowCheckbox(page, '장보기').click(),
    ]);

    await expect(rowCheckbox(page, '장보기')).toBeChecked();
  });

  // [Integration][B03] 화면 상태가 갱신되지 않아 두 번째 클릭도 completed:true를 보낸다 (완료 해제 불가)
  test('[B03] 두 번 클릭하면 완료가 해제된다', async ({ page }) => {
    const api = await mockTodoApi(page, { todos: [{ title: '장보기' }] });
    await openApp(page);

    for (let i = 0; i < 2; i++) {
      await Promise.all([
        page.waitForResponse(isApiResponse('PATCH')),
        rowCheckbox(page, '장보기').click(),
      ]);
      await api.settle();
    }

    const patches = api.requests.filter((r) => r.method === 'PATCH').map((r) => r.body);
    expect(patches).toEqual([{ completed: true }, { completed: false }]);
    await expect(rowCheckbox(page, '장보기')).not.toBeChecked();
  });
});

// ---------------------------------------------------------------- B07

test.describe('B07 응답 상태 확인', () => {
  const VALIDATION_ERROR = {
    status: 422,
    json: { detail: [{ type: 'string_too_short', loc: ['body', 'title'], msg: 'String should have at least 1 character' }] },
  };

  // [Integration][B07] 등록이 실패해도 입력창을 비워 사용자의 입력이 사라진다
  test('[B07] 등록이 422로 실패하면 입력값이 유지된다', async ({ page }) => {
    const api = await mockTodoApi(page);
    api.respond = (req) => (req.method === 'POST' ? VALIDATION_ERROR : undefined);
    await openApp(page);

    await todoInput(page).fill('실패할 제목');
    await Promise.all([page.waitForResponse(isApiResponse('POST')), addButton(page).click()]);
    await api.settle();

    await expect(todoInput(page)).toHaveValue('실패할 제목');
  });

  // [Integration][B07] 등록 실패가 화면에 표시되지 않는다
  test('[B07] 등록이 422로 실패하면 오류가 표시된다', async ({ page }) => {
    const api = await mockTodoApi(page);
    api.respond = (req) => (req.method === 'POST' ? VALIDATION_ERROR : undefined);
    await openApp(page);

    await todoInput(page).fill('실패할 제목');
    await Promise.all([page.waitForResponse(isApiResponse('POST')), addButton(page).click()]);

    await expect(page.getByRole('alert')).toBeVisible();
  });

  // [Integration][B07] 목록 응답이 배열이 아니면 items.map 오류로 화면 전체가 사라진다
  test('[B07] 목록 조회가 오류 객체를 돌려줘도 화면이 깨지지 않는다', async ({ page }) => {
    const pageErrors = [];
    page.on('pageerror', (e) => pageErrors.push(e.message));
    const api = await mockTodoApi(page);
    api.respond = (req) =>
      req.method === 'GET' ? { status: 503, json: { detail: 'Database unavailable' } } : undefined;

    const loaded = page.waitForResponse(isApiResponse('GET'));
    await page.goto('/');
    await loaded;
    await api.settle();

    await expect(heading(page)).toBeVisible();
    expect(pageErrors).toEqual([]);
    await expect(page.getByRole('alert')).toBeVisible();
  });

  // [Integration][B07] 서버에 연결할 수 없어도 아무 안내 없이 빈 목록만 보인다
  test('[B07] 서버에 연결할 수 없으면 오류가 표시된다', async ({ page }) => {
    const api = await mockTodoApi(page);
    api.respond = () => ({ abort: true });

    await page.goto('/');
    await expect(heading(page)).toBeVisible();
    await api.settle();

    await expect(page.getByRole('alert')).toBeVisible();
  });
});

// ---------------------------------------------------------------- B11

test.describe('B11 중복 제출·응답 순서 역전', () => {
  // [Integration][B11] ① 요청 중에도 "추가"를 다시 누를 수 있어 같은 항목이 두 번 생성된다
  test('[B11] 응답이 느릴 때 추가를 두 번 눌러도 한 건만 등록된다', async ({ page }) => {
    const api = await mockTodoApi(page);
    api.respond = (req) => (req.method === 'POST' ? { delay: 800 } : undefined);
    await openApp(page);

    await todoInput(page).fill('회의 준비');
    await addButton(page).click();
    // 사용자의 연속 클릭. 버튼이 비활성화돼 있으면 클릭은 아무 효과가 없어야 한다.
    await addButton(page).click({ force: true });
    await api.settle();

    expect(api.count('POST')).toBe(1);
    await expect(todoRow(page, '회의 준비')).toHaveCount(1);
  });

  // [Integration][B11] ② 먼저 보낸 목록 조회의 응답이 늦게 오면 오래된 목록으로 덮어쓴다
  test('[B11] 늦게 도착한 이전 목록 응답이 최신 목록을 덮어쓰지 않는다', async ({ page }) => {
    const api = await mockTodoApi(page, {
      todos: [{ title: '항목 A' }, { title: '항목 B' }, { title: '항목 C' }],
    });
    await openApp(page);

    // 초기 조회 다음의 첫 GET(= A 삭제 직후 조회)만 늦게 응답한다. 응답 내용은 요청 시점 기준.
    let getCount = 0;
    api.respond = (req) => (req.method === 'GET' && ++getCount === 1 ? { delay: 1500 } : undefined);

    // A 삭제 뒤 목록 재조회가 출발하면 그것을 기다린다 (재조회를 하지 않는 구현이면 그냥 진행).
    // 재조회는 DELETE 응답 직후 바로 나가므로 클릭 전에 대기를 등록해야 놓치지 않는다.
    const reloadStarted = page
      .waitForRequest((r) => r.method() === 'GET' && r.url().includes('/api/todos'), { timeout: 3000 })
      .catch(() => {});
    await Promise.all([
      page.waitForResponse(isApiResponse('DELETE')),
      rowDeleteButton(page, '항목 A').click(),
    ]);
    await reloadStarted;

    await Promise.all([
      page.waitForResponse(isApiResponse('DELETE')),
      rowDeleteButton(page, '항목 B').click(),
    ]);
    await api.settle();

    expect(api.todos.map((t) => t.title)).toEqual(['항목 C']); // 서버 상태
    await expect(todoRow(page, '항목 C')).toBeVisible();
    await expect(todoRow(page, '항목 B')).toHaveCount(0);
  });
});
