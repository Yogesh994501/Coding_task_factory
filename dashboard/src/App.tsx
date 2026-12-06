import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  Box,
  CheckCircle2,
  Code2,
  Cpu,
  FileCode2,
  FlaskConical,
  GitBranch,
  Layers,
  Play,
  RefreshCw,
  ShieldCheck,
  Terminal,
} from "lucide-react";

import { AuroraGridBackground } from "./components/reactbits/AuroraGridBackground";
import {
  BlurText,
  CountUp,
  DecryptedText,
  FadeContent,
  ShinyText,
} from "./components/reactbits/TextAndMotion";
import {
  ClickSparkWrapper,
  MagnetButton,
} from "./components/reactbits/MicroInteractions";
import {
  DockNav,
  SpotlightCard,
} from "./components/reactbits/SpotlightAndDock";

interface AdapterItem {
  repo_slug: string;
  repo_url: string;
  language: string;
  license: string;
}

interface TaskListItem {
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

interface TaskDetail {
  slug: string;
  task_toml: string;
  instruction_md: string;
  dockerfile: string;
  patch_diff: string;
  solve_sh: string;
  tests: Record<string, string>;
}

interface MutantResult {
  mutant_id: string;
  mutation_type: string;
  description: string;
  reward: number | null;
  killed: boolean;
}

interface TaskEvidence {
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

interface ValidationSummary {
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

interface RejectedRecord {
  task_slug: string;
  axis_id: string;
  attempt_number: number;
  stage: string;
  reasons: string[];
  timestamp: string;
  repair_action_taken: string;
}

const PIPELINE_STAGES = [
  "1. Repo Indexer",
  "2. Ideator & Diversity Gate",
  "3. Spec & Contract Writer",
  "4a. Solution Generator",
  "4b. Isolated Test Gen",
  "5. Harbor v0.25 Packager",
  "6. Validator & Mutator",
  "7. Evidence Exporter",
];

export default function App() {
  const [activeTab, setActiveTab] = useState<"overview" | "runner" | "inspector" | "evidence">("overview");
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [adapters, setAdapters] = useState<AdapterItem[]>([]);
  const [tasks, setTasks] = useState<TaskListItem[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [taskDetail, setTaskDetail] = useState<TaskDetail | null>(null);
  const [fileTab, setFileTab] = useState<"instruction" | "task_toml" | "patch" | "dockerfile" | "tests">("instruction");
  const [summary, setSummary] = useState<ValidationSummary | null>(null);
  const [rejected, setRejected] = useState<RejectedRecord[]>([]);

  // Runner state
  const [selectedRepo, setSelectedRepo] = useState("pallets/click");
  const [taskCount, setTaskCount] = useState(5);
  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState<Array<{ stage: string; payload: Record<string, unknown> }>>([]);

  const refreshData = async () => {
    try {
      const [hRes, aRes, tRes, sRes, rRes] = await Promise.all([
        fetch("/api/health").then((r) => r.json()),
        fetch("/api/adapters").then((r) => r.json()),
        fetch("/api/tasks").then((r) => r.json()),
        fetch("/api/summary").then((r) => r.json()),
        fetch("/api/rejected").then((r) => r.json()),
      ]);
      setHealth(hRes);
      setAdapters(aRes);
      setTasks(tRes);
      if (tRes.length > 0 && !selectedSlug) {
        setSelectedSlug(tRes[0].slug);
      }
      if (sRes.exists) setSummary(sRes.summary);
      setRejected(rRes);
    } catch {
      // Backend might not be started during standalone frontend preview
    }
  };

  useEffect(() => {
    refreshData();
  }, []);

  useEffect(() => {
    if (!selectedSlug) return;
    fetch(`/api/tasks/${selectedSlug}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setTaskDetail(d))
      .catch(() => {});
  }, [selectedSlug]);

  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(async () => {
      try {
        const res = await fetch("/api/run/status").then((r) => r.json());
        setEvents(res.events || []);
        if (!res.running) {
          setRunning(false);
          refreshData();
        }
      } catch {
        setRunning(false);
      }
    }, 1500);
    return () => window.clearInterval(id);
  }, [running]);

  const handleLaunch = async () => {
    try {
      const res = await fetch("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ repo: selectedRepo, count: taskCount }),
      });
      if (res.ok) {
        setRunning(true);
        setActiveTab("runner");
      }
    } catch {
      // ignore
    }
  };

  const avgKillRate =
    summary && summary.tasks.length > 0
      ? Math.round(
          (summary.tasks.reduce((acc, t) => acc + t.mutation_kill_rate, 0) / summary.tasks.length) * 100
        )
      : 0;

  return (
    <ClickSparkWrapper>
      <AuroraGridBackground />
      <div className="relative z-10 mx-auto max-w-7xl px-4 pb-24 pt-8 sm:px-6 lg:px-8">
        {/* Top Hero Header */}
        <FadeContent className="mb-8 flex flex-col justify-between gap-6 border-b border-slate-800/80 pb-6 md:flex-row md:items-center">
          <div>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-xs font-medium text-cyan-300">
                <Box className="h-3.5 w-3.5" />
                <ShinyText text="HARBOR v0.25.0 COMPLIANT" />
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-300">
                <ShieldCheck className="h-3.5 w-3.5" />
                Zero-Leakage Isolation
              </span>
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              <BlurText text="Innodata Track 1: Coding Task Factory" />
            </h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-400">
              Automated multi-stage pipeline generating diverse, mutation-verified Harbor feature-development
              benchmarks across{" "}
              <span className="text-cyan-300">pallets/click</span>,{" "}
              <span className="text-indigo-300">colinhacks/zod</span>, and{" "}
              <span className="text-emerald-300">open-source-parsers/jsoncpp</span>.
            </p>
          </div>

          <div className="flex flex-col items-start gap-3 md:items-end">
            <DockNav
              activeId={activeTab}
              onSelect={(id) => setActiveTab(id as typeof activeTab)}
              items={[
                { id: "overview", label: "Overview", icon: <Layers className="h-4 w-4" /> },
                { id: "runner", label: "Pipeline", icon: <Play className="h-4 w-4" /> },
                { id: "inspector", label: "Inspector", icon: <Code2 className="h-4 w-4" /> },
                { id: "evidence", label: "Evidence", icon: <FlaskConical className="h-4 w-4" /> },
              ]}
            />
            {summary && (
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <GitBranch className="h-3.5 w-3.5 text-cyan-400" />
                <span>{summary.repo_slug} @ {summary.base_tag}</span>
                <code className="rounded bg-slate-900/90 px-2 py-0.5 font-mono text-[11px] text-cyan-300">
                  <DecryptedText text={summary.base_commit.slice(0, 12)} />
                </code>
              </div>
            )}
          </div>
        </FadeContent>

        {/* KPI Row */}
        <div className="mb-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <SpotlightCard className="p-5">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Validated Tasks</span>
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-2 text-3xl font-bold text-white">
              <CountUp to={summary?.validated_count ?? tasks.length} />
              <span className="ml-1 text-base font-normal text-slate-500">
                / {summary?.requested_count ?? 5}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">NOP=0.0 & Oracle=1.0 verified</p>
          </SpotlightCard>

          <SpotlightCard className="p-5" spotlightColor="rgba(99, 102, 241, 0.18)">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Mutation Kill Rate</span>
              <FlaskConical className="h-4 w-4 text-indigo-400" />
            </div>
            <div className="mt-2 text-3xl font-bold text-white">
              <CountUp to={avgKillRate} suffix="%" />
            </div>
            <p className="mt-1 text-xs text-slate-500">AST & semantic mutants caught</p>
          </SpotlightCard>

          <SpotlightCard className="p-5" spotlightColor="rgba(16, 185, 129, 0.18)">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Behavioral Axes</span>
              <Cpu className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="mt-2 text-3xl font-bold text-white">
              <CountUp to={new Set(tasks.map((t) => t.variation_axis)).size || 5} />
              <span className="ml-1 text-base font-normal text-slate-500">distinct</span>
            </div>
            <p className="mt-1 text-xs text-slate-500">Diversity gate enforced</p>
          </SpotlightCard>

          <SpotlightCard className="p-5" spotlightColor="rgba(245, 158, 11, 0.18)">
            <div className="flex items-center justify-between text-xs text-slate-400">
              <span>Rejected / Repaired</span>
              <AlertTriangle className="h-4 w-4 text-amber-400" />
            </div>
            <div className="mt-2 text-3xl font-bold text-white">
              <CountUp to={rejected.length} />
            </div>
            <p className="mt-1 text-xs text-slate-500">Auto-repair loop evidence</p>
          </SpotlightCard>
        </div>

        {/* Tab Views */}
        <AnimatePresence mode="wait">
          {activeTab === "overview" && (
            <motion.div
              key="overview"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className="space-y-6"
            >
              {/* Pipeline Architecture Ribbon */}
              <SpotlightCard className="p-6">
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="text-sm font-semibold uppercase tracking-wider text-cyan-300">
                    7-Stage Zero-Leakage Factory Architecture
                  </h2>
                  <MagnetButton variant="secondary" onClick={refreshData}>
                    <RefreshCw className="h-3.5 w-3.5" />
                    Refresh State
                  </MagnetButton>
                </div>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
                  {PIPELINE_STAGES.map((label) => (
                    <div
                      key={label}
                      className="rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-2.5 text-center text-xs font-medium text-slate-200"
                    >
                      {label}
                    </div>
                  ))}
                </div>
              </SpotlightCard>

              {/* Generated Task Cards */}
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
                {tasks.map((task, idx) => {
                  const ev = summary?.tasks.find((e) => e.task_slug === task.slug);
                  return (
                    <FadeContent key={task.slug} delay={idx * 0.05}>
                      <SpotlightCard
                        className="flex h-full cursor-pointer flex-col justify-between p-5"
                        onClick={() => {
                          setSelectedSlug(task.slug);
                          setActiveTab("inspector");
                        }}
                      >
                        <div>
                          <div className="mb-2 flex items-center justify-between gap-2">
                            <span className="rounded-md bg-cyan-500/15 px-2 py-0.5 text-[11px] font-medium text-cyan-300">
                              {task.variation_axis}
                            </span>
                            <span className="rounded-md border border-slate-700 px-2 py-0.5 text-[11px] text-slate-300">
                              {task.difficulty || "medium"}
                            </span>
                          </div>
                          <h3 className="text-base font-semibold text-white">{task.slug}</h3>
                          <p className="mt-1.5 line-clamp-3 text-xs text-slate-400">
                            {task.description}
                          </p>
                        </div>

                        <div className="mt-4 flex items-center justify-between border-t border-slate-800/80 pt-3 text-xs">
                          <span className="font-mono text-slate-400">
                            NOP {ev?.nop_reward ?? "—"} / ORA {ev?.oracle_reward ?? "—"}
                          </span>
                          <span
                            className={`font-semibold ${
                              ev?.status === "VALIDATED" ? "text-emerald-400" : "text-amber-400"
                            }`}
                          >
                            {ev?.status ?? "PACKAGED"}
                          </span>
                        </div>
                      </SpotlightCard>
                    </FadeContent>
                  );
                })}
              </div>
            </motion.div>
          )}

          {activeTab === "runner" && (
            <motion.div
              key="runner"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className="grid grid-cols-1 gap-6 lg:grid-cols-3"
            >
              <SpotlightCard className="p-6">
                <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-white">
                  <Terminal className="h-4 w-4 text-cyan-400" />
                  Pipeline Controls
                </h2>
                <div className="space-y-4">
                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-300">
                      Target Repository Adapter
                    </label>
                    <select
                      value={selectedRepo}
                      onChange={(e) => setSelectedRepo(e.target.value)}
                      className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-cyan-400 focus:outline-none"
                    >
                      {(adapters.length > 0
                        ? adapters
                        : [
                            { repo_slug: "pallets/click", language: "python" },
                            { repo_slug: "colinhacks/zod", language: "typescript" },
                            { repo_slug: "open-source-parsers/jsoncpp", language: "cpp" },
                          ]
                      ).map((a) => (
                        <option key={a.repo_slug} value={a.repo_slug}>
                          {a.repo_slug} ({a.language})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="mb-1.5 block text-xs font-medium text-slate-300">
                      Task Count ({taskCount})
                    </label>
                    <input
                      type="range"
                      min={1}
                      max={5}
                      value={taskCount}
                      onChange={(e) => setTaskCount(Number(e.target.value))}
                      className="w-full accent-cyan-400"
                    />
                    <div className="mt-1 flex justify-between text-[11px] text-slate-500">
                      <span>1 (Smoke Test)</span>
                      <span>5 (Full 5-Axis Run)</span>
                    </div>
                  </div>

                  <MagnetButton
                    onClick={handleLaunch}
                    disabled={running}
                    className="w-full justify-center"
                  >
                    <Play className="h-4 w-4" />
                    {running ? "Pipeline Running..." : "Launch Task Factory"}
                  </MagnetButton>

                  <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-xs text-slate-400">
                    <div>Provider: <span className="text-slate-200">{String(health?.provider ?? "nvidia")}</span></div>
                    <div>Model: <span className="text-slate-200">{String(health?.model ?? "configured via .env")}</span></div>
                    <div>Docker: <span className="text-slate-200">{health?.docker_available ? "Connected" : "Fallback / Local"}</span></div>
                  </div>
                </div>
              </SpotlightCard>

              <SpotlightCard className="p-6 lg:col-span-2">
                <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-white">
                  <Activity className="h-4 w-4 text-emerald-400" />
                  Live Execution Stream
                </h2>
                <div className="h-80 overflow-y-auto rounded-xl border border-slate-800 bg-black/60 p-4 font-mono text-xs text-slate-300">
                  {events.length === 0 ? (
                    <div className="text-slate-500">
                      Waiting for pipeline trigger... Or run CLI:{" "}
                      <code className="text-cyan-300">python -m factory.cli run --repo pallets/click --count 5</code>
                    </div>
                  ) : (
                    events.map((ev, i) => (
                      <div key={i} className="mb-1.5">
                        <span className="text-cyan-400">[{ev.stage}]</span>{" "}
                        <span className="text-slate-300">{JSON.stringify(ev.payload)}</span>
                      </div>
                    ))
                  )}
                </div>
              </SpotlightCard>
            </motion.div>
          )}

          {activeTab === "inspector" && (
            <motion.div
              key="inspector"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className="grid grid-cols-1 gap-6 lg:grid-cols-4"
            >
              <SpotlightCard className="p-4">
                <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Packaged Tasks ({tasks.length})
                </h3>
                <div className="space-y-2">
                  {tasks.map((t) => (
                    <button
                      key={t.slug}
                      onClick={() => setSelectedSlug(t.slug)}
                      className={`w-full rounded-xl px-3 py-2.5 text-left text-xs transition-colors ${
                        selectedSlug === t.slug
                          ? "border border-cyan-500/40 bg-cyan-500/15 text-cyan-200"
                          : "border border-transparent bg-slate-900/50 text-slate-300 hover:bg-slate-800/70"
                      }`}
                    >
                      <div className="font-semibold">{t.slug}</div>
                      <div className="mt-0.5 truncate text-[11px] text-slate-400">{t.variation_axis}</div>
                    </button>
                  ))}
                </div>
              </SpotlightCard>

              <SpotlightCard className="p-5 lg:col-span-3">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                  <div className="flex items-center gap-2 text-sm font-semibold text-white">
                    <FileCode2 className="h-4 w-4 text-cyan-400" />
                    {selectedSlug || "Select a task"}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {(["instruction", "task_toml", "patch", "dockerfile", "tests"] as const).map((tab) => (
                      <button
                        key={tab}
                        onClick={() => setFileTab(tab)}
                        className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                          fileTab === tab
                            ? "bg-cyan-500/20 text-cyan-200"
                            : "bg-slate-900 text-slate-400 hover:text-slate-200"
                        }`}
                      >
                        {tab}
                      </button>
                    ))}
                  </div>
                </div>

                <pre className="max-h-[540px] overflow-auto rounded-xl border border-slate-800 bg-black/60 p-4 font-mono text-xs leading-relaxed text-slate-200">
                  {!taskDetail
                    ? "No task selected."
                    : fileTab === "instruction"
                    ? taskDetail.instruction_md
                    : fileTab === "task_toml"
                    ? taskDetail.task_toml
                    : fileTab === "patch"
                    ? taskDetail.patch_diff
                    : fileTab === "dockerfile"
                    ? taskDetail.dockerfile
                    : Object.entries(taskDetail.tests)
                        .map(([name, content]) => `=== tests/${name} ===\n${content}`)
                        .join("\n\n")}
                </pre>
              </SpotlightCard>
            </motion.div>
          )}

