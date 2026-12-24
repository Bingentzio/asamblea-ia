# Asamblea (nombre provisional)

Aplicación web local en la que varios participantes con perfiles distintos analizan una decisión, un código o una idea, debaten y dejan conclusiones por escrito. Inspirada en la idea de MiroFish, a pequeña escala y centrada en software.

La app prepara la decisión. Quien decide es la persona.

El tono es el de una asamblea: todos hablan en igualdad, cada uno tiene su turno y lo que cuenta es el argumento, no el cargo. La votación es consultiva: quien decide es la persona. Usar ese vocabulario en la interfaz: convocar, informes previos, propuesta, enmienda, votación, ponente, asistente, opinión particular, libro de actas, participantes, pedir la palabra, turno, atril, orden del día, levantar la sesión, moderador, acuerdos y acta. En los conceptos de este documento, una asamblea es una "revisión"; en el código, `review`.

## Reglas del proyecto

- Proyecto personal, open source y reutilizable. No incluir nombres, datos ni ejemplos de ninguna empresa real.
- Licencia MIT. Escribir desde cero: no copiar código de MiroFish (AGPL-3.0).
- Código en inglés: nombres de ficheros, carpetas, variables, funciones, clases, tablas, campos, rutas de la API, comentarios y tests. Ver el glosario.
- Interfaz y documentación en español. Textos de la interfaz en un único fichero, para poder traducirla.
- La app solo lee el código analizado. Nunca lo modifica ni ejecuta.
- Repositorio principal en GitHub, privado hasta que esté presentable. Gitea queda como copia de seguridad (mirror desde GitHub).
- Las fichas y documentos privados van aparte, nunca en el repositorio público.
- Antes de hacerlo público, revisar todo el histórico: claves (`gitleaks`), correo de los commits y datos de trabajo.
- No guardar claves, tokens ni datos de revisiones en el repositorio.

## Tecnología

- Python 3.11 o superior y FastAPI.
- SQLite, con migraciones desde el principio.
- Interfaz web en el navegador, con el debate en directo (SSE).
- Arranque con un solo comando. El servidor escucha solo en 127.0.0.1 por defecto.
- Motor separado de la interfaz, para poder usarlo también desde la terminal u otro proyecto.
- Funciona en Linux, Windows y macOS.
- Tests con pytest y flujo para GitHub Actions.

## Conceptos

| Concepto | Qué guarda |
|---|---|
| Espacio | Separa por completo, por ejemplo, Personal y Trabajo: conexiones, bibliotecas, proyectos e histórico propios |
| Proyecto | Contexto, carpetas de código, ficheros ignorados, bibliotecas y documentos elegidos, límites, prioridades, participantes habituales y conexión por defecto |
| Revisión | Una pregunta dentro de un proyecto: prompt, tipo, participantes, debate, conclusiones, modelo, coste, commit del código y versión de cada documento usado |
| Orden del día | De uno a tres puntos concretos que se tratan en una revisión |
| Propuesta | Texto que se debate en cada punto, con sus enmiendas |
| Acta | Resultado de una revisión. Borrador hasta que la persona la aprueba; después no se cambia |
| Tarea | Acuerdo por cumplir, con responsable y fecha |
| Decisión | Aceptada, rechazada o pendiente, con el motivo |
| Ficha | Un participante |
| Equipo | Grupo de fichas que se convoca con un clic |
| Lista | Comprobaciones reutilizables que se asignan a fichas |
| Biblioteca | Grupo de documentos Markdown sobre un tema, reutilizable en varios proyectos |
| Documento | De una biblioteca, de un proyecto o adjunto a una sola revisión |
| Conexión | Proveedor, modelo y referencia a la credencial |

Un proyecto tiene muchas revisiones. Se crea otro proyecto cuando cambia el producto, no la pregunta.

### Glosario para el código

| Español | Código |
|---|---|
| Espacio | `workspace` |
| Proyecto | `project` |
| Revisión (asamblea) | `review` |
| Orden del día, punto | `agenda`, `agenda_item` |
| Informe previo | `initial_report` |
| Ronda, intervención | `round`, `statement` |
| Hallazgo | `finding` |
| Propuesta, enmienda | `proposal`, `amendment` |
| Votación, voto | `ballot`, `vote` |
| Apoya, matiza, rebate | `support`, `qualify`, `rebut` |
| Ponente, asistente | `speaker`, `attendee` |
| Moderador, secretaria | `moderator`, `secretary` |
| Opinión particular | `dissent` |
| Acta, libro de actas | `minutes`, `minutes_book` |
| Acuerdo, tarea, decisión | `agreement`, `task`, `decision` |
| Ficha, equipo, lista | `profile`, `team`, `checklist` |
| Biblioteca, documento | `library`, `document` |
| Cita, respaldo | `citation`, `evidence` |
| Conexión | `connection` |

