import { useEffect, useState } from "react";

interface Props {
  active: boolean;
  listening: boolean;
}

export function WaveformPanel({ active, listening }: Props) {
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const id = window.setInterval(
      () => setTick((t) => t + 1),
      listening ? 80 : active ? 110 : 200
    );
    return () => window.clearInterval(id);
  }, [active, listening]);

  const bars = 26;
  const wavePoints = Array.from({ length: 40 })
    .map((_, i) => {
      const x = 190 + (i / 39) * 190;
      const amp = listening ? 18 : active ? 13 : 6;
      const y =
        32 +
        Math.sin(i * 0.42 + tick * 0.35) *
          amp *
          Math.sin((i / 39) * Math.PI);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  const wavePoints2 = Array.from({ length: 40 })
    .map((_, i) => {
      const x = 190 + (i / 39) * 190;
      const amp = listening ? 12 : active ? 9 : 4;
      const y =
        32 +
        Math.cos(i * 0.36 - tick * 0.28) *
          amp *
          Math.sin((i / 39) * Math.PI);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <div className="hud-frame waveform-card">
      <div className="hud-frame-top">
        <span className="hud-tag">VOICE TELEMETRY</span>
        <span className="hud-subtag">{listening ? "LIVE AUDIO" : active ? "SYNCING" : "STANDBY"}</span>
      </div>
      <svg viewBox="0 0 390 64" className="waveform-svg">
        {Array.from({ length: bars }).map((_, i) => {
          const env = Math.sin((i / (bars - 1)) * Math.PI);
          const dyn = Math.abs(Math.sin(i * 0.65 + tick * 0.38));
          const h = (listening ? 42 : active ? 30 : 16) * env * (0.35 + dyn * 0.65) + 3;
          const x = 10 + i * 6.6;
          const y = 32 - h / 2;
          return (
            <rect
              key={i}
              x={x}
              y={y}
              width="3.2"
              height={h}
              rx="1.6"
              fill={listening ? "#5eead4" : "#38bdf8"}
              opacity={0.45 + env * 0.55}
            />
          );
        })}
        <polyline
          fill="none"
          stroke="rgba(56,189,248,0.45)"
          strokeWidth="1.2"
          strokeDasharray="3 3"
          points={wavePoints2}
        />
        <polyline
          fill="none"
          stroke="#5eead4"
          strokeWidth="2"
          points={wavePoints}
        />
      </svg>
    </div>
  );
}
