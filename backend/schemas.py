"""요청·응답 스키마 (API 계약: docs/fix-plan.md §1)."""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints, field_validator

# B01, B04, B05: POST·PATCH가 공유하는 제목 규칙 (앞뒤 공백 제거 후 1~200자)
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Create(BaseModel):
    model_config = ConfigDict(extra="forbid")  # B10 (D5)
    title: Title


class Patch(BaseModel):
    model_config = ConfigDict(extra="forbid")  # B10 (D5)
    title: Title | None = None
    completed: StrictBool | None = None        # B10 (D6)

    # B08: 명시적 null은 "필드 생략"이 아니라 잘못된 값으로 거부한다.
    @field_validator("title", "completed", mode="before")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("must not be null")
        return value


# B09: 응답 계약. 입력용 Title 제약은 쓰지 않는다 (기존 불량 행이 있어도 GET이 깨지지 않도록).
class Todo(BaseModel):
    id: UUID
    title: str
    completed: bool
    created_at: str  # DB가 준 문자열을 그대로 내보낸다


class DeleteResult(BaseModel):
    ok: Literal[True]