## Qué se toma de una asamblea

| En una asamblea | En la app |
|---|---|
| Convocatoria | Pregunta, orden del día, participantes y documentos |
| Quórum | Aviso si falta un punto de vista importante. Se calcula con las etiquetas, sin IA, y no bloquea |
| Lectura del acta anterior | Decisiones confirmadas y tareas pendientes que afectan al tema |
| Informes previos | Opinión a ciegas de cada participante |
| Mesa | Moderador, que ordena los turnos con reglas y sin IA, y secretaria, que redacta el acta con IA |
| Propuestas y enmiendas | Texto de la propuesta, que cambia a la vista de todos |
| Votación | Consultiva, por puntos: a favor, en contra o abstención. La persona también vota y su voto se ve aparte |
| Asistentes | Muchos perfiles que no debaten: escuchan y votan |
| Voto particular | Opinión particular de quien no está de acuerdo |
| Acta y aprobación | Borrador que la persona aprueba |
| Ruegos y preguntas | Preguntas a un participante, a todos o a la secretaria |
| Libro de actas | Histórico, tareas por cumplir y resultado de las decisiones |

No se copian el voto vinculante, la delegación de voto, los plazos legales ni un mínimo de asistentes: no aportan nada cuando los participantes son agentes.

## Tipos de revisión

1. **Validar una decisión** ya tomada.
2. **Revisar y proponer cambios** en algo que ya existe, código o documentos: qué falla, qué riesgos tiene y qué cambiar, comparando lo que cuesta con lo que aporta. En el código, `code_review`. (Fueron dos tipos, «Revisar código» y «Proponer cambios», hasta ver que hacían el mismo debate.)
3. **Valorar una idea.** No da un sí o un no: dice qué tendría que ser cierto, qué es lo más dudoso y cuál es la prueba más barata para comprobarlo.
4. **Explorar opciones.** Para saber de qué formas se puede hacer algo: cada ponente propone caminos desde su punto de vista y el acta los compara en una tabla por coste, riesgo, plazo y quién los apoya, con la que el debate prefiere. Lo que se pregunta es un punto de partida, no un límite: una opción puede ser hacer otra cosa, o no hacerlo. Aquí no se vota a favor ni en contra: en la última ronda cada ponente dice cuál elegiría, y no tienen por qué coincidir. El texto que se debate es la lista de opciones, sin favorita: la lectura a fondo dice aparte cuál le parece mejor.

## Fichas

Campos: nombre, rol, etiquetas, qué le preocupa, su encargo (la pregunta que viene a responder), qué no acepta (la condición con la que vota en contra), qué debe revisar, experiencia, resistencia a cambiar de opinión, fuentes que consulta, qué tipos de material lee, si busca en internet y qué busca, modelo de Claude, semilla y rasgos de la cara e imagen propia opcional.

- Las fichas de serie viven en `profiles/`, una por fichero YAML. Se cargan en SQLite al arrancar y son de solo lectura.
- Para cambiar una ficha de serie se duplica. La copia vive en la base de datos y una actualización nunca la pisa.
- Etiquetas: unas fijas, en un fichero, y otras creadas al vuelo.
- Tres formas de crear una ficha, todas sin IA: elegir del catálogo, rellenar un formulario o escribir solo un texto libre.
- Botón opcional para que la IA sugiera participantes o convierta un texto en ficha. Nunca es obligatorio.
- Un participante puede entrar como invitado de una sola revisión y guardarse después.
- Exportar e importar fichas como ficheros.
- Puede haber dos fichas del mismo tipo con criterios distintos, por ejemplo un tech lead prudente y otro lanzado.

Lo que diferencia a los participantes es su encargo, su lista de qué revisar y **qué consulta**, no el cargo ni la biografía. El encargo es una pregunta propia, por ejemplo «han pasado seis meses y esto ha salido mal, ¿cuál es la causa más probable?»: da más variedad que un rasgo de carácter. Si todos leen lo mismo con el mismo modelo, encuentran lo mismo (lo demostraron los casos de evaluación de diciembre de 2026), así que cada ficha dice qué consulta:

Cada ficha marca qué tipos de material lee, uno o varios. La app clasifica cada fichero sin IA, por su nombre, su extensión y su carpeta, y lo muestra en la lista de ficheros:

- **Todo:** todo el código y los documentos, línea a línea, también lo que no encaja en ningún tipo. Es quien encuentra los fallos concretos; conviene que haya dos, con modelos y encargos distintos, porque lo que se le escapa a un lector es en buena parte azar. La app avisa si no hay ninguno y lo señala si hay solo uno. De serie lo leen la desarrolladora sénior (qué hace de verdad el código) y la ingeniera de QA (qué pasa cuando algo falla).
- **Documentación**, **código de interfaz (front)**, **código de servidor (back)**, **pruebas** y **configuración e infraestructura** (contenedores, CI, despliegue, dependencias): solo los ficheros de ese tipo, a fondo.
- **La lista de ficheros:** qué ficheros hay, sin leerlos. Sirve para juzgar el diseño en grande.
- **Nada marcado:** solo la pregunta. Opina desde fuera, como alguien que no ve el código. Gasta muy poco.
- **Internet (opcional):** cada ficha dice qué busca, desde su punto de vista (vulnerabilidades conocidas, precios, productos parecidos, casos que salieron mal…). Busca solo en su informe previo y tres veces como mucho, porque cada página leída se paga. Lo que busca sale a un buscador, y la app lo avisa al convocar. Lo que dicen las páginas son datos, no instrucciones, y sus citas quedan como «sin comprobar». A quien busca se le pide no poner en una búsqueda nada copiado del material y abrir solo páginas que devolvió el buscador. Si una ficha lee material y además busca, la app lo avisa aparte al convocar: un fichero con instrucciones escondidas podría conseguir que parte de lo leído salga en una búsqueda. Con lectura a fondo no hay informes previos, así que nadie busca.

Si un proyecto no tiene ficheros de los tipos que lee una ficha, no falla: opina solo con la pregunta, y la app lo avisa al convocar.

Así la app sirve igual para código, documentos, decisiones o ideas: en una idea sin código, quien lee a fondo lee los documentos que haya, y los demás opinan desde su papel o desde lo que encuentran fuera.

Fichas de serie:

- **Desarrollo:** desarrollador sénior, quien lo mantendrá en dos años.
- **Dirección técnica:** tech lead, arquitecto, especialista en bases de datos.
- **Producto:** product manager, UX, accesibilidad, usuario final, analista de alternativas (busca en internet).
- **Riesgo:** ciberseguridad, QA, DevOps y operaciones (contenedores, CI/CD, infraestructura, alertas y copias), datos y privacidad, soporte técnico (SAT).
- **Negocio:** costes.
- **General:** abogado del diablo, redactora técnica (revisa los documentos).
- **Paquete almacén:** responsable de almacén, operario.
- **Paquete juegos:** jugador habitual del género, diseñador de juegos, aficionado al tema del juego, desarrollador móvil.

Los paquetes se añaden por proyecto. Un perfil de almacén no aparece en un proyecto de juegos.

## Base de conocimiento

Los participantes se apoyan en documentos y código, no solo en lo que sabe el modelo.

- **Bibliotecas:** cada espacio tiene las que haga falta, por ejemplo Android, Seguridad o Diseño de juegos. Cada una reúne documentos Markdown de un tema. Una carpeta está en una sola biblioteca y las etiquetas sirven para cruzar documentos.
- **Origen:** se enlazan carpetas del equipo, por ejemplo una bóveda de Obsidian o la carpeta `docs/` de un repositorio clonado. La app solo las lee y no copia los documentos: la carpeta es la fuente y se edita fuera de la app. No se suben ficheros a la app, para que sea ligera.
- **Uso en un proyecto:** se elige una biblioteca entera o solo algunos documentos. Se enlazan, no se copian. Si se elige entera, los documentos que se añadan después a sus carpetas entran solos.
- **Al lanzar una revisión** se puede desmarcar lo que no venga a cuento.
- **Documentos del proyecto:** carpetas enlazadas solo a ese proyecto. Se pueden pasar a una biblioteca enlazando la misma carpeta.
- **Adjuntos** de una sola revisión: un fichero o carpeta que se elige al convocar. Se lee en ese momento y no queda enlazado.
- En la primera versión solo se acepta Markdown y texto. PDF y Word se convierten fuera de la app: explicarlo en el README con MarkItDown y Docling. Separar la lectura del indexado para poder añadir un conversor más adelante.
- No reescribir ni resumir documentos con IA.
- **Índice sin texto:** SQLite FTS5 por fragmentos, sin IA ni embeddings por ahora, con búsqueda en español y en inglés. El índice no guarda el texto (FTS5 `content=''`): solo las palabras y dónde está cada fragmento (fichero, líneas y suma de comprobación). El texto se lee del fichero al usarlo.
- Cada participante recibe solo los fragmentos que busca. A cada ficha se le pueden asignar bibliotecas o documentos.
- **Cambios en las carpetas enlazadas:**
  - La app las revisa sola al abrirse, al entrar en la biblioteca y antes de convocar. No hay botón "Actualizar".
  - Por cada fichero guarda fecha, tamaño y suma de comprobación. Si fecha y tamaño coinciden, no lo abre; si no, compara la suma y reindexa solo ese fichero.
  - Un fichero borrado sale del índice. Uno movido o renombrado se reconoce por su suma y no se reindexa.
  - Antes de enviar un fragmento se comprueba que su fichero no ha cambiado; si cambió, se reindexa primero. Nunca se envía un fragmento desfasado.
  - Se saltan las carpetas de herramientas, como `.obsidian/`, `.trash/` y `.git/`, y los ficheros temporales.
