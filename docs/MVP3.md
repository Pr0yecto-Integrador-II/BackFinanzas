# MVP 3: Ampliación con análisis de imágenes

Estado: **borrador para revisión del humano** (2026-11-23). Nada de este documento está aprobado hasta que su decisión aparezca como **A** en [AI-LOG.md](AI-LOG.md). **Actualización 2026-12-01:** el humano aceptó **D3-04 = B** y resolvió **D3-09** (búsqueda por texto, sin embeddings); HU26 y HU27 pasan a implementarse (backend hecho, ver §5.4 y §9). Las demás decisiones siguen como están en AI-LOG.

Fuentes de verdad: [BLUEPRINT.md](../BLUEPRINT.md) y [AGENTS.md](../AGENTS.md). Este plan sigue el mismo formato que [MVP2.md](MVP2.md). Si algo de aquí contradice esos documentos, mandan ellos y se pregunta.

## 1. Contexto y relación con el MVP 1 y el MVP 2

- **MVP 1:** núcleo offline-first (Dexie + `outbox`, sincronización `push`/`pull`, movimientos, categorías, recurrentes, presupuestos).
- **MVP 2:** voz. El backend emite un token temporal (`POST /speech/token`), el navegador dicta y lee en voz alta, y el dictado termina en un **borrador que el usuario confirma**.
- **MVP 3:** el usuario **fotografía** una compra, un recibo, un comprobante o una libreta, y la app propone uno o varios movimientos. Reutiliza el patrón del MVP 2: servicio externo detrás de un módulo del backend, interpretación en el dominio puro del navegador, confirmación antes de guardar.

El MVP 3 **no cambia** las reglas de negocio, el modelo de datos ni la sincronización, salvo la historia de adjuntos (HU26), que sí los toca: con **D3-04 = B** (aceptada el 2026-12-01) añade la tabla `attachments` y guarda las fotos en el servidor, **fuera del protocolo de sincronización** (los binarios no viajan por `push`/`pull`).

## 2. Cómo se usa la IA en este MVP y qué decide el humano

Este MVP tiene **dos usos distintos de IA**. Conviene no mezclarlos en el registro:

| Uso | Qué es | Dónde queda registrado |
|---|---|---|
| **IA como herramienta de desarrollo** | Claude Code (u otro agente) redacta historias, prompts, código y pruebas | [AI-LOG.md](AI-LOG.md): bitácora de sesiones |
| **IA dentro del producto** | Azure AI Vision lee la imagen (OCR, etiquetas, descripción). Es un servicio externo | Decisiones D3-01 a D3-03, D3-05 |

### Reparto de responsabilidades

| Tema | La IA hace | El humano decide |
|---|---|---|
| Alcance | Propone qué historias salen de las 7 ideas, con prioridad y esfuerzo | Qué entra, qué se pospone, el orden de las entregas |
| Servicio externo | Compara opciones y señala riesgos | Qué proveedor, región, costo y qué datos salen del servidor |
| Dependencias | Pide autorización y justifica | Autoriza o rechaza |
| Modelo de datos y sincronización | Describe el impacto y las alternativas | Aprueba cualquier cambio (`AGENTS.md`: «Cuándo detenerte y preguntar») |
| Código y pruebas | Escribe, ejecuta y reporta | Revisa el diff, confirma que lint, tipos, pruebas y build están en verde |
| Textos de la interfaz y mensajes de error | Redacta | Aprueba el tono y el texto exacto |
| Muestras reales (fotos de recibos, comprobantes, libretas) | No puede inventarlas | Las aporta, anonimizadas |
| Commit, push y merge | Solo si el humano lo pide | Siempre |

### Flujo humano-en-el-bucle de cada historia

1. **El humano** elige la historia y comparte el prompt (sección 6).
2. **La IA** entra en modo plan y propone archivos por capa. **El humano aprueba el plan** (C1).
3. Si aparece una decisión abierta, **la IA se detiene y pregunta** (C2/C3). **El humano responde** y la respuesta se anota en el registro.
4. **La IA implementa** de adentro hacia afuera y ejecuta los comandos de calidad.
5. **La IA entrega el reporte** con el formato de `AGENTS.md` más una entrada para [AI-LOG.md](AI-LOG.md).
6. **El humano revisa el diff, confirma y decide el commit** (C4–C6).

## 3. Objetivos

**General.** Reducir la fricción de registrar gastos cuando no hay un registro cómodo: sin recibo, con comprobante digital, con una libreta o con una factura de servicios.

**Específicos.**
1. Sugerir categoría desde la foto de una compra (idea 1, la de mayor valor).
2. Crear borradores de movimiento desde comprobantes de Nequi, Daviplata o Bancolombia (idea 3) y desde notas manuscritas (idea 2).
3. Proponer una regla recurrente desde una factura de servicios (idea 4).
4. Leer en voz alta lo detectado antes de guardar (idea 6, une MVP 2 y MVP 3).
5. Adjuntar el comprobante y mostrar miniatura (idea 5, HU26) y buscar recibos por texto leído y etiquetas (idea 7, HU27). Ambas **aceptadas el 2026-12-01** (D3-04 = B, D3-09 reabierta y resuelta).

## 4. Decisiones abiertas (las toma el humano)

Cada una trae mi recomendación, pero **ninguna está aceptada**. Responde marcando A o R en [AI-LOG.md](AI-LOG.md) §4.

### D3-01 · Servicio de análisis de imágenes (hallazgo importante)

- **Contexto:** las 7 ideas parten de «Image Analysis 4.0». La documentación pública de Microsoft indica que Image Analysis 4.0 **está deprecado y se retira el 25 de septiembre de 2028**. Además, la descripción (*caption*) 4.0 solo existe en algunas regiones, y la versión 3.2 de *caption* sí está en todas.
- **Por qué importa:** el proyecto es académico y de corta vida, así que 2028 quizá no estorba; pero construir sobre un servicio que ya anuncia su retiro es una deuda que conviene aceptar a conciencia.
- **Opciones:**
  1. Azure AI Vision 4.0 tal cual (OCR *Read*, etiquetas, descripción, objetos). Menor cambio frente a la idea original.
  2. Solo el OCR *Read* de Azure AI Vision (o Document Intelligence para recibos) y **dejar fuera** etiquetas y descripción. Cubre HU22–HU24 y HU26, pero no la idea 1.
  3. Otro servicio con visión, como un modelo multimodal de lenguaje. Cubre la idea 1 con mejor español, pero el costo y la privacidad cambian.
