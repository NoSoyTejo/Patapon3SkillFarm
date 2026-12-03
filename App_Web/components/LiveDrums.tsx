import React, { useEffect, useState } from "react";
import {
  ARCO,
  COLOR_ARO,
  PALETTE,
  TAMBOR,
  TECLAS,
  type DrumName,
  type RingQuality,
} from "../src/lib/patapon";

interface LiveDrumsProps {
  ringState: Record<DrumName, RingQuality>;
  flashing: Record<DrumName, boolean>;
  onDrumClick: (drum: DrumName) => void;
}

const DRUMS: readonly DrumName[] = ["pata", "pon", "chaka", "don"];
const SEGMENTS = [0, 1, 2, 3, 4, 5] as const;

function describeArc(
  cx: number,
  cy: number,
  r: number,
  startAngle: number,
  endAngle: number
): string {
  const rad = (deg: number) => (deg * Math.PI) / 180;
  const x1 = cx + r * Math.cos(rad(startAngle));
  const y1 = cy - r * Math.sin(rad(startAngle));
  const x2 = cx + r * Math.cos(rad(endAngle));
  const y2 = cy - r * Math.sin(rad(endAngle));
  return `M ${x1} ${y1} A ${r} ${r} 0 0 0 ${x2} ${y2}`;
}

// Caché precomputada para ángulo 0 (evita trigonometría en cada golpe normal)
const STATIC_ARC_PATHS: Record<DrumName, readonly string[]> = {
  pata: SEGMENTS.map((k) => describeArc(51, 48, 35, k * 60, k * 60 + 55)),
  pon: SEGMENTS.map((k) => describeArc(149, 48, 35, k * 60, k * 60 + 55)),
  chaka: SEGMENTS.map((k) => describeArc(247, 48, 35, k * 60, k * 60 + 55)),
  don: SEGMENTS.map((k) => describeArc(345, 48, 35, k * 60, k * 60 + 55)),
};

const DrumGradients: React.FC = React.memo(() => (
  <defs>
    {DRUMS.map((nombre) => (
      <radialGradient
        key={`grad-${nombre}`}
        id={`drum-grad-${nombre}`}
        cx="35%"
        cy="30%"
        r="70%"
      >
        <stop offset="0%" stopColor={TAMBOR[nombre][1]} stopOpacity="0.95" />
        <stop offset="55%" stopColor={TAMBOR[nombre][0]} />
        <stop offset="100%" stopColor={TAMBOR[nombre][0]} />
      </radialGradient>
    ))}
  </defs>
));

const DrumSymbol: React.FC<{ nombre: DrumName; cx: number; cy: number }> =
  React.memo(({ nombre, cx, cy }) => {
    if (nombre === "pata") {
      return (
        <rect
          x={cx - 9.5}
          y={cy - 9.5}
          width={19}
          height={19}
          rx={1.5}
          fill="none"
          stroke="#ffffff"
          strokeWidth={3.6}
        />
      );
    }
    if (nombre === "pon") {
      return (
        <circle
          cx={cx}
          cy={cy}
          r={10.5}
          fill="none"
          stroke="#ffffff"
          strokeWidth={3.6}
        />
      );
    }
    if (nombre === "chaka") {
      return (
        <polygon
          points={`${cx},${cy - 11.5} ${cx - 11.5},${cy + 9} ${cx + 11.5},${
            cy + 9
          }`}
          fill="none"
          stroke="#ffffff"
          strokeLinejoin="round"
          strokeWidth={3.6}
        />
      );
    }
    return (
      <g stroke="#ffffff" strokeWidth={4.2} strokeLinecap="round">
        <line x1={cx - 9.5} y1={cy - 9.5} x2={cx + 9.5} y2={cy + 9.5} />
        <line x1={cx - 9.5} y1={cy + 9.5} x2={cx + 9.5} y2={cy - 9.5} />
      </g>
    );
  });

