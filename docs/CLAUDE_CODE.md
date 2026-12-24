# Cómo usa la app Claude Code, por dentro

Documento técnico. Explica qué pasa exactamente cada vez que un participante «habla», cómo se cuentan los tokens, cómo funciona la caché y qué decisiones técnicas se tomaron y por qué. Para la visión general, ver [ARQUITECTURA.md](ARQUITECTURA.md).

Todo el código de este documento está en `src/asamblea/engine/connections/claude_code.py`, salvo que se diga otra cosa. Las cifras son medidas con asambleas reales en diciembre de 2026, con Claude Code 2.1.355 y 2.1.356.

## 1. La idea: Claude Code como un programa que se ejecuta y termina

La app no habla con la API de Anthropic. Ejecuta el programa `claude`, que ya tienes instalado y con tu sesión iniciada, en modo no interactivo:

```
claude -p   ← "print": lee una pregunta, responde y termina
```

Cada intervención de un ponente, cada informe, la lectura a fondo y el acta son **un proceso `claude -p` distinto**, que nace, responde y muere. No hay conversación que continúe: el siguiente proceso no recuerda nada del anterior. Toda la memoria del debate la lleva la app en SQLite y la vuelve a escribir en cada prompt.

```mermaid
sequenceDiagram
    participant A as App (Python)
    participant T as Carpeta temporal
    participant C as claude -p (proceso)
    participant N as Anthropic
    A->>T: copia de los ficheros + settings.json + system.txt
    A->>C: subprocess.run(orden, stdin = prompt, cwd = carpeta)
    C->>N: petición 1: sistema + herramientas + prompt
    N-->>C: "quiero abrir app.py" (uso de herramienta)
    C->>C: Read app.py, en la carpeta temporal
    C->>N: petición 2: todo lo anterior + contenido de app.py
    N-->>C: respuesta final (JSON del ponente)
    C-->>A: stdout: un JSON con la respuesta y los tokens
    A->>T: borra la carpeta
```

Lo importante del dibujo: **una llamada de la app pueden ser varias peticiones al modelo**. Cada vez que el modelo abre un fichero, Claude Code vuelve a enviar toda la conversación más el resultado. A eso se le llama un turno. Por eso un ponente que abre tres ficheros «lee» mucho más que su prompt.

## 2. La orden exacta

```
claude -p
  --output-format json          # la respuesta sale como un JSON, con los tokens
  --restricted                  # no puede salir de la carpeta de trabajo
  --strict-mcp-config           # no carga ningún servidor MCP de tu configuración
  --tools Read,Grep,Glob        # las únicas herramientas que existen para él
  --no-session-persistence      # no guarda la sesión en disco
  --settings <settings.json>    # permisos: qué tiene denegado
  --system-prompt-file <system.txt>   # sustituye el prompt de sistema de Claude Code
  [--model sonnet]              # el modelo de la ficha, si lo tiene
  [--allowedTools WebSearch,WebFetch] # solo para fichas que buscan en internet
```

El prompt va por la **entrada estándar**, no como argumento: así ningún texto largo pasa por la línea de órdenes (límites de longitud, y en Windows, problemas de comillas).

| Opción | Qué consigue | Qué pasaría sin ella |
|---|---|---|
| `-p` | Responde y termina | Abriría la interfaz interactiva |
| `--output-format json` | Se pueden leer los tokens y los errores | Solo texto: no sabríamos el gasto |
| `--tools Read,Grep,Glob` | No existen Bash, Edit ni Write | Podría ejecutar o modificar |
| `--restricted` | No lee fuera de la carpeta de trabajo | Podría abrir cualquier fichero tuyo |
| `--settings` | Deniega leer `.env`, claves, certificados, y escribir | Dependería de tu configuración personal |
| `--system-prompt-file` | El modelo recibe solo nuestras reglas | Recibiría el prompt de «asistente de programación» de Claude Code, más largo y con otro propósito |
| `--strict-mcp-config` | Ninguna herramienta externa | Cargaría tus MCP (Gmail, etc.) |
| `--no-session-persistence` | No deja rastro en `~/.claude` | Cada llamada dejaría una sesión guardada |

### La versión mínima

Las opciones de la orden se vieron funcionando en Claude Code 2.1.355, y el código lo guarda en `MIN_VERSION`. Al mostrar la cuenta, la app ejecuta `claude --version`: si la instalada es más antigua, la tarjeta de la conexión lo avisa, sin bloquear nada. Si el programa no dice su versión, no hay aviso.

Una prueba opcional (`ASAMBLEA_REAL_CLAUDE=1 pytest tests/test_claude_code_real.py`, que gasta una llamada) comprueba contra el programa real que acepta las opciones, lee su carpeta y no lee un fichero de fuera.

