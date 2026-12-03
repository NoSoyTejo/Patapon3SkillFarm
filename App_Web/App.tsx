import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BattleSettingsPanel } from "./components/BattleSettingsPanel";
import { CommandSelectorPanel } from "./components/CommandSelectorPanel";
import { DriftChartPanel } from "./components/DriftChartPanel";
import { FarmControlPanel } from "./components/FarmControlPanel";
import { HeaderBanner } from "./components/HeaderBanner";
import { LiveDrumsPanel } from "./components/LiveDrumsPanel";
import { PataponLogPanel } from "./components/PataponLogPanel";
import { TunerPanel } from "./components/TunerPanel";
import {
  SKILL_CONFIDENCE_THRESHOLD,
  SKILL_MIN_CMD_WINDOW,
  actualizarPerfilIA,
  avanzarColaHabilidad,
  calcularAutoCalibracionIa,
  calcularCompensacionDerivaAprendida,
  calcularPrecisionIa,
  construirMuestraProgresoHabilidad,
  detectarEsWindows,
  evaluarEstadoFeverVisual,
  formatearCronometro,
  generarMuestraDerivaIA,
  sanearBpm,
  sanearEntero,
  sanearFase,
  sanearVelocidad,
  validarCambioEstadoHabilidad,
  type DriftSample,
  type MemoryBanditProfile,
  type SkillProgressPoint,
} from "./src/lib/rhythmMath";
import { downloadSingleFile } from "./src/lib/windowsBundle";
import { reproducirTonoFever } from "./utils/feverAudio";
import {
  BOTONES,
  COMANDOS,
  TECLAS,
  VERSION,
  type CommandName,
  type CommandSlot,
  type DrumName,
  type LogEntry,
  type LogTone,
  type RingQuality,
  type SavedConfig,
  type SkillEventAuditEntry,
  type SkillUpAction,
} from "./src/lib/patapon";

const STORAGE_KEY = "autofarm_patapon3_config_v5";

type FarmState =
  | "parado"
  | "esperando"
  | "farmeando"
  | "en pausa"
  | "probando";

function getTone(msg: string): LogTone {
  if (msg.startsWith("ERROR") || msg.startsWith("!!!")) return "err";
  if (msg.startsWith("!") || msg.startsWith("AVISO")) return "aviso";
  if (msg.startsWith(">>>")) return "ok";
  return "normal";
}

function loadSavedConfig(): Partial<SavedConfig> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    return JSON.parse(raw) as Partial<SavedConfig>;
  } catch {
    return {};
  }
}

