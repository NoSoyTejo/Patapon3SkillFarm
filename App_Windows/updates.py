# -*- coding: utf-8 -*-
"""
Auto-actualización desde GitHub Releases.
Extraído de autofarm_patapon.py para aislar la lógica de actualización.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile

try:
    from .constants import VERSION, GITHUB_REPO_DEFAULT
    from .windows_api import base_dir, WIN
except ImportError:
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    from constants import VERSION, GITHUB_REPO_DEFAULT
    from windows_api import base_dir, WIN

_RE_VERSION = re.compile(r"^\s*v?(\d+(?:\.\d+)*)(.*)$", re.IGNORECASE)
_RE_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_RE_GIT_REMOTE = re.compile(
    r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?\s*$"
)


from typing import Any, Dict, List, Optional, Tuple


def parsear_version(texto: str) -> Optional[Tuple[Tuple[int, ...], bool]]:
    """Convierte una etiqueta de versión (ej. 'v5.4.0') en ((5, 4), es_final) o None."""
    if not isinstance(texto, str):
        return None
    m = _RE_VERSION.match(texto)
    if not m:
        return None
    nums = [int(p) for p in m.group(1).split(".")]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    sufijo = m.group(2).strip()
    es_final = (sufijo == "" or sufijo.startswith("+"))
    return (tuple(nums), es_final)


def es_version_mas_nueva(actual: str, remota: str) -> bool:
    """Devuelve True si la versión remota es estrictamente superior a la actual."""
    p_act = parsear_version(actual)
    p_rem = parsear_version(remota)
    if p_act is None or p_rem is None:
        return False
    n_act, f_act = p_act
    n_rem, f_rem = p_rem
    if n_rem != n_act:
        return n_rem > n_act
    return (not f_act) and f_rem


def _repo_github_valido(texto: str) -> Optional[str]:
    if not isinstance(texto, str):
        return None
    limpio = texto.strip().strip("/")
    if _RE_REPO.match(limpio):
        return limpio
    return None


def extraer_repo_git_local(inicio_dir: Optional[str] = None) -> Optional[str]:
    """Intenta leer el slug owner/repo de GitHub desde .git/config si existe localmente."""
    raices = []
    for base in (inicio_dir or base_dir(), os.getcwd()):
        if not base:
            continue
        cur = os.path.abspath(base)
        for _ in range(6):
            if cur not in raices:
                raices.append(cur)
            padre = os.path.dirname(cur)
            if padre == cur:
                break
            cur = padre

    for raiz in raices:
        git_cfg = os.path.join(raiz, ".git", "config")
        if not os.path.isfile(git_cfg):
            continue
        try:
            with open(git_cfg, encoding="utf-8", errors="ignore") as fh:
                lineas = fh.readlines()
        except OSError:
            continue
        en_origin = False
        candidato_fallback = None
        for linea in lineas:
            s = linea.strip()
            if s.startswith("["):
                en_origin = (s.lower() == '[remote "origin"]')
                continue
            if "=" not in s:
                continue
            k, v = s.split("=", 1)
            if k.strip().lower() != "url":
                continue
            m = _RE_GIT_REMOTE.search(v.strip())
            if not m:
                continue
            slug = _repo_github_valido(m.group(1))
            if not slug:
                continue
            if en_origin:
                return slug
            if candidato_fallback is None:
                candidato_fallback = slug
        if candidato_fallback:
            return candidato_fallback
    return None


def resolver_repo_github(repo_cfg: Optional[str] = None, inicio_dir: Optional[str] = None) -> str:
    """Resuelve 'owner/repo' usando env, config, .git local o valor por defecto."""
    env_repo = _repo_github_valido(os.environ.get("AUTOFARM_GITHUB_REPO", ""))
    if env_repo:
        return env_repo
    cfg_repo = _repo_github_valido(repo_cfg)
    if cfg_repo:
        return cfg_repo
    local_repo = extraer_repo_git_local(inicio_dir=inicio_dir)
    if local_repo:
        return local_repo
    return GITHUB_REPO_DEFAULT


_HOSTS_ACTUALIZACION_PERMITIDOS = (
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "github-releases.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "codeload.github.com",
)


def _url_actualizacion_segura(url: str) -> bool:
    """Valida que la URL sea HTTPS y pertenezca a dominios oficiales de GitHub."""
    u = str(url or "").strip()
    if not u:
        return False
    try:
        parsed = urllib.parse.urlparse(u)
    except Exception:
        return False
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    return any(host == h or host.endswith("." + h) for h in _HOSTS_ACTUALIZACION_PERMITIDOS)


def seleccionar_assets_release(data: Dict[str, Any], repo_res: str = "") -> Dict[str, Any]:
    """Extrae URLs seguras de instalador Setup, ejecutable portable y ZIP de la Release."""
    setup_url = ""
    setup_nombre = ""
    setup_size = 0
    exe_url = ""
    exe_nombre = ""
    exe_size = 0
    zip_url = ""

    assets = data.get("assets") if isinstance(data, dict) else None
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            nombre = os.path.basename(str(asset.get("name") or "").strip())
            url_d = str(asset.get("browser_download_url") or "").strip()
            try:
                tam = max(0, int(asset.get("size") or 0))
            except (TypeError, ValueError):
                tam = 0
            if not nombre or not _url_actualizacion_segura(url_d):
                continue
            low = nombre.lower()
            if low.endswith(".exe"):
                if "setup" in low or "instalador" in low or "installer" in low:
                    if not setup_url:
                        setup_url, setup_nombre, setup_size = url_d, nombre, tam
                elif not exe_url:
                    exe_url, exe_nombre, exe_size = url_d, nombre, tam
            elif low.endswith(".zip") and not zip_url:
                zip_url = url_d

    zipball = str((data or {}).get("zipball_url") or "").strip()
    if not zip_url and _url_actualizacion_segura(zipball):
        zip_url = zipball
    tag_s = str((data or {}).get("tag_name") or "").strip()
    if not zip_url and repo_res and tag_s:
        cand_zip = f"https://github.com/{repo_res}/archive/refs/tags/{tag_s}.zip"
        if _url_actualizacion_segura(cand_zip):
            zip_url = cand_zip

    return {
        "setup_url": setup_url,
        "setup_nombre": setup_nombre,
        "setup_size": setup_size,
        "exe_url": exe_url,
        "exe_nombre": exe_nombre,
        "exe_size": exe_size,
        "zip_url": zip_url,
    }


def buscar_actualizacion_github(version_actual: str = VERSION, repo: Optional[str] = None, timeout: float = 4.0, opener: Any = None) -> Optional[Dict[str, Any]]:
    """Consulta GitHub Releases (/releases/latest) y devuelve info si hay nueva versión."""
    repo_res = resolver_repo_github(repo)
    api_url = f"https://api.github.com/repos/{repo_res}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"AutoFarm-Patapon3/{version_actual}",
        },
    )
    abrir = opener or urllib.request.urlopen
    try:
        with abrir(req, timeout=timeout) as resp:
            raw = resp.read()
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = str(data.get("tag_name") or "").strip()
    if not tag or not es_version_mas_nueva(version_actual, tag):
        return None
    ver_remota = tag[1:] if tag[:1].lower() == "v" else tag
    url_fallback = f"https://github.com/{repo_res}/releases/latest"
    html_url = str(data.get("html_url") or url_fallback).strip()
    if not _url_actualizacion_segura(html_url):
        html_url = url_fallback
    nombre = str(data.get("name") or tag).strip()
    notas = str(data.get("body") or "").strip()
    assets_info = seleccionar_assets_release(data, repo_res=repo_res)
    res = {
        "hay_nueva": True,
        "version": ver_remota,
        "tag": tag,
        "actual": str(version_actual),
        "url": html_url,
        "nombre": nombre,
        "repo": repo_res,
        "notas": notas,
    }
    res.update(assets_info)
    return res


def _detectar_raiz_git_actual(inicio_dir=None):
    """Devuelve la raíz del repositorio Git si la app corre desde código clonado con .git."""
    cur = os.path.abspath(inicio_dir or base_dir())
    for _ in range(4):
        if os.path.isdir(os.path.join(cur, ".git")):
            return cur
        padre = os.path.dirname(cur)
        if padre == cur:
            break
        cur = padre
    return None


def planificar_estrategia_actualizacion(
    info: Dict[str, Any],
    frozen: Optional[bool] = None,
    tiene_unins: Optional[bool] = None,
    tiene_git: Optional[bool] = None,
) -> Tuple[str, str, str]:
    """Determina la estrategia óptima de auto-instalación según cómo se ejecuta la aplicación."""
    if not isinstance(info, dict):
        return "manual", "", ""
    es_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else bool(frozen)
    dir_app = base_dir()
    if tiene_unins is None:
        tiene_unins = any(
            os.path.isfile(os.path.join(dir_app, fn))
            for fn in ("unins000.exe", "unins001.exe")
        )
    if tiene_git is None:
        tiene_git = bool(_detectar_raiz_git_actual(dir_app))

    setup_url = info.get("setup_url") or ""
    setup_nom = info.get("setup_nombre") or f"Setup_AutoFarm_Patapon3_v{info.get('version', 'latest')}.exe"
    exe_url = info.get("exe_url") or ""
    exe_nom = info.get("exe_nombre") or "AutoFarm_Patapon.exe"
    zip_url = info.get("zip_url") or ""

    if es_frozen:
        if tiene_unins and _url_actualizacion_segura(setup_url):
            return "setup", setup_url, setup_nom
        if _url_actualizacion_segura(exe_url):
            return "exe_portable", exe_url, exe_nom
        if _url_actualizacion_segura(setup_url):
            return "setup", setup_url, setup_nom
    else:
        if tiene_git:
            return "git_pull", info.get("repo") or "", ""
        if _url_actualizacion_segura(zip_url):
            return "source_zip", zip_url, f"AutoFarm_Patapon3_{info.get('tag', 'latest')}.zip"
        if WIN and _url_actualizacion_segura(setup_url):
            return "setup", setup_url, setup_nom

    return "manual", str(info.get("url") or ""), ""


def descargar_archivo_actualizacion(
    url: str,
    destino: str,
    timeout: float = 45.0,
    opener: Any = None,
    progreso_fn: Any = None,
) -> int:
    """Descarga un archivo de Release validando HTTPS y reportando progreso en bytes."""
    if not _url_actualizacion_segura(url):
        raise ValueError("URL de actualización no permitida (solo enlaces HTTPS oficiales de GitHub).")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": f"AutoFarm-Patapon3/{VERSION}"},
    )
    abrir = opener or urllib.request.urlopen
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    descargado = 0
    with abrir(req, timeout=timeout) as resp:
        try:
            total = int(resp.headers.get("Content-Length") or 0)
        except Exception:
            total = 0
        with open(destino, "wb") as out:
            while True:
                bloque = resp.read(65536)
                if not bloque:
                    break
                out.write(bloque)
                descargado += len(bloque)
                if callable(progreso_fn):
                    try:
                        progreso_fn(descargado, total)
                    except Exception:
                        pass
    return descargado


def _validar_cabecera_pe_exe(ruta_exe, min_bytes=65536):
    try:
        if not os.path.isfile(ruta_exe) or os.path.getsize(ruta_exe) < int(min_bytes):
            return False
        with open(ruta_exe, "rb") as fh:
            return fh.read(2) == b"MZ"
    except OSError:
        return False


def _ps_quote(texto):
    return "'" + str(texto or "").replace("'", "''") + "'"


def _lanzar_script_reemplazo_windows(script_ps, work_dir=None):
    """Ejecuta un script PowerShell independiente sin ventana para aplicar la actualización tras cerrar."""
    flags = 0x08000000 | 0x00000008  # CREATE_NO_WINDOW | DETACHED_PROCESS
    fd, ruta_ps1 = tempfile.mkstemp(prefix="autofarm_upd_", suffix=".ps1")
    with os.fdopen(fd, "w", encoding="utf-8-sig") as fh:
        fh.write(script_ps)
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ruta_ps1],
        cwd=work_dir or tempfile.gettempdir(),
        creationflags=flags,
        close_fds=True,
    )
    return ruta_ps1


def _extraer_zip_actualizacion(ruta_zip, destino_app_dir):
    """Extrae App_Windows (o raíz equivalente) de un ZIP de GitHub preservando JSON de usuario."""
    preservar = {"autofarm_config.json", "autofarm_ia_memoria.json", "registro_autofarm.csv", "golpes_autofarm.csv"}
    conservar = {}
    for fn in preservar:
        p = os.path.join(destino_app_dir, fn)
        if os.path.isfile(p):
            try:
                with open(p, "rb") as fh:
                    conservar[fn] = fh.read()
            except OSError:
                pass

    os.makedirs(destino_app_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="autofarm_zip_") as tmp_ext:
        tmp_abs = os.path.abspath(tmp_ext)
        with zipfile.ZipFile(ruta_zip, "r") as zf:
            for miembro in zf.infolist():
                if miembro.is_dir():
                    continue
                rel = os.path.normpath(miembro.filename).lstrip("\\/")
                if not rel or rel.startswith("..") or os.path.isabs(rel):
                    continue
                dest_m = os.path.abspath(os.path.join(tmp_abs, rel))
                if not dest_m.startswith(tmp_abs + os.sep) and dest_m != tmp_abs:
                    continue
                os.makedirs(os.path.dirname(dest_m), exist_ok=True)
                with zf.open(miembro, "r") as src_f, open(dest_m, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f)

        origen_app = None
        for root_d, dirs, files in os.walk(tmp_abs):
            if "autofarm_patapon.py" in files:
                origen_app = root_d
                break
        if not origen_app:
            raise RuntimeError("El paquete descargado no contiene los archivos esperados.")

        actualizados = 0
        for item in os.listdir(origen_app):
            src_i = os.path.join(origen_app, item)
            if not os.path.isfile(src_i):
                continue
            if item.lower() in preservar:
                continue
            shutil.copy2(src_i, os.path.join(destino_app_dir, item))
            actualizados += 1

    for fn, contenido in conservar.items():
        try:
            with open(os.path.join(destino_app_dir, fn), "wb") as fh:
                fh.write(contenido)
        except OSError:
            pass
    return actualizados


def ejecutar_auto_actualizacion(
    info: Dict[str, Any],
    log_fn: Any = None,
    progreso_fn: Any = None,
    opener: Any = None,
    base_dir_fn: Any = base_dir,
) -> Dict[str, Any]:
    """Descarga e instala automáticamente la nueva versión según el entorno y prepara el reinicio."""
    modo, url_obj, nombre_obj = planificar_estrategia_actualizacion(info)
    if modo == "manual" or not url_obj:
        return {"ok": False, "modo": "manual", "error": "No se encontró instalador ni paquete compatible para auto-instalar."}

    dir_app = os.path.abspath(base_dir_fn())
    ver = str(info.get("version") or "nueva").strip()

    if modo == "setup":
        if not WIN:
            return {"ok": False, "modo": modo, "error": "El instalador automático (.exe) solo se ejecuta en Windows."}
        tmp_dir = tempfile.mkdtemp(prefix=f"autofarm_setup_{ver}_")
        ruta_setup = os.path.join(tmp_dir, nombre_obj or f"Setup_AutoFarm_Patapon3_v{ver}.exe")
        if callable(log_fn):
            log_fn(f">>> Descargando instalador v{ver} ({os.path.basename(ruta_setup)})...")
        descargar_archivo_actualizacion(url_obj, ruta_setup, opener=opener, progreso_fn=progreso_fn)
        if not _validar_cabecera_pe_exe(ruta_setup):
            raise RuntimeError("El instalador descargado no es un ejecutable válido de Windows.")
        exe_relaunch = sys.executable if getattr(sys, "frozen", False) else os.path.join(dir_app, "AutoFarm_Patapon.exe")
        script_ps = "\n".join([
            f"$pidApp = {os.getpid()}",
            "try { Wait-Process -Id $pidApp -Timeout 20 -ErrorAction SilentlyContinue } catch {}",
            "Start-Sleep -Milliseconds 350",
            f"$setup = {_ps_quote(ruta_setup)}",
            f"$dirInst = {_ps_quote(dir_app)}",
            "$args = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', ('/DIR=\"' + $dirInst + '\"'))",
            "Start-Process -FilePath $setup -ArgumentList $args -Wait",
            "Start-Sleep -Milliseconds 300",
            f"$appExe = {_ps_quote(exe_relaunch)}",
            "if (Test-Path $appExe) { Start-Process -FilePath $appExe -WorkingDirectory $dirInst }",
            f"try {{ Remove-Item -LiteralPath {_ps_quote(tmp_dir)} -Recurse -Force -ErrorAction SilentlyContinue }} catch {{}}",
            "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue",
        ])
        _lanzar_script_reemplazo_windows(script_ps)
        return {"ok": True, "reiniciar": True, "modo": "setup", "archivo": ruta_setup}

    if modo == "exe_portable":
        if not WIN:
            return {"ok": False, "modo": modo, "error": "La auto-actualización de .exe solo funciona en Windows."}
        tmp_dir = tempfile.mkdtemp(prefix=f"autofarm_exe_{ver}_")
        ruta_nueva = os.path.join(tmp_dir, nombre_obj or "AutoFarm_Patapon.exe")
        if callable(log_fn):
            log_fn(f">>> Descargando actualización portable v{ver}...")
        descargar_archivo_actualizacion(url_obj, ruta_nueva, opener=opener, progreso_fn=progreso_fn)
        if not _validar_cabecera_pe_exe(ruta_nueva):
            raise RuntimeError("El ejecutable descargado está incompleto o dañado.")
        exe_actual = os.path.abspath(sys.executable)
        script_ps = "\n".join([
            f"$pidApp = {os.getpid()}",
            "try { Wait-Process -Id $pidApp -Timeout 20 -ErrorAction SilentlyContinue } catch {}",
            f"$src = {_ps_quote(ruta_nueva)}",
            f"$dst = {_ps_quote(exe_actual)}",
            "$ok = $false",
            "for ($i = 0; $i -lt 20; $i++) {",
            "  try { Move-Item -LiteralPath $src -Destination $dst -Force; $ok = $true; break } catch { Start-Sleep -Milliseconds 350 }",
            "}",
            f"if ($ok) {{ Start-Process -FilePath $dst -WorkingDirectory {_ps_quote(os.path.dirname(exe_actual))} }}",
            f"try {{ Remove-Item -LiteralPath {_ps_quote(tmp_dir)} -Recurse -Force -ErrorAction SilentlyContinue }} catch {{}}",
            "Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue",
        ])
        _lanzar_script_reemplazo_windows(script_ps)
        return {"ok": True, "reiniciar": True, "modo": "exe_portable", "archivo": ruta_nueva}

    if modo == "git_pull":
        raiz_git = _detectar_raiz_git_actual(dir_app)
        if not raiz_git:
            raise RuntimeError("No se encontró el directorio .git local.")
        if callable(log_fn):
            log_fn(f">>> Descargando actualización v{ver} desde Git...")
        nw = 0x08000000 if WIN else 0
        r = subprocess.run(
            ["git", "pull", "--ff-only"],
            cwd=raiz_git,
            capture_output=True,
            text=True,
            timeout=35,
            creationflags=nw,
        )
        if r.returncode != 0:
            err_g = (r.stderr or r.stdout or "git pull falló").strip()
            raise RuntimeError(f"No se pudo actualizar vía git: {err_g[:140]}")
        req_txt = os.path.join(dir_app, "requirements.txt")
        if os.path.isfile(req_txt):
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "-r", req_txt],
                cwd=dir_app,
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=nw,
            )
        script_pyw = os.path.join(dir_app, "AutoFarm_Patapon.pyw")
        objetivo_py = script_pyw if os.path.isfile(script_pyw) else os.path.join(dir_app, "autofarm_patapon.py")
        subprocess.Popen([sys.executable, objetivo_py], cwd=dir_app, creationflags=nw, close_fds=True)
        return {"ok": True, "reiniciar": True, "modo": "git_pull"}

    if modo == "source_zip":
        with tempfile.TemporaryDirectory(prefix=f"autofarm_src_{ver}_") as tmp_z:
            ruta_zip = os.path.join(tmp_z, nombre_obj or f"autofarm_{ver}.zip")
            if callable(log_fn):
                log_fn(f">>> Descargando paquete v{ver} desde GitHub...")
            descargar_archivo_actualizacion(url_obj, ruta_zip, opener=opener, progreso_fn=progreso_fn)
            n_arch = _extraer_zip_actualizacion(ruta_zip, dir_app)
            if n_arch <= 0:
                raise RuntimeError("No se actualizó ningún archivo del paquete.")
        nw = 0x08000000 if WIN else 0
        req_txt = os.path.join(dir_app, "requirements.txt")
        if os.path.isfile(req_txt):
            try:
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--quiet", "--upgrade", "-r", req_txt],
                    cwd=dir_app,
                    capture_output=True,
                    text=True,
                    timeout=90,
                    creationflags=nw,
                )
            except Exception:
                pass
        script_pyw = os.path.join(dir_app, "AutoFarm_Patapon.pyw")
        objetivo_py = script_pyw if os.path.isfile(script_pyw) else os.path.join(dir_app, "autofarm_patapon.py")
        subprocess.Popen([sys.executable, objetivo_py], cwd=dir_app, creationflags=nw, close_fds=True)
        return {"ok": True, "reiniciar": True, "modo": "source_zip"}

    return {"ok": False, "modo": "manual", "error": "Modo de actualización no compatible."}


def iniciar_comprobacion_actualizaciones(
    al_encontrar: Any,
    version_actual: str = VERSION,
    repo: Optional[str] = None,
    timeout: float = 4.0,
    opener: Any = None,
) -> threading.Thread:
    """Lanza la comprobación de GitHub Releases en segundo plano sin bloquear el arranque."""
    def _tarea():
        try:
            info = buscar_actualizacion_github(
                version_actual=version_actual,
                repo=repo,
                timeout=timeout,
                opener=opener,
            )
            if info and info.get("hay_nueva") and callable(al_encontrar):
                al_encontrar(info)
        except Exception:
            pass

    hilo = threading.Thread(target=_tarea, name="github-update-check", daemon=True)
    hilo.start()
    return hilo