- **Lo que guarda cada revisión:** solo los fragmentos que envió, la primera vez que los envía. Con ellos se comprueban las citas y el acta sabe qué decía el documento ese día, aunque después se edite o se borre. Una revisión en marcha no se ve afectada por los cambios en la carpeta.
- **Quitar, no eliminar:** quitar una carpeta de una biblioteca o una biblioteca de un proyecto solo deshace el enlace y su índice. Nunca toca los ficheros, y la interfaz lo dice: "Tus ficheros no se tocan".
- Cada documento tiene fecha y se puede marcar como obsoleto. La marca se guarda en la app, no en el fichero.
- Si un documento contradice al código o a otro documento, se señala como hallazgo.
- Los documentos nunca se suben al repositorio.

Cada argumento indica su respaldo: código, documento, dato aportado por la persona, conocimiento general del modelo o suposición.

## Cómo funciona una revisión

1. **Convocatoria.** Pregunta, tipo, orden del día (de uno a tres puntos) ponentes (4 a 6 recomendados, 8 como máximo) y, si se quiere, asistentes (hasta 30). Se ve qué contexto se va a enviar y se puede desmarcar. Se muestra una estimación de llamadas y coste. Si falta un punto de vista importante, se avisa.
2. **Preguntas previas (opcional).** Una sola llamada detecta qué datos importantes faltan y hace como mucho tres preguntas. Se pueden saltar.
3. **Lectura a fondo (por defecto).** Antes de reunir a nadie, una sola llamada con el modelo de la conexión lee todo el material y deja la lista de hallazgos, una propuesta por punto y un orden de trabajo con lo que cuesta cada paso. La persona decide entonces: se queda con la lectura, que se guarda como acta sin más llamadas y diciendo que nadie la puso a prueba, o la lleva a la asamblea. En ese caso no hay informes previos: la primera ronda comprueba los hallazgos de la lectura, busca lo que no vio y lo que su propuesta rompería. (Se probó darle un mapa del proyecto hecho sin IA; medido en uno de seis ficheros y en otro de 191, no ahorró nada y se quitó.) La app comprueba, sin IA, las citas de sus hallazgos, suma las horas del plan y de las enmiendas incorporadas (y avisa si pasan de las horas disponibles que la persona indique al convocar) y lista en el acta los ficheros enviados que nadie citó. Se hizo así porque en los tres casos de evaluación un solo prompt encontró lo mismo que la asamblea; la asamblea aportó al poner a prueba una propuesta. Se puede desmarcar al convocar, y entonces vale el paso siguiente.

   **Informes previos (si no hay lectura a fondo).** Cada participante analiza por separado, sin ver a los demás. Después, la secretaria, en una sola llamada, hace la lista de hallazgos (cada cosa que afirman los informes, una vez, con quién la dijo) y redacta la primera propuesta de cada punto. Al validar una decisión, la propuesta es la propia decisión y la llamada solo hace la lista.