const DrumRing: React.FC<{
  nombre: DrumName;
  cx: number;
  cy: number;
  quality: RingQuality;
  rainbowAngle: number;
}> = React.memo(({ nombre, cx, cy, quality, rainbowAngle }) => {
  const staticPaths = STATIC_ARC_PATHS[nombre];
  const isRainbow = quality === "arcoiris";
  return (
    <>
      {SEGMENTS.map((k) => {
        const d =
          isRainbow && rainbowAngle !== 0
            ? describeArc(
                cx,
                cy,
                35,
                (k * 60 + rainbowAngle) % 360,
                (k * 60 + rainbowAngle) % 360 + 55
              )
            : staticPaths[k];
        const stroke = isRainbow
          ? ARCO[k]
          : COLOR_ARO[quality] ?? COLOR_ARO.neutro;
        return (
          <path
            key={k}
            d={d}
            fill="none"
            stroke={stroke}
            strokeWidth={5.5}
            strokeLinecap="round"
          />
        );
      })}
    </>
  );
});

interface DrumPadProps {
  nombre: DrumName;
  cx: number;
  quality: RingQuality;
  isFlash: boolean;
  rainbowAngle: number;
  onDrumClick: (drum: DrumName) => void;
}

const DrumPad: React.FC<DrumPadProps> = React.memo(
  ({ nombre, cx, quality, isFlash, rainbowAngle, onDrumClick }) => {
    const cy = 48;
    const drumFill = isFlash
      ? TAMBOR[nombre][1]
      : `url(#drum-grad-${nombre})`;

    return (
      <g
        role="button"
        tabIndex={0}
        aria-label={`Tambor ${nombre.toUpperCase()} (tecla ${TECLAS[
          nombre
        ].toUpperCase()})`}
        onClick={() => onDrumClick(nombre)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onDrumClick(nombre);
          }
        }}
        style={{
          transform: isFlash ? "scale(0.95)" : "scale(1)",
          transformOrigin: `${cx}px ${cy}px`,
          transition: "transform 110ms cubic-bezier(0.16, 1, 0.3, 1)",
        }}
        className="cursor-pointer rounded-full outline-none"
      >
        {isFlash && (
          <circle
            cx={cx}
            cy={cy}
            r={41}
            fill={TAMBOR[nombre][1]}
            fillOpacity={0.28}
          />
        )}

        <DrumRing
          nombre={nombre}
          cx={cx}
          cy={cy}
          quality={quality}
          rainbowAngle={rainbowAngle}
        />

        <circle
          cx={cx}
          cy={cy}
          r={26}
          fill={drumFill}
          stroke={PALETTE.NEGRO}
          strokeWidth={2.5}
        />
        <circle
          cx={cx}
          cy={cy}
          r={23.5}
          fill="none"
          stroke="#ffffff"
          strokeOpacity={0.26}
          strokeWidth={1.2}
        />

        <DrumSymbol nombre={nombre} cx={cx} cy={cy} />

        <text
          x={cx}
          y={104}
          textAnchor="middle"
          fill={PALETTE.TINTA}
          fontFamily='"Barlow Condensed", Impact, sans-serif'
          fontWeight="700"
          fontSize="13.5"
          letterSpacing="0.04em"
        >
          {nombre.toUpperCase()} · {TECLAS[nombre].toUpperCase()}
        </text>
      </g>
    );
  }
);

export const LiveDrums: React.FC<LiveDrumsProps> = React.memo(
  ({ ringState, flashing, onDrumClick }) => {
    const [angle, setAngle] = useState(0);

    const hasRainbow = DRUMS.some((d) => ringState[d] === "arcoiris");

    useEffect(() => {
      if (!hasRainbow) return;
      const id = window.setInterval(() => {
        setAngle((prev) => (prev + 14) % 360);
      }, 90);
      return () => clearInterval(id);
    }, [hasRainbow]);

    return (
      <div className="mx-auto w-full max-w-[396px] select-none">
        <svg
          viewBox="0 0 396 116"
          className="block w-full overflow-visible"
          aria-label="Tambores en vivo"
        >
          <DrumGradients />

          {DRUMS.map((nombre, i) => {
            const quality = ringState[nombre];
            return (
              <DrumPad
                key={nombre}
                nombre={nombre}
                cx={51 + i * 98}
                quality={quality}
                isFlash={flashing[nombre]}
                rainbowAngle={quality === "arcoiris" ? angle : 0}
                onDrumClick={onDrumClick}
              />
            );
          })}
        </svg>
      </div>
    );
  }
);
