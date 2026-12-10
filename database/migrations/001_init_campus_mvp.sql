-- EduIntel Phase 2 校区采集 MVP 数据库初始化迁移 (SQLite / Postgres 兼容标准 SQL)
-- 所有时间字段内部统一存储 UTC ISO-8601 字符串 (YYYY-MM-DDTHH:MM:SSZ)

CREATE TABLE IF NOT EXISTS brands (
    brand_id TEXT PRIMARY KEY,
    name_zh TEXT NOT NULL,
    name_en TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS regions (
    region_id TEXT PRIMARY KEY,
    city_id TEXT NOT NULL,
    city_name_zh TEXT NOT NULL,
    district_name_zh TEXT NOT NULL,
    adcode TEXT NOT NULL UNIQUE,
    enabled INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_type TEXT NOT NULL,
    collector_type TEXT NOT NULL,
    verification_status TEXT NOT NULL,
    reliability_level TEXT NOT NULL,
    last_success_at_utc TEXT
);

CREATE TABLE IF NOT EXISTS collection_runs (
    run_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    started_at_utc TEXT NOT NULL,
    finished_at_utc TEXT,
    status TEXT NOT NULL CHECK (status IN ('running', 'success', 'partial', 'failed')),
    requests_made INTEGER NOT NULL DEFAULT 0,
    records_fetched INTEGER NOT NULL DEFAULT 0,
    records_inserted INTEGER NOT NULL DEFAULT 0,
    records_updated INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    is_dry_run INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS evidence (
    evidence_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    source_url TEXT NOT NULL,
    content_hash TEXT NOT NULL UNIQUE,
    summary TEXT NOT NULL,
    raw_payload_json TEXT,
    collected_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS campuses (
    campus_id TEXT PRIMARY KEY,
    brand_id TEXT NOT NULL REFERENCES brands(brand_id),
    city_id TEXT NOT NULL,
    district_id TEXT,
    district_name_zh TEXT,
    canonical_name TEXT NOT NULL,
    normalized_address TEXT NOT NULL,
    raw_address TEXT NOT NULL,
    phone TEXT,
    longitude REAL,
    latitude REAL,
    amap_poi_id TEXT UNIQUE,
    operating_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (operating_status IN ('active', 'inactive', 'relocated', 'suspected_closed', 'unverified')),
    english_business_status TEXT NOT NULL DEFAULT 'unknown'
        CHECK (english_business_status IN ('confirmed', 'not_available', 'unknown')),
    confidence_level TEXT NOT NULL DEFAULT 'C'
        CHECK (confidence_level IN ('A', 'B', 'C', 'D')),
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('verified', 'unverified', 'needs_review')),
    first_seen_at_utc TEXT NOT NULL,
    last_seen_at_utc TEXT NOT NULL,
    last_verified_at_utc TEXT,
    evidence_id TEXT REFERENCES evidence(evidence_id),
    updated_at_utc TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_campuses_brand_district ON campuses(brand_id, district_id);
CREATE INDEX IF NOT EXISTS idx_campuses_brand_norm_addr ON campuses(brand_id, normalized_address);
CREATE INDEX IF NOT EXISTS idx_campuses_brand_phone ON campuses(brand_id, phone);

CREATE TABLE IF NOT EXISTS campus_aliases (
    alias_id TEXT PRIMARY KEY,
    campus_id TEXT NOT NULL REFERENCES campuses(campus_id),
    source_id TEXT NOT NULL REFERENCES sources(source_id),
    source_campus_id TEXT NOT NULL,
    alias_name TEXT NOT NULL,
    raw_address TEXT NOT NULL,
    first_seen_at_utc TEXT NOT NULL,
    last_seen_at_utc TEXT NOT NULL,
    UNIQUE (source_id, source_campus_id)
);

CREATE INDEX IF NOT EXISTS idx_campus_aliases_campus ON campus_aliases(campus_id);

CREATE TABLE IF NOT EXISTS campus_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    campus_id TEXT NOT NULL REFERENCES campuses(campus_id),
    run_id TEXT NOT NULL REFERENCES collection_runs(run_id),
    operating_status TEXT NOT NULL,
    english_business_status TEXT NOT NULL,
    canonical_name TEXT NOT NULL,
    normalized_address TEXT NOT NULL,
    phone TEXT,
    change_summary TEXT NOT NULL,
    snapshot_hash TEXT NOT NULL,
    observed_at_utc TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_campus_snapshots_campus ON campus_snapshots(campus_id, observed_at_utc);

CREATE TABLE IF NOT EXISTS review_queue (
    review_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    candidate_key TEXT NOT NULL UNIQUE,
    brand_id TEXT,
    reason TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'resolved', 'ignored')),
    created_at_utc TEXT NOT NULL,
    resolved_at_utc TEXT
);
