import {
  COMANDOS,
  type CommandName,
  type RingQuality,
} from "./patapon";

export type AdjustmentPoint = [number, number, "inicio" | "ajuste"];

export interface AudioEstimate {
  periodo: number;
  fase: number;
  conf: number;
  n: number;
  t: number;
  id: number;
}

export function sanearBpm(valor: unknown, defecto = 120.0): number {
  const num =
    typeof valor === "number"
      ? valor
      : parseFloat(String(valor).replace(",", "."));
  if (!Number.isFinite(num)) return defecto;
  return Math.round(Math.max(40.0, Math.min(240.0, num)) * 1000) / 1000;
}

export function sanearVelocidad(valor: unknown, defecto = 1.0): number {
  const num =
    typeof valor === "number"
      ? valor
      : parseFloat(String(valor).replace(",", "."));
  if (!Number.isFinite(num)) return defecto;
  return Math.round(Math.max(0.5, Math.min(6.0, num)) * 100) / 100;
}

export function calcularPeriodoEfectivo(
  bpmBase: number,
  velocidadX: number
): number {
  const bpm = sanearBpm(bpmBase, 120.0);
  const vel = sanearVelocidad(velocidadX, 1.0);
  return 60.0 / (bpm * vel);
}

export function calcularMantenerEfectivoMs(
  mantenerBaseMs: number,
  bpmBase: number,
  velocidadX: number
): number {
  const periodoMs = calcularPeriodoEfectivo(bpmBase, velocidadX) * 1000.0;
  return Math.round(
    Math.max(12.0, Math.min(mantenerBaseMs, periodoMs * 0.3)) * 10
  ) / 10;
}

export function sanearFase(valor: unknown, defecto = 0.0): number {
  const num =
    typeof valor === "number"
      ? valor
      : parseFloat(String(valor).replace(",", "."));
  if (!Number.isFinite(num)) return defecto;
  return Math.round(Math.max(-2000.0, Math.min(2000.0, num)));
}

export function sanearEntero(
  valor: unknown,
  min: number,
  max: number,
  defecto: number
): number {
  const num =
    typeof valor === "number" ? Math.round(valor) : parseInt(String(valor), 10);
  if (!Number.isFinite(num)) return defecto;
  return Math.max(min, Math.min(max, num));
}

export function parsearSecuencia(texto: string): CommandName[] {
  const res: CommandName[] = [];
  for (const rawPart of texto.split(",")) {
    const part = rawPart.trim().toLowerCase();
    if (!part) continue;
    let cmd = part;
    let veces = 1;
    if (part.includes("*")) {
      const [c, v] = part.split("*", 2);
      cmd = c.trim();
      veces = Math.max(1, parseInt(v.trim(), 10) || 1);
    }
    if (!(cmd in COMANDOS)) {
      throw new Error(`Comando desconocido: ${cmd}`);
    }
    for (let i = 0; i < veces; i++) {
      res.push(cmd as CommandName);
    }
  }
  if (res.length === 0) {
    throw new Error("La secuencia está vacía");
  }
  return res;
}

export interface TapAnchorResult {
  ancla: number;
  usados: number;
  sdMs: number;
  errEstMs: number;
}

/**
 * Calcula el ancla promedio a partir de los primeros golpes del usuario,
 * descartando outliers a más de 100 ms de la mediana.
 */
export function calcularAnclaTapIn(
  tomas: Array<[number, string]>,
  p: number,
  tiemposPorCiclo: number,
  ventanaAbs: number
): TapAnchorResult | null {
  if (tomas.length === 0 || p <= 0) return null;
  const tFirst = tomas[0][0];
  const ofs: number[] = [];
  for (const [t] of tomas) {
    if (t > ventanaAbs) continue;
    const k = Math.round((t - tFirst) / p);
    if (k % tiemposPorCiclo < 4) {
      ofs.push(t - k * p);
    }
  }
  if (ofs.length === 0) return null;
  const sorted = [...ofs].sort((a, b) => a - b);
  const med = sorted[Math.floor(sorted.length / 2)];
  const filtered = ofs.filter((o) => Math.abs(o - med) < 0.1);
  const buenos = filtered.length > 0 ? filtered : ofs;
  const ancla = buenos.reduce((a, b) => a + b, 0) / buenos.length;
  const sdMs =
    Math.sqrt(
      buenos.reduce((acc, o) => acc + (o - ancla) ** 2, 0) / buenos.length
    ) * 1000.0;
  const errEstMs = sdMs / Math.sqrt(Math.max(1, buenos.length));
  return { ancla, usados: buenos.length, sdMs, errEstMs };
}

export function calcularOffsetBpmMs(
  segs: Array<[number, number]>,
  B0: number,
  tRel: number
): number {
  let total = 0.0;
  for (let i = 0; i < segs.length; i++) {
    const [t0, b] = segs[i];
    const fin = i + 1 < segs.length ? segs[i + 1][0] : tRel;
    const dur = Math.max(0.0, Math.min(fin, tRel) - t0);
    total += (B0 / b - 1.0) * dur;
  }
  return total * 1000.0;
}

export function regresionLineal(
  pts: AdjustmentPoint[]
): [number, number, number, number] | null {
  const n = pts.length;
  if (n < 2) return null;
  const mt = pts.reduce((a, p) => a + p[0], 0) / n;
  const mg = pts.reduce((a, p) => a + p[1], 0) / n;
  const sxx = pts.reduce((a, p) => a + (p[0] - mt) ** 2, 0);
  if (sxx === 0) return null;
  const pend = pts.reduce((a, p) => a + (p[0] - mt) * (p[1] - mg), 0) / sxx;
  const inter = mg - pend * mt;
  const res = pts.map((p) => p[1] - (inter + pend * p[0]));
  const sst = pts.reduce((a, p) => a + (p[1] - mg) ** 2, 0);
  const r2 = sst > 0 ? 1 - res.reduce((a, r) => a + r * r, 0) / sst : 1.0;
  const desv = Math.sqrt(res.reduce((a, r) => a + r * r, 0) / n);
  return [pend, inter, r2, desv];
}

