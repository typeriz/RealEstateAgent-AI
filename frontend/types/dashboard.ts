export type ListingStatus = 'available' | 'pending' | 'sold';
export type LeadStage = 'new' | 'contacted' | 'qualified' | 'nurturing' | 'appointment_set' | 'active_buyer' | 'active_seller' | 'touring' | 'offer' | 'closed' | 'lost';
export type LeadHeatScore = 'hot' | 'warm' | 'cold';
export type TaskPriority = 'low' | 'medium' | 'high';
export type TaskStatus = 'open' | 'in_progress' | 'completed';
export type PipelineStage = 'lead' | 'showing' | 'offer' | 'pending' | 'closed';
export type AssistantRole = 'user' | 'assistant' | 'system';
export type RecommendationPriority = 'critical' | 'high' | 'medium' | 'low';
export type InsightSeverity = 'info' | 'warning' | 'opportunity';
export type AutomationAggressiveness = 'conservative' | 'balanced' | 'aggressive';
export type AutomationMode = 'manual_only' | 'review_before_send' | 'safe_auto_send';

export interface Insight {
  id: string;
  type: string;
  title: string;
  summary: string;
  severity?: InsightSeverity;
}

export interface Recommendation {
  id: string;
  recommendation_type?: string | null;
  title: string;
  reason: string;
  priority: RecommendationPriority;
  related_entity_type?: 'property' | 'lead' | 'deal' | 'task' | 'document' | 'conversation' | 'dashboard' | null;
  related_entity_id?: number | null;
  entity_label?: string | null;
  cta_label?: string | null;
  action_path?: string | null;
  suggested_prompt?: string | null;
  source_signals?: string[];
  surface_targets?: string[];
  confidence?: number | null;
  score?: number;
  status?: 'open' | 'done' | 'snoozed' | 'not_relevant';
  snoozed_until?: string | null;
  suppressed_until?: string | null;
  acknowledged_at?: string | null;
  resolved_task_id?: number | null;
  resolved_task_title?: string | null;
  resolution_path?: string | null;
  learning_applied?: boolean;
  learning_explanation?: string | null;
  learning_confidence?: number | null;
}

export interface RecommendationHistoryItem {
  id: string;
  recommendation_type?: string | null;
  title?: string | null;
  reason?: string | null;
  related_entity_type?: 'property' | 'lead' | 'deal' | 'task' | 'document' | 'conversation' | 'dashboard' | null;
  related_entity_id?: number | null;
  entity_label?: string | null;
  action_path?: string | null;
  suggested_prompt?: string | null;
  source_signals?: string[];
  status?: 'open' | 'done' | 'snoozed' | 'not_relevant';
  last_action?: 'open' | 'done' | 'snoozed' | 'not_relevant' | null;
  snoozed_until?: string | null;
  suppressed_until?: string | null;
  acknowledged_at?: string | null;
  updated_at?: string | null;
  resolved_task_id?: number | null;
  resolved_task_title?: string | null;
  resolution_path?: string | null;
}

export interface Notification {
  id: string;
  type: string;
  title: string;
  message: string;
  priority: RecommendationPriority;
  created_at: string;
  read: boolean;
  related_entity_type?: string | null;
  related_entity_id?: number | null;
  action_path?: string | null;
  score?: number;
}

export interface MlsBuyerMatch {
  mls_id: string;
  address: string;
  city?: string | null;
  state?: string | null;
  status?: string | null;
  list_price?: number | null;
  bedrooms?: number | null;
  bathrooms?: number | null;
  sqft?: number | null;
  photo?: string | null;
  score: number;
  priority: RecommendationPriority;
  summary: string;
  lead_id: number;
  lead_name: string;
  lead_heat_score?: LeadHeatScore | null;
  source_view_id?: string | null;
  source_view_name?: string | null;
  listing_payload: Record<string, unknown>;
}

export interface MlsWatchSummary {
  id: string;
  name: string;
  route: string;
  watch_status?: 'active' | 'paused' | 'archived';
  last_refreshed_at?: string | null;
  last_error?: string | null;
  cache_status?: 'fresh' | 'stale' | 'empty';
  next_refresh_at?: string | null;
  refresh_recommended?: boolean;
  event_count?: number;
  result_count: number;
  high_fit_count: number;
  top_matches: MlsBuyerMatch[];
  filters: Record<string, string>;
}

export interface Opportunity {
  id: string;
  listing_id: number;
  type: 'price-drop' | 'high-demand' | 'buyer-match' | 'undervalued';
  title: string;
  summary: string;
  severity: InsightSeverity;
  priority: RecommendationPriority;
  cta_label?: string | null;
}

export interface GeneratedMessage {
  id: string;
  type: 'followup' | 'listing-kit' | 'email' | 'text';
  subject?: string | null;
  body: string;
  tone?: string | null;
  channel?: string | null;
  template?: string | null;
  status?: 'draft' | 'approved' | 'sent-ready' | 'sent';
  metadata?: Record<string, unknown>;
}

