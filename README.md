# Asamblea

Plantea una decisión, un código o una idea y deja que varios participantes con perfiles distintos la debatan. Al final tienes conclusiones por escrito. La decisión sigue siendo tuya.

> **En desarrollo.** Este documento describe lo que se está construyendo. Todavía no hay una versión para instalar.

## Qué funciona ya

- La base de datos local, que se crea y se actualiza sola al arrancar.
- El catálogo de 21 fichas de serie y sus etiquetas. Cada una tiene un nombre de pila inventado, en euskera, y su rol en una o dos palabras (Edurne, Seguridad). Al pasar el ratón por su cara o pulsarla se ve qué es, qué le preocupa y qué revisa. Las fichas de serie no se editan: se duplican, y la copia es tuya.
- Los paquetes de fichas por proyecto (almacén, juegos): una ficha de un paquete solo aparece en los proyectos que lo activan.
- **El motor completo de una revisión, con la conexión demo o con Claude Code:**
  - Convocatoria con orden del día (de uno a tres puntos), ponentes (de 2 a 8), estimación de llamadas y tokens, y aviso de quórum si falta un punto de vista.
  - Informes previos a ciegas, primera propuesta, rondas con turnos y enmiendas, votación consultiva y acta en borrador con formato de ADR.
  - Enmiendas: cada ponente puede apoyar u oponerse a las pendientes. Una enmienda se incorpora si nadie se opone en la ronda siguiente; si no, queda como alternativa en el acta, con quién la apoyaba y quién se opuso. En la última ronda se vota el texto que queda, y el acta indica quién prefería una enmienda que quedó fuera.
  - Los ponentes no repiten lo ya dicho, y la secretaria dice cada cosa una sola vez en el acta.
  - Comprobación de citas sin IA: comprobada, encontrada en otro lugar, no encontrada o suposición.
  - Una objeción con una cita comprobada que nadie responde deja el punto como desacuerdo, aunque gane la votación.
  - Pausa entre rondas para pedir la palabra, seguir o levantar la sesión, y tope de llamadas por revisión. Con Claude Code, si no pones tope, se para un poco por encima de lo previsto.
  - El código va entero solo en los informes previos, hasta 120 KB por defecto (se cambia en las opciones avanzadas). Con Claude Code, lo marcado que no cabe entero va a la carpeta de trabajo y los ponentes lo abren si lo necesitan. En las rondas, cada ponente recibe la lista de ficheros y los fragmentos citados en el debate, y puede abrir los ficheros si los necesita. Lo que es igual para todos va al principio de cada prompt, para que el proveedor pueda reutilizarlo de su caché.
  - Si una revisión se corta, se reanuda sin repetir lo hecho.
  - El gasto de cada revisión (llamadas, tokens leídos y escritos, tiempo y modelo) se ve en la sala y en el acta.
  - Tu voto se muestra aparte y nunca se suma al de los ponentes. Un acta aprobada ya no cambia y recibe el siguiente número del libro de actas de su proyecto (Acta n.º 1, n.º 2…), que no se reutiliza nunca.
  - Exportación del registro completo en JSONL.
