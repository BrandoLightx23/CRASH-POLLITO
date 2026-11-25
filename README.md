# Crash Pollito — Port Android (WebView + Ruffle)

Proyecto para empaquetar y ejecutar **Crash Pollito** (juego originalmente en Adobe Flash / AS3) en Android sin depender de Flash Player, manteniendo el código limpio separado de los binarios y assets originales.

> **Aviso legal y de preservación**
> Ni el juego ni las marcas asociadas son de mi propiedad; todos los derechos pertenecen a sus respectivos creadores y titulares. Este proyecto es **sin fines de lucro** y tiene como único propósito la **preservación**.
> Si eres el creador o titular de los derechos y deseas que se retire este repositorio, por favor escríbeme a **brandtar18@gmail.com** y lo retiraré de inmediato.

---

## Arquitectura general

```text
┌─────────────────────────────────────────────────────────────┐
│ Android App (com.qcreativo.crashpollito)                    │
│  └─ MainActivity.java (WebView fullscreen)                  │
│       ├─ Intercepta https://www.qcreativo.com/assets/...    │
│       └─ Sirve assets locales desde assets/www/             │
│            ├─ index.html (detector WebGL2/Canvas + Ruffle)  │
│            ├─ ruffle/ (motor Ruffle WebAssembly)            │
│            └─ *.swf + imagenes/ (assets del juego)          │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│ Pipeline de parches binarios (tools/)                       │
│  SWF originales ──► patch_especiales.py ──► patch_soundloops.py
│                         │                        │
│                         ├─ Parche 1: stop() al   └─ Parche 3:
│                         │  constructor (AVM2)       acota loopCount /
│                         └─ Parche 2: desbloquea     outPoint de audio
│                            6 especiales + fecha
└─────────────────────────────────────────────────────────────┘
```

### 1. Contenedor Android (`android/`)
- **`MainActivity.java`**: Crea un `WebView` a pantalla completa sin barras del sistema y con `FLAG_KEEP_SCREEN_ON`.
- **Emulación de dominio (`www.qcreativo.com`)**: El menú Flash original aborta su inicialización si `window.location.href` no pertenece a `qcreativo.com`. `WebViewClient.shouldInterceptRequest` intercepta las peticiones a `https://www.qcreativo.com/assets/...` y las sirve localmente desde `android/app/src/main/assets/` con cabeceras CORS y sin caché.
- **Audio y entrada táctil**: Fuerza el control de volumen multimedia (`STREAM_MUSIC`), deshabilita gestos de zoom/selección/menú contextual y permite reproducción de audio sin bloqueo de gesto cuando corresponde.

### 2. Capa Web y Ruffle (`android/app/src/main/assets/www/`)
- **`index.html`**: Carga Ruffle (`ruffle/ruffle.js`) y selecciona dinámicamente el renderizador (`webgpu`/`webgl2` o `canvas` como respaldo según capacidades del dispositivo). Incluye un modo diagnóstico opcional activable con `?diag=1` para inspeccionar eventos de puntero y salida de Web Audio.
- **SWFs del juego** *(excluidos del repositorio)*:
  - `launcher.swf` / `hp3.02.swf`: menú principal y cargador.
  - `c16.01.swf` (Clásico), `c26.05.swf` (Jalogüin), `c36.07.swf` (On Ice), `c46.08.swf` (Medieval): mundos jugables.

### 3. Herramientas de parcheo y pruebas (`tools/`)
Scripts en Python que modifican el bytecode AVM2 y los tags de sonido de los SWF originales para corregir incompatibilidades al ejecutarse en Ruffle:
- **`patch_especiales.py`**: Parcheador principal (con soporte `--dry-run`).
  - Mueve el `stop()` del frame 1 de los clips de poder al final de su constructor AVM2 para que nazcan detenidos y no se auto-reproduzcan al cargar el mundo.
  - Desbloquea la rotación de los **6 especiales** por mundo (`pushbyte 4` → `6`) y desactiva la puerta por fecha (`quitPublicidad`).
- **`patch_soundloops.py`**: Acota el `loopCount` (y `outPoint` en casos como ovni y turbina) de los `StartSound` de especiales para evitar bucles infinitos cuando Ruffle no aplica `syncStop`.
- **Scripts de diagnóstico y verificación**: `especiales_test.py`, `poder_test.py`, `estado_mundo.py`, `clip_sounds.py`, `swf_inspect.py`, `abc_probe.py`, entre otros.

---

## Estructura del repositorio (código limpio)

```text
.
├── android/
│   ├── app/
│   │   ├── build.gradle.kts
│   │   └── src/main/
│   │       ├── AndroidManifest.xml
│   │       ├── assets/www/          # HTML de entrada y wrappers
│   │       ├── java/com/qcreativo/crashpollito/MainActivity.java
│   │       └── res/
│   ├── build.gradle.kts
│   ├── gradle.properties
│   ├── settings.gradle.kts
│   └── gradlew / gradlew.bat
├── tools/                           # Scripts de parcheo AVM2/SWF y pruebas
│   ├── patch_especiales.py
│   ├── patch_soundloops.py
│   └── ...
├── .gitignore
└── README.md
```

---

## Cómo compilar (cuando tengas los assets locales)

1. Coloca los archivos originales (`*.swf`, `imagenes/`, `otros.xml`) y el build web de `ruffle/` dentro de `android/app/src/main/assets/www/`.
2. (Opcional) Si partes de los SWF sin parchear en `CONTENIDO/`, ejecuta:
   ```bash
   python tools/patch_especiales.py
   python tools/patch_soundloops.py
   ```
3. Compila el APK desde `android/`:
   ```bash
   ./gradlew assembleRelease
   ```
4. Para distribuir el APK compilado sin subir binarios al árbol de Git, publícalo adjunto en **GitHub Releases**.