export interface LeadStudioPresetSuggestion {
  id: string;
  draft_kind: 'new_lead_intro' | 'right_to_represent' | 'simple_reply';
  tone: 'professional' | 'friendly' | 'urgent' | 'luxury';
  goal: string;
  label: string;
  description: string;
  badge: string;
  preview_subject: string;
  preview_body: string;
  reason: string;
  ai_informed: boolean;
}

export interface LeadStudioMetricSummary {
  preset_id: string;
  lead_count: number;
  selected_count: number;
  generated_count: number;
  edited_saved_count: number;
  mail_opened_count: number;
  sent_ready_count: number;
  sent_count: number;
  mail_open_rate: number;
  sent_rate: number;
}

export interface SavedView {
  id: string;
  name: string;
  route: string;
  filters: Record<string, string>;
  created_at: string;
  watch_status?: 'active' | 'paused' | 'archived';
  last_refreshed_at?: string | null;
  last_error?: string | null;
}

export interface MlsWatchEvent {
  id: string;
  watch_id: string;
  watch_name: string;
  event_type: 'new-match' | 'price-drop' | 'status-change' | 'score-upgrade';
  title: string;
  summary: string;
  priority: RecommendationPriority;
  created_at: string;
  lead_id?: number | null;
  lead_name?: string | null;
  mls_id?: string | null;
  address?: string | null;
  action_path?: string | null;
}

export interface HistoryEntry {
  kind: string;
  created_at: string;
  input: Record<string, unknown>;
  output?: Record<string, unknown> | null;
}

export interface ListingCard {
  id: number;
  image: string;
  price: number;
  address: string;
  beds: number;
  baths: number;
  sqft: number;
  status: ListingStatus;
  city: string;
  neighborhood: string;
  views: number;
  leads: number;
  revenue: number;
  description?: string | null;
  property_type: string;
  tags: string[];
  insights: Insight[];
  created_at?: string | null;
}

export interface ListingDetail extends ListingCard {
  notes?: string | null;
  lot_size_sqft?: number | null;
  features: string[];
  upgrades: string[];
  neighborhood_highlights: string[];
  hoa_information: string;
  tone: string;
  mls_description?: string | null;
  social_version?: string | null;
  luxury_version?: string | null;
  gallery_images: string[];
  generated_assets: GeneratedMessage[];
}

export interface ListingRelationships {
  leads: LeadSummary[];
  tasks: TaskItem[];
  pipeline_items: PipelineItem[];
}

export interface ListingStudioImagePayload {
  filename: string;
  content_type: string;
  data_url: string;
}

export interface ListingStudioFacts {
  bedrooms: number | null;
  bathrooms: number | null;
  square_feet: number | null;
  lot_size_sqft: number | null;
  property_type: string;
  features: string[];
  upgrades: string[];
  neighborhood_highlights: string[];
  confidence_summary: string;
}

export interface ListingStudioDraft {
  headline: string;
  facts: ListingStudioFacts;
  mls_description: string;
  zillow_description: string;
  redfin_description: string;
  social_version: string;
  luxury_version?: string | null;
  compliance_notes: string[];
  verification_checklist: string[];
  image_urls: string[];
}

export interface LeadInteraction {
  id: number;
  lead_id: number;
  interaction_type: string;
  direction?: 'inbound' | 'outbound' | 'internal';
  channel?: 'email' | 'text' | 'call' | 'note';
  content: string;
  metadata?: Record<string, unknown>;
  created_at: string;
}