### La carpeta de trabajo

`claude` no se ejecuta en tu proyecto. Para cada llamada, la app crea una carpeta temporal y **copia dentro solo los ficheros que esa ficha puede leer** (según sus «tipos de material»). El proceso arranca ahí (`cwd`) y la carpeta se borra al terminar. Así:

- no puede tocar tu código, ni queriendo;
- no ve ficheros que no se enviaron (los que desmarcaste, los secretos);
- cada ficha ve un conjunto distinto: la de documentación no tiene el código delante.

### El entorno

Antes de lanzar el proceso se quitan tres variables: `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` y `CLAUDE_CODE_OAUTH_TOKEN`. Con `-p`, esas variables tienen prioridad sobre tu suscripción: si las dejáramos, una clave de API que tengas en el entorno pagaría las llamadas sin que lo supieras.

Si la conexión tiene carpeta propia, se pone `CLAUDE_CONFIG_DIR=<carpeta>`: es la forma documentada de tener varias cuentas a la vez. La app solo guarda esa ruta; nunca lee lo que hay dentro.

## 3. Lo que devuelve

Con `--output-format json`, la salida es un único objeto. Lo que la app lee de él:

```json
{
  "type": "result",
  "is_error": false,
  "result": "{ \"items\": [ ... ] }",
  "duration_ms": 15307,
  "usage": {
    "input_tokens": 2,
    "cache_creation_input_tokens": 437,
    "cache_read_input_tokens": 8884,
    "output_tokens": 2092
  },
  "modelUsage": { "claude-sonnet-5-6": { } }
}
```

- `result` es el texto del modelo. Le pedimos JSON, pero llega como texto: a veces envuelto en una valla de Markdown o con una frase delante. `schemas.parse_answer` busca el primer objeto JSON completo y lo valida con Pydantic.
- Si no se puede leer, el motor **pide la respuesta una vez más**, añadiendo al prompt qué falló. Esa segunda llamada cuenta para el tope.
- `is_error` o un código de salida distinto de cero se convierten en `ProviderError` con el mensaje tal cual (límite de uso, sesión caducada, política de la organización).

## 4. Tokens: qué significa cada número

Un token es un trozo de palabra; en español, unas tres letras. El modelo cobra (o descuenta de tu límite) por los que lee y por los que escribe.

| Campo | Qué es | Cuánto pesa |
|---|---|---|
| `input_tokens` | Leídos que no pasan por la caché | Precio normal |
| `cache_creation_input_tokens` | Leídos y además **guardados** en la caché | Algo más que lo normal |
| `cache_read_input_tokens` | Leídos **de** la caché | En torno a una décima parte |
| `output_tokens` | Escritos: la respuesta **y el razonamiento previo** | Varias veces más que leer |

Dos cosas que no son evidentes y que salieron al medir:

1. **Lo escrito es sobre todo razonamiento.** En las intervenciones medidas, la respuesta visible era entre el 9 % y el 38 % de los tokens escritos. El resto es lo que el modelo piensa antes de contestar y las peticiones de abrir ficheros. Por eso recortar el texto de las respuestas ahorró solo un 4 %.

2. **Lo «leído de la caché» incluye las relecturas de los turnos.** Si un ponente abre un fichero, la segunda petición relee toda la conversación, y eso sale de la caché. En una asamblea real, de 130 mil tokens «leídos», 64 mil eran relecturas así.

En el acta y en la sala, la app enseña primero las llamadas y el tiempo, luego los tokens leídos sin caché y los escritos, y aparte lo releído de la caché.

## 5. La caché, y lo que se hizo con ella

### Cómo funciona

El proveedor guarda durante unos minutos el **principio** de lo que se le envía. Si otra petición del mismo modelo empieza exactamente igual, esa parte se lee de la caché. Tres reglas:

- funciona por **prefijo**: en cuanto un carácter difiere, lo que sigue ya no se aprovecha;
- es **por modelo**: lo que guardó una llamada con Sonnet no le sirve a una con Opus;
- hay un **tamaño mínimo**: un prefijo corto no se guarda.

Una petición lleva la definición de las herramientas, el prompt de sistema y los mensajes. Claude Code marca el prompt de sistema como punto de caché, así que lo que va en él se aprovecha entre llamadas y lo que va en el mensaje, no.

### El problema

En la ronda de votación, entre el 79 % y el 97 % del texto que recibe cada ponente es idéntico al del anterior (convocatoria, lectura, hallazgos, propuesta). Pero iba en el mensaje del usuario, mezclado con lo propio de cada ficha, y cada ponente lo pagaba entero.

### El cambio

