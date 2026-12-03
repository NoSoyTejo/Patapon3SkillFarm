import React from "react";
import { VELOCIDADES_TURBO } from "../src/lib/patapon";
import { Panel } from "./Panel";

const BPM_DELTAS = [-0.01, -0.001, 0.001, 0.01] as const;
const FASE_DELTAS = [-10, -2, 2, 10] as const;

interface BpmFieldProps {
  bpmInput: string;
  inputCls: string;
  stepperCls: string;
  onBpmChange: (val: string) => void;
  onBpmBlur: () => void;
  onAdjustBpm: (delta: number) => void;
}

const BpmField: React.FC<BpmFieldProps> = React.memo(
  ({ bpmInput, inputCls, stepperCls, onBpmChange, onBpmBlur, onAdjustBpm }) => (
    <div className="patapon-field-row grid grid-cols-[90px_1fr] items-center gap-2 sm:grid-cols-[100px_1fr]">
      <label htmlFor="bpm-input" className="whitespace-nowrap text-[#4a2e16]">
        BPM base
      </label>
      <div className="flex flex-wrap items-center gap-1.5">
        <input
          id="bpm-input"
          type="text"
          value={bpmInput}
          onChange={(e) => onBpmChange(e.target.value)}
          onBlur={onBpmBlur}
          className={`${inputCls} w-[76px]`}
        />
        <div className="flex items-center gap-1">
          {BPM_DELTAS.map((d) => (
            <button
              key={d}
              type="button"
              aria-label={`Ajustar BPM ${d > 0 ? `+${d}` : d}`}
              onClick={() => onAdjustBpm(d)}
              className={stepperCls}
            >
              {d > 0 ? `+${d}` : d}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
);

interface FaseFieldProps {
  faseInput: string;
  inputCls: string;
  stepperCls: string;
  onFaseChange: (val: string) => void;
  onFaseBlur: () => void;
  onAdjustFase: (deltaMs: number) => void;
}

const FaseField: React.FC<FaseFieldProps> = React.memo(
  ({
    faseInput,
    inputCls,
    stepperCls,
    onFaseChange,
    onFaseBlur,
    onAdjustFase,
  }) => {
    const parsedFase = parseFloat(faseInput.replace(",", "."));
    const isExtremeFase =
      Number.isFinite(parsedFase) && (parsedFase < -50 || parsedFase > 50);

    return (
      <div className="space-y-1">
        <div className="patapon-field-row grid grid-cols-[90px_1fr] items-center gap-2 sm:grid-cols-[100px_1fr]">
          <label htmlFor="fase-input" className="whitespace-nowrap text-[#4a2e16]">
            Fase (ms)
          </label>
          <div className="flex flex-wrap items-center gap-1.5">
            <input
              id="fase-input"
              type="text"
              aria-invalid={isExtremeFase}
              value={faseInput}
              onChange={(e) => onFaseChange(e.target.value)}
              onBlur={onFaseBlur}
              className={
                isExtremeFase
                  ? "patapon-input h-8 w-[76px] rounded-md border-2 border-[#b3261e] bg-[#fee2e2] px-2 text-center font-mono text-xs font-semibold tabular-nums text-[#b3261e] shadow-[inset_0_1px_2px_rgba(179,38,30,0.12)] transition-colors focus:border-[#b3261e]"
                  : `${inputCls} w-[76px]`
              }
            />
            <div className="flex items-center gap-1">
              {FASE_DELTAS.map((d) => (
                <button
                  key={d}
                  type="button"
                  aria-label={`Ajustar fase ${d > 0 ? `+${d}` : d} ms`}
                  onClick={() => onAdjustFase(d)}
                  className={stepperCls}
                >
                  {d > 0 ? `+${d}` : d}
                </button>
              ))}
            </div>
          </div>
        </div>
        {isExtremeFase && (
          <p
            role="alert"
            className="pl-[98px] text-[11px] font-medium leading-tight text-[#b3261e] sm:pl-[108px]"
          >
            Valor extremo (fuera de ±50 ms): poco realista para latencia de audio.
          </p>
        )}
      </div>
    );
  }
);

interface TurboFieldProps {
  velocidad: number;
  onSelectSpeed: (speed: number) => void;
}

const TurboField: React.FC<TurboFieldProps> = React.memo(
  ({ velocidad, onSelectSpeed }) => (
    <div className="patapon-field-row grid grid-cols-[90px_1fr] items-center gap-2 sm:grid-cols-[100px_1fr]">
      <span className="whitespace-nowrap text-[#4a2e16]">Turbo PPSSPP</span>
      <div
        role="group"
        aria-label="Selector de velocidad turbo PPSSPP"
        className="inline-flex w-fit flex-wrap items-center gap-1 rounded-md border border-[#6e4724]/50 bg-[#e5cc93] p-1"
      >
        {VELOCIDADES_TURBO.map((v) => {
          const active = Math.abs(velocidad - v) < 0.01;
          return (
            <button
              key={v}
              type="button"
              aria-label={`Velocidad ${v}x`}
              aria-pressed={active}
              onClick={() => onSelectSpeed(v)}
              className={`cursor-pointer rounded px-2.5 py-1 font-mono text-[11px] font-semibold tabular-nums transition-colors duration-150 whitespace-nowrap ${
                active
                  ? "bg-[#3f7d2a] text-white shadow-xs"
                  : "bg-transparent text-[#3a2210] hover:bg-[#fff8e1]/75"
              }`}
            >
              {v}x
            </button>
          );
        })}
      </div>
    </div>
  )
);

interface BattleSettingsPanelProps {
  bpmInput: string;
  faseInput: string;
  ncmdInput: number;
  ciclosInput: string;
  horasInput: string;
  velocidad: number;
  effBpm: number;
  sPerCmd: number;
  inputCls: string;
  stepperCls: string;
  onBpmChange: (val: string) => void;
  onBpmBlur: () => void;
  onAdjustBpm: (delta: number) => void;
  onFaseChange: (val: string) => void;
  onFaseBlur: () => void;
  onAdjustFase: (deltaMs: number) => void;
  onNcmdChange: (raw: string) => void;
  onCiclosChange: (val: string) => void;
  onHorasChange: (val: string) => void;
  onSelectSpeed: (speed: number) => void;
}

export const BattleSettingsPanel: React.FC<BattleSettingsPanelProps> =
  React.memo(
    ({
      bpmInput,
      faseInput,
      ncmdInput,
      ciclosInput,
      horasInput,
      velocidad,
      effBpm,
      sPerCmd,
      inputCls,
      stepperCls,
      onBpmChange,
      onBpmBlur,
      onAdjustBpm,
      onFaseChange,
      onFaseBlur,
      onAdjustFase,
      onNcmdChange,
      onCiclosChange,
      onHorasChange,
      onSelectSpeed,
    }) => (
      <Panel title="02 · AJUSTES DE BATALLA" expand>
        <div className="flex flex-1 flex-col gap-3 text-xs font-semibold">
          <BpmField
            bpmInput={bpmInput}
            inputCls={inputCls}
            stepperCls={stepperCls}
            onBpmChange={onBpmChange}
            onBpmBlur={onBpmBlur}
            onAdjustBpm={onAdjustBpm}
          />

          <FaseField
            faseInput={faseInput}
            inputCls={inputCls}
            stepperCls={stepperCls}
            onFaseChange={onFaseChange}
            onFaseBlur={onFaseBlur}
            onAdjustFase={onAdjustFase}
          />

          <div className="patapon-field-row grid grid-cols-[90px_1fr] items-center gap-2 sm:grid-cols-[100px_1fr]">
            <label
              htmlFor="ncmd-input"
              className="whitespace-nowrap text-[#4a2e16]"
            >
              Toco al inicio
            </label>
            <div className="flex items-center gap-2">
              <input
                id="ncmd-input"
                type="number"
                min={1}
                max={3}
                value={ncmdInput}
                onChange={(e) => onNcmdChange(e.target.value)}
                className={`${inputCls} w-14`}
              />
              <span className="font-medium text-[#6e4724]">comando(s)</span>
            </div>
          </div>

          <div className="patapon-field-row grid grid-cols-[90px_1fr] items-center gap-2 sm:grid-cols-[100px_1fr]">
            <label
              htmlFor="ciclos-input"
              className="whitespace-nowrap text-[#4a2e16]"
            >
              Parar tras
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1.5">
                <input
                  id="ciclos-input"
                  type="text"
                  aria-label="Parar tras cantidad de comandos"
                  value={ciclosInput}
                  onChange={(e) => onCiclosChange(e.target.value)}
                  className={`${inputCls} w-14`}
                />
                <span className="font-medium text-[#6e4724]">cmd</span>
              </div>
              <div className="flex items-center gap-1.5">
                <input
                  id="horas-input"
                  type="text"
                  aria-label="Parar tras cantidad de horas"
                  value={horasInput}
                  onChange={(e) => onHorasChange(e.target.value)}
                  className={`${inputCls} w-12`}
                />
                <span className="font-medium text-[#6e4724]">h (0 = ∞)</span>
              </div>
            </div>
          </div>

          <TurboField velocidad={velocidad} onSelectSpeed={onSelectSpeed} />

          <div className="mt-auto rounded-md border border-[#5a3a1e]/25 bg-[#e8d29c]/80 px-3 py-2.5 text-[11px] font-medium leading-relaxed text-[#5a3a1e]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#5a3a1e]/15 pb-1.5 font-mono font-semibold tabular-nums text-[#3a2210]">
              <span>Ritmo efectivo: {effBpm.toFixed(1)} BPM</span>
              <span>{sPerCmd.toFixed(2)} s/cmd</span>
            </div>
            <p className="mt-1.5 mb-0">
              En PPSSPP fija{" "}
              <strong className="font-semibold text-[#3a2210]">
                Velocidad alternativa = {Math.round(velocidad * 100)}%
              </strong>{" "}
              (evita 0% ilimitado para mantener el Fever).
            </p>
          </div>
        </div>
      </Panel>
    )
  );
