CREATE TABLE IF NOT EXISTS public.todos (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 -- B05: API와 같은 규칙. 이미 있는 테이블에는 CREATE TABLE IF NOT EXISTS가 적용되지 않으므로
 -- migrations/20261202_title_check.sql을 사용한다.
 title TEXT NOT NULL CONSTRAINT todos_title_check CHECK (title ~ '\S' AND char_length(title) <= 200),
 completed BOOLEAN NOT NULL DEFAULT FALSE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE public.todos ENABLE ROW LEVEL SECURITY;
