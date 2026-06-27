from pathlib import Path
from typing import cast

import fitz
from fastapi import APIRouter, Depends, HTTPException, UploadFile, status

from app.agent.llm import create_llm
from app.agent.state import CandidateProfile
from config.settings import get_settings
from db.repository import UserProfileRepository
from web.deps import get_current_user
from web.models import ProfileResponse, ProfileUpdateRequest, UserInfo

router = APIRouter(prefix="/api/profile", tags=["profile"])

_TMP_DIR = Path(__file__).resolve().parent.parent / "tmp"


def _profile_to_response(thread_id: str, repo: UserProfileRepository) -> ProfileResponse:
    profile = repo.get_current(thread_id)
    if profile is None:
        return ProfileResponse(thread_id=thread_id)
    return ProfileResponse(
        thread_id=profile.thread_id,
        resume_text=profile.resume_text,
        user_description=profile.user_description,
        candidate_summary=profile.candidate_summary,
        main_tech_stack=profile.main_tech_stack,
        experience_years=profile.experience_years,
        top_skills=None,
    )


@router.get("/", response_model=ProfileResponse)
async def get_profile(
    user: UserInfo = Depends(get_current_user),
) -> ProfileResponse:
    repo = UserProfileRepository()
    return _profile_to_response(user.thread_id, repo)


@router.put("/", response_model=ProfileResponse)
async def update_profile(
    body: ProfileUpdateRequest,
    user: UserInfo = Depends(get_current_user),
) -> ProfileResponse:
    repo = UserProfileRepository()
    repo.save(
        thread_id=user.thread_id,
        change_type="description",
        user_description=body.user_description,
    )
    return _profile_to_response(user.thread_id, repo)


@router.post("/upload-resume", response_model=ProfileResponse)
async def upload_resume(
    file: UploadFile,
    user: UserInfo = Depends(get_current_user),
) -> ProfileResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Поддерживаются только PDF-файлы",
        )

    _TMP_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = _TMP_DIR / f"{user.thread_id}_{file.filename}"
    content = await file.read()
    pdf_path.write_bytes(content)

    try:
        resume_text = _extract_pdf_text(str(pdf_path))
        if not resume_text.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Не удалось извлечь текст из PDF. Убедитесь, что файл содержит текст.",
            )

        repo = UserProfileRepository()

        repo.save(
            thread_id=user.thread_id,
            change_type="resume",
            resume_text=resume_text,
        )

        llm = create_llm()
        structured_llm = llm.with_structured_output(CandidateProfile)
        candidate = cast(
            CandidateProfile,
            structured_llm.invoke(
                f"Изучи текст резюме и выдели ключевую информацию на русском языке:\n{resume_text}"
            ),
        )

        repo.save(
            thread_id=user.thread_id,
            change_type="full_update",
            candidate_summary=candidate.summary,
            main_tech_stack=candidate.main_tech_stack,
            experience_years=candidate.experience_years,
        )

        profile = repo.get_current(user.thread_id)
        return ProfileResponse(
            thread_id=user.thread_id,
            resume_text=profile.resume_text if profile else resume_text,
            user_description=profile.user_description if profile else None,
            candidate_summary=candidate.summary,
            main_tech_stack=candidate.main_tech_stack,
            experience_years=candidate.experience_years,
            top_skills=candidate.top_skills,
        )

    finally:
        if pdf_path.exists():
            pdf_path.unlink(missing_ok=True)


def _extract_pdf_text(pdf_path: str) -> str:
    text = ""
    with fitz.open(pdf_path) as doc:
        for page in doc:
            text += page.get_text()
    return text.strip()