- La app solo lee las carpetas del proyecto: no sale de ellas, no sigue enlaces simbólicos y no lee ficheros con secretos (`.env`, claves, certificados).
- La conexión demo, con respuestas de ejemplo marcadas como `[Demo]`, sin cuenta ni gasto.
- La conexión con Claude Code, con tu propia sesión. Ver [Conectar la IA](#conectar-la-ia).
- **La interfaz web, en el navegador:**
  - La primera vez se abre un proyecto de ejemplo inventado. Puedes crear proyectos y editar su contexto, prioridades, carpetas, ficheros que no se envían y paquetes de fichas.
  - En el proyecto, «¿Qué llevas a la asamblea?»: tipo de revisión, con una línea que dice cuándo elegir cada uno (validar una decisión ya tomada, revisar el código tal como está, proponer cambios o valorar una idea que aún no existe; en una idea no se vota un sí o un no, sino la prueba más barata para comprobar lo más dudoso), pregunta, orden del día (al validar, cada decisión se escribe como afirmación y se avisa si parece una pregunta), ponentes elegidos del catálogo, aviso de quórum, ficheros que se van a enviar, en árbol de carpetas (una carpeta marca o desmarca todo lo que tiene dentro), con búsqueda, «Todo» y «Nada»; si las carpetas no caben enteras, se empieza sin nada marcado para que elijas, conexión con la cuenta que se va a usar, estimación de llamadas y tokens, y opciones plegadas (rondas, pausa, tope, código enviado entero y modo rápido). Al lado, las últimas asambleas del proyecto, una por línea, y todas las demás en una lista con buscador.
  - Conexiones: añadir Claude Code con su modelo y, si quieres, la carpeta de su sesión; ver con qué cuenta está iniciada, el comando para iniciar sesión y un botón «Probar».
  - La sala, en directo: fases, orden del día y propuesta, con las enmiendas incorporadas subrayadas y las pendientes en su sitio (tachado el texto que cambian). Asientos en semicírculo y atril, donde quien acaba de hablar se queda mientras el siguiente prepara su turno; una flecha señala a quién apoya, matiza o rebate. La secretaria se ilumina en la mesa al redactar, tu asiento cuando tienes la palabra, y al votar cada ponente levanta la mano y el centro muestra el resultado. Las intervenciones, plegadas por ronda, con su postura y sus citas comprobadas.
  - Entre rondas tienes la palabra: añadir un dato o una corrección, seguir o levantar la sesión. Si la revisión se detiene, se reanuda con un botón.
  - El acta: resultado primero, con la propuesta final de cada punto y el gasto; después acuerdos, tareas, votación, desacuerdos y las enmiendas que quedaron fuera, plegadas. Tu voto aparte, tu decisión con su motivo, corrección del borrador y aprobación. Se descarga en Markdown, y el registro completo en JSONL.
  - Mapa del debate: las caras de los ponentes alrededor de la propuesta, con una flecha por cada «apoya», «matiza» o «rebate» a quién (línea continua, a rayas o a puntos, y más gruesa cuanto más se repite). Al pulsar una flecha o una cara se lee lo que se dijo. Se filtra por punto y por ronda, las caras se arrastran, el mapa se mueve y se amplía, y crece en directo mientras se debate. Se abre desde la sala y desde el acta.
  - Archivar y borrar. Archivar un proyecto o una asamblea solo la saca de las listas: se guarda todo y se recupera con un botón. Una asamblea sin acta aprobada (una prueba, una detenida, un borrador) se puede borrar. Un acta aprobada no se borra nunca sola: solo al borrar su proyecto entero, que pide escribir su nombre. Tus carpetas no se tocan en ningún caso.
  - Modo claro y oscuro: se elige al pie del menú (Auto, Claro u Oscuro); «Auto» sigue al sistema y la elección se recuerda en el navegador. Versión para pantallas estrechas, con un selector de proyecto en la cabecera.
  - Cada participante tiene una cara de estilo cómic, dibujada en el navegador a partir de su semilla, sin IA ni conexión. Su expresión cambia según apoye, matice o rebata. La cara no se envía al modelo.

## Instalar y arrancar

Hace falta Python 3.11 o superior.

### Para usarla

Con [pipx](https://pipx.pypa.io/), que instala la app en un entorno propio y deja el comando `asamblea` disponible en cualquier terminal:

```bash
pipx install ruta/a/asamblea-ia        # la carpeta del proyecto
asamblea
```

En Debian y Ubuntu, pipx se instala con `sudo apt install pipx` y, la primera vez, `pipx ensurepath` (después, abre una terminal nueva).

Al arrancar se abre la app en el navegador, en `http://127.0.0.1:8000`. Para que no se abra: `asamblea --no-browser`. Para pararla: Ctrl+C. Las opciones van antes de la orden: `asamblea --port 8001 serve`. Con la conexión demo, cada respuesta tarda un poco a propósito, para que se pueda seguir el debate.

Para actualizarla después de traer cambios del repositorio: `pipx install --force ruta/a/asamblea-ia`.

Los datos se guardan en la carpeta de datos de tu usuario, o en la que indiques con `--data-dir` o con la variable `ASAMBLEA_DATA_DIR`. Solo puede haber una Asamblea abierta por carpeta de datos.

### Para desarrollarla

En la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate
pip install -e ".[dev]"
asamblea
```

`source .venv/bin/activate` hace que `python`, `pip` y `asamblea` sean los de `.venv` en esa terminal. Sin activarlo también funciona con la ruta completa: `.venv/bin/asamblea`. En Debian y Ubuntu, si `python3 -m venv` falla, instala antes el paquete `python3-venv`.

Si prefieres tener el comando `asamblea` en cualquier terminal mientras desarrollas, `pipx install -e .` la instala en modo editable: cada cambio en el código se nota al volver a arrancarla, sin reinstalar.

Para ver una revisión completa con la conexión demo, sin guardar nada:

```bash
asamblea demo                      # sobre un proyecto de ejemplo inventado
asamblea demo --folder ruta/a/tu/código --question "¿Está bien resuelto el login?"
```

Para pasar las pruebas: `pytest`. Para revisar el estilo: `ruff check src tests`.

Las pruebas en el navegador (`tests/browser/`) abren la app de verdad en un Chromium sin ventana: convocan, siguen el debate, piden la palabra y aprueban el acta. Se saltan si no está instalado Playwright. Para activarlas:

```bash
pip install -e ".[dev,browser]"
python -m playwright install chromium
```

## Comprobar si merece la pena

Antes de seguir construyendo, conviene pasarle 3 o 4 decisiones antiguas de
resultado conocido, sin contarle el final, y comparar con un solo modelo y un
buen prompt. En [`docs/evaluation/`](docs/evaluation/) están la
[plantilla](docs/evaluation/template.md) para anotar cada caso y el
[prompt de referencia](docs/evaluation/baseline-prompt.md). Las fichas
rellenas van en `private/`, que no se sube al repositorio.

## Cómo está organizado el código

El motor (`src/asamblea/engine/`) no depende de la web: se puede usar desde la terminal o desde otro programa. `engine/demo_review.py` es un ejemplo corto de cómo hacerlo.

| Módulo | Qué hace |
|---|---|
| `reviews.py` | Convocar una revisión y lo que hace la persona mientras dura |
| `runner.py` | Ejecuta la revisión paso a paso y la reanuda si se corta |
| `moderator.py` | Reglas sin IA: turnos, enmiendas, recuento y objeciones |
| `citations.py` | Comprobación de citas sin IA |
| `prompts.py` y `schemas.py` | Qué se pide al modelo y qué forma tiene la respuesta |
| `minutes.py` | Acta: borrador, decisión y aprobación |
| `spending.py` | Lo que gastó una revisión, leído del registro de llamadas |
| `context.py` | Lectura segura de las carpetas del proyecto |
| `state.py` | Todo lo que se sabe de una revisión, leído de la base de datos |
| `connections/` | Conexiones con la IA: la demo y Claude Code |
| `profiles.py`, `tags.py`, `workspaces.py` | Fichas, etiquetas, espacios y proyectos |

La web (`src/asamblea/web/`) solo llama al motor:

| Módulo | Qué hace |
|---|---|
| `app.py` | Junta las rutas, los trabajos en segundo plano y la página |
| `routes/` | La API: catálogo, proyectos y revisiones |
| `jobs.py` | Ejecuta cada revisión en segundo plano, una sola vez a la vez |
| `events.py` | Pasa lo que ocurre en la revisión a las páginas que la siguen en directo (SSE) |
| `views.py` | Lo que la página necesita para dibujar una revisión |
| `security.py` | Solo atiende en este equipo y exige una cabecera propia en lo que cambia datos |
| `static/` | La página: HTML, CSS y JavaScript sin compilar |

En `static/js/`, cada pantalla es una carpeta o un fichero, con una pieza por parte de la pantalla: `views/project/` (convocar), `views/connections.js`, `views/room/` (la sala: fases, orden del día, asientos y atril, tu turno, intervenciones), `views/map/` (el mapa del debate: `links.js` saca quién responde a quién y `graph.js` lo dibuja) y `views/minutes/` (el acta). `dom.js` construye la página sin `innerHTML`, así que el texto de los modelos se muestra siempre como texto, y `screen.js` hace que una pantalla deje de dibujarse cuando sales de ella.

Los textos de la interfaz están en `src/asamblea/texts/es.yaml` y las fichas de serie en `src/asamblea/profiles/`.

## Qué hará

- **Cuatro tipos de revisión:** validar una decisión, revisar código, proponer cambios y valorar una idea.
- **Participantes a tu medida:** un catálogo de fichas con etiquetas, que puedes ampliar a mano.
- **Como una asamblea:** orden del día, informes previos, turnos de palabra, propuesta con enmiendas, votación y acta.
- **Votación consultiva:** orienta, pero no decide. Una objeción con pruebas pesa más que varios votos.
- **Ponentes y asistentes:** unos pocos debaten y muchos más pueden escuchar y votar sin disparar el gasto.
- **Argumentos con respaldo:** se distingue lo que viene del código, de tus documentos, de tus datos o de una suposición. Las citas se comprueban sin IA.
- **Acta y libro de actas:** acuerdos, opiniones particulares, tareas con fecha y qué falta por comprobar, en Markdown con formato de ADR.
- **Bibliotecas de documentos:** reúnes Markdown por temas y eliges qué usa cada proyecto.
- **Todo por proyectos:** contexto, documentos, histórico y decisiones.

La app se ejecuta en tu equipo y solo lee tu código. Lo que leen los participantes se envía al proveedor de IA que elijas.

## Conectar la IA

| Conexión | Qué necesitas | Cómo se paga |
|---|---|---|
| Demo | Nada | Gratis |
| Claude Code | Claude Code instalado y tu propia sesión iniciada | Límites de tu plan |
| API de Claude u OpenAI (más adelante) | Una clave de API | Por uso |

### Claude Code

1. Instala Claude Code e inicia sesión en tu terminal con `claude auth login`.
2. En la app, abre **Conexiones** y añade una de Claude Code. Elige el modelo o deja el que elija Claude Code.
3. Pulsa **Probar**: hace una llamada pequeña. La tarjeta muestra con qué cuenta y organización está iniciada.
4. En el proyecto, elige la conexión junto al botón de convocar. Ahí se ve también la cuenta que se va a usar.

Cada llamada ejecuta el programa oficial, `claude -p`, en solo lectura:

- Trabaja en una carpeta temporal con una copia de los ficheros que se envían, nunca en la carpeta del proyecto. Se borra al terminar la llamada.
- Solo tiene las herramientas Read, Grep y Glob, en modo `--restricted`: no puede ejecutar nada ni salir de esa carpeta. Además tiene prohibido abrir ficheros con secretos y escribir.
- Se quitan del entorno `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` y `CLAUDE_CODE_OAUTH_TOKEN`, para que se use tu suscripción.
- Los errores (límite de uso, sesión caducada, política de la organización) se muestran tal cual. La revisión se detiene y se puede reanudar después.

Con suscripción no se paga por llamada, pero se gasta el límite de uso. Como orientación, medida con Haiku sobre el proyecto de ejemplo: 3 ponentes y 1 ronda son 8 llamadas y unos 90.000 tokens. Cada llamada de Claude Code añade por su cuenta unos 3.500 tokens (sus herramientas e instrucciones), que suelen salir de su caché. Una revisión real con Opus, 7 ponentes y 2 rondas fueron 23 llamadas y unos 530.000 tokens leídos: lo que más gasta son las intervenciones, porque cada una lee todo el debate. Para gastar menos: menos ponentes, el modo rápido, un modelo económico y desmarcar los ficheros que no vengan a cuento.

### Claude Code con varias cuentas

Cada cuenta usa su propia carpeta. En Linux y macOS:

```bash
CLAUDE_CONFIG_DIR=~/.claude-personal claude auth login
CLAUDE_CONFIG_DIR=~/.claude-trabajo claude auth login
```

En Windows, con PowerShell:

```powershell
$env:CLAUDE_CONFIG_DIR = "$HOME\.claude-trabajo"
claude auth login
```

Después se indica la carpeta al añadir la conexión. La pantalla de conexiones muestra el comando exacto para copiarlo. La app no ve ni guarda tu contraseña ni tus tokens: solo guarda la ruta de la carpeta.

Si la cuenta es de tu empresa, confirma antes que puedes usarla con esta herramienta y con ese código.

## Preparar documentos

Las bibliotecas aceptan Markdown y texto. Se enlazan carpetas de tu equipo, por ejemplo una bóveda de Obsidian: la app las lee, no copia los documentos y detecta sola los cambios. Para convertir un Word o un PDF sencillo:

```bash
pip install "markitdown[all]"
markitdown manual.docx -o manual.md
```

Para PDF con tablas complejas o escaneados:

```bash
pip install docling
docling manual.pdf --to md
```

Revisa siempre el resultado, sobre todo las tablas.

Un documento funciona mejor si tiene títulos claros, un tema por apartado, fecha y los diagramas explicados con texto.

## Usarla en un servidor

Por seguridad, solo acepta conexiones de la propia máquina. Para abrirla desde otro equipo, crea un túnel:

```bash
ssh -L 8000:localhost:8000 usuario@servidor
```

Y entra en `http://localhost:8000`.

## Lo que no hace

- No predice el futuro ni garantiza que una conclusión sea correcta.
- El acuerdo entre participantes no es una encuesta: todos pueden compartir el mismo modelo.
- No modifica ni ejecuta tu código.

## Licencia

MIT.

Las fuentes Figtree y Bricolage Grotesque van incluidas para que la app funcione sin conexión. Tienen licencia SIL Open Font License 1.1 (`src/asamblea/web/static/fonts/`).
