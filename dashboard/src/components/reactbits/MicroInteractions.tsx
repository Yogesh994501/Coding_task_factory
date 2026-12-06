import React, { useRef, useState } from "react";
import { motion } from "framer-motion";

interface Spark {
  id: number;
  x: number;
  y: number;
}

/**
 * React Bits Micro-interaction: ClickSpark — radial spark burst on pointer click.
 */
export const ClickSparkWrapper: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [sparks, setSparks] = useState<Spark[]>([]);

  const handleClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const id = Date.now() + Math.random();
    setSparks((prev) => [...prev.slice(-6), { id, x: e.clientX, y: e.clientY }]);
    window.setTimeout(() => {
      setSparks((prev) => prev.filter((s) => s.id !== id));
    }, 550);
  };

  return (
    <div onClick={handleClick} className="relative min-h-screen">
      {children}
      <div className="pointer-events-none fixed inset-0 z-50 overflow-hidden">
        {sparks.map((spark) => (
          <div
            key={spark.id}
            style={{ left: spark.x, top: spark.y }}
            className="absolute -translate-x-1/2 -translate-y-1/2"
          >
            {Array.from({ length: 8 }).map((_, idx) => {
              const angle = (idx * Math.PI * 2) / 8;
              return (
                <motion.span
                  key={idx}
                  initial={{ x: 0, y: 0, opacity: 1, scale: 1 }}
                  animate={{
                    x: Math.cos(angle) * 28,
                    y: Math.sin(angle) * 28,
                    opacity: 0,
                    scale: 0.2,
                  }}
                  transition={{ duration: 0.45, ease: "easeOut" }}
                  className="absolute h-1.5 w-1.5 rounded-full bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.9)]"
                />
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
};

/**
 * React Bits Micro-interaction: MagnetButton — tactile cursor-attracted CTA button.
 */
export const MagnetButton: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: "primary" | "secondary";
  }
> = ({ children, className = "", variant = "primary", ...props }) => {
  const ref = useRef<HTMLButtonElement | null>(null);
  const [offset, setOffset] = useState({ x: 0, y: 0 });

  const onMove = (e: React.MouseEvent<HTMLButtonElement>) => {
    const el = ref.current;
    if (!el || props.disabled) return;
    const rect = el.getBoundingClientRect();
    const dx = (e.clientX - (rect.left + rect.width / 2)) * 0.18;
    const dy = (e.clientY - (rect.top + rect.height / 2)) * 0.18;
    setOffset({ x: dx, y: dy });
  };

  const base =
    variant === "primary"
      ? "bg-gradient-to-r from-cyan-500 to-indigo-500 text-slate-950 font-semibold shadow-lg shadow-cyan-500/20 hover:shadow-cyan-400/35"
      : "border border-slate-700/80 bg-slate-900/70 text-slate-200 hover:border-cyan-400/50 hover:bg-slate-800/80";

  return (
    <motion.button
      ref={ref}
      onMouseMove={onMove}
      onMouseLeave={() => setOffset({ x: 0, y: 0 })}
      animate={{ x: offset.x, y: offset.y }}
      transition={{ type: "spring", stiffness: 280, damping: 18 }}
      whileTap={{ scale: 0.97 }}
      className={`inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${base} ${className}`}
      {...(props as Record<string, unknown>)}
    >
      {children}
    </motion.button>
  );
};