- **Recomendación:** opción 1 para el MVP, con el servicio detrás de un **puerto** (`ImageAnalyzer`) para poder cambiarlo sin tocar dominio ni UI.
- **Lo que no sé y debe probarse (Fase 0):** qué idiomas devuelven etiquetas y descripción (probablemente inglés), qué regiones admiten *caption*, y qué tan bien lee letra manuscrita en español la versión 4.0 (la documentación confirma español manuscrito para *Read* en general, no específicamente para 4.0).

### D3-02 · El backend hace de intermediario

- **Decisión propuesta:** el navegador envía la imagen a `POST /vision/analyze` y el backend llama a Azure. La clave nunca sale del servidor.
- **Razón:** en el MVP 2 se usó un token temporal porque el SDK de voz lo permite. Para visión no lo he confirmado, y un intermediario además deja aplicar límites, tamaño máximo y no registrar la imagen.
- **Costo:** la imagen pasa por nuestro servidor. Es **un servicio externo nuevo**, así que según `AGENTS.md` requiere tu autorización.

### D3-03 · Las imágenes no se guardan en el servidor para analizarlas

- **Decisión propuesta:** el backend procesa la imagen en memoria, devuelve el resultado y la descarta. Nunca se registra en logs ni su contenido ni el texto leído.
- **Razón:** un recibo contiene datos sensibles (comercio, montos, a veces nombres y números de cuenta). `AGENTS.md` prohíbe datos sensibles en logs.
- **Pendiente:** confirmar en las condiciones de Azure cuánto retiene del lado del proveedor y avisar al usuario con un texto de consentimiento (que redactaré, tú apruebas).

### D3-04 · Dónde vive la foto adjunta (HU26)

Es el punto que **cambia el modelo de datos y el protocolo de sincronización**, así que me detengo aquí.

| Opción | Qué implica | Problema |
|---|---|---|
| A. Solo en el navegador (Blob en Dexie) | Una nueva `version(n)` de Dexie, sin servidor | Se pierde en otro dispositivo, y el cierre de sesión borra los datos locales (HU02) |
| B. En el servidor | Almacenamiento de objetos, tabla `attachments`, migración nueva, cambios en `push`/`pull`, subida de archivos sin conexión | Es una historia grande y un servicio más |
| C. No guardar la foto | Se guarda solo el movimiento | No cumple la idea 5 |

- **Recomendación original de la IA:** C para las entregas R1 y R2 y decidir A o B cuando llegue R3.
- **Decisión del humano (2026-12-01): B, en el servidor. Estado A.** Razón: la foto debe verse desde cualquier dispositivo y sobrevivir al cierre de sesión (HU02), cosa que la opción A no logra. Detalles que el humano fijó junto con la decisión:
  - **Almacén:** disco del servidor detrás del puerto `AttachmentStorage` (adaptador `LocalDiskStorage`, carpeta `ATTACHMENTS_DIR`). Se puede cambiar luego a un almacén de objetos (p. ej. Azure Blob) sin tocar dominio ni aplicación.
  - **Fuera del protocolo de sincronización:** los binarios no viajan por `push`/`pull`; hay endpoints REST propios. No se encolan fotos sin conexión (D3-07 se mantiene: subir una foto requiere conexión y un movimiento ya sincronizado).
  - **Privacidad:** solo el dueño ve la foto (404, nunca 403, si no es suya). Borrar la foto o el movimiento elimina el archivo y su miniatura del disco y marca `deleted_at` en la fila.
  - **Límites técnicos** (los puso la IA para no llenar el disco; el humano puede cambiarlos): 4 MB por foto, 200 KB por miniatura, 5 fotos por movimiento.
  - **Efecto sobre D3-03:** D3-03 sigue en P y sigue siendo cierta para `POST /vision/analyze` (no guarda nada). Lo nuevo es que **adjuntar** una foto sí la guarda, por decisión expresa del usuario al adjuntarla.

### D3-05 · La interpretación del texto es determinista

- **Decisión propuesta:** la IA externa solo **lee** la imagen. Convertir texto en monto, fecha, tipo y categoría lo hace código del dominio con reglas y pruebas, igual que el parser de dictado del MVP 2.
- **Razón:** un monto mal interpretado es un error financiero; el código determinista se prueba con valores exactos. Ejemplo: «15.000» → `amount_minor = 1_500_000` (enteros, nunca `float`).
- **Costo:** las reglas por entidad (Nequi, Daviplata, Bancolombia) son frágiles si el banco cambia su pantalla.

### D3-06 · Nada se guarda sin confirmación

- **Decisión propuesta:** el resultado es siempre un **borrador** editable. Las notas manuscritas generan varios borradores que se confirman uno por uno.
- **Razón:** mismo criterio de MVP 2 («guardado automático sin confirmación» fuera de alcance), y el OCR se equivoca.

### D3-07 · Sin conexión se degrada a registro manual

- **Decisión propuesta:** el análisis requiere conexión. Sin ella, la app avisa y deja el registro manual intacto (como en voz). **No** se encolan fotos para analizarlas después.
- **Razón:** encolar imágenes obliga a guardarlas (ver D3-04).

### D3-08 · Cuota de análisis por usuario

- **Propuesta:** límite por hora en Redis, con el `RateLimiter` ya existente, como en voz (30/hora). **El número lo pones tú**, porque depende del costo que quieras asumir y del plan de Azure.

### D3-09 · Búsqueda de recibos (reabierta y resuelta)

- **Propuesta original de la IA:** idea 7 → `Won't` en este MVP, porque la versión con embeddings exige guardar un vector por foto (por ejemplo, con `pgvector`, que es una dependencia y una extensión nuevas), consultas en el servidor que rompen el principio de que la búsqueda es local (HU12), y depende de que las fotos se guarden (D3-04 opción B).
- **Reabierta el 2026-12-01** porque el humano quiere el buscador y D3-04 ya es B.
- **Decisión del humano (2026-12-01): búsqueda por texto OCR y etiquetas, sin embeddings. Estado A.** Razón: el recurso de Azure del proyecto está en `northcentralus`, donde `caption` ya falló (400), y los embeddings multimodales exigen otra dependencia, otra extensión de PostgreSQL y otro servicio. Con texto + etiquetas no hace falta nada nuevo.
- **Cómo queda:** al subir la foto el backend la indexa con el mismo `ImageAnalyzer` de HU20 y guarda un `search_text` normalizado (minúsculas, sin tildes; OCR + etiquetas + descripción si la hay), calculado en el dominio como `name_key`. La consulta separa palabras y exige todas (Y); cada palabra se amplía con etiquetas en inglés de un diccionario español → inglés del dominio («restaurante» → `restaurant`, `food`…). Coincidencia por `ILIKE` sobre las filas del usuario (pocas por usuario): **sin `pgvector`, sin extensión nueva, sin dependencia nueva**.
- **Límites conocidos:** la búsqueda depende de la calidad del OCR y de las etiquetas de Azure (en inglés); el diccionario es una aproximación y se afinará con muestras reales (D3-10). La coincidencia es por subcadena (`bus` también encuentra «business»).

