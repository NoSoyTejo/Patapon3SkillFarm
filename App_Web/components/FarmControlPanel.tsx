import React, { useMemo } from "react";
import { Panel } from "./Panel";
import { formatearCronometro, type MissionFarmState } from "../src/lib/rhythmMath";

interface FarmControlPanelProps {
  elapsedMs: number;
  farmState: MissionFarmState;
  hasRunOnce: boolean;
  onStartKey: () => void;
  onStartNow: () => void;
  onTogglePause: () => void;
  onStop: () => void;
  onTestDrums: () => void;
  onExportJson: () => void;
}

export const FarmControlPanel: React.FC<FarmControlPanelProps> = React.memo(
  ({
    elapsedMs,
    farmState,
    hasRunOnce,
    onStartKey,
    onStartNow,
    onTogglePause,
    onStop,
    onTestDrums,
    onExportJson,
  }) => {
    const rightSlot = useMemo(
      () => (
        <button
          type="button"
          onClick={onExportJson}
          className="cursor-pointer rounded border border-[#fff4d4]/30 bg-[#3a2210]/45 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#fff4d4] transition-colors hover:bg-[#3a2210]/75 whitespace-nowrap"
        >
          Guardar .json
        </button>
      ),
      [onExportJson]
    );

    const isRunning = farmState === "farmeando" || farmState === "esperando";
    const isPaused = farmState === "en pausa";
    const chronoLabel = isRunning
      ? "En marcha"
      : isPaused
      ? "En pausa"
      : hasRunOnce
      ? "Finalizado"
      : "Listo";
    const chronoColor = isRunning
      ? "#2b6e1d"
      : isPaused
      ? "#a86c08"
      : "#3a2210";

    return (
      <Panel title="03 · ¡A FARMEAR!" rightSlot={rightSlot}>
        <button
          type="button"
          onClick={onStartKey}
          className="patapon-primary-btn flex h-12 w-full cursor-pointer items-center justify-center rounded-md border border-[#254d18] bg-[#3f7d2a] px-3 font-display text-xl font-bold tracking-wider text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.2),0_3px_8px_rgba(37,77,24,0.3)] transition-all duration-150 hover:bg-[#498f32] active:translate-y-px whitespace-nowrap"
        >
          ¡EMPEZAR!
        </button>
        <p className="mt-2 mb-0 text-xs leading-relaxed text-[#6e4724]">
          Luego toca TÚ los primeros comandos en PPSSPP: yo sigo después.
        </p>

        <div className="mt-3 grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={onStartNow}
            className="patapon-control-btn h-9 cursor-pointer rounded-md border border-[#96650a] bg-[#c98a14] px-2 text-xs font-semibold text-white transition-colors duration-150 hover:bg-[#d89618] whitespace-nowrap"
          >
            Empezar ya
          </button>
          <button
            type="button"
            onClick={onTogglePause}
            className="patapon-control-btn h-9 cursor-pointer rounded-md border border-[#214575] bg-[#2f5f9f] px-2 text-xs font-semibold text-white transition-colors duration-150 hover:bg-[#386eb5] whitespace-nowrap"
          >
            Pausa / Reanudar
          </button>
          <button
            type="button"
            onClick={onStop}
            className="patapon-control-btn h-9 cursor-pointer rounded-md border border-[#7d1812] bg-[#b3261e] px-2 text-xs font-semibold text-white transition-colors duration-150 hover:bg-[#9c2019] whitespace-nowrap"
          >
            ¡Detener!
          </button>
          <button
            type="button"
            onClick={onTestDrums}
            className="patapon-control-btn h-9 cursor-pointer rounded-md border border-[#5a3a1e] bg-[#7a4a22] px-2 text-xs font-semibold text-[#fff8e1] transition-colors duration-150 hover:bg-[#8f5729] whitespace-nowrap"
          >
            Probar tambores
          </button>
        </div>

        <div
          data-testid="session-stopwatch"
          className="mt-2.5 flex items-center justify-between gap-2 rounded-md border border-[#cbb47d] bg-[#e8d29c] px-3 py-1.5"
        >
          <div>
            <div className="font-mono text-[10px] font-bold tracking-[0.06em] text-[#5a3a1e] uppercase">
              Cronómetro de sesión
            </div>
            <div className="text-[11px] font-semibold" style={{ color: chronoColor }}>
              {chronoLabel}
            </div>
          </div>
          <div
            data-testid="session-stopwatch-value"
            className="font-mono text-xl font-extrabold tracking-wide tabular-nums"
            style={{ color: chronoColor }}
          >
            {formatearCronometro(elapsedMs)}
          </div>
        </div>
      </Panel>
    );
  }
);

