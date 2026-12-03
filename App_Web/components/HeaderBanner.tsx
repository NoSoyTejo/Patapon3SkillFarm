import React from "react";
import { PALETTE } from "../src/lib/patapon";
import type { IaPrecisionSummary } from "../src/lib/rhythmMath";

const WARRIOR_X = [790, 848, 906, 964, 1022];

interface HeaderBannerProps {
  iaPrecision?: IaPrecisionSummary | null;
}

export const HeaderBanner: React.FC<HeaderBannerProps> = React.memo(
  ({ iaPrecision = null }) => {
    const precisionColor =
      iaPrecision === null
        ? "#ffd27a"
        : iaPrecision.precisionPct >= 85
        ? "#7ee787"
        : iaPrecision.precisionPct >= 65
        ? "#ffd27a"
        : "#ff9b85";

    return (
      <header
        className="relative flex min-h-[96px] w-full items-center overflow-hidden border-b-2 border-[#6e4624] px-4 py-3 sm:px-6"
        style={{
          background:
            "linear-gradient(180deg, #521515 0%, #98421b 56%, #ee9f27 100%)",
        }}
        aria-label="Patapon 3 DXD Auto-Farm Banner"
      >
        {/* Horizonte, sol y guerreros Patapon posicionados a la derecha sin solapar el texto */}
        <svg
          viewBox="0 0 1200 96"
          preserveAspectRatio="xMaxYMid slice"
          className="pointer-events-none absolute inset-0 h-full w-full opacity-95"
          aria-hidden="true"
        >
          {/* Resplandor y sol */}
          <circle cx={1075} cy={92} r={86} fill="#fbd36b" fillOpacity={0.22} />
          <circle
            cx={1075}
            cy={94}
            r={64}
            fill="#ffe9a8"
            stroke="#fbd36b"
            strokeWidth={4}
          />

          {/* Colinas en silueta */}
          <polygon
            points="0,96 0,76 160,64 330,78 520,62 690,74 860,60 1000,72 1110,56 1200,68 1200,96"
            fill={PALETTE.NEGRO}
          />

          {/* 5 Guerreros Patapon (solo >= sm para evitar ruido visual en móvil) */}
          <g className="hidden sm:inline">
            {WARRIOR_X.map((x) => {
              const y = 58;
              const s = 0.68;
              return (
                <g key={x}>
                  <line
                    x1={x + 16 * s}
                    y1={y - 26 * s}
                    x2={x + 16 * s}
                    y2={y + 22 * s}
                    stroke={PALETTE.NEGRO}
                    strokeWidth={2.2}
                  />
                  <polygon
                    points={`${x + 16 * s},${y - 39 * s} ${x + 11.5 * s},${
                      y - 25 * s
                    } ${x + 20.5 * s},${y - 25 * s}`}
                    fill={PALETTE.NEGRO}
                  />
                  <circle cx={x} cy={y} r={14 * s} fill={PALETTE.NEGRO} />
                  <circle cx={x} cy={y - 1 * s} r={9 * s} fill={PALETTE.CREMA} />
                  <circle
                    cx={x + 1.5 * s}
                    cy={y - 1 * s}
                    r={4 * s}
                    fill={PALETTE.NEGRO}
                  />
                  <rect
                    x={x - 8 * s}
                    y={y + 14 * s}
                    width={5 * s}
                    height={11 * s}
                    fill={PALETTE.NEGRO}
                  />
                  <rect
                    x={x + 3 * s}
                    y={y + 14 * s}
                    width={5 * s}
                    height={11 * s}
                    fill={PALETTE.NEGRO}
                  />
                </g>
              );
            })}
          </g>
        </svg>

        {/* Scrim sutil a la izquierda para contraste garantizado sobre cualquier tamaño */}
        <div
          className="pointer-events-none absolute inset-y-0 left-0 w-full bg-gradient-to-r from-[#240b08]/85 via-[#3d140d]/55 to-transparent sm:w-2/3"
          aria-hidden="true"
        />

        {/* Bloque de título limpio + lectura de precisión IA */}
        <div className="relative z-10 mx-auto flex w-full max-w-[1300px] flex-wrap items-center justify-between gap-3">
          <div className="max-w-[640px]">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
              <h1
                className="m-0 font-display text-3xl font-extrabold leading-none tracking-[0.05em] text-[#fff4d4] sm:text-4xl"
                style={{ textShadow: "0 2px 6px rgba(18, 10, 6, 0.85)" }}
              >
                AUTO-FARM
              </h1>
              <span className="font-mono text-xs font-semibold tracking-wide text-[#ffd27a]/95">
                PATAPON 3 DXD · WINDOWS + PPSSPP
              </span>
            </div>
            <p
              className="mt-1.5 text-xs font-medium leading-snug text-[#ffe8b8] sm:text-[13px]"
              style={{ textShadow: "0 1px 3px rgba(18, 10, 6, 0.8)" }}
            >
              Configurador de redobles, sincronía WASAPI y paquete compilable (.exe / .pyw)
            </p>
          </div>

          {iaPrecision !== null && (
            <div
              data-testid="ia-precision-readout"
              className="flex flex-col items-end rounded-md border border-[#ffd27a]/45 bg-[#240b08]/85 px-3 py-1.5 text-right shadow-sm backdrop-blur-xs"
            >
              <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.08em] text-[#ffd27a]/90">
                Precisión IA
              </span>
              <span
                className="font-mono text-lg font-extrabold leading-tight tabular-nums"
                style={{ color: precisionColor }}
              >
                {iaPrecision.precisionPct}%
              </span>
              <span className="font-mono text-[10px] tabular-nums text-[#ffe8b8]/90">
                deriva media ±{iaPrecision.derivaPromedioMs.toFixed(1)} ms
              </span>
            </div>
          )}
        </div>
      </header>
    );
  }
);