### D3-10 · Muestras reales

- **Lo que necesito de ti:** 20 a 30 imágenes **anonimizadas**: capturas de Nequi, Daviplata y Bancolombia (con «Enviaste» y «Recibiste»), fotos de libretas manuscritas, una factura de servicios y fotos de compras. Sin ellas, las reglas de la idea 3 y 2 serían adivinanzas.

## 5. Historias propuestas

Numeración continúa desde HU19 (MVP 2). Clasificación, MoSCoW y esfuerzo son **propuestas de la IA**; el humano las valida. Escala igual que [BLUEPRINT.md](../BLUEPRINT.md) (Puntos IA 0–5, esfuerzo 1–10).

### 5.1. Mapa

| Módulo | HU | Historia | Idea | Fase | Depende de |
|---|---|---|---|---|---|
| 7. Imágenes | HU20 | Autorización y análisis seguro de imágenes | – | MVP3-R1 | HU02, D3-01 a D3-03 |
| 7. Imágenes | HU21 | Foto de la compra → categoría sugerida ⭐ | 1 | MVP3-R1 | HU04, HU08, HU20 |
| 7. Imágenes | HU25 | Escuchar lo detectado antes de guardar | 6 | MVP3-R1 | HU18, HU21 |
| 7. Imágenes | HU22 | Comprobante de Nequi, Daviplata o Bancolombia → borrador | 3 | MVP3-R2 | HU04, HU05, HU20, D3-10 |
| 7. Imágenes | HU23 | Notas manuscritas → varios borradores | 2 | MVP3-R2 | HU04, HU20, D3-10 |
| 7. Imágenes | HU24 | Factura de servicios → regla recurrente propuesta | 4 | MVP3-R2 | HU09, HU20 |
| 7. Imágenes | HU26 | Recibo adjunto como comprobante con miniatura | 5 | MVP3-R3 | HU04, HU20, D3-04 (A, opción B) |
| 7. Imágenes | HU27 | Buscar recibos por texto leído y etiquetas | 7 | MVP3-R3 | HU26, D3-09 (A, texto + etiquetas) |

### 5.2. Clasificación y estimación

| HU | Puntos IA | Clasificación | MoSCoW | Esfuerzo | Justificación |
|---|---:|---|---|---:|---|
| HU20 | 3 | Híbrida | Must | 5 | Mismo patrón que HU16, pero maneja imágenes: tamaño y tipo máximos, tiempos, privacidad y dependencia externa nueva |
| HU21 | 3 | Híbrida | Must | 6 | La tabla de mapeo es simple; la calidad depende de lo que devuelva el servicio, y las categorías son personalizables (HU08) |
| HU25 | 4 | Principalmente con IA | Should | 3 | Reutiliza el sintetizador de HU18 con un formateador puro |
| HU22 | 2 | Híbrida | Should | 7 | Reglas por entidad, frágiles; requiere muestras reales |
| HU23 | 2 | Híbrida | Could | 8 | La precisión del OCR manuscrito es incierta; varios borradores y confirmación uno por uno |
| HU24 | 3 | Híbrida | Could | 6 | Debe encajar con las reglas de HU09; la fecha límite no es la fecha de inicio |
| HU26 | 2 | Híbrida | Could | 9 | Cambia el modelo de datos (tabla `attachments`, almacén en disco); fuera del protocolo de sincronización |
| HU27 | 3 | Híbrida | Could | 5 | Antes `Won't` con embeddings (esfuerzo 9); con texto + etiquetas reutiliza HU20 y HU26 y no añade dependencias |

### 5.3. Reglas comunes a todas las historias

1. **Dinero:** entero en centavos (`amount_minor`). Se interpreta el formato colombiano: «45.900» son 45 900 pesos = `4_590_000`. Nunca `float`.
2. **Borrador, no movimiento:** ningún análisis crea un movimiento por sí solo (D3-06).
3. **Una sola ruta de guardado:** el borrador confirmado pasa por la misma validación de HU04/HU05 y se guarda en Dexie y en el `outbox` en **la misma transacción**.
4. **Fecha:** se valida con `Clock`; una fecha leída del recibo que sea futura se rechaza o se ajusta con aviso, nunca se guarda tal cual.
5. **Tipo:** el tipo del movimiento debe coincidir con el de la categoría (HU04/HU05).
6. **Privacidad:** el backend no registra imagen ni texto leído; el frontend no los envía a ningún otro servicio.
7. **Degradación:** sin conexión, sin permiso de cámara o con el servicio caído, el registro manual sigue funcionando.
8. **Accesibilidad:** resultados y errores en regiones `aria-live`; todo flujo con foto tiene alternativa manual.

### 5.4. Detalle por historia

El detalle completo (reglas numeradas, escenarios Gherkin y casos límite) lo genera el **Prompt P1** de la sección 6 y se pega aquí en cuanto el humano lo revise. Mientras tanto, los resúmenes:

- **HU20.** `POST /vision/analyze` recibe una imagen (JPEG, PNG; tamaño máximo a definir), exige sesión, aplica la cuota de D3-08 y devuelve `{ocr_lines, tags, caption, objects}` normalizado. 401 sin sesión, 413 si es muy grande, 415 si el tipo no es admitido, 429 sin cuota y 503 si el servicio falla o no está configurado. No guarda nada.
- **HU21.** Foto → etiquetas y descripción → tabla de mapeo (`food` → Alimentación, `car`/`fuel` → Transporte, `medicine` → Salud, entre otras) → **categoría sugerida** entre las del usuario, resuelta por `name_key`. Si la categoría no existe o no hay coincidencia, no se sugiere nada. El usuario siempre puede cambiarla.
- **HU25.** «Recibo de Éxito, total cuarenta y cinco mil novecientos pesos». Formateador puro en el dominio; el sintetizador del MVP 2 lo reproduce. El botón es opcional, nunca automático.
- **HU22.** Texto del comprobante → reglas por entidad. «Enviaste» → gasto; «Recibiste» → ingreso. Si no se reconoce la entidad o el texto es ambiguo, borrador vacío con aviso.
- **HU23.** Líneas de la libreta («almuerzo 15.000», «bus 2.950», «arriendo 900.000») → un borrador por línea con monto válido; las líneas sin monto se muestran y se descartan.
- **HU24.** Valor y fecha límite de una factura → regla propuesta, que el usuario edita y confirma en el módulo de recurrentes.
- **HU26.** Foto adjunta a un movimiento, guardada en el servidor (detalle abajo).
- **HU27.** Buscador de comprobantes por texto leído y etiquetas (detalle abajo).

#### HU26. Foto adjunta a un movimiento

> Como usuario, quiero adjuntar la foto del comprobante a un movimiento y verla después, para tener la prueba junto al gasto.

**Contexto.** D3-04 = B. Backend implementado el 2026-12-01 (módulo `attachments`); el frontend aún no. No cambia el protocolo de sincronización: los binarios van por endpoints REST propios y requieren conexión (D3-07).

**Reglas**

1. **Solo sobre un movimiento propio, activo y ya sincronizado.** Un movimiento ajeno, inexistente o eliminado responde 404 (`TRANSACTION_NOT_FOUND`). El frontend debe sincronizar antes de adjuntar.
2. **Subida:** el cuerpo es la imagen cruda (sin `multipart`, sin dependencias nuevas) y la cabecera `X-Attachment-Id` lleva el UUID que genera el cliente. **Idempotente:** reintentar con el mismo id devuelve 200 con los mismos metadatos, sin duplicar el archivo ni gastar cuota. Un id ya usado por otro usuario, otro movimiento o una foto eliminada responde 422 (`ATTACHMENT_ID_IN_USE`).
3. **Tipo por *magic bytes*, no por la cabecera ni la extensión:** JPEG, PNG o WebP. Bytes falsos con cabecera de imagen, GIF o PDF → 415 (`UNSUPPORTED_ATTACHMENT`); cuerpo vacío → 415 (`EMPTY_ATTACHMENT`). El tipo declarado debe coincidir con el real.
4. **Límites:** 4 MB por foto (`ATTACHMENT_MAX_BYTES`; 413 `ATTACHMENT_TOO_LARGE`, también si el cuerpo llega en trozos sin `Content-Length`), 5 fotos por movimiento (`ATTACHMENT_MAX_PER_TRANSACTION`; 422 `ATTACHMENT_LIMIT_REACHED`; borrar una libera un lugar) y 200 KB por miniatura (`ATTACHMENT_THUMBNAIL_MAX_BYTES`; 413 `THUMBNAIL_TOO_LARGE`).
5. **Miniatura:** la genera el navegador (JPEG pequeño) y la sube con `PUT /attachments/{id}/thumbnail`; subirla de nuevo la reemplaza. No hay procesamiento de imagen en el servidor (sin Pillow).
6. **Almacenamiento:** el archivo va a disco detrás del puerto `AttachmentStorage`. La clave es `<user_id>/<attachment_id>.img` (y `.thumb`): solo UUIDs, **nunca el nombre del cliente**. El almacén rechaza `..`, rutas absolutas, símbolos y enlaces simbólicos que salgan de la carpeta. Las escrituras son atómicas (temporal + renombrar) y con permisos 0600/0700.
7. **Privacidad:** solo el dueño. Foto ajena, inexistente o eliminada → siempre 404 (`ATTACHMENT_NOT_FOUND`), con el mismo cuerpo, nunca 403. Las descargas llevan `Cache-Control: private, no-store` y `X-Content-Type-Options: nosniff`. Las respuestas JSON no exponen claves de almacenamiento, `user_id` ni el texto indexado.
8. **Borrado:** `DELETE /attachments/{id}` elimina **de verdad** el archivo y la miniatura del disco y marca `deleted_at` en la fila; es idempotente para el dueño (204). Borrar un movimiento por `sync/push` (`delete`) borra sus fotos de la misma forma, dentro de la misma transacción de base de datos (gancho `TransactionDeletedHook` de `transactions`, conectado en `composition.py`). Esto es una **excepción deliberada** a «borrado siempre lógico» de `AGENTS.md`: los adjuntos no son sincronizables y el archivo es dato sensible (ver §7).
9. **Indexado opcional:** al subir, el backend llama a `ImageAnalyzer` (HU20) con la misma cuota por usuario (`vision:analyze:<user_id>`, 30/hora). Si Azure falla, no hay clave o se agotó la cuota, **la foto se guarda igual** con `indexed=false` y la respuesta sigue siendo 201/200. Nunca se registra el texto leído ni los bytes.

**Endpoints** (todos exigen sesión; `user_id` solo del token): ver el contrato completo en el reporte de la sesión y en `backend/openapi.json`.

| Método y ruta | Éxito | Errores |
|---|---|---|
| `POST /transactions/{transaction_id}/attachments` | 201 (200 si es reintento) | 401, 404, 413, 415, 422 |
| `GET /transactions/{transaction_id}/attachments` | 200 lista | 401, 404 |
| `GET /attachments/{attachment_id}` | 200 bytes | 401, 404 |
| `PUT /attachments/{attachment_id}/thumbnail` | 200 metadatos | 401, 404, 413, 415 |
| `GET /attachments/{attachment_id}/thumbnail` | 200 bytes JPEG | 401, 404 |
| `DELETE /attachments/{attachment_id}` | 204 | 401, 404 |

**Escenarios** (cada uno tiene prueba; ver el reporte)