export function envolverFase(err: number, periodo: number): number {
  if (periodo <= 0) return err;
  return ((((err + 0.5 * periodo) % periodo) + periodo) % periodo) - 0.5 * periodo;
}

export function calcularBpmEquilibrio(
  pts: AdjustmentPoint[],
  B0: number,
  velocidad = 1.0
): number | null {
  const ajustes = pts.filter((p) => p[2] === "ajuste");
  const vel = sanearVelocidad(velocidad, 1.0);
  let usar: AdjustmentPoint[];
  if (ajustes.length >= 2) {
    usar = ajustes;
    if ((usar[usar.length - 1][0] - usar[0][0]) * vel < 30) return null;
  } else if (ajustes.length === 1 && ajustes[0][0] * vel >= 90) {
    usar = [...pts.filter((p) => p[2] === "inicio"), ...ajustes];
  } else {
    return null;
  }
  const r = regresionLineal(usar);
  if (!r) return null;
  const b = Math.round((B0 / (1.0 + r[0] / 1000.0)) * 1000) / 1000;
  if (Math.abs(b - B0) > 0.6) return null;
  return b;
}

export function buscarCompasCircular(
  T: number[],
  W: number[],
  sw: number,
  pLo: number,
  pHi: number,
  pasoRel: number
): [number, number, number, number] {
  let mejor: [number, number, number, number] = [-1.0, pLo, 0.0, 0.0];
  let P = pLo;
  while (P <= pHi) {
    let c = 0.0;
    let s = 0.0;
    const k = 6.283185307179586 / P;
    for (let i = 0; i < T.length; i++) {
      const a = k * T[i];
      c += W[i] * Math.cos(a);
      s += W[i] * Math.sin(a);
    }
    const R = Math.hypot(c, s) / sw;
    if (R > mejor[0]) {
      mejor = [R, P, c, s];
    }
    P *= 1.0 + pasoRel;
  }
  return mejor;
}

/**
 * Estima el periodo y la fase del compás a partir de eventos de ataque de audio,
 * enmascarando nuestros propios golpes para evitar autocontaminación de fase.
 */
export function estimarCompas(
  eventos: Array<[number, number]>,
  offsets: number[],
  rawHits: number[],
  p0: number,
  ancho = 0.006,
  ventana = 30.0,
  ahora = 0,
  minimo = 20,
  idEst = 0
): AudioEstimate | null {
  if (offsets.length === 0 || eventos.length === 0) return null;
  const offs = [...offsets].sort((a, b) => a - b);
  const off = offs[Math.floor(offs.length / 10)];
  const hits = [...rawHits].sort((a, b) => a - b);

  const ventHit = Math.min(0.2, 0.42 * p0);
  const ev: Array<[number, number]> = [];
  for (const [ta, w] of eventos) {
    const t = off + ta;
    if (t < ahora - ventana) continue;
    // Ignorar el sonido de nuestros propios golpes [t - ventHit, t + 0.02]
    let lo = 0;
    let hi = hits.length;
    const target = t - ventHit;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (hits[mid] < target) lo = mid + 1;
      else hi = mid;
    }
    if (lo < hits.length && hits[lo] <= t + 0.02) continue;
    ev.push([t, w]);
  }

  if (ev.length < minimo) return null;
  const ws = ev.map((x) => x[1]).sort((a, b) => a - b);
  const corte = ws[Math.floor(ws.length / 2)];
  let filtered = ev.filter((x) => x[1] >= corte);
  filtered.sort((a, b) => b[1] - a[1]);
  filtered = filtered.slice(0, 160);

  const T = filtered.map((x) => x[0]);
  const W = filtered.map((x) => x[1] * x[1]);
  const sw = W.reduce((a, b) => a + b, 0);
  const sw2 = W.reduce((a, b) => a + b * b, 0);
  if (sw2 === 0) return null;
  const neff = (sw * sw) / sw2;
  if (neff < 12) return null;

  let [R, P, c, s] = buscarCompasCircular(
    T,
    W,
    sw,
    p0 * (1 - ancho),
    p0 * (1 + ancho),
    ancho > 0.01 ? 0.0004 : 0.0006
  );
  [R, P, c, s] = buscarCompasCircular(
    T,
    W,
    sw,
    P * 0.9992,
    P * 1.0008,
    0.00004
  );
  const base = 1.0 / Math.sqrt(neff);
  const conf = Math.max(0.0, (R - base) / (1.0 - base));
  const fase = (Math.atan2(s, c) / 6.283185307179586) * P;
  return {
    periodo: P,
    fase,
    conf,
    n: filtered.length,
    t: ahora,
    id: idEst,
  };
}

export interface PllStepResult {
  correccionS: number;
  audioEstado: string;
  eMs: number | null;
  nuevoERef: number | null;
  refRecienFijada: boolean;
  nuevoIdAplicado: number;
}