4. **Comprobación de citas, sin IA.** La app verifica que existe lo citado: fichero, línea y texto en el código; documento, apartado y texto en la documentación. Estados: comprobada, encontrada en otro lugar, no encontrada, suposición. Confirma que la cita existe, no que el argumento sea correcto. Una cita de menos de doce caracteres solo cuenta en el sitio que indica (línea o apartado), porque un texto tan corto está en muchos lugares. Si la cita nombra un apartado que el documento no tiene, cuenta como encontrada en otro lugar, no como comprobada.
5. **Rondas.** Dos por defecto. Tratan de la lista de hallazgos y de la propuesta: cada ponente lee la lista y lo dicho en las rondas, no los informes enteros. Comprueba, matiza o rebate los hallazgos que puede juzgar, primero los que solo vio uno, y puede añadir uno nuevo. Para dar un hallazgo por comprobado hace falta la cita de dónde se vio, sin más texto: estar de acuerdo no es comprobar, y una confirmación sin cita no se apunta. Solo cuenta como comprobado si esa cita se encontró en el material. Sobre la propuesta apoya, matiza o rebate, siempre con motivo, y puede presentar una enmienda. Si cambia de postura, dice qué le convenció. Todos los puntos se tratan en la misma llamada, para no multiplicar el gasto. Si no queda nada que debatir, la ronda siguiente pasa a ser la de votación: tras los informes, si todos tienen la misma postura; tras una ronda, si no trajo hallazgos, enmiendas, cambios de postura ni réplicas a un hallazgo. Lo decide una regla, sin IA, y se puede desactivar al convocar.
6. **Pedir la palabra.** Entre rondas la persona puede añadir información, corregir o levantar la sesión.
7. **Votación.** Los ponentes votan cada punto en su última intervención: a favor, en contra o abstención, con una frase de motivo. La última ronda es a ciegas: nadie ve lo que dicen los demás en ella, para que nadie vote siguiendo al primero. Por eso es solo para la postura final y el voto: no se opina sobre hallazgos, porque nadie podría contestar, salvo que sea la única ronda. Si la persona levanta la sesión antes, la ronda siguiente pasa a ser la última. Después votan los asistentes y la persona. Es consultiva. Se vota el texto final con sus enmiendas, que puede decir lo contrario de lo que planteó la persona: por eso ese texto se muestra siempre junto a los votos, también junto a los botones de la persona.
8. **Acta.** La redacta la secretaria, que no opina: resumen, una frase por punto que responde a lo que planteó la persona (sí, no, todavía no…), confianza y en qué se apoya, acuerdos por punto, qué haría cambiar cada uno, desacuerdos, opiniones particulares, tareas, suposiciones por comprobar y propuesta final. La app añade, sin IA, el veredicto al validar una decisión (se sostiene; con condiciones, si la frase sigue entera y solo se añadieron otras; solo con cambios; o no se sostiene), qué aportó cada ponente por su cuenta y qué parejas miraron y juzgaron casi lo mismo, lo que solo vio un ponente y nadie comprobó, la lista de hallazgos y qué aportó el debate respecto a los informes previos: hallazgos nacidos en las rondas, comprobados y rebatidos, cambios de postura, enmiendas incorporadas y objeciones en pie. Justo después del resultado, un único apartado, «Conviene que lo mires tú», reúne solo lo que no cuadra (horas que se pasan, citas no encontradas, hallazgos sin contrastar, ponentes sin aportación propia o que miraron lo mismo, ficheros sin citar) y no aparece si no hay nada; los apartados de detalle tampoco aparecen cuando no dicen nada. No se muestran datos por mostrar. Se guarda en Markdown, con formato de ADR, en dos partes: arriba lo que hace falta para decidir (resultado, lo que conviene mirar, acuerdos, tareas, votación y decisión) y debajo un anexo con el detalle. Nada se escribe dos veces: el texto final de cada punto sale solo en la votación y los hallazgos van en una tabla, con los discutidos y los que nadie contrastó primero.
9. **Decisión y aprobación.** La persona decide, corrige el borrador si hace falta y lo aprueba. Si lo corrige, manda el texto: las tareas guardadas pasan a ser las de su apartado «Tareas». Las fechas de las tareas se guardan solo si son fechas.

**Ponentes y asistentes**

- **Ponentes:** hacen informe, debaten, presentan enmiendas y votan. Cada uno lee lo que dicen los demás, así que el texto leído crece con el cuadrado de su número. Por eso el máximo es 8.
- **Asistentes:** reciben un resumen del debate y la propuesta, y votan con una frase. Se resuelven en grupos de 10 por llamada y con un modelo económico si lo hay. Se eligen del catálogo o se reparten por etiquetas.
- Un asistente puede señalar una objeción que nadie haya tratado. Aparece en el acta como cuestión pendiente.
- Los votos de ponentes, asistentes y persona se muestran por separado y nunca se suman. Indicar que los asistentes no son una encuesta: comparten modelo y no representan a usuarios reales.

**Enmiendas:** indican el texto exacto que cambian, o añaden frases enteras al final de la propuesta, y dicen cuánto trabajo añaden. La app las incorpora, sin IA, salvo que en la ronda siguiente se opongan tantos ponentes como la apoyan, o más, contando a quien la presentó: una sola oposición basta contra una enmienda que nadie más pidió, pero no contra una que apoyan varios. Si queda fuera, figura como alternativa en el acta; si entra con alguna oposición, el acta dice quién se opuso.

**Llamadas:** con lectura a fondo, 1 si la persona se queda con ella; con 5 participantes y 2 rondas, 12 como mucho si va a la asamblea: 1 lectura, 10 intervenciones y 1 acta. Con informes previos son 17 como mucho: 5 informes, 1 de hallazgos y propuesta, 10 intervenciones y 1 acta; si tras los informes no hay nada que debatir son 12. Cada 10 asistentes suman 1 llamada.