```gherkin
Escenario: Adjuntar una foto
  Dado un movimiento propio sincronizado
  Cuando subo un JPEG de 1 200 bytes con X-Attachment-Id = A
  Entonces recibo 201 con indexed=true y has_thumbnail=false
  Y el archivo existe en el disco bajo <user_id>/A.img

Escenario: Reintento idempotente
  Cuando subo otra vez con el mismo X-Attachment-Id
  Entonces recibo 200 con los mismos metadatos y sigue habiendo un solo archivo

Escenario: Azure caído
  Dado que Azure responde 503
  Cuando subo una foto válida
  Entonces recibo 201 con indexed=false y la foto se puede descargar

Escenario: Foto falsa
  Cuando subo bytes de un PDF con Content-Type image/jpeg
  Entonces recibo 415 UNSUPPORTED_ATTACHMENT y no se guarda nada

Escenario: Otro usuario
  Cuando otro usuario pide GET, DELETE, PUT de miniatura o la lista de esa foto
  Entonces recibe 404 en todos los casos y el archivo sigue intacto

Escenario: Borrar el movimiento
  Cuando se envía por sync un delete del movimiento
  Entonces sus fotos y miniaturas desaparecen del disco y sus filas quedan con deleted_at
```

**Casos límite.** Sexta foto → 422; foto exactamente de 4 MB → se acepta; cuerpo de 4 MB + 1 → 413; movimiento revivido por un `upsert` posterior no recupera sus fotos; si la fila existe pero el archivo se perdió, la descarga responde 404.

**Fuera de alcance.** Encolar fotos sin conexión; cifrado en reposo; compartir fotos entre usuarios; Azure Blob; recortar o procesar imágenes en el servidor; borrado de cuenta (no existe `DELETE /me`, así que no hay nada que enganchar: pendiente anotado).

#### HU27. Buscador de comprobantes

> Como usuario, quiero buscar mis comprobantes por lo que dice el recibo o por lo que se ve en la foto, para encontrar un gasto sin recordar la fecha.

**Contexto.** D3-09 = texto OCR + etiquetas, sin embeddings. Depende de HU26 (las fotos y su `search_text`).

**Reglas**

1. `GET /attachments/search?q=…`, con sesión. `q` de 1 a 100 caracteres; cualquier otro parámetro (p. ej. `user_id`) → 422.
2. **Normalización** (dominio, como `name_key`): minúsculas, sin tildes, solo letras y dígitos separados por un espacio. «Éxito» y «exito» son lo mismo; «45.900» se busca como las palabras «45» y «900».
3. **Palabras:** se descartan las de una sola letra y las repetidas; máximo 8. Si no queda ninguna (vacía, solo símbolos como `!!!`, `%`, una letra) → 422 `INVALID_SEARCH_QUERY`.
4. **Coincidencia:** **Y** entre palabras y **O** entre las variantes de cada palabra (la palabra tal cual más sus etiquetas en inglés del diccionario). Por subcadena sobre `search_text` con `ILIKE` escapado: `%` y `_` no son comodines.
5. **Diccionario español → etiquetas** (`domain/vocabulary.py`): p. ej. `restaurante` → `restaurant`, `food`, `dining`, `meal`; `gasolina` → `gas station`, `fuel`, `gas`, `petrol`; `farmacia` → `pharmacy`, `drugstore`, `medicine`, `pill`. Admite plurales simples (`restaurantes`, `buses`).
6. **Resultado:** lista de `{attachment_id, transaction_id}` ordenada de la foto más reciente a la más antigua (`created_at`), **tope 50**. Solo fotos vigentes del usuario; las no indexadas (`indexed=false`) no aparecen.
7. **Texto indexado:** OCR + etiquetas + descripción, normalizado y de máximo 4 000 caracteres; nunca sale en respuestas ni en logs.

```gherkin
Escenario: Buscar con una palabra en español
  Dado una foto indexada con la etiqueta «food» y el texto «TOTAL 45.900»
  Cuando busco «restaurante»
  Entonces obtengo esa foto y su movimiento

Escenario: Todas las palabras deben coincidir
  Cuando busco «restaurante 999»
  Entonces obtengo una lista vacía

Escenario: Consulta sin palabras útiles
  Cuando busco «!!!»
  Entonces recibo 422 INVALID_SEARCH_QUERY

Escenario: Solo lo mío
  Cuando otro usuario busca «pizza»
  Entonces obtiene una lista vacía
```

**Casos límite.** Más de 50 coincidencias → las 50 más recientes; foto borrada o de un movimiento eliminado → no aparece; sin conexión el buscador no funciona (es de servidor) y la UI debe avisarlo.

**Fuera de alcance.** Embeddings y `pgvector`; búsqueda por descripción libre («algo azul»); corrección ortográfica; búsqueda dentro de los movimientos (HU12 sigue siendo local).

## 6. Prompts

> **Uso.** Cada prompt es autocontenido para un agente abierto en la raíz del repositorio. Una historia por sesión. El backend vive en BackFinanzas; las tareas de Angular/Dexie viven en **FrontFinanzas**. Conforme a `CLAUDE.md`, cada sesión **empieza en modo plan y espera aprobación**.
>
> **Orden:** Fase 0 → P1 → HU20 → HU21 → HU25 → (R2) HU22 → HU23 → HU24 → (R3, con D3-04 = B aceptada) HU26 → HU27.
>
> **Cada prompt termina con el mismo contrato de salida**, que incluye una entrada para [AI-LOG.md](AI-LOG.md). Así el registro del uso de IA se alimenta solo.

### 6.0. Buenas prácticas aplicadas (heredadas de [PROMPTS.md](PROMPTS.md))

Etiquetas XML consistentes, rol único, documentos arriba y tarea al final, razón entre paréntesis en cada restricción, condiciones de parada que obligan a preguntar, criterios de verificación y ejemplos. No se repiten aquí las fuentes: están en `PROMPTS.md` §1.

### 6.1. Bloque común de salida (se pega al final de cada prompt)

```xml
<output_format>
1. Primero, en modo plan: archivos a crear o modificar por capa, decisiones abiertas que necesito del humano y riesgos. Espera aprobación antes de escribir código.
2. Al terminar, el reporte de `AGENTS.md` (Historia, Cambios, Pruebas, Criterios de aceptación → prueba, Comandos ejecutados, Pendientes).
3. Una entrada para `docs/AI-LOG.md` con estas columnas: Fecha | Herramienta y modelo | Qué pidió el humano | Qué produjo la IA | Qué debe revisar el humano | Resultado.
4. Una lista «Decisiones que tomé por mi cuenta» (si hubo alguna) para que el humano las acepte o las rechace. Si no hubo, escribe «Ninguna».
</output_format>

<stop_conditions>
Detente y pregunta si: una decisión D3-xx de la que depende esta historia sigue en estado P; necesitas una dependencia nueva; la solución cambia el modelo de datos, el protocolo de sincronización o una regla del Blueprint; o una prueba existente falla por algo que no tocaste.
</stop_conditions>
```

