from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, Boolean, UniqueConstraint, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from sqlalchemy.dialects.postgresql import JSONB, ARRAY
import datetime

from config.settings import get_settings

settings = get_settings()

# --- Настройки подключения ---
DATABASE_URL = settings.database_url

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Source(Base):
    __tablename__ = "sources"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    display_name = Column(String(255), nullable=False)
    base_url = Column(String(500))

    vacancies = relationship("Vacancy", back_populates="source")


class Vacancy(Base):
    """Модель единой таблицы вакансий.
    (Векторное поле embedding здесь не описано во избежание внешних зависимостей типа pgvector в ORM,
    так как оно в основном используется через сырой SQL в репозитории).
    """
    __tablename__ = "vacancies"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("sources.id"), nullable=False, index=True)
    external_id = Column(String(255), nullable=False)

    title = Column(Text, nullable=False)
    specialization = Column(Text)
    city = Column(Text, index=True)
    salary_min = Column(Integer)
    salary_max = Column(Integer)
    url = Column(Text)

    # Текст для RAG (объединённые обязанности + требования)
    description_text = Column(Text)

    raw_data = Column(JSONB)

    publication_date = Column(DateTime(timezone=True))
    parsed_at = Column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc), onupdate=lambda: datetime.datetime.now(datetime.timezone.utc))
    is_active = Column(Boolean, default=True, index=True)

    source = relationship("Source", back_populates="vacancies")

    __table_args__ = (UniqueConstraint('source_id', 'external_id', name='_source_vacancy_uc'),)


def init_db():
    Base.metadata.create_all(bind=engine)
    print("[+] Схема БД (SQLAlchemy модели) готова!")


if __name__ == "__main__":
    init_db()
