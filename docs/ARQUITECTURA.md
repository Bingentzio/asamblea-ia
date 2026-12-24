# Cómo funciona la asamblea y cómo está hecha la app

Para el detalle técnico de cada llamada (la orden, los tokens y la caché), ver [CLAUDE_CODE.md](CLAUDE_CODE.md).

Documento esquemático. El detalle de cada regla está en el [README](../README.md).

## 1. La idea en una línea

Varios participantes con encargos distintos ponen a prueba una decisión, un código o una idea, y dejan un acta. La app prepara la decisión; quien decide es la persona.

## 2. Una asamblea, paso a paso

```mermaid
flowchart TD
    A[Convocar<br/>pregunta, orden del día, ponentes] --> B{¿Lectura a fondo?}
    B -- Sí, por defecto --> C[Lectura a fondo<br/>1 llamada: hallazgos, propuesta y plan]
    C --> D{La persona decide}
    D -- Se queda con la lectura --> M1[Acta sin debate<br/>0 llamadas más]
    D -- La lleva a la asamblea --> R
    B -- No --> E[Informes previos<br/>1 llamada por ponente, a ciegas]
    E --> F[Secretaria<br/>1 llamada: lista de hallazgos y propuesta]
    F --> R[Rondas<br/>1 llamada por ponente y ronda]
    R --> P{Entre rondas}
    P -- Pedir la palabra / continuar --> R
    P -- Levantar la sesión --> V
    R --> V[Última ronda, a ciegas<br/>postura final y voto]
    V --> S[Secretaria<br/>1 llamada: redacta el acta]
    S --> M2[Acta en borrador]
    M1 --> Z[La persona vota, decide y aprueba]
    M2 --> Z
    Z --> L[Libro de actas<br/>tareas y revisión de decisiones]
```

### Quién hace cada cosa

| Paso | Con IA | Sin IA (reglas en Python) |
|---|---|---|
| Convocar | — | Lee las carpetas, clasifica los ficheros, avisa del quórum y estima las llamadas |
| Lectura a fondo | 1 llamada con el modelo de la conexión | Comprueba sus citas y suma las horas del plan |
| Informes previos | 1 llamada por ponente | Comprueba las citas |
| Hallazgos y propuesta | 1 llamada de la secretaria | — |
| Rondas | 1 llamada por ponente y ronda | Turnos, enmiendas que entran o quedan fuera, cierre anticipado |
| Votación | Dentro de la última ronda | Recuento; objeción con pruebas |
| Acta | 1 llamada de la secretaria | Resultado, veredicto, «Conviene que lo mires tú», horas, qué aportó cada ponente, formato |

### Llamadas con 5 ponentes y 2 rondas

| Camino | Llamadas |
|---|---|
| Lectura a fondo y te quedas con ella | 1 |
| Lectura a fondo y asamblea | 12 (1 + 10 + 1) |
| Informes previos y asamblea | 17 (5 + 1 + 10 + 1) |

### Qué se debate en una ronda

```mermaid
flowchart LR
    H[Lista de hallazgos<br/>cada cosa, una vez] --> T[Ponente]
    PR[Propuesta sobre la mesa<br/>con sus enmiendas] --> T
    T --> H2[Comprueba, matiza o rebate hallazgos<br/>comprobar exige cita]
    T --> N[Añade un hallazgo nuevo]
    T --> ST[Apoya, matiza o rebate la propuesta]
    T --> EN[Presenta una enmienda<br/>con el trabajo que añade]
    EN --> MOD{Moderador, sin IA}
    MOD -- menos oposición que apoyo --> IN[Entra en el texto]
    MOD -- tanta oposición como apoyo --> OUT[Queda como alternativa en el acta]
```

### Estados de una revisión