### 6.2. Fase 0: spike de viabilidad (el humano aporta las muestras)

```xml
<role>
Eres un ingeniero de datos que evalúa servicios de visión con rigor: mides antes de afirmar.
</role>

<context>
El MVP 3 de una app de gastos personales en COP depende de que un servicio de visión lea recibos, comprobantes y letra manuscrita en español, y devuelva etiquetas útiles para clasificar compras. Hay decisiones abiertas (D3-01, D3-03) que dependen de estos resultados. Esto es un spike: no se toca el código de la aplicación.
</context>

<documents>
- `docs/MVP3.md` §4 (D3-01, D3-03, D3-10).
- La carpeta de muestras anonimizadas que indique el humano.
</documents>

<task>
Escribe un script aislado, fuera de `backend/app` (por ejemplo en el directorio temporal), que envíe cada muestra al servicio y produzca una tabla: tipo de muestra, líneas OCR leídas, etiquetas, descripción, y si el monto y la fecha se leyeron correctamente (el humano los marca). Termina con un informe de 1 página: qué funciona, qué no, idiomas devueltos, región usada, latencia, y una recomendación sobre D3-01.
</task>

<constraints>
- No agregues dependencias al proyecto (el script usa lo ya instalado o `curl`). Una dependencia nueva requiere autorización.
- La clave se lee de una variable de entorno, jamás se escribe en archivos ni en el informe (secretos).
- No envíes muestras que el humano no haya marcado como anonimizadas (datos sensibles).
- No afirmes capacidades que no hayas medido: si algo no se probó, di «no probado».
</constraints>

<verification>
- [ ] Cada muestra aparece en la tabla.
- [ ] El informe distingue lo medido de lo supuesto.
- [ ] Ninguna clave ni imagen quedó dentro del repositorio.
</verification>
```
Agrega el bloque de §6.1.

### 6.3. P1: generar el detalle de las historias

```xml
<role>
Eres un analista de producto senior en finanzas personales, con experiencia en historias Connextra, reglas verificables y escenarios Gherkin. Escribes en español claro y preciso.
</role>

<context>
El MVP 3 añade análisis de imágenes a una PWA de gastos personales offline-first. Las historias HU20–HU27 ya tienen resumen, prioridad y esfuerzo propuestos. Falta el detalle para que un agente de código implemente cada una sin adivinar.
</context>

<documents>
- `docs/MVP3.md` completo (§4 decisiones y §5 historias).
- `docs/MVP2.md` solo la sección `#### HU17` como modelo de formato.
- `BLUEPRINT.md` solo `#### HU04` y `#### HU05`.
- `AGENTS.md`.
</documents>

<task>
Redacta el detalle de HU20, HU21, HU22, HU23, HU24 y HU25. Para HU26 y HU27 escribe solo «Bloqueada: ver D3-04» y «Aplazada: ver D3-09».
</task>

<instructions>
Cada historia, en este orden: encabezado `#### HUxx. Título`; frase Como / quiero / para en cita; contexto; reglas numeradas (tablas para campos) indicando si requiere conexión; criterios Gherkin con valores exactos (montos en centavos, fechas, textos de mensajes); casos límite; fuera de alcance; tareas técnicas por capa (Backend, Frontend, Contrato y calidad).
Mínimo 4 escenarios Gherkin por historia: camino feliz, ambigüedad o error de lectura, fallo de permisos o servicio, y sin conexión.
Respeta las reglas comunes de `MVP3.md` §5.3 y las decisiones D3-05 a D3-07.
</instructions>

<constraints>
- Si una decisión D3-xx de la que depende una historia está en estado P, **no la resuelvas**: escribe la historia con la suposición explícita y márcala «Supuesto, pendiente de decisión».
- No inventes reglas fuera de lo pedido: lo no pedido va en «Fuera de alcance» (evita construir de más).
- Ningún escenario usa «un monto» o «un mensaje»: usa números y textos exactos.
- Ejemplos de comprobantes de Nequi, Daviplata o Bancolombia: usa texto inventado y marca que debe sustituirse por muestras reales (D3-10); no copies formatos que no hayas visto.
</constraints>

<verification>
- [ ] Cada historia tiene ≥ 4 escenarios y casos límite.
- [ ] Ningún escenario guarda un movimiento sin confirmación.
- [ ] Todos los montos son enteros en centavos.
</verification>
```
Agrega el bloque de §6.1.

### 6.4. HU20: backend, módulo `vision`

```xml
<role>
Eres un ingeniero backend senior en Python 3.12, FastAPI, Pydantic v2, Redis y arquitectura hexagonal. Escribes código tipado (`mypy --strict`), probado y seguro por defecto. Sigues `AGENTS.md` al pie de la letra.
</role>

<context>
Repositorio BackFinanzas. Módulos existentes: auth, categories, transactions, recurring, budgets, sync, speech. El MVP 3 añade análisis de imágenes. HU20 es habilitadora: HU21–HU25 dependen de su contrato.
Piezas que DEBES reutilizar: `Clock`, el `RateLimiter` de auth (como hizo `speech`), la dependencia que resuelve el usuario del JWT, `Settings`, `composition.py`, `main.py`, el manejador de errores de `app/shared/errors.py` y `scripts/export_openapi.py`. Usa el módulo `speech` como modelo de estructura.
</context>

<documents>
- `docs/MVP3.md` §4 (D3-01, D3-02, D3-03, D3-08) y la sección HU20 una vez generada por P1.
- `docs/MVP2.md` §6.2–6.4 (cómo se hizo `speech`).
- `AGENTS.md`.
</documents>

<task>
Implementa `POST /vision/analyze`: recibe una imagen, exige sesión, aplica la cuota por usuario, llama al servicio de visión mediante un puerto y devuelve `{ocr_lines, tags, caption, objects}` normalizado. No persiste nada.
</task>

