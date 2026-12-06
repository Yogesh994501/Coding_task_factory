import React, { useEffect, useRef } from "react";

/**
 * React Bits style Aurora + Interactive Constellation Neural Grid Background.
 * Connects cursor-energized nodes with subtle luminous cyan/indigo filaments.
 */
export const AuroraGridBackground: React.FC = () => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animId = 0;
    let mouseX = window.innerWidth / 2;
    let mouseY = window.innerHeight / 3;
    let tick = 0;

    const resize = () => {
      canvas.width = window.innerWidth;
      canvas.height = window.innerHeight;
    };
    resize();

    const onMove = (e: MouseEvent) => {
      mouseX = e.clientX;
      mouseY = e.clientY;
    };
    window.addEventListener("resize", resize);
    window.addEventListener("mousemove", onMove);

    const draw = () => {
      tick += 0.014;
      const { width, height } = canvas;
      ctx.clearRect(0, 0, width, height);

      const spacing = 46;
      const energized: Array<{ x: number; y: number; proximity: number }> = [];

      for (let x = 0; x < width; x += spacing) {
        for (let y = 0; y < height; y += spacing) {
          const dx = x - mouseX;
          const dy = y - mouseY;
          const dist = Math.sqrt(dx * dx + dy * dy);
          const proximity = Math.max(0, 1 - dist / 240);
          const wave = 0.5 + 0.5 * Math.sin(tick + x * 0.011 + y * 0.011);
          const alpha = 0.045 + wave * 0.045 + proximity * 0.36;

          ctx.fillStyle =
            proximity > 0.35
              ? `rgba(52, 211, 153, ${alpha.toFixed(3)})`
              : `rgba(56, 189, 248, ${alpha.toFixed(3)})`;
          ctx.beginPath();
          ctx.arc(x, y, 1 + proximity * 1.6, 0, Math.PI * 2);
          ctx.fill();

          if (proximity > 0.18) {
            energized.push({ x, y, proximity });
          }
        }
      }

      // Draw constellation filaments among cursor-energized nodes
      for (let i = 0; i < energized.length; i++) {
        const a = energized[i];
        for (let j = i + 1; j < energized.length; j++) {
          const b = energized[j];
          const d = Math.hypot(a.x - b.x, a.y - b.y);
          if (d <= spacing * 1.55) {
            const lineAlpha = Math.min(a.proximity, b.proximity) * 0.24;
            ctx.strokeStyle = `rgba(56, 189, 248, ${lineAlpha.toFixed(3)})`;
            ctx.lineWidth = 0.9;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();
          }
        }
      }

      animId = requestAnimationFrame(draw);
    };

    draw();
    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", resize);
      window.removeEventListener("mousemove", onMove);
    };
  }, []);

  return (
    <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#04060c]">
      <div className="animate-aurora absolute -top-44 left-[-10%] h-[540px] w-[540px] rounded-full bg-cyan-500/18 blur-[135px]" />
      <div
        className="animate-aurora absolute top-[12%] right-[-10%] h-[580px] w-[580px] rounded-full bg-indigo-500/18 blur-[145px]"
        style={{ animationDelay: "-5s" }}
      />
      <div
        className="animate-aurora absolute bottom-[-22%] left-[28%] h-[520px] w-[640px] rounded-full bg-emerald-500/12 blur-[145px]"
        style={{ animationDelay: "-9s" }}
      />
      <canvas ref={canvasRef} className="absolute inset-0 opacity-85" />
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,transparent_20%,#04060c_88%)]" />
    </div>
  );
};
