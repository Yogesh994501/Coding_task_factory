import React, { useRef, useState } from "react";
import { motion } from "framer-motion";

/**
 * React Bits Component: SpotlightCard — glass card with radial cursor spotlight glow.
 */
export const SpotlightCard: React.FC<{
  children: React.ReactNode;
  className?: string;
  spotlightColor?: string;
  onClick?: () => void;
}> = ({
  children,
  className = "",
  spotlightColor = "rgba(56, 189, 248, 0.16)",
  onClick,
}) => {
  const cardRef = useRef<HTMLDivElement | null>(null);
  const [pos, setPos] = useState({ x: 0, y: 0 });
  const [hovering, setHovering] = useState(false);

  const handleMove = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = cardRef.current?.getBoundingClientRect();
    if (!rect) return;
    setPos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
  };

  return (
    <div
      ref={cardRef}
      onMouseMove={handleMove}
      onMouseEnter={() => setHovering(true)}
      onMouseLeave={() => setHovering(false)}
      onClick={onClick}
      className={`relative overflow-hidden rounded-2xl border border-slate-800/90 bg-slate-950/75 backdrop-blur-xl transition-colors duration-300 hover:border-cyan-500/40 ${className}`}
    >
      <div
        className="pointer-events-none absolute -inset-px transition-opacity duration-300"
        style={{
          opacity: hovering ? 1 : 0,
          background: `radial-gradient(420px circle at ${pos.x}px ${pos.y}px, ${spotlightColor}, transparent 65%)`,
        }}
      />
      <div className="relative z-10">{children}</div>
    </div>
  );
};

export interface DockItem {
  id: string;
  label: string;
  icon: React.ReactNode;
}

/**
 * React Bits Component: DockNav — spring-magnified floating navigation dock.
 */
export const DockNav: React.FC<{
  items: DockItem[];
  activeId: string;
  onSelect: (id: string) => void;
}> = ({ items, activeId, onSelect }) => {
  return (
    <div className="inline-flex items-center gap-1.5 rounded-2xl border border-slate-800/90 bg-slate-950/85 p-1.5 shadow-2xl shadow-black/50 backdrop-blur-xl">
      {items.map((item) => {
        const active = item.id === activeId;
        return (
          <motion.button
            key={item.id}
            onClick={() => onSelect(item.id)}
            whileHover={{ scale: 1.07, y: -2 }}
            whileTap={{ scale: 0.96 }}
            className={`relative flex items-center gap-2 rounded-xl px-3.5 py-2 text-xs font-medium transition-colors ${
              active
                ? "text-cyan-200"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {active && (
              <motion.span
                layoutId="dock-active-pill"
                transition={{ type: "spring", stiffness: 360, damping: 28 }}
                className="absolute inset-0 rounded-xl border border-cyan-400/30 bg-cyan-500/15"
              />
            )}
            <span className="relative z-10">{item.icon}</span>
            <span className="relative z-10">{item.label}</span>
          </motion.button>
        );
      })}
    </div>
  );
};