<instructions>
Dentro hacia fuera, con pruebas junto al código:
1. Configuración opcional (`app/config.py`, `.env.example` con valores vacíos): clave (`SecretStr`), endpoint/región, timeout, tamaño máximo de imagen, cuota por hora.
2. Dominio: dataclass inmutable `ImageAnalysis`; errores propios (`VisionUnavailableError` 503, `VisionRateLimitError` 429, `ImageTooLargeError` 413, `UnsupportedImageError` 415). Sin imports de FastAPI, Pydantic ni httpx.
3. Aplicación: puerto `ImageAnalyzer(Protocol)` y caso de uso `AnalyzeImage.execute(user_id, image: bytes, content_type: str)`. Valida tipo y tamaño **antes** de gastar cuota o llamar al servicio; la cuota cuenta cada intento, también los que terminan en 503 (como en `speech`).
4. Infraestructura: adaptador del servicio elegido en D3-01. Traduce credenciales ausentes, timeout, error de red y status distinto de 200 a `VisionUnavailableError`. Valida el tipo real por los primeros bytes, no solo por la cabecera.
5. API: `multipart/form-data` con un único archivo; `user_id` solo del JWT; `Cache-Control: no-store`; errores `{code, message}` en español.
6. Composición, registro del router y `openapi.json` regenerado.
</instructions>

<constraints>
- **Detente y pide autorización** si necesitas una dependencia nueva (por ejemplo, `python-multipart` para subir archivos) o si D3-01/D3-02/D3-03 siguen en P (servicio externo nuevo).
- Nunca registres en logs la imagen, el texto leído, la clave ni el nombre del archivo (datos sensibles).
- La imagen se procesa en memoria y se descarta; no hay tablas, migraciones ni almacenamiento (D3-03).
- Esquemas con `extra="forbid"` y límites; cualquier campo extra → 422.
- Sin `datetime.now()` en dominio ni aplicación.
</constraints>

<verification>
- [ ] `uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest` en verde.
- [ ] Pruebas para 200, 401, 413, 415, 422, 429 y 503, y para «el servicio caído consume cuota».
- [ ] Una prueba de seguridad comprueba que clave, imagen y texto leído no aparecen en los logs.
- [ ] `scripts/export_openapi.py --check` en verde.
</verification>
```
Agrega el bloque de §6.1.

### 6.5. HU21 y siguientes: frontend (FrontFinanzas)

Plantilla base. Se sustituyen los campos entre `{{ }}` con la tabla de §6.6.

```xml
<role>
Eres un ingeniero frontend senior en Angular (standalone, `OnPush`, signals, `inject()`), Dexie y diseño de dominio puro. Escribes código tipado y probado, accesible (WCAG AA) y sigues `AGENTS.md`.
</role>

<context>
Repositorio FrontFinanzas. El MVP 3 añade análisis de imágenes. El cliente de la API se regenera con `ng-openapi-gen` desde `backend/openapi.json` (HU20 ya está hecha). Reutiliza el patrón del dictado del MVP 2: adaptador del servicio, parser puro en el dominio, borrador editable, y guardado en Dexie + `outbox` en una sola transacción.
</context>

<documents>
- `docs/MVP3.md` §4, §5.3 y la sección {{HU}} generada por P1.
- `docs/MVP2.md` §4.3 HU17 y §6.6 (cómo quedó el dictado).
- `AGENTS.md`.
</documents>

<task>
Implementa {{HU}}: {{TAREA}}
</task>

<instructions>
Dominio → repositorio → página y componentes:
1. **Dominio puro** (sin Angular ni Dexie ni `Date` del sistema): {{DOMINIO}}. Montos en `amount_minor` entero; formato colombiano «45.900». Fechas con `Clock` inyectado.
2. **Adaptador**: el componente nunca usa `HttpClient`; todo pasa por un repositorio sobre el cliente generado.
3. **UI**: el resultado es un borrador editable; cámara o archivo; estados de carga, error y sin conexión en regiones `aria-live`; alternativa manual siempre disponible.
4. **Guardado**: el borrador confirmado pasa por la misma validación y servicio de HU04/HU05.
</instructions>

<constraints>
- Ningún movimiento se guarda sin confirmación (D3-06).
- Sin `innerHTML` con texto leído de la imagen ni `bypassSecurityTrust*` (el texto de un recibo es entrada no confiable).
- No se envía la imagen a ningún servicio distinto del backend propio.
- Sin conexión: mensaje claro y registro manual intacto (D3-07); no se encolan fotos.
- Sin dependencias nuevas sin autorización.
- {{RESTRICCION}}
</constraints>

