import React, { useCallback, useEffect, useState } from "react";
import { AnimatePresence } from "framer-motion";
import {
  AlertCircle,
  AlertTriangle,
  Box,
  CheckCircle2,
  Code2,
  Cpu,
  FlaskConical,
  GitBranch,
  Layers,
  Play,
  ShieldCheck,
  X,
} from "lucide-react";

import { AuroraGridBackground } from "./components/reactbits/AuroraGridBackground";
import {
  BlurText,
  CountUp,
  DecryptedText,
  FadeContent,
  ShinyText,
} from "./components/reactbits/TextAndMotion";
import { ClickSparkWrapper } from "./components/reactbits/MicroInteractions";
import { DockNav, SpotlightCard } from "./components/reactbits/SpotlightAndDock";
import { OverviewTab } from "./components/tabs/OverviewTab";
import { PipelineRunnerTab } from "./components/tabs/PipelineRunnerTab";
import { TaskInspectorTab } from "./components/tabs/TaskInspectorTab";
import { EvidenceTab } from "./components/tabs/EvidenceTab";
import { factoryApi } from "./api/client";
import type {
  AdapterItem,
  DashboardTab,
  InspectorFileTab,
  PipelineEvent,
  RejectedRecord,
  TaskDetail,
  TaskListItem,
  ValidationSummary,
} from "./types";

class DashboardErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { error: Error | null }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="m-8 rounded-2xl border border-rose-500/40 bg-rose-950/50 p-6 text-sm text-rose-200">
          <div className="mb-2 font-semibold">Dashboard Render Error</div>
          <pre className="whitespace-pre-wrap text-xs">{this.state.error.message}</pre>
        </div>
      );
    }
    return this.props.children;
  }
}

