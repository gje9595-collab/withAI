-- B05 (DB 부분): todos.title 제약 추가
--
-- !! 아직 적용하지 않은 파일입니다 (fix-plan D8) !!
-- - 테스트용 Supabase 프로젝트에서만, 별도 승인을 받은 뒤 적용합니다.
-- - 테이블을 삭제하지 않습니다 (README 규칙).
-- - 규칙은 API와 같습니다: 공백이 아닌 문자가 하나 이상, 200자 이하.
--   PostgreSQL btrim()은 기본으로 space만 지우므로 Python strip()과 맞추기 위해 정규식 \S를 씁니다.

-- 1) 불량 행 확인 (읽기 전용). 결과를 저장해 둡니다.
SELECT id, title, char_length(title) AS len
FROM public.todos
WHERE title !~ '\S' OR char_length(title) > 200 OR title ~ '^\s|\s$';

-- 2) 정리: 1)의 결과를 보고 처리 방법(삭제 또는 대체)을 정한 뒤 직접 실행합니다.
--    되돌릴 수 없으므로 기본으로 주석 처리해 둡니다.
-- UPDATE public.todos SET title = regexp_replace(title, '^\s+|\s+$', '', 'g') WHERE title ~ '^\s|\s$';
-- (빈 제목·200자 초과 행 처리는 결정 후 작성)

-- 3) 새로 들어오는 행부터 제약 적용 (기존 행은 검사하지 않음)
ALTER TABLE public.todos
  ADD CONSTRAINT todos_title_check
  CHECK (title ~ '\S' AND char_length(title) <= 200) NOT VALID;

-- 4) 2)의 정리를 마친 뒤 기존 행까지 검사
-- ALTER TABLE public.todos VALIDATE CONSTRAINT todos_title_check;
