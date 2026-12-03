# Legacy v1 — Supabase 실습용 의도적 결함
DAY1과 같은 API 및 DB 계약의 대체 저장소. 운영 배포 금지. 별도 실습 Supabase 프로젝트에서 승인 후 schema.sql을 적용한다. 기존 테이블은 삭제하지 말고 스키마를 확인한다. backend/.env.example을 .env로 복사해 서버 전용 키를 설정한다. 브라우저에 키를 전달하지 않는다. RLS를 유지하고 공개 정책을 만들지 않는다. 인증 없는 API이므로 로컬 실습 전용이다.
```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```
다른 터미널:
```bash
cd frontend
npm install
npm run dev
```
backend에서 `python -m pytest` 실행: 테스트 대역(`conftest.py`)을 쓰므로 실제 DB를 호출하지 않는다. B01~B15는 `docs/fix-plan.md`에 따라 수정되었다(B05의 DB 제약은 `supabase/migrations/`에 작성만 하고 미적용). Frontend는 `npm run test:integration`(API 대역), `npm run test:e2e`(실제 Backend·DB 필요)로 확인한다. 실제 DB 영속성은 등록 후 서버 재시작·조회로 별도 확인한다. 학생의 DAY1 코드가 있다면 그 코드에 동일한 결함을 주입하는 방식을 우선한다.