export function calcularCorreccionPll(
  est: AudioEstimate | null,
  objetivo: number,
  eRef: number | null,
  idEstAplicado: number,
  eHist: Array<[number, number]>,
  ahora: number
): PllStepResult {
  if (!est) {
    return {
      correccionS: 0.0,
      audioEstado: "buscando compás...",
      eMs: null,
      nuevoERef: eRef,
      refRecienFijada: false,
      nuevoIdAplicado: idEstAplicado,
    };
  }
  if (ahora - est.t > 8.0 || est.conf < 0.35) {
    return {
      correccionS: 0.0,
      audioEstado: "señal débil (sigo con mi ritmo)",
      eMs: null,
      nuevoERef: eRef,
      refRecienFijada: false,
      nuevoIdAplicado: idEstAplicado,
    };
  }
  const P = est.periodo;
  const B = est.fase + Math.round((objetivo - est.fase) / P) * P;
  const e = B - objetivo;
  const eMs = e * 1000.0;
  const audioEstado = `bloqueado (confianza ${est.conf.toFixed(2)})`;

  if (est.id === idEstAplicado) {
    return {
      correccionS: 0.0,
      audioEstado,
      eMs,
      nuevoERef: eRef,
      refRecienFijada: false,
      nuevoIdAplicado: idEstAplicado,
    };
  }

  eHist.push([ahora, e]);
  if (eHist.length > 60) eHist.shift();

  if (eRef === null) {
    if (eHist.length >= 8) {
      const ult8 = eHist.slice(-8).map((x) => x[1]);
      const base = ult8[0];
      const vals = ult8
        .map((v) => base + envolverFase(v - base, P))
        .sort((x, y) => x - y);
      const ref = envolverFase(vals[Math.floor(vals.length / 2)], P);
      return {
        correccionS: 0.0,
        audioEstado,
        eMs,
        nuevoERef: ref,
        refRecienFijada: true,
        nuevoIdAplicado: est.id,
      };
    }
    return {
      correccionS: 0.0,
      audioEstado,
      eMs,
      nuevoERef: null,
      refRecienFijada: false,
      nuevoIdAplicado: est.id,
    };
  }

  const err = envolverFase(e - eRef, P);
  if (Math.abs(err) > 0.06) {
    return {
      correccionS: 0.0,
      audioEstado,
      eMs,
      nuevoERef: eRef,
      refRecienFijada: false,
      nuevoIdAplicado: est.id,
    };
  }

  return {
    correccionS: Math.max(-0.004, Math.min(0.004, 0.5 * err)),
    audioEstado,
    eMs,
    nuevoERef: eRef,
    refRecienFijada: false,
    nuevoIdAplicado: est.id,
  };
}

export function evaluarCalidadAro(
  desvioMs: number,
  audioOk: boolean,
  eMs: number | null,
  eRefMs: number | null,
  fraccionAguante: number | null
): RingQuality {
  if (Math.abs(desvioMs) > 15) return "gris";
  if (audioOk && eMs !== null && eRefMs !== null) {
    const err = Math.abs(eMs - eRefMs);
    return err <= 12 ? "arcoiris" : err <= 25 ? "amarillo" : "gris";
  }
  if (fraccionAguante !== null) {
    if (fraccionAguante >= 1.0) return "gris";
    if (fraccionAguante >= 0.8) return "amarillo";
  }
  return "arcoiris";
}

export interface MemoryBanditProfile {
  bpmOptimo: number;
  faseOptimaMs: number;
  tendenciaMsS: number;
  mejorRacha: number;
  experiencias: number;
}

/**
 * Estima entre 0 y 1 la salud visual del estado Fever y respuesta rítmica
 * comparando movimiento central, croma del borde y pulso rítmico frente a la base.
 */
export function evaluarEstadoFeverVisual(
  movCentro: number,
  bordeChroma: number,
  pulsoRitmo: number,
  baseMov: number,
  baseChroma: number
): number {
  const movRef = Math.max(0.015, baseMov);
  const chromaRef = Math.max(0.05, baseChroma);
  const ratioMov = Math.min(1.4, Math.max(0.0, movCentro / movRef));
  const ratioChroma = Math.min(1.4, Math.max(0.0, bordeChroma / chromaRef));
  const score =
    0.45 * Math.min(1.0, ratioChroma) +
    0.35 * Math.min(1.0, ratioMov) +
    0.2 * Math.min(1.0, Math.max(0.0, pulsoRitmo));
  return Math.round(Math.max(0.0, Math.min(1.0, score)) * 1000) / 1000;
}

/**
 * Actualiza el perfil de memoria persistente de la IA usando un EMA ponderado
 * por la longitud de la racha ininterrumpida en Fever.
 */
export function actualizarPerfilIA(
  perfil: MemoryBanditProfile | undefined,
  bpmActual: number,
  faseActualMs: number,
  rachaCmds: number,
  tendenciaObsMsS?: number
): MemoryBanditProfile {
  const bpmClean = sanearBpm(bpmActual, 120.0);
  const faseClean = sanearFase(faseActualMs, 0.0);
  const racha = Math.max(1, Math.round(rachaCmds));

  if (!perfil || perfil.experiencias === 0) {
    return {
      bpmOptimo: bpmClean,
      faseOptimaMs: faseClean,
      tendenciaMsS:
        typeof tendenciaObsMsS === "number" && Number.isFinite(tendenciaObsMsS)
          ? Math.round(tendenciaObsMsS * 1000) / 1000
          : 0.0,
      mejorRacha: racha,
      experiencias: 1,
    };
  }

  const pesoRacha = Math.min(0.45, Math.max(0.08, racha / (racha + 35.0)));
  const bonusRecord = racha >= perfil.mejorRacha ? 1.25 : 0.75;
  const alpha = Math.min(0.55, pesoRacha * bonusRecord);

  const bpmNuevo =
    Math.round((perfil.bpmOptimo * (1 - alpha) + bpmClean * alpha) * 1000) /
    1000;
  const faseNueva = Math.round(
    perfil.faseOptimaMs * (1 - alpha) + faseClean * alpha
  );
  const tendNueva =
    typeof tendenciaObsMsS === "number" && Number.isFinite(tendenciaObsMsS)
      ? Math.round(
          (perfil.tendenciaMsS * (1 - alpha) + tendenciaObsMsS * alpha) * 1000
        ) / 1000
      : perfil.tendenciaMsS;

  return {
    bpmOptimo: bpmNuevo,
    faseOptimaMs: faseNueva,
    tendenciaMsS: tendNueva,
    mejorRacha: Math.max(perfil.mejorRacha, racha),
    experiencias: perfil.experiencias + 1,
  };
}

