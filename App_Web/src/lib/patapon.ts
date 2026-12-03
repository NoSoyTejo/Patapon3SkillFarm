export const VERSION = "5.3";

export type DrumName = "pata" | "pon" | "chaka" | "don";
export type CommandName = "ataque" | "marcha" | "defensa" | "carga" | "retirada";
export type RingQuality = "arcoiris" | "amarillo" | "gris" | "negro" | "neutro";
export type LogTone = "err" | "aviso" | "ok" | "normal";

export const BOTONES: Record<DrumName, string> = {
  pata: "X",
  pon: "B",
  chaka: "Y",
  don: "A",
};

export const TECLAS: Record<DrumName, string> = {
  pata: "a",
  pon: "x",
  chaka: "s",
  don: "z",
};

export const COMANDOS: Record<CommandName, [DrumName, DrumName, DrumName, DrumName]> = {
  ataque: ["pon", "pon", "pata", "pon"],
  marcha: ["pata", "pata", "pata", "pon"],
  defensa: ["chaka", "chaka", "pata", "pon"],
  carga: ["pon", "pon", "chaka", "chaka"],
  retirada: ["pon", "pata", "pon", "pata"],
};

export const COMMAND_LIST: CommandName[] = [
  "ataque",
  "marcha",
  "defensa",
  "carga",
  "retirada",
];

export const PALETTE = {
  FONDO: "#2a1a12",
  PERG: "#f1dfae",
  BORDE: "#5a3a1e",
  TINTA: "#3a2210",
  CREMA: "#fff1c9",
  CAMPO: "#fff8e1",
  NEGRO: "#120a06",
  ROJO: "#b3261e",
  VERDE: "#3f7d2a",
  DORADO: "#c98a14",
  AZUL: "#2f5f9f",
  MARRON: "#7a4a22",
} as const;

export const TAMBOR: Record<DrumName, [string, string]> = {
  pata: ["#e0562b", "#ffb08a"],
  pon: ["#3fa34d", "#a8f0b0"],
  chaka: ["#d9ad1c", "#fff09a"],
  don: ["#3f78c8", "#a9cdf5"],
};

export const ARCO = [
  "#ff3b30",
  "#ff9500",
  "#ffd60a",
  "#34c759",
  "#32ade6",
  "#af52de",
] as const;

export const COLOR_ARO: Record<Exclude<RingQuality, "arcoiris">, string> = {
  amarillo: "#f5c518",
  gris: "#8e8e93",
  negro: "#000000",
  neutro: "#8a6a44",
};

export interface LogEntry {
  id: number;
  text: string;
  tone: LogTone;
}

export interface SkillEventAuditEntry {
  id: number;
  hora: string;
  cmd: number;
  estado: "validado" | "bloqueado";
  fuente: string;
  confianzaPct: number;
  umbralPct: number;
  progresoDeltaPct: number;
  cmdsEnVentana: number;
  minCmdsWindow: number;
  motivo: string;
  detalle: string;
}

export interface CommandSlot {
  cmd: CommandName | "(ninguno)";
  times: number;
}

export const VELOCIDADES_TURBO = [1, 1.5, 2, 3, 4] as const;

export type SkillUpAction = "pausar" | "siguiente" | "detener" | "avisar";

export interface SavedConfig {
  cmds: Array<CommandName | "(ninguno)">;
  veces: number[];
  bpm: number;
  velocidad?: number;
  fase: number;
  ciclos: number;
  horas: number;
  auto: boolean;
  ncmd: number;
  audio: boolean;
  e_ref_ms: number | null;
  aguante: number[];
  ia?: boolean;
  soundEnabled?: boolean;
  sonido?: boolean;
  sonido_opt_v2?: boolean;
  habilidad?: boolean;
  accion_habilidad?: SkillUpAction;
}