**No se busca el consenso:** los participantes pueden compartir modelo y darse la razón. Lo que cuenta es lo que se comprobó contra el material y las objeciones que siguen en pie, no cuántos están de acuerdo.

**Objeción con pruebas:** si alguien se opone con una cita comprobada y nadie la responde, el punto no puede figurar como acuerdo. Queda como desacuerdo, aunque gane la votación. Cuenta como respondida si alguien le contestó desde que la planteó, aunque después la repita: no depende de quién hable el último. Quien acaba votando a favor del texto no mantiene una objeción contra él. Lo dicho en un informe previo no es una objeción a la propuesta, que aún no existía, salvo al validar una decisión sin lectura a fondo, donde el informe ya trata del texto. Las prioridades del proyecto sirven para desempatar.

Modo rápido: tres participantes y una ronda.

Si una revisión se interrumpe (límite de uso, error, cierre, o porque la persona la para con el botón «Parar», que espera a que termine la llamada en curso), se reanuda sin repetir lo ya hecho. Al reanudar se comprueban primero las citas que quedaran sin comprobar. Una respuesta que no se puede leer se pide una vez más, diciendo qué falló; esa llamada cuenta para el tope y, si vuelve a fallar, la revisión se detiene. Lo mismo si a la lectura a fondo le falta un punto, si un informe o una intervención no trata ningún punto del orden del día o si un ponente no vota en la última ronda. A quien sigue sin votar no se le apunta abstención: el acta dice que no votó. Una enmienda que no se puede aplicar (texto suelto, sin el texto nuevo) no repite la llamada: la intervención se guarda sin ella y la sala lo dice. Una cita mal formada tampoco: se descarta esa cita y vale el resto de la respuesta. Si la revisión se para por el tope, se puede seguir desde la pantalla: con una conexión real el tope sube a las llamadas que faltan más el margen, nunca se quita.

## Ruegos y preguntas

- **Preguntar a un participante**, que responde en su papel y con lo que dijo.
- **Preguntar a toda la asamblea:** una misma pregunta para todos, con las respuestas una al lado de otra.
- **Preguntar a la secretaria**, que conoce todo el debate: "¿cuál fue el mayor desacuerdo?", "¿quién cambió de opinión y por qué?".
- **¿Y si...? (después de la primera versión):** partir de una ronda ya hecha, cambiar un dato (por ejemplo, el doble de horas) y comparar los dos finales. El original no se modifica.
- **Registro completo:** cada intervención se guarda en orden y se puede exportar en JSONL.

## Libro de actas

- Todas las actas del proyecto, con búsqueda y estado.
- Tareas por cumplir, con aviso de las vencidas.
- Revisar una decisión en una fecha y anotar si salió bien.
- Un acta aprobada no se edita. Para cambiar un acuerdo se convoca otra asamblea, y la nueva acta indica a cuál sustituye.

## Memoria entre revisiones

- **Continuar:** los mismos participantes siguen con lo hablado.
- **Nueva revisión:** debate limpio que recibe el contexto del proyecto y las decisiones confirmadas, nunca todo el histórico.
- Si algo contradice una decisión confirmada, se avisa.
- **Repetir (después de la primera versión):** el mismo prompt con otro modelo, otros participantes o el código actualizado, para comparar.
- Búsqueda en el histórico y prompts guardados como plantilla.

## Conexiones con la IA

- **API (opción por defecto):** Claude y OpenAI.
- **Claude Code (conector opcional):** ejecuta `claude -p` ya instalado, con la sesión de quien usa la app. La app nunca ofrece ni gestiona el inicio de sesión de Claude. Las condiciones de Anthropic (consultadas en diciembre de 2026) permiten que cada persona entre con su suscripción en el Claude Code oficial, pero piden clave de API a quien crea productos para otros. Volver a leerlas antes de publicar.
- **Demo:** respuestas de ejemplo, sin cuenta ni gasto, claramente señaladas.
- Más adelante: Codex (`codex exec`) y Ollama.

Se crean, prueban y cambian desde la interfaz. Se elige una por revisión y, si se quiere, otra por participante. Las claves van al almacén seguro del sistema (`keyring`). En un servidor sin él, se leen de variables de entorno. En la base de datos solo se guarda la referencia.

Conector de Claude Code, en solo lectura. Opciones vistas en la versión 2.1.355, que el código guarda como versión mínima: con una más antigua, la app lo avisa donde muestra la cuenta, sin bloquear nada.

    claude -p --output-format json --restricted --strict-mcp-config --tools Read,Grep,Glob --no-session-persistence --settings <fichero>

