-- EduIntel Phase 3 课程与班级监测表迁移 (SQLite / Postgres 兼容标准 SQL)
-- 严禁将缺失数值默认填 0，所有未知字段保持 NULL；内部时间统一 UTC

CREATE TABLE IF NOT EXISTS courses (
    course_id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(brand_id),
    course_name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    course_category TEXT NOT NULL,
    is_target_youth_english INTEGER NOT NULL DEFAULT 1,
    age_min INTEGER,
    age_max INTEGER,
    course_level TEXT,
    delivery_mode TEXT NOT NULL DEFAULT 'unknown'
        CHECK (delivery_mode IN ('offline_class', 'online', 'one_on_one', 'hybrid', 'unknown')),
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL,
    UNIQUE (brand_id, normalized_name, delivery_mode)
);

CREATE INDEX IF NOT EXISTS idx_courses_brand_cat ON courses(brand_id, course_category);

CREATE TABLE IF NOT EXISTS classes (
    class_id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(brand_id),
    campus_id TEXT REFERENCES campuses(campus_id),
    course_id TEXT NOT NULL REFERENCES courses(course_id),
    class_code TEXT,
    class_name TEXT NOT NULL,
    course_category TEXT NOT NULL,
    is_target_youth_english INTEGER NOT NULL DEFAULT 1,
    age_min INTEGER,
    age_max INTEGER,
    course_level TEXT,
    delivery_mode TEXT NOT NULL DEFAULT 'unknown'
        CHECK (delivery_mode IN ('offline_class', 'online', 'one_on_one', 'hybrid', 'unknown')),
    start_date TEXT,                -- YYYY-MM-DD (业务日期，北京时间口径)
    end_date TEXT,                  -- YYYY-MM-DD
    first_start_quarter TEXT,       -- 例如 2026Q4, 2027Q1（按首次开课日期归属）
    enrollment_season TEXT DEFAULT 'unknown'
        CHECK (enrollment_season IN ('winter', 'spring', 'summer', 'autumn', 'unknown')),
    weekday TEXT,                   -- 例如 周六, 周日, 周一至周五
    start_time TEXT,                -- HH:MM
    end_time TEXT,                  -- HH:MM
    total_lessons INTEGER,
    lesson_duration_min INTEGER,
    weekly_frequency REAL,
    price_cny REAL,
    unit_price_cny REAL,            -- 单课时价格（仅当 price_cny 与 total_lessons 均有效时计算）
    capacity INTEGER,
    remaining_seats INTEGER,
    enrollment_status TEXT NOT NULL DEFAULT 'unknown'
        CHECK (enrollment_status IN ('enrolling', 'almost_full', 'full', 'closed', 'delisted', 'unknown')),
    actual_start_status TEXT NOT NULL DEFAULT 'planned'
        CHECK (actual_start_status IN ('planned', 'confirmed_started', 'in_progress', 'postponed', 'cancelled', 'completed', 'unknown')),
    composite_identity_key TEXT UNIQUE,
    confidence_level TEXT NOT NULL DEFAULT 'C'
        CHECK (confidence_level IN ('A', 'B', 'C', 'D')),
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('verified', 'unverified', 'needs_review')),
    source_url TEXT,
    first_seen_at_utc TEXT NOT NULL,
    last_seen_at_utc TEXT NOT NULL,
    collected_at_utc TEXT NOT NULL,
    evidence_id TEXT REFERENCES evidence(evidence_id),
    updated_at_utc TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_classes_brand_quarter ON classes(brand_id, first_start_quarter, delivery_mode);
CREATE INDEX IF NOT EXISTS idx_classes_campus ON classes(campus_id);
CREATE INDEX IF NOT EXISTS idx_classes_brand_code ON classes(brand_id, class_code);

CREATE TABLE IF NOT EXISTS class_source_mappings (
    mapping_id TEXT PRIMARY KEY,
    class_id TEXT NOT NULL REFERENCES classes(class_id),
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    source_class_id TEXT NOT NULL,
    source_url TEXT,
    first_seen_at_utc TEXT NOT NULL,
    last_seen_at_utc TEXT NOT NULL,
    UNIQUE (source_id, source_class_id)
);

CREATE INDEX IF NOT EXISTS idx_class_mappings_class ON class_source_mappings(class_id);

CREATE TABLE IF NOT EXISTS class_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    class_id TEXT NOT NULL REFERENCES classes(class_id),
    run_id TEXT NOT NULL REFERENCES collection_runs(run_id),
    enrollment_status TEXT NOT NULL,
    actual_start_status TEXT NOT NULL,
    remaining_seats INTEGER,
    price_cny REAL,
    start_date TEXT,
    change_summary TEXT NOT NULL,
    snapshot_hash TEXT NOT NULL,
    observed_at_utc TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_class_snapshots_class ON class_snapshots(class_id, observed_at_utc);