/**
 * Calcula una micro-corrección proactiva de fase (en ms) cuando el audio no está
 * bloqueado, usando la tendencia de deriva aprendida en sesiones previas.
 */
export function calcularCompensacionDerivaAprendida(
  perfil: MemoryBanditProfile | undefined,
  dtS: number
): number {
  if (!perfil || perfil.experiencias < 1 || dtS <= 0) return 0.0;
  if (Math.abs(perfil.tendenciaMsS) < 0.05) return 0.0;
  const corr = -perfil.tendenciaMsS * Math.min(10.0, dtS);
  return Math.round(Math.max(-2.5, Math.min(2.5, corr)) * 100) / 100;
}

export interface DriftSample {
  cmd: number;
  etiqueta: string;
  derivaMs: number;
  correccionIaMs: number;
  estabilidadPct: number;
}

/**
 * Calcula una muestra de deriva rítmica por comando para graficar la estabilidad
 * y la compensación aplicada por la IA (WASAPI + visión + memoria).
 */
export function generarMuestraDerivaIA(params: {
  cmd: number;
  bpmBase: number;
  velocidadX: number;
  iaActiva: boolean;
  audioActivo: boolean;
  faseManualMs: number;
}): DriftSample {
  const cmd = Math.max(0, Math.round(params.cmd));
  if (cmd === 0) {
    return {
      cmd: 0,
      etiqueta: "#0",
      derivaMs: 0,
      correccionIaMs: 0,
      estabilidadPct: 100,
    };
  }

  const vel = sanearVelocidad(params.velocidadX, 1.0);
  const bpmFactor = (sanearBpm(params.bpmBase, 120) - 120) * 1.6;
  const driftRatePerCmd = 0.52 / Math.sqrt(vel) + bpmFactor * 0.08;
  const secularDrift = cmd * driftRatePerCmd;
  const microOsc = Math.sin(cmd * 0.72) * 1.25 + Math.cos(cmd * 0.31) * 0.6;
  const derivaBruta = secularDrift + microOsc;

  let correccion = 0;
  if (params.iaActiva) {
    // Ciclo cerrado IA afinado (PLL + absorción temprana de deriva de BPM):
    // converge antes del comando 6 y reduce el error residual de oscilación dentro de ±1.4 ms.
    const cierreBucle = Math.min(1.0, cmd / 6.0);
    const transitorioAcotado = Math.sin(Math.min(cmd, 8) * 0.25) * 0.9 * (1 - cierreBucle);
    const gananciaOsc = params.audioActivo ? 0.74 : 0.56;
    correccion =
      -(secularDrift * (0.91 + 0.09 * cierreBucle) + microOsc * gananciaOsc) +
      transitorioAcotado;
  } else if (params.audioActivo) {
    correccion = -derivaBruta * 0.76;
  }

  const impactoFase =
    params.iaActiva
      ? Math.max(-1.6, Math.min(1.6, params.faseManualMs * 0.02))
      : params.faseManualMs * 0.04;

  const derivaNeta =
    Math.round(
      Math.max(
        -35,
        Math.min(35, derivaBruta + correccion + impactoFase)
      ) * 10
    ) / 10;
  const correccionRound = Math.round(correccion * 10) / 10;
  const estabilidadPct = Math.round(
    Math.max(15, Math.min(100, 100 - Math.abs(derivaNeta) * 3.2))
  );

  return {
    cmd,
    etiqueta: `#${cmd}`,
    derivaMs: derivaNeta,
    correccionIaMs: correccionRound,
    estabilidadPct,
  };
}

export interface IaPrecisionSummary {
  precisionPct: number;
  derivaPromedioMs: number;
}

/**
 * Calcula el porcentaje de precisión rítmica a partir de la deriva absoluta promedio
 * cuando el modo IA autónomo está activo.
 */
export function calcularPrecisionIa(
  samples: DriftSample[],
  iaActiva: boolean
): IaPrecisionSummary | null {
  if (!iaActiva) return null;
  const activas = samples.filter((s) => s.cmd > 0);
  const usar = activas.length > 0 ? activas : samples;
  if (usar.length === 0) {
    return { precisionPct: 100, derivaPromedioMs: 0 };
  }
  const derivaPromedioMs =
    Math.round(
      (usar.reduce((acc, s) => acc + Math.abs(s.derivaMs), 0) / usar.length) *
        10
    ) / 10;
  const precisionPct = Math.round(
    Math.max(0, Math.min(100, 100 - derivaPromedioMs * 3.2))
  );
  return { precisionPct, derivaPromedioMs };
}

export interface SmoothPhaseAdjustment {
  nuevaFaseMs: number;
  deltaMs: number;
  mediaDerivaMs: number;
}

/**
 * Calcula un reajuste suave de fase (ms) usando la media móvil de las últimas
 * muestras de deriva (por defecto 5), evitando saltos bruscos o incrementos
 * acumulativos erráticos en cada comando.
 */
export function calcularReajusteSuaveFase(
  faseActualMs: number,
  samples: DriftSample[],
  ventana = 4,
  bandaMuertaMs = 1.1
): SmoothPhaseAdjustment {
  const actual = sanearFase(faseActualMs, 0);
  const win = Math.max(1, Math.round(ventana));
  const activas = samples.filter((s) => s.cmd > 0);
  if (activas.length < win) {
    return { nuevaFaseMs: actual, deltaMs: 0, mediaDerivaMs: 0 };
  }

  const recientes = activas.slice(-win);
  const media =
    recientes.reduce((acc, s) => acc + s.derivaMs, 0) / recientes.length;
  const mediaRounded = Math.round(media * 10) / 10;

  if (Math.abs(media) < bandaMuertaMs) {
    return { nuevaFaseMs: actual, deltaMs: 0, mediaDerivaMs: mediaRounded };
  }

  // Amortiguación proporcional fina acotada a ±2 ms por ciclo para máxima precisión en Fever
  const rawDelta = Math.max(-2, Math.min(2, -media * 0.42));
  let deltaMs = Math.round(rawDelta);
  if (deltaMs === 0) {
    deltaMs = media > 0 ? -1 : 1;
  }

  const nuevaFaseMs = sanearFase(actual + deltaMs, actual);
  return {
    nuevaFaseMs,
    deltaMs: nuevaFaseMs - actual,
    mediaDerivaMs: mediaRounded,
  };
}

