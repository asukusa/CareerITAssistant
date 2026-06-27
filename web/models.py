from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    username: str = Field(min_length=1, description="Имя пользователя")
    password: str = Field(min_length=6, description="Пароль (минимум 6 символов)")


class LoginRequest(BaseModel):
    username: str
    password: str


class UserInfo(BaseModel):
    id: int
    username: str
    thread_id: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserInfo


class ProfileResponse(BaseModel):
    thread_id: str
    resume_text: str | None = None
    user_description: str | None = None
    candidate_summary: str | None = None
    main_tech_stack: list[str] | None = None
    experience_years: int | None = None
    top_skills: list[str] | None = None


class ProfileUpdateRequest(BaseModel):
    user_description: str = Field(
        min_length=1, description="Описание себя / пожеланий к работе"
    )


# ── Вакансии и чат ──────────────────────────────────────────────
class VacancyCard(BaseModel):
    title: str
    company: str | None = None
    city: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    tech_stack: list[str] = Field(default_factory=list)
    search_type: str | None = None
    ai_explanation: str | None = None
    expert_advice: str | None = None


class ChatMessage(BaseModel):
    type: str
    content: str | None = None
    role: str | None = None
    vacancies: list[VacancyCard] | None = None
    profile: ProfileResponse | None = None
    status: bool | None = None
    message: str | None = None