          {activeTab === "evidence" && (
            <motion.div
              key="evidence"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className="space-y-6"
            >
              <SpotlightCard className="overflow-x-auto p-6">
                <h2 className="mb-4 text-base font-semibold text-white">
                  Harbor Validation & Mutation Matrix
                </h2>
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400">
                      <th className="py-2 pr-4">Task</th>
                      <th className="py-2 pr-4">Axis</th>
                      <th className="py-2 pr-4">Lint</th>
                      <th className="py-2 pr-4">NOP</th>
                      <th className="py-2 pr-4">Oracle</th>
                      <th className="py-2 pr-4">Regression</th>
                      <th className="py-2 pr-4">Feature</th>
                      <th className="py-2 pr-4">Mutants</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {(summary?.tasks ?? []).map((t) => (
                      <tr key={t.task_slug} className="text-slate-200">
                        <td className="py-3 pr-4 font-mono font-semibold text-cyan-300">{t.task_slug}</td>
                        <td className="py-3 pr-4">{t.axis_id}</td>
                        <td className="py-3 pr-4">{t.harbor_lint_passed ? "PASS" : "FAIL"}</td>
                        <td className="py-3 pr-4 font-mono">{t.nop_reward}</td>
                        <td className="py-3 pr-4 font-mono">{t.oracle_reward}</td>
                        <td className="py-3 pr-4 font-mono">
                          {t.regression_passed}/{t.regression_total}
                        </td>
                        <td className="py-3 pr-4 font-mono">
                          {t.feature_passed}/{t.feature_total}
                        </td>
                        <td className="py-3 pr-4 font-mono">
                          {t.mutation_killed}/{t.mutation_total} ({Math.round(t.mutation_kill_rate * 100)}%)
                        </td>
                        <td className="py-3">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                              t.status === "VALIDATED"
                                ? "bg-emerald-500/20 text-emerald-300"
                                : "bg-red-500/20 text-red-300"
                            }`}
                          >
                            {t.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </SpotlightCard>

              <SpotlightCard className="p-6">
                <h2 className="mb-3 text-base font-semibold text-white">
                  Rejected & Auto-Repaired Attempts Log ({rejected.length})
                </h2>
                {rejected.length === 0 ? (
                  <p className="text-xs text-slate-400">No rejected attempts recorded.</p>
                ) : (
                  <div className="space-y-3">
                    {rejected.map((r, i) => (
                      <div
                        key={i}
                        className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-3 text-xs"
                      >
                        <div className="flex items-center justify-between font-semibold text-amber-200">
                          <span>{r.task_slug} (attempt {r.attempt_number})</span>
                          <span className="font-mono text-[11px]">{r.stage}</span>
                        </div>
                        <div className="mt-1 text-slate-300">{r.reasons.join("; ")}</div>
                        <div className="mt-1 text-cyan-300">Repair: {r.repair_action_taken}</div>
                      </div>
                    ))}
                  </div>
                )}
              </SpotlightCard>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </ClickSparkWrapper>
  );
}