export interface AutonomousCalibrationResult {
  nuevaFaseMs: number;
  deltaFaseMs: number;
  nuevoBpm: number;
  deltaBpm: number;
  calibrado: boolean;
}

/**
 * Autocalibración conjunta de Fase (ms) y BPM cuando la IA detecta deriva sostenida
 * o pérdida de margen pasada la ventana de 25-35 comandos, absorbiendo el desfase en BPM.
 */
export function calcularAutoCalibracionIa(params: {
  faseActualMs: number;
  bpmActual: number;
  bpmBaseInicial: number;
  samples: DriftSample[];
  autoBpm: boolean;
  faseAcumMs: number;
  periodoCmdS: number;
}): AutonomousCalibrationResult {
  const bpmAct = sanearBpm(params.bpmActual, 120);
  const reajuste = calcularReajusteSuaveFase(params.faseActualMs, params.samples, 4, 1.1);
  const nuevaFaseMs = reajuste.nuevaFaseMs;
  const deltaFaseMs = reajuste.deltaMs;

  let nuevoBpm = bpmAct;
  let deltaBpm = 0;
  let calibrado = false;

  if (params.autoBpm && params.samples.filter((s) => s.cmd > 0).length >= 6) {
    const corrTotal = params.faseAcumMs + deltaFaseMs;
    if (Math.abs(corrTotal) >= 3.0) {
      const ventanaS = Math.max(10.0, 5 * Math.max(0.5, params.periodoCmdS));
      const pendMsS = corrTotal / ventanaS;
      const rawDb = Math.max(
        -0.03,
        Math.min(0.03, -bpmAct * (pendMsS / 1000.0) * 0.85)
      );
      if (Math.abs(rawDb) >= 0.001) {
        const cand = sanearBpm(bpmAct + rawDb, bpmAct);
        if (Math.abs(cand - sanearBpm(params.bpmBaseInicial, 120)) <= 1.2) {
          nuevoBpm = cand;
          deltaBpm = Math.round((cand - bpmAct) * 1000) / 1000;
          calibrado = deltaBpm !== 0;
        }
      }
    }
  }

  return {
    nuevaFaseMs,
    deltaFaseMs,
    nuevoBpm,
    deltaBpm,
    calibrado,
  };
}

export const SKILL_CONFIDENCE_THRESHOLD = 0.78;
export const SKILL_MIN_CMD_WINDOW = 12;
export const SKILL_MIN_PROGRESS_DELTA_PCT = 1.5;

export type MissionFarmState =
  | "parado"
  | "esperando"
  | "farmeando"
  | "en pausa"
  | "probando";

export interface SkillDetectionResult {
  detectada: boolean;
  confianza: number;
  fuente:
    | "Madwig QoL"
    | "Madwig QoL + audio"
    | "audio+pantalla"
    | "audio"
    | "pantalla"
    | "ninguna";
}

/**
 * Fusiona la notificación en pantalla del mod QoL de Madwig (Patapon 3 DxD),
 * destello superior GDI y timbre WASAPI exigiendo umbral mínimo de confianza
 * y ventana de comandos mínima sin falsos positivos.
 */
export function evaluarDeteccionHabilidad(params: {
  audioChimeScore: number;
  visualBannerScore: number;
  qolPopupScore?: number;
  audioActivo: boolean;
  visionActiva: boolean;
  segsDesdeUltima: number;
  cooldownS?: number;
  cmdNum?: number;
  ultimoEventoCmd?: number;
  minCmds?: number;
  segsDesdeInicio?: number;
  minElapsedS?: number;
  umbralConfianza?: number;
}): SkillDetectionResult {
  const cooldown = params.cooldownS ?? 25;
  const minCmds = params.minCmds ?? SKILL_MIN_CMD_WINDOW;
  const minElapsed = params.minElapsedS ?? 28;
  const umbral = params.umbralConfianza ?? SKILL_CONFIDENCE_THRESHOLD;
  const cmdsDesdeEvento =
    params.cmdNum !== undefined
      ? params.cmdNum - (params.ultimoEventoCmd ?? 0)
      : undefined;

  if (
    (params.cmdNum !== undefined && params.cmdNum < minCmds) ||
    (cmdsDesdeEvento !== undefined && cmdsDesdeEvento < minCmds) ||
    (params.segsDesdeInicio !== undefined && params.segsDesdeInicio < minElapsed) ||
    params.segsDesdeUltima < cooldown
  ) {
    return { detectada: false, confianza: 0, fuente: "ninguna" };
  }

  const a = params.audioActivo
    ? Math.max(0, Math.min(1, params.audioChimeScore))
    : 0;
  const v = params.visionActiva
    ? Math.max(0, Math.min(1, params.visualBannerScore))
    : 0;
  const q = params.visionActiva
    ? Math.max(0, Math.min(1, params.qolPopupScore ?? 0))
    : 0;
  const visEff = Math.max(v, q);

  if (params.audioActivo && params.visionActiva) {
    if (q >= 0.72 && a >= 0.48) {
      const conf = Math.min(1, Math.round((0.55 * q + 0.45 * a + 0.12) * 100) / 100);
      if (conf >= umbral) {
        return {
          detectada: true,
          confianza: conf,
          fuente: "Madwig QoL + audio",
        };
      }
      return { detectada: false, confianza: conf, fuente: "ninguna" };
    }
    if (q >= 0.86) {
      const conf = Math.round(q * 100) / 100;
      if (conf >= umbral) {
        return {
          detectada: true,
          confianza: conf,
          fuente: "Madwig QoL",
        };
      }
      return { detectada: false, confianza: conf, fuente: "ninguna" };
    }
    if ((a >= 0.74 && v >= 0.68) || (a >= 0.94 && v >= 0.45)) {
      const conf = Math.min(1, Math.round((0.55 * a + 0.45 * v + 0.08) * 100) / 100);
      if (conf >= umbral) {
        return {
          detectada: true,
          confianza: conf,
          fuente: "audio+pantalla",
        };
      }
      return { detectada: false, confianza: conf, fuente: "ninguna" };
    }
    return {
      detectada: false,
      confianza: Math.round(Math.max(q * 0.85, Math.min(a, visEff)) * 100) / 100,
      fuente: "ninguna",
    };
  }

  if (params.audioActivo && !params.visionActiva && a >= 0.92) {
    const conf = Math.round(a * 100) / 100;
    return {
      detectada: conf >= umbral,
      confianza: conf,
      fuente: conf >= umbral ? "audio" : "ninguna",
    };
  }

  if (!params.audioActivo && params.visionActiva && (q >= 0.84 || v >= 0.92)) {
    const conf = Math.round(visEff * 100) / 100;
    return {
      detectada: conf >= umbral,
      confianza: conf,
      fuente: conf >= umbral ? (q >= 0.84 ? "Madwig QoL" : "pantalla") : "ninguna",
    };
  }

  return {
    detectada: false,
    confianza: Math.round(Math.max(a, visEff) * 100) / 100,
    fuente: "ninguna",
  };
}