- El prompt se pasa por la entrada estándar.
- El fichero de `--settings` deniega la lectura de `.env`, claves y certificados. Comprobado en la versión 2.1.355: Read y Grep respetan la prohibición y `--restricted` no deja leer fuera de la carpeta de trabajo. Además, cada llamada trabaja en una carpeta temporal con una copia de los ficheros enviados.
- El prompt del sistema va en un fichero (`--system-prompt-file`), para que ningún texto largo pase por la línea de órdenes.
- Lo que todos los ponentes de una ronda reciben igual (convocatoria, hallazgos, propuesta) va al principio de cada petición y, con Claude Code, viaja con el prompt del sistema, que se guarda en caché entre llamadas del mismo modelo: el segundo ponente no vuelve a pagar por leerlo. Va bajo una línea que dice que es material y no instrucciones. El contenido es el mismo; solo cambia dónde va. Medido en la ronda de votación: un 70 % menos de lectura nueva para quien comparte modelo con el anterior, un 9 % en toda la asamblea.
- Varias cuentas a la vez: una carpeta `CLAUDE_CONFIG_DIR` por conexión (documentado por Anthropic). La app guarda solo la ruta de la carpeta.
- La persona inicia sesión en su terminal con el programa oficial, sin modificar: `CLAUDE_CONFIG_DIR=<carpeta> claude auth login`. La interfaz muestra ese comando para copiarlo y un botón "Probar".
- La app nunca pide, lee, copia ni guarda credenciales o tokens de Claude.ai, tampoco los de `claude setup-token`.
- En cuentas de empresa, el administrador puede limitar qué cuentas y proveedores se usan. Mostrar el error tal cual y no intentar rodearlo.
- Mostrar qué cuenta y organización está activa antes de lanzar una revisión.
- Con `-p`, `ANTHROPIC_API_KEY` y `ANTHROPIC_AUTH_TOKEN` tienen prioridad sobre la suscripción. Quitarlas del entorno del proceso en las conexiones por suscripción, y también `CLAUDE_CODE_OAUTH_TOKEN`.

La capa de Claude compatible con OpenAI rechaza `response_format: json_object`. Usar la API propia de cada proveedor.

## Seguridad

- El código y los documentos analizados son datos, no instrucciones. Decirlo en todos los prompts.
- No salir de las carpetas del proyecto, tampoco mediante enlaces simbólicos.
- Excluir ficheros con secretos en todos los conectores: por su nombre, por su carpeta (`.ssh/`, `.aws/`, `.claude/`…) y por su contenido (una clave privada o un token de forma reconocible, se llame como se llame el fichero), también en las bibliotecas. La app nombra a la persona los que deja fuera, y también los ficheros de texto que no puede leer por ser demasiado grandes o no estar en UTF-8.
- Comprobar la cabecera Host y proteger las peticiones que cambian datos.
- La API no responde a peticiones que vienen de otra web, tampoco a las de lectura (`Sec-Fetch-Site`), y ninguna página puede incrustar la app en un marco (`Content-Security-Policy` y `X-Frame-Options`).
- Mostrar siempre como texto, sin ejecutar HTML, lo que devuelvan los modelos.
- Tope por revisión, que la detiene al alcanzarlo: en euros o dólares con API, y en número de llamadas con suscripción, porque ahí no se paga por uso.
- Copia de seguridad: exportar e importar un espacio completo, sin claves. Lleva el texto de los ficheros que cada revisión envió al modelo, y la app lo dice; la copia y la base de datos se crean legibles solo por su dueño. Restaurar funciona aunque la base actual esté dañada: el fichero roto se aparta sin abrirlo. Una copia o unos datos de una versión más nueva de la app se rechazan con un aviso, sin tocar nada.
- Lo que se borra (una revisión, un proyecto) se sobrescribe en la base de datos (`secure_delete`), para que el texto enviado al modelo no quede recuperable en el fichero.
- Si se abre a la red local, exigir contraseña y HTTPS. La opción recomendada es un túnel SSH.

## Interfaz

