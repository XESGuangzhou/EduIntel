-- EduIntel Phase 4 经营容量估算参数表迁移 (SQLite / Postgres 兼容)
-- 估算数据与真实数据严格分离，所有估算结果固定标记为 D 级可信度

CREATE TABLE IF NOT EXISTS estimation_parameters (
    param_id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(brand_id),
    scenario TEXT NOT NULL CHECK (scenario IN ('conservative', 'baseline', 'optimistic')),
    avg_classrooms_per_campus REAL NOT NULL,
    effective_teaching_days_per_week REAL NOT NULL,
    slots_per_classroom_per_day REAL NOT NULL,
    classroom_utilization_rate REAL NOT NULL,
    target_english_class_share REAL NOT NULL,
    weekly_frequency_per_class REAL NOT NULL,
    effective_teaching_weeks_per_quarter REAL NOT NULL,
    avg_course_cycle_weeks REAL NOT NULL,
    param_source TEXT NOT NULL,
    verified_at_utc TEXT,
    notes TEXT,
    updated_at_utc TEXT NOT NULL,
    UNIQUE (brand_id, scenario)
);
