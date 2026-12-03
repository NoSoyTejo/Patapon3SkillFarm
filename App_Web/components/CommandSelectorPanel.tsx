import React, { useMemo } from "react";
import {
  COMANDOS,
  COMMAND_LIST,
  TAMBOR,
  TECLAS,
  type CommandName,
  type CommandSlot,
  type DrumName,
} from "../src/lib/patapon";
import { Panel } from "./Panel";

interface CommandMeta {
  role: string;
  chant: string;
  accent: string;
}

const COMMAND_META: Record<CommandName, CommandMeta> = {
  ataque: {
    role: "Ofensiva",
    chant: "Pon · Pon · Pata · Pon",
    accent: "#e24a3b",
  },
  marcha: {
    role: "Avance",
    chant: "Pata · Pata · Pata · Pon",
    accent: "#53b847",
  },
  defensa: {
    role: "Guardia",
    chant: "Chaka · Chaka · Pata · Pon",
    accent: "#e5a922",
  },
  carga: {
    role: "Energía",
    chant: "Pon · Pon · Chaka · Chaka",
    accent: "#4a8fe7",
  },
  retirada: {
    role: "Evasión",
    chant: "Pon · Pata · Pon · Pata",
    accent: "#b874d8",
  },
};

function CommandEmblemSvg({ cmd, color }: { cmd: CommandName; color: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className="h-5 w-5 shrink-0"
      aria-hidden="true"
      fill="none"
    >
      {cmd === "ataque" && (
        <>
          <path
            d="M5 19L16 8M13 6l5-1-1 5-4-4zM4 15l5 5"
            stroke={color}
            strokeWidth="2.1"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="17.5" cy="6.5" r="1.4" fill="#ffd27a" />
        </>
      )}
      {cmd === "marcha" && (
        <>
          <path
            d="M6 4v16M6 5h10l-2.2 3.2L16 11.5H6"
            stroke={color}
            strokeWidth="2.1"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="17.5" cy="17.5" r="2.2" fill="#ffd27a" />
        </>
      )}
      {cmd === "defensa" && (
        <path
          d="M12 3.5l7 3v5.4c0 4.4-3 7.5-7 8.8-4-1.3-7-4.4-7-8.8V6.5l7-3z"
          stroke={color}
          strokeWidth="2.1"
          fill={color}
          fillOpacity="0.22"
          strokeLinejoin="round"
        />
      )}
      {cmd === "carga" && (
        <path
          d="M13.5 3L6.5 13h5l-1 8 7-10h-5l1-8z"
          stroke={color}
          strokeWidth="2"
          fill={color}
          fillOpacity="0.28"
          strokeLinejoin="round"
        />
      )}
      {cmd === "retirada" && (
        <path
          d="M19 12H6m0 0l4.5-4.5M6 12l4.5 4.5M19 7v10"
          stroke={color}
          strokeWidth="2.1"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}
    </svg>
  );
}

function DrumMarkSvg({ drum }: { drum: DrumName }) {
  return (
    <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" aria-hidden="true">
      {drum === "pata" && (
        <rect
          x="3.5"
          y="3.5"
          width="9"
          height="9"
          rx="1"
          fill="none"
          stroke="#ffffff"
          strokeWidth="2"
        />
      )}
      {drum === "pon" && (
        <circle
          cx="8"
          cy="8"
          r="4.5"
          fill="none"
          stroke="#ffffff"
          strokeWidth="2"
        />
      )}
      {drum === "chaka" && (
        <polygon
          points="8,3 13,12.5 3,12.5"
          fill="none"
          stroke="#ffffff"
          strokeWidth="1.9"
          strokeLinejoin="round"
        />
      )}
      {drum === "don" && (
        <path
          d="M4 4l8 8M12 4l-8 8"
          stroke="#ffffff"
          strokeWidth="2.1"
          strokeLinecap="round"
        />
      )}
    </svg>
  );
}

interface CommandSelectorPanelProps {
  slots: CommandSlot[];
  firstDrum: DrumName;
  queueMode?: boolean;
  activeSlotIdx?: number;
  onSlotCmdChange: (idx: number, cmd: CommandName | "(ninguno)") => void;
}

export const CommandSelectorPanel: React.FC<CommandSelectorPanelProps> =
  React.memo(
    ({
      slots,
      firstDrum,
      queueMode = false,
      activeSlotIdx = 0,
      onSlotCmdChange,
    }) => {
      const activeSlots = useMemo(
        () => slots.filter((s) => s.cmd !== "(ninguno)"),
        [slots]
      );

      return (
        <Panel title="01 · ELIGE TU REDOBLE">
          <div className="space-y-2">
            {slots.map((slot, idx) => {
              const isAssigned = slot.cmd !== "(ninguno)";
              const cmd = isAssigned ? (slot.cmd as CommandName) : null;
              const meta = cmd ? COMMAND_META[cmd] : null;
              return (
                <div
                  key={idx}
                  className="patapon-slot-row grid grid-cols-[76px_1fr_auto] items-center gap-2 rounded-md border border-[#5a3a1e]/18 bg-[#fff8e1]/75 px-2.5 py-1.5 text-xs font-semibold"
                >
                  <label
                    htmlFor={`cmd-select-${idx}`}
                    className="whitespace-nowrap text-[#4a2e16]"
                  >
                    Comando {idx + 1}
                  </label>
                  <select
                    id={`cmd-select-${idx}`}
                    value={slot.cmd}
                    onChange={(e) =>
                      onSlotCmdChange(
                        idx,
                        e.target.value as CommandName | "(ninguno)"
                      )
                    }
                    className="patapon-select h-8 w-full min-w-0 cursor-pointer rounded-md border border-[#6e4724]/70 bg-[#fffaf0] px-2.5 text-xs font-semibold capitalize text-[#3a2210] shadow-[inset_0_1px_2px_rgba(58,34,16,0.08)] transition-colors focus:border-[#c98a14]"
                  >
                    {idx > 0 && <option value="(ninguno)">(ninguno)</option>}
                    {COMMAND_LIST.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                  <div className="flex min-w-[92px] items-center justify-end gap-1.5">
                    {cmd && meta ? (
                      <>
                        <div
                          className="flex items-center gap-1"
                          aria-hidden="true"
                        >
                          {COMANDOS[cmd].map((d, j) => (
                            <span
                              key={j}
                              style={{ backgroundColor: TAMBOR[d][0] }}
                              className="h-2.5 w-2.5 rounded-full border border-[#120a06]/65"
                            />
                          ))}
                        </div>
                        <span className="text-[11px] font-medium text-[#6e4724]">
                          {meta.role}
                        </span>
                      </>
                    ) : (
                      <span className="text-[11px] font-normal text-[#8b6b45]">
                        Sin uso
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          <div
            data-testid="sequence-preview"
            className="mt-3 rounded-lg border border-[#7d522a] bg-gradient-to-b from-[#2b180d] to-[#190d06] p-3 text-[#fff4d4] shadow-[inset_0_1px_0_rgba(255,210,122,0.14)]"
          >
            <div className="mb-2 flex items-center justify-between text-[11px] text-[#d8b574]">
              <span className="font-semibold tracking-wide">
                Secuencia de redoble
              </span>
              <span className="font-mono tabular-nums">
                {activeSlots.length}{" "}
                {activeSlots.length === 1 ? "orden" : "órdenes"} · 4 tiempos
              </span>
            </div>

            <div className="grid grid-cols-1 gap-2">
              {activeSlots.map((s, idx) => {
                const cmd = s.cmd as CommandName;
                const meta = COMMAND_META[cmd];
                const esActualCola = queueMode && idx === activeSlotIdx;
                return (
                  <div
                    key={`${cmd}-${idx}`}
                    className={`flex items-center justify-between gap-2.5 rounded-md border px-2.5 py-2 transition-colors ${
                      esActualCola
                        ? "border-[#67c450] bg-[#2a3b1b]/85 shadow-[0_0_0_1px_rgba(103,196,80,0.3)]"
                        : "border-[#6e4724]/75 bg-[#361f11]/75"
                    }`}
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[#9a7248]/40 bg-[#201109]">
                        <CommandEmblemSvg cmd={cmd} color={meta.accent} />
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 text-xs font-bold tracking-wide text-[#fff8e1]">
                          {queueMode && (
                            <span className="font-mono text-[11px] text-[#ffd27a]">
                              #{idx + 1}
                            </span>
                          )}
                          <span className="truncate">{cmd.toUpperCase()}</span>
                          {esActualCola && (
                            <span className="font-mono text-[10px] font-bold text-[#8ce874]">
                              · ACTIVO
                            </span>
                          )}
                        </div>
                        <div className="truncate text-[10px] text-[#d8b574]">
                          {meta.chant}
                        </div>
                      </div>
                    </div>

                    <div className="relative flex shrink-0 items-center gap-1.5">
                      <span
                        aria-hidden="true"
                        className="pointer-events-none absolute right-2 left-2 top-3.5 h-[2px] bg-[#9a7248]/45"
                      />
                      {COMANDOS[cmd].map((d, j) => (
                        <div
                          key={j}
                          className="relative z-10 flex flex-col items-center gap-0.5"
                        >
                          <span
                            style={{ backgroundColor: TAMBOR[d][0] }}
                            title={`${d.toUpperCase()} (tecla ${TECLAS[d].toUpperCase()})`}
                            className="flex h-7 w-7 items-center justify-center rounded-full border-2 border-[#fff4d4]/85 shadow-[0_2px_4px_rgba(0,0,0,0.5)]"
                          >
                            <DrumMarkSvg drum={d} />
                          </span>
                          <span className="font-mono text-[9px] font-bold uppercase text-[#ebd6a2]">
                            {TECLAS[d]}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="mt-3 rounded-md border border-[#b3261e]/25 bg-[#b3261e]/8 px-3 py-2 text-xs font-medium leading-relaxed text-[#8b1b15]">
            {queueMode && activeSlots.length > 1 ? (
              <>
                Modo cola por habilidad: repetirá{" "}
                <strong className="font-bold">
                  {(
                    activeSlots[activeSlotIdx]?.cmd ?? activeSlots[0].cmd
                  ).toUpperCase()}
                </strong>{" "}
                y pasará al siguiente comando cuando suba una habilidad.
              </>
            ) : (
              <>
                Al empezar en PPSSPP, toca TÚ los primeros comandos (empieza con{" "}
                <strong className="font-bold">{firstDrum.toUpperCase()}</strong>,
                tecla{" "}
                <strong className="font-mono font-bold">
                  {TECLAS[firstDrum].toUpperCase()}
                </strong>
                ). El programa sigue después con mando virtual Xbox.
              </>
            )}
          </div>
        </Panel>
      );
    }
  );
