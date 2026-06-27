from typing import Annotated, List, Optional, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class CandidateProfile(BaseModel):
    experience_years: int = Field(description="Общий стаж работы")
    main_tech_stack: List[str] = Field(description="Ключевые технологии (Python, SQL, ...)")
    top_skills: List[str] = Field(description="Soft skills / методологии (Agile, Team Lead, ...)")
    summary: str = Field(description="Краткий профессиональный портрет")


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    pdf_path: Optional[str]
    resume_text: Optional[str]
    candidate_profile: Optional[CandidateProfile]
    rag_queries: Optional[List[str]]