export default function App() {
  const [activeTab, setActiveTab] = useState<DashboardTab>("overview");
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [adapters, setAdapters] = useState<AdapterItem[]>([]);
  const [tasks, setTasks] = useState<TaskListItem[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [taskDetail, setTaskDetail] = useState<TaskDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [fileTab, setFileTab] = useState<InspectorFileTab>("instruction");
  const [summary, setSummary] = useState<ValidationSummary | null>(null);
  const [rejected, setRejected] = useState<RejectedRecord[]>([]);
  const [apiError, setApiError] = useState<string | null>(null);

  // Runner state
  const [selectedRepo, setSelectedRepo] = useState("pallets/click");
  const [taskCount, setTaskCount] = useState(5);
  const [explicitTag, setExplicitTag] = useState("");
  const [providerOverride, setProviderOverride] = useState("");
  const [modelOverride, setModelOverride] = useState("");
  const [skipBaseline, setSkipBaseline] = useState(false);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [events, setEvents] = useState<PipelineEvent[]>([]);

  const refreshData = useCallback(async () => {
    try {
      const [hRes, aRes, tRes, sRes, rRes] = await Promise.all([
        factoryApi.getHealth(),
        factoryApi.getAdapters(),
        factoryApi.getTasks(),
        factoryApi.getSummary(),
        factoryApi.getRejected(),
      ]);
      setHealth(hRes);
      setAdapters(aRes);
      setTasks(tRes);
      setSelectedSlug((prev) => prev || (tRes.length > 0 ? tRes[0].slug : ""));
      if (sRes.exists && sRes.summary) setSummary(sRes.summary);
      setRejected(rRes);
      setApiError(null);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Failed to reach factory API");
    }
  }, []);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  useEffect(() => {
    if (!selectedSlug) return;
    const controller = new AbortController();
    setLoadingDetail(true);
    factoryApi
      .getTaskDetail(selectedSlug, controller.signal)
      .then((d) => {
        setTaskDetail(d);
        setLoadingDetail(false);
      })
      .catch((err) => {
        if ((err as { name?: string })?.name !== "AbortError") {
          setLoadingDetail(false);
          setApiError(err instanceof Error ? err.message : "Failed to load task detail");
        }
      });
    return () => controller.abort();
  }, [selectedSlug]);

  // Prefer SSE stream during active runs, with automatic status polling fallback
  useEffect(() => {
    if (!running) return;
    let closed = false;
    let pollTimer: number | null = null;

    const startPolling = () => {
      if (pollTimer !== null || closed) return;
      pollTimer = window.setInterval(async () => {
        try {
          const st = await factoryApi.getRunStatus();
          if (closed) return;
          setEvents(st.events || []);
          if (st.last_error) setRunError(st.last_error);
          if (!st.running) {
            setRunning(false);
            refreshData();
          }
        } catch (err) {
          if (!closed) {
            setRunError(err instanceof Error ? err.message : "Run polling failed");
            setRunning(false);
          }
        }
      }, 1500);
    };

    let source: EventSource | null = null;
    if (typeof EventSource !== "undefined") {
      source = new EventSource("/api/run/stream");
      source.addEventListener("pipeline_event", (msg) => {
        try {
          const ev = JSON.parse((msg as MessageEvent).data) as PipelineEvent;
          setEvents((prev) => [...prev.slice(-249), ev]);
        } catch {
          // ignore malformed event frame
        }
      });
      source.addEventListener("status", (msg) => {
        try {
          const st = JSON.parse((msg as MessageEvent).data) as {
            running: boolean;
            last_error: string | null;
          };
          if (st.last_error) setRunError(st.last_error);
          if (!st.running) {
            setRunning(false);
            refreshData();
            source?.close();
          }
        } catch {
          // ignore
        }
      });
      source.onerror = () => {
        source?.close();
        startPolling();
      };
    } else {
      startPolling();
    }

    return () => {
      closed = true;
      source?.close();
      if (pollTimer !== null) window.clearInterval(pollTimer);
    };
  }, [running, refreshData]);

  const handleLaunch = async () => {
    setRunError(null);
    try {
      await factoryApi.startRun({
        repo: selectedRepo,
        count: taskCount,
        tag: explicitTag.trim() || null,
        provider: providerOverride || null,
        model: modelOverride.trim() || null,
        skip_baseline_suite: skipBaseline,
      });
      setEvents([]);
      setRunning(true);
      setActiveTab("runner");
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Failed to start pipeline run");
    }
  };

  const handleCancel = async () => {
    try {
      await factoryApi.cancelRun();
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Cancel request failed");
    }
  };

  const avgKillRate =
    summary && summary.tasks.length > 0
      ? Math.round(
          (summary.tasks.reduce((acc, t) => acc + t.mutation_kill_rate, 0) / summary.tasks.length) *
            100
        )
      : 0;

  return (
    <DashboardErrorBoundary>
      <ClickSparkWrapper>
        <AuroraGridBackground />
        <div className="relative z-10 mx-auto max-w-7xl px-4 pb-24 pt-8 sm:px-6 lg:px-8">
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
                benchmarks across <span className="text-cyan-300">pallets/click</span>,{" "}
                <span className="text-indigo-300">colinhacks/zod</span>, and{" "}
                <span className="text-emerald-300">open-source-parsers/jsoncpp</span>.
              </p>
            </div>

            <div className="flex flex-col items-start gap-3 md:items-end">
              <DockNav
                activeId={activeTab}
                onSelect={(id) => setActiveTab(id as DashboardTab)}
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
                  <span>
                    {summary.repo_slug} @ {summary.base_tag}
                  </span>
                  <code className="rounded bg-slate-900/90 px-2 py-0.5 font-mono text-[11px] text-cyan-300">
                    <DecryptedText text={summary.base_commit.slice(0, 12)} />
                  </code>
                </div>
              )}
            </div>
          </FadeContent>

          {apiError && (
            <div className="mb-6 flex items-center justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
                <span>{apiError}</span>
              </div>
              <button
                onClick={() => setApiError(null)}
                className="text-rose-300 hover:text-white"
                aria-label="Dismiss error"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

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

          <AnimatePresence mode="wait">
            {activeTab === "overview" && (
              <OverviewTab
                tasks={tasks}
                summary={summary}
                onRefresh={refreshData}
                onInspectTask={(slug) => {
                  setSelectedSlug(slug);
                  setActiveTab("inspector");
                }}
              />
            )}

            {activeTab === "runner" && (
              <PipelineRunnerTab
                adapters={adapters}
                selectedRepo={selectedRepo}
                onSelectRepo={setSelectedRepo}
                taskCount={taskCount}
                onChangeTaskCount={setTaskCount}
                explicitTag={explicitTag}
                onChangeExplicitTag={setExplicitTag}
                providerOverride={providerOverride}
                onChangeProviderOverride={setProviderOverride}
                modelOverride={modelOverride}
                onChangeModelOverride={setModelOverride}
                skipBaseline={skipBaseline}
                onToggleSkipBaseline={setSkipBaseline}
                running={running}
                lastError={runError}
                health={health}
                events={events}
                onLaunch={handleLaunch}
                onCancel={handleCancel}
              />
            )}

            {activeTab === "inspector" && (
              <TaskInspectorTab
                tasks={tasks}
                selectedSlug={selectedSlug}
                onSelectSlug={setSelectedSlug}
                taskDetail={taskDetail}
                loadingDetail={loadingDetail}
                fileTab={fileTab}
                onSelectFileTab={setFileTab}
              />
            )}

            {activeTab === "evidence" && <EvidenceTab summary={summary} rejected={rejected} />}
          </AnimatePresence>
        </div>
      </ClickSparkWrapper>
    </DashboardErrorBoundary>
  );
}
