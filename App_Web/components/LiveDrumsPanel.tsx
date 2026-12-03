import React from "react";
import {
  BOTONES,
  TAMBOR,
  TECLAS,
  type DrumName,
  type RingQuality,
} from "../src/lib/patapon";
import { LiveDrums } from "./LiveDrums";
import { Panel } from "./Panel";

const DRUMS: readonly DrumName[] = ["pata", "pon", "chaka", "don"];

const FeverButtons: React.FC<{
  onFeverGood: () => void;
  onFeverLost: () => void;
}> = React.memo(({ onFeverGood, onFeverLost }) => (
  <div className="mt-2.5 grid grid-cols-2 gap-2">
    <button
      type="button"
      onClick={onFeverGood}
      className="patapon-control-btn h-8 cursor-pointer rounded-md border border-[#254d18] bg-[#3f7d2a] px-2 text-xs font-semibold text-white transition-colors duration-150 hover:bg-[#498f32] whitespace-nowrap"
    >
      Fever sigue bien
    </button>
    <button
      type="button"
      onClick={onFeverLost}
      className="patapon-control-btn h-8 cursor-pointer rounded-md border border-[#7d1812] bg-[#b3261e] px-2 text-xs font-semibold text-white transition-colors duration-150 hover:bg-[#9c2019] whitespace-nowrap"
    >
      Se perdió el Fever
    </button>
  </div>
));

const DrumKeyLegend: React.FC = React.memo(() => (
  <div className="mt-2.5 grid grid-cols-2 gap-1.5 text-xs">
    {DRUMS.map((d) => (
      <div
        key={d}
        className="flex items-center justify-between rounded border border-[#5a3a1e]/25 bg-[#fff8e1] px-2.5 py-1"
      >
        <span className="flex items-center gap-1.5 font-display text-xs font-bold tracking-wider text-[#3a2210]">
          <span
            className="inline-block h-2.5 w-2.5 rounded-full border border-[#120a06]/60"
            style={{ backgroundColor: TAMBOR[d][0] }}
          />
          {d.toUpperCase()}
        </span>
        <span className="font-mono text-[11px] font-medium text-[#6e4724]">
          Xbox <strong className="text-[#3a2210]">{BOTONES[d]}</strong> ·{" "}
          <strong className="text-[#3a2210]">
            {TECLAS[d].toUpperCase()}
          </strong>
        </span>
      </div>
    ))}
  </div>
));

interface LiveDrumsPanelProps {
  ringState: Record<DrumName, RingQuality>;
  flashing: Record<DrumName, boolean>;
  liveStatus: string;
  syncPct: number;
  syncMsg: string;
  onDrumClick: (drum: DrumName) => void;
  onFeverGood: () => void;
  onFeverLost: () => void;
}

export const LiveDrumsPanel: React.FC<LiveDrumsPanelProps> = React.memo(
  ({
    ringState,
    flashing,
    liveStatus,
    syncPct,
    syncMsg,
    onDrumClick,
    onFeverGood,
    onFeverLost,
  }) => (
    <Panel title="TAMBORES EN VIVO (MANDO XBOX)">
      <LiveDrums
        ringState={ringState}
        flashing={flashing}
        onDrumClick={onDrumClick}
      />

      <div
        data-testid="live-status"
        className="mt-2 rounded-md border border-[#5a3a1e]/20 bg-[#fff8e1]/85 px-3 py-1.5 text-center font-mono text-xs font-semibold tabular-nums text-[#9e211a]"
      >
        {liveStatus}
      </div>

      <div className="mt-2.5">
        <div className="h-3 w-full overflow-hidden rounded border border-[#6e4724]/60 bg-[#d8c690]">
          <div
            className="h-full transition-all duration-200"
            style={{
              width: `${syncPct}%`,
              backgroundColor:
                syncPct >= 75
                  ? "#3f7d2a"
                  : syncPct >= 45
                  ? "#c98a14"
                  : "#8e8e93",
            }}
          />
        </div>
        <div className="mt-1 flex items-center justify-between gap-2 text-[11px] font-medium text-[#6e4724]">
          <span>{syncMsg}</span>
          <span className="font-mono tabular-nums">{syncPct}%</span>
        </div>
      </div>

      <FeverButtons onFeverGood={onFeverGood} onFeverLost={onFeverLost} />
      <DrumKeyLegend />
    </Panel>
  )
);
