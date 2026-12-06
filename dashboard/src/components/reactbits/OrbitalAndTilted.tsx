import React, { useRef, useState } from "react";
import { motion, useMotionValue, useSpring, useTransform } from "framer-motion";
import { ArrowRight, GitFork, ShieldCheck } from "lucide-react";

/**
 * React Bits Component: TiltedCard — interactive 3D spring perspective tilt on hover.
 */
export const TiltedCard: React.FC<{
  children: React.ReactNode;
  className?: string;
}> = ({ children, className = "" }) => {
  const ref = useRef<HTMLDivElement | null>(null);
  const mx = useMotionValue(0);
  const my = useMotionValue(0);

  const rotateX = useSpring(useTransform(my, [-0.5, 0.5], [5.5, -5.5]), {
    stiffness: 260,
    damping: 22,
  });
  const rotateY = useSpring(useTransform(mx, [-0.5, 0.5], [-5.5, 5.5]), {
    stiffness: 260,
    damping: 22,
  });

  const handleMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = ref.current?.getBoundingClientRect();
    if (!rect) return;
    mx.set((e.clientX - rect.left) / rect.width - 0.5);
    my.set((e.clientY - rect.top) / rect.height - 0.5);
  };

  const reset = () => {
    mx.set(0);
    my.set(0);
  };

  return (
    <motion.div
      ref={ref}
      onMouseMove={handleMove}
      onMouseLeave={reset}
      style={{
        rotateX,
        rotateY,
        transformPerspective: 900,
      }}
      whileHover={{ y: -3 }}
      className={className}
    >
      {children}
    </motion.div>
  );
};

/**
 * Interactive 5-Axis Coverage Telemetry Ring + Signal Flow Stage Diagram.
 */
export const RadialAxisCoverage: React.FC<{
  axes: Array<{ id: string; label: string; validated: boolean }>;
}> = ({ axes }) => {
  const [hovered, setHovered] = useState<string | null>(null);
  const total = Math.max(axes.length, 5);
  const passed = axes.filter((a) => a.validated).length;
  const radius = 50;
  const circumference = 2 * Math.PI * radius;
  const dash = circumference / total;

  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row">
      <div className="relative h-32 w-32 shrink-0">
        <svg viewBox="0 0 128 128" className="h-full w-full -rotate-90">
          <circle
            cx="64"
            cy="64"
            r={radius}
            fill="none"
            stroke="rgba(30, 41, 59, 0.7)"
            strokeWidth="10"
          />
          {axes.map((ax, idx) => {
            const offset = -(idx * dash);
            const active = ax.validated;
            const isHot = hovered === ax.id;
            return (
              <circle
                key={ax.id}
                cx="64"
                cy="64"
                r={radius}
                fill="none"
                stroke={active ? (isHot ? "#67e8f9" : "#34d399") : "#f59e0b"}
                strokeWidth={isHot ? "12" : "10"}
                strokeDasharray={`${dash - 6} ${circumference}`}
                strokeDashoffset={offset}
                strokeLinecap="round"
                className="cursor-pointer transition-all duration-300"
                onMouseEnter={() => setHovered(ax.id)}
                onMouseLeave={() => setHovered(null)}
              />
            );
          })}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-xl font-bold text-white">
            {passed}/{total}
          </span>
          <span className="text-[10px] uppercase tracking-wider text-slate-400">Axes</span>
        </div>
      </div>

      <div className="grid w-full grid-cols-1 gap-1.5 text-xs">
        {axes.map((ax) => (
          <div
            key={ax.id}
            onMouseEnter={() => setHovered(ax.id)}
            onMouseLeave={() => setHovered(null)}
            className={`flex items-center justify-between rounded-lg border px-2.5 py-1.5 transition-colors ${
              hovered === ax.id
                ? "border-cyan-400/50 bg-cyan-500/10 text-cyan-200"
                : "border-slate-800/80 bg-slate-900/40 text-slate-300"
            }`}
          >
            <span className="truncate">{ax.label}</span>
            <span
              className={`ml-2 shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                ax.validated
                  ? "bg-emerald-500/15 text-emerald-300"
                  : "bg-amber-500/15 text-amber-300"
              }`}
            >
              {ax.validated ? "VALID" : "PENDING"}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
};

export const AnimatedPipelineTopology: React.FC = () => {
  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-800/80 bg-slate-950/60 p-4">
      <div className="flex flex-col items-stretch gap-3 lg:flex-row lg:items-center lg:justify-between">
        {[
          { step: "01", title: "Repo Indexer", detail: "Tag + 40-char SHA + AST" },
          { step: "02", title: "Ideator Gate", detail: "5 Axes + Jaccard novelty" },
          { step: "03", title: "Spec Writer", detail: "Clean instruction.md" },
        ].map((item, idx) => (
          <React.Fragment key={item.step}>
            <motion.div
              whileHover={{ y: -2, borderColor: "rgba(34,211,238,0.5)" }}
              className="flex-1 rounded-xl border border-slate-800 bg-slate-900/75 px-3 py-2.5"
            >
              <div className="font-mono text-[10px] font-bold text-cyan-400">STAGE {item.step}</div>
              <div className="text-xs font-semibold text-white">{item.title}</div>
              <div className="text-[11px] text-slate-400">{item.detail}</div>
            </motion.div>
            <ArrowRight className="hidden h-4 w-4 shrink-0 text-cyan-500/60 lg:block" />
            {idx === 2 && (
              <div className="flex flex-col gap-2 rounded-xl border border-indigo-500/30 bg-indigo-500/5 p-2.5 lg:w-56">
                <div className="flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider text-indigo-300">
                  <GitFork className="h-3.5 w-3.5" />
                  Zero-Leakage Fork (4a / 4b)
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-[11px] text-slate-200">
                  4a. AST Solution Patch
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-[11px] text-cyan-200">
                  4b. Isolated Test Gen
                </div>
              </div>
            )}
          </React.Fragment>
        ))}
        <ArrowRight className="hidden h-4 w-4 shrink-0 text-emerald-500/60 lg:block" />
        {[
          { step: "05", title: "Harbor v0.25", detail: "Dockerfile + Collect" },
          { step: "06", title: "Mutator Gate", detail: "Lint + NOP + Oracle + AST" },
          { step: "07", title: "Evidence", detail: "JSON + Markdown Ledger" },
        ].map((item, idx) => (
          <React.Fragment key={item.step}>
            <motion.div
              whileHover={{ y: -2, borderColor: "rgba(16,185,129,0.5)" }}
              className="flex-1 rounded-xl border border-slate-800 bg-slate-900/75 px-3 py-2.5"
            >
              <div className="flex items-center justify-between font-mono text-[10px] font-bold text-emerald-400">
                <span>STAGE {item.step}</span>
                {item.step === "06" && <ShieldCheck className="h-3 w-3 text-emerald-400" />}
              </div>
              <div className="text-xs font-semibold text-white">{item.title}</div>
              <div className="text-[11px] text-slate-400">{item.detail}</div>
            </motion.div>
            {idx < 2 && <ArrowRight className="hidden h-4 w-4 shrink-0 text-emerald-500/60 lg:block" />}
          </React.Fragment>
        ))}
      </div>
    </div>
  );
};
