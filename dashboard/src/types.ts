export interface AdapterItem {
  repo_slug: string;
  repo_url: string;
  language: string;
  license: string;
}

export interface TaskListItem {
  slug: string;
  name: string;
  description: string;
  variation_axis: string;
  variation_axis_name: string;
  difficulty: string;
  base_commit: string;
  base_tag: string;
  repo_slug: string;
}

export interface TaskDetail {
  slug: string;
  task_toml: string;
  instruction_md: string;
  dockerfile: string;
  patch_diff: string;
  solve_sh: string;
  tests: Record<string, string>;
}

export interface MutantResult {
  mutant_id: string;
  mutation_type: string;
  description: string;
  reward: number | null;
  killed: boolean;
}

export interface TaskEvidence {
  task_slug: string;
  title: string;
  axis_id: string;
  axis_name: string;
  difficulty: string;
  harbor_lint_passed: boolean;
  execution_backend: string;
  docker_available: boolean;
  nop_reward: number | null;
  oracle_reward: number | null;
  regression_passed: number;
  regression_total: number;
  feature_passed: number;
  feature_total: number;
  mutation_killed: number;
  mutation_total: number;
  mutation_kill_rate: number;
  attempts_used: number;
  duration_sec: number;
  status: string;
  attempts: Array<{
    attempt_number: number;
    mutation_results: MutantResult[];
  }>;
}

export interface ValidationSummary {
  generated_at: string;
  repo_slug: string;
  repo_url: string;
  base_tag: string;
  base_commit: string;
  harbor_version: string;
  docker_available: boolean;
  llm_provider: string;
  llm_model: string;
  requested_count: number;
  validated_count: number;
  rejected_attempts_count: number;
  tasks: TaskEvidence[];
}

export interface RejectedRecord {
  task_slug: string;
  axis_id: string;
  attempt_number: number;
  stage: string;
  reasons: string[];
  timestamp: string;
  repair_action_taken: string;
}

export interface PipelineEvent {
  seq?: number;
  timestamp?: string;
  stage: string;
  payload: Record<string, unknown>;
}

export interface RunStatusResponse {
  running: boolean;
  run_id: string | null;
  repo: string | null;
  started_at: string | null;
  cancel_requested: boolean;
  last_error: string | null;
  events: PipelineEvent[];
}

export interface RunPipelinePayload {
  repo: string;
  count: number;
  tag?: string | null;
  provider?: string | null;
  model?: string | null;
  skip_baseline_suite: boolean;
}

export type DashboardTab = "overview" | "runner" | "inspector" | "evidence";
export type InspectorFileTab = "instruction" | "task_toml" | "patch" | "dockerfile" | "tests";