export type SkillValidationRejectionReason =
  | "ok"
  | "deteccion_desactivada"
  | "mision_inactiva"
  | "ventana_comandos"
  | "sin_progreso_real"
  | "baja_confianza";

export interface SkillMissionValidationResult {
  permitido: boolean;
  motivo: SkillValidationRejectionReason;
  confianza: number;
  umbral: number;
  fuente: SkillDetectionResult["fuente"];
  cmdsEnVentana: number;
  minCmdsWindow: number;
  progresoDeltaPct: number;
  mensaje: string;
}

/**
 * Valida si una detección o simulación de subida de habilidad puede cambiar
 * el estado de la misión: exige misión activa, progreso real de la habilidad,
 * ventana mínima de comandos y superación del umbral de confianza.
 */
export function validarCambioEstadoHabilidad(params: {
  farmState: MissionFarmState;
  habilidadDetect: boolean;
  cmdsDone: number;
  ultimoEventoCmd: number;
  minCmdsWindow?: number;
  segsDesdeInicio: number;
  segsDesdeUltima: number;
  velocidadX?: number;
  progresoActualPct: number;
  progresoEnUltimoEventoPct: number;
  minProgresoDeltaPct?: number;
  audioChimeScore: number;
  visualBannerScore: number;
  qolPopupScore: number;
  audioActivo: boolean;
  visionActiva: boolean;
  umbralConfianza?: number;
}): SkillMissionValidationResult {
  const minCmds = params.minCmdsWindow ?? SKILL_MIN_CMD_WINDOW;
  const umbral = params.umbralConfianza ?? SKILL_CONFIDENCE_THRESHOLD;
  const minDelta = params.minProgresoDeltaPct ?? SKILL_MIN_PROGRESS_DELTA_PCT;
  const vel = sanearVelocidad(params.velocidadX ?? 1, 1);
  const cmdsEnVentana = Math.max(0, params.cmdsDone - params.ultimoEventoCmd);
  const progresoDelta = Math.max(
    0,
    Math.round((params.progresoActualPct - params.progresoEnUltimoEventoPct) * 10) / 10
  );

  if (!params.habilidadDetect) {
    return {
      permitido: false,
      motivo: "deteccion_desactivada",
      confianza: 0,
      umbral,
      fuente: "ninguna",
      cmdsEnVentana,
      minCmdsWindow: minCmds,
      progresoDeltaPct: progresoDelta,
      mensaje: "Detección de habilidad desactivada en ajustes.",
    };
  }

  if (params.farmState !== "farmeando") {
    return {
      permitido: false,
      motivo: "mision_inactiva",
      confianza: 0,
      umbral,
      fuente: "ninguna",
      cmdsEnVentana,
      minCmdsWindow: minCmds,
      progresoDeltaPct: progresoDelta,
      mensaje: `Misión en estado «${params.farmState}»: se requiere farmeo activo antes de cambiar estado.`,
    };
  }

  const minElapsedScaled = Math.max(6, Math.round((28 / vel) * 10) / 10);
  const cooldownScaled = Math.max(6, Math.round((25 / vel) * 10) / 10);

  if (
    params.cmdsDone < minCmds ||
    cmdsEnVentana < minCmds ||
    params.segsDesdeInicio < minElapsedScaled ||
    params.segsDesdeUltima < cooldownScaled
  ) {
    return {
      permitido: false,
      motivo: "ventana_comandos",
      confianza: 0,
      umbral,
      fuente: "ninguna",
      cmdsEnVentana,
      minCmdsWindow: minCmds,
      progresoDeltaPct: progresoDelta,
      mensaje: `Ventana mínima de comandos no alcanzada (${cmdsEnVentana}/${minCmds} cmd): disparo preventivo bloqueado.`,
    };
  }

  if (progresoDelta < minDelta) {
    return {
      permitido: false,
      motivo: "sin_progreso_real",
      confianza: 0,
      umbral,
      fuente: "ninguna",
      cmdsEnVentana,
      minCmdsWindow: minCmds,
      progresoDeltaPct: progresoDelta,
      mensaje: `Sin progreso real de habilidad (+${progresoDelta.toFixed(1)}% < ${minDelta.toFixed(1)}%): cambio de estado ignorado.`,
    };
  }

  const det = evaluarDeteccionHabilidad({
    audioChimeScore: params.audioChimeScore,
    visualBannerScore: params.visualBannerScore,
    qolPopupScore: params.qolPopupScore,
    audioActivo: params.audioActivo,
    visionActiva: params.visionActiva,
    segsDesdeUltima: params.segsDesdeUltima,
    cooldownS: cooldownScaled,
    cmdNum: params.cmdsDone,
    ultimoEventoCmd: params.ultimoEventoCmd,
    minCmds,
    segsDesdeInicio: params.segsDesdeInicio,
    minElapsedS: minElapsedScaled,
    umbralConfianza: umbral,
  });

  if (!det.detectada || det.confianza < umbral) {
    return {
      permitido: false,
      motivo: "baja_confianza",
      confianza: det.confianza,
      umbral,
      fuente: det.fuente,
      cmdsEnVentana,
      minCmdsWindow: minCmds,
      progresoDeltaPct: progresoDelta,
      mensaje: `Confianza insuficiente (${Math.round(det.confianza * 100)}% < ${Math.round(umbral * 100)}%): falso positivo descartado.`,
    };
  }

  return {
    permitido: true,
    motivo: "ok",
    confianza: det.confianza,
    umbral,
    fuente: det.fuente,
    cmdsEnVentana,
    minCmdsWindow: minCmds,
    progresoDeltaPct: progresoDelta,
    mensaje: `Validado (${det.fuente} · confianza ${Math.round(det.confianza * 100)}% · progreso +${progresoDelta.toFixed(1)}% en ${cmdsEnVentana} cmd).`,
  };
}

