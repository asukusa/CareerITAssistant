CREATE EXTENSION IF NOT EXISTS vector;


-- 1. Вакансии

CREATE TABLE IF NOT EXISTS sber_vacancies (
    requisition_id TEXT PRIMARY KEY,
    title TEXT,
    specialization TEXT,
    city TEXT,
    salary_min INTEGER,
    salary_max INTEGER,
    published_at TIMESTAMP,
    raw_data JSONB,
    embedding vector(1024),
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS yandex_vacancies (
    vacancy_id INTEGER PRIMARY KEY,
    publication_slug_url TEXT,
    title TEXT,
    description_summary_text TEXT,
    description_tasks_text TEXT,
    description_requirements_text TEXT,
    description_plus_text TEXT,
    raw_data JSONB,
    embedding vector(1024),
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


-- 2. Справочник источников и единая таблица вакансий (используется парсерами)

CREATE TABLE IF NOT EXISTS sources (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    base_url VARCHAR(500)
);

CREATE TABLE IF NOT EXISTS vacancies (
    id SERIAL PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    external_id VARCHAR(255) NOT NULL,
    title TEXT NOT NULL,
    specialization TEXT,
    city TEXT,
    salary_min INTEGER,
    salary_max INTEGER,
    url TEXT,
    description_text TEXT,
    raw_data JSONB,
    embedding vector(1024),
    published_at TIMESTAMP,
    parsed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    UNIQUE(source_id, external_id)
);

CREATE INDEX IF NOT EXISTS idx_vacancies_source ON vacancies(source_id);
CREATE INDEX IF NOT EXISTS idx_vacancies_city ON vacancies(city);
CREATE INDEX IF NOT EXISTS idx_vacancies_active ON vacancies(is_active);
CREATE INDEX IF NOT EXISTS idx_vacancies_embedding
    ON vacancies USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 50);


-- 3. Пользователи веб-интерфейса

CREATE TABLE IF NOT EXISTS web_users (
    id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    thread_id TEXT UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. Профили пользователей

CREATE TABLE IF NOT EXISTS user_profiles (
    thread_id TEXT PRIMARY KEY,
    resume_text TEXT,
    user_description TEXT,
    candidate_summary TEXT,
    main_tech_stack TEXT[],
    experience_years INTEGER,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_profile_history (
    id SERIAL PRIMARY KEY,
    thread_id TEXT NOT NULL,
    change_type TEXT NOT NULL,
    resume_text TEXT,
    user_description TEXT,
    candidate_summary TEXT,
    main_tech_stack TEXT[],
    experience_years INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_uph_thread ON user_profile_history(thread_id);


-- 4. История поисков

CREATE TABLE IF NOT EXISTS search_history (
    id SERIAL PRIMARY KEY,
    thread_id TEXT NOT NULL REFERENCES web_users(thread_id) ON DELETE CASCADE,
    queries JSONB NOT NULL,
    resume_summary TEXT,
    results JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_search_history_thread ON search_history(thread_id);
