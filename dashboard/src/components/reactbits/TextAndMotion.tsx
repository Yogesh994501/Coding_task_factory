import React, { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";

/**
 * React Bits Animation: BlurText — word-by-word blur-to-sharp entrance.
 */
export const BlurText: React.FC<{
  text: string;
  className?: string;
  delay?: number;
}> = ({ text, className = "", delay = 0 }) => {
  const words = text.split(" ");
  return (
    <span className={`inline-flex flex-wrap gap-x-2 ${className}`}>
      {words.map((word, idx) => (
        <motion.span
          key={`${word}-${idx}`}
          initial={{ opacity: 0, filter: "blur(10px)", y: 8 }}
          animate={{ opacity: 1, filter: "blur(0px)", y: 0 }}
          transition={{
            duration: 0.45,
            delay: delay + idx * 0.055,
            ease: [0.22, 1, 0.36, 1],
          }}
          className="inline-block"
        >
          {word}
        </motion.span>
      ))}
    </span>
  );
};

/**
 * React Bits Animation: DecryptedText — character scramble reveal for SHAs & metrics.
 */
export const DecryptedText: React.FC<{
  text: string;
  className?: string;
}> = ({ text, className = "" }) => {
  const [display, setDisplay] = useState(text);
  const chars = "0123456789abcdef";

  useEffect(() => {
    let frame = 0;
    const totalFrames = 14;
    const id = window.setInterval(() => {
      frame += 1;
      const revealedCount = Math.floor((frame / totalFrames) * text.length);
      const next = text
        .split("")
        .map((ch, i) => {
          if (i < revealedCount || ch === " " || ch === "-") return ch;
          return chars[Math.floor(Math.random() * chars.length)];
        })
        .join("");
      setDisplay(next);
      if (frame >= totalFrames) {
        setDisplay(text);
        window.clearInterval(id);
      }
    }, 28);
    return () => window.clearInterval(id);
  }, [text]);

  return <span className={className}>{display}</span>;
};

/**
 * React Bits Animation: FadeContent — directional entrance container.
 */
export const FadeContent: React.FC<{
  children: React.ReactNode;
  delay?: number;
  className?: string;
}> = ({ children, delay = 0, className = "" }) => (
  <motion.div
    initial={{ opacity: 0, y: 14 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.45, delay, ease: [0.22, 1, 0.36, 1] }}
    className={className}
  >
    {children}
  </motion.div>
);

/**
 * React Bits Micro-interaction: CountUp — smooth animated numeric counter.
 */
export const CountUp: React.FC<{
  to: number;
  suffix?: string;
  decimals?: number;
  className?: string;
}> = ({ to, suffix = "", decimals = 0, className = "" }) => {
  const [val, setVal] = useState(0);
  const rafRef = useRef<number>(0);

  useEffect(() => {
    const start = performance.now();
    const duration = 700;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setVal(to * eased);
      if (t < 1) {
        rafRef.current = requestAnimationFrame(step);
      } else {
        setVal(to);
      }
    };
    rafRef.current = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafRef.current);
  }, [to]);

  return (
    <span className={className}>
      {val.toFixed(decimals)}
      {suffix}
    </span>
  );
};

/**
 * React Bits Micro-interaction: ShinyText — subtle shimmer highlight text.
 */
export const ShinyText: React.FC<{
  text: string;
  className?: string;
}> = ({ text, className = "" }) => (
  <span
    className={`inline-block bg-gradient-to-r from-cyan-300 via-white to-indigo-300 bg-[length:200%_100%] bg-clip-text text-transparent animate-shine ${className}`}
  >
    {text}
  </span>
);