Cada petición (`CompletionRequest`, en `connections/base.py`) lleva ahora un campo `shared`: el principio del prompt que es igual para todos los ponentes de ese paso. Es siempre un prefijo de `prompt`, así que una conexión que lo ignore no pierde nada.

```mermaid
flowchart LR
    subgraph Antes
        S1[system.txt<br/>reglas comunes] --- U1[stdin<br/>convocatoria + hallazgos + propuesta<br/>+ ficha + instrucciones]
    end
    subgraph Ahora
        S2[system.txt<br/>reglas comunes<br/>+ convocatoria + hallazgos + propuesta] --- U2[stdin<br/>ficha + instrucciones]
    end
```

Cada conexión decide qué hacer con `shared`:

| Conexión | Qué hace |
|---|---|
| Claude Code | Lo escribe en `system.txt`, tras una línea que dice que es material y no instrucciones |
| Demo | Lo ignora: usa `prompt` entero, como antes |
| API (pendiente) | Podrá ponerle una marca de caché explícita |

### Lo medido

Mismo caso, mismos cuatro ponentes, dos rondas:

| Ronda de votación | Tokens nuevos leídos |
|---|---|
| Primer ponente con Sonnet | 10.057 |
| Segundo ponente con Sonnet | 2.911 |
| Tercer ponente con Sonnet | 3.812 |
| Ponente con Haiku | 8.006 (no usó caché) |

- En toda la asamblea, la lectura nueva bajó un 9 %.
- En las rondas intermedias no ayuda: cada ponente ve lo que dijo el anterior, así que el principio ya no es igual.
- El contenido que recibe cada ponente es el mismo; cambia en qué parte de la petición va.

## 6. Decisiones técnicas y por qué

| Decisión | Por qué |
|---|---|
| Un proceso por llamada, sin sesión | Cada ponente parte de cero y solo sabe lo que la app le da: no se contaminan entre sí, y se puede reanudar |
| El estado vive en SQLite, no en el modelo | Una revisión cortada sigue donde estaba; el motor relee el estado antes de cada paso |
| Cada llamada se registra al volver | Cuenta para el tope aunque su respuesta no sirva: reanudar una y otra vez no puede saltárselo |
| Tope en llamadas, no en dinero | Con suscripción no se paga por uso: lo que se puede contar son llamadas |
| Un modelo por ficha (`--model`) | Dos lectores con modelos distintos se equivocan en cosas distintas |
| El nombre del modelo se valida | Viene de una ficha que se puede importar; en Windows la línea de órdenes se interpreta otra vez |
| Lectura a fondo antes de la asamblea | En tres casos de evaluación, una sola llamada encontró lo mismo que la asamblea entera |
| Última ronda a ciegas | Nadie vota siguiendo al primero; de paso, todos reciben lo mismo y la caché funciona |
| Reglas del debate en Python, sin IA | Turnos, enmiendas, citas, horas y recuento son deterministas, gratis y comprobables con pruebas |
| Conexión demo | Todas las pruebas automáticas corren sin gastar una llamada |

### El patrón de las conexiones

El motor no sabe con quién habla. Solo conoce esto (`connections/base.py`):

```python
class Provider(Protocol):
    kind: str
    def complete(self, request: CompletionRequest) -> CompletionResult: ...
```

Añadir un proveedor es escribir una clase con ese método. `ClaudeCodeProvider` lanza un proceso; `DemoProvider` inventa respuestas válidas a partir del estado de la revisión; uno de API haría una petición HTTP. El runner, los prompts y el acta no cambian.

## 7. Pruébalo tú

Con `claude` instalado y la sesión iniciada, en una carpeta vacía:

```bash
mkdir /tmp/prueba && cd /tmp/prueba
echo 'LIMITE = 5' > app.py
echo 'Respondes en una línea.' > sistema.txt

echo '¿Cuánto vale LIMITE en app.py?' | claude -p \
  --output-format json --restricted --strict-mcp-config \
  --tools Read,Grep,Glob --no-session-persistence \
  --system-prompt-file sistema.txt --model haiku
```

Mira en la salida:

- `result`: la respuesta;
- `usage.output_tokens`: bastante más de lo que ocupa la respuesta (el razonamiento y la petición de abrir el fichero);
- `num_turns`, si aparece: más de uno, porque abrió `app.py`.

Para ver la caché, repite la misma orden antes de cinco minutos con un modelo que no sea Haiku y un `sistema.txt` largo (unas mil palabras): en la segunda, `cache_read_input_tokens` será casi todo lo leído y `cache_creation_input_tokens` casi nada.

Para ver una llamada real de la app, cada una queda guardada entera en la tabla `call_log` de la base de datos: el prompt de sistema, el prompt, la respuesta, el modelo y los tokens. Desde la sala se puede descargar el registro completo en JSONL.
