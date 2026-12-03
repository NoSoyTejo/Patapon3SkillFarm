import test from "node:test";
import assert from "node:assert/strict";
import {
  actualizarPerfilIA,
  avanzarColaHabilidad,
  calcularAnclaTapIn,
  calcularAutoCalibracionIa,
  calcularBpmEquilibrio,
  calcularCompensacionDerivaAprendida,
  calcularCorreccionPll,
  calcularMantenerEfectivoMs,
  calcularPeriodoEfectivo,
  calcularPrecisionIa,
  calcularReajusteSuaveFase,
  construirMuestraProgresoHabilidad,
  estimarCompas,
  evaluarCalidadAro,
  evaluarDeteccionHabilidad,
  evaluarEstadoFeverVisual,
  evaluarTendenciaProgresoHabilidad,
  formatearCronometro,
  formatearTiempoCorto,
  generarMuestraDerivaIA,
  parsearSecuencia,
  regresionLineal,
  sanearBpm,
  sanearFase,
  sanearVelocidad,
  validarCambioEstadoHabilidad,
  SKILL_CONFIDENCE_THRESHOLD,
  SKILL_MIN_CMD_WINDOW,
  type AdjustmentPoint,
} from "../src/lib/rhythmMath";
import { buildZipBlob, crc32 } from "../utils/zipBuilder";

test("parsearSecuencia expande multiplicadores y rechaza comandos inválidos", () => {
  assert.deepEqual(parsearSecuencia("ataque*2, marcha"), [
    "ataque",
    "ataque",
    "marcha",
  ]);
  assert.throws(() => parsearSecuencia("invalido"), /Comando desconocido/);
  assert.throws(() => parsearSecuencia(" , "), /vacía/);
});

test("sanearBpm y sanearFase evitan NaN y respetan rangos seguros", () => {
  assert.equal(sanearBpm("abc", 120), 120);
  assert.equal(sanearBpm("119,955"), 119.955);
  assert.equal(sanearBpm(500), 240);
  assert.equal(sanearFase("no-num", 0), 0);
  assert.equal(sanearFase(25.6), 26);
});

test("modo acelerado escala periodo y duración de pulsación de forma segura", () => {
  assert.equal(sanearVelocidad("2,5"), 2.5);
  assert.equal(sanearVelocidad(10), 6.0);
  assert.equal(sanearVelocidad("bad", 1.0), 1.0);

  // A 120 BPM y 2x el periodo baja de 0.5 s a 0.25 s
  assert.equal(calcularPeriodoEfectivo(120, 2.0), 0.25);
  // A 1x mantener = 40 ms; a 4x (periodo 125 ms), 30% = 37.5 ms; a 6x (83.3 ms), 30% = 25 ms
  assert.equal(calcularMantenerEfectivoMs(40, 120, 1.0), 40);
  assert.equal(calcularMantenerEfectivoMs(40, 120, 4.0), 37.5);
  assert.equal(calcularMantenerEfectivoMs(40, 120, 6.0), 25);
});

test("zipBuilder produce CRC32 estándar y cabecera PKZIP válida", async () => {
  const bytes = new TextEncoder().encode("123456789");
  assert.equal(crc32(bytes), 0xcbf43926);

  const blob = buildZipBlob([{ name: "test.txt", content: "hola patapon" }]);
  const buf = new Uint8Array(await blob.arrayBuffer());
  // PK\x03\x04
  assert.equal(buf[0], 0x50);
  assert.equal(buf[1], 0x4b);
  assert.equal(buf[2], 0x03);
  assert.equal(buf[3], 0x04);
});

test("calcularAnclaTapIn promedia golpes buenos y descarta outliers humanos", () => {
  const p = 0.5;
  const t0 = 10.0;
  // 8 golpes de 2 comandos con pequeño jitter humano y 1 outlier de +250 ms
  const tomas: Array<[number, string]> = [
    [t0 + 0.01, "x"],
    [t0 + 0.5 - 0.01, "x"],
    [t0 + 1.0 + 0.005, "a"],
    [t0 + 1.5 - 0.005, "x"],
    [t0 + 4.0 + 0.25, "x"], // outlier > 100 ms
    [t0 + 4.5 + 0.002, "x"],
    [t0 + 5.0 - 0.002, "a"],
    [t0 + 5.5, "x"],
  ];
  const res = calcularAnclaTapIn(tomas, p, 8, t0 + 7.0);
  assert.ok(res !== null);
  assert.equal(res.usados, 7);
  assert.ok(Math.abs(res.ancla - t0) < 0.005);
});

