export type Platform = 'youtube' | 'bluesky'
export type Json = null | boolean | number | string | Json[] | { [key: string]: Json }
export type Article = {
  event_id: string
  title: string
  link: string
  profile_status: 'reviewed' | 'required' | 'unavailable'
  profile_version: string | null
}
export type Event = {
  event_id: string
  title: string
  link: string
  profile_key: string
  profile_version: string
}
export type News = { category: string; articles: Article[]; count: number }
export type Limits = {
  days: number
  videos_per_event: number
  comments_per_video: number
  posts_per_event: number
}
export type CollectionRequest = { event_id: string; sources: Platform[]; limits: Limits }
export type Quality = {
  rules_version: string
  event_relevance: string
  content_type: string
  eligible_reaction: boolean
  needs_review: boolean
  event_evidence: Record<string, Json>
  content_evidence: Record<string, Json>
  reasons: string[]
  classification_method: string
}
export type Reaction = {
  platform: Platform
  reaction_id: string
  headline_id: string
  original_text: string
  created_at: string | null
  likes: number | null
  source_url: string
  context_url: string
  context_title: string
  channel_name: string
  replies: number | null
  reposts: number | null
  quotes: number | null
  query: string
  collected_at: string
  context_origin: string
  embedded_titles: string[]
  quoted_text: string
  external_urls: string[]
  record_kind: string
  declared_languages: string[]
  language_label: string
  language_evidence: Record<string, Json>
  relevance: Record<string, Json>
  flags: string[]
  quality: Quality
}
export type SourceOutcome = {
  platform: Platform
  status: string
  returned_count: number | null
  metadata: Record<string, Json>
}
export type Batch = {
  event: { id: string; title: string; url: string; fingerprint: string; version: string; [key: string]: Json }
  status: 'ok' | 'empty' | 'insufficient_reactions' | 'partial' | 'blocked' | 'failed'
  records: Reaction[]
  sources: SourceOutcome[]
  counts: {
    returned: number | null
    observed_returned: number
    unique_nonempty: number
    eligible_reactions: number
    content_types: Record<string, number>
    event_relevance: Record<string, number>
    removed: Record<string, number>
    requested_sources_unavailable: number
    coverage_complete: boolean
  }
  requests: Record<string, Json>[]
  schema_version: '2.0'
  rules_version: string
  generated_at: string
}

export type ReactionKey = { platform: Platform; reaction_id: string }
export type AnalysisOutcome = ReactionKey & {
  status: 'analyzed' | 'skipped'
  sentiment: 'Positive' | 'Negative' | null
  reason: string | null
  reviewed: boolean
  reviewed_at: string | null
  english_validation: 'not_checked' | 'accepted' | 'rejected'
}
export type Analysis = {
  collection_id: string
  status: 'ok' | 'insufficient_data'
  model_id: 'sentiment-v1'
  policy_version: 'reviewed-english-v1'
  generated_at: string
  batch: Batch
  outcomes: AnalysisOutcome[]
  counts: {
    total: number
    eligible: number
    reviewed: number
    analyzed: number
    skipped: number
    Positive: number
    Negative: number
  }
}
