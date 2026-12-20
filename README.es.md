# フ FLUXUS

[![Tests](https://github.com/davidmartimar/fluxus/actions/workflows/tests.yml/badge.svg)](https://github.com/davidmartimar/fluxus/actions/workflows/tests.yml)
[![Última versión](https://img.shields.io/github/v/release/davidmartimar/fluxus?label=descargar)](https://github.com/davidmartimar/fluxus/releases/latest)

[English](README.md) · **Español**

**Dicta en cualquier programa de Windows, con privacidad.** Pulsa un atajo, habla y FLUXUS escribe el texto en la ventana en la que estabas: transcrito en tu propio PC, sin los "ehs" ni las palabras repetidas, y si quieres pulido por una IA local. O dile qué hacer: *"abre YouTube"*, *"pon música lofi"*.

<p align="center">
  <img src="docs/screenshots/es/full_done.png" alt="FLUXUS tras un dictado" width="340">
  <img src="docs/screenshots/es/compact.png" alt="Modo compacto: listo, grabando, modo Comando" width="300">
</p>

- 🔒 **Privado por defecto**: el reconocimiento de voz funciona en tu PC (faster-whisper, GPU o CPU). Nada sale de tu equipo salvo que elijas una IA en la nube.
- ⌨️ **Funciona en cualquier programa**: el texto se copia y se pega donde tenías el cursor.
- 🧹 **Texto limpio**: muletillas y repeticiones fuera, gratis; pulido opcional con un modelo local (Ollama, LM Studio…) o con tu clave de OpenAI, Claude o Gemini.
- ⚡ **Comandos de voz**: abre webs y programas, busca, pon música, controla la reproducción.
- 🌐 **En español o en inglés**: la app, el dictado y la IA siguen el idioma que elijas; los comandos se entienden en los dos.
- 🪶 **No estorba**: una ventanita siempre visible que se reduce a un único botón redondo.

---

## Instalación

1. Descarga **`FLUXUS-Setup-<versión>.exe`** de la [última versión](https://github.com/davidmartimar/fluxus/releases/latest).
2. Ejecútalo. Se instala solo para tu usuario (sin permisos de administrador), añade FLUXUS al menú Inicio y, si quieres, al escritorio y al inicio de Windows (lo puedes cambiar luego desde FLUXUS: *☰ → 🚀 Iniciar con Windows*).
3. Abre FLUXUS. La primera vez descarga el modelo de voz (~1,6 GB `large-v3-turbo` con una GPU NVIDIA, ~480 MB `small` en CPU), así que dale un minuto.

FLUXUS arranca en el idioma de tu Windows (español o inglés). Para cambiarlo: *☰ → 🌐 Idioma / Language*. El cambio es inmediato y se recuerda.

**Actualizar**: FLUXUS te avisa cuando sale una versión nueva (*⬆ FLUXUS x.y.z disponible*; *☰ → ⬆ Descargar…* abre la página de la versión). Ejecuta el instalador nuevo encima del antiguo. Tus ajustes, `.env` y `commands.json` se conservan. Si FLUXUS está abierto, el instalador te pide cerrarlo.
**Desinstalar**: *Configuración → Aplicaciones → FLUXUS*, o *Desinstalar FLUXUS* en el menú Inicio.

Requisitos: Windows 10/11 (64 bits). La GPU NVIDIA es opcional (necesita el runtime de CUDA 12 + cuDNN 9); sin ella FLUXUS usa la CPU.

---

## Cómo funciona

| 1. Listo | 2. Grabando | 3. Hecho |
|:---:|:---:|:---:|
| <img src="docs/screenshots/es/full_idle.png" width="250"> | <img src="docs/screenshots/es/full_recording.png" width="250"> | <img src="docs/screenshots/es/full_done.png" width="250"> |
| Pulsa **Grabar** o **`Ctrl+Mayús+Espacio`** desde cualquier programa | La barra muestra que se te oye; el botón lleva la cuenta del tiempo | El texto se pega donde estabas (y se copia) |

**Formas de grabar**: la misma regla en todas: un **toque** empieza/para y **mantener pulsado** graba solo mientras lo mantienes (pulsar para hablar).
- El atajo global `Ctrl+Mayús+Espacio`, desde cualquier programa.
- **Espacio**, con la ventana de FLUXUS activa.
- El botón **Grabar**.

La grabación se para sola a los 2 minutos (configurable), con una cuenta atrás en los últimos 10 segundos.

### La ventana

| Control | Qué hace |
|---|---|
| **Pulir** (barra de título) | Activa o desactiva el pulido con IA. La limpieza básica ("eh", "mmm", "que que") se hace siempre |
| **Pegar** (barra de título) | Activa o desactiva pegar en la ventana anterior. El texto siempre se copia |
| **—** / **✕** | Modo compacto / cerrar |
| Fila 🎤 | Micrófono. Haz clic para elegir otro |
| Fila 🖥 | Reconocimiento de voz en GPU (CUDA), CPU o Auto |
| Fila 🧠 | La IA que pule (detectada sola). Haz clic para elegir otro modelo |
| **Suave / A fondo** | Nivel de limpieza (ver abajo) |
| **⚡** | Modo Comando: lo que dices es una orden, no texto |
| **☰** | Todos los comandos de voz (haz clic en uno para ejecutarlo), editar tus comandos, **⚙ Ajustes…**, **🚀 Iniciar con Windows**, **🌐 Idioma / Language**, **🔄 Buscar actualizaciones**, versión |

Todo lo que eliges (idioma, micrófono, GPU/CPU, interruptores, nivel, modo, posición de la ventana) se recuerda.

### Ajustes

<img src="docs/screenshots/es/settings.png" alt="Ventana de ajustes" width="420">

*☰ → ⚙ Ajustes…* cambia lo que antes había que tocar en el archivo `.env`. No cambia nada hasta que pulsas **Guardar**, y entonces se aplica al momento, sin reiniciar:

- **Atajo para grabar**: pulsa *Cambiar…* y luego la combinación nueva (con Ctrl, Alt o Mayús; F1–F24 valen solas). Mientras la eliges, el atajo actual no empieza a grabar.
- **Mantener para hablar a partir de**: cuánto tiene que durar una pulsación para contar como "mantener para hablar".
- **Límite de grabación**: de 30 s a 10 min, o sin límite.
- **Idioma del dictado**: el mismo que la app (por defecto), español, inglés, o detectarlo solo (más lento).
- **Modelo de voz**: automático (según GPU/CPU) o un modelo de Whisper concreto. Un modelo que no hayas usado antes se descarga la primera vez.
- **Vocabulario**: nombres y jerga que Whisper debe reconocer ("FLUXUS, Kubernetes…").

<img src="docs/screenshots/es/settings-ai.png" alt="Ventana de ajustes, página de IA" width="380">

La página **IA para pulir** elige dónde se pule el texto:

- **Proveedor**: *Local* (por defecto: Ollama, LM Studio, llama.cpp o Jan, detectados solos), **OpenAI**, **Anthropic (Claude)**, **Google Gemini**, u otro servidor **compatible con OpenAI** (OpenRouter, Groq, Mistral, DeepSeek… indicando su URL).
- **Clave de API**: *Crear clave ↗* abre la página del proveedor. La clave se guarda **cifrada con Windows (DPAPI)**, solo la puede leer tu usuario de Windows en este PC, y no se vuelve a mostrar; *Olvidar* la borra.
- **Modelo**: vacío = automático (el más rápido del proveedor: `claude-haiku-5-5`, un GPT *mini*, Gemini *flash-lite*…). *Probar* comprueba la clave y carga la lista de modelos.
- **Espera máxima de la IA**: cuánto esperar al pulido antes de pegar el texto con la limpieza básica.

Con un proveedor en la nube tus dictados se le envían para pulirlos, y el uso se cobra en tu cuenta (un dictado cuesta una fracción mínima de céntimo; los tokens usados quedan en el log). Los comandos de voz que necesitan IA también lo usan.

**Valores por defecto** recupera los valores del `.env` (o los de serie).

### Modo compacto

<img src="docs/screenshots/es/compact.png" alt="Botón compacto: listo, grabando con anillo de nivel, modo Comando" width="300">

Pulsa **—** para reducir FLUXUS a un único botón redondo: **clic** para grabar/parar, **arrastrar** para moverlo, **clic derecho** para un menú con el que cambiar entre modo Comando ⚡ y dictado, ejecutar cualquier comando o volver a expandirlo. El color indica el estado: rojo ● listo, rojo oscuro ■ grabando (el anillo sigue tu voz), azul ⚡ modo Comando, gris ••• procesando, verde ✓ hecho, ámbar ! error.

---

## Pulido del texto

1. **Limpieza básica, siempre activa**: gratis, instantánea y sin conexión. Quita los sonidos de duda ("eh", "mmm") y las palabras repetidas ("que que"). Es prudente a propósito: "¿Eh?" como pregunta, "no no" o nombres como "Emma" se respetan.
2. **Pulido con IA** (*Pulir* activado): quita muletillas y corrige la puntuación con **cualquier servidor compatible con OpenAI**. Los servidores locales y gratuitos se detectan solos: **Ollama**, **LM Studio** (FLUXUS puede encender su servidor por ti), **llama.cpp**, **Jan**. O una API en la nube con tu propia clave: OpenAI, Claude, Gemini… (ver *Ajustes*).
   - **Suave**: solo las muletillas que nunca significan nada; se conservan tus palabras y tu tono.
   - **A fondo**: también los rodeos ("quiero decir", "¿cómo te lo digo?") y las autocorrecciones ("el lunes, no, perdón, el martes" → "el martes"). Nunca cambia tus palabras por sinónimos.

**La IA no puede secuestrar tu texto.** Si responde a lo que has dictado (útil cuando dictas una pregunta para un chatbot), se niega, añade o quita contenido, o tarda más de 10 s, FLUXUS pega tu texto solo con la limpieza básica y el estado dice *· sin pulir*.

---

## Comandos de voz

<p>
  <img src="docs/screenshots/es/command_mode.png" alt="Modo Comando" width="300">
  <img src="docs/screenshots/es/menu.png" alt="Menú de comandos" width="400">
</p>

Empieza el dictado con **"Comando"**: *"Comando, abre YouTube"*. O activa el **modo Comando ⚡** y di solo *"abre YouTube"*. Los comandos se ejecutan, nunca se pegan. El menú ☰ los lista todos. Los comandos funcionan en español y en inglés, sea cual sea el idioma de la app.

| Di | Hace |
|---|---|
| "abre YouTube" / "abre Gmail" / "abre WhatsApp" | Abre una web: YouTube, YouTube Music, Google, Gmail, Outlook, WhatsApp Web, Claude, ChatGPT, Gemini, Drive, Calendario, Maps, Noticias, Traductor, GitHub, Wikipedia, Amazon, Netflix, Spotify, Twitch, Reddit, X, Instagram, LinkedIn |
| "abre la calculadora" / "abre descargas" | Abre un programa o carpeta de Windows: calculadora, bloc de notas, explorador, descargas, documentos, escritorio, imágenes, configuración, administrador de tareas |
| "abre elpais.com" / "abre el país punto com" | Abre ese dominio |
| "pon música lofi" / "…para estudiar" | Pone el **directo de Lofi Girl** |
| "pon música jazz" (un estilo) | Pone el primer directo 24/7 de ese estilo |
| "ponme a Rosalía" (artista o canción) | Lo pone como mix de YouTube, que sigue sonando |
| "busca recetas de paella" | Búsqueda en Google |
| "busca gatos en YouTube" / "busca en Wikipedia Cervantes" | Busca en YouTube, Wikipedia, Amazon, GitHub, Maps o YouTube Music |
| "pausa" · "siguiente" · "anterior" · "sube / baja el volumen" · "silencio" | Teclas multimedia |

**Dilo a tu manera** (con *Pulir* activado): si una petición no encaja con ningún comando, la IA la traduce a uno: *"me apetece algo tranquilo para estudiar"* → pon música lofi, *"qué hora es en Tokio"* → busca…, *"necesito mirar el correo de Outlook"* → abre outlook. La IA solo devuelve texto que pasa por el mismo intérprete de comandos, así que no puede ejecutar nada fuera de la lista; *"borra mis archivos"* no hace nada.

**Tus propios comandos**: *☰ → ✏ Editar mis comandos…* abre `commands.json` (junto a `FLUXUS.exe`). Añade alias en `"open"` (una URL se abre en el navegador; una ruta abre un programa, carpeta o archivo) y enlaces favoritos en `"music"` ("pon música <alias>" lo pone directamente). Los cambios se aplican al momento. Mira [`commands.example.json`](commands.example.json).

Por seguridad, FLUXUS solo abre las webs y programas incluidos, dominios, páginas de búsqueda o lo que tú hayas escrito en `commands.json`: el texto dictado nunca se ejecuta como programa.

---

## Configuración

Casi todo esto se puede cambiar en *☰ → ⚙ Ajustes…*. El resto, y los valores por defecto, van en un archivo `.env` junto a `FLUXUS.exe` (copia `.env.example`). Lo que eliges en la ventana se guarda en `%LOCALAPPDATA%\FLUXUS\prefs.json` y tiene prioridad; borra ese archivo para volver a los valores por defecto.

| Variable | Por defecto | Descripción |
|---|---|---|
| `FLUXUS_UI_LANGUAGE` | *(Windows)* | Idioma de la app: `es` · `en`. Sin definir: el idioma de tu Windows |
| `FLUXUS_LANGUAGE` | *(idioma de la app)* | Idioma del dictado: `es` · `en` · `auto`. Sin definir: el mismo que la app |
| `FLUXUS_HOTKEY` | `ctrl+shift+space` | Atajo global: un toque activa/para la grabación, mantenerlo graba mientras hablas |
| `FLUXUS_HOLD_SECONDS` | `0.4` | Mantener el atajo / el botón de grabar / Espacio más de esto graba hasta que sueltes |
| `FLUXUS_AUTO_PASTE` | `true` | Estado inicial de *Pegar* (el texto también se copia siempre) |
| `FLUXUS_MAX_RECORDING_SECONDS` | `120` | Límite de grabación (cuenta atrás en los últimos 10 s). `0` = sin límite |
| `FLUXUS_WHISPER_MODEL` | *(según el equipo)* | `tiny` · `base` · `small` · `medium` · `large-v3` · `large-v3-turbo`. Sin definir: `large-v3-turbo` con CUDA, `small` en CPU |
| `FLUXUS_WHISPER_DEVICE` | `auto` | `auto` (CUDA si hay, si no CPU) · `cuda` · `cpu` |
| `FLUXUS_HOTWORDS` | — | Nombres o jerga, separados por comas, que Whisper debe favorecer |
| `FLUXUS_INITIAL_PROMPT` | *(según idioma)* | Texto de ejemplo con puntuación que Whisper imita; vacío lo desactiva |
| `FLUXUS_VAD_THRESHOLD` | `0.35` | Sensibilidad del filtro de silencios (más bajo conserva la voz más suave) |
| `FLUXUS_VAD_SPEECH_PAD_MS` | `600` | Margen alrededor de la voz para no cortar el principio de las palabras |
| `FLUXUS_LLM_ENABLED` | `true` | Estado inicial de *Pulir* (pulido con IA) |
| `FLUXUS_POLISH_LEVEL` | `suave` | `suave` o `a fondo` |
| `FLUXUS_LLM_PROVIDER` | `local` | `local` (detección automática), `openai`, `anthropic`, `gemini` o `custom` (= `FLUXUS_LLM_BASE_URL`). Normalmente se elige en ⚙ |
| `FLUXUS_LLM_BASE_URL` | — | URL de un servidor `custom` compatible con OpenAI, p. ej. `https://openrouter.ai/api/v1`. Los locales se detectan solos (Ollama `:11434`, LM Studio (puerto de `lms status`), llama.cpp `:8080`, Jan `:1337`) |
| `FLUXUS_LLM_MODEL` | *(auto)* | Modelo a usar. Vacío = el elegido en la fila 🧠, si no el más rápido del proveedor |
| `FLUXUS_LLM_API_KEY` | — | Clave de API, si no está guardada (cifrada) en ⚙. `OPENAI_API_KEY` solo se usa para OpenAI/custom |
| `FLUXUS_LLM_TIMEOUT_SECONDS` | `10` | Si la IA tarda más, pega el texto con la limpieza básica |
| `FLUXUS_COMMANDS_ENABLED` | `true` | Activa o desactiva los comandos de voz |
| `FLUXUS_COMMAND_TRIGGERS` | `comando,comandos,command,commands` | Palabras que, al principio del dictado, lo convierten en comando |
| `FLUXUS_UPDATE_CHECK` | `true` | Al arrancar, pregunta a GitHub (una petición: tu IP y la versión de FLUXUS) si hay una versión nueva. Nunca descarga ni instala nada solo |

---

## Problemas frecuentes

**La fila 🧠 dice "Sin IA local" / "LM Studio apagado".**
No hay ningún servidor de IA en marcha. Abre Ollama o LM Studio (al hacer clic en la fila, FLUXUS enciende el servidor de LM Studio), y vuelve a hacer clic para buscar, o elige un proveedor en la nube en ⚙. El dictado sigue funcionando sin IA, con la limpieza básica.

**La fila 🧠 dice "falta la clave de API" / "no responde".**
Haz clic: abre ⚙ → *IA para pulir*. Pega la clave y pulsa *Probar*; el error dice qué pasa (una clave no válida es *HTTP 401*; sin saldo o con demasiadas peticiones, suele ser *HTTP 429*).

**"El micrófono no responde" / "El audio de Windows no responde", o no aparece tu micrófono.**
El servicio de audio de Windows está parado o colgado. Afecta a todos los programas, no solo a FLUXUS (una pista: solo aparecen dispositivos *WDM-KS*). Reinicia el PC, o ejecuta `Restart-Service Audiosrv -Force` en un PowerShell **de administrador**, y comprueba que la Grabadora de voz de Windows funciona.

**"FLUXUS ya está abierto" pero no se ve ninguna ventana.**
Sigue en marcha otro proceso de FLUXUS: ciérralo desde el Administrador de tareas.

**Registro**: `%LOCALAPPDATA%\FLUXUS\fluxus.log`.

---

## Desarrollo

La sección de desarrollo (instalar desde el código, tests, compilar y publicar, arquitectura) está en el [README en inglés](README.md#development).

---

## Licencia

MIT