test("regresionLineal y calcularBpmEquilibrio convergen a ~119.95 BPM con deriva simulada", () => {
  // Simulamos el juego yendo a 119.95 BPM mientras el script está en 120.000 BPM
  // Deriva esperada ≈ +0.4168 ms por segundo
  const B0 = 120.0;
  const slopeMsPerS = (B0 / 119.95 - 1.0) * 1000.0;
  const pts: AdjustmentPoint[] = [
    [0, 0, "inicio"],
    [120, 120 * slopeMsPerS, "ajuste"],
    [240, 240 * slopeMsPerS, "ajuste"],
    [360, 360 * slopeMsPerS, "ajuste"],
  ];
  const reg = regresionLineal(pts);
  assert.ok(reg !== null);
  assert.ok(reg[2] > 0.99);
  const eq = calcularBpmEquilibrio(pts, B0);
  assert.ok(eq !== null);
  assert.ok(Math.abs(eq - 119.95) <= 0.002);
});

test("estimarCompas detecta 120 BPM reales e ignora golpes propios", () => {
  const realPeriod = 60.0 / 119.95;
  const off = 100.0;
  const ahora = 130.0;
  const eventos: Array<[number, number]> = [];
  const hits: number[] = [];

  // Generamos 50 tiempos del juego a 119.95 BPM con fase conocida
  for (let i = 0; i < 50; i++) {
    const tAbs = 102.0 + i * realPeriod;
    eventos.push([tAbs - off, 1.5]);
    // Agregamos golpes propios contaminados +60 ms que deben ser ignorados
    const tHit = tAbs + 0.06;
    hits.push(tHit);
    eventos.push([tHit - off, 3.0]);
  }

  const est = estimarCompas(eventos, [off], hits, 0.5, 0.01, 30.0, ahora, 12, 1);
  assert.ok(est !== null);
  assert.ok(Math.abs(est.periodo - realPeriod) < 0.001);
  assert.ok(est.conf > 0.7);
});

test("calcularCorreccionPll fija referencia y acota corrección a ±4 ms", () => {
  const eHist: Array<[number, number]> = [];
  let eRef: number | null = null;
  let idApp = 0;
  for (let i = 1; i <= 8; i++) {
    const res = calcularCorreccionPll(
      { periodo: 0.5, fase: 0.015, conf: 0.85, n: 40, t: 10 + i, id: i },
      10.0,
      eRef,
      idApp,
      eHist,
      10 + i
    );
    eRef = res.nuevoERef;
    idApp = res.nuevoIdAplicado;
  }
  assert.ok(eRef !== null);
  assert.ok(Math.abs(eRef - 0.015) < 0.001);

  // Desvío moderado (+10 ms respecto a referencia) -> corrección +5 ms capada a +4 ms
  const corr = calcularCorreccionPll(
    { periodo: 0.5, fase: 0.025, conf: 0.85, n: 40, t: 20, id: 9 },
    10.0,
    eRef,
    idApp,
    eHist,
    20
  );
  assert.ok(Math.abs(corr.correccionS - 0.004) < 0.0001);

  // Desvío absurdo (> 60 ms) -> ignorado (0)
  const corrBad = calcularCorreccionPll(
    { periodo: 0.5, fase: 0.12, conf: 0.85, n: 40, t: 21, id: 10 },
    10.0,
    eRef,
    9,
    eHist,
    21
  );
  assert.equal(corrBad.correccionS, 0.0);
});

test("evaluarCalidadAro clasifica arcoiris, amarillo y gris correctamente", () => {
  assert.equal(evaluarCalidadAro(2, true, 10, 5, null), "arcoiris");
  assert.equal(evaluarCalidadAro(2, true, 20, 0, null), "amarillo");
  assert.equal(evaluarCalidadAro(2, true, 30, 0, null), "gris");
  assert.equal(evaluarCalidadAro(20, false, null, null, 0.1), "gris");
  assert.equal(evaluarCalidadAro(1, false, null, null, 0.85), "amarillo");
});

test("calcularBpmEquilibrio funciona en modo acelerado 2x tras comando 30 (~60 s reales)", () => {
  const B0 = 120.0;
  const slopeMsPerS = (B0 / 119.95 - 1.0) * 1000.0;
  const pts: AdjustmentPoint[] = [
    [0, 0, "inicio"],
    [60, 60 * slopeMsPerS, "ajuste"],
  ];
  assert.equal(calcularBpmEquilibrio(pts, B0, 1.0), null);
  const eq2x = calcularBpmEquilibrio(pts, B0, 2.0);
  assert.ok(eq2x !== null && Math.abs(eq2x - 119.95) <= 0.002);
});

