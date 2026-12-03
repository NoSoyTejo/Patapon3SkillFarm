export type FeverSoundEvent = "recuperado" | "perdido" | "habilidad";

let sharedCtx: AudioContext | null = null;

function getAudioContext(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const Ctor =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext })
      .webkitAudioContext;
  if (!Ctor) return null;
  if (!sharedCtx || sharedCtx.state === "closed") {
    sharedCtx = new Ctor();
  }
  if (sharedCtx.state === "suspended") {
    sharedCtx.resume().catch(() => {});
  }
  return sharedCtx;
}

/**
 * Genera un breve tono de aviso con la Web Audio API del navegador cuando se
 * pierde/recupera el estado Fever o se detecta una subida de habilidad.
 */
export function reproducirTonoFever(tipo: FeverSoundEvent): void {
  try {
    const ctx = getAudioContext();
    if (!ctx) return;

    const now = ctx.currentTime;
    const tones =
      tipo === "habilidad"
        ? [
            { freq: 880, start: 0, dur: 0.06, type: "sine" as const },
            { freq: 1174.66, start: 0.065, dur: 0.08, type: "sine" as const },
          ]
        : tipo === "recuperado"
        ? [
            { freq: 523.25, start: 0, dur: 0.06, type: "sine" as const },
            { freq: 659.25, start: 0.065, dur: 0.08, type: "sine" as const },
          ]
        : [
            { freq: 392.0, start: 0, dur: 0.065, type: "triangle" as const },
            { freq: 293.66, start: 0.07, dur: 0.085, type: "triangle" as const },
          ];

    for (const t of tones) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = t.type;
      osc.frequency.setValueAtTime(t.freq, now + t.start);

      gain.gain.setValueAtTime(0.0001, now + t.start);
      gain.gain.exponentialRampToValueAtTime(0.04, now + t.start + 0.012);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + t.start + t.dur);

      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + t.start);
      osc.stop(now + t.start + t.dur + 0.01);
    }
  } catch {
    // Ignorar errores de política de autoplay o ausencia de Web Audio API
  }
}
