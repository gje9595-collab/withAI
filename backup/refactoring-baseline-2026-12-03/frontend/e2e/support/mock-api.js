/*
 * Backend(http://localhost:8000/api/todos) 대역.
 * page.route로 브라우저의 요청을 가로채 메모리 상태로 응답한다. 실제 서버·DB를 쓰지 않는다.
 *
 * 응답 동작은 backend/main.py의 정상 경로를 따른다:
 *   GET 200 Todo[] / POST 201 Todo / PATCH 200 Todo / DELETE 200 {ok:true}
 *
 * api.respond = (req, api) => ({ status, json, delay, abort }) | undefined
 *   특정 요청만 다르게 응답하고 싶을 때 지정한다. undefined면 기본 동작.
 */
const API_PATTERN = /^http:\/\/localhost:8000\/api\/todos(?:\/([^/?#]+))?(?:\?.*)?$/;

const CORS = {
  'access-control-allow-origin': '*',
  'access-control-allow-methods': 'GET,POST,PATCH,DELETE,OPTIONS',
  'access-control-allow-headers': '*',
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function mockTodoApi(page, { todos = [] } = {}) {
  let n = 0;
  const makeTodo = (title, completed = false) => ({
    id: `00000000-0000-4000-8000-${String(++n).padStart(12, '0')}`,
    title,
    completed,
    created_at: `2026-12-02T00:00:${String(n).padStart(2, '0')}.000000+00:00`,
  });

  const api = {
    todos: todos.map((t) => makeTodo(t.title, t.completed)),
    requests: [],      // 브라우저가 보낸 API 요청 기록 (OPTIONS 제외)
    respond: undefined,
    inflight: 0,
    lastActivity: Date.now(),

    count(method) {
      return this.requests.filter((r) => r.method === method).length;
    },

    // 진행 중인 요청이 없고 quietMs 동안 새 요청이 없을 때까지 기다린다.
    // (응답 직후 실행되는 React 상태 갱신까지 끝난 뒤를 확인하기 위함)
    async settle(quietMs = 400, timeoutMs = 10_000) {
      const start = Date.now();
      while (Date.now() - start < timeoutMs) {
        if (this.inflight === 0 && Date.now() - this.lastActivity >= quietMs) return;
        await sleep(50);
      }
      throw new Error('API 대역: 요청이 끝나지 않았습니다');
    },
  };

  function defaultResponse({ method, id, body }) {
    if (method === 'GET') return { status: 200, json: api.todos.map((t) => ({ ...t })) };
    if (method === 'POST') {
      const todo = makeTodo(body.title);
      api.todos.push(todo);
      return { status: 201, json: todo };
    }
    const todo = api.todos.find((t) => t.id === id);
    if (method === 'PATCH') {
      if (!todo) return { status: 200, json: { ok: true } }; // main.py 현재 동작(B02)
      Object.assign(todo, body);
      return { status: 200, json: { ...todo } };
    }
    if (method === 'DELETE') {
      if (!todo) return { status: 404, json: { detail: 'Not Found' } };
      api.todos = api.todos.filter((t) => t !== todo);
      return { status: 200, json: { ok: true } };
    }
    return { status: 405, json: { detail: 'Method Not Allowed' } };
  }

  await page.route(API_PATTERN, async (route) => {
    const request = route.request();
    const method = request.method();
    if (method === 'OPTIONS') {
      await route.fulfill({ status: 204, headers: CORS });
      return;
    }

    api.inflight += 1;
    api.lastActivity = Date.now();
    try {
      const id = request.url().match(API_PATTERN)[1];
      const req = { method, id, body: request.postDataJSON(), at: Date.now() };
      api.requests.push(req);

      // 응답 내용은 요청 시점에 정한다 (지연은 그 뒤에 적용)
      const custom = api.respond?.(req, api);
      const res = custom?.status || custom?.abort ? custom : { ...defaultResponse(req), ...custom };
      if (res.delay) await sleep(res.delay);
      if (res.abort) {
        await route.abort('connectionrefused');
        return;
      }
      await route.fulfill({ status: res.status, headers: CORS, json: res.json });
    } finally {
      api.inflight -= 1;
      api.lastActivity = Date.now();
    }
  });

  return api;
}

export const isApiResponse = (method, id) => (res) => {
  const m = res.url().match(API_PATTERN);
  return !!m && res.request().method() === method && (id === undefined || m[1] === id);
};