```mermaid
stateDiagram-v2
    [*] --> convened: convocar
    convened --> running
    running --> awaiting_person: tras la lectura o entre rondas
    awaiting_person --> running: continuar o levantar la sesión
    awaiting_person --> minutes_draft: quedarse con la lectura
    running --> interrupted: tope, error, cierre o botón «Parar»
    interrupted --> running: reanudar, sin repetir lo hecho
    running --> minutes_draft: acta redactada
    minutes_draft --> approved: la persona aprueba
    approved --> [*]
```

Cada llamada se guarda en cuanto vuelve. Por eso una revisión que se corta se reanuda donde estaba: el motor lee de la base de datos qué falta y solo hace eso.

## 3. La arquitectura

```mermaid
flowchart TB
    subgraph Navegador
        UI[Pantallas en JavaScript<br/>sin frameworks, sin HTML de los modelos]
    end
    subgraph Web["web/ (FastAPI, solo en 127.0.0.1)"]
        SEC[security.py<br/>Host, origen, cabeceras]
        RT[routes/<br/>la API]
        JOBS[jobs.py<br/>una revisión a la vez, en segundo plano]
        EV[events.py<br/>SSE: el debate en directo]
    end
    subgraph Motor["engine/ (no depende de la web)"]
        REV[reviews.py<br/>convocar y acciones de la persona]
        RUN[runner.py<br/>el orden de los pasos]
        MOD[moderator.py, citations.py, effort.py<br/>reglas sin IA]
        PRM[prompts.py, schemas.py<br/>qué se pide y qué forma tiene la respuesta]
        STO[store.py<br/>guarda lo que pasa]
        STA[state.py<br/>lee todo lo que se sabe de una revisión]
        MIN[minutes.py, minutes_markdown.py<br/>el acta]
        CTX[context.py, library.py<br/>lectura segura de carpetas]
        CON[connections/<br/>demo y Claude Code]
    end
    DB[(SQLite<br/>con migraciones)]
    FS[Carpetas del proyecto<br/>y bibliotecas: solo lectura]
    CC[[claude -p<br/>con la sesión de la persona]]

    UI -- fetch --> SEC --> RT
    UI -- EventSource --> EV
    RT --> REV
    RT --> JOBS --> RUN
    RUN --> PRM --> CON --> CC
    RUN --> MOD
    RUN --> STO --> DB
    RUN --> STA --> DB
    RUN --> MIN --> DB
    RUN -. eventos .-> EV
    REV --> CTX --> FS
    REV --> DB
```

### Las tres capas

| Capa | Dónde | Qué hace | Qué no hace |
|---|---|---|---|
| Pantalla | `web/static/js/` | Dibuja el estado y envía lo que hace la persona | No decide nada del debate |
| Web | `web/` | API, seguridad, trabajos en segundo plano y eventos | No contiene reglas: solo llama al motor |
| Motor | `engine/` | Todo lo demás; se puede usar desde la terminal u otro programa | No sabe nada de HTTP |

### Cómo se reparte el motor

| Papel | Módulos | Patrón |
|---|---|---|
| Decide el siguiente paso | `runner.py` | Orquestador: lee el estado, hace un paso, guarda, repite |
| Reglas del debate | `moderator.py`, `citations.py`, `effort.py` | Funciones puras, sin IA ni base de datos |
| Habla con el modelo | `prompts.py`, `schemas.py`, `connections/` | Una interfaz común y un adaptador por proveedor |
| Guarda | `store.py`, `reviews.py`, `minutes.py` | Repositorio: nadie más escribe el debate |
| Lee | `state.py` | Una sola foto de la revisión, reconstruida de la base de datos |
| Redacta | `minutes_markdown.py` | De datos a texto, sin IA |

### Una llamada a la IA