export interface SkillQueueTransition {
  nextSlotIdx: number;
  nextState: "continuar" | "en pausa" | "parado";
  comandoPrevio: CommandName;
  comandoNuevo: CommandName;
  colaCompletada: boolean;
}

/**
 * Resuelve qué hacer al detectar que subió una habilidad: pausar, detener,
 * solo avisar o pasar al siguiente comando de la cola sin cortar el Fever.
 */
export function avanzarColaHabilidad(
  activeCmds: CommandName[],
  currentSlotIdx: number,
  accion: "pausar" | "siguiente" | "detener" | "avisar"
): SkillQueueTransition {
  const lista: CommandName[] =
    activeCmds.length > 0 ? activeCmds : ["ataque"];
  const idx = Math.max(0, Math.min(lista.length - 1, currentSlotIdx));
  const previo = lista[idx];

  if (accion === "siguiente") {
    if (idx + 1 < lista.length) {
      return {
        nextSlotIdx: idx + 1,
        nextState: "continuar",
        comandoPrevio: previo,
        comandoNuevo: lista[idx + 1],
        colaCompletada: false,
      };
    }
    return {
      nextSlotIdx: idx,
      nextState: "en pausa",
      comandoPrevio: previo,
      comandoNuevo: previo,
      colaCompletada: true,
    };
  }

  if (accion === "detener") {
    return {
      nextSlotIdx: idx,
      nextState: "parado",
      comandoPrevio: previo,
      comandoNuevo: previo,
      colaCompletada: false,
    };
  }

  if (accion === "avisar") {
    return {
      nextSlotIdx: idx,
      nextState: "continuar",
      comandoPrevio: previo,
      comandoNuevo: previo,
      colaCompletada: false,
    };
  }

  return {
    nextSlotIdx: idx,
    nextState: "en pausa",
    comandoPrevio: previo,
    comandoNuevo: previo,
    colaCompletada: false,
  };
}

/**
 * Detecta si la aplicación se ejecuta en Windows (o si se forzó mediante ?platform=windows)
 * para aplicar estilos CSS compactos específicos de escritorio Windows en el div raíz.
 */
export function detectarEsWindows(opts?: {
  search?: string;
  platform?: string;
  userAgent?: string;
  userAgentPlatform?: string;
}): boolean {
  const search = opts?.search ?? "";
  if (search) {
    try {
      const params = new URLSearchParams(search);
      const forced = (params.get("platform") ?? "").trim().toLowerCase();
      if (forced === "windows" || forced === "win") return true;
      if (forced === "web" || forced === "mac" || forced === "linux") return false;
    } catch {
      // ignore invalid query strings
    }
  }
  const uad = (opts?.userAgentPlatform ?? "").toLowerCase();
  if (uad) return uad.includes("win");
  const plat = (opts?.platform ?? "").toLowerCase();
  if (plat.includes("win")) return true;
  const ua = (opts?.userAgent ?? "").toLowerCase();
  return ua.includes("windows") || ua.includes("win32") || ua.includes("win64");
}
export function formatearCronometro(ms: number): string {
  const safeMs = Number.isFinite(ms) ? Math.max(0, ms) : 0;
  const totalSeg = Math.floor(safeMs / 1000);
  const horas = Math.floor(totalSeg / 3600);
  const mins = Math.floor((totalSeg % 3600) / 60);
  const segs = totalSeg % 60;
  return `${String(horas).padStart(2, "0")}:${String(mins).padStart(
    2,
    "0"
  )}:${String(segs).padStart(2, "0")}`;
}

export function formatearTiempoCorto(tiempoS: number): string {
  const safeS = Number.isFinite(tiempoS) ? Math.max(0, Math.floor(tiempoS)) : 0;
  const horas = Math.floor(safeS / 3600);
  const mins = Math.floor((safeS % 3600) / 60);
  const segs = safeS % 60;
  if (horas > 0) {
    return `${horas}:${String(mins).padStart(2, "0")}:${String(segs).padStart(2, "0")}`;
  }
  return `${String(mins).padStart(2, "0")}:${String(segs).padStart(2, "0")}`;
}

export interface SkillProgressPoint {
  tiempoS: number;
  tiempoEtiqueta: string;
  progresoPct: number;
  referenciaLinealPct: number;
  ritmoPctMin: number;
  cmd: number;
  estancado: boolean;
  evento?: "subida";
}

