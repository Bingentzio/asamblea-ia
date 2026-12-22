# Asamblea

Plantea una decisión, un código o una idea y deja que varios participantes con perfiles distintos la debatan. Al final tienes conclusiones por escrito. La decisión sigue siendo tuya.

> **En desarrollo.** Este documento describe lo que se está construyendo. Todavía no hay una versión para instalar.

## Qué funciona ya

- La base de datos local, que se crea y se actualiza sola al arrancar.
- El catálogo de 21 fichas de serie y sus etiquetas. Las fichas de serie no se editan: se duplican, y la copia es tuya.
- Los paquetes de fichas por proyecto (almacén, juegos): una ficha de un paquete solo aparece en los proyectos que lo activan.
- **El motor completo de una revisión, de momento solo con la conexión demo y desde la terminal:**
  - Convocatoria con orden del día (de uno a tres puntos), ponentes (de 2 a 8), estimación de llamadas y aviso de quórum si falta un punto de vista.
  - Informes previos a ciegas, primera propuesta, rondas con turnos y enmiendas, votación consultiva y acta en borrador con formato de ADR.
  - Comprobación de citas sin IA: comprobada, encontrada en otro lugar, no encontrada o suposición.
  - Una objeción con una cita comprobada que nadie responde deja el punto como desacuerdo, aunque gane la votación.
  - Pausa entre rondas para pedir la palabra, seguir o levantar la sesión, y tope de llamadas por revisión.
  - Si una revisión se corta, se reanuda sin repetir lo hecho.
  - Tu voto se muestra aparte y nunca se suma al de los ponentes. Un acta aprobada ya no cambia.
  - Exportación del registro completo en JSONL.
- La app solo lee las carpetas del proyecto: no sale de ellas, no sigue enlaces simbólicos y no lee ficheros con secretos (`.env`, claves, certificados).
- La conexión demo, con respuestas de ejemplo marcadas como `[Demo]`, sin cuenta ni gasto.
- Una API local de consulta. Todavía no hay interfaz.

## Instalar y arrancar

Hace falta Python 3.11 o superior. En la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate
pip install -e ".[dev]"
asamblea
```

La app escucha en `http://127.0.0.1:8000`. Los datos se guardan en la carpeta de datos de tu usuario, o en la que indiques con `--data-dir` o con la variable `ASAMBLEA_DATA_DIR`.

Para ver una revisión completa con la conexión demo, sin guardar nada:

```bash
asamblea demo                      # sobre un proyecto de ejemplo inventado
asamblea demo --folder ruta/a/tu/código --question "¿Está bien resuelto el login?"
```

Para pasar las pruebas: `pytest`. Para revisar el estilo: `ruff check src tests`.

En Debian y Ubuntu, si `python3 -m venv` falla, instala antes el paquete `python3-venv`.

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
| `context.py` | Lectura segura de las carpetas del proyecto |
| `state.py` | Todo lo que se sabe de una revisión, leído de la base de datos |
| `connections/` | Conexiones con la IA; de momento, la demo |
| `profiles.py`, `tags.py`, `workspaces.py` | Fichas, etiquetas, espacios y proyectos |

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
| API de Claude u OpenAI | Una clave de API | Por uso |
| Claude Code | Claude Code instalado y tu propia sesión iniciada | Límites de tu plan |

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

Después se indica la carpeta en la pantalla de conexiones. La app no ve ni guarda tu contraseña ni tus tokens.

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
