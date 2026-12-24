# Asamblea

Plantea una decisión, un código o una idea y deja que varios participantes con perfiles distintos la debatan. Al final tienes conclusiones por escrito. La decisión sigue siendo tuya.

> **En desarrollo.** Ya se instala y se usa en tu equipo, con la conexión demo o con Claude Code. Están hechas las fases 1 a 5 de 9 y parte de la 7 (libro de actas, equipos, plantillas, ruegos y preguntas y copia de seguridad). Está probada con casos inventados, todavía no con decisiones reales de nadie: falta lo que se indica en [Lo que falta](#lo-que-falta).

## Para qué sirve y para qué no

- **Para encontrar fallos en un código basta una lectura a fondo.** En los tres casos de prueba hechos hasta ahora, una sola llamada con todo el material encontró lo mismo que la asamblea entera, con una pequeña parte del gasto. Por eso cada asamblea empieza con esa lectura, y con su resultado decides si sigues.
- **La asamblea sirve para poner a prueba una propuesta que ya existe:** comprobar sus hallazgos, buscar lo que la lectura no vio y lo que el arreglo rompería, enmendarla y votarla. Es donde aportó en las pruebas, y cuesta de 10 a 20 veces más que la lectura.
- **Úsala cuando la decisión lo valga:** cuesta deshacerla, afecta a varias partes (seguridad, operación, usuarios) o quieres que quede por escrito por qué se decidió. Para una duda rápida, quédate con la lectura.

## Qué funciona ya

### Convocar

- **Proyectos:** la primera vez se abre uno de ejemplo inventado. Puedes crear los tuyos con su contexto, sus prioridades, las carpetas de código o documentos que se leen, los ficheros que no se envían y los paquetes de fichas (almacén, juegos).
- **Cuatro tipos de asamblea**, cada uno con una línea que dice cuándo elegirlo, y cada uno pide al modelo lo que promete:
  - **Validar una decisión ya tomada.** La decisión de cada punto es la propuesta que se debate. Se escribe como afirmación, y la app avisa si parece una pregunta.
  - **Revisar y proponer cambios** en algo que ya existe, código o documentos: qué falla, qué riesgos tiene y qué cambiar, comparando lo que cuesta con lo que aporta. Eran dos tipos, pero hacían el mismo debate.
  - **Valorar una idea que aún no existe.** No da un sí o un no: lo que se vota es la prueba más barata para comprobar lo más dudoso.
  - **Explorar opciones** para hacer algo. Cada ponente propone caminos desde su punto de vista, y el acta los compara en una tabla por coste, riesgo, plazo y quién los apoya, con la que el debate prefiere.
- **Lo que se lleva a la asamblea:**
  - una pregunta y un orden del día de uno a tres puntos;
  - de 2 a 8 ponentes, elegidos del catálogo o con un clic en uno de los **equipos** del proyecto. El habitual ya viene marcado;
  - los documentos de las bibliotecas del proyecto, que se pueden desmarcar;
  - si quieres, una **plantilla**: el tipo, la pregunta y el orden del día guardados de otra vez. Solo guarda las palabras, no los ponentes ni los ficheros;
  - los ficheros que se van a enviar, en un árbol de carpetas con búsqueda, «Todo» y «Nada». Si las carpetas no caben enteras, se empieza sin nada marcado para que elijas.
- **Cómo empieza, a la vista:** una casilla junto al botón de convocar decide si se empieza con una lectura a fondo o con los informes a ciegas de cada ponente, y dice qué supone cada cosa.
- **Antes de lanzar:**
  - aviso de quórum si falta un punto de vista importante;
  - la cuenta que se va a usar;
  - una estimación de llamadas y de tokens: lo de la lectura a fondo y el total si después va a la asamblea. Si el proyecto ya tiene asambleas reales con esa conexión, la cifra sale de lo que gastaron, y se dice;
  - opciones plegadas: rondas, pausa entre rondas, pasar a la votación si no queda nada que debatir, tope de llamadas, cuánto código va entero y modo rápido.
- **Fichas:** 24 de serie, con un nombre de pila inventado en euskera y su rol en pocas palabras (por ejemplo, Edurne, Analista de seguridad). Al pasar el ratón por su cara se ve qué le preocupa y qué revisa. Las de serie no se editan: se duplican y la copia es tuya. Una ficha de un paquete solo aparece en los proyectos que lo activan.

### El debate

- **Cómo transcurre:** una lectura a fondo, tu decisión de llevarla o no a la asamblea, rondas con turnos y enmiendas, votación consultiva y acta.
- **Lectura a fondo:** una sola llamada, con el modelo de la conexión y todo el material, que deja los hallazgos, una propuesta por punto y un orden de trabajo con lo que cuesta cada paso. Después eliges:
  - **Quedarte con la lectura:** se guarda como acta sin más llamadas, y el acta dice que nadie la puso a prueba ni la votó.
  - **Llevarla a la asamblea:** los ponentes no hacen informes previos. En la primera ronda comprueban los hallazgos de la lectura, buscan lo que no vio y lo que su propuesta rompería, y enmiendan; en la última votan.
- **Lo que la app comprueba de la lectura, sin IA:**
  - **Sus citas:** cada hallazgo de la lectura trae una cita, y la app comprueba que existe en los ficheros, como hace con las de los ponentes. En la sala y en el acta se ve cuál existe y cuál no se ha encontrado, y los ponentes lo saben antes de la primera ronda.
  - **Las horas:** la app suma las horas del plan y las de las enmiendas que entran. Si al convocar dices cuántas horas tienes, avisa cuando se pasan, en la sala, en el acta y a los ponentes. Lo que no da una cifra en horas se cuenta aparte, no se inventa.
  - **Ficheros que nadie citó:** el acta lista los ficheros enviados a los que no apunta ninguna cita. No prueba que nadie los leyera: dice dónde la revisión no deja rastro.
- **Con informes previos, como antes:** desmarcando la lectura a fondo en las opciones, cada ponente hace su informe a ciegas y la secretaria saca de ellos la lista de hallazgos y la primera propuesta. Lo que sigue describe los hallazgos y las rondas en los dos casos.
- **Explorar opciones no acaba en votación:** cada ponente trae caminos desde su punto de vista y puede cuestionar la propia pregunta («no hagas eso, haz esto otro»). El texto que se debate es la lista de opciones, sin decir cuál es la mejor, porque el debate lo reescribe. En la última ronda cada uno dice cuál elegiría, y el acta lo recoge junto a la tabla de opciones, sin forzar un acuerdo.
- **Hallazgos:** tras los informes, la secretaria apunta cada cosa que afirman, una sola vez y con quién la dijo. Las rondas tratan de esa lista: cada ponente comprueba, matiza o rebate los hallazgos que puede juzgar, primero los que solo vio uno, y puede añadir uno nuevo. Así lee una lista corta en vez de todos los informes. La lista se ve en la sala.
- **Sin rondas de más:** si tras los informes todos tienen la misma postura, se pasa a la ronda de votación; y si una ronda no trae nada nuevo, la siguiente es la última. Lo decide una regla, sin IA, y se desactiva en las opciones al convocar.
- **Enmiendas:**
  - Cada ponente puede apoyar u oponerse a las pendientes.
  - Una enmienda cambia un texto exacto o añade frases enteras al final, y dice cuánto trabajo añade.
  - Una enmienda se incorpora salvo que, en la ronda siguiente, se opongan tantos ponentes como la apoyan, o más, contando a quien la presentó. Así una sola oposición basta contra una enmienda que nadie más pidió, pero no contra una que apoyan varios. Si queda fuera, figura como alternativa en el acta, con quién la apoyaba y quién se opuso; si entra con alguna oposición, el acta también lo dice.
  - En la última ronda se vota el texto que queda. Es a ciegas: nadie ve lo que dicen los demás en ella, para que nadie vote siguiendo al primero. Es solo para la postura final y el voto; los hallazgos se comprueban en las rondas anteriores, o en ella si es la única.
- **Sin repeticiones:** los ponentes no repiten lo ya dicho y la secretaria dice cada cosa una sola vez.
- **Un modelo por ficha:** con Claude Code, cada ponente habla con el modelo de su ficha (`model:` en su YAML: `opus`, `sonnet`, `haiku` o un nombre completo como `claude-opus-5-5`). Sin él, usa el de la conexión, igual que la secretaria. De serie, Opus para los perfiles más técnicos y el abogado del diablo, Sonnet para la mayoría y Haiku para las voces de usuario. Al convocar se ve al pasar el ratón por cada cara, y se cambia en Participantes, en la propia ficha: en una de serie, el cambio crea una copia tuya que la sustituye en el catálogo, porque las de serie no se tocan.
- **Citas comprobadas sin IA:** comprobada, encontrada en otro lugar, no encontrada o suposición. Una cita escrita en una línea se encuentra aunque el fichero la parta en varias. Una cita de menos de doce caracteres solo cuenta en el sitio que dice (línea o apartado): un texto tan corto aparece en muchos lugares. Una cita mal formada se descarta sin invalidar el resto de la respuesta.
- **Objeción con pruebas:** una objeción con una cita comprobada que nadie responde deja el punto como desacuerdo, aunque gane la votación. Si alguien le contestó, repetirla después no la reabre, y quien acaba votando a favor del texto no cuenta como objeción.
- **Qué recibe cada ponente:**
  - El código va entero en la lectura a fondo y, si no la hay, en los informes previos, hasta 120 KB por defecto.
  - Con Claude Code, lo marcado que no cabe entero va a la carpeta de trabajo, y los ponentes lo abren si lo necesitan.
  - En las rondas, cada ponente recibe la lista de ficheros y los fragmentos citados.
- **La sala, en directo:**
  - fases, orden del día y propuesta sobre la mesa, con las enmiendas en su sitio;
  - asientos en semicírculo y atril, con una flecha hacia quien recibe el apoyo, el matiz o la réplica;
  - la secretaria se ilumina al redactar, y al votar cada ponente levanta la mano;
  - las intervenciones, plegadas por ronda, con su postura y sus citas.
- **Tienes la palabra entre rondas:** añadir un dato o una corrección, seguir o levantar la sesión. Al levantarla se hace una última ronda, en la que los ponentes votan, y después el acta.
- **Parar:** mientras está en marcha hay un botón «Parar». La asamblea se detiene cuando termina la intervención en curso, que no se pierde, y se puede reanudar sin repetir nada.
- **Gasto y tope:** tope de llamadas por asamblea. Con Claude Code, si no pones tope, se para un poco por encima de lo previsto. El gasto se ve en la sala y en el acta: primero las llamadas y el tiempo, y después los tokens leídos y escritos y el modelo. Los tokens releídos de la caché, que cuestan mucho menos, se cuentan aparte.
- **Reanudar:** si una asamblea se corta, se reanuda con un botón sin repetir lo hecho.
- **Sin conexión:** si la sala pierde la conexión con la app (la cerraste, o el equipo se durmió), lo dice en vez de seguir pareciendo en directo, y se pone al día sola cuando vuelve.
- **Respuesta ilegible o incompleta:** si una respuesta no se puede leer, si a la lectura a fondo le falta un punto o si un ponente no vota en la última ronda, se pide una vez más diciendo qué falló. Esa segunda llamada también cuenta para el tope. Si la respuesta sigue sin poder leerse, la asamblea se detiene.
- **Quien no vota, no vota:** a un ponente que no da su voto no se le apunta una abstención; el acta dice quién no votó.
- **Seguir tras el tope:** si una asamblea se para por el tope, el botón «Subir el tope y reanudar» lo sube a las llamadas que le faltan, más el margen. Con la conexión demo, lo quita.
- **Un null no estropea una respuesta:** un campo secundario que llega vacío cuenta como no dado, en vez de invalidar toda la respuesta.
- **Una enmienda ilegible tampoco:** si un ponente escribe su enmienda de forma que no se puede aplicar (texto suelto, sin el texto nuevo), su intervención se guarda sin ella y no se repite la llamada. La sala lo dice junto a esa intervención.
- **La secretaria no abre ficheros:** redacta con lo dicho en el debate; no recibe el material ni herramientas para leerlo.
- **Lo que no cupo, se dice:** si marcaste ficheros que no se enviaron porque no cabían, el acta los lista y lo señala en «Conviene que lo mires tú».
- **Comprobado es visto:** un hallazgo cuenta como comprobado por otro ponente solo si alguna cita de quien lo confirma se encontró en el material.
- **Acta corregida a mano:** al aprobarla, la app le pone delante una cabecera con el número, la fecha y la decisión, y deja tu texto como estaba.
- **Validar con lectura a fondo:** si la lectura deja la decisión como se tomó, aunque cambie mayúsculas o un punto, sigue siendo la decisión original y el acta no dice que hubo que enmendarla.

### El acta

- **Hallazgos:** en pantalla, una barra por origen enseña qué fue de ellos, y los que señaló un único ponente y nadie más contrastó se cuentan en «Conviene que lo mires tú», porque no son acuerdos. En el Markdown van todos en una tabla (qué dice, quién lo señaló y qué fue de él), con los rebatidos, los matizados y los que nadie contrastó primero.
- **Acta en dos partes:** la pantalla y el Markdown traen arriba lo que hace falta para decidir (resultado, lo que conviene mirar, acuerdos, tareas, votación, desacuerdos y decisión) y debajo un anexo con el detalle (lectura a fondo, hallazgos, suposiciones, enmiendas que quedaron fuera, qué aportó el debate y en qué se apoya), que en la pantalla está plegado. El texto final de cada punto sale una sola vez, en la votación. Un texto largo se muestra frase a frase, no en un solo párrafo, y a la secretaria se le pone un tope de palabras y de líneas en cada apartado.
- **Qué aportó cada ponente:** contado sin IA: los hallazgos que señaló, las enmiendas que presentó y cuántas entraron, lo que citó y nadie más citó, y las veces que matizó o rebatió. Solo aparece si dice algo: si alguien no aportó nada propio o si dos ponentes miraron y juzgaron casi lo mismo. Vale para una asamblea: lo que cuenta es lo que se repite.
- **Dibujado, no solo escrito:** en la pantalla del acta, «Conviene que lo mires tú» son casillas con su cifra, y «Qué aportó el debate», tres pasos unidos por flechas (lo que había antes, lo que pasó en las rondas y lo que queda). Una barra por origen (lectura a fondo, informes previos, rondas) enseña qué fue de los hallazgos: comprobados por otro, matizados, rebatidos o sin que nadie más dijera nada. Otra barra pone las horas del plan y de las enmiendas frente a las disponibles. El detalle queda plegado.
- **Conviene que lo mires tú:** justo después del resultado, un único apartado con lo que la app ha visto, sin IA, que no cuadra: horas que se pasan de las disponibles, hallazgos cuya cita no se encontró, hallazgos que señaló uno solo y nadie contrastó, ponentes que no aportaron nada propio o que miraron lo mismo, y cuántos ficheros no citó nadie. Si no hay nada, el apartado no aparece.
- **Qué aportó el debate:** lo que cambiaron las rondas respecto a los informes previos, contado sin IA: hallazgos que nacieron en las rondas, los que otro comprobó o rebatió, quién cambió de postura, qué enmiendas entraron y qué objeciones siguen en pie. Si no cambió nada, lo dice.
- **Al validar una decisión,** el acta dice primero si la decisión, tal como se tomó, se sostiene, se sostiene con condiciones (tu frase sigue entera y las enmiendas solo añaden otras detrás), solo se sostiene con cambios (la frase se cambió) o no se sostiene. Lo calcula con reglas, sin IA. Debajo muestra la decisión original y qué fallaría si se mantiene tal cual.
- **Respuesta a lo que planteaste:** en cada punto, una frase de la secretaria que contesta a tu pregunta (sí, no, todavía no…) y dice qué se propone.
- **Qué se vota:** el texto final de cada punto, con sus enmiendas. Se muestra junto a los votos de los ponentes y junto a tus botones, porque puede no coincidir con lo que planteaste.
- **Textos cortos:** a los participantes y a la secretaria se les pide un máximo de palabras en cada intervención, hallazgo, enmienda y tarea, y diez tareas como mucho. Es una petición al modelo: la app no recorta nada. Medido en dos asambleas reales, la secretaria lo respeta y el acta dice lo mismo con menos texto.
- **Enmiendas y votos:** cada ponente cuenta una vez, con lo último que dijo. «Prefería la enmienda N» solo aparece si seguía apoyándola al final.
- **Tu voto** se muestra aparte y nunca se suma al de los ponentes.
- **Tu decisión:** aceptada, rechazada o pendiente, con su motivo.
- **Borrador:** puedes corregirlo a mano antes de aprobarlo. Manda el texto corregido: las tareas que sigue el libro de actas son las que quedan en su apartado «Tareas», así que una tarea que borras no reaparece como pendiente. Una fecha que no es una fecha no se guarda.
- **Aprobación:** el sello cambia de «Borrador» a «Aprobada». Un acta aprobada ya no cambia y recibe el siguiente número del libro de actas de su proyecto (Acta n.º 1, n.º 2…), que no se reutiliza nunca.
- **Descargas:** en Markdown, con formato de ADR, y el registro completo en JSONL.
- **Mapa del debate:** las caras de los ponentes alrededor de la propuesta, con una flecha por cada «apoya», «matiza» o «rebate» (línea continua, a rayas o a puntos, más gruesa cuanto más se repite).
  - Al pulsar una flecha o una cara se lee lo que se dijo.
  - Se filtra por punto y por ronda.
  - Las caras se arrastran y el mapa se mueve y se amplía.
  - Crece en directo durante el debate.

### Participantes

- **El catálogo de fichas,** en orden alfabético, con buscador por nombre o puesto y filtro por categoría. Cada tarjeta lleva la cara, el nombre, el rol, el modelo y qué consulta. Al convocar, el selector de ponentes usa las mismas tarjetas, el mismo orden y el mismo buscador. Al elegir una se ve entera: qué es, qué le preocupa, qué revisa, cuánto le cuesta cambiar de opinión y con qué modelo de Claude habla.
- **Cada ficha tiene su encargo:** la pregunta que viene a responder, distinta de la de las demás («han pasado seis meses y esto ha salido mal, ¿cuál es la causa más probable?», «si alguien quisiera abusar de esto, ¿por dónde entraría?»). Se ve en la ficha y se cambia en tu copia.
- **Cada ficha dice qué no acepta:** la condición con la que rebate el texto y vota en contra, aunque lo demás esté bien («un fallo que se queda callado», «trabajo sin estimar»). Le da un motivo propio para discrepar, y se edita en el formulario de la ficha.
- **Dos lectoras a fondo:** la desarrolladora sénior y la ingeniera de QA lo leen todo, con modelos y encargos distintos, porque lo que se le escapa a una puede verlo la otra. Al convocar se señala si solo una persona lo lee todo.
- **Cada ficha lee cosas distintas:** marca qué tipos de material lee (documentación, código de interfaz, código de servidor, pruebas, configuración e infraestructura, la lista de ficheros o todo) y solo recibe esos ficheros. Sin nada marcado, opina solo con la pregunta. La app clasifica cada fichero por su nombre y su carpeta, sin IA, y lo muestra en la lista de ficheros. Algunas fichas buscan en internet, cada una algo distinto («qué busca en internet»), solo en su informe previo y tres veces como mucho. Al convocar se avisa si nadie lo lee todo, si alguien no tiene nada que leer en ese proyecto y de quién busca en internet, porque lo que busca sale a un buscador. Las citas de una web quedan como «sin comprobar»: la app no guarda la página.
- **Las fichas de serie no se cambian:** se duplican, y la copia es tuya y se puede cambiar o borrar. Borrar una ficha no cambia las actas en las que habló.
- **Tres formas de crear una ficha, sin IA:** duplicar una del catálogo, rellenar el formulario o escribir solo un texto libre.
- **Exportar e importar** cada ficha como un fichero YAML, con el mismo formato que las de serie.

### Ruegos y preguntas

- **Después del debate,** en la pantalla del acta, se pregunta a la secretaria, que conoce todo el debate y el acta («¿cuál fue el mayor desacuerdo?», «¿quién cambió de opinión y por qué?»), a un participante, que responde en su papel y con lo que dijo, o a todos los ponentes a la vez, con las respuestas una al lado de otra.
- **Una llamada por pregunta,** también al preguntar a todos. No leen los ficheros otra vez: responden con el debate. Cuentan en el gasto de la asamblea, como mucho 20 por asamblea, y nunca cambian el acta.

### El libro de actas

- **Cada proyecto tiene el suyo:** en el menú, bajo el nombre del proyecto, junto a sus asambleas.
- **Todas las actas del proyecto,** de la más reciente a la más antigua y agrupadas por mes, una por línea: su número, la primera frase del resultado y su estado. Se filtran por estado (sin aprobar, aceptadas, rechazadas, decisión pendiente) y se enseñan de 25 en 25.
- **Búsqueda** en la pregunta y en el texto de las actas, sin distinguir mayúsculas ni tildes.
- **Pendiente:** las decisiones que toca revisar y las tareas de las actas aprobadas (vencidas, próximas y sin fecha), cada lista con sus tres primeras. Las tareas se marcan como hechas o se cambia su fecha.
- **Revisar una decisión más adelante:** cada acta aprobada admite una fecha para revisarla y el resultado (salió bien, a medias o mal) con una nota. Llegada la fecha, aparece en «Pendiente».
- **El acta no cambia:** las tareas hechas y el resultado de la decisión se guardan aparte.

### Equipos

- **Grupos de participantes** que se convocan con un clic, por ejemplo «Revisión técnica». Se crean en Participantes, en la pestaña «Equipos», con su nombre y de 1 a 8 participantes.
- **Cada proyecto elige los suyos** en «Editar proyecto», y uno como habitual: sus participantes vienen marcados al convocar. Los demás salen como botones encima de los ponentes.
- Un equipo guarda solo quién va. Si cambias una ficha de serie, el equipo convoca tu copia.

### Bibliotecas

- **Documentos por temas,** reutilizables en varios proyectos: cada biblioteca enlaza una o varias carpetas, por ejemplo una bóveda de Obsidian o la carpeta `docs/` de un repositorio. La app no copia nada: la carpeta es la fuente y se edita fuera.
- **Solo Markdown y texto.** Se saltan las carpetas de herramientas (`.obsidian/`, `.trash/`, `.git/`), los ficheros temporales y los que parecen guardar secretos.
- **Índice sin texto y sin IA:** SQLite FTS5 por apartados, en español y en inglés, sin tildes. El índice guarda las palabras y dónde está cada trozo (fichero, líneas y suma de comprobación), nunca el texto.
- **Al día solo:** las carpetas se revisan al abrir la app, al entrar en Bibliotecas y antes de convocar. Un fichero sin cambios de fecha y tamaño no se abre; uno movido se reconoce por su suma; uno borrado sale del índice. Antes de enviar un trozo se comprueba que su fichero no cambió: nunca se envía un trozo desfasado.
- **Obsoleto:** un documento se marca como obsoleto en la app (el fichero no se toca) y deja de enviarse.
- **En el proyecto** se marcan las bibliotecas que usa; los documentos que se añadan después entran solos. Al convocar se puede desmarcar lo que no venga a cuento.
- **A cada participante, solo lo suyo:** quien lee documentos recibe los trozos que tratan de la pregunta, del orden del día y de lo que le preocupa, con sus números de línea. La asamblea guarda esos trozos tal como se enviaron, así que sus citas se comprueban y el acta sabe qué decía el documento ese día.
- **Quitar, no eliminar:** quitar una carpeta o una biblioteca solo deshace el enlace y su índice. Tus ficheros no se tocan.

### Lo demás

- **Archivar y borrar:**
  - Archivar un proyecto o una asamblea solo la saca de las listas, y se recupera con un botón.
  - Una asamblea sin acta aprobada se puede borrar.
  - Un acta aprobada solo se borra con su proyecto entero, que pide escribir su nombre.
  - Lo borrado se sobrescribe en la base de datos: no queda recuperable en el fichero. Las copias de seguridad hechas antes sí lo conservan.
  - Tus carpetas no se tocan en ningún caso.
- **Conexiones:** la demo, con respuestas de ejemplo marcadas como `[Demo]`, sin cuenta ni gasto, y Claude Code con tu propia sesión. Ver [Conectar la IA](#conectar-la-ia).
- **Solo lectura:** la app solo lee las carpetas del proyecto. No sale de ellas, no sigue enlaces simbólicos y no lee ficheros con secretos: `.env` y sus variantes, claves, certificados, ficheros de credenciales, cualquier fichero que contenga una clave privada o un token reconocible (AWS, GitHub, Anthropic), también en los documentos de las bibliotecas, y las carpetas `.ssh/`, `.aws/`, `.gnupg/`, `.kube/`, `.docker/`, `.azure/` y `.claude/`. La lista de ficheros del proyecto nombra los que se dejan fuera por eso. También nombra los ficheros de texto que no se pueden leer por ser demasiado grandes o no estar en UTF-8.
- **Caras de estilo cómic,** dibujadas en el navegador a partir de una semilla, sin IA. Su expresión cambia según apoyen, maticen o rebatan. Cada ficha dice si sus rasgos son femeninos, masculinos o cualquiera, para que la cara cuadre con el nombre; el resto sale al azar. La cara no se envía al modelo.
- **Modo claro y oscuro,** que se elige al pie del menú (Auto, Claro u Oscuro). La app también funciona en el móvil: en pantallas estrechas, la tabla de opciones del acta pasa a ser una ficha por opción.
- **Base de datos local,** que se crea y se actualiza sola al arrancar.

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

Para abrirla sin escribir el comando, `asamblea shortcut` pone un acceso directo: en Linux, en el menú de aplicaciones y en el escritorio; en macOS, `Asamblea.command` en el escritorio; en Windows, `Asamblea.bat` en el escritorio. La app se abre en una ventana de terminal: al cerrarla se para, y si no puede arrancar (por ejemplo, porque el puerto está ocupado) la ventana se queda abierta con el motivo. Si la app ya está abierta, el acceso directo solo abre el navegador. Probado en Linux; en macOS y Windows todavía no.

Para actualizarla después de traer cambios del repositorio: `pipx install --force ruta/a/asamblea-ia`.

Los datos se guardan en la carpeta de datos de tu usuario, o en la que indiques con `--data-dir` o con la variable `ASAMBLEA_DATA_DIR`. Solo puede haber una Asamblea abierta por carpeta de datos.

### Copia de seguridad

```bash
asamblea backup ~/copias               # deja asamblea-AAAA-MM-DD-HHMM.db en esa carpeta
asamblea restore ~/copias/asamblea-2026-12-23-0130.db
```

La copia lleva todo lo que guarda la app: proyectos, asambleas, actas, tus fichas y tus conexiones. No lleva claves, porque la app nunca las guarda (solo su referencia). Tampoco tus carpetas, que la app solo enlaza, pero sí lo que cada asamblea envió al modelo: el texto de esos ficheros, los prompts y las respuestas. Trátala como tratas ese código; se crea de forma que solo tu usuario pueda leerla. Se puede hacer con la app abierta. Para restaurar hay que cerrarla antes; los datos que había se guardan al lado, por si los necesitas. Una copia hecha con una versión más nueva de la app no se restaura, y unos datos más nuevos que la app no se abren: en los dos casos la app lo dice y no cambia nada.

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

Las pruebas usan un `claude` simulado. Para comprobar las opciones contra el de verdad (gasta una llamada de tu cuenta): `ASAMBLEA_REAL_CLAUDE=1 pytest tests/test_claude_code_real.py -s`. Comprobado con Claude Code 2.1.356.

Para ver una revisión completa con la conexión demo, sin guardar nada:

```bash
asamblea demo                      # sobre un proyecto de ejemplo inventado
asamblea demo --folder ruta/a/tu/código --question "¿Está bien resuelto el login?"
```

Para pasar las pruebas: `pytest`. Para revisar el estilo: `ruff check src tests`. GitHub Actions hace las dos cosas en Linux, Windows y macOS en cada pull request (`.github/workflows/tests.yml`). No las repite al fusionar, porque `main` solo recibe cambios por pull request; se pueden lanzar a mano desde la pestaña Actions.

Las pruebas en el navegador (`tests/browser/`) abren la app de verdad en un Chromium sin ventana: convocan, siguen el debate, piden la palabra y aprueban el acta. Se saltan si no está instalado Playwright. Para activarlas:

```bash
pip install -e ".[dev,browser]"
python -m playwright install chromium
```

## Comprobar si merece la pena

La app se puso a prueba con decisiones de resultado conocido, sin contarle el final, comparando la asamblea con un solo modelo y un buen prompt. En los tres casos el prompt único encontró lo mismo, y de ahí salió el diseño actual: una lectura a fondo primero y la asamblea solo para poner a prueba su propuesta. Los casos eran inventados o conocidos por quien los preparó; falta repetirlo con decisiones reales.

Para hacerlo con las tuyas, en [`docs/evaluation/`](docs/evaluation/) están la [plantilla](docs/evaluation/template.md) para anotar cada caso y el [prompt de referencia](docs/evaluation/baseline-prompt.md). Las fichas rellenas van en `private/`, que no se sube al repositorio.

## Cómo está organizado el código

Un esquema con diagramas de cómo funciona una asamblea y de la arquitectura está en [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md).

El motor (`src/asamblea/engine/`) no depende de la web: se puede usar desde la terminal o desde otro programa. `engine/demo_review.py` es un ejemplo corto de cómo hacerlo.

| Módulo | Qué hace |
|---|---|
| `reviews.py` | Convocar una revisión y lo que hace la persona mientras dura |
| `runner.py` | Ejecuta la revisión paso a paso y la reanuda si se corta |
| `store.py` | Lo que una revisión en marcha escribe en la base de datos |
| `moderator.py` | Reglas sin IA: turnos, enmiendas, recuento y objeciones |
| `effort.py` | Suma, sin IA, las horas del plan y de las enmiendas |
| `citations.py` | Comprobación de citas sin IA |
| `prompts.py` y `schemas.py` | Qué se pide al modelo y qué forma tiene la respuesta |
| `minutes.py` | Acta: sus datos, el borrador, la decisión y la aprobación |
| `minutes_markdown.py` | El texto del acta en Markdown, a partir de esos datos |
| `spending.py` | Lo que gastó una revisión, leído del registro de llamadas |
| `context.py` | Lectura segura de las carpetas del proyecto |
| `state.py` | Todo lo que se sabe de una revisión, leído de la base de datos |
| `connections/` | Conexiones con la IA: la demo y Claude Code |
| `questions.py` | Ruegos y preguntas después del debate |
| `minutes_book.py`, `teams.py`, `templates.py` | Libro de actas, equipos y plantillas |
| `library.py`, `materials.py` | Bibliotecas, y qué tipo de material es cada fichero |
| `backup.py`, `export.py` | Copia de seguridad y descargas |
| `profiles.py`, `tags.py`, `workspaces.py` | Fichas, etiquetas, espacios y proyectos |

La web (`src/asamblea/web/`) solo llama al motor:

| Módulo | Qué hace |
|---|---|
| `app.py` | Junta las rutas, los trabajos en segundo plano y la página |
| `routes/` | La API: catálogo, proyectos, revisiones, libro de actas, bibliotecas, equipos y plantillas |
| `jobs.py` | Ejecuta cada revisión en segundo plano, una sola vez a la vez |
| `events.py` | Pasa lo que ocurre en la revisión a las páginas que la siguen en directo (SSE) |
| `views.py` | Lo que la página necesita para dibujar una revisión |
| `security.py` | Solo atiende en este equipo, exige una cabecera propia en lo que cambia datos, no responde a peticiones de otra web (tampoco de lectura) y no deja que otra página la incruste en un marco |
| `static/` | La página: HTML, CSS y JavaScript sin compilar |

En `static/js/`, `main.js` elige la pantalla según la dirección y `app.js` guarda lo que comparten todas (el espacio, sus proyectos y el actual). Cada pantalla es una carpeta o un fichero, con una pieza por parte de la pantalla: `views/project/` (convocar), `views/connections.js`, `views/room/` (la sala: fases, orden del día, asientos y atril, tu turno, intervenciones), `views/map/` (el mapa del debate: `links.js` saca quién responde a quién y `graph.js` lo dibuja) y `views/minutes/` (el acta); `views/menu.js` es el menú. `theme.js` aplica el modo claro u oscuro antes de pintar la página, `faces.js` dibuja las caras y `dom.js` construye la página sin `innerHTML`, así que el texto de los modelos se muestra siempre como texto, y `screen.js` hace que una pantalla deje de dibujarse cuando sales de ella.

Los textos de la interfaz están en `src/asamblea/texts/es.yaml` y las fichas de serie en `src/asamblea/profiles/`. Las migraciones de la base de datos, en `src/asamblea/engine/migrations/`.

## Lo que falta

- **Conexiones por API** con Claude y OpenAI, con tope en dinero, y varios espacios (por ejemplo, Personal y Trabajo).
- **Asistentes:** muchos perfiles que escuchan y votan sin debatir, sin disparar el gasto.
- **Más formas de participar:** preguntas previas y continuar una asamblea.
- **Listas** de comprobaciones que se asignan a fichas.
- **Más gráficos:** vista por argumento, evolución de posturas y matriz de riesgos.

## Conectar la IA

| Conexión | Qué necesitas | Cómo se paga |
|---|---|---|
| Demo | Nada | Gratis |
| Claude Code | Claude Code instalado y tu propia sesión iniciada | Límites de tu plan |
| API de Claude u OpenAI (más adelante) | Una clave de API | Por uso |

### Claude Code

1. Instala Claude Code e inicia sesión en tu terminal con `claude auth login`.
2. En la app, abre **Conexiones** y añade una de Claude Code. Elige el modelo o deja el que elija Claude Code.
3. Pulsa **Probar**: hace una llamada pequeña. La tarjeta muestra con qué cuenta y organización está iniciada. Si tu Claude Code es anterior a la versión 2.1.355, la más antigua con la que se ha probado la app, la tarjeta lo avisa.
4. En el proyecto, elige la conexión junto al botón de convocar. Ahí se ve también la cuenta que se va a usar.

Cada llamada ejecuta el programa oficial, `claude -p`, en solo lectura:

- Trabaja en una carpeta temporal con una copia de los ficheros que se envían, nunca en la carpeta del proyecto. Se borra al terminar la llamada.
- Solo tiene las herramientas Read, Grep y Glob, en modo `--restricted`: no puede ejecutar nada ni salir de esa carpeta. Además tiene prohibido abrir ficheros con secretos y escribir.
- Lo que todos los ponentes de una ronda reciben igual va junto al prompt del sistema, que Claude Code guarda en caché entre llamadas del mismo modelo: en la ronda de votación, quien habla después de otro con su mismo modelo lee de la caché casi todo.
- Se quitan del entorno `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` y `CLAUDE_CODE_OAUTH_TOKEN`, para que se use tu suscripción.
- Los errores (límite de uso, sesión caducada, política de la organización) se muestran tal cual. La revisión se detiene y se puede reanudar después.

Con suscripción no se paga por llamada, pero se gasta el límite de uso. Como orientación, medido en diciembre de 2026 con una asamblea de cada tipo:

| Qué | Llamadas | Tokens leídos (sin caché) | Tokens escritos | Tiempo |
|---|---|---|---|---|
| Lectura a fondo, proyecto de seis ficheros | 1 | 11 mil | 8 mil | 1 min |
| Lectura a fondo, proyecto de 191 ficheros | 1 | 240 mil | 17 mil | 2,5 min |
| Lectura y asamblea, seis ponentes y dos rondas, proyecto de seis ficheros | 14 | 285 mil | 77 mil | 9 min |

Lo que más gasta son las rondas: cada ponente razona y abre ficheros por su cuenta. Para gastar menos: quédate con la lectura cuando baste, convoca menos ponentes, usa el modo rápido o un modelo económico en las fichas y desmarca los ficheros que no vengan a cuento.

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

Hay dos formas de dar documentos a una asamblea:

- **Bibliotecas** (recomendada para documentos que sirven a varios proyectos): crea una en Bibliotecas, enlaza su carpeta y márcala en el proyecto. Cada participante que lee documentos recibe solo los trozos que tratan del tema.
- **Carpeta del proyecto:** añade la carpeta a las del proyecto y se lee igual que el código, entera si cabe.

En los dos casos la app no copia ni modifica los ficheros. Acepta Markdown y texto. Para convertir un Word o un PDF sencillo:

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
