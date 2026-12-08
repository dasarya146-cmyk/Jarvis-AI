import { useEffect, useState } from "react";

interface Props {
  listening: boolean;
  busy: boolean;
  approvalPending: boolean;
  onMicClick: () => void;
}

const BAR_COUNT = 64;

export function HudCore({ listening, busy, approvalPending, onMicClick }: Props) {
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const intervalMs = listening || busy ? 90 : 220;
    const id = window.setInterval(() => setTick((t) => t + 1), intervalMs);
    return () => window.clearInterval(id);
  }, [listening, busy]);

  const modeClass = approvalPending
    ? "core-alert"
    : listening
      ? "core-listening"
      : busy
        ? "core-busy"
        : "core-idle";

  const statusText = approvalPending
    ? "APPROVAL"
    : listening
      ? "LISTENING"
      : busy
        ? "PROCESSING"
        : "ONLINE";

  const radiusOuter = 136;
  const cx = 160;
  const cy = 160;

  return (
    <div className={`hud-core-wrap ${modeClass}`} onClick={onMicClick} title="Click to toggle voice command">
      <svg viewBox="0 0 320 320" className="hud-core-svg" aria-label="JARVIS AI Core">
        <defs>
          <radialGradient id="coreGlow" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.28" />
            <stop offset="65%" stopColor="#0ea5e9" stopOpacity="0.06" />
            <stop offset="100%" stopColor="#040c14" stopOpacity="0" />
          </radialGradient>
          <filter id="neon">
            <feGaussianBlur stdDeviation="2.5" result="coloredBlur" />
            <feMerge>
              <feMergeNode in="coloredBlur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        <circle cx={cx} cy={cy} r="150" fill="url(#coreGlow)" />

        {/* Outer dashed & ticked orbital ring */}
        <g className="spin-slow">
          <circle
            cx={cx}
            cy={cy}
            r={radiusOuter}
            fill="none"
            stroke="rgba(56,189,248,0.28)"
            strokeWidth="1"
            strokeDasharray="3 5"
          />
          <circle
            cx={cx}
            cy={cy}
            r={122}
            fill="none"
            stroke="rgba(56,189,248,0.55)"
            strokeWidth="1.5"
            strokeDasharray="60 22 14 22"
          />
          {/* 4 cardinal glowing dots */}
          {[0, 90, 180, 270].map((deg) => {
            const rad = (deg * Math.PI) / 180;
            const x = cx + Math.cos(rad) * radiusOuter;
            const y = cy + Math.sin(rad) * radiusOuter;
            return (
              <circle
                key={deg}
                cx={x}
                cy={y}
                r="3.8"
                fill="#5eead4"
                filter="url(#neon)"
              />
            );
          })}
        </g>

        {/* Radial spectrum bars */}
        <g>
          {Array.from({ length: BAR_COUNT }).map((_, i) => {
            const angle = (i / BAR_COUNT) * Math.PI * 2;
            const wave = Math.sin(i * 0.6 + tick * 0.45) * 0.5 + 0.5;
            const amp = listening
              ? 8 + wave * 24
              : busy
                ? 6 + wave * 18
                : 4 + Math.abs(Math.sin(i * 0.5 + tick * 0.12)) * 10;
            const r1 = 84;
            const r2 = r1 + amp;
            const x1 = cx + Math.cos(angle) * r1;
            const y1 = cy + Math.sin(angle) * r1;
            const x2 = cx + Math.cos(angle) * r2;
            const y2 = cy + Math.sin(angle) * r2;
            return (
              <line
                key={i}
                x1={x1}
                y1={y1}
                x2={x2}
                y2={y2}
                stroke={approvalPending ? "#fbbf24" : "#38bdf8"}
                strokeWidth="1.8"
                strokeLinecap="round"
                opacity={0.45 + wave * 0.55}
              />
            );
          })}
        </g>

        {/* Counter-rotating inner rings */}
        <g className="spin-reverse">
          <circle
            cx={cx}
            cy={cy}
            r="76"
            fill="none"
            stroke="#38bdf8"
            strokeWidth="2.2"
            strokeDasharray="48 16 12 16"
            filter="url(#neon)"
          />
          <circle
            cx={cx}
            cy={cy}
            r="60"
            fill="none"
            stroke="rgba(125,211,252,0.7)"
            strokeWidth="1.4"
            strokeDasharray="24 10"
          />
        </g>

        {/* Center core status */}
        <circle
          cx={cx}
          cy={cy}
          r="46"
          fill="rgba(4, 14, 26, 0.88)"
          stroke="rgba(56,189,248,0.55)"
          strokeWidth="1.5"
        />
        <text
          x={cx}
          y={cy - 3}
          textAnchor="middle"
          fill="#e0f2fe"
          fontSize="11"
          fontFamily="Orbitron, sans-serif"
          fontWeight="700"
          letterSpacing="2"
        >
          {statusText}
        </text>
        <text
          x={cx}
          y={cy + 14}
          textAnchor="middle"
          fill="#38bdf8"
          fontSize="8.5"
          fontFamily="Inter, sans-serif"
          letterSpacing="1.4"
        >
          {listening ? "TAP TO STOP" : "TAP FOR VOICE"}
        </text>
      </svg>
    </div>
  );
}