```mermaid
sequenceDiagram
    participant R as runner
    participant P as prompts
    participant C as conexión (Claude Code)
    participant M as claude -p
    participant S as store
    R->>P: petición para este ponente y ronda
    P-->>R: parte común + parte propia + forma del JSON
    R->>C: complete(petición)
    C->>M: carpeta temporal con copia de los ficheros,<br/>solo lectura, sin secretos
    Note over C,M: La parte común viaja con el prompt del sistema:<br/>se guarda en caché entre ponentes del mismo modelo
    M-->>C: respuesta y tokens usados
    C-->>R: resultado
    R->>S: registra la llamada (cuenta para el tope)
    R->>R: lee el JSON y, si no se puede, lo pide una vez más
    R->>S: guarda intervención, posturas, citas, enmiendas, votos
    R->>R: comprueba las citas, sin IA
```

### Los datos

```mermaid
erDiagram
    WORKSPACE ||--o{ PROJECT : tiene
    WORKSPACE ||--o{ CONNECTION : tiene
    WORKSPACE ||--o{ LIBRARY : tiene
    PROJECT ||--o{ REVIEW : tiene
    PROJECT }o--o{ LIBRARY : usa
    REVIEW ||--|{ AGENDA_ITEM : "orden del día"
    REVIEW ||--o{ REVIEW_SPEAKER : ponentes
    REVIEW ||--o{ REVIEW_FILE : "lo que se envió"
    REVIEW ||--o{ CALL_LOG : llamadas
    REVIEW ||--o{ STATEMENT : intervenciones
    REVIEW ||--o{ FINDING : hallazgos
    REVIEW ||--o| MINUTES : acta
    REVIEW ||--o{ TASK : tareas
    AGENDA_ITEM ||--o{ PROPOSAL_VERSION : "texto que se debate"
    AGENDA_ITEM ||--o{ VOTE : votos
    STATEMENT ||--o{ STANCE : posturas
    STANCE ||--o{ EVIDENCE : citas
    STANCE ||--o| AMENDMENT : enmienda
    PROFILE ||--o{ REVIEW_SPEAKER : "copia de la ficha"
```

- **Cada revisión guarda lo que envió:** los ficheros y los fragmentos de ese día. El acta sigue siendo comprobable aunque el código cambie después.
- **La ficha se copia al convocar:** cambiar una ficha no altera las asambleas ya hechas.
- **Un acta aprobada no cambia:** las tareas hechas y cómo salió la decisión se guardan aparte.

## 4. Seguridad, en un vistazo

| Riesgo | Cómo se evita |
|---|---|
| Que el modelo cambie o ejecute algo | Solo tiene Read, Grep y Glob, sobre una copia temporal de lo enviado |
| Que se lean secretos | Se excluyen por nombre, por carpeta y por contenido (claves privadas y tokens reconocibles), también en las bibliotecas. La app nombra los ficheros que deja fuera |
| Que un fichero dé órdenes al modelo | Todos los prompts dicen que el material son datos, no instrucciones |
| Que la respuesta del modelo ejecute algo en la página | Se muestra siempre como texto |
| Que otra web use la API | Se comprueban Host y origen, y la app no se puede incrustar en un marco |
| Que una asamblea gaste sin fin | Tope de llamadas, que la detiene, y botón «Parar» |
| Que otro usuario del equipo lea los datos | La base de datos y las copias de seguridad se crean legibles solo por su dueño |
| Que lo borrado siga en el fichero | Lo que se borra se sobrescribe en la base de datos (`secure_delete`) |
| Abrir datos de una versión más nueva | La app los rechaza con un aviso, igual que una copia de seguridad más nueva |
| Credenciales | La app no pide ni guarda las de Claude: usa la sesión del programa oficial |

## 5. Dónde se gasta

Medido con asambleas reales de cuatro ponentes y dos rondas:

- **Lo que más pesa son las rondas:** cada ponente lee el estado del debate y razona antes de responder. Solo una parte pequeña de lo que escribe es la respuesta visible.
- **La lectura a fondo es barata:** una llamada, y a menudo basta.
- **La caché ayuda en la votación:** quien habla después de otro con su mismo modelo lee de la caché lo que tienen en común.
