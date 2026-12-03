/*
 * frontend/src.jsx의 실제 마크업 기준 Locator.
 *   <main><h1>Legacy ToDo</h1>
 *     <form><input value=...><button>추가</button></form>
 *     <div><input type="checkbox">{title}<button>삭제</button></div>   ← 행
 *   </main>
 * label·aria-*·data-testid가 없으므로 역할과 텍스트만 사용한다. CSS 선택자는 쓰지 않는다.
 * 행 = 제목 텍스트를 직접 담고 있는 가장 작은 요소(getByText).
 */
export const heading = (page) => page.getByRole('heading', { name: 'Legacy ToDo' });
export const todoInput = (page) => page.getByRole('textbox');
export const addButton = (page) => page.getByRole('button', { name: '추가', exact: true });
export const todoRow = (page, title) => page.getByRole('main').getByText(title);
export const rowCheckbox = (page, title) => todoRow(page, title).getByRole('checkbox');
export const rowDeleteButton = (page, title) =>
  todoRow(page, title).getByRole('button', { name: '삭제', exact: true });
