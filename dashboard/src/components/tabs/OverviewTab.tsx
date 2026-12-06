import React from "react";
import { motion } from "framer-motion";
import { RefreshCw, Sparkles } from "lucide-react";

import { FadeContent } from "../reactbits/TextAndMotion";
import { MagnetButton } from "../reactbits/MicroInteractions";
import {
  AnimatedPipelineTopology,
  RadialAxisCoverage,
  TiltedCard,
} from "../reactbits/OrbitalAndTilted";
import { SpotlightCard } from "../reactbits/SpotlightAndDock";
import type { TaskListItem, ValidationSummary } from "../../types";

interface OverviewTabProps {
  tasks: TaskListItem[];
  summary: ValidationSummary | null;
  onRefresh: () => void;
  onInspectTask: (slug: string) => void;
}

export const OverviewTab: React.FC<OverviewTabProps> = ({
  tasks,
  summary,
  onRefresh,
  onInspectTask,
}) => {
  const axesCoverage =
    summary?.tasks.map((t) => ({
      id: t.axis_id,
      label: t.axis_name || t.axis_id,
      validated: t.status === "VALIDATED",
    })) ??
    tasks.map((t) => ({
      id: t.variation_axis,
      label: t.variation_axis_name || t.variation_axis,
      validated: false,
    }));

  return (
    <motion.div
      key="overview"
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -10 }}
      className="space-y-6"
    >
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <SpotlightCard className="p-6 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-cyan-300">
              <Sparkles className="h-4 w-4" />
              7-Stage Zero-Leakage Factory Topology
            </h2>
            <MagnetButton variant="secondary" onClick={onRefresh}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh State
            </MagnetButton>
          </div>
          <AnimatedPipelineTopology />
        </SpotlightCard>

        <SpotlightCard className="p-6" spotlightColor="rgba(52, 211, 153, 0.16)">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-emerald-300">
            Behavioral Axis Coverage
          </h2>
          <RadialAxisCoverage axes={axesCoverage} />
        </SpotlightCard>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
        {tasks.map((task, idx) => {
          const ev = summary?.tasks.find((e) => e.task_slug === task.slug);
          return (
            <FadeContent key={task.slug} delay={idx * 0.05}>
              <TiltedCard className="h-full">
                <SpotlightCard
                  className="flex h-full cursor-pointer flex-col justify-between p-5"
                  onClick={() => onInspectTask(task.slug)}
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
                      NOP {ev?.nop_reward ?? "—"} / ORA {ev?.oracle_reward ?? "—"} ·{" "}
                      {ev ? `${ev.mutation_killed}/${ev.mutation_total} mut` : "ready"}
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
              </TiltedCard>
            </FadeContent>
          );
        })}
      </div>
    </motion.div>
  );
};
