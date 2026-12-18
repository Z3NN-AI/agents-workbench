<p align="center"><img src="assets/icon-256.png" width="128" alt=""></p>

# Agents Workbench

**Cliente de chat nativo para macOS que se conecta a un servidor [oMLX](https://github.com/jundot/omlx) que corre en otro Mac de tu red.**

> Proyecto comunitario no oficial. No está afiliado ni respaldado por el proyecto oMLX.

[English](README.md)

Ejecuta tus modelos en un Mac mini / Mac Studio con oMLX y úsalos desde el portátil como si fueran locales: chat, imágenes, archivos, herramientas MCP, búsqueda web, gestión de modelos, traducción de documentos y agentes que te escriben archivos.

## Funciones

- **Chat** en streaming, con Markdown, resaltado de código, pensamiento visible y estadísticas por mensaje (tokens/s, tiempo al primer token, caché).
- **Nivel de pensamiento** por modelo (no / auto / bajo / medio / alto…), con la misma lógica que el chat web de oMLX, y un límite opcional de tokens de pensamiento.
- **Imágenes y archivos**: arrastra, pega o adjunta. Las imágenes van a los modelos de visión; PDF, DOCX, PPTX, TXT y MD se convierten en el servidor; otros archivos de texto se incluyen tal cual.
- **También modelos en la nube** (opcional): añade una API key de Claude (Anthropic), ChatGPT (OpenAI), DeepSeek o Gemini y sus modelos aparecen en el mismo selector, con niveles de razonamiento, imágenes, archivos, skills y carpeta de trabajo. Claude se usa con el SDK oficial de Anthropic. Cada proveedor te cobra lo que uses, y esas conversaciones se envían a sus servidores. La búsqueda web, MCP y la traducción siguen yendo por oMLX.
- **Imágenes con Image Playground** (Apple Intelligence): pide "una imagen de un gato asaltando un banco" en tu idioma. Se abre Image Playground con la descripción escrita, eliges la imagen y se guarda en tu carpeta de trabajo y aparece en el chat. Necesita las herramientas de línea de comandos de Xcode (`xcode-select --install`) al ejecutar `install.sh`.
- **Modelos de Apple** (macOS 26+): los modelos `system` (en tu Mac) y `pcc` (Private Cloud Compute) de Apple aparecen en el selector, gratis y sin clave. La app arranca `fm serve` sola cuando hacen falta.
- **Ollama y LM Studio** (opcional): escribe su dirección en la ventana de conexión, o pulsa Probar conexión para buscarlos en este Mac, y los modelos que tengas en ellos aparecen en el selector, con razonamiento, imágenes, archivos, skills y carpeta de trabajo. Se pueden usar sin oMLX; la búsqueda web, MCP y la traducción siguen yendo por oMLX. A Ollama se le pide un contexto de 16K (por defecto da mucho menos y descarta el resto sin avisar); en LM Studio 0.4 o posterior, carga el modelo con un contexto de 16384 o más. Los modelos en la nube de Ollama se ejecutan en los servidores de Ollama.
- **Gemma 4 E2B en este Mac con [LiteRT-LM](https://github.com/google-ai-edge/LiteRT-LM)** (opcional, macOS 27 y chip de Apple): un modelo pequeño que funciona en el Neural Engine, para tareas cortas: preguntas rápidas, cuentas, cotizaciones, buscar y leer archivos de la carpeta de trabajo, guardar notas, tarjetas de resultados. Una vez instalado sale el primero en la lista de modelos, se enciende solo al elegirlo y se apaga al cerrar la app. Le caben 32.000 tokens, pero es pequeño: los trabajos largos o delicados son para modelos mayores. La primera vez que lo elijas, macOS tarda unos minutos en prepararlo; después, segundos. Para instalarlo (3 GB; necesita [uv](https://docs.astral.sh/uv/)), pega esto en Terminal y vuelve a abrir la app:
  ```bash
  uv venv --python 3.13 ~/litert-lm-ane/venv
  uv pip install --prerelease allow --python ~/litert-lm-ane/venv/bin/python litert-lm-nightly==0.21.0.dev20261217 ai-edge-litert-sdk-apple-coreai-nightly==2.6.0.dev20261217
  mkdir -p ~/litert-lm-ane/home
  echo '{"default": {"backend": "npu", "vision_backend": "gpu", "audio_backend": "cpu"}}' > ~/litert-lm-ane/home/config.json
  LITERT_LM_DIR=~/litert-lm-ane/home ~/litert-lm-ane/venv/bin/litert-lm import --from-huggingface-repo litert-community/gemma-4-E2B-it-litert-lm gemma-4-E2B-it_coreai_4k_32k.litertlm gemma4-e2b-32k
  ```
- **Navegador lateral**: un navegador de verdad dentro de la ventana, a la derecha del chat (botón arriba a la derecha). Navega en él y pregunta al modelo por "esta página"; cuando busca en internet, las páginas que lee se abren ahí para que veas qué consulta. La barra de direcciones también busca (DuckDuckGo).
- **Encender y apagar los proveedores en la nube** desde el selector de modelos sin borrar la clave, para saber que no se está gastando nada.
- **Renombrar conversaciones**: botón del lápiz o doble clic en una conversación (o en el título de arriba).
- **Carpetas de conversaciones**: arrastra conversaciones a carpetas (y carpetas dentro de carpetas, por ejemplo Trabajo › Clientes); se pliegan, y los botones de herramientas de la barra lateral también.
- **Herramientas**: los servidores MCP configurados en oMLX, y la búsqueda web y lectura de páginas integradas en oMLX.
- **Archivos en una carpeta de trabajo**: el modelo puede crear carpetas y archivos Markdown en la carpeta que elijas. No puede tocar nada fuera de ella y lo que borra va a la Papelera. Ideal para crear fichas o una base de conocimiento para un RAG.
- **Skills** (al estilo de Claude): carpetas con un archivo `SKILL.md`. El modelo ve sus nombres y descripciones, carga la que encaja con la tarea y puede crear skills nuevas si se lo pides.
- **Tus propias herramientas**: archivos Python en `~/Documents/oMLX Remote Chat/Tools` (cada uno con `TOOLS` y `run(name, args, root)`) se ofrecen a los modelos como las herramientas de la app. Son tuyas y quedan fuera de la app.
- **Varias tareas a la vez**: cada conversación trabaja por su cuenta, así que puedes tener una investigación larga en marcha mientras chateas en otra (oMLX procesa en lote las peticiones simultáneas).
- **Investigar**: un interruptor para respuestas a fondo y con fuentes. El modelo planifica las partes de la pregunta, busca cada una en varios idiomas, apunta lo que lee en archivos, contrasta y escribe un informe con fuentes numeradas en `research/`. Con Coordinar activado, los ayudantes investigan las partes en paralelo. También sirve en tareas programadas (p. ej. «cada lunes, qué hay de nuevo sobre X»).
- **Coordinar**: el modelo con el que hablas planifica y revisa, y un modelo ayudante (se elige junto al interruptor) hace el trabajo, varias tareas en paralelo. El modelo pequeño de Apple (`system`) puede ser el ayudante para datos de bolsa: solo recibe una herramienta `stock_quote` que devuelve una línea por índice o acción, así que le basta su contexto pequeño.
- **Tareas programadas**: por ejemplo "¿cómo van las bolsas del mundo?" de lunes a viernes a las 9:00, cada vez en una conversación nueva, con aviso de macOS opcional y la respuesta guardada en tu carpeta de trabajo. Solo funcionan con la app abierta y nunca cargan un modelo de oMLX por su cuenta: una tarea que no se pudo hacer a su hora espera a que la ejecutes o la saltes.
- **Compactar el contexto**: las conversaciones largas hacen sitio solas (acorta los resultados antiguos de herramientas y, si no basta, resume lo antiguo en un resumen que puedes leer y corregir); escribe `/compact` para hacerlo a mano.
- **Copiar la conversación entera** en Markdown (con herramientas y resultados), seleccionar texto con el ratón, y copiar, editar o volver a enviar cualquiera de tus preguntas.
- **Calculadora, bolsa, cifras de empresas y gráficas**: todos los modelos tienen una herramienta `calculate` para hacer cuentas exactas. Con Web activado, pueden consultar la cotización de un índice o una acción, su histórico (de 5 días a toda su historia) y las cifras anuales o trimestrales de una empresa (ingresos, beneficios, flujo de caja, BPA…) de Yahoo Finanzas, con la librería yfinance, o hacer una tarjeta de resultados: una imagen con su último trimestre en 6 cuadros, cada uno subiendo o bajando frente al año anterior, como las de los directos de bolsa. Con Carpeta activado, dibujan gráficas de barras y líneas en PNG para tus presentaciones y pueden abrir cualquier archivo de tu carpeta (una página HTML que hayan escrito, una gráfica, un PDF) en el navegador lateral.
- **Vídeos y audio**: con Web activado, busca en YouTube, descarga un vídeo (YouTube y casi cualquier web) en MP4 o solo su audio en MP3, o saca su transcripción con marcas de tiempo para quedarte con los puntos clave. Con Carpeta activado, transcribe notas de voz, reuniones o vídeos de tu carpeta en este Mac con Cohere Transcribe 2.0 (Apple silicon; el modelo, ~1,6 GB, se descarga la primera vez).
- **Animaciones, subtítulos y fichas de datos**: el modelo escribe una página HTML animada (cajas, flechas, texto que aparece) y la app la graba en MP4; subtitula un vídeo de tu carpeta o traduce sus subtítulos (grabados en la imagen y como pista); y convierte cifras que ya tiene en una ficha en imagen con exactamente esos números.
- **Modelos de decisión**: con un modelo de decisión en oMLX (como d1-2B de Liquid), el modelo puede hacer preguntas de sí/no, de elegir una opción o de escala sobre cientos de textos, imágenes o páginas de PDF en segundos; por ejemplo, en qué páginas de un informe anual está el estado de flujos de efectivo. Tienen su propio apartado en el selector de modelos.
- **Funciones**: un botón en la barra lateral muestra todo lo anterior con los interruptores que necesita cada cosa y un ejemplo para probar.
- **Cuadernos** (como NotebookLM): carpetas de libros, documentos, webs y vídeos en las que el modelo busca y responde citando fuente y página, con un resumen de cada fuente, un resumen en audio y fuentes enteras convertidas en audiolibros con capítulos (Qwen3-TTS o Kokoro en el servidor oMLX).
- **Bot de Telegram**: habla con la app desde el móvil con todas sus herramientas, notas de voz y adjuntos, y elige el modelo (Ajustes › Telegram; mientras la app esté abierta).
- **Dictar**: un botón de micrófono junto a Enviar (o la tecla ⌥ derecha pulsada dos veces) convierte lo que dices en texto en este Mac, con el sonido silenciado mientras tanto; Intro lo envía (Cohere Transcribe 2.0; necesita ffmpeg).
- **Escuchar las respuestas**: un botón de altavoz lee la respuesta en voz alta con una voz de este Mac: las voces del propio Mac (instantáneas), Phonon (español de España, muy rápida), Kokoro (rápida) o Qwen3-TTS (una voz propia, más lenta).
- **Modelos que ven el navegador**: un modelo local con visión puede mirar la página del navegador lateral (gráficos, paneles), no solo leer su texto.
- **No se pierde el trabajo si se va la luz**: una respuesta cortada se puede continuar, una tarea cortada espera en la barra de pendientes y una traducción sigue desde el último trozo terminado.
- **Gestión de modelos**: cargar y liberar modelos, ver la memoria, y buscar y descargar modelos MLX de Hugging Face en el servidor.
- **Traducción de documentos**: traduce un PDF o EPUB a cualquier idioma y recibe un PDF y/o EPUB con imágenes, índice y controles de calidad (detecta caracteres chinos/japoneses/coreanos colados y texto que falta, y reintenta).
- **Arrancar oMLX a distancia** por SSH cuando el Mac servidor está encendido pero oMLX no está en marcha.
- Interfaz en **inglés y español**; añadir un idioma es añadir un archivo JSON.

## Requisitos

- Un Mac con oMLX accesible en tu red (por ejemplo `http://192.168.1.10:8000`), que es con lo que funciona todo. Sin oMLX también puedes usar Ollama, LM Studio, los modelos de Apple o un proveedor en la nube.
- En el ordenador donde uses este cliente: macOS 14 o posterior (macOS 12 en los Mac con Intel).
- Opcional, para arrancar oMLX a distancia: acceso SSH al servidor (Sesión remota activada). Se recomiendan claves SSH; con contraseña hace falta `sshpass` (`brew install sshpass`).

## Instalación

Abre la app Terminal, pega esta línea y pulsa Intro:

```bash
curl -fsSL https://raw.githubusercontent.com/Z3NN-AI/agents-workbench/main/get.sh | bash
```

No hace falta tener nada instalado antes ni la contraseña de administrador. Deja el programa, con su propio Python, en `~/.agents-workbench` (alrededor de 1 GB, unos minutos) y **Agents Workbench.app** en `/Applications` (o en `~/Applications` si no puede escribir ahí). Ábrela, escribe la dirección de oMLX y su API key (está en su panel de administración), o la de Ollama o LM Studio, pulsa **Probar conexión** y **Guardar**.

La misma línea la actualiza. Para quitarla, borra esa carpeta y la app; tus conversaciones se guardan aparte (mira [Dónde se guardan tus datos](#dónde-se-guardan-tus-datos)). El dictado, los vídeos y los audiolibros necesitan además ffmpeg (`brew install ffmpeg`).

### Desde el código

Con Python 3.10+ o [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/Z3NN-AI/agents-workbench.git
cd agents-workbench
./install.sh
```

La app usa esa carpeta: si la mueves, ejecuta otra vez `install.sh`.

También puedes lanzarlo sin la app: `.venv/bin/python remote_chat.py` (añade `--browser` para usar el navegador en lugar de una ventana nativa).

## Dónde se guardan tus datos

| Qué | Dónde |
|---|---|
| Conexión (URL, API key, contraseña SSH opcional; archivo que solo tú puedes leer) | `~/Library/Application Support/oMLX Remote Chat/config.json` |
| Conversaciones y preferencias | `~/Library/Application Support/oMLX Remote Chat/state.json` |
| Carpeta de trabajo del modelo (configurable) | `~/Documents/oMLX Remote Chat/Workspace` |
| Skills (configurable) | `~/Documents/oMLX Remote Chat/Skills` |
| Traducciones | `~/Descargas` |

Con modelos de tu servidor oMLX (o de Ollama o LM Studio en tus propias máquinas), tus conversaciones se quedan en tus ordenadores. Solo salen datos cuando usas algo que funciona fuera:

- **Modelos en la nube** (Claude, ChatGPT, DeepSeek, Gemini, Private Cloud Compute de Apple, los modelos en la nube de Ollama): la conversación se envía a ese proveedor.
- **Búsqueda web, páginas web, datos de bolsa y vídeos**: la búsqueda, la dirección o el nombre de la empresa va al sitio que responde.
- **Bot de Telegram**: tus mensajes y las respuestas pasan por Telegram.
- **Servidores MCP**: lo que envíe cada uno de los que configures.

## Skills

Una skill es una carpeta con un archivo `SKILL.md`:

```markdown
---
name: ficha-de-investigacion
description: Investiga un tema en la web y guarda una nota Markdown estructurada. Úsala cuando el usuario pida investigar o documentar algo.
---

1. Busca en la web con varias formulaciones…
2. …
```

Al prompt de sistema solo se añaden el nombre y la descripción. El modelo llama a `load_skill` para leer las instrucciones cuando una tarea encaja, a `read_skill_file` para leer otros archivos de la carpeta (plantillas, ejemplos) y a `create_skill` cuando le pides que guarde una forma de trabajar. Se gestionan desde **Skills** en la barra lateral o editando las carpetas directamente. La primera vez se copia una skill de ejemplo.

## Añadir un idioma

1. Copia `web/lang/en.json` como `web/lang/<código>.json` (por ejemplo `fr.json`).
2. Traduce los valores (sin tocar las claves ni los `{marcadores}`) y pon en `"_name"` el nombre del idioma en ese idioma.
3. Reinicia la app y elígelo en **Ajustes → Idioma**. Lo que falte se muestra en inglés.

Se agradecen pull requests con idiomas nuevos.

## Seguridad

- El servidor local solo escucha en `127.0.0.1` y exige un token aleatorio creado en cada arranque, así que otras páginas web no pueden usarlo.
- Las herramientas de archivos del modelo están limitadas a la carpeta de trabajo; lo borrado va a la Papelera.
- Las API keys de la nube solo se guardan en `config.json` (legible solo por tu usuario) y nunca se envían a la interfaz.
- El navegador lateral guarda las sesiones que inicies en él. El modelo puede leer la página que tengas abierta y abrir otras, así que no inicies sesión ahí en sitios delicados (banco, correo).
- `stock_quote`, `stock_history`, `company_financials` y `earnings_card` envían el nombre del índice o la empresa a Yahoo Finanzas; `earnings_card` también pide al servicio de iconos de Google el icono de la web de la empresa.
- `video_search`, `video_download` y `video_transcript` preguntan a YouTube (o a la web del vídeo) con yt-dlp; descarga solo lo que puedas descargar. Transcribir audio se hace en este Mac; la primera vez se descarga el modelo de Hugging Face.
- **EmbeddingGemma 2 como modelo de decisión**: elígelo en la lista de modelos para ordenar fotos por actividad, tema principal o expresión sin entrenar nada (las opciones se escriben como descripciones cortas en inglés).
- Con el ayudante de Fotos, `decide` solo lee tu fototeca cuando le pides clasificar fotos (macOS pide permiso una vez). Las fotos van, reducidas, a tu propio servidor oMLX. `photos_album` añade fotos a un álbum solo cuando lo pides; nunca borra nada.
- Los archivos de la carpeta que se abren en el navegador lateral los sirve el servidor local con una clave aleatoria para esa carpeta (nunca con el token de la app); las páginas que escribe el modelo pueden ejecutar scripts ahí como cualquier página web.
- El texto de páginas web y archivos se pasa al modelo como datos; aun así, revisa lo que hacen los agentes con tus archivos.

## Cambios

Mira [CHANGELOG.md](CHANGELOG.md) y las [versiones publicadas](https://github.com/Z3NN-AI/agents-workbench/releases). Para actualizar, pega otra vez la línea de instalación (o `git pull && ./install.sh` si la instalaste desde el código), cierra la app (⌘Q) y ábrela de nuevo.

## Licencia

[GNU AGPL-3.0](LICENSE). Usa PyMuPDF (AGPL-3.0) para la traducción de documentos. Los componentes de terceros están en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
