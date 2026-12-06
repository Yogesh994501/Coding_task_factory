import React from "react";
import { motion } from "framer-motion";
import { Activity, AlertCircle, Play, Square, Terminal } from "lucide-react";

import { MagnetButton } from "../reactbits/MicroInteractions";
import { SpotlightCard } from "../reactbits/SpotlightAndDock";
import type { AdapterItem, PipelineEvent } from "../../types";

interface PipelineRunnerTabProps {
  adapters: AdapterItem[];
  selectedRepo: string;
  onSelectRepo: (repo: string) => void;
  taskCount: number;
  onChangeTaskCount: (count: number) => void;
  explicitTag: string;
  onChangeExplicitTag: (tag: string) => void;
  providerOverride: string;
  onChangeProviderOverride: (prov: string) => void;
  modelOverride: string;
  onChangeModelOverride: (model: string) => void;
  skipBaseline: boolean;
  onToggleSkipBaseline: (skip: boolean) => void;
  running: boolean;
  lastError: string | null;
  health: Record<string, unknown> | null;
  events: PipelineEvent[];
  onLaunch: () => void;
  onCancel: () => void;
}

export const PipelineRunnerTab: React.FC<PipelineRunnerTabProps> = ({
  adapters,
  selectedRepo,
  onSelectRepo,
  taskCount,
  onChangeTaskCount,
  explicitTag,
  onChangeExplicitTag,
  providerOverride,
  onChangeProviderOverride,
  modelOverride,
  onChangeModelOverride,
  skipBaseline,
  onToggleSkipBaseline,
  running,
  lastError,
  health,
  events,
  onLaunch,
  onCancel,
}) => {
  const repoOptions =
    adapters.length > 0
      ? adapters
      : [
          { repo_slug: "pallets/click", language: "python", repo_url: "", license: "" },
          { repo_slug: "colinhacks/zod", language: "typescript", repo_url: "", license: "" },
          { repo_slug: "open-source-parsers/jsoncpp", language: "cpp", repo_url: "", license: "" },
        ];

  return (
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
              onChange={(e) => onSelectRepo(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-cyan-400 focus:outline-none"
            >
              {repoOptions.map((a) => (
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
              onChange={(e) => onChangeTaskCount(Number(e.target.value))}
              className="w-full accent-cyan-400"
            />
            <div className="mt-1 flex justify-between text-[11px] text-slate-500">
              <span>1 (Smoke Test)</span>
              <span>5 (Full 5-Axis Run)</span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-400">
                Pin Tag / Commit (optional)
              </label>
              <input
                type="text"
                value={explicitTag}
                onChange={(e) => onChangeExplicitTag(e.target.value)}
                placeholder="e.g. 8.5.1"
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-400">
                LLM Provider
              </label>
              <select
                value={providerOverride}
                onChange={(e) => onChangeProviderOverride(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white focus:border-cyan-400 focus:outline-none"
              >
                <option value="">Default (.env)</option>
                <option value="nvidia">nvidia</option>
                <option value="openai">openai</option>
                <option value="anthropic">anthropic</option>
                <option value="gemini">gemini</option>
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-slate-400">
              Model Override (optional)
            </label>
            <input
              type="text"
              value={modelOverride}
              onChange={(e) => onChangeModelOverride(e.target.value)}
              placeholder={String(health?.model ?? "Default configured model")}
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
            />
          </div>

          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={skipBaseline}
              onChange={(e) => onToggleSkipBaseline(e.target.checked)}
              className="rounded border-slate-700 bg-slate-900 accent-cyan-400"
            />
            Skip full baseline test suite (fast re-run)
          </label>

          <div className="flex gap-2">
            <MagnetButton
              onClick={onLaunch}
              disabled={running}
              className="flex-1 justify-center"
            >
              <Play className="h-4 w-4" />
              {running ? "Pipeline Running..." : "Launch Task Factory"}
            </MagnetButton>
            {running && (
              <MagnetButton variant="secondary" onClick={onCancel}>
                <Square className="h-3.5 w-3.5 text-rose-400" />
                Cancel
              </MagnetButton>
            )}
          </div>

          {lastError && (
            <div className="flex items-start gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <span className="break-words">{lastError}</span>
            </div>
          )}

          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3 text-xs text-slate-400">
            <div>Provider: <span className="text-slate-200">{String(health?.provider ?? "nvidia")}</span></div>
            <div>Model: <span className="text-slate-200">{String(health?.model ?? "configured via .env")}</span></div>
            <div>Docker: <span className="text-slate-200">{health?.docker_available ? "Connected" : "Fallback / Local"}</span></div>
          </div>
        </div>
      </SpotlightCard>

      <SpotlightCard className="p-6 lg:col-span-2">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            <Activity className="h-4 w-4 text-emerald-400" />
            Live Execution Stream (SSE)
          </h2>
          {running && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
              Streaming
            </span>
          )}
        </div>
        <div className="h-80 overflow-y-auto rounded-xl border border-slate-800 bg-black/60 p-4 font-mono text-xs text-slate-300">
          {events.length === 0 ? (
            <div className="text-slate-500">
              Waiting for pipeline trigger... Or run CLI:{" "}
              <code className="text-cyan-300">python -m factory.cli run --repo pallets/click --count 5</code>
            </div>
          ) : (
            events.map((ev, i) => (
              <div key={ev.seq ?? i} className="mb-1.5">
                <span className="text-cyan-400">[{ev.stage}]</span>{" "}
                <span className="text-slate-300">{JSON.stringify(ev.payload)}</span>
              </div>
            ))
          )}
        </div>
      </SpotlightCard>
    </motion.div>
  );
};