export function App() {
  const initialCfg = useMemo(() => loadSavedConfig(), []);
  const isWindows = useMemo(
    () =>
      typeof window !== "undefined" &&
      detectarEsWindows({
        search: window.location.search,
        platform: navigator.platform,
        userAgent: navigator.userAgent,
      }),
    []
  );

  const [slots, setSlots] = useState<CommandSlot[]>(() => {
    const defaults: CommandSlot[] = [
      { cmd: "ataque", times: 1 },
      { cmd: "(ninguno)", times: 1 },
      { cmd: "(ninguno)", times: 1 },
    ];
    if (Array.isArray(initialCfg.cmds)) {
      return defaults.map((d, i) => {
        const c = initialCfg.cmds?.[i];
        const valid =
          c && (c in COMANDOS || (i > 0 && c === "(ninguno)")) ? c : d.cmd;
        const t =
          typeof initialCfg.veces?.[i] === "number"
            ? Math.max(1, Math.min(9, initialCfg.veces[i]))
            : 1;
        return { cmd: valid, times: t };
      });
    }
    return defaults;
  });

  const [bpmInput, setBpmInput] = useState<string>(() =>
    typeof initialCfg.bpm === "number"
      ? sanearBpm(initialCfg.bpm, 120).toFixed(3)
      : "120.000"
  );
  const [velocidad, setVelocidad] = useState<number>(() =>
    typeof initialCfg.velocidad === "number"
      ? sanearVelocidad(initialCfg.velocidad, 1.0)
      : 1.0
  );
  const [faseInput, setFaseInput] = useState<string>(() =>
    typeof initialCfg.fase === "number"
      ? sanearFase(initialCfg.fase, 0).toFixed(0)
      : "0"
  );
  const [ncmdInput, setNcmdInput] = useState<number>(() =>
    typeof initialCfg.ncmd === "number"
      ? sanearEntero(initialCfg.ncmd, 1, 3, 2)
      : 2
  );
  const [ciclosInput, setCiclosInput] = useState<string>(() =>
    initialCfg.ciclos !== undefined ? String(initialCfg.ciclos) : "0"
  );
  const [horasInput, setHorasInput] = useState<string>(() =>
    initialCfg.horas !== undefined ? String(initialCfg.horas) : "0"
  );
  const [autoBpm, setAutoBpm] = useState<boolean>(
    initialCfg.auto !== undefined ? Boolean(initialCfg.auto) : true
  );
  const [usarAudio, setUsarAudio] = useState<boolean>(
    initialCfg.audio !== undefined ? Boolean(initialCfg.audio) : true
  );
  const [iaAuto, setIaAuto] = useState<boolean>(
    initialCfg.ia !== undefined ? Boolean(initialCfg.ia) : true
  );
  const [soundEnabled, setSoundEnabled] = useState<boolean>(() => {
    if (!initialCfg.sonido_opt_v2) return false;
    return initialCfg.soundEnabled !== undefined
      ? Boolean(initialCfg.soundEnabled)
      : initialCfg.sonido !== undefined
      ? Boolean(initialCfg.sonido)
      : false;
  });
  const [habilidadDetect, setHabilidadDetect] = useState<boolean>(
    initialCfg.habilidad !== undefined ? Boolean(initialCfg.habilidad) : true
  );
  const [accionHabilidad, setAccionHabilidad] = useState<SkillUpAction>(() => {
    const a = initialCfg.accion_habilidad;
    return a === "pausar" || a === "siguiente" || a === "detener" || a === "avisar"
      ? a
      : "pausar";
  });
  const [activeSlotIdx, setActiveSlotIdx] = useState<number>(0);

  const [farmState, setFarmState] = useState<FarmState>("parado");
  const [cmdsDone, setCmdsDone] = useState<number>(0);
  const [syncPct, setSyncPct] = useState<number>(88);
  const [syncMsg, setSyncMsg] = useState<string>(
    "Margen de sincronía estimado"
  );
  const [liveStatus, setLiveStatus] = useState<string>("En espera");
  const [iaProfile, setIaProfile] = useState<MemoryBanditProfile | undefined>(
    undefined
  );
  const [iaStatus, setIaStatus] = useState<string>(
    "Esperando inicio · captura visual GDI + autofarm_ia_memoria.json en Windows"
  );
  const [driftSamples, setDriftSamples] = useState<DriftSample[]>(() => [
    generarMuestraDerivaIA({
      cmd: 0,
      bpmBase: 120,
      velocidadX: 1,
      iaActiva: true,
      audioActivo: true,
      faseManualMs: 0,
    }),
  ]);

  const [ringState, setRingState] = useState<Record<DrumName, RingQuality>>({
    pata: "neutro",
    pon: "neutro",
    chaka: "neutro",
    don: "neutro",
  });
  const [flashing, setFlashing] = useState<Record<DrumName, boolean>>({
    pata: false,
    pon: false,
    chaka: false,
    don: false,
  });

  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [skillEvents, setSkillEvents] = useState<SkillEventAuditEntry[]>([]);
  const [skillProgressSamples, setSkillProgressSamples] = useState<SkillProgressPoint[]>(() =>
    construirMuestraProgresoHabilidad({
      hist: [],
      tiempoS: 0,
      progresoPct: 0,
      cmd: 0,
    })
  );
  const [elapsedMs, setElapsedMs] = useState<number>(0);
  const [hasRunOnce, setHasRunOnce] = useState<boolean>(false);
  const [skillProgressPct, setSkillProgressPct] = useState<number>(0);
  const [cmdsSinceSkillUp, setCmdsSinceSkillUp] = useState<number>(0);
  const cmdsDoneRef = useRef<number>(0);
  const missionStartMsRef = useRef<number>(0);
  const stopwatchAccumMsRef = useRef<number>(0);
  const stopwatchSegStartMsRef = useRef<number | null>(null);
  const lastSkillUpCmdRef = useRef<number>(0);
  const lastSkillUpMsRef = useRef<number>(0);
  const skillProgressPctRef = useRef<number>(0);
  const lastSkillUpProgressRef = useRef<number>(0);
  const skillProgressSamplesRef = useRef<SkillProgressPoint[]>(skillProgressSamples);
  skillProgressSamplesRef.current = skillProgressSamples;
  const iaProfileRef = useRef<MemoryBanditProfile | undefined>(undefined);
  const feverHealthyRef = useRef<boolean>(true);
  const manualFeverLostRef = useRef<boolean>(false);
  const activeSlotIdxRef = useRef<number>(activeSlotIdx);
  activeSlotIdxRef.current = activeSlotIdx;
  const faseInputRef = useRef<string>(faseInput);
  faseInputRef.current = faseInput;
  const bpmInputRef = useRef<string>(bpmInput);
  bpmInputRef.current = bpmInput;
  const velocidadRef = useRef<number>(velocidad);
  velocidadRef.current = velocidad;
  const autoBpmRef = useRef<boolean>(autoBpm);
  autoBpmRef.current = autoBpm;
  const bpmBaseInicialRef = useRef<number>(sanearBpm(bpmInput, 120));
  const faseAcumIaRef = useRef<number>(0);
  const driftSamplesRef = useRef<DriftSample[]>(driftSamples);
  driftSamplesRef.current = driftSamples;
  const logIdRef = useRef(1);
  const skillEventIdRef = useRef(1);
  const initLoggedRef = useRef(false);
  const logContainerRef = useRef<HTMLDivElement | null>(null);
  const timersRef = useRef<number[]>([]);
  const drumTimersRef = useRef<Partial<Record<DrumName, number>>>({});

  const clearScheduledTimers = useCallback(() => {
    for (const id of timersRef.current) {
      window.clearTimeout(id);
      window.clearInterval(id);
    }
    timersRef.current = [];
    for (const tid of Object.values(drumTimersRef.current)) {
      if (tid !== undefined) window.clearTimeout(tid);
    }
    drumTimersRef.current = {};
  }, []);

  const pushLog = useCallback((msg: string) => {
    const id = logIdRef.current++;
    setLogs((prev) => [
      ...prev.slice(-80),
      { id, text: msg, tone: getTone(msg) },
    ]);
  }, []);

  useEffect(() => {
    if (logs.length <= 3) return;
    const el = logContainerRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [logs]);

  useEffect(() => {
    if (initLoggedRef.current) return;
    initLoggedRef.current = true;
    pushLog(
      `>>> Auto-farm Patapon 3 DXD v${VERSION} listo (usa el asistente Instalador_Patapon.pyw o abre AutoFarm_Patapon.pyw).`
    );
    pushLog(
      "En modo acelerado fija 'Velocidad alternativa' en PPSSPP (ej. 200%, NO 0% ilimitado)."
    );
    pushLog(
      "Atajos en Windows: Ctrl+Alt+S empezar/pausa · Q detener · F perdí Fever · G Fever bien."
    );
  }, [pushLog]);

  useEffect(() => {
    return () => {
      clearScheduledTimers();
    };
  }, [clearScheduledTimers]);

  // Cronómetro de sesión: corre mientras está activo, congela en pausa y conserva duración final al detener
  useEffect(() => {
    const activo = farmState === "esperando" || farmState === "farmeando";
    if (activo) {
      if (stopwatchSegStartMsRef.current === null) {
        stopwatchSegStartMsRef.current = performance.now();
      }
      const actualizar = () => {
        if (stopwatchSegStartMsRef.current !== null) {
          setElapsedMs(
            stopwatchAccumMsRef.current +
              Math.max(0, performance.now() - stopwatchSegStartMsRef.current)
          );
        }
      };
      actualizar();
      const tid = window.setInterval(actualizar, 200);
      return () => window.clearInterval(tid);
    }

    if (stopwatchSegStartMsRef.current !== null) {
      stopwatchAccumMsRef.current += Math.max(
        0,
        performance.now() - stopwatchSegStartMsRef.current
      );
      stopwatchSegStartMsRef.current = null;
      setElapsedMs(stopwatchAccumMsRef.current);
    }
  }, [farmState]);

  const activeCommands = useMemo<CommandName[]>(() => {
    const cmds = slots
      .filter((s) => s.cmd !== "(ninguno)")
      .map((s) => s.cmd as CommandName);
    return cmds.length > 0 ? cmds : ["ataque"];
  }, [slots]);

  const queueMode = habilidadDetect && accionHabilidad === "siguiente";

  const leerSecuencia = useCallback((): CommandName[] => {
    if (queueMode) {
      const idx = Math.max(0, Math.min(activeCommands.length - 1, activeSlotIdx));
      return [activeCommands[idx]];
    }
    const seq: CommandName[] = [];
    for (const slot of slots) {
      if (slot.cmd !== "(ninguno)") {
        seq.push(slot.cmd);
      }
    }
    return seq.length > 0 ? seq : ["ataque"];
  }, [activeCommands, activeSlotIdx, queueMode, slots]);

  const leerSecuenciaRef = useRef(leerSecuencia);
  leerSecuenciaRef.current = leerSecuencia;

  const buildConfigObject = useCallback((): SavedConfig => {
    return {
      cmds: slots.map((s) => s.cmd),
      veces: slots.map(() => 1),
      bpm: sanearBpm(bpmInput, 120.0),
      velocidad: sanearVelocidad(velocidad, 1.0),
      fase: sanearFase(faseInput, 0.0),
      ciclos: Math.max(0, sanearEntero(ciclosInput, 0, 999999, 0)),
      horas: Math.max(0, parseFloat(horasInput.replace(",", ".")) || 0),
      auto: autoBpm,
      ncmd: sanearEntero(ncmdInput, 1, 3, 2),
      audio: usarAudio,
      ia: iaAuto,
      soundEnabled,
      sonido: soundEnabled,
      sonido_opt_v2: true,
      habilidad: habilidadDetect,
      accion_habilidad: accionHabilidad,
      e_ref_ms: initialCfg.e_ref_ms ?? null,
      aguante: Array.isArray(initialCfg.aguante) ? initialCfg.aguante : [],
    };
  }, [
    slots,
    bpmInput,
    velocidad,
    faseInput,
    ciclosInput,
    horasInput,
    autoBpm,
    ncmdInput,
    usarAudio,
    iaAuto,
    soundEnabled,
    habilidadDetect,
    accionHabilidad,
    initialCfg.e_ref_ms,
    initialCfg.aguante,
  ]);

  const serializeExeConfig = useCallback(() => {
    return JSON.stringify(buildConfigObject(), null, 1) + "\n";
  }, [buildConfigObject]);

  useEffect(() => {
    const tid = window.setTimeout(() => {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(buildConfigObject()));
      } catch {
        // ignorar si storage no está disponible
      }
    }, 250);
    return () => window.clearTimeout(tid);
  }, [buildConfigObject]);

  const flashDrum = useCallback(
    (drum: DrumName, ring: RingQuality = "arcoiris") => {
      setFlashing((prev) => (prev[drum] ? prev : { ...prev, [drum]: true }));
      setRingState((prev) =>
        prev[drum] === ring ? prev : { ...prev, [drum]: ring }
      );
      const prevTid = drumTimersRef.current[drum];
      if (prevTid !== undefined) {
        window.clearTimeout(prevTid);
      }
      drumTimersRef.current[drum] = window.setTimeout(() => {
        delete drumTimersRef.current[drum];
        setFlashing((prev) => (!prev[drum] ? prev : { ...prev, [drum]: false }));
      }, 140);
    },
    []
  );

  const handleDrumClick = useCallback(
    (drum: DrumName) => {
      flashDrum(drum, "arcoiris");
    },
    [flashDrum]
  );

  const getCurrentStopwatchSeconds = useCallback(() => {
    const activoMs =
      stopwatchSegStartMsRef.current !== null
        ? Math.max(0, performance.now() - stopwatchSegStartMsRef.current)
        : 0;
    return (stopwatchAccumMsRef.current + activoMs) / 1000;
  }, []);

  const handleClearDriftChart = useCallback(() => {
    setDriftSamples([
      generarMuestraDerivaIA({
        cmd: 0,
        bpmBase: sanearBpm(bpmInput, 120),
        velocidadX: velocidad,
        iaActiva: iaAuto,
        audioActivo: usarAudio,
        faseManualMs: sanearFase(faseInput, 0),
      }),
    ]);
  }, [bpmInput, velocidad, iaAuto, usarAudio, faseInput]);

  const handleClearSkillChart = useCallback(() => {
    const tS = getCurrentStopwatchSeconds();
    const resetPts = construirMuestraProgresoHabilidad({
      hist: [],
      tiempoS: tS,
      progresoPct: skillProgressPctRef.current,
      cmd: cmdsDoneRef.current,
    });
    skillProgressSamplesRef.current = resetPts;
    setSkillProgressSamples(resetPts);
  }, [getCurrentStopwatchSeconds]);

  // Motor visual de compás cuando farmState === "farmeando"
  useEffect(() => {
    if (farmState !== "farmeando") {
      if (farmState === "parado") {
        setLiveStatus("En espera");
        setRingState({
          pata: "neutro",
          pon: "neutro",
          chaka: "neutro",
          don: "neutro",
        });
      }
      return;
    }

    const maxCiclos = Math.max(0, sanearEntero(ciclosInput, 0, 999999, 0));
    let step = 0;
    let alive = true;
    let nextTimerId: number | null = null;

    const tick = () => {
      if (!alive) return;
      const bpm = sanearBpm(bpmInputRef.current, 120);
      const vel = sanearVelocidad(velocidadRef.current, 1);
      const periodMs = (60 / (bpm * vel)) * 1000;
      const seq = leerSecuenciaRef.current();
      const cmdIdx = Math.floor(step / 8) % seq.length;
      const beat = step % 8;
      const cmd = seq[cmdIdx];

      if (beat === 0 && step > 0) {
        const next = cmdsDoneRef.current + 1;
        cmdsDoneRef.current = next;
        setCmdsDone(next);
        const cmdsVentana = Math.max(0, next - lastSkillUpCmdRef.current);
        setCmdsSinceSkillUp(cmdsVentana);

        // Si el Fever está activo el progreso avanza linealmente; si se perdió el Fever se estanca en meseta
        const incremento = feverHealthyRef.current ? 2.4 : 0;
        const nextProgress = Math.min(
          100,
          Math.round((skillProgressPctRef.current + incremento) * 10) / 10
        );
        skillProgressPctRef.current = nextProgress;
        setSkillProgressPct(nextProgress);

        const nextSkillSamples = construirMuestraProgresoHabilidad({
          hist: skillProgressSamplesRef.current,
          tiempoS: getCurrentStopwatchSeconds(),
          progresoPct: nextProgress,
          cmd: next,
        });
        skillProgressSamplesRef.current = nextSkillSamples;
        setSkillProgressSamples(nextSkillSamples);

        const faseActualMs = sanearFase(faseInputRef.current, 0);
        const muestra = generarMuestraDerivaIA({
          cmd: next,
          bpmBase: bpm,
          velocidadX: vel,
          iaActiva: iaAuto,
          audioActivo: usarAudio,
          faseManualMs: faseActualMs,
        });
        const nextHistSnapshot = [
          ...driftSamplesRef.current.slice(-39),
          muestra,
        ];
        driftSamplesRef.current = nextHistSnapshot;
        setDriftSamples(nextHistSnapshot);

        const feverOkAhora =
          !manualFeverLostRef.current && Math.abs(muestra.derivaMs) <= 12;
        if (feverOkAhora !== feverHealthyRef.current) {
          feverHealthyRef.current = feverOkAhora;
          if (soundEnabled) {
            reproducirTonoFever(feverOkAhora ? "recuperado" : "perdido");
          }
        }

        if (iaAuto) {
          // Autocalibración fina de Fase (media móvil 4 muestras) + absorción temprana de deriva en BPM
          if (next >= 4 && nextHistSnapshot.length >= 4) {
            const cal = calcularAutoCalibracionIa({
              faseActualMs,
              bpmActual: bpm,
              bpmBaseInicial: bpmBaseInicialRef.current,
              samples: nextHistSnapshot,
              autoBpm: autoBpmRef.current,
              faseAcumMs: faseAcumIaRef.current,
              periodoCmdS: (periodMs * 8) / 1000,
            });
            if (cal.deltaFaseMs !== 0) {
              const nextFaseStr = String(cal.nuevaFaseMs);
              faseInputRef.current = nextFaseStr;
              setFaseInput(nextFaseStr);
              faseAcumIaRef.current += cal.deltaFaseMs;
            }
            if (cal.calibrado && cal.deltaBpm !== 0) {
              const nextBpmStr = cal.nuevoBpm.toFixed(3);
              bpmInputRef.current = nextBpmStr;
              setBpmInput(nextBpmStr);
              faseAcumIaRef.current *= 0.2;
            }
          }

          const visualScore = evaluarEstadoFeverVisual(
            0.17,
            0.42,
            0.86,
            0.16,
            0.4
          );
          if (next % 5 === 0 || next === 1) {
            const updated = actualizarPerfilIA(
              iaProfileRef.current,
              sanearBpm(bpmInputRef.current, 120),
              sanearFase(faseInputRef.current, 0),
              next,
              0.0
            );
            iaProfileRef.current = updated;
            setIaProfile(updated);
            const comp = calcularCompensacionDerivaAprendida(
              updated,
              periodMs * 8 * 0.001
            );
            setIaStatus(
              `Visión Fever ${Math.round(visualScore * 100)}% · racha ${next} · mejor ${updated.mejorRacha} · comp ${
                comp >= 0 ? "+" : ""
              }${comp.toFixed(2)} ms`
            );
          } else {
            setIaStatus(
              `Visión Fever ${Math.round(visualScore * 100)}% · racha ${next} cmd estables`
            );
          }
          if (next === 30) {
            pushLog(
              ">>> Piloto IA: umbral comando 30 superado con Fever estable y autocalibración activa."
            );
          }
        }
        if (maxCiclos > 0 && next >= maxCiclos) {
          setFarmState("parado");
          pushLog(`>>> Meta alcanzada (${maxCiclos} comandos). Detenido.`);
          return;
        }
      }

      if (beat < 4) {
        const drum = COMANDOS[cmd][beat];
        flashDrum(drum, "arcoiris");
        setLiveStatus(
          `¡${cmd.toUpperCase()}! · tiempo ${beat + 1}/8 (${drum.toUpperCase()} · Xbox ${
            BOTONES[drum]
          })`
        );
      } else {
        setLiveStatus(`¡${cmd.toUpperCase()}! · respuesta ${beat + 1}/8`);
      }
      step += 1;
      nextTimerId = window.setTimeout(tick, periodMs);
    };

    tick();
    return () => {
      alive = false;
      if (nextTimerId !== null) window.clearTimeout(nextTimerId);
    };
  }, [
    farmState,
    ciclosInput,
    iaAuto,
    usarAudio,
    soundEnabled,
    flashDrum,
    pushLog,
  ]);

  const arrancar = useCallback(
    (modo: "tecla" | "ya") => {
      clearScheduledTimers();
      if (farmState === "farmeando" || farmState === "esperando") {
        pushLog("Ya está en marcha. Pulsa ¡Detener! primero.");
        return;
      }

      const ahoraMs = performance.now();
      cmdsDoneRef.current = 0;
      missionStartMsRef.current = ahoraMs;
      stopwatchAccumMsRef.current = 0;
      stopwatchSegStartMsRef.current = ahoraMs;
      lastSkillUpCmdRef.current = 0;
      lastSkillUpMsRef.current = ahoraMs;
      skillProgressPctRef.current = 0;
      lastSkillUpProgressRef.current = 0;
      feverHealthyRef.current = true;
      manualFeverLostRef.current = false;
      activeSlotIdxRef.current = 0;
      bpmBaseInicialRef.current = sanearBpm(bpmInput, 120);
      faseAcumIaRef.current = 0;
      setActiveSlotIdx(0);
      setElapsedMs(0);
      setHasRunOnce(true);
      setCmdsDone(0);
      setCmdsSinceSkillUp(0);
      setSkillProgressPct(0);
      const initSkillSamples = construirMuestraProgresoHabilidad({
        hist: [],
        tiempoS: 0,
        progresoPct: 0,
        cmd: 0,
      });
      skillProgressSamplesRef.current = initSkillSamples;
      setSkillProgressSamples(initSkillSamples);
      setDriftSamples([
        generarMuestraDerivaIA({
          cmd: 0,
          bpmBase: sanearBpm(bpmInput, 120),
          velocidadX: velocidad,
          iaActiva: iaAuto,
          audioActivo: usarAudio,
          faseManualMs: sanearFase(faseInput, 0),
        }),
      ]);
      setSyncPct(92);
      setSyncMsg(
        usarAudio
          ? "Alineación WASAPI simulada: ±6 ms (en el .exe lee PPSSPP real)"
          : "Margen de sincronía estimado"
      );

      const seq = leerSecuencia();
      const first = COMANDOS[seq[0]][0];

      if (modo === "tecla") {
        setFarmState("esperando");
        setLiveStatus(
          `Esperando ${ncmdInput} comando(s) en PPSSPP (empieza con ${first.toUpperCase()})`
        );
        if (iaAuto) {
          setIaStatus(
            "Piloto IA listo · esperando tus primeros comandos en PPSSPP"
          );
        }
        pushLog(
          `Esperando tus ${ncmdInput} comando(s) iniciales (empieza con ${first.toUpperCase()}, tecla ${TECLAS[
            first
          ].toUpperCase()})...`
        );
        const tid = window.setTimeout(() => {
          const tInicio = performance.now();
          missionStartMsRef.current = tInicio;
          lastSkillUpMsRef.current = tInicio;
          setFarmState("farmeando");
          if (iaAuto) {
            setIaStatus(
              "Piloto IA activo · vigilando movimientos, borde Fever y deriva"
            );
          }
          pushLog(">>> Compás detectado. Modo AUTO-FARM activo.");
        }, 1400);
        timersRef.current.push(tid);
      } else {
        setFarmState("farmeando");
        if (iaAuto) {
          setIaStatus(
            "Piloto IA activo · vigilando movimientos, borde Fever y deriva"
          );
        }
        pushLog(
          `>>> ¡En marcha! Secuencia: ${seq.map((s) => s.toUpperCase()).join(" · ")}.`
        );
      }
    },
    [
      bpmInput,
      clearScheduledTimers,
      farmState,
      faseInput,
      iaAuto,
      leerSecuencia,
      ncmdInput,
      pushLog,
      usarAudio,
      velocidad,
    ]
  );

  const handleStartKey = useCallback(() => arrancar("tecla"), [arrancar]);
  const handleStartNow = useCallback(() => arrancar("ya"), [arrancar]);

  const alternarPausa = useCallback(() => {
    if (farmState === "parado") {
      pushLog("No hay sesión activa. Pulsa ¡EMPEZAR! o Empezar ya.");
      return;
    }
    if (farmState === "en pausa") {
      setFarmState("farmeando");
      pushLog(">>> Sesión reanudada.");
    } else {
      clearScheduledTimers();
      setFarmState("en pausa");
      setLiveStatus("En pausa");
      pushLog("Sesión en pausa.");
    }
  }, [clearScheduledTimers, farmState, pushLog]);

  const detener = useCallback(() => {
    clearScheduledTimers();
    activeSlotIdxRef.current = 0;
    setActiveSlotIdx(0);
    setFarmState("parado");
    setLiveStatus("En espera");
    if (iaAuto && !iaProfile) {
      setIaStatus(
        "Esperando inicio · captura visual GDI + autofarm_ia_memoria.json en Windows"
      );
    }
    setRingState({
      pata: "neutro",
      pon: "neutro",
      chaka: "neutro",
      don: "neutro",
    });
    pushLog("Auto-farm detenido.");
  }, [clearScheduledTimers, iaAuto, iaProfile, pushLog]);

  const simularSubidaHabilidad = useCallback(
    (telemetria?: {
      qolPopupScore?: number;
      audioChimeScore?: number;
      visualBannerScore?: number;
      progresoActualPct?: number;
      umbralConfianza?: number;
    }) => {
      const ahoraMs = performance.now();
      const cmdsAhora = cmdsDoneRef.current;
      const cmdsEnVentana = Math.max(0, cmdsAhora - lastSkillUpCmdRef.current);
      const progresoActual =
        telemetria?.progresoActualPct ?? skillProgressPctRef.current;
      const progresoPrevio = lastSkillUpProgressRef.current;
      const huboProgreso =
        progresoActual - progresoPrevio >= 1.5 &&
        cmdsEnVentana >= SKILL_MIN_CMD_WINDOW;

      const validacion = validarCambioEstadoHabilidad({
        farmState,
        habilidadDetect,
        cmdsDone: cmdsAhora,
        ultimoEventoCmd: lastSkillUpCmdRef.current,
        minCmdsWindow: SKILL_MIN_CMD_WINDOW,
        segsDesdeInicio:
          missionStartMsRef.current > 0
            ? (ahoraMs - missionStartMsRef.current) / 1000
            : 0,
        segsDesdeUltima:
          lastSkillUpMsRef.current > 0
            ? (ahoraMs - lastSkillUpMsRef.current) / 1000
            : 0,
        velocidadX: velocidadRef.current,
        progresoActualPct: progresoActual,
        progresoEnUltimoEventoPct: progresoPrevio,
        audioChimeScore:
          telemetria?.audioChimeScore ?? (usarAudio && huboProgreso ? 0.68 : 0.12),
        visualBannerScore: telemetria?.visualBannerScore ?? 0.12,
        qolPopupScore:
          telemetria?.qolPopupScore ?? (huboProgreso ? 0.92 : 0.42),
        audioActivo: usarAudio,
        visionActiva: true,
        umbralConfianza:
          telemetria?.umbralConfianza ?? SKILL_CONFIDENCE_THRESHOLD,
      });

      const auditEntry: SkillEventAuditEntry = {
        id: skillEventIdRef.current++,
        hora: new Date().toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        }),
        cmd: cmdsAhora,
        estado: validacion.permitido ? "validado" : "bloqueado",
        fuente:
          validacion.fuente === "ninguna"
            ? usarAudio
              ? "Madwig QoL + audio"
              : "Madwig QoL"
            : validacion.fuente,
        confianzaPct: Math.round(validacion.confianza * 100),
        umbralPct: Math.round(validacion.umbral * 100),
        progresoDeltaPct: validacion.progresoDeltaPct,
        cmdsEnVentana: validacion.cmdsEnVentana,
        minCmdsWindow: validacion.minCmdsWindow,
        motivo: validacion.motivo,
        detalle: validacion.mensaje,
      };
      setSkillEvents((prev) => [auditEntry, ...prev].slice(0, 50));

      if (!validacion.permitido) {
        pushLog(`! Simulación bloqueada: ${validacion.mensaje}`);
        return;
      }

      lastSkillUpCmdRef.current = cmdsAhora;
      lastSkillUpMsRef.current = ahoraMs;
      setCmdsSinceSkillUp(0);

      const skillUpSamples = construirMuestraProgresoHabilidad({
        hist: skillProgressSamplesRef.current,
        tiempoS: getCurrentStopwatchSeconds(),
        progresoPct: progresoActual,
        cmd: cmdsAhora,
        esSubidaValidada: true,
      });
      skillProgressSamplesRef.current = skillUpSamples;
      setSkillProgressSamples(skillUpSamples);

      if (soundEnabled) {
        reproducirTonoFever("habilidad");
      }

      const confPct = Math.round(validacion.confianza * 100);
      const trans = avanzarColaHabilidad(
        activeCommands,
        activeSlotIdxRef.current,
        accionHabilidad
      );

      if (accionHabilidad === "siguiente" && !trans.colaCompletada) {
        activeSlotIdxRef.current = trans.nextSlotIdx;
        setActiveSlotIdx(trans.nextSlotIdx);
        skillProgressPctRef.current = 0;
        lastSkillUpProgressRef.current = 0;
        setSkillProgressPct(0);
        pushLog(
          `>>> ¡SUBIDA DE HABILIDAD VALIDADA (${validacion.fuente} · ${confPct}%)! Cambiando de ${trans.comandoPrevio.toUpperCase()} -> ${trans.comandoNuevo.toUpperCase()} sin cortar el ritmo.`
        );
        return;
      }

      lastSkillUpProgressRef.current = progresoActual;

      if (trans.colaCompletada) {
        clearScheduledTimers();
        setFarmState("en pausa");
        setLiveStatus("En pausa (habilidades completadas)");
        pushLog(
          `>>> ¡SUBIDA DE HABILIDAD VALIDADA (${validacion.fuente} · ${confPct}%)! Todas las habilidades de la cola completadas (${trans.comandoPrevio.toUpperCase()}). Auto-farm en pausa.`
        );
        return;
      }

      if (trans.nextState === "en pausa") {
        clearScheduledTimers();
        setFarmState("en pausa");
        setLiveStatus("En pausa (habilidad subida)");
        pushLog(
          `>>> ¡SUBIDA DE HABILIDAD VALIDADA (${validacion.fuente} · ${confPct}%)! Auto-farm en pausa para revisar en PPSSPP.`
        );
      } else if (trans.nextState === "parado") {
        clearScheduledTimers();
        activeSlotIdxRef.current = 0;
        setActiveSlotIdx(0);
        skillProgressPctRef.current = 0;
        lastSkillUpProgressRef.current = 0;
        setSkillProgressPct(0);
        setFarmState("parado");
        setLiveStatus("En espera");
        pushLog(
          `>>> ¡SUBIDA DE HABILIDAD VALIDADA (${validacion.fuente} · ${confPct}%)! Auto-farm detenido automáticamente.`
        );
      } else {
        pushLog(
          `>>> ¡SUBIDA DE HABILIDAD VALIDADA (${validacion.fuente} · ${confPct}%)! Aviso emitido (el farm continúa).`
        );
      }
    },
    [
      accionHabilidad,
      activeCommands,
      clearScheduledTimers,
      farmState,
      habilidadDetect,
      pushLog,
      soundEnabled,
      usarAudio,
    ]
  );

  const probarTambores = useCallback(() => {
    if (farmState === "farmeando" || farmState === "esperando") {
      pushLog("Detén la sesión actual antes de probar los tambores.");
      return;
    }
    clearScheduledTimers();
    setFarmState("probando");
    setLiveStatus("Probando los 4 tambores...");
    pushLog("Probando secuencia PATA -> PON -> CHAKA -> DON...");

    const order: DrumName[] = ["pata", "pon", "chaka", "don"];
    const stepMs = Math.max(
      240,
      (60 / (sanearBpm(bpmInput, 120) * sanearVelocidad(velocidad, 1))) * 1000
    );

    order.forEach((drum, idx) => {
      const tid = window.setTimeout(() => {
        flashDrum(drum, "arcoiris");
        setLiveStatus(
          `Prueba: ${drum.toUpperCase()} (Xbox ${BOTONES[drum]} · Tecla ${TECLAS[
            drum
          ].toUpperCase()})`
        );
      }, idx * stepMs);
      timersRef.current.push(tid);
    });

    const endTid = window.setTimeout(() => {
      setFarmState("parado");
      setLiveStatus("En espera");
      pushLog(">>> Prueba de tambores completada.");
    }, order.length * stepMs + 320);
    timersRef.current.push(endTid);
  }, [bpmInput, clearScheduledTimers, farmState, flashDrum, pushLog, velocidad]);

  const marcarFeverBien = useCallback(() => {
    manualFeverLostRef.current = false;
    feverHealthyRef.current = true;
    if (soundEnabled) {
      reproducirTonoFever("recuperado");
    }
    setSyncPct(96);
    setSyncMsg("Fever confirmado · sincronía estable");
    setDriftSamples((hist) => {
      const lastCmd = hist.length > 0 ? hist[hist.length - 1].cmd : 0;
      const punto = Math.max(cmdsDoneRef.current + 1, lastCmd + 1);
      return [
        ...hist.slice(-39),
        {
          cmd: punto,
          etiqueta: `#${punto}`,
          derivaMs: 0.4,
          correccionIaMs: iaAuto ? -0.4 : 0,
          estabilidadPct: 98,
        },
      ];
    });
    if (iaAuto) {
      const rachaActual = Math.max(1, cmdsDoneRef.current || 12);
      const next = actualizarPerfilIA(
        iaProfileRef.current,
        sanearBpm(bpmInput, 120),
        sanearFase(faseInput, 0),
        rachaActual,
        0.0
      );
      iaProfileRef.current = next;
      setIaProfile(next);
      setIaStatus(
        `Refuerzo positivo guardado · mejor racha ${next.mejorRacha} cmd · exp ${next.experiencias}`
      );
    }
    pushLog(">>> Fever confirmado bien.");
  }, [bpmInput, faseInput, iaAuto, pushLog, soundEnabled]);

  const marcarFeverPerdido = useCallback(() => {
    manualFeverLostRef.current = true;
    feverHealthyRef.current = false;
    if (soundEnabled) {
      reproducirTonoFever("perdido");
    }
    setSyncPct(48);
    setSyncMsg("Fever perdido · ajusta Fase (±2 / ±10 ms) o activa WASAPI");
    if (farmState === "farmeando") {
      const stallSamples = construirMuestraProgresoHabilidad({
        hist: skillProgressSamplesRef.current,
        tiempoS: Math.max(
          getCurrentStopwatchSeconds(),
          (skillProgressSamplesRef.current.at(-1)?.tiempoS ?? 0) + 1.5
        ),
        progresoPct: skillProgressPctRef.current,
        cmd: cmdsDoneRef.current + 1,
      });
      skillProgressSamplesRef.current = stallSamples;
      setSkillProgressSamples(stallSamples);
    }
    setDriftSamples((hist) => {
      const lastCmd = hist.length > 0 ? hist[hist.length - 1].cmd : 0;
      const punto = Math.max(cmdsDoneRef.current + 1, lastCmd + 1);
      return [
        ...hist.slice(-39),
        {
          cmd: punto,
          etiqueta: `#${punto}`,
          derivaMs: 14.5,
          correccionIaMs: iaAuto ? -6.0 : 0,
          estabilidadPct: 54,
        },
      ];
    });
    if (iaAuto) {
      setIaStatus(
        "Caída registrada · en Windows la IA reajusta fase y evita esa deriva en la siguiente racha"
      );
    }
    pushLog("! Fever perdido marcado. Ajusta Fase (±2 / ±10 ms) en ajustes.");
  }, [farmState, getCurrentStopwatchSeconds, iaAuto, pushLog, soundEnabled]);

  const handleSlotCmdChange = useCallback(
    (idx: number, cmd: CommandName | "(ninguno)") => {
      setSlots((prev) => prev.map((s, i) => (i === idx ? { ...s, cmd } : s)));
    },
    []
  );

  const handleBpmBlur = useCallback(() => {
    setBpmInput((prev) => sanearBpm(prev, 120.0).toFixed(3));
  }, []);

  const ajustarBpm = useCallback((d: number) => {
    setBpmInput((prev) =>
      sanearBpm(sanearBpm(prev, 120) + d, 120).toFixed(3)
    );
  }, []);

  const handleFaseBlur = useCallback(() => {
    setFaseInput((prev) => sanearFase(prev, 0).toFixed(0));
  }, []);

  const ajustarFase = useCallback((ms: number) => {
    setFaseInput((prev) =>
      sanearFase(sanearFase(prev, 0) + ms, 0).toFixed(0)
    );
  }, []);

  const handleNcmdChange = useCallback((rawValue: string) => {
    setNcmdInput(sanearEntero(rawValue, 1, 3, 2));
  }, []);

  const handleSelectSpeed = useCallback((speed: number) => {
    setVelocidad(sanearVelocidad(speed, 1));
  }, []);

  const handleExportJson = useCallback(() => {
    downloadSingleFile("autofarm_config.json", serializeExeConfig());
    pushLog(">>> Exportado autofarm_config.json junto a tu configuración actual.");
  }, [pushLog, serializeExeConfig]);

  const firstDrum = useMemo(
    () => COMANDOS[leerSecuencia()[0]][0],
    [leerSecuencia]
  );
  const bpmNum = sanearBpm(bpmInput, 120) || 120;
  const effBpm = bpmNum * velocidad;
  const sPerCmd = (8 * 60) / effBpm;
  const faseNum = sanearFase(faseInput, 0);
  const iaPrecision = useMemo(
    () => calcularPrecisionIa(driftSamples, iaAuto),
    [driftSamples, iaAuto]
  );

  const footerBg =
    farmState === "farmeando"
      ? "#3f7d2a"
      : farmState === "en pausa" ||
        farmState === "esperando" ||
        farmState === "probando"
      ? "#c98a14"
      : "#53341a";

  const inputCls =
    "patapon-input h-8 rounded-md border border-[#6e4724]/70 bg-[#fffaf0] px-2 text-center font-mono text-xs font-semibold tabular-nums text-[#3a2210] shadow-[inset_0_1px_2px_rgba(58,34,16,0.08)] transition-colors focus:border-[#c98a14]";

  const stepperCls =
    "patapon-stepper-btn h-8 cursor-pointer rounded border border-[#5a3a1e]/80 bg-[#7a4a22] px-1.5 font-mono text-[11px] font-semibold tabular-nums text-[#fff8e1] transition-colors duration-150 hover:bg-[#91592a] active:translate-y-px whitespace-nowrap";

  return (
    <div
      data-testid="app-root"
      data-platform={isWindows ? "windows" : "web"}
      className={`patapon-scroll patapon-workspace-scroll flex h-dvh w-full flex-col overflow-auto bg-[#24160f] text-[#3a2210] ${
        isWindows ? "platform-windows" : ""
      }`}
    >
      <div className="patapon-workspace-inner flex min-h-full w-full flex-col">
        <HeaderBanner iaPrecision={iaPrecision} />

        <main className="patapon-main mx-auto grid w-full max-w-[1320px] flex-1 grid-cols-1 gap-3.5 p-3.5 lg:grid-cols-3 lg:items-stretch">
        {/* COLUMNA IZQUIERDA */}
        <div className="patapon-col flex flex-col gap-3.5">
          <div id="sec-redoble" className="scroll-mt-12">
            <CommandSelectorPanel
              slots={slots}
              firstDrum={firstDrum}
              queueMode={queueMode}
              activeSlotIdx={Math.min(activeSlotIdx, Math.max(0, activeCommands.length - 1))}
              onSlotCmdChange={handleSlotCmdChange}
            />
          </div>

          <div id="sec-ajustes" className="flex flex-1 flex-col scroll-mt-12">
            <BattleSettingsPanel
              bpmInput={bpmInput}
              faseInput={faseInput}
              ncmdInput={ncmdInput}
              ciclosInput={ciclosInput}
              horasInput={horasInput}
              velocidad={velocidad}
              effBpm={effBpm}
              sPerCmd={sPerCmd}
              inputCls={inputCls}
              stepperCls={stepperCls}
              onBpmChange={setBpmInput}
              onBpmBlur={handleBpmBlur}
              onAdjustBpm={ajustarBpm}
              onFaseChange={setFaseInput}
              onFaseBlur={handleFaseBlur}
              onAdjustFase={ajustarFase}
              onNcmdChange={handleNcmdChange}
              onCiclosChange={setCiclosInput}
              onHorasChange={setHorasInput}
              onSelectSpeed={handleSelectSpeed}
            />
          </div>
        </div>

        {/* COLUMNA CENTRAL */}
        <div className="patapon-col flex flex-col gap-3.5">
          <div id="sec-tambores" className="scroll-mt-12">
            <LiveDrumsPanel
              ringState={ringState}
              flashing={flashing}
              liveStatus={liveStatus}
              syncPct={syncPct}
              syncMsg={syncMsg}
              onDrumClick={handleDrumClick}
              onFeverGood={marcarFeverBien}
              onFeverLost={marcarFeverPerdido}
            />
          </div>

          <div id="sec-afinador" className="flex flex-1 flex-col scroll-mt-12">
            <TunerPanel
              usarAudio={usarAudio}
              autoBpm={autoBpm}
              iaAuto={iaAuto}
              soundEnabled={soundEnabled}
              habilidadDetect={habilidadDetect}
              accionHabilidad={accionHabilidad}
              isStopped={farmState === "parado"}
              farmState={farmState}
              cmdsEnVentana={cmdsSinceSkillUp}
              minCmdsWindow={SKILL_MIN_CMD_WINDOW}
              skillProgressPct={skillProgressPct}
              confidenceThresholdPct={Math.round(SKILL_CONFIDENCE_THRESHOLD * 100)}
              iaProfile={iaProfile}
              iaStatus={iaStatus}
              onToggleAudio={setUsarAudio}
              onToggleAutoBpm={setAutoBpm}
              onToggleIaAuto={setIaAuto}
              onToggleSoundEnabled={setSoundEnabled}
              onToggleHabilidadDetect={setHabilidadDetect}
              onChangeAccionHabilidad={setAccionHabilidad}
              onSimulateSkillUp={() => simularSubidaHabilidad()}
            />
          </div>
        </div>

        {/* COLUMNA DERECHA */}
        <div className="patapon-col flex flex-col gap-3.5">
          <div id="sec-farmear" className="scroll-mt-12">
            <FarmControlPanel
              elapsedMs={elapsedMs}
              farmState={farmState}
              hasRunOnce={hasRunOnce}
              onStartKey={handleStartKey}
              onStartNow={handleStartNow}
              onTogglePause={alternarPausa}
              onStop={detener}
              onTestDrums={probarTambores}
              onExportJson={handleExportJson}
            />
          </div>

          <PataponLogPanel
            logs={logs}
            skillEvents={skillEvents}
            skillProgressSamples={skillProgressSamples}
            farmState={farmState}
            containerRef={logContainerRef}
            onClearSkillEvents={() => setSkillEvents([])}
            onClearSkillChart={handleClearSkillChart}
          />
        </div>
      </main>

      <div id="sec-deriva" className="patapon-chart-wrap w-full scroll-mt-12 px-3.5">
        <DriftChartPanel
          samples={driftSamples}
          iaAuto={iaAuto}
          onClear={handleClearDriftChart}
        />
      </div>

      <footer
        data-testid="status-footer"
        style={{ backgroundColor: footerBg }}
        className="patapon-footer mx-3.5 mb-3.5 flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#6e4724] px-4 py-2 font-mono text-xs font-medium tabular-nums text-[#fff4d4] transition-colors duration-150"
      >
        <span>
          Estado: {farmState} · tiempo: {formatearCronometro(elapsedMs)} · comandos:{" "}
          {cmdsDone} · vel: {velocidad.toFixed(2)}x ({effBpm.toFixed(1)} BPM) · fase{" "}
          {faseNum >= 0 ? `+${faseNum.toFixed(0)}` : faseNum.toFixed(0)} ms
        </span>
        <span className="font-semibold text-[#ffd27a]">v{VERSION}</span>
      </footer>
      </div>
    </div>
  );
}

export default App;
