import React, { useMemo, useState } from "react";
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
import type { LogEntry, SkillEventAuditEntry } from "../src/lib/patapon";
import {
  evaluarTendenciaProgresoHabilidad,
  formatearTiempoCorto,
  type MissionFarmState,
  type SkillProgressPoint,
} from "../src/lib/rhythmMath";
import { Panel } from "./Panel";

interface PataponLogPanelProps {
  logs: LogEntry[];
  skillEvents: SkillEventAuditEntry[];
  skillProgressSamples: SkillProgressPoint[];
  farmState: MissionFarmState;
  containerRef: React.RefObject<HTMLDivElement | null>;
  onClearSkillEvents?: () => void;
  onClearSkillChart?: () => void;
}

type AuditFilter = "todos" | "validado" | "bloqueado";

const MOTIVO_ETIQUETA: Record<string, string> = {
  ok: "Umbral y ventana validados",
  deteccion_desactivada: "Detección apagada",
  mision_inactiva: "Misión sin farmeo activo",
  ventana_comandos: "Ventana mínima de comandos",
  sin_progreso_real: "Sin progreso real de CS",
  baja_confianza: "Confianza inferior al umbral",
};

interface DotRenderProps {
  cx?: number;
  cy?: number;
  payload?: SkillProgressPoint;
}

function renderSkillProgressDot(props: DotRenderProps): React.ReactElement | null {
  const { cx, cy, payload } = props;
  if (typeof cx !== "number" || typeof cy !== "number" || !payload) return null;
  if (payload.evento === "subida") {
    return (
      <circle
        key={`dot-up-${payload.cmd}-${payload.tiempoS}`}
        cx={cx}
        cy={cy}
        r={4.5}
        fill="#8ae896"
        stroke="#160d07"
        strokeWidth={1.5}
      />
    );
  }
  if (payload.estancado) {
    return (
      <circle
        key={`dot-stall-${payload.cmd}-${payload.tiempoS}`}
        cx={cx}
        cy={cy}
        r={3.5}
        fill="#ff8a7a"
        stroke="#160d07"
        strokeWidth={1}
      />
    );
  }
  return (
    <circle
      key={`dot-norm-${payload.cmd}-${payload.tiempoS}`}
      cx={cx}
      cy={cy}
      r={2.2}
      fill="#ffd27a"
      strokeWidth={0}
    />
  );
}

