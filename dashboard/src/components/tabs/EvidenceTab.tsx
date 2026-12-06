import React, { useState } from "react";
import { motion } from "framer-motion";
import { ChevronDown, ChevronRight } from "lucide-react";

import { SpotlightCard } from "../reactbits/SpotlightAndDock";
import type { RejectedRecord, ValidationSummary } from "../../types";

interface EvidenceTabProps {
  summary: ValidationSummary | null;
  rejected: RejectedRecord[];
}

export const EvidenceTab: React.FC<EvidenceTabProps> = ({ summary, rejected }) => {
  const [expandedSlug, setExpandedSlug] = useState<string | null>(null);

  return (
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
              <th className="py-2 pr-3" />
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
            {(summary?.tasks ?? []).map((t) => {
              const isOpen = expandedSlug === t.task_slug;
              const latestAttempt = t.attempts?.[t.attempts.length - 1];
              const mutants = latestAttempt?.mutation_results ?? [];
              return (
                <React.Fragment key={t.task_slug}>
                  <tr
                    onClick={() => setExpandedSlug(isOpen ? null : t.task_slug)}
                    className="cursor-pointer text-slate-200 hover:bg-slate-900/50"
                  >
                    <td className="py-3 pr-2 text-slate-500">
                      {isOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                    </td>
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
                  {isOpen && mutants.length > 0 && (
                    <tr className="bg-slate-950/60">
                      <td colSpan={10} className="px-6 py-3">
                        <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                          Mutant Drill-Down (Attempt {latestAttempt.attempt_number})
                        </div>
                        <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
                          {mutants.map((m) => (
                            <div
                              key={m.mutant_id}
                              className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 text-[11px]"
                            >
                              <div className="flex items-center justify-between font-mono">
                                <span className="text-cyan-300">{m.mutant_id}</span>
                                <span className={m.killed ? "text-emerald-400" : "text-rose-400"}>
                                  {m.killed ? "KILLED" : "SURVIVED"} (reward={m.reward})
                                </span>
                              </div>
                              <div className="mt-1 text-slate-400">{m.description}</div>
                            </div>
                          ))}
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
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
  );
};
