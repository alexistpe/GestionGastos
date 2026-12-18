# Control de carga de la batería

Guía para mantener el teléfono entre un porcentaje mínimo y máximo mientras está enchufado, sin degradar la batería innecesariamente.

---

## 1. Primero: revisar LineageOS

Algunas versiones de LineageOS tienen control de carga nativo. Buscá en:

- **Ajustes → Batería → Control de carga / Charging control → Límite**
- **Ajustes → Batería → Battery protection / Charge limit**

Si tu Moto G7 lo tiene y funciona, configurá el límite en **80%** y no necesitás instalar nada más. En algunas compilaciones la opción no existe o no funciona en todos los dispositivos; probala antes de descartarla.

## 2. Limitación de Android sin root

Android no permite que una app común corte la carga. Sin root, las opciones reales son:

1. **Toma inteligente con API local** (Shelly, Tasmota, etc.) controlada por Termux + Termux:API. Es la opción recomendada y la que implementa este repositorio.
2. **Root + Magisk + Battery Charge Limit / ACC**. Requiere root, compatibilidad del kernel y es más riesgosa; no es necesaria para este proyecto.

## 3. Requisitos para la opción con toma inteligente

- **Termux:API** instalado desde el mismo origen que Termux (F-Droid o GitHub).
- Paquete de Termux:
  ```bash
  pkg install -y termux-api
  ```
- Una toma inteligente con **API HTTP local** y la misma red Wi-Fi que el teléfono:
  - Shelly Gen2: `.../rpc/Switch.Set?id=0&on=true|false`
  - Shelly Gen1: `.../relay/0?turn=on|off`
  - Tasmota: `.../cm?cmnd=Power%20On|Off`
- IP fija o reserva DHCP para la toma.

## 4. Configuración

Creá el archivo de configuración:

```bash
mkdir -p ~/.config
nano ~/.config/bateria.env
```

Ejemplo para **Shelly Gen2**:

```env
BATERIA_MIN=40
BATERIA_MAX=80
BATERIA_ON_URL=http://192.168.0.50/rpc/Switch.Set?id=0&on=true
BATERIA_OFF_URL=http://192.168.0.50/rpc/Switch.Set?id=0&on=false
BATERIA_ON_METHOD=GET
BATERIA_OFF_METHOD=GET
BATERIA_TIMEOUT=5
# Opcional: cortar la carga si la batería supera esta temperatura (C):
# BATERIA_TEMP_MAX=42
```

Ejemplo para **Tasmota**:

```env
BATERIA_ON_URL=http://192.168.0.50/cm?cmnd=Power%20On
BATERIA_OFF_URL=http://192.168.0.50/cm?cmnd=Power%20Off
```

El script lee `~/.config/bateria.env` por defecto. Las variables de entorno del proceso tienen prioridad sobre el archivo.

## 5. Probar antes de automatizar

Verificá que Termux:API lea la batería:

```bash
termux-battery-status
```

Probá el script en modo simulado (no toca la toma):

```bash
cd ~/gastos/Desarrollo
./scripts/bateria.sh --porcentaje 75 --dry-run
./scripts/bateria.sh --porcentaje 35 --dry-run
./scripts/bateria.sh --porcentaje 85 --dry-run
```

Debería mostrar:

- 75% → sin cambios;
- 35% → acción `on`;
- 85% → acción `off`.

Prueba real controlada:

```bash
./scripts/bateria.sh --porcentaje 35   # debería encender la toma
./scripts/bateria.sh --porcentaje 85   # debería apagarla
```

Después, sin `--porcentaje`, lee la batería real:

```bash
./scripts/bateria.sh
cat data/bateria_estado.json
```

## 6. Automatizar con cron

Si ya tenés `cronie`/`termux-services` instalado:

```bash
crontab -e
```

Agregá:

```cron
*/5 * * * * /data/data/com.termux/files/home/gastos/Desarrollo/scripts/bateria.sh >> /data/data/com.termux/files/home/gastos/Desarrollo/logs/bateria.log 2>&1
```

Cada 5 minutos:

- si la batería está en `BATERIA_MIN` o menos, enciende la toma;
- si está en `BATERIA_MAX` o más, la apaga;
- si está entre ambos umbrales, no hace nada.

El estado se guarda en `data/bateria_estado.json` para no repetir la misma orden; ese archivo está ignorado por Git.

## 7. Comportamiento y seguridad

- Mientras la toma está apagada, el teléfono funciona con batería hasta bajar al mínimo.
- El script corre en el teléfono; si el teléfono se apaga, deja de controlar la toma. Por eso los umbrales 40/80 son razonables.
- Si la batería supera `BATERIA_TEMP_MAX`, la toma se apaga por seguridad térmica.
- Si la toma pierde Wi-Fi o cambia de IP, el script falla y lo registra en `logs/bateria.log`.
- Si querés reducir aún más el desgaste, probá 50/80 en lugar de 40/80.
- No dejes el teléfono tapado, al sol ni sobre una superficie que impida la ventilación.
- El teléfono debe estar en la misma red que la toma. Evitá redes de invitados o aislamiento de clientes.

## 8. Diagnóstico

| Síntoma | Revisión |
|---|---|
| `No se pudo leer la batería` | Instalar la app Termux:API del mismo origen que Termux y `pkg install termux-api` |
| `Falta URL para la acción 'on'` | Revisar `BATERIA_ON_URL` / `BATERIA_OFF_URL` en `~/.config/bateria.env` |
| La toma no responde | Probar la URL con `curl` desde el teléfono; verificar IP, Wi-Fi y API local habilitada |
| No cambia de estado | Revisar `logs/bateria.log` y `data/bateria_estado.json`; probar con `--force` |
| La batería baja demasiado | Subir `BATERIA_MIN` (ej. 45 o 50) o revisar que el cron esté corriendo |
| La opción de LineageOS no aparece | Usar la toma inteligente o, como alternativa avanzada, root |

## 9. Alternativa con root (solo avanzado)

Si el teléfono tiene root y el kernel expone nodos de carga, se pueden usar apps como **Battery Charge Limit** o **Advanced Charging Controller (ACC)**. Requiere Magisk, compatibilidad del dispositivo y puede afectar el comportamiento de carga. No es necesario para este proyecto y no se recomienda como primera opción.