export const PataponLogPanel: React.FC<PataponLogPanelProps> = React.memo(
  ({
    logs,
    skillEvents,
    skillProgressSamples,
    farmState,
    containerRef,
    onClearSkillEvents,
    onClearSkillChart,
  }) => {
    const [filtro, setFiltro] = useState<AuditFilter>("todos");

    const eventosFiltrados = useMemo(() => {
      if (filtro === "todos") return skillEvents;
      return skillEvents.filter((ev) => ev.estado === filtro);
    }, [skillEvents, filtro]);

    const totalValidados = useMemo(
      () => skillEvents.filter((ev) => ev.estado === "validado").length,
      [skillEvents]
    );
    const totalBloqueados = skillEvents.length - totalValidados;

    const analisis = useMemo(
      () => evaluarTendenciaProgresoHabilidad(skillProgressSamples, farmState),
      [skillProgressSamples, farmState]
    );

    const ultimoPunto =
      skillProgressSamples.length > 0
        ? skillProgressSamples[skillProgressSamples.length - 1]
        : null;

    const maxProgObs = useMemo(
      () =>
        skillProgressSamples.reduce(
          (acc, p) => (p.progresoPct > acc ? p.progresoPct : acc),
          0
        ),
      [skillProgressSamples]
    );
    const yMax =
      maxProgObs <= 20
        ? 25
        : maxProgObs <= 45
        ? 50
        : maxProgObs <= 75
        ? 80
        : 100;
    const yTicks =
      yMax === 25
        ? [0, 10, 20, 25]
        : yMax === 50
        ? [0, 25, 50]
        : yMax === 80
        ? [0, 20, 40, 60, 80]
        : [0, 25, 50, 75, 100];

    const badgeColor =
      analisis.estadoTendencia === "lineal"
        ? { bg: "rgba(63,125,42,0.28)", border: "#5ca843", text: "#9ce8a6" }
        : analisis.estadoTendencia === "estancado"
        ? { bg: "rgba(179,38,30,0.28)", border: "#e06d64", text: "#ff9b85" }
        : analisis.estadoTendencia === "pausado"
        ? { bg: "rgba(201,138,20,0.25)", border: "#c98a14", text: "#ffd27a" }
        : { bg: "rgba(90,58,30,0.3)", border: "#6e4724", text: "#d8c690" };

    return (
      <Panel title="DIARIO DEL PATAPON" expand>
        <div
          ref={containerRef}
          data-testid="patapon-log"
          className="patapon-scroll patapon-log-box flex h-[126px] flex-col overflow-y-auto rounded-md border border-[#3a2210] bg-[#160d07] p-2.5 font-mono text-xs leading-relaxed text-[#fff1c9]"
        >
          <div className="space-y-1">
            {logs.map((entry) => {
              const color =
                entry.tone === "err"
                  ? "#ff8a7a"
                  : entry.tone === "aviso"
                  ? "#ffd27a"
                  : entry.tone === "ok"
                  ? "#9ce8a6"
                  : "#f8ebd0";
              return (
                <div
                  key={entry.id}
                  style={{ color }}
                  className="whitespace-pre-wrap"
                >
                  {entry.text}
                </div>
              );
            })}
          </div>
        </div>

        <section
          id="sec-progreso-habilidad"
          aria-label="Progreso de Habilidad vs Tiempo"
          data-testid="skill-progress-chart-section"
          className="mt-2.5 flex flex-col rounded-md border border-[#5a3a1e]/45 bg-[#1b1009] p-2.5 text-[#f8ebd0]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#5a3a1e]/55 pb-1.5">
            <div>
              <h3 className="m-0 font-display text-[13px] font-bold tracking-[0.05em] text-[#ffd27a] uppercase">
                Progreso vs Tiempo (Cronómetro)
              </h3>
              <p className="mt-0.5 mb-0 font-mono text-[10px] tabular-nums text-[#d8c690]">
                Actual: {ultimoPunto ? ultimoPunto.progresoPct.toFixed(1) : "0.0"}% ·{" "}
                {analisis.ritmoMedioPctMin.toFixed(1)}%/min · Estanc.:{" "}
                {analisis.estancamientos}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <span
                data-testid="skill-progress-trend"
                data-trend={analisis.estadoTendencia}
                style={{
                  backgroundColor: badgeColor.bg,
                  borderColor: badgeColor.border,
                  color: badgeColor.text,
                }}
                className="rounded border px-2 py-0.5 font-mono text-[10px] font-semibold whitespace-nowrap"
              >
                {analisis.etiquetaTendencia}
              </span>
              {onClearSkillChart && skillProgressSamples.length > 1 && (
                <button
                  type="button"
                  onClick={onClearSkillChart}
                  className="cursor-pointer rounded border border-[#6e4724]/70 bg-[#2c1a0e] px-2 py-0.5 font-mono text-[10px] font-semibold text-[#ffd27a] transition-colors hover:bg-[#3d2514] whitespace-nowrap shrink-0"
                >
                  Limpiar
                </button>
              )}
            </div>
          </div>

          <div
            data-testid="skill-progress-chart"
            className="patapon-skill-chart mt-2 h-[140px] w-full min-w-0 rounded border border-[#3a2210] bg-[#160d07] px-1 pt-2 pb-0.5"
          >
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <ComposedChart
                data={skillProgressSamples}
                margin={{ top: 8, right: 14, left: 2, bottom: 2 }}
              >
                <defs>
                  <linearGradient id="skillProgGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#f4a62a" stopOpacity={0.34} />
                    <stop offset="95%" stopColor="#f4a62a" stopOpacity={0.03} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(216,198,144,0.12)" />
                <XAxis
                  type="number"
                  dataKey="tiempoS"
                  allowDecimals={false}
                  domain={["dataMin", "dataMax"]}
                  tickFormatter={(v: number) => formatearTiempoCorto(v)}
                  tick={{
                    fontSize: 10,
                    fill: "#d8c690",
                    fontFamily: "JetBrains Mono, monospace",
                  }}
                  stroke="#6e4724"
                  minTickGap={24}
                />
                <YAxis
                  domain={[0, yMax]}
                  ticks={yTicks}
                  tickFormatter={(v: number) => `${v}%`}
                  tick={{
                    fontSize: 10,
                    fill: "#d8c690",
                    fontFamily: "JetBrains Mono, monospace",
                  }}
                  stroke="#6e4724"
                  width={42}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#140b06",
                    border: "1px solid #6e4724",
                    borderRadius: "6px",
                    color: "#fff4d4",
                    fontSize: "11px",
                    fontFamily: "JetBrains Mono, monospace",
                  }}
                  labelStyle={{ color: "#ffd27a", fontWeight: 700 }}
                  labelFormatter={(label) =>
                    `Cronómetro: ${formatearTiempoCorto(Number(label))}`
                  }
                  formatter={(value, name, item) => {
                    const num = typeof value === "number" ? value : Number(value);
                    const pt = item?.payload as SkillProgressPoint | undefined;
                    if (name === "progresoPct") {
                      const estadoExtra = pt?.evento === "subida"
                        ? " · ¡Subida!"
                        : pt?.estancado
                        ? " · Estancado"
                        : "";
                      return [`${num.toFixed(1)}%${estadoExtra}`, "Habilidad real"];
                    }
                    if (name === "referenciaLinealPct") {
                      return [`${num.toFixed(1)}%`, "Ritmo lineal ref."];
                    }
                    return [`${num}`, String(name)];
                  }}
                />
                {yMax === 100 && (
                  <ReferenceLine
                    y={100}
                    stroke="#5ca843"
                    strokeDasharray="3 3"
                    strokeWidth={1}
                  />
                )}
                <Line
                  type="linear"
                  dataKey="referenciaLinealPct"
                  stroke="#7eb2ff"
                  strokeWidth={1.4}
                  strokeDasharray="4 3"
                  isAnimationActive={false}
                  dot={false}
                />
                <Area
                  type="monotone"
                  dataKey="progresoPct"
                  stroke="#ffd27a"
                  strokeWidth={2}
                  fill="url(#skillProgGrad)"
                  isAnimationActive={false}
                  dot={renderSkillProgressDot}
                  activeDot={{ r: 4.5, fill: "#ffd27a" }}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          <div className="mt-1.5 flex flex-wrap items-center justify-between gap-x-3 gap-y-1 font-mono text-[10px] text-[#cbb47d]">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
              <span className="flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-xs bg-[#ffd27a]" />
                Progreso real
              </span>
              <span className="flex items-center gap-1">
                <span className="inline-block h-0.5 w-3 bg-[#7eb2ff]" />
                Lineal ideal
              </span>
              <span className="flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full bg-[#ff8a7a]" />
                Estancamiento
              </span>
            </div>
            <span>Eje X = cronómetro</span>
          </div>
        </section>

        <section
          id="sec-auditoria"
          aria-label="Eventos de Habilidad"
          data-testid="skill-events-audit"
          className="mt-2.5 flex min-h-0 flex-1 scroll-mt-12 flex-col rounded-md border border-[#5a3a1e]/45 bg-[#1b1009] p-2.5 text-[#f8ebd0]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#5a3a1e]/55 pb-2">
            <div>
              <h3 className="m-0 font-display text-[13px] font-bold tracking-[0.05em] text-[#ffd27a] uppercase">
                Eventos de Habilidad
              </h3>
              <p className="mt-0.5 mb-0 font-mono text-[10px] tabular-nums text-[#d8c690]">
                {skillEvents.length} reg. · {totalValidados} validados ·{" "}
                {totalBloqueados} bloqueados
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-1">
              {(
                [
                  { id: "todos", label: "Todos" },
                  { id: "validado", label: "Validados" },
                  { id: "bloqueado", label: "Bloqueados" },
                ] as const
              ).map((tab) => {
                const active = filtro === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setFiltro(tab.id)}
                    aria-pressed={active}
                    className={`cursor-pointer rounded px-2 py-0.5 font-mono text-[10px] font-semibold transition-colors whitespace-nowrap shrink-0 ${
                      active
                        ? "bg-[#c98a14] text-white"
                        : "bg-[#2c1a0e] text-[#e6d8ba] hover:bg-[#3d2514]"
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
              {onClearSkillEvents && skillEvents.length > 0 && (
                <button
                  type="button"
                  onClick={onClearSkillEvents}
                  className="ml-1 cursor-pointer rounded border border-[#6e4724]/70 bg-[#2c1a0e] px-2 py-0.5 font-mono text-[10px] font-semibold text-[#ffd27a] transition-colors hover:bg-[#3d2514] whitespace-nowrap shrink-0"
                >
                  Limpiar
                </button>
              )}
            </div>
          </div>

          <div className="patapon-scroll mt-2 flex max-h-[126px] flex-1 flex-col gap-1.5 overflow-y-auto pr-0.5 font-mono text-[11px] tabular-nums">
            {eventosFiltrados.length === 0 ? (
              <p className="m-0 py-2 text-center text-[11px] leading-relaxed text-[#cbb47d]">
                {skillEvents.length === 0
                  ? "Sin eventos de habilidad registrados. Al detectar o simular una subida verás confianza %, delta de progreso y motivo exacto."
                  : "No hay eventos en esta categoría."}
              </p>
            ) : (
              eventosFiltrados.map((ev) => {
                const ok = ev.estado === "validado";
                return (
                  <div
                    key={ev.id}
                    data-testid={`skill-event-${ev.estado}`}
                    className="rounded border border-[#5a3a1e]/55 bg-[#24160d] px-2.5 py-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
                      <span
                        className="font-bold"
                        style={{ color: ok ? "#8ae896" : "#ffba75" }}
                      >
                        {ok ? "VALIDADO" : "BLOQUEADO"} · #{ev.cmd} · {ev.hora}
                      </span>
                      <span className="text-[10px] text-[#e8d29c]">
                        {ev.fuente}
                      </span>
                    </div>

                    <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[10px] text-[#fff1c9]">
                      <span>
                        Confianza:{" "}
                        <strong
                          style={{
                            color:
                              ev.confianzaPct >= ev.umbralPct
                                ? "#8ae896"
                                : "#ff9b85",
                          }}
                        >
                          {ev.confianzaPct}%
                        </strong>{" "}
                        / ≥{ev.umbralPct}%
                      </span>
                      <span aria-hidden="true" className="text-[#8a6a44]">
                        ·
                      </span>
                      <span>
                        Δ Progreso:{" "}
                        <strong className="text-[#ffd27a]">
                          +{ev.progresoDeltaPct.toFixed(1)}%
                        </strong>
                      </span>
                      <span aria-hidden="true" className="text-[#8a6a44]">
                        ·
                      </span>
                      <span>
                        Ventana: {ev.cmdsEnVentana}/{ev.minCmdsWindow} cmd
                      </span>
                    </div>

                    <p className="mt-1 mb-0 text-[10px] leading-snug text-[#d8c690]">
                      {MOTIVO_ETIQUETA[ev.motivo] ?? ev.motivo}: {ev.detalle}
                    </p>
                  </div>
                );
              })
            )}
          </div>
        </section>
      </Panel>
    );
  }
);

