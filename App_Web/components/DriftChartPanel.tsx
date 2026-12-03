import React from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DriftSample } from "../src/lib/rhythmMath";

interface DriftChartPanelProps {
  samples: DriftSample[];
  iaAuto: boolean;
  onClear: () => void;
}

export const DriftChartPanel: React.FC<DriftChartPanelProps> = React.memo(({
  samples,
  iaAuto,
  onClear,
}) => {
  const ultimo = samples[samples.length - 1];
  const derivaActual = ultimo ? ultimo.derivaMs : 0;
  const correccionActual = ultimo ? ultimo.correccionIaMs : 0;
  const estabilidadActual = ultimo ? ultimo.estabilidadPct : 100;

  return (
    <section
      aria-label="ESTABILIDAD DEL RITMO Y DERIVA EN TIEMPO REAL (IA)"
      data-testid="drift-chart-panel"
      className="patapon-panel mx-auto mb-3.5 flex w-full max-w-[1320px] flex-col overflow-hidden rounded-lg border border-[#6e4724] bg-[#f1dfae] shadow-[0_6px_18px_rgba(0,0,0,0.34)]"
    >
      <div
        className="patapon-panel-header flex flex-wrap items-center justify-between gap-2 border-b border-[#442913] px-3.5 py-2 text-[#fff4d4]"
        style={{
          background: "linear-gradient(180deg, #684323 0%, #53341a 100%)",
        }}
      >
        <h2 className="patapon-panel-title m-0 font-display text-[15px] font-bold tracking-[0.06em] uppercase">
          ESTABILIDAD DEL RITMO Y DERIVA EN TIEMPO REAL (IA)
        </h2>
        <div className="flex items-center gap-3">
          <span className="font-mono text-[11px] tabular-nums text-[#ffd27a]">
            {iaAuto
              ? "Piloto IA compensando deriva (zona Fever ±12 ms)"
              : "IA desactivada · observando deriva libre"}
          </span>
          <button
            type="button"
            onClick={onClear}
            className="cursor-pointer rounded border border-[#fff4d4]/30 bg-[#3a2210]/45 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#fff4d4] transition-colors hover:bg-[#3a2210]/75 whitespace-nowrap"
          >
            Reiniciar gráfico
          </button>
        </div>
      </div>

      <div className="patapon-panel-body flex flex-col gap-3 p-3.5 text-[#3a2210]">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1.5 border-b border-[#5a3a1e]/20 pb-2 text-xs">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono tabular-nums">
            <span>
              <strong className="font-sans font-semibold text-[#4a2e16]">
                Deriva residual:
              </strong>{" "}
              <span
                className={
                  Math.abs(derivaActual) <= 6
                    ? "font-bold text-[#2b6119]"
                    : Math.abs(derivaActual) <= 12
                    ? "font-bold text-[#96650a]"
                    : "font-bold text-[#9e211a]"
                }
              >
                {derivaActual >= 0 ? `+${derivaActual.toFixed(1)}` : derivaActual.toFixed(1)} ms
              </span>
            </span>
            <span aria-hidden="true" className="text-[#6e4724]/60">
              ·
            </span>
            <span>
              <strong className="font-sans font-semibold text-[#4a2e16]">
                Corrección IA:
              </strong>{" "}
              <span className="font-bold text-[#214575]">
                {correccionActual >= 0
                  ? `+${correccionActual.toFixed(1)}`
                  : correccionActual.toFixed(1)}{" "}
                ms
              </span>
            </span>
            <span aria-hidden="true" className="text-[#6e4724]/60">
              ·
            </span>
            <span>
              <strong className="font-sans font-semibold text-[#4a2e16]">
                Estabilidad:
              </strong>{" "}
              <span className="font-bold text-[#3a2210]">{estabilidadActual}%</span>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-[11px] font-medium text-[#5a3a1e]">
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-xs bg-[#b3261e]" />
              Deriva detectada (ms)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-xs bg-[#2f5f9f]" />
              Compensación IA (ms)
            </span>
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-0.5 w-3 bg-[#3f7d2a]" />
              Límite Fever (±12 ms)
            </span>
          </div>
        </div>

        <div className="patapon-chart-box h-[205px] w-full min-w-0 rounded-md border border-[#5a3a1e]/25 bg-[#fffaf0] px-2 pt-3 pb-1">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <ComposedChart
              data={samples}
              margin={{ top: 6, right: 16, left: -12, bottom: 2 }}
            >
              <defs>
                <linearGradient id="derivaGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#b3261e" stopOpacity={0.26} />
                  <stop offset="95%" stopColor="#b3261e" stopOpacity={0.03} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(90,58,30,0.14)" />
              <XAxis
                dataKey="etiqueta"
                tick={{ fontSize: 11, fill: "#5a3a1e", fontFamily: "JetBrains Mono, monospace" }}
                stroke="#8a6a44"
                minTickGap={18}
              />
              <YAxis
                domain={[-20, 20]}
                tickFormatter={(v: number) => `${v}ms`}
                tick={{ fontSize: 11, fill: "#5a3a1e", fontFamily: "JetBrains Mono, monospace" }}
                stroke="#8a6a44"
                width={52}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#24160f",
                  border: "1px solid #6e4724",
                  borderRadius: "6px",
                  color: "#fff4d4",
                  fontSize: "12px",
                  fontFamily: "JetBrains Mono, monospace",
                }}
                labelStyle={{ color: "#ffd27a", fontWeight: 700 }}
                formatter={(value, name) => {
                  const num = typeof value === "number" ? value : Number(value);
                  const label =
                    name === "derivaMs"
                      ? "Deriva neta"
                      : name === "correccionIaMs"
                      ? "Corrección IA"
                      : "Estabilidad";
                  const unit = name === "estabilidadPct" ? "%" : " ms";
                  const txt =
                    name === "estabilidadPct"
                      ? `${num}${unit}`
                      : `${num >= 0 ? "+" : ""}${num.toFixed(1)}${unit}`;
                  return [txt, label];
                }}
              />
              <ReferenceLine y={0} stroke="#6e4724" strokeWidth={1.2} />
              <ReferenceLine
                y={12}
                stroke="#3f7d2a"
                strokeDasharray="4 4"
                strokeWidth={1.2}
              />
              <ReferenceLine
                y={-12}
                stroke="#3f7d2a"
                strokeDasharray="4 4"
                strokeWidth={1.2}
              />
              <Area
                type="monotone"
                dataKey="derivaMs"
                stroke="#b3261e"
                strokeWidth={2}
                fill="url(#derivaGrad)"
                isAnimationActive={false}
                dot={{ r: 2.5, fill: "#b3261e", strokeWidth: 0 }}
                activeDot={{ r: 4.5, fill: "#b3261e" }}
              />
              <Line
                type="monotone"
                dataKey="correccionIaMs"
                stroke="#2f5f9f"
                strokeWidth={2}
                strokeDasharray="4 2"
                isAnimationActive={false}
                dot={false}
                activeDot={{ r: 4, fill: "#2f5f9f" }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <p className="m-0 text-[11px] leading-relaxed text-[#6e4724]">
          {samples.length <= 1
            ? "Pulsa «Empezar ya» o «¡EMPEZAR!» para ver en directo cómo la IA detecta la deriva del emulador y la mantiene dentro del margen de Fever (±12 ms)."
            : `Mostrando los últimos ${samples.length} puntos medidos por comando · Zona segura de Fever entre -12 ms y +12 ms.`}
        </p>
      </div>
    </section>
  );
});