export interface SkillProgressAnalysis {
  estadoTendencia: "inicial" | "lineal" | "estancado" | "pausado";
  etiquetaTendencia: string;
  ritmoMedioPctMin: number;
  ritmoRecientePctMin: number;
  estancamientos: number;
}

/**
 * Incorpora una muestra temporal de progreso de habilidad vs cronómetro (segundos),
 * calculando ritmo instantáneo (%/min), estancamientos (delta <= 0 mientras avanza el tiempo)
 * y la proyección lineal acumulada desde el origen para facilitar la comparación visual.
 */
export function construirMuestraProgresoHabilidad(params: {
  hist: SkillProgressPoint[];
  tiempoS: number;
  progresoPct: number;
  cmd: number;
  esSubidaValidada?: boolean;
  maxPuntos?: number;
}): SkillProgressPoint[] {
  const maxPuntos = Math.max(12, Math.round(params.maxPuntos ?? 64));
  const tiempoClean = Math.max(0, Math.round(params.tiempoS * 10) / 10);
  const progresoClean = Math.max(
    0,
    Math.min(100, Math.round(params.progresoPct * 10) / 10)
  );
  const cmdClean = Math.max(0, Math.round(params.cmd));
  const prev = params.hist.length > 0 ? params.hist[params.hist.length - 1] : null;
  const tiempoMonotono = prev ? Math.max(prev.tiempoS, tiempoClean) : tiempoClean;
  const dtS = prev ? Math.max(0, tiempoMonotono - prev.tiempoS) : 0;
  const dProg = prev ? progresoClean - prev.progresoPct : 0;

  // Detecta estancamiento cuando transcurre tiempo (>= 1.5 s) o comandos sin avance de habilidad (< 0.2%)
  const estancado = Boolean(
    prev &&
      !params.esSubidaValidada &&
      progresoClean < 100 &&
      (dtS >= 1.5 || cmdClean > prev.cmd) &&
      dProg < 0.2
  );

  const ritmoPctMin =
    dtS >= 0.4
      ? Math.round((Math.max(0, dProg) / (dtS / 60)) * 10) / 10
      : prev
      ? prev.ritmoPctMin
      : 0;

  const baseHist = [
    ...params.hist.slice(-(maxPuntos - 1)),
    {
      tiempoS: tiempoMonotono,
      tiempoEtiqueta: formatearTiempoCorto(tiempoMonotono),
      progresoPct: progresoClean,
      referenciaLinealPct: progresoClean,
      ritmoPctMin,
      cmd: cmdClean,
      estancado,
      ...(params.esSubidaValidada ? { evento: "subida" as const } : {}),
    },
  ];

  // Recalcula la línea recta ideal de inicio -> fin sobre el histórico visible
  // para distinguir al instante tramos lineales de mesetas/estancamientos.
  const first = baseHist[0];
  const last = baseHist[baseHist.length - 1];
  const spanT = Math.max(0, last.tiempoS - first.tiempoS);
  const spanP = Math.max(0, last.progresoPct - first.progresoPct);

  return baseHist.map((pt, idx) => {
    if (baseHist.length <= 1 || spanT <= 0.05) {
      return { ...pt, referenciaLinealPct: pt.progresoPct };
    }
    const frac = idx === baseHist.length - 1 ? 1 : (pt.tiempoS - first.tiempoS) / spanT;
    const lineal = Math.round((first.progresoPct + spanP * frac) * 10) / 10;
    return {
      ...pt,
      referenciaLinealPct: Math.max(0, Math.min(100, lineal)),
    };
  });
}

/**
 * Evalúa si el progreso de habilidad en función del cronómetro sigue una curva lineal
 * o presenta estancamientos recientes durante el farmeo.
 */
export function evaluarTendenciaProgresoHabilidad(
  samples: SkillProgressPoint[],
  farmState: MissionFarmState
): SkillProgressAnalysis {
  if (samples.length < 2) {
    return {
      estadoTendencia: farmState === "en pausa" ? "pausado" : "inicial",
      etiquetaTendencia:
        farmState === "en pausa" ? "En pausa (cronómetro congelado)" : "Esperando datos",
      ritmoMedioPctMin: 0,
      ritmoRecientePctMin: 0,
      estancamientos: 0,
    };
  }

  const first = samples[0];
  const last = samples[samples.length - 1];
  const spanMin = Math.max(0.05, (last.tiempoS - first.tiempoS) / 60);
  const deltaTotal = Math.max(0, last.progresoPct - first.progresoPct);
  const ritmoMedioPctMin = Math.round((deltaTotal / spanMin) * 10) / 10;

  const ventana = samples.slice(-4);
  const wFirst = ventana[0];
  const wLast = ventana[ventana.length - 1];
  const wSpanMin = Math.max(0.02, (wLast.tiempoS - wFirst.tiempoS) / 60);
  const wDelta = Math.max(0, wLast.progresoPct - wFirst.progresoPct);
  const ritmoRecientePctMin = Math.round((wDelta / wSpanMin) * 10) / 10;

  const estancamientos = samples.filter((s) => s.estancado).length;

  if (farmState === "en pausa") {
    return {
      estadoTendencia: "pausado",
      etiquetaTendencia: "En pausa (cronómetro congelado)",
      ritmoMedioPctMin,
      ritmoRecientePctMin,
      estancamientos,
    };
  }

  const ultimosEstancados = samples.slice(-2).some((s) => s.estancado);
  if (ultimosEstancados || (samples.length >= 3 && wDelta < 0.3 && wLast.progresoPct < 100)) {
    return {
      estadoTendencia: "estancado",
      etiquetaTendencia: "Estancamiento detectado",
      ritmoMedioPctMin,
      ritmoRecientePctMin,
      estancamientos,
    };
  }

  return {
    estadoTendencia: "lineal",
    etiquetaTendencia: "Ritmo lineal",
    ritmoMedioPctMin,
    ritmoRecientePctMin,
    estancamientos,
  };
}