export interface LeadNote {
  id: number;
  lead_id: number;
  team_id: number | null;
  author_id: number | null;
  content: string;
  source: string;
  is_pinned: boolean;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface LeadConversationMessage {
  id: string;
  direction: 'inbound' | 'outbound' | 'internal';
  channel: 'email' | 'text' | 'call' | 'note';
  content: string;
  created_at: string;
  author_label: string;
  metadata?: Record<string, unknown>;
}

export interface LeadQualificationSummary {
  budget?: number | null;
  timeline?: string | null;
  motivation?: string | null;
  financing_status?: string | null;
  location_preference: string[];
  property_type_interest?: string | null;
  readiness?: string | null;
}

export interface LeadScoreDetails {
  category: LeadHeatScore;
  value: number;
  reason: string;
}

export interface NextBestLeadAction {
  title: string;
  reason: string;
  priority: string;
  kind: string;
}

export interface LeadFollowUpSequence {
  template: string;
  template_id?: string | null;
  mode?: string | null;
  mode_override?: AutomationMode | null;
  status: string;
  current_step: string;
  current_step_index: number;
  scheduled_for?: string | null;
  touchpoints: string[];
  pause_on_reply: boolean;
  default_channel: 'email' | 'text';
  default_tone: 'professional' | 'friendly' | 'urgent' | 'luxury';
  execution_status: string;
  last_executed_at?: string | null;
  review_required: boolean;
  review_reason?: string | null;
  pause_reason?: string | null;
  blocked_reason?: string | null;
  unanswered_outbound_count: number;
  last_guardrail_decision?: string | null;
}

export interface LeadAppointmentIntent {
  ready: boolean;
  confidence: string;
  recommended_type?: string | null;
  suggested_message?: string | null;
}

export type ReplySuggestionTone = 'professional' | 'friendly' | 'urgent' | 'luxury';
export type ReplySuggestionStrategy = 'auto' | 'qualify' | 'book_appointment' | 'finance' | 're_engage' | 'follow_up';

export interface ReplySuggestion {
  id: string;
  text: string;
  strategy: ReplySuggestionStrategy;
  tone: ReplySuggestionTone;
  confidence: number;
  source_context_summary?: string | null;
  learning_applied?: boolean;
  learning_explanation?: string | null;
  learning_confidence?: number | null;
  generated_at: string;
}

export interface LeadIntakeSource {
  id: string;
  label: string;
  description: string;
}

export interface LeadSequenceTemplateStage {
  label: string;
  delay_hours: number;
}

export interface LeadSequenceTemplate {
  id: string;
  name: string;
  description?: string | null;
  default_channel: 'email' | 'text';
  default_tone: 'professional' | 'friendly' | 'urgent' | 'luxury';
  pause_on_reply: boolean;
  stages: LeadSequenceTemplateStage[];
  created_at?: string | null;
  updated_at?: string | null;
}

export interface LeadSummary {
  id: number;
  name: string;
  phone?: string | null;
  email?: string | null;
  budget?: number | null;
  preferences: string[];
  stage: LeadStage;
  heat_score: LeadHeatScore;
  notes?: string | null;
  property_address?: string | null;
  source: string;
  last_contacted_at?: string | null;
  next_follow_up_at?: string | null;
  next_best_action?: string | null;
  created_at: string;
  latest_message_preview?: string | null;
  unread_count: number;
  reply_needed: boolean;
  ai_summary?: string | null;
  tags: string[];
  score_details: LeadScoreDetails;
}

export interface LeadDetail extends LeadSummary {
  updated_at?: string | null;
  latest_reply?: string | null;
  qualification_summary: LeadQualificationSummary;
  next_best_actions: NextBestLeadAction[];
  follow_up_sequence: LeadFollowUpSequence;
  appointment_intent: LeadAppointmentIntent;
  conversation_messages: LeadConversationMessage[];
  interactions: LeadInteraction[];
  crm_notes: LeadNote[];
  recommendations: Recommendation[];
  followup_drafts: GeneratedMessage[];
}

export interface DealTimelineSummary {
  lead_id: number;
  lead_name: string;
  stage: string;
  headline: string;
  next_up_title?: string | null;
  next_up_date?: string | null;
  upcoming_count: number;
  overdue_count: number;
  risk_count: number;
  missing_action_count: number;
  last_activity_at?: string | null;
  document_count: number;
}

export interface DealTimelineItem {
  id: string;
  type: 'deal' | 'deadline' | 'task' | 'event' | 'document' | 'note';
  title: string;
  date?: string | null;
  status: 'upcoming' | 'completed' | 'overdue' | 'missing';
  source: string;
  related_entity_type?: string | null;
  related_entity_id?: string | number | null;
  importance: 'high' | 'medium' | 'low';
  description: string;
  metadata: Record<string, unknown>;
}

export interface DealMilestone {
  id: string;
  label: string;
  status: 'completed' | 'upcoming' | 'at_risk';
  date?: string | null;
  source: string;
  details: string;
}

export interface DealRisk {
  id: string;
  severity: 'high' | 'medium' | 'low';
  title: string;
  description: string;
  reason: string;
  suggested_action: string;
  suggested_prompt?: string | null;
  related_entity_type?: string | null;
  related_entity_id?: string | number | null;
}

export interface MissingDealAction {
  id: string;
  title: string;
  description: string;
  reason: string;
  severity: 'high' | 'medium' | 'low';
  preferred_action_kind: 'task' | 'calendar' | 'message' | 'note';
  suggested_prompt: string;
  due_date?: string | null;
  related_entity_type?: string | null;
  related_entity_id?: string | number | null;
}

export interface DealNextBestAction {
  id: string;
  title: string;
  rationale: string;
  priority: 'high' | 'medium' | 'low';
  kind: 'task' | 'calendar' | 'message' | 'note';
  suggested_prompt: string;
  due_date?: string | null;
  source: string;
  related_entity_type?: string | null;
  related_entity_id?: string | number | null;
}

export interface DealDocumentSnapshot {
  document_id: string;
  filename: string;
  uploaded_at?: string | null;
  document_type: string;
  document_type_label: string;
  summary: string;
  deadlines: Array<{ title?: string | null; date?: string | null; description?: string | null }>;
  action_items: Array<{ title: string; description: string; priority: string }>;
  ocr_required: boolean;
}

export interface DealTimelineResponse {
  type: 'deal_timeline';
  lead_id: number;
  summary: DealTimelineSummary;
  timeline: DealTimelineItem[];
  milestones: DealMilestone[];
  risks: DealRisk[];
  missing_actions: MissingDealAction[];
  next_best_actions: DealNextBestAction[];
  documents: DealDocumentSnapshot[];
  generated_at: string;
}

export type TCConceptStatus = 'found' | 'likely_found' | 'unclear' | 'not_found';
export type TCHealthStatus = 'green' | 'yellow' | 'red';
export type TCActionKind = 'task' | 'calendar' | 'message' | 'note';
export type TCQuickActionKind = 'route' | 'assistant_prompt' | 'task';

export interface TCDocumentConceptStatus {
  concept: string;
  label: string;
  status: TCConceptStatus;
  source_document_ids: string[];
  source_document_names: string[];
  evidence_snippets: string[];
  should_verify: boolean;
  recommendation?: string | null;
}

export interface TCDocumentCoverage {
  summary: string;
  counts: Record<TCConceptStatus, number>;
  concepts: TCDocumentConceptStatus[];
  follow_up_recommendations: string[];
}

export interface TCObligation {
  id: string;
  title: string;
  due_date?: string | null;
  status: string;
  source: string;
  description: string;
  has_task_coverage: boolean;
  days_until_due?: number | null;
  related_entity_type?: string | null;
  related_entity_id?: string | number | null;
}

export interface TCMissingItem {
  id: string;
  category: string;
  title: string;
  description: string;
  reason: string;
  severity: 'high' | 'medium' | 'low';
  status: string;
  preferred_action_kind: TCActionKind;
  suggested_prompt: string;
  related_entity_type?: string | null;
  related_entity_id?: string | number | null;
}

export interface TCRisk {
  id: string;
  severity: 'high' | 'medium' | 'low';
  title: string;
  description: string;
  reason: string;
  suggested_action: string;
  signal: string;
  related_entity_type?: string | null;
  related_entity_id?: string | number | null;
}

export interface TCRecommendation {
  id: string;
  title: string;
  description: string;
  priority: 'high' | 'medium' | 'low';
  action_kind: TCActionKind;
  suggested_prompt: string;
  source: string;
  auto_action_eligible: boolean;
  external_requires_approval: boolean;
  related_entity_type?: string | null;
  related_entity_id?: string | number | null;
}

export interface TCCommunicationDraftNeed {
  id: string;
  audience: string;
  channel: string;
  subject: string;
  body: string;
  reason: string;
  requires_approval: boolean;
}

export interface TCQuickAction {
  id: string;
  label: string;
  kind: TCQuickActionKind;
  route?: string | null;
  prompt?: string | null;
  task_id?: number | null;
  metadata: Record<string, unknown>;
}

export interface DealHealthSnapshot {
  status: TCHealthStatus;
  label: string;
  summary: string;
  reasons: string[];
  top_risks: string[];
  next_deadline?: string | null;
  missing_item_count: number;
  stale_activity: boolean;
}

export interface LeadTransactionCoordinatorResponse {
  type: 'transaction_coordinator';
  lead_id: number;
  active: boolean;
  activation_reasons: string[];
  health: DealHealthSnapshot;
  document_coverage: TCDocumentCoverage;
  obligations: TCObligation[];
  risks: TCRisk[];
  missing_items: TCMissingItem[];
  next_actions: TCRecommendation[];
  communication_draft_needs: TCCommunicationDraftNeed[];
  quick_actions: TCQuickAction[];
  timeline: Array<Record<string, unknown>>;
  documents: Array<Record<string, unknown>>;
  generated_at: string;
}

export interface TCDashboardRow {
  lead_id: number;
  lead_name: string;
  stage: string;
  health_status: TCHealthStatus;
  health_label: string;
  top_risk?: string | null;
  missing_item_count: number;
  next_deadline?: string | null;
  deadline_status?: string | null;
  coverage_status: TCConceptStatus;
  stale_activity: boolean;
  quick_actions: TCQuickAction[];
}

export interface TCDashboardSummary {
  active_deals: number;
  at_risk_deals: number;
  missing_doc_alerts: number;
  overdue_coordination_tasks: number;
  deadlines_due_this_week: number;
}

export interface TCMissingCoverageGroup {
  concept: string;
  label: string;
  count: number;
  lead_ids: number[];
  lead_names: string[];
}

export interface TCRecentUpdate {
  id: string;
  lead_id: number;
  lead_name: string;
  title: string;
  description: string;
  update_type: string;
  timestamp?: string | null;
}

export interface TCDashboardFilter {
  id: string;
  label: string;
  count: number;
}

export interface TransactionsSummaryResponse {
  type: 'transactions_summary';
  summary: TCDashboardSummary;
  rows: TCDashboardRow[];
  missing_coverage_groups: TCMissingCoverageGroup[];
  upcoming_obligations: Array<Record<string, unknown>>;
  recent_updates: TCRecentUpdate[];
  filters: TCDashboardFilter[];
  generated_at: string;
}

export interface TaskItem {
  id: number;
  title: string;
  due_date: string;
  priority: TaskPriority;
  status: TaskStatus;
  review_state: 'new' | 'reviewed' | 'waiting';
  recurring_rule: 'none' | 'daily' | 'weekly' | 'monthly' | 'sla_followup';
  related_entity_type: 'listing' | 'lead' | 'pipeline';
  related_entity_id?: number | null;
  origin_type?: string | null;
  origin_id?: string | null;
  origin_title?: string | null;
  origin_action_path?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface PipelineItem {
  id: number;
  title: string;
  stage: PipelineStage;
  deal_value: number;
  probability?: number | null;
  confidence_label?: string | null;
  at_risk?: boolean;
  lead_id?: number | null;
  listing_id?: number | null;
  client_name?: string | null;
  next_action?: string | null;
  days_in_stage: number;
  stage_updated_at: string;
  created_at: string;
  updated_at?: string | null;
  recommendations?: Recommendation[];
}

export interface RecentActivityItem {
  id: string;
  type: string;
  title: string;
  description: string;
  created_at: string;
  related_entity_type?: string | null;
  related_entity_id?: number | null;
}

export interface DashboardMetrics {
  active_listings: number;
  new_leads: number;
  pending_deals: number;
  pipeline_value: number;
  tasks_due_today: number;
}

export interface DashboardStats {
  metrics: DashboardMetrics;
  featured_listings: ListingCard[];
  recent_leads: LeadSummary[];
  hot_leads: LeadSummary[];
  due_today_tasks: TaskItem[];
  pipeline_items: PipelineItem[];
  at_risk_deals: PipelineItem[];
  recent_activity: RecentActivityItem[];
  recommendations: Recommendation[];
  notifications: Notification[];
  mls_watch_summaries: MlsWatchSummary[];
  mls_buyer_matches: MlsBuyerMatch[];
  total_listings: number;
  total_leads: number;
  total_investments: number;
  active_listings: number;
  pending_listings: number;
  sold_listings: number;
  total_views: number;
  estimated_revenue: number;
  recent_entries: HistoryEntry[];
  activity_by_day: Array<{ date: string; count: number }>;
  investment_summary: Record<string, unknown>;
}

export interface AssistantMessage {
  role: AssistantRole;
  content: string;
}

export interface AssistantActionCard {
  id: string;
  tool_name: string;
  title: string;
  description: string;
  status: 'completed' | 'pending_confirmation' | 'failed';
  requires_confirmation: boolean;
  route?: string | null;
  entity_type?: string | null;
  entity_id?: string | null;
  result_payload: Record<string, unknown>;
  error_message?: string | null;
  created_at?: string | null;
}

export interface AssistantPageSelectedEntity {
  type: string;
  id?: string | number | null;
  label: string;
  route?: string | null;
  status?: string | null;
  meta?: string[];
}

export interface AssistantPagePanel {
  id: string;
  title: string;
  summary?: string | null;
  items?: string[];
  status?: string | null;
}

export interface AssistantPageContext {
  page_key: string;
  page_title?: string | null;
  page_summary?: string | null;
  selected_entities: AssistantPageSelectedEntity[];
  panels: AssistantPagePanel[];
  visible_actions: string[];
  visible_text: string[];
  route_hints: string[];
}

export interface AssistantContext {
  route?: string | null;
  entity_type?: string | null;
  entity_id?: number | null;
  page_context?: AssistantPageContext | null;
}

export type AgentGoalType =
  | 'handle_lead'
  | 'handle_deal'
  | 'handle_document'
  | 'prepare_showing'
  | 'handle_priorities'
  | 'review_missing_items'
  | 'create_follow_up_plan';

export type AgentRunStatus = 'idle' | 'active' | 'awaiting_approval' | 'completed' | 'failed' | 'stale' | 'canceled';
export type AgentStepType = 'inspect' | 'analyze' | 'tool' | 'approval' | 'summary';
export type AgentStepStatus = 'pending' | 'running' | 'completed' | 'waiting_approval' | 'skipped' | 'failed' | 'canceled';
export type AgentStepRiskLevel = 'low' | 'medium' | 'high';
export type AgentExecutionExpectation = 'auto' | 'approval' | 'manual';
export type AgentDecisionType = 'confirm' | 'edit' | 'skip' | 'cancel' | 'safe_only';

export interface AgentGoal {
  type: AgentGoalType;
  goal: string;
  scope?: string | null;
  source_message?: string | null;
}

export interface AgentPlanStep {
  id: string;
  step_type: AgentStepType;
  title: string;
  description: string;
  status: AgentStepStatus;
  tool_name?: string | null;
  tool_arguments: Record<string, unknown>;
  requires_approval: boolean;
  risk_level?: AgentStepRiskLevel | null;
  step_group?: string | null;
  execution_expectation?: AgentExecutionExpectation | null;
  result_payload: Record<string, unknown>;
  error_message?: string | null;
}

export interface AgentPlan {
  summary: string;
  success_criteria: string[];
  steps: AgentPlanStep[];
}

export interface AgentRunState {
  status: AgentRunStatus;
  current_step_index: number;
  waiting_on?: string | null;
  last_error?: string | null;
}

export interface AgentRunSummary {
  headline: string;
  bullets: string[];
  waiting_for?: string | null;
  title?: string | null;
  completed?: string[];
  auto_actions?: string[];
  pending_approval?: string[];
  insights?: string[];
  next_steps?: string[];
}

export interface AgentRunStep {
  id: string;
  step_index: number;
  step_type: AgentStepType;
  title: string;
  description?: string | null;
  status: AgentStepStatus;
  tool_name?: string | null;
  tool_arguments: Record<string, unknown>;
  result_payload: Record<string, unknown>;
  requires_approval: boolean;
  risk_level?: AgentStepRiskLevel | null;
  step_group?: string | null;
  execution_expectation?: AgentExecutionExpectation | null;
  approval_action_id?: string | null;
  error_message?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  completed_at?: string | null;
}

export interface AgentRun {
  id: string;
  session_id: string;
  status: AgentRunStatus;
  mode: 'manual' | 'assist' | 'auto';
  goal: AgentGoal;
  context: Record<string, unknown>;
  plan: AgentPlan;
  state: AgentRunState;
  steps: AgentRunStep[];
  summary?: AgentRunSummary | null;
  pending_decision: Record<string, unknown>;
  created_at: string;
  updated_at?: string | null;
  completed_at?: string | null;
}

export interface AssistantAttachment {
  id: string;
  kind: 'pdf' | 'image';
  source: string;
  file_name: string;
  original_filename?: string | null;
  content_type: string;
  size_bytes: number;
  url: string;
  caption?: string | null;
  created_at: string;
}

export interface AssistantTranscriptMessage {
  id: string;
  role: AssistantRole;
  content: string;
  provider?: string | null;
  model?: string | null;
  suggested_prompts: string[];
  actions: AssistantActionCard[];
  attachments: AssistantAttachment[];
  agent_run?: AgentRun | null;
  status_text?: string | null;
  created_at: string;
}

export interface AssistantSessionSummary {
  id: string;
  title?: string | null;
  route?: string | null;
  summary?: string | null;
  active_run_id?: string | null;
  active_run_status?: AgentRunStatus | null;
  created_at: string;
  updated_at?: string | null;
}

export interface AssistantSession {
  id: string;
  title?: string | null;
  route?: string | null;
  entity_context: Record<string, unknown> & AssistantContext;
  summary?: string | null;
  active_run_id?: string | null;
  active_run_status?: AgentRunStatus | null;
  created_at: string;
  updated_at?: string | null;
  attachments: AssistantAttachment[];
  messages: AssistantTranscriptMessage[];
}

export interface AssistantPreferencePayload {
  preferred_provider?: string | null;
  preferred_model?: string | null;
  preferred_ollama_model?: string | null;
  assistant_name: string;
  tone_style: string;
  confirm_high_risk_actions: boolean;
  assistant_auto_mode: 'manual' | 'assist' | 'auto';
  learning_enabled: boolean;
}

export interface AssistantLearningInsights {
  learning_enabled: boolean;
  summary: string;
  highlights: string[];
  message_insights: string[];
  priority_insights: string[];
  auto_mode_insights: string[];
  updated_at?: string | null;
  sample_count: number;
}

export interface AssistantProviderStatus {
  selected_provider: string;
  selected_model: string;
  fallback_provider: string;
  providers: Array<{
    id: string;
    label: string;
    configured: boolean;
    healthy: boolean | null;
    selected: boolean;
    model: string;
    capabilities: {
      supports_streaming: boolean;
      supports_json_mode: boolean;
      supports_native_tool_calling: boolean;
    };
  }>;
}

export interface AssistantProviderModels {
  provider: string;
  models: string[];
}

export interface SmsProviderStatus {
  selected_provider: string;
  providers: Array<{
    id: string;
    label: string;
    configured: boolean;
    can_send: boolean;
  }>;
  message: string;
}

export interface LeadAutomationRunSummary {
  processed_leads: number;
  drafts_prepared: number;
  messages_sent: number;
  review_queued: number;
  blocked_sequences: number;
  paused_sequences: number;
  completed_sequences: number;
  auto_send_enabled: boolean;
}

export interface AssistantChatResponse {
  session_id: string;
  reply: string;
  provider: string;
  model: string;
  context_summary?: string | null;
  actions: AssistantActionCard[];
  suggested_prompts: string[];
  attachments: AssistantAttachment[];
  agent_run?: AgentRun | null;
}

export interface AutomationPreferences {
  agent_key: string;
  quiet_hours_enabled: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  escalation_delay_hours: number;
  sla_enabled: boolean;
  recurring_task_generation_enabled: boolean;
  allow_weekend_automation: boolean;
  automation_aggressiveness: AutomationAggressiveness;
  automation_mode: AutomationMode;
  safe_auto_send_enabled: boolean;
  max_unanswered_outbound: number;
  human_review_on_financing: boolean;
  human_review_on_negative_sentiment: boolean;
  stage_sla_hours: Record<string, number>;
  updated_at?: string | null;
}

export interface AutomationAnalytics {
  worker_runs: number;
  escalations: number;
  holds: number;
  sla_tasks_created: number;
  suppressed_recommendations: number;
}

export interface AutomationEvent {
  id: string;
  event_type: string;
  title: string;
  summary: string;
  severity: 'info' | 'warning' | 'critical';
  created_at: string;
  related_entity_type?: string | null;
  related_entity_id?: string | null;
  action_path?: string | null;
  metadata: Record<string, unknown>;
}

export interface AutomationWorkerStatus {
  enabled: boolean;
  interval_seconds: number;
  last_started_at?: string | null;
  last_completed_at?: string | null;
  last_error?: string | null;
  last_sequence_summary?: Record<string, unknown> | null;
}

export interface AutomationProviderSetupStatus {
  shared_webhook_secret_configured: boolean;
  facebook_signature_ready: boolean;
  twilio_signature_ready: boolean;
  twilio_send_ready: boolean;
  auto_send_enabled: boolean;
  docs_path: string;
  endpoints: Record<string, string>;
  cards: Array<{
    id: string;
    label: string;
    status: string;
    checklist: Array<{ label: string; configured: boolean }>;
  }>;
}

export interface LeadAutomationPerformance {
  lead_id: number;
  lead_name: string;
  source: string;
  current_sequence_stage: string;
  sequence_template_id?: string | null;
  sequence_template_name?: string | null;
  automation_enabled: boolean;
  total_messages_attempted: number;
  total_messages_sent: number;
  total_delivery_failures: number;
  reply_detected: boolean;
  sequence_completed: boolean;
  sequence_paused: boolean;
  last_automation_run_at?: string | null;
  next_scheduled_run_at?: string | null;
  last_outcome_summary: string;
  appointment_booked: boolean;
  performance_status: string;
  response_rate: number;
  reply_latency_hours?: number | null;
  message_count_before_reply?: number | null;
  conversion_ready: boolean;
  high_engagement: boolean;
  action_path: string;
  automation_mode: AutomationMode;
  automation_mode_override?: AutomationMode | null;
  review_required_count: number;
  blocked_reason?: string | null;
}

export interface AutomationReviewQueueItem {
  lead_id: number;
  lead_name: string;
  draft_id: string;
  channel: string;
  body_preview: string;
  created_at?: string | null;
  sequence_step?: string | null;
  template?: string | null;
  review_reason: string;
  safety_decision: string;
  action_path: string;
}

export interface PolicyToolConstraints {
  blocked_tools: string[];
  force_confirmation_tools: string[];
}

export interface PolicyPriorityWeights {
  deal: number;
  task: number;
  reply: number;
  document: number;
  appointment: number;
}

export interface PolicyGuardrailThresholds {
  max_unanswered_outbound_cap?: number | null;
  always_review_negative_sentiment: boolean;
  always_review_financing: boolean;
  always_review_templates: string[];
}

export interface PolicyTcWeights {
  missing_purchase_agreement: number;
  document_coverage_not_found: number;
  document_coverage_unclear: number;
  obligation_due_soon: number;
  obligation_overdue: number;
  stale_activity: number;
  communication_requires_approval_penalty: number;
  internal_task_boost: number;
}

export interface PolicyBundlePayload {
  operator_prompt_overlay: string;
  tool_constraints: PolicyToolConstraints;
  priority_weights: PolicyPriorityWeights;
  guardrail_thresholds: PolicyGuardrailThresholds;
  tc_weights: PolicyTcWeights;
  lesson_refs: string[];
}

export interface PolicyLesson {
  id: string;
  lesson_key: string;
  domain: string;
  title: string;
  summary: string;
  approved: boolean;
  created_at?: string | null;
}

export interface PolicyEvalCaseResult {
  id: string;
  track: string;
  case_key: string;
  passed: boolean;
  score: number;
  title: string;
  details: Record<string, unknown>;
  created_at?: string | null;
}

export interface PolicyEvalRun {
  id: string;
  bundle_id: string;
  sampled_via: string;
  status: string;
  overall_score: number;
  passed_hard_gates: boolean;
  result_summary?: string | null;
  metrics_payload: Record<string, unknown>;
  created_at?: string | null;
  completed_at?: string | null;
  case_results: PolicyEvalCaseResult[];
  generated_lessons: PolicyLesson[];
}

export interface AutomationPolicyBundle {
  id: string;
  key: string;
  name: string;
  description?: string | null;
  status: string;
  version: number;
  bundle: PolicyBundlePayload;
  created_by_user_id?: number | null;
  latest_eval_score?: number | null;
  eval_count: number;
  visit_count: number;
  passed_hard_gates: boolean;
  last_eval_run_id?: string | null;
  last_promoted_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  can_promote: boolean;
}

export interface PolicyBundleActivation {
  id: string;
  bundle_id: string;
  bundle_key: string;
  bundle_name: string;
  activated_by_user_id?: number | null;
  replaced_bundle_id?: string | null;
  reason?: string | null;
  activated_at?: string | null;
}

export interface AutomationPolicyActiveBundle {
  bundle: AutomationPolicyBundle;
  approved_lessons: PolicyLesson[];
  activation_history: PolicyBundleActivation[];
  last_eval_run?: PolicyEvalRun | null;
}

export interface AutomationPolicyCandidateList {
  bundles: AutomationPolicyBundle[];
  last_eval_run?: PolicyEvalRun | null;
}

export type TeamRole = 'admin' | 'team_lead' | 'agent';

export interface TeamAgentAutomationSettings {
  inherited: boolean;
  effective_mode: AutomationMode;
  policy_override: Record<string, unknown>;
}

export interface TeamAgent {
  id: number;
  team_id: number;
  name: string;
  email: string;
  role: TeamRole;
  is_active: boolean;
  leads_assigned: number;
  response_time_hours: number;
  reply_rate: number;
  conversion_rate: number;
  appointments_booked: number;
  pipeline_value: number;
  automation_settings: TeamAgentAutomationSettings;
}

export interface TeamPolicy {
  team_id: number;
  name: string;
  allowed_automation_mode: AutomationMode;
  max_unanswered_messages: number;
  allowed_auto_send_message_types: string[];
  require_approval_for_all_auto_send: boolean;
  require_approval_for_risky_messages: boolean;
  allowed_send_window_start: string;
  allowed_send_window_end: string;
  frequency_limit_per_day: number;
  sequence_limit_per_lead: number;
  enforce_opt_out_handling: boolean;
  restricted_keywords: string[];
  allow_agent_override: boolean;
  safe_auto_send_enabled: boolean;
  updated_at?: string | null;
}

export interface TeamSequence {
  id: string;
  template_id: string;
  name: string;
  description?: string | null;
  enforced: boolean;
  assignment_rule?: string | null;
  default_channel: 'email' | 'text';
  default_tone: 'professional' | 'friendly' | 'urgent' | 'luxury';
  pause_on_reply: boolean;
  stages: Array<{ label?: string; delay_hours?: number }>;
}

export interface BrokerApprovalQueueItem {
  id: string;
  lead_id: number;
  lead_name: string;
  assigned_agent_name?: string | null;
  assigned_agent_id?: number | null;
  draft_id: string;
  status: string;
  priority: string;
  review_reason: string;
  message_preview: string;
  created_at?: string | null;
  action_path: string;
}

export interface LeadOwnershipItem {
  lead_id: number;
  lead_name: string;
  stage: string;
  heat_score: string;
  assigned_agent_id?: number | null;
  assigned_agent_name?: string | null;
  assigned_agent_email?: string | null;
  broker_visibility: string;
  action_path: string;
}

export interface TeamAuditLogEntry {
  id: string;
  team_id: number;
  lead_id?: number | null;
  assigned_agent_id?: number | null;
  event_type: string;
  decision?: string | null;
  summary: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface TeamPerformanceSummary {
  total_leads: number;
  hot_leads: number;
  pending_review: number;
  avg_response_time_hours: number;
  team_reply_rate: number;
  team_conversion_rate: number;
  appointments_booked: number;
  pipeline_value: number;
  automation_sent: number;
  automation_reviewed: number;
}

export interface TeamTrendPoint {
  label: string;
  value: number;
}

export interface TeamControlCenter {
  team_id: number;
  team_name: string;
  acting_as: TeamAgent;
  can_manage_team: boolean;
  performance: TeamPerformanceSummary;
  leaderboard: TeamAgent[];
  policy: TeamPolicy;
  approval_queue: BrokerApprovalQueueItem[];
  lead_ownership: LeadOwnershipItem[];
  sequences: TeamSequence[];
  audit_log: TeamAuditLogEntry[];
  team_trends: TeamTrendPoint[];
}

export type BillingPlanType = 'agent' | 'free' | 'pro' | 'power_agent' | 'team_broker';

export interface BillingPlan {
  plan_type: BillingPlanType;
  label: string;
  description: string;
  price_label: string;
  seat_price_label?: string | null;
  team_plan: boolean;
  features: string[];
  limits: Record<string, number | null>;
  highlighted: boolean;
  current: boolean;
}

export interface BillingUsageMeter {
  metric_key: string;
  label: string;
  used: number;
  limit?: number | null;
  remaining?: number | null;
  percent_used?: number | null;
  status: 'ok' | 'warning' | 'blocked' | 'unlimited';
}

export interface BillingInvoice {
  id: string;
  amount_paid: number;
  currency: string;
  status: string;
  hosted_invoice_url?: string | null;
  invoice_pdf?: string | null;
  created_at?: string | null;
}

export interface BillingFeatureAccess {
  ai_assistant: boolean;
  smart_drafts: boolean;
  reply_suggestions: boolean;
  proactive_assistant: boolean;
  automation_center: boolean;
  automation_execution: boolean;
  sequences: boolean;
  team_control: boolean;
  approvals: boolean;
}

export interface BillingSubscription {
  plan_type: BillingPlanType;
  plan_label: string;
  status: string;
  billing_interval: string;
  seat_count: number;
  next_billing_date?: string | null;
  cancel_at_period_end: boolean;
  stripe_customer_id?: string | null;
  stripe_subscription_id?: string | null;
  stripe_configured: boolean;
  checkout_enabled: boolean;
  portal_enabled: boolean;
}

export interface BillingOverview {
  team_id: number;
  team_name: string;
  subscription: BillingSubscription;
  feature_access: BillingFeatureAccess;
  usage: BillingUsageMeter[];
  plans: BillingPlan[];
  invoices: BillingInvoice[];
}
