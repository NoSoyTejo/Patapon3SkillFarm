import React from "react";
import type { SkillUpAction } from "../src/lib/patapon";
import type { MemoryBanditProfile } from "../src/lib/rhythmMath";
import { Panel } from "./Panel";

interface TunerPanelProps {
  usarAudio: boolean;
  autoBpm: boolean;
  iaAuto: boolean;
  soundEnabled: boolean;
  habilidadDetect: boolean;
  accionHabilidad: SkillUpAction;
  isStopped: boolean;
  farmState: "parado" | "esperando" | "farmeando" | "en pausa" | "probando";
  cmdsEnVentana: number;
  minCmdsWindow: number;
  skillProgressPct: number;
  confidenceThresholdPct: number;
  iaProfile: MemoryBanditProfile | undefined;
  iaStatus: string;
  onToggleAudio: (checked: boolean) => void;
  onToggleAutoBpm: (checked: boolean) => void;
  onToggleIaAuto: (checked: boolean) => void;
  onToggleSoundEnabled: (checked: boolean) => void;
  onToggleHabilidadDetect: (checked: boolean) => void;
  onChangeAccionHabilidad: (accion: SkillUpAction) => void;
  onSimulateSkillUp: () => void;
}

export const TunerPanel: React.FC<TunerPanelProps> = React.memo(
  ({
    usarAudio,
    autoBpm,
    iaAuto,
    soundEnabled,
    habilidadDetect,
    accionHabilidad,
    isStopped,
    farmState,
    cmdsEnVentana,
    minCmdsWindow,
    skillProgressPct,
    confidenceThresholdPct,
    iaProfile,
    iaStatus,
    onToggleAudio,
    onToggleAutoBpm,
    onToggleIaAuto,
    onToggleSoundEnabled,
    onToggleHabilidadDetect,
    onChangeAccionHabilidad,
    onSimulateSkillUp,
  }) => {
    const windowReady =
      farmState === "farmeando" &&
      cmdsEnVentana >= minCmdsWindow &&
      skillProgressPct >= 1.5;
    return (
    <Panel title="AFINADOR DE RITMO Y PPSSPP" expand>
      <div className="space-y-2">
        <label className="patapon-tuner-card flex cursor-pointer items-start gap-2.5 rounded-md border border-[#5a3a1e]/20 bg-[#fff8e1]/70 px-3 py-2 text-xs font-semibold text-[#3a2210] transition-colors hover:bg-[#fff8e1]">
          <input
            type="checkbox"
            checked={usarAudio}
            onChange={(e) => onToggleAudio(e.target.checked)}
            className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer accent-[#3f7d2a]"
          />
          <span>Sincronizar con el audio del juego (WASAPI anti-deriva)</span>
        </label>

        <label className="patapon-tuner-card flex cursor-pointer items-start gap-2.5 rounded-md border border-[#5a3a1e]/20 bg-[#fff8e1]/70 px-3 py-2 text-xs font-semibold text-[#3a2210] transition-colors hover:bg-[#fff8e1]">
          <input
            type="checkbox"
            checked={autoBpm}
            onChange={(e) => onToggleAutoBpm(e.target.checked)}
            className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer accent-[#3f7d2a]"
          />
          <span>Aplicar el BPM automático / FLL (recomendado)</span>
        </label>

        <label className="patapon-tuner-card flex cursor-pointer items-start gap-2.5 rounded-md border border-[#5a3a1e]/20 bg-[#fff8e1]/70 px-3 py-2 text-xs font-semibold text-[#3a2210] transition-colors hover:bg-[#fff8e1]">
          <input
            type="checkbox"
            checked={iaAuto}
            onChange={(e) => onToggleIaAuto(e.target.checked)}
            className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer accent-[#3f7d2a]"
          />
          <span>Piloto IA autónomo (visión de movimientos + aprendizaje)</span>
        </label>

        <label className="patapon-tuner-card flex cursor-pointer items-start gap-2.5 rounded-md border border-[#5a3a1e]/20 bg-[#fff8e1]/70 px-3 py-2 text-xs font-semibold text-[#3a2210] transition-colors hover:bg-[#fff8e1]">
          <input
            type="checkbox"
            checked={soundEnabled}
            onChange={(e) => onToggleSoundEnabled(e.target.checked)}
            className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer accent-[#3f7d2a]"
          />
          <span>Notificaciones sonoras al perder o recuperar el Fever</span>
        </label>

        <div className="patapon-tuner-card rounded-md border border-[#5a3a1e]/25 bg-[#fff8e1]/85 px-3 py-2">
          <label className="flex cursor-pointer items-start gap-2.5 text-xs font-semibold text-[#3a2210]">
            <input
              type="checkbox"
              checked={habilidadDetect}
              onChange={(e) => onToggleHabilidadDetect(e.target.checked)}
              className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer accent-[#3f7d2a]"
            />
            <span>
              Detectar subida de habilidad (Madwig QoL en pantalla + audio)
            </span>
          </label>

          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <label
              htmlFor="skill-action-select"
              className="whitespace-nowrap text-[11px] font-semibold text-[#6e4724]"
            >
              Al subir:
            </label>
            <select
              id="skill-action-select"
              value={accionHabilidad}
              disabled={!habilidadDetect}
              onChange={(e) =>
                onChangeAccionHabilidad(e.target.value as SkillUpAction)
              }
              className="patapon-select h-7 min-w-[155px] flex-1 cursor-pointer rounded border border-[#6e4724]/70 bg-[#fffaf0] px-2 text-[11px] font-semibold text-[#3a2210] disabled:cursor-not-allowed disabled:opacity-55"
            >
              <option value="pausar">Pausar y avisar</option>
              <option value="siguiente">Siguiente comando (cola)</option>
              <option value="detener">Detener auto-farm</option>
              <option value="avisar">Solo avisar (seguir)</option>
            </select>
            <button
              type="button"
              disabled={!habilidadDetect}
              onClick={onSimulateSkillUp}
              className="patapon-control-btn h-7 shrink-0 cursor-pointer rounded border border-[#5a3a1e]/75 bg-[#c98a14] px-2.5 text-[11px] font-bold text-white transition-colors hover:bg-[#d89618] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Simular subida
            </button>
          </div>
          <div
            data-testid="skill-window-status"
            className={`mt-1.5 font-mono text-[10px] font-semibold tabular-nums ${
              windowReady ? "text-[#3f7d2a]" : "text-[#6e4724]"
            }`}
          >
            {farmState === "farmeando"
              ? windowReady
                ? `Ventana lista (${cmdsEnVentana}/${minCmdsWindow} cmd) · progreso CS ${skillProgressPct.toFixed(1)}% · umbral ≥${confidenceThresholdPct}%`
                : `Validando ventana: ${Math.min(cmdsEnVentana, minCmdsWindow)}/${minCmdsWindow} cmd · progreso CS ${skillProgressPct.toFixed(1)}% · umbral ≥${confidenceThresholdPct}%`
              : `Requiere farmeo activo · ventana mín. ${minCmdsWindow} cmd · confianza ≥${confidenceThresholdPct}%`}
          </div>
        </div>
      </div>

      <div className="mt-3 flex flex-1 flex-col justify-between gap-2 text-[11px] leading-relaxed text-[#3a2210]">
        <div
          data-testid="ia-status"
          className="rounded-md border border-[#5a3a1e]/20 bg-[#fff8e1]/80 px-3 py-2 font-mono tabular-nums text-[#3a2210]"
        >
          <strong className="font-sans font-semibold text-[#3a2210]">
            IA visual y memoria:
          </strong>{" "}
          {iaAuto
            ? iaProfile && isStopped
              ? `Aprendido: mejor racha ${iaProfile.mejorRacha} cmd · ${iaProfile.experiencias} exp`
              : iaStatus
            : "Desactivada (solo WASAPI + FLL manual)"}
        </div>
        <div className="rounded-md border border-[#5a3a1e]/15 bg-[#e8d29c]/60 px-3 py-2">
          <strong className="font-semibold text-[#3a2210]">
            Anti-deriva comando ~30:
          </strong>{" "}
          WASAPI loopback (PLL/FLL) + visión GDI de movimiento/Fever y memoria
          local por velocidad (<code className="font-mono">autofarm_ia_memoria.json</code>).
        </div>
        <div className="rounded-md border border-[#5a3a1e]/15 bg-[#e8d29c]/60 px-3 py-2">
          <strong className="font-semibold text-[#3a2210]">Enlace PPSSPP:</strong>{" "}
          el .exe detecta <code className="font-mono">PPSSPPWnd</code>, avisa si
          está minimizada y trae foco con 1 clic.
        </div>
      </div>
    </Panel>
    );
  }
);
