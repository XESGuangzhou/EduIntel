export interface BrandCampusStats {
  brand_id: string
  brand_name: string
  candidate_campuses: number
  active_campuses: number
  verified_campuses: number
  english_confirmed_campuses: number
  closed_campuses: number
  relocated_campuses: number
  suspected_closed_campuses: number
  unverified_campuses: number
}

export interface DistrictCampusStats {
  region_id: string
  district_name_zh: string
  adcode: string
  total_campuses: number
  new_oriental: number
  xinghuo: number
  ef: number
}

export interface CampusItem {
  campus_id: string
  brand_id: string
  brand_name: string
  district_id: string | null
  district_name_zh: string | null
  canonical_name: string
  raw_address: string
  phone: string | null
  longitude: number | null
  latitude: number | null
  operating_status: string
  english_business_status: string
  confidence_level: string
  verification_status: string
  last_seen_bj: string
}

export interface EstimationScenario {
  params: {
    avg_classrooms_per_campus: number
    effective_teaching_days_per_week: number
    slots_per_classroom_per_day: number
    classroom_utilization_rate: number
    target_english_class_share: number
    weekly_frequency_per_class: number
    effective_teaching_weeks_per_quarter: number
    avg_course_cycle_weeks: number
  }
  param_source: string
  verified_at_utc: string | null
  weekly_target_english_sessions: number
  estimated_active_classes: number
  estimated_quarterly_new_classes: number
}

export interface BrandEstimation {
  brand_id: string
  brand_name: string
  data_type: 'estimated'
  confidence_level: 'D'
  campus_basis: string
  effective_campuses_used: number
  active_classes_range: [number, number] | null
  quarterly_new_classes_range: [number, number] | null
  scenarios: Record<'conservative' | 'baseline' | 'optimistic', EstimationScenario>
}

export interface AnomalyItem {
  severity: 'error' | 'warning' | 'info'
  code: string
  source_id: string
  message: string
  suggested_action: string
}

export interface SourceItem {
  source_id: string
  brand_id: string
  source_name: string
  source_type: string
  collector_type: string
  verification_status: string
  reliability_level: string
  last_success_bj: string
}

export interface CollectionRunItem {
  run_id: string
  source_id: string
  started_bj: string
  status: string
  requests_made: number
  records_fetched: number
  records_inserted: number
  records_updated: number
  error_message: string | null
}

export interface DashboardSnapshot {
  generated_at_utc: string
  generated_at_bj: string
  city: string
  campus_overview: {
    totals: {
      candidate_campuses: number
      verified_campuses: number
      english_confirmed_campuses: number
      districts_covered: number
      districts_total: number
    }
    by_brand: BrandCampusStats[]
    by_district: DistrictCampusStats[]
    confidence_distribution: Record<string, number>
  }
  quarterly_classes: {
    has_any_real_class_data: boolean
    all_brands_comparable: boolean
    coverage_by_brand: Array<{
      brand_id: string
      brand_name: string
      observed_total_classes: number | null
      data_state: 'observed' | 'missing'
    }>
    quarters: string[]
    quarterly_offline_classes: Array<Record<string, any>>
    non_offline_classes: Array<Record<string, any>>
    disclaimer: string
  }
  capacity_estimation: {
    data_type: 'estimated'
    confidence_level: 'D'
    campus_basis: string
    disclaimer: string
    by_brand: BrandEstimation[]
  }
  anomalies: AnomalyItem[]
  sources: SourceItem[]
  recent_runs: CollectionRunItem[]
  campuses: CampusItem[]
  classes: Array<Record<string, any>>
}
