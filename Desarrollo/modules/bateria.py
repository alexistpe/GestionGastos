"""Control de carga de batería mediante una toma inteligente.

Lee el porcentaje con Termux:API (``termux-battery-status``) y enciende o apaga
una toma con API HTTP local (Shelly, Tasmota, etc.) para mantener la batería
entre dos umbrales. No requiere root.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

BASE_DIR = Path(__file__).resolve().parents[1]
CONFIG_DEFAULT = Path.home() / ".config" / "bateria.env"
ESTADO_DEFAULT = BASE_DIR / "data" / "bateria_estado.json"


def _log(mensaje: str) -> None:
    print(
        f"{datetime.now().isoformat(timespec='seconds')} {mensaje}",
        flush=True,
    )


def leer_bateria() -> dict[str, Any]:
    comando = os.getenv("TERMUX_BATTERY_CMD") or (
        shutil.which("termux-battery-status")
        or "/data/data/com.termux/files/usr/bin/termux-battery-status"
    )
    try:
        resultado = subprocess.run(
            [comando],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        datos = json.loads(resultado.stdout)
        temperatura = datos.get("temperature")
        return {
            "porcentaje": int(datos["percentage"]),
            "temperatura": (
                float(temperatura) if temperatura is not None else None
            ),
            "estado": datos.get("status"),
        }
    except (
        FileNotFoundError,
        subprocess.SubprocessError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        try:
            porcentaje = int(
                Path("/sys/class/power_supply/battery/capacity")
                .read_text()
                .strip()
            )
            return {
                "porcentaje": porcentaje,
                "temperatura": None,
                "estado": None,
            }
        except Exception:
            raise RuntimeError(
                "No se pudo leer la batería. "
                "Instalá Termux:API y termux-api, o pasá --porcentaje."
            ) from exc


def decidir_accion(
    porcentaje: int,
    minimo: int,
    maximo: int,
    temperatura: float | None = None,
    temp_max: float | None = None,
) -> str:
    if temp_max is not None and temperatura is not None and temperatura >= temp_max:
        return "off"
    if porcentaje >= maximo:
        return "off"
    if porcentaje <= minimo:
        return "on"
    return "none"


def cargar_config(ruta: Path) -> dict[str, str]:
    datos: dict[str, str] = {}
    if not ruta.exists():
        return datos
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        datos[clave.strip()] = valor.strip().strip('"').strip("'")
    return datos


def _valor(
    clave: str,
    config: dict[str, str],
    defecto: str | None = None,
) -> str | None:
    if clave in os.environ:
        return os.environ[clave]
    return config.get(clave, defecto)


def activar_enchufe(
    url: str, metodo: str = "GET", timeout: float = 5.0
) -> None:
    metodo = metodo.upper()
    datos = b"" if metodo == "POST" else None
    solicitud = urllib.request.Request(url, data=datos, method=metodo)
    with urllib.request.urlopen(solicitud, timeout=timeout) as respuesta:
        respuesta.read()


def cargar_estado(ruta: Path | None) -> dict[str, Any]:
    if ruta is None or not ruta.exists():
        return {}
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def guardar_estado(
    ruta: Path | None, accion: str, porcentaje: int
) -> None:
    if ruta is None:
        return
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(
            json.dumps(
                {
                    "accion": accion,
                    "porcentaje": porcentaje,
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    except OSError as exc:
        _log(f"No se pudo guardar el estado: {exc}")


def controlar_bateria(
    porcentaje: int,
    minimo: int,
    maximo: int,
    on_url: str | None,
    off_url: str | None,
    *,
    temperatura: float | None = None,
    temp_max: float | None = None,
    estado_path: Path | None = None,
    dry_run: bool = False,
    force: bool = False,
    on_method: str = "GET",
    off_method: str = "GET",
    timeout: float = 5.0,
    activar: Callable[[str, str, float], None] = activar_enchufe,
) -> str:
    accion = decidir_accion(
        porcentaje, minimo, maximo, temperatura, temp_max
    )
    temp_txt = (
        f" temp={temperatura:.1f}C" if temperatura is not None else ""
    )
    if accion == "none":
        _log(
            f"bateria={porcentaje}%{temp_txt} "
            f"entre {minimo}-{maximo}%: sin cambios"
        )
        return accion

    estado = cargar_estado(estado_path)
    if not force and estado.get("accion") == accion:
        _log(
            f"bateria={porcentaje}%{temp_txt} "
            f"accion={accion} ya aplicada: sin cambios"
        )
        return accion

    url = on_url if accion == "on" else off_url
    if not url:
        if dry_run:
            _log(
                f"[dry-run] bateria={porcentaje}%{temp_txt} "
                f"accion={accion} (sin URL configurada)"
            )
            return accion
        raise RuntimeError(f"Falta URL para la acción '{accion}'")

    if dry_run:
        _log(
            f"[dry-run] bateria={porcentaje}%{temp_txt} "
            f"accion={accion} -> {url}"
        )
        return accion

    metodo = on_method if accion == "on" else off_method
    activar(url, metodo, timeout)
    guardar_estado(estado_path, accion, porcentaje)
    _log(
        f"bateria={porcentaje}%{temp_txt} "
        f"accion={accion} aplicada"
    )
    return accion


def _entero(valor: Any, nombre: str) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{nombre} debe ser un entero") from exc


def _flotante(valor: Any, nombre: str) -> float | None:
    if valor is None or str(valor).strip() == "":
        return None
    try:
        return float(valor)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{nombre} debe ser un número") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mantiene la batería entre dos umbrales con una toma HTTP."
    )
    parser.add_argument("--config", type=Path, default=CONFIG_DEFAULT)
    parser.add_argument("--estado", type=Path, default=ESTADO_DEFAULT)
    parser.add_argument("--porcentaje", type=int, default=None)
    parser.add_argument("--temperatura", type=float, default=None)
    parser.add_argument("--min", dest="minimo", type=int, default=None)
    parser.add_argument("--max", dest="maximo", type=int, default=None)
    parser.add_argument("--temp-max", type=float, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    config = cargar_config(args.config)
    try:
        minimo = _entero(
            args.minimo
            if args.minimo is not None
            else _valor("BATERIA_MIN", config, "40"),
            "BATERIA_MIN",
        )
        maximo = _entero(
            args.maximo
            if args.maximo is not None
            else _valor("BATERIA_MAX", config, "80"),
            "BATERIA_MAX",
        )
        temp_max = (
            args.temp_max
            if args.temp_max is not None
            else _flotante(
                _valor("BATERIA_TEMP_MAX", config, None),
                "BATERIA_TEMP_MAX",
            )
        )
        if not (0 <= minimo < maximo <= 100):
            raise ValueError("Se requiere 0 <= BATERIA_MIN < BATERIA_MAX <= 100")
        if temp_max is not None and temp_max <= 0:
            raise ValueError("BATERIA_TEMP_MAX debe ser mayor que cero")

        if args.porcentaje is None:
            bateria = leer_bateria()
            porcentaje = int(bateria["porcentaje"])
            temperatura = (
                args.temperatura
                if args.temperatura is not None
                else bateria.get("temperatura")
            )
        else:
            porcentaje = int(args.porcentaje)
            temperatura = args.temperatura

        if not (0 <= porcentaje <= 100):
            raise ValueError("El porcentaje debe estar entre 0 y 100")

        timeout = _flotante(
            _valor("BATERIA_TIMEOUT", config, "5"), "BATERIA_TIMEOUT"
        ) or 5.0

        controlar_bateria(
            porcentaje=porcentaje,
            minimo=minimo,
            maximo=maximo,
            on_url=_valor("BATERIA_ON_URL", config),
            off_url=_valor("BATERIA_OFF_URL", config),
            temperatura=temperatura,
            temp_max=temp_max,
            estado_path=args.estado,
            dry_run=args.dry_run,
            force=args.force,
            on_method=_valor("BATERIA_ON_METHOD", config, "GET") or "GET",
            off_method=_valor("BATERIA_OFF_METHOD", config, "GET") or "GET",
            timeout=timeout,
        )
        return 0
    except Exception as exc:
        _log(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
