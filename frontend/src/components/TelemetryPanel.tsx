import { useEffect, useState } from "react";
import type { SystemStatus } from "../types";

interface Props {
  status: SystemStatus | null;
}

function RadialGauge({ value, label }: { value: number; label: string }) {
  const clamped = Math.max(0, Math.min(100, value));
  const r = 24;
  const c = 2 * Math.PI * r;
  const offset = c - (clamped / 100) * c;

  return (
    <div className="radial-gauge">
      <svg viewBox="0 0 64 64" width="62" height="62">
        <circle
          cx="32"
          cy="32"
          r={r}
          fill="none"
          stroke="rgba(56,189,248,0.16)"
          strokeWidth="5"
        />
        <circle
          cx="32"
          cy="32"
          r={r}
          fill="none"
          stroke="#38bdf8"
          strokeWidth="5"
          strokeDasharray={c}
          strokeDashoffset={offset}
          strokeLinecap="round"
          transform="rotate(-90 32 32)"
        />
        <text
          x="32"
          y="35"
          textAnchor="middle"
          fill="#e0f2fe"
          fontSize="11"
          fontFamily="Orbitron, sans-serif"
          fontWeight="700"
        >
          {Math.round(clamped)}%
        </text>
      </svg>
      <span className="gauge-label">{label}</span>
    </div>
  );
}

export function TelemetryPanel({ status }: Props) {
  const [history, setHistory] = useState<number[]>([22, 28, 25, 34, 30, 26, 32]);

  useEffect(() => {
    if (!status) return;
    setHistory((prev) => [...prev.slice(-11), status.cpu_percent]);
  }, [status]);

  const cpu = status?.cpu_percent ?? 0;
  const ram = status?.memory_percent ?? 0;
  const diskPct = status
    ? Math.round(((status.disk_total_gb - status.disk_free_gb) / status.disk_total_gb) * 100)
    : 0;
  const batterySegments = status?.battery_percent != null
    ? Math.round((status.battery_percent / 100) * 6)
    : 5;

  const sparkPoints = history
    .map((v, i) => {
      const x = (i / Math.max(1, history.length - 1)) * 180;
      const y = 34 - (Math.min(100, v) / 100) * 28;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <div className="hud-frame telemetry-card">
      <div className="hud-frame-top">
        <span className="hud-tag">SYSTEM DIAGNOSTICS</span>
        <span className="hud-subtag">{status?.os || "HOST"}</span>
      </div>

      <div className="telemetry-grid">
        <div className="gauges-pair">
          <RadialGauge value={cpu} label="CPU" />
          <RadialGauge value={ram} label="RAM" />
        </div>

        <div className="bars-stack">
          <div className="battery-row">
            <span className="muted-hud">PWR</span>
            <div className="battery-shell">
              {Array.from({ length: 6 }).map((_, idx) => (
                <span
                  key={idx}
                  className={`battery-cell ${idx < batterySegments ? "lit" : ""}`}
                />
              ))}
            </div>
            <span className="muted-hud">
              {status?.battery_percent != null ? `${Math.round(status.battery_percent)}%` : "AC"}
            </span>
          </div>

          <div className="metric-bar-row">
            <span>MEM</span>
            <div className="metric-track">
              <div className="metric-fill" style={{ width: `${ram}%` }} />
            </div>
            <span>{status ? `${status.memory_used_gb}G` : "-"}</span>
          </div>

          <div className="metric-bar-row">
            <span>DSK</span>
            <div className="metric-track">
              <div className="metric-fill" style={{ width: `${diskPct}%` }} />
            </div>
            <span>{status ? `${status.disk_free_gb}G` : "-"}</span>
          </div>
        </div>
      </div>

      <div className="spark-row">
        <svg viewBox="0 0 180 38" className="spark-svg">
          <polyline
            fill="none"
            stroke="#38bdf8"
            strokeWidth="1.8"
            points={sparkPoints}
          />
        </svg>
        <div className="spark-meta">
          <div>{status?.local_time?.split(" ")[1] || "--:--:--"}</div>
          <div>{status?.workspace_root || "D:\\Jarvis"}</div>
        </div>
      </div>
    </div>
  );
}