<verification>
- [ ] `npm run lint && npm run test:ci && npm run build` en verde.
- [ ] Cada criterio Gherkin de {{HU}} tiene una prueba nombrada.
- [ ] Pruebas del dominio con montos exactos (por ejemplo, «15.000» → `1_500_000`).
</verification>
```
Agrega el bloque de §6.1.

### 6.6. Parámetros por historia

| HU | `{{TAREA}}` | `{{DOMINIO}}` | `{{RESTRICCION}}` |
|---|---|---|---|
| HU21 | Fotografiar una compra y obtener una categoría sugerida | Tabla de mapeo etiqueta → clave de categoría por defecto; resolución a la categoría del usuario por `name_key`; elección de la mejor coincidencia | Si el usuario no tiene la categoría sugerida, no se inventa ni se crea una (HU08) |
| HU25 | Escuchar en voz alta lo detectado antes de guardar | Formateador de «Recibo de {comercio}, total {monto en letras} pesos» a partir del borrador | Reutiliza el sintetizador de HU18; la lectura nunca es automática |
| HU22 | Crear un borrador desde un comprobante de Nequi, Daviplata o Bancolombia | Reglas por entidad: «Enviaste» → gasto, «Recibiste» → ingreso; extracción de monto, fecha y destinatario | **Usa las muestras reales de D3-10**; si falta alguna entidad, déjala fuera y repórtalo |
| HU23 | Convertir una libreta manuscrita en varios borradores | Separación por líneas y extracción de «concepto + monto» | Las líneas sin monto válido se muestran como descartadas; se confirma de a una |
| HU24 | Proponer una regla recurrente desde una factura de servicios | Extracción de valor y fecha límite; construcción de una regla compatible con HU09 | La fecha límite no es la fecha de inicio: el humano elige la frecuencia. No se crea la regla sin confirmación |
| HU26 | Adjuntar el recibo al movimiento con miniatura y buscar comprobantes (HU27) | Sin dominio nuevo de dinero; la miniatura sale del mismo canvas del redimensionador | D3-04 **aceptada = B** (2026-12-01): el contrato del backend está en §5.4; requiere conexión y un movimiento ya sincronizado (llamar a `sync()` antes); la foto se muestra con `HttpClient` + `blob` (el `<img src>` no envía el Bearer) y se revoca el `objectURL` al destruir el componente |

## 7. Cambios de reglas que propongo (no aplicados)

Conforme a `CLAUDE.md`, no los guardo solo en mi memoria. **Ninguno está aplicado**; los apruebas tú:

1. **`AGENTS.md`, «Cuándo detenerte y preguntar»:** añadir «El análisis de imágenes envía datos personales a un servicio externo» como motivo de parada.
2. **`AGENTS.md`, «Seguridad»:** añadir «Sin imágenes ni texto leído de ellas en logs».
3. **`BLUEPRINT.md`, §5 (stack):** si D3-01 se acepta, listar el servicio de visión.
4. **`AGENTS.md`, nueva sección «Registro de IA»:** cada sesión añade su entrada a `docs/AI-LOG.md`.
5. **`BLUEPRINT.md` §6 (modelo de datos) y `AGENTS.md` «Contexto»:** documentar la tabla `attachments` (no sincronizable: sin `version` ni trigger `sync_touch`) y que las fotos viven en el disco del servidor (`ATTACHMENTS_DIR`) detrás del puerto `AttachmentStorage`, fuera de `push`/`pull`. Respaldar esa carpeta junto con la base de datos.
6. **`AGENTS.md`, «Borrado»:** aclarar que «borrado siempre lógico» aplica a los datos **sincronizables**; los adjuntos marcan `deleted_at` **y además eliminan físicamente** el archivo y la miniatura (es dato sensible y no hay marcas de borrado que proteger, porque no se sincroniza).
7. **`BLUEPRINT.md` §7 (API):** añadir los endpoints `POST|GET /transactions/{id}/attachments`, `GET|DELETE /attachments/{id}`, `PUT|GET /attachments/{id}/thumbnail` y `GET /attachments/search` (contrato en `backend/openapi.json`), y la cabecera `X-Attachment-Id`.
8. **CORS (`BLUEPRINT.md`/`AGENTS.md`):** `allow_methods` pasa de `GET, POST` a `GET, POST, PUT, DELETE` y `allow_headers` añade `X-Attachment-Id`. Es el único cambio de CORS.
9. **`AGENTS.md`, «Errores de dominio»:** añadir `NotFoundError` → 404 (recurso inexistente o ajeno; nunca 403 para no revelar existencia) en `app/shared/errors.py`.
10. **`AGENTS.md`, «Seguridad»:** «Sin texto leído de imágenes, ni bytes de fotos, en logs» (ya propuesto en 2) y «las claves de almacenamiento se construyen solo con UUIDs, nunca con nombres que vengan del cliente».
11. **Consentimiento (propuesta de la IA, sin pantalla nueva):** un texto breve al adjuntar la primera foto, p. ej. «La foto se guarda en nuestro servidor, solo tú puedes verla y se borra con el movimiento». El humano aprueba el texto exacto.
12. **Borrado de cuenta:** no existe `DELETE /me`; cuando se construya deberá borrar también la carpeta `<user_id>/` del almacén y las filas de `attachments`.

## 8. Plan de fases

| Fase | Contenido | Responsable | Puerta de salida |
|---|---|---|---|
| 0 | Muestras anonimizadas (D3-10), spike de viabilidad y decisión D3-01 | Humano aporta, IA mide | Informe del spike y D3-01 en A o R |
| 1 | Revisión de este documento, P1 y decisiones D3-02, D3-03, D3-05 a D3-08 | IA redacta, humano decide | Historias HU20–HU25 detalladas; decisiones en A |
| 2 | HU20 (backend) | IA implementa, humano revisa | Comandos de calidad en verde; OpenAPI actualizado |
| 3 | HU21, HU25 (frontend, R1) | Ídem | Idea 1 funcionando de extremo a extremo |
| 4 | HU22, HU23, HU24 (R2) | Ídem | Con muestras reales |
| 5 | D3-04 y, si se acepta, HU26 (R3) | Humano decide primero | Cambios de datos aprobados |

## 9. Registro de progreso

| Fase | Estado | Notas |
|---|---|---|
| 0 | ⬜ sin empezar | Espera muestras (D3-10) |
| 1 | 🟡 en revisión | Este documento es el borrador de la fase 1 |
| 2 | ✅ hecha en el código (2026-11-23) | HU20: módulo `vision` y `POST /vision/analyze` (imagen cruda, sin dependencias nuevas). 472 pruebas en verde en total; `domain`/`application` de `vision` al 100 %. **Probado contra Azure real (2026-11-23, región `northcentralus`) con una imagen sintética:** el OCR leyó «EXITO» y «TOTAL 45.900» y las etiquetas llegaron en inglés. **Hallazgo:** `caption` no existe en esa región (400), así que las características son configurables (`AZURE_VISION_FEATURES`, por defecto `read,tags`). Sin probar aún con recibos reales ni letra manuscrita |
| 3 | ✅ hecha en el código (2026-11-23) | HU21 y HU25 en `FrontFinanzas`: `receipt.ts`, `vision.service` y los botones «Foto de la compra» y «Escuchar lo detectado». Con Node 22.23.5: `npm run lint`, `npm test` (182 pruebas, 12 archivos) y `npm run build` en verde. Sin pruebas de componente de la página del formulario y **sin probar contra Azure real** |
| 4 | ⬜ | – |
| 5 | 🟡 backend hecho (2026-12-01) | **HU26 y HU27, solo backend** (módulo `attachments`, migración `0002_attachments`, 7 endpoints, ver §5.4). D3-04 = B y D3-09 resuelta, ambas aceptadas por el humano el 2026-12-01. 636 pruebas en verde en total (cobertura 98 %; `domain`/`application` de `attachments` al 100 %); `alembic check` y `export_openapi.py --check` en verde. **Pendiente:** frontend (adjuntar, miniatura, buscador), regenerar el cliente con `ng-openapi-gen`, y probar contra Azure real y con recibos reales (el diccionario es una aproximación). Ver §7 para las notas propuestas a `AGENTS.md`/`BLUEPRINT.md`, no aplicadas |

### Bitácora de este MVP

| Fecha | Hito |
|---|---|
| 2026-11-23 | Borrador del plan; HU20 en el código; HU21 y HU25 en el frontend |
| 2026-12-01 | El humano acepta D3-04 = B y resuelve D3-09 (texto OCR + etiquetas). Backend de HU26 y HU27 implementado: almacén en disco, indexado con `ImageAnalyzer`, borrado físico con el movimiento y búsqueda por `ILIKE` |
