import axios from "axios";

export const API_BASE_URL =
  import.meta.env.VITE_API_URL ?? "/api";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("socratic_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export interface TokenResponse {
  access_token: string;
  user_id: number;
  name: string;
  email: string;
}

export interface ConceptItem {
  id: number;
  topic_id: number;
  name: string;
  description: string;
  difficulty: string;
  order_index: number;
  level: number;
  est_minutes: number;
  mastery_p_l: number;
  status: string;
  lock_state: "locked" | "open" | "mastered";
}

export interface TopicItem {
  id: number;
  title: string;
  mode: "free" | "guided" | string;
  exam_date?: string | null;
  concepts: ConceptItem[];
}

export interface RoadmapNodeItem {
  id: number;
  name: string;
  description: string;
  difficulty: string;
  level: number;
  order_index: number;
  est_minutes: number;
  mastery_p_l: number;
  status: string;
  lock_state: "locked" | "open" | "mastered";
  prerequisites: number[];
  misconceptions: string[];
}

export interface RoadmapEdgeItem {
  id: number;
  from_concept_id: number;
  to_concept_id: number;
  relation: string;
}

export interface RoadmapData {
  topic_id: number;
  title: string;
  mode: "free" | "guided" | string;
  exam_date?: string | null;
  total_est_minutes: number;
  nodes: RoadmapNodeItem[];
  edges: RoadmapEdgeItem[];
}

export interface CuratedResourceItem {
  id: number;
  concept_id: number;
  title: string;
  url: string;
  domain: string;
  resource_type: string;
  snippet: string;
  relevance_score: number;
  is_done: boolean;
  is_alive: boolean;
  ingested_source_id?: number | null;
  last_checked_at?: string | null;
  created_at: string;
}

export interface AssessmentItem {
  id: number;
  concept_id: number;
  question_text: string;
  raw_text: string;
  confirmed_text?: string | null;
  ocr_confidence: number;
  low_confidence_tokens: string[];
  segmented_answers: { question_num: string; text: string }[];
  status: "pending_review" | "graded";
  grading_result?: {
    is_correct: boolean;
    correctness: number;
    completeness: number;
    feedback: string;
    key_points_missed: string[];
    previous_p_l: number;
    updated_p_l: number;
    status: string;
  } | null;
  created_at: string;
}

export interface CitationItem {
  source_type: string;
  label: string;
  snippet: string;
  source_id?: number;
  title?: string;
  url?: string | null;
  video_id?: string | null;
  start_time?: number | null;
  end_time?: number | null;
  page?: number | null;
  platform_label?: string | null;
}

export interface SourceItem {
  id: number;
  source_type: "youtube" | "pdf" | "notes" | "course_paste";
  title: string;
  url?: string | null;
  platform_label?: string | null;
  topic_id?: number | null;
  status: "pending" | "processing" | "ready" | "failed";
  error_message?: string | null;
  chunk_count: number;
  concepts: string[];
  created_at: string;
}

export interface SourceStatusItem {
  id: number;
  status: "pending" | "processing" | "ready" | "failed";
  error_message?: string | null;
  chunk_count: number;
  topic_id?: number | null;
  concepts: string[];
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  citations: CitationItem[];
  created_at?: string;
}

export interface TutorSessionData {
  session_id: number;
  concept_id: number;
  probe_count: number;
  hint_level: number;
  messages: ChatMessage[];
}

export interface QuizQuestion {
  question_id: number;
  concept_id: number;
  concept_ids?: number[];
  q_type: "mcq" | "typed" | "extension";
  difficulty: string;
  question_text: string;
  options: string[];
  mastery_p_l: number;
}

export interface QuizAnswerResult {
  answer_id: number;
  question_id: number;
  concept_id: number;
  is_correct: boolean;
  correctness: number;
  completeness: number;
  feedback: string;
  key_points_missed: string[];
  previous_p_l: number;
  updated_p_l: number;
  status: string;
  next_difficulty: string;
  misconception_label?: string | null;
  misconception_explanation?: string | null;
  calibration_flag?: string;
}

export interface GapItem {
  concept_id: number;
  concept_name: string;
  topic_id: number;
  p_l: number;
  attempts: number;
  root_cause_concept_id?: number | null;
  root_cause_concept_name?: string | null;
  likely_misconception?: string | null;
  misconception_explanation?: string | null;
  calibration_flag: string;
  recommended_action: string;
}

export interface GapReportData {
  roadmap_id?: number | null;
  weak_concepts: GapItem[];
  calibration_points: {
    concept_id: number;
    concept_name: string;
    self_confidence: number;
    p_l: number;
    flag: string;
  }[];
  overconfident_count: number;
  extension_ready_concepts: string[];
}

export interface PlanTaskItem {
  id: number;
  concept_id: number;
  concept_name: string;
  scheduled_date: string;
  minutes: number;
  task_kind: "learn" | "spaced_review" | "final_revision" | string;
  priority_score: number;
  done: boolean;
}

export interface StudyPlanData {
  id: number;
  topic_id: number;
  topic_title: string;
  exam_date: string;
  daily_minutes: number;
  impossible_deadline: boolean;
  warning_message?: string | null;
  total_scheduled_minutes: number;
  tasks: PlanTaskItem[];
  created_at: string;
}

export interface AnalyticsSummaryData {
  overall_mastery: number;
  mastered_count: number;
  total_concepts: number;
  quiz_accuracy: number;
  total_answers: number;
  study_streak_days: number;
  heatmap: {
    concept_id: number;
    concept_name: string;
    topic_title: string;
    p_l: number;
    attempts: number;
    status: string;
  }[];
  trend_series: {
    concept_id: number;
    concept_name: string;
    points: { step: number; p_l: number; source_event: string; timestamp: string }[];
  }[];
  calibration_scatter: {
    concept_name: string;
    self_confidence: number;
    p_l_pct: number;
    flag: string;
  }[];
}

export interface ReminderItem {
  id: number;
  kind: string;
  subject: string;
  body_preview: string;
  delivery_status: string;
  sent_at: string;
}

export interface MasteryData {
  concept_id: number;
  concept_name: string;
  p_l: number;
  attempts: number;
  status: string;
  recommended_difficulty: string;
  history: { p_l: number; source_event: string; created_at: string }[];
}

export async function streamTutorTurn(
  conceptId: number,
  message: string,
  onDelta: (chunk: string) => void,
  onDone: (meta: { citations: CitationItem[]; probe_count: number; hint_level: number }) => void,
  onError: (errMsg: string) => void
): Promise<void> {
  const token = localStorage.getItem("socratic_token");
  const resp = await fetch(`${API_BASE_URL}/tutor/turn/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ concept_id: conceptId, message, mode: "free" }),
  });

  if (!resp.ok || !resp.body) {
    onError(`Stream failed (HTTP ${resp.status})`);
    return;
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n\n");
    buffer = lines.pop() ?? "";

    for (const block of lines) {
      const line = block.trim();
      if (!line.startsWith("data: ")) continue;
      const data = JSON.parse(line.slice(6));
      if (data.error) {
        onError(data.error);
        return;
      }
      if (data.delta) onDelta(data.delta);
      if (data.done) {
        onDone({
          citations: data.citations ?? [],
          probe_count: data.probe_count ?? 0,
          hint_level: data.hint_level ?? 0,
        });
      }
    }
  }
}