test("calcularCorreccionPll envuelve fase cerca de ±P/2 y exige confianza >= 0.35", () => {
  const eHist: Array<[number, number]> = [];
  // eRef ≈ +0.245 s; siguiente lectura cruza +0.250 s y aparece como -0.245 s (+10 ms reales)
  const corrWrap = calcularCorreccionPll(
    { periodo: 0.5, fase: -0.245, conf: 0.8, n: 40, t: 20, id: 12 },
    10.0,
    0.245,
    11,
    eHist,
    20
  );
  assert.ok(
    Math.abs(corrWrap.correccionS - 0.004) < 0.0001,
    `correccionS=${corrWrap.correccionS}`
  );

  const weak = calcularCorreccionPll(
    { periodo: 0.5, fase: 0.0, conf: 0.3, n: 40, t: 21, id: 13 },
    10.0,
    0.0,
    12,
    eHist,
    21
  );
  assert.equal(weak.correccionS, 0.0);
  assert.match(weak.audioEstado, /señal débil/);
});

test("crear_exe.bat incluye --collect-all vgamepad, --collect-all pywin32 y DLL de ViGEm", async () => {
  const { WINDOWS_BUNDLE_ENTRIES } = await import("../src/lib/windowsBundle");
  const bat = WINDOWS_BUNDLE_ENTRIES.find((e) => e.name === "crear_exe.bat");
  assert.ok(bat !== undefined);
  assert.match(bat.content, /--collect-all vgamepad/);
  assert.match(bat.content, /--collect-binaries vgamepad/);
  assert.match(bat.content, /--collect-all pywin32/);
  assert.match(bat.content, /--optimize 2/);
  assert.match(bat.content, /--upx-dir/);
  assert.match(bat.content, /--exclude-module matplotlib/);
  assert.match(bat.content, /ViGEmClient\.dll/);

  const py = WINDOWS_BUNDLE_ENTRIES.find(
    (e) => e.name === "autofarm_patapon.py"
  );
  assert.ok(py !== undefined);
  assert.match(py.content, /class VisionSensor:/);
  assert.match(py.content, /class CerebroIA:/);
  assert.match(py.content, /def reiniciar\(/);
  assert.match(py.content, /def activar_ia\(/);
  assert.match(py.content, /TAMBORES EN VIVO \(MANDO XBOX\)/);
  assert.match(py.content, /Guardar \.json/);
  assert.match(py.content, /Reiniciar memoria IA/);
  assert.match(py.content, /def construir_muestra_deriva\(/);
  assert.match(py.content, /ESTABILIDAD DEL RITMO Y DERIVA EN TIEMPO REAL \(IA\)/);
  assert.match(py.content, /Reiniciar gráfico/);
  assert.match(py.content, /def _elegir_dispositivo_loopback\(/);
  assert.match(py.content, /def activar_audio\(/);
  assert.match(py.content, /WASAPI está activado/);
  assert.match(py.content, /AVISO WASAPI:/);
  assert.match(py.content, /lambda: f\.activar_audio\(var_audio\.get\(\)\)/);
  assert.match(py.content, /def analizar_hud_qol\(/);
  assert.match(py.content, /def activar_detectar_habilidad\(/);
  assert.match(py.content, /Madwig QoL/);

  const instPyw = WINDOWS_BUNDLE_ENTRIES.find(
    (e) => e.name === "Instalador_Patapon.pyw"
  );
  assert.ok(instPyw !== undefined);
  assert.match(instPyw.content, /construir_comando_pyinstaller/);
  assert.match(instPyw.content, /--collect-all/);

  const instIss = WINDOWS_BUNDLE_ENTRIES.find(
    (e) => e.name === "Instalador_Patapon.iss"
  );
  assert.ok(instIss !== undefined);
  assert.match(instIss.content, /Setup_AutoFarm_Patapon3/);
  assert.match(instIss.content, /SetupIconFile=patapon_icon\.ico/);
  assert.match(bat.content, /--icon patapon_icon\.ico/);
  assert.match(instPyw.content, /ICONO_NOMBRE = "patapon_icon\.ico"/);
  assert.match(instPyw.content, /side="bottom"/);
  assert.match(instPyw.content, /Instalar ahora/);
  assert.match(py.content, /def aplicar_icono_ventana\(/);
  assert.match(py.content, /class DetectorHabilidad:/);
  assert.match(py.content, /min_cmds=12/);
  assert.match(py.content, /min_elapsed_s=28\.0/);
  assert.match(py.content, /self\.sonido_fever = False/);
  assert.match(py.content, /self\._chime_streak >= 18/);
  assert.match(py.content, /self\._qol_streak >= 8/);
  assert.match(py.content, /_es_pixel_insignia_qol/);
  assert.match(py.content, /def procesar_subida_habilidad\(/);
  assert.match(py.content, /--accion-habilidad/);
  assert.match(py.content, /def _dibujar_emblema_comando\(/);
  assert.match(py.content, /def toggle_card\(/);
  assert.match(py.content, /def _auto_calibrar_bpm_desde_deriva\(/);
  assert.match(py.content, /abs\(err\) > 0\.120/);
  assert.match(instPyw.content, /def sec_panel\(/);
  assert.match(instPyw.content, /def toggle_opt\(/);
  assert.match(instPyw.content, /def round_rect\(/);
});

test("zipBuilder soporta entradas binarias Uint8Array y windowsBundle incluye patapon_icon.ico", async () => {
  const { PATAPON_ICON_ICO_BYTES } = await import("../src/lib/windowsBundle");
  // Cabecera estándar ICO: 00 00 01 00
  assert.equal(PATAPON_ICON_ICO_BYTES[0], 0);
  assert.equal(PATAPON_ICON_ICO_BYTES[1], 0);
  assert.equal(PATAPON_ICON_ICO_BYTES[2], 1);
  assert.equal(PATAPON_ICON_ICO_BYTES[3], 0);

  const blob = buildZipBlob([{ name: "patapon_icon.ico", content: PATAPON_ICON_ICO_BYTES }]);
  const buf = new Uint8Array(await blob.arrayBuffer());
  assert.equal(buf[0], 0x50);
  assert.equal(buf[1], 0x4b);
});

test("IA visual y de aprendizaje pondera rachas y compensa deriva aprendida", () => {
  const alto = evaluarEstadoFeverVisual(0.18, 0.42, 0.8, 0.16, 0.4);
  const caido = evaluarEstadoFeverVisual(0.02, 0.08, 0.05, 0.16, 0.4);
  assert.ok(alto >= 0.85, `alto=${alto}`);
  assert.ok(caido < 0.25, `caido=${caido}`);

  let p = actualizarPerfilIA(undefined, 120.0, 0, 12, 0.0);
  // Una racha larga con 119.95 BPM y deriva -0.42 ms/s atrae fuertemente al perfil
  p = actualizarPerfilIA(p, 119.95, 4, 80, 0.42);
  assert.ok(p.bpmOptimo < 119.99 && p.bpmOptimo >= 119.95);
  assert.equal(p.mejorRacha, 80);
  assert.equal(p.experiencias, 2);

  // Compensación proactiva se opone a la tendencia aprendida y queda acotada a ±2.5 ms
  const corr = calcularCompensacionDerivaAprendida(p, 4.0);
  assert.ok(corr < 0 && corr >= -2.5, `corr=${corr}`);
});

test("generarMuestraDerivaIA mantiene la deriva dentro del margen Fever cuando la IA está activa", () => {
  const conIa = generarMuestraDerivaIA({
    cmd: 30,
    bpmBase: 120,
    velocidadX: 1,
    iaActiva: true,
    audioActivo: true,
    faseManualMs: 0,
  });
  const sinIa = generarMuestraDerivaIA({
    cmd: 30,
    bpmBase: 120,
    velocidadX: 1,
    iaActiva: false,
    audioActivo: false,
    faseManualMs: 0,
  });
  assert.ok(Math.abs(conIa.derivaMs) <= 2.2, `conIa=${conIa.derivaMs}`);
  assert.ok(conIa.estabilidadPct >= 92, `estabilidad=${conIa.estabilidadPct}`);
  assert.ok(Math.abs(sinIa.derivaMs) > 12.0, `sinIa=${sinIa.derivaMs}`);
});

test("calcularPrecisionIa calcula precisión desde la deriva promedio solo con IA activa", () => {
  const samples = [
    generarMuestraDerivaIA({
      cmd: 0,
      bpmBase: 120,
      velocidadX: 1,
      iaActiva: true,
      audioActivo: true,
      faseManualMs: 0,
    }),
    { cmd: 1, etiqueta: "#1", derivaMs: 2.0, correccionIaMs: -2.0, estabilidadPct: 94 },
    { cmd: 2, etiqueta: "#2", derivaMs: -4.0, correccionIaMs: 4.0, estabilidadPct: 87 },
  ];

  assert.equal(calcularPrecisionIa(samples, false), null);
  const res = calcularPrecisionIa(samples, true);
  assert.ok(res !== null);
  assert.equal(res.derivaPromedioMs, 3.0);
  assert.equal(res.precisionPct, 90);
});

test("calcularReajusteSuaveFase usa la media móvil de las últimas 5 muestras y evita saltos bruscos", () => {
  const pocas = [
    { cmd: 1, etiqueta: "#1", derivaMs: 6.0, correccionIaMs: 0, estabilidadPct: 80 },
    { cmd: 2, etiqueta: "#2", derivaMs: 6.0, correccionIaMs: 0, estabilidadPct: 80 },
  ];
  assert.equal(calcularReajusteSuaveFase(0, pocas, 5).deltaMs, 0);

  const estables = [1, 2, 3, 4, 5].map((cmd) => ({
    cmd,
    etiqueta: `#${cmd}`,
    derivaMs: 0.8,
    correccionIaMs: -0.8,
    estabilidadPct: 97,
  }));
  assert.equal(calcularReajusteSuaveFase(0, estables, 5).deltaMs, 0);

  const conDerivaPositiva = [1, 2, 3, 4, 5].map((cmd) => ({
    cmd,
    etiqueta: `#${cmd}`,
    derivaMs: 6.0,
    correccionIaMs: -2.0,
    estabilidadPct: 81,
  }));
  const r = calcularReajusteSuaveFase(0, conDerivaPositiva, 5);
  assert.equal(r.mediaDerivaMs, 6.0);
  assert.equal(r.deltaMs, -2);
  assert.equal(r.nuevaFaseMs, -2);
});

test("evaluarDeteccionHabilidad fusiona audio+pantalla, rechaza falsos positivos tempranos y exige doble confirmación salvo QoL muy alto", () => {
  const muyProntoPorCmd = evaluarDeteccionHabilidad({
    audioChimeScore: 0.95,
    visualBannerScore: 0.95,
    qolPopupScore: 0.95,
    audioActivo: true,
    visionActiva: true,
    segsDesdeUltima: 35,
    segsDesdeInicio: 35,
    cmdNum: 3,
  });
  assert.equal(muyProntoPorCmd.detectada, false);

  const muyProntoPorTiempo = evaluarDeteccionHabilidad({
    audioChimeScore: 0.95,
    visualBannerScore: 0.95,
    qolPopupScore: 0.95,
    audioActivo: true,
    visionActiva: true,
    segsDesdeUltima: 35,
    segsDesdeInicio: 18,
    cmdNum: 15,
  });
  assert.equal(muyProntoPorTiempo.detectada, false);

  const enCooldown = evaluarDeteccionHabilidad({
    audioChimeScore: 0.95,
    visualBannerScore: 0.95,
    qolPopupScore: 0.95,
    audioActivo: true,
    visionActiva: true,
    segsDesdeUltima: 18,
    segsDesdeInicio: 60,
    cmdNum: 15,
  });
  assert.equal(enCooldown.detectada, false);

  const fusion = evaluarDeteccionHabilidad({
    audioChimeScore: 0.76,
    visualBannerScore: 0.72,
    audioActivo: true,
    visionActiva: true,
    segsDesdeUltima: 30,
    segsDesdeInicio: 40,
    cmdNum: 14,
  });
  assert.equal(fusion.detectada, true);
  assert.equal(fusion.fuente, "audio+pantalla");

  // Con visión activa viendo la pantalla vacía (v=0.1), el ruido de batalla en audio NO debe disparar
  const ruidoBatallaConVisionVacia = evaluarDeteccionHabilidad({
    audioChimeScore: 0.9,
    visualBannerScore: 0.1,
    audioActivo: true,
    visionActiva: true,
    segsDesdeUltima: 30,
    segsDesdeInicio: 40,
    cmdNum: 14,
  });
  assert.equal(ruidoBatallaConVisionVacia.detectada, false);

  // Solo si visión NO está disponible se acepta audio sostenido >= 0.92
  const soloAudioSinVision = evaluarDeteccionHabilidad({
    audioChimeScore: 0.93,
    visualBannerScore: 0.0,
    audioActivo: true,
    visionActiva: false,
    segsDesdeUltima: 30,
    segsDesdeInicio: 40,
    cmdNum: 14,
  });
  assert.equal(soloAudioSinVision.detectada, true);
  assert.equal(soloAudioSinVision.fuente, "audio");

  const soloPantalla = evaluarDeteccionHabilidad({
    audioChimeScore: 0.0,
    visualBannerScore: 0.93,
    audioActivo: false,
    visionActiva: true,
    segsDesdeUltima: 30,
    segsDesdeInicio: 40,
    cmdNum: 14,
  });
  assert.equal(soloPantalla.detectada, true);
  assert.equal(soloPantalla.fuente, "pantalla");

  // Falso positivo visual débil (0.72) con audio WASAPI activo y silencioso NO debe disparar
  const blipVisualSinAudio = evaluarDeteccionHabilidad({
    audioChimeScore: 0.0,
    visualBannerScore: 0.2,
    qolPopupScore: 0.72,
    audioActivo: true,
    visionActiva: true,
    segsDesdeUltima: 30,
    segsDesdeInicio: 40,
    cmdNum: 14,
  });
  assert.equal(blipVisualSinAudio.detectada, false);

  // Toast real Madwig QoL en barra inferior ((!)+2 líneas blancas, qolPopupScore >= 0.86) sí detecta aunque batalla oculte timbre
  const madwigQolBarraInferior = evaluarDeteccionHabilidad({
    audioChimeScore: 0.05,
    visualBannerScore: 0.1,
    qolPopupScore: 0.89,
    audioActivo: true,
    visionActiva: true,
    segsDesdeUltima: 30,
    segsDesdeInicio: 40,
    cmdNum: 14,
  });
  assert.equal(madwigQolBarraInferior.detectada, true);
  assert.equal(madwigQolBarraInferior.fuente, "Madwig QoL");

  const madwigQolDual = evaluarDeteccionHabilidad({
    audioChimeScore: 0.54,
    visualBannerScore: 0.1,
    qolPopupScore: 0.78,
    audioActivo: true,
    visionActiva: true,
    segsDesdeUltima: 30,
    segsDesdeInicio: 40,
    cmdNum: 14,
  });
  assert.equal(madwigQolDual.detectada, true);
  assert.equal(madwigQolDual.fuente, "Madwig QoL + audio");
});

test("avanzarColaHabilidad cambia al siguiente comando y pausa al completar la cola", () => {
  const step1 = avanzarColaHabilidad(["ataque", "defensa", "carga"], 0, "siguiente");
  assert.equal(step1.nextSlotIdx, 1);
  assert.equal(step1.nextState, "continuar");
  assert.equal(step1.comandoPrevio, "ataque");
  assert.equal(step1.comandoNuevo, "defensa");
  assert.equal(step1.colaCompletada, false);

  const final = avanzarColaHabilidad(["ataque", "defensa"], 1, "siguiente");
  assert.equal(final.nextSlotIdx, 1);
  assert.equal(final.nextState, "en pausa");
  assert.equal(final.colaCompletada, true);

  assert.equal(avanzarColaHabilidad(["ataque"], 0, "pausar").nextState, "en pausa");
  assert.equal(avanzarColaHabilidad(["ataque"], 0, "detener").nextState, "parado");
  assert.equal(avanzarColaHabilidad(["ataque"], 0, "avisar").nextState, "continuar");
});

test("IA mantiene el Fever estable pasado el comando 30-240 y autocalibra BPM desde la deriva acumulada", () => {
  for (const cmd of [30, 60, 120, 240]) {
    const sinAudio = generarMuestraDerivaIA({
      cmd,
      bpmBase: 120,
      velocidadX: 1,
      iaActiva: true,
      audioActivo: false,
      faseManualMs: 0,
    });
    const conAudio = generarMuestraDerivaIA({
      cmd,
      bpmBase: 120,
      velocidadX: 2,
      iaActiva: true,
      audioActivo: true,
      faseManualMs: 0,
    });
    assert.ok(Math.abs(sinAudio.derivaMs) <= 2.2, `cmd=${cmd} sinAudio=${sinAudio.derivaMs}`);
    assert.ok(Math.abs(conAudio.derivaMs) <= 1.8, `cmd=${cmd} conAudio=${conAudio.derivaMs}`);
    assert.ok(sinAudio.estabilidadPct >= 92, `cmd=${cmd} estab=${sinAudio.estabilidadPct}`);
  }

  const samples = Array.from({ length: 12 }, (_, idx) => ({
    cmd: idx + 1,
    etiqueta: `#${idx + 1}`,
    derivaMs: 4.5,
    correccionIaMs: -2.0,
    estabilidadPct: 86,
  }));
  const cal = calcularAutoCalibracionIa({
    faseActualMs: 0,
    bpmActual: 120.0,
    bpmBaseInicial: 120.0,
    samples,
    autoBpm: true,
    faseAcumMs: 6.0,
    periodoCmdS: 4.0,
  });
  assert.equal(cal.deltaFaseMs, -2);
  assert.equal(cal.calibrado, true);
  assert.ok(cal.deltaBpm < 0 && cal.nuevoBpm < 120.0, `nuevoBpm=${cal.nuevoBpm}`);
});

test("detectarEsWindows detecta ?platform=windows|web y plataformas de navegador", async () => {
  const { detectarEsWindows } = await import("../src/lib/rhythmMath");
  assert.equal(detectarEsWindows({ search: "?platform=windows", platform: "Linux x86_64" }), true);
  assert.equal(detectarEsWindows({ search: "?platform=web", platform: "Win32", userAgent: "Windows NT 10.0" }), false);
  assert.equal(detectarEsWindows({ search: "", platform: "Win32" }), true);
  assert.equal(detectarEsWindows({ search: "", userAgentPlatform: "Windows" }), true);
  assert.equal(detectarEsWindows({ search: "", platform: "Linux x86_64", userAgent: "Windows NT 10.0" }), true);
  assert.equal(detectarEsWindows({ search: "", platform: "MacIntel", userAgent: "Macintosh" }), false);
});

test("App.tsx, index.css y autofarm_patapon.py mantienen estilos, barras de desplazamiento y cronómetro Windows", async () => {
  const fs = await import("node:fs");
  const css = fs.readFileSync(new URL("../index.css", import.meta.url), "utf8");
  const app = fs.readFileSync(new URL("../App.tsx", import.meta.url), "utf8");
  const farmPanel = fs.readFileSync(new URL("../components/FarmControlPanel.tsx", import.meta.url), "utf8");
  const logPanel = fs.readFileSync(new URL("../components/PataponLogPanel.tsx", import.meta.url), "utf8");
  const { WINDOWS_BUNDLE_ENTRIES } = await import("../src/lib/windowsBundle");
  const py = WINDOWS_BUNDLE_ENTRIES.find((e) => e.name === "autofarm_patapon.py");

  assert.match(css, /\.platform-windows\s+\.patapon-panel/);
  assert.match(css, /\.platform-windows\s+\.patapon-input/);
  assert.match(css, /\.platform-windows\s+\.patapon-control-btn/);
  assert.match(css, /\.patapon-workspace-scroll/);
  assert.match(css, /scrollbar-gutter:\s*stable/);
  assert.match(app, /detectarEsWindows/);
  assert.match(app, /platform-windows/);
  assert.match(app, /patapon-workspace-scroll/);
  assert.match(app, /validarCambioEstadoHabilidad/);
  assert.match(app, /formatearCronometro/);
  assert.match(app, /setSkillEvents/);
  assert.match(farmPanel, /session-stopwatch/);
  assert.match(farmPanel, /Cronómetro de sesión/);
  assert.match(logPanel, /Eventos de Habilidad/);
  assert.match(logPanel, /skill-events-audit/);
  assert.match(logPanel, /skill-progress-chart/);
  assert.match(logPanel, /Progreso vs Tiempo/);
  assert.match(logPanel, /from "recharts"/);
  assert.match(logPanel, /Confianza:/);
  assert.match(logPanel, /Δ Progreso:/);
  assert.ok(py !== undefined);
  assert.match(py.content, /def _vincular_feedback_entrada\(/);
  assert.match(py.content, /def _hover_hab\(/);
  assert.match(py.content, /estilo\.map\("Patapon\.TCombobox"/);
  assert.match(py.content, /umbral_confianza=0\.78/);
  assert.match(py.content, /ultimo_evento_cmd/);
  assert.match(py.content, /def registrar_evento_habilidad\(/);
  assert.match(py.content, /EVENTOS DE HABILIDAD/);
  assert.match(py.content, /PROGRESO VS TIEMPO \(CRONÓMETRO\)/);
  assert.match(py.content, /def registrar_muestra_progreso\(/);
  assert.match(py.content, /Patapon\.Horizontal\.TScrollbar/);
  assert.match(py.content, /def formatear_cronometro\(/);
  assert.match(py.content, /def obtener_tiempo_sesion_s\(/);
  assert.match(py.content, /CRONÓMETRO DE SESIÓN/);
  assert.match(py.content, /abs\(delta_bpm\) < 0\.002/);
});

test("validarCambioEstadoHabilidad exige misión activa, ventana mínima de comandos, progreso real y confianza >= 0.78", () => {
  const baseParams = {
    farmState: "farmeando" as const,
    habilidadDetect: true,
    cmdsDone: 14,
    ultimoEventoCmd: 0,
    segsDesdeInicio: 34,
    segsDesdeUltima: 34,
    velocidadX: 1,
    progresoActualPct: 33.6,
    progresoEnUltimoEventoPct: 0,
    audioChimeScore: 0.56,
    visualBannerScore: 0.12,
    qolPopupScore: 0.88,
    audioActivo: true,
    visionActiva: true,
  };

  assert.equal(SKILL_CONFIDENCE_THRESHOLD, 0.78);
  assert.equal(SKILL_MIN_CMD_WINDOW, 12);

  // 1. Misión inactiva -> rechazado aunque la confianza sea alta
  const inactiva = validarCambioEstadoHabilidad({
    ...baseParams,
    farmState: "parado",
  });
  assert.equal(inactiva.permitido, false);
  assert.equal(inactiva.motivo, "mision_inactiva");

  // 2. Ventana mínima de comandos no alcanzada (cmd 3 < 12) -> evita falso positivo temprano
  const ventanaInicial = validarCambioEstadoHabilidad({
    ...baseParams,
    cmdsDone: 3,
    segsDesdeInicio: 40,
    segsDesdeUltima: 40,
  });
  assert.equal(ventanaInicial.permitido, false);
  assert.equal(ventanaInicial.motivo, "ventana_comandos");

  // 3. Ventana entre dos eventos consecutivos (< 12 cmd desde el último) -> bloqueado
  const ventanaEntreEventos = validarCambioEstadoHabilidad({
    ...baseParams,
    cmdsDone: 20,
    ultimoEventoCmd: 12,
    progresoEnUltimoEventoPct: 20,
  });
  assert.equal(ventanaEntreEventos.permitido, false);
  assert.equal(ventanaEntreEventos.motivo, "ventana_comandos");
  assert.equal(ventanaEntreEventos.cmdsEnVentana, 8);

  // 4. Sin progreso real de la habilidad (ej. 83% -> 83%) -> bloqueado
  const sinProgreso = validarCambioEstadoHabilidad({
    ...baseParams,
    progresoActualPct: 83.0,
    progresoEnUltimoEventoPct: 83.0,
  });
  assert.equal(sinProgreso.permitido, false);
  assert.equal(sinProgreso.motivo, "sin_progreso_real");

  // 5. Confianza por debajo del umbral (< 0.78) -> descartado
  const bajaConfianza = validarCambioEstadoHabilidad({
    ...baseParams,
    audioChimeScore: 0.25,
    visualBannerScore: 0.2,
    qolPopupScore: 0.74,
  });
  assert.equal(bajaConfianza.permitido, false);
  assert.equal(bajaConfianza.motivo, "baja_confianza");
  assert.ok(bajaConfianza.confianza < SKILL_CONFIDENCE_THRESHOLD);

  // 6. Válido con misión activa, >= 12 comandos, progreso real y confianza >= 0.78 (incluyendo turbo 4x)
  const valido = validarCambioEstadoHabilidad({
    ...baseParams,
    velocidadX: 4,
    segsDesdeInicio: 12,
    segsDesdeUltima: 12,
  });
  assert.equal(valido.permitido, true);
  assert.equal(valido.motivo, "ok");
  assert.ok(valido.confianza >= SKILL_CONFIDENCE_THRESHOLD);
  assert.equal(valido.cmdsEnVentana, 14);
});

test("formatearCronometro formatea duraciones HH:MM:SS y protege valores inválidos", () => {
  assert.equal(formatearCronometro(0), "00:00:00");
  assert.equal(formatearCronometro(-500), "00:00:00");
  assert.equal(formatearCronometro(Number.NaN), "00:00:00");
  assert.equal(formatearCronometro(950), "00:00:00");
  assert.equal(formatearCronometro(59_000), "00:00:59");
  assert.equal(formatearCronometro(61_250), "00:01:01");
  assert.equal(formatearCronometro(3_725_000), "01:02:05");
  assert.equal(formatearTiempoCorto(65), "01:05");
  assert.equal(formatearTiempoCorto(3665), "1:01:05");
});

test("construirMuestraProgresoHabilidad y evaluarTendenciaProgresoHabilidad detectan ritmo lineal vs estancamientos", () => {
  let hist = construirMuestraProgresoHabilidad({ hist: [], tiempoS: 0, progresoPct: 0, cmd: 0 });
  assert.equal(evaluarTendenciaProgresoHabilidad(hist, "parado").estadoTendencia, "inicial");

  hist = construirMuestraProgresoHabilidad({ hist, tiempoS: 4, progresoPct: 2.4, cmd: 1 });
  hist = construirMuestraProgresoHabilidad({ hist, tiempoS: 8, progresoPct: 4.8, cmd: 2 });
  hist = construirMuestraProgresoHabilidad({ hist, tiempoS: 12, progresoPct: 7.2, cmd: 3 });

  const lineal = evaluarTendenciaProgresoHabilidad(hist, "farmeando");
  assert.equal(lineal.estadoTendencia, "lineal");
  assert.equal(lineal.estancamientos, 0);
  assert.equal(lineal.ritmoMedioPctMin, 36);
  assert.equal(hist[1].referenciaLinealPct, 2.4);

  // Cuando pasa el tiempo/comandos sin avance de habilidad se detecta estancamiento
  hist = construirMuestraProgresoHabilidad({ hist, tiempoS: 16, progresoPct: 7.2, cmd: 4 });
  hist = construirMuestraProgresoHabilidad({ hist, tiempoS: 20, progresoPct: 7.2, cmd: 5 });

  const estancado = evaluarTendenciaProgresoHabilidad(hist, "farmeando");
  assert.equal(estancado.estadoTendencia, "estancado");
  assert.equal(estancado.estancamientos, 2);
  assert.equal(hist[hist.length - 1].estancado, true);

  // Al pausar la sesión refleja el estado congelado
  const pausado = evaluarTendenciaProgresoHabilidad(hist, "en pausa");
  assert.equal(pausado.estadoTendencia, "pausado");
});