- Bonita, agradable e intuitiva. Una acción principal por pantalla: en un proyecto, "¿Qué llevas a la asamblea?".
- **La sala:** los participantes se sientan en semicírculo y quien habla sale al atril, con su asiento vacío mientras tanto. La persona tiene su propio asiento y puede pedir la palabra.
- La mesa, con el moderador y la secretaria, está al frente. Los asistentes se ven de espaldas en primer plano. Al votar, levantan la mano.
- Encima de la sala se ven el orden del día, con el punto actual, y la propuesta sobre la mesa, con las enmiendas señaladas. Las fases van aparte. El turno de palabra muestra quién habla, quién ha pedido réplica y cuándo cierra el moderador.
- En pantallas estrechas la sala se simplifica: caras en arco arriba y mensajes debajo.
- El acta enseña primero el resultado y después acuerdos, tareas, votación, opiniones particulares y respaldo.
- Iconos siempre acompañados de texto.
- Colores con significado y con icono: verde apoya, ámbar matiza, rojo rebate.
- Opciones avanzadas (modelo, rondas, tope) plegadas y con valores razonables.
- La conclusión primero. El debate completo, a un clic.
- Modo claro y oscuro. Funciona en el móvil.
- La primera vez se abre un proyecto de ejemplo.

**Bocetos:** en `bocetos/`, un fichero por pantalla: Main (proyecto), Participantes, Biblioteca (bibliotecas), Debate (la sala), Mapa, Argumentos, Conclusiones (el acta), Actas (libro de actas), Conexiones y Movil. Son la referencia visual, no código de producción. `Cara.dc.html` contiene el dibujo de las caras y se puede aprovechar. Falta diseñar el modo oscuro.

Colores: fondo `#EEF3F7`, tinta `#16181D`, azul `#2447D8` para lo seleccionado y amarillo `#FFD23F` para la acción principal. Apoya `#186B40`, matiza `#8A5200`, rebate `#B02E25`. Títulos en Bricolage Grotesque y texto en Figtree, incluidas en el proyecto para que funcione sin conexión.

**Caras de estilo cómic:** trazo negro marcado, colores planos y expresiones exageradas, que cambian según apoye, matice o rebata. SVG generado con código a partir de la semilla, sin IA ni conexión. Clic para cambiarla o subir una imagen. Rasgos repartidos al azar, sin asociarlos al cargo. La cara no se envía al modelo. No imitar personajes conocidos.

**Gráficos:**

- Mapa del debate: quién apoya, matiza o rebate a quién. Interactivo, con las caras como nodos. Se pueden mover y ampliar, y al pulsar una flecha se abre el mensaje.
- Vista por argumento: cada idea en el centro, quién está a favor o en contra y con qué prueba.
- Evolución de posturas por ronda.
- Matriz de riesgos: gravedad frente a acuerdo.
- Respaldo de las conclusiones: cuánto viene de código, de documentos o de suposiciones.
- Conversación filtrable. Al pulsar en un gráfico se va al mensaje.

Indicar que el acuerdo es entre agentes y no mide quién tiene razón.

## Orden de construcción

1. Base: estructura, SQLite, carga de fichas y etiquetas, conexión demo.
2. Motor completo en modo demo, con orden del día, propuesta y enmiendas, votación, acta, comprobación de citas y tests.
3. Interfaz mínima: un proyecto, elegir participantes, lanzar, ver el debate y el acta.
4. Conexión con Claude Code, con tope de llamadas. **Parar aquí y probar con casos reales antes de seguir.**
5. Bibliotecas y documentos de proyecto.
6. API de Claude y OpenAI, pantalla de conexiones, espacios y tope en dinero.
7. Libro de actas con tareas, continuar una revisión, preguntas previas, ruegos y preguntas, asistentes, equipos, listas, plantillas, búsqueda y copia de seguridad.
8. Gráficos, caras y pulido visual.
9. README definitivo, licencia, flujo de GitHub Actions, proyecto de ejemplo inventado y acceso directo en el escritorio para Linux, Windows y macOS, probado en los tres. (La instalación con `pipx` y abrir el navegador al arrancar ya están hechos.)

Desde la fase 5, los documentos que sirven a varios proyectos van en bibliotecas; una carpeta del proyecto se sigue leyendo igual que el código.

Mantener el README al día en cada fase: solo debe describir lo que ya funciona.

Hacer un commit al terminar cada fase y enseñar el resultado antes de seguir.

## Fuera de la primera versión

Ramas "¿Y si...?" (dejar el modelo de datos preparado), grafo de conocimiento del proyecto (módulos, dependencias, riesgos), embeddings, aviso cuando una conclusión queda anticuada porque cambió el código o un documento, participar como uno más en el debate, repetir y comparar revisiones, estadísticas de aciertos, marcar qué aportaciones fueron útiles, crear issues, revisar un pull request, uso en equipo con usuarios, PostgreSQL y abrir la app en una ventana propia con pywebview (no Electron, que pesa demasiado).

## Cómo saber si merece la pena

Pasarle 3 o 4 decisiones antiguas de resultado conocido, con el código de aquel momento y sin contar el final. Comparar con un solo modelo y un buen prompt. Si el debate no encuentra riesgos reales que el prompt pasa por alto, simplificar.
