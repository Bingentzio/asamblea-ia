# Asamblea

Plantea una decisión, un código o una idea y deja que varios participantes con perfiles distintos la debatan. Al final tienes conclusiones por escrito. La decisión sigue siendo tuya.

> **En desarrollo.** Este documento describe lo que se está construyendo. Todavía no hay una versión para instalar.

## Qué funciona ya

- La base de datos local, que se crea y se actualiza sola al arrancar.
- El catálogo de 21 fichas de serie y sus etiquetas. Las fichas de serie no se editan: se duplican, y la copia es tuya.
- Los paquetes de fichas por proyecto (almacén, juegos): una ficha de un paquete solo aparece en los proyectos que lo activan.
- La conexión demo, con respuestas de ejemplo, sin cuenta ni gasto.
- Una API local de consulta. Todavía no hay interfaz ni debates.

## Instalar y arrancar

Hace falta Python 3.11 o superior. En la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate
pip install -e ".[dev]"
asamblea
```

La app escucha en `http://127.0.0.1:8000`. Los datos se guardan en la carpeta de datos de tu usuario, o en la que indiques con `--data-dir` o con la variable `ASAMBLEA_DATA_DIR`.

Para pasar las pruebas: `pytest`.

En Debian y Ubuntu, si `python3 -m venv` falla, instala antes el paquete `python3-venv`.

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

Las bibliotecas aceptan Markdown y texto. Puedes subir ficheros o enlazar una carpeta, por ejemplo una bóveda de Obsidian. Para convertir un Word o un PDF sencillo:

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
