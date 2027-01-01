/**
 * Tipos de los contratos de la API v1 de PAH (docs/api.md).
 * Ausencias = null: nunca se representan como cero.
 */

export interface QualityMetric {
  key: string
  value: number | null
  unit: string
  quality: string[]
  coverage: number | null
  source: string
  updated_at: string | null
}

export interface EnergyDay {
  date: string
  metrics: QualityMetric[]
}

export interface ClimateEquipment {
  key: string
  on_seconds: number | null
  was_on: boolean | null
  energy_kwh: number | null
  compressor_seconds: number | null
  coverage: number | null
  quality: string[]
}

export interface ClimateDay {
  date: string
  equipments: ClimateEquipment[]
  house_any_on_seconds: number
}

export interface ActivityDay {
  date: string
  office: boolean | null
  remote_work: boolean | null
  pilates: boolean | null
  pilates_sessions: number | null
  quality: string[]
  manual_override: boolean
  revision: number
  updated_at: string | null
}

export interface PlaceItem {
  id: number
  name: string
  category: string | null
  latitude: number | null
  longitude: number | null
  source: string
  active: boolean
  created_at: string | null
}

export interface VisitCandidate {
  place_id: number
  name: string | null
  category: string | null
  distance_m: number
  score: number
  rank: number
  reasons: Record<string, unknown>
  source: string
}

export interface VisitItem {
  id: number
  local_date: string
  started_at: string | null
  ended_at: string | null
  duration_seconds: number | null
  status: 'pending' | 'probable' | 'confirmed' | 'discarded'
  confidence: string
  manual_override: boolean
  revision: number
  place_id: number | null
  approx_latitude: number | null
  approx_longitude: number | null
  accuracy_m: number | null
  excluded_zone: string | null
  candidates: VisitCandidate[]
  id_edit_url: string | null
}

export interface WeatherSource {
  provider: string
  dataset: string
  reference: string
  mean_c: number | null
  min_c: number | null
  max_c: number | null
  precipitation_mm: number | null
  sunshine_seconds: number | null
  sunshine_hours: number | null
  radiation_mj_m2: number | null
  humidity_mean_pct: number | null
  quality: string[]
  revision: number
  fetched_at: string | null
}

export interface WeatherDay {
  date: string
  weather: WeatherSource | null
  sources: WeatherSource[]
}

export interface DashboardDay {
  date: string
  activity: {
    office: boolean | null
    remote_work: boolean | null
    pilates: boolean | null
    pilates_sessions: number | null
    quality: string[]
    manual_override: boolean
  }
  visits: Record<string, number>
  climate: {
    equipment_seconds: number
    any_on_seconds: number
    energy_kwh: number | null
    compressor_seconds: number | null
    quality: string[]
  }
  energy: Record<string, number> | null
  weather: {
    mean_c: number | null
    source: string | null
    dataset: string | null
  }
}

export interface PowerPoint {
  t: string
  solar_w: number
  grid_w: number
  import_w: number
  export_w: number
  home_w: number
}

export interface SessionInfo {
  username: string
  csrf_token: string
  expires_at: string
}
