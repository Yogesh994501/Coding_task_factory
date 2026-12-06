import React, { useEffect, useRef } from "react";

/**
 * React Bits style Aurora + Interactive Grid Background.
 * Combines smooth drifting aurora gradients with a subtle interactive dot/grid canvas.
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
      tick += 0.015;
      const { width, height } = canvas;
      ctx.clearRect(0, 0, width, height);

      const spacing = 42;
      for (let x = 0; x < width; x += spacing) {
        for (let y = 0; y < height; y += spacing) {
          const dx = x - mouseX;
          const dy = y - mouseY;
          const dist = Math.sqrt(dx * dx + dy * dy);
          const proximity = Math.max(0, 1 - dist / 260);
          const wave = 0.5 + 0.5 * Math.sin(tick + x * 0.012 + y * 0.012);
          const alpha = 0.05 + wave * 0.04 + proximity * 0.28;
          ctx.fillStyle = `rgba(56, 189, 248, ${alpha.toFixed(3)})`;
          ctx.beginPath();
          ctx.arc(x, y, 1 + proximity * 1.4, 0, Math.PI * 2);
          ctx.fill();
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
    <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden bg-[#05070d]">
      {/* Aurora Blobs */}
      <div className="animate-aurora absolute -top-40 left-[-10%] h-[520px] w-[520px] rounded-full bg-cyan-500/15 blur-[130px]" />
      <div
        className="animate-aurora absolute top-[15%] right-[-10%] h-[560px] w-[560px] rounded-full bg-indigo-500/15 blur-[140px]"
        style={{ animationDelay: "-5s" }}
      />
      <div
        className="animate-aurora absolute bottom-[-20%] left-[30%] h-[500px] w-[620px] rounded-full bg-emerald-500/10 blur-[140px]"
        style={{ animationDelay: "-9s" }}
      />
      <canvas ref={canvasRef} className="absolute inset-0 opacity-80" />
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,transparent_20%,#05070d_88%)]" />
    </div>
  );
};
