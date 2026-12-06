import React, { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { Check, Copy, FileCode2, Search } from "lucide-react";

import { SpotlightCard } from "../reactbits/SpotlightAndDock";
import type { InspectorFileTab, TaskDetail, TaskListItem } from "../../types";

interface TaskInspectorTabProps {
  tasks: TaskListItem[];
  selectedSlug: string;
  onSelectSlug: (slug: string) => void;
  taskDetail: TaskDetail | null;
  loadingDetail: boolean;
  fileTab: InspectorFileTab;
  onSelectFileTab: (tab: InspectorFileTab) => void;
}

const FILE_TABS: InspectorFileTab[] = ["instruction", "task_toml", "patch", "dockerfile", "tests"];

function renderColorizedDiff(diffText: string): React.ReactNode {
  return diffText.split("\n").map((line, idx) => {
    let cls = "text-slate-300";
    if (line.startsWith("+") && !line.startsWith("+++")) {
      cls = "bg-emerald-500/10 text-emerald-300";
    } else if (line.startsWith("-") && !line.startsWith("---")) {
      cls = "bg-rose-500/10 text-rose-300";
    } else if (line.startsWith("@@")) {
      cls = "bg-cyan-500/10 text-cyan-300";
    } else if (line.startsWith("diff --git") || line.startsWith("---") || line.startsWith("+++")) {
      cls = "font-semibold text-indigo-300";
    }
    return (
      <div key={idx} className={`whitespace-pre px-1 ${cls}`}>
        {line || " "}
      </div>
    );
  });
}

export const TaskInspectorTab: React.FC<TaskInspectorTabProps> = ({
  tasks,
  selectedSlug,
  onSelectSlug,
  taskDetail,
  loadingDetail,
  fileTab,
  onSelectFileTab,
}) => {
  const [query, setQuery] = useState("");
  const [copied, setCopied] = useState(false);

  const filteredTasks = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return tasks;
    return tasks.filter(
      (t) =>
        t.slug.toLowerCase().includes(q) ||
        t.variation_axis.toLowerCase().includes(q) ||
        t.description.toLowerCase().includes(q)
    );
  }, [tasks, query]);

  const rawText = useMemo(() => {
    if (!taskDetail) return "";
    if (fileTab === "instruction") return taskDetail.instruction_md;
    if (fileTab === "task_toml") return taskDetail.task_toml;
    if (fileTab === "patch") return taskDetail.patch_diff;
    if (fileTab === "dockerfile") return taskDetail.dockerfile;
    return Object.entries(taskDetail.tests)
      .map(([name, content]) => `=== tests/${name} ===\n${content}`)
      .join("\n\n");
  }, [taskDetail, fileTab]);

  const handleCopy = async () => {
    if (!rawText) return;
    try {
      await navigator.clipboard.writeText(rawText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard unavailable in insecure contexts
    }
  };

  return (
    <motion.div
      key="inspector"
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -10 }}
      className="grid grid-cols-1 gap-6 lg:grid-cols-4"
    >
      <SpotlightCard className="p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Packaged Tasks ({filteredTasks.length})
          </h3>
        </div>
        <div className="relative mb-3">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter tasks..."
            className="w-full rounded-lg border border-slate-800 bg-slate-900/80 py-1.5 pl-8 pr-2.5 text-xs text-slate-200 placeholder-slate-500 focus:border-cyan-500/50 focus:outline-none"
          />
        </div>
        <div className="space-y-2">
          {filteredTasks.map((t) => (
            <button
              key={t.slug}
              onClick={() => onSelectSlug(t.slug)}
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
          <div className="flex flex-wrap items-center gap-1.5">
            {FILE_TABS.map((tab) => (
              <button
                key={tab}
                onClick={() => onSelectFileTab(tab)}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                  fileTab === tab
                    ? "bg-cyan-500/20 text-cyan-200"
                    : "bg-slate-900 text-slate-400 hover:text-slate-200"
                }`}
              >
                {tab}
              </button>
            ))}
            <button
              onClick={handleCopy}
              disabled={!rawText}
              title="Copy file content"
              className="ml-1 inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-300 hover:border-cyan-500/50 hover:text-white disabled:opacity-40"
            >
              {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
        </div>

        <div className="max-h-[540px] overflow-auto rounded-xl border border-slate-800 bg-black/60 p-4 font-mono text-xs leading-relaxed text-slate-200">
          {loadingDetail ? (
            <div className="text-slate-400">Loading task artifacts...</div>
          ) : !taskDetail ? (
            <div className="text-slate-500">No task selected.</div>
          ) : fileTab === "patch" ? (
            renderColorizedDiff(rawText)
          ) : (
            <pre className="whitespace-pre-wrap break-words">{rawText}</pre>
          )}
        </div>
      </SpotlightCard>
    </motion.div>
  );
};
