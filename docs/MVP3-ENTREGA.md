# MVP 3: visión computacional con Azure AI Vision. Documento de entrega

Proyecto Integrador 2, Taller 3 (2026-II). App de finanzas personales (BackFinanzas y FrontFinanzas).
Este documento reúne lo que pide la rúbrica: investigación, diseño, historias, implementación y pruebas, prompts, tiempos de respuesta de la IA y lecciones aprendidas. El plan detallado y las decisiones viven en [MVP3.md](MVP3.md) y [AI-LOG.md](AI-LOG.md).

> **Cómo leer las cifras.** Todo lo medido fue medido; lo que no se midió dice «no medido». Nada de lo que depende de fotos reales (libretas, facturas, comprobantes bancarios) se probó con fotos reales: se probó con texto simulado y con una imagen sintética. Eso está en §9.

## 1. Alcance en una página

El taller permite **agregar funcionalidades al MVP 2** en lugar de crear otra app. Elegimos eso: la app ya registra gastos e ingresos sin conexión y tiene voz (MVP 2). El MVP 3 le añade **visión computacional con Azure AI Vision**: el usuario fotografía algo y la app propone un movimiento, que él confirma.

| Idea | Historia | Qué hace | Estado |
|---|---|---|---|
| Foto de la compra → categoría | HU20, HU21 | Foto de lo comprado o del recibo → borrador con monto, fecha, comercio y categoría sugerida | En código y en `main` |
| Comprobante de pago bancario | HU22 | «Enviaste» → gasto, «Recibiste» → ingreso; versión genérica, sin reglas por banco | En código y en `main` |
| Libreta manuscrita | HU23 | Una foto → varios borradores, uno por línea con monto; se confirman de a uno | En código y en `main` |
| Factura de servicios | HU24 | Valor y fecha límite → regla recurrente propuesta | En código y en `main` |
| Leer en voz alta | HU25 | «Recibo de Éxito, total cuarenta y cinco mil novecientos pesos» antes de guardar | En código; **necesita la clave de Speech** |
| Comprobante adjunto | HU26 | La foto se guarda en el servidor con miniatura | En código y en `main` |
| Buscar recibos | HU27 | «restaurante» → comprobantes por texto leído y etiquetas | En código y en `main` |
| Estadísticas y Resumen | HU15 (ampliación) | Estadísticas descriptivas, 3 gráficos nuevos, descarga de imagen y Resumen renovado | En código y en `main` |

Regla de fondo: **la IA lee, el código decide, el humano confirma.** Azure solo devuelve texto y etiquetas; convertirlos en monto, fecha y tipo lo hace código determinista con pruebas, y nada se guarda sin que el usuario lo confirme.

## 2. Investigación: Azure AI Vision (rúbrica 1, 10 %)

> Las capacidades, límites y precios de esta sección vienen de la documentación pública de Microsoft consultada durante el proyecto y deben verificarse en [learn.microsoft.com](https://learn.microsoft.com/azure/ai-services/computer-vision/) antes de citarlos como definitivos. Lo marcado **(medido)** lo comprobamos nosotros contra nuestro recurso.

### 2.1 Qué es

Azure AI Vision es un servicio en la nube que analiza imágenes con modelos ya entrenados. No hay que entrenar nada: se envía una imagen por HTTPS y se recibe un JSON. Nosotros usamos **Image Analysis 4.0** por REST (`POST /computervision/imageanalysis:analyze`, `api-version=2023-10-01`).

### 2.2 Características principales de Image Analysis 4.0

| Característica | Qué devuelve | La usamos |
|---|---|---|
| **Read (OCR)** | Texto impreso y manuscrito, en bloques, líneas y palabras, con polígonos y confianza | Sí, es la base de HU21 a HU24 |
| **Tags** | Etiquetas de objetos y conceptos con confianza (en inglés: `food`, `restaurant`) | Sí, para sugerir categoría y para el buscador |
| **Caption / Dense captions** | Una frase que describe la imagen | **No:** falla con 400 en nuestra región (ver §2.4) |
| **Object / People detection** | Cajas delimitadoras | No |
| **Smart crop** | Recorte con área de interés (miniaturas) | No: la miniatura la genera el navegador |
| **Multimodal embeddings** | Vectores de imagen y de texto en el mismo espacio, para búsqueda semántica | No: la región no lo admite con seguridad y elegimos texto + etiquetas |

### 2.3 Cómo funciona en visión computacional

1. **Entrada.** La imagen viaja como bytes (aceptamos JPEG, PNG y WEBP; el servicio admite más formatos) o como URL. Nosotros enviamos los bytes, nunca una URL pública.
2. **Detección y lectura (Read).** Un modelo de OCR localiza regiones de texto y reconoce los caracteres, tanto impresos como manuscritos, en varios idiomas. El resultado se organiza en jerarquía: bloque → línea → palabra.
3. **Etiquetado (Tags).** Una red neuronal entrenada con un vocabulario amplio de objetos y escenas calcula, para cada concepto, una confianza entre 0 y 1. Las etiquetas salen en inglés.
4. **Salida.** JSON con `readResult` y `tagsResult`. **Un monto mal leído es un error financiero**, por eso no usamos un modelo de lenguaje para interpretar: reglas con pruebas de valores exactos convierten «TOTAL 45.900» en `amount_minor = 4_590_000`.

### 2.4 Hallazgos propios (medidos contra nuestro recurso)

| Hallazgo | Evidencia |
|---|---|
| **`caption` no existe en la región `northcentralus`** | La API responde 400 «The feature 'Caption' is not supported in this region». Por eso las características son configurables (`AZURE_VISION_FEATURES`, por defecto `read,tags`) |
| **Image Analysis 4.0 está anunciado como deprecado** | La documentación indica retiro el 2028-09-25. Aceptable para un proyecto académico; por eso el servicio queda detrás de un puerto (`ImageAnalyzer`) y se puede cambiar |
| **Read leyó una imagen sintética** | Con «EXITO» y «TOTAL 45.900» devolvió las dos líneas y 3 etiquetas, en inglés |
| **Las etiquetas vienen en inglés** | Hay una tabla en español → inglés en el frontend (`receipt.ts`) y un diccionario en el backend (`vocabulary.py`) |

### 2.5 Límites y costos a tener presentes

- Hay un nivel gratuito con límite de llamadas por minuto y por mes (según la documentación pública, del orden de 20 por minuto y 5.000 por mes). Por eso el backend limita cada usuario a **30 análisis por hora** con Redis.
- Cada llamada envía la imagen a un servicio externo: es un dato sensible que sale del servidor. Por eso no se guardan imágenes ni texto leído en logs, y el análisis requiere conexión.
- El tamaño máximo que aceptamos es 4 MB; el navegador reduce la foto a 1600 px antes de enviarla.

## 3. Problema que se resuelve (rúbrica 2)

**Problema.** Registrar gastos a mano es lento y la gente deja de hacerlo. Tiene a mano comprobantes, recibos, capturas de su banco y una libreta, pero no un camino corto para convertirlos en movimientos.

**Solución.** Fotografiar lo que ya tiene y obtener un **borrador editable**, con monto, fecha, comercio, tipo y categoría sugerida. Cuando hay varios (libreta), se confirman de a uno. Para facturas de servicios, se propone la regla recurrente.

**Principios.**
- Nada se guarda sin confirmación (D3-06).
- Sin conexión se degrada a registro manual; no se encolan fotos para analizar (D3-07).
- La interpretación es determinista, no un modelo de lenguaje (D3-05).
- Las fotos adjuntas son solo del dueño y se borran con su movimiento.

## 4. Arquitectura

```
Navegador (Angular, Dexie)                    Servidor (FastAPI, hexagonal)             Azure
┌─────────────────────────┐   imagen cruda   ┌─────────────────────────────┐
│ Foto → redimensiona     │ ───────────────▶ │ POST /vision/analyze        │
│ 1600 px JPEG 0,85       │                  │  valida tamaño y tipo       │  bytes  ┌────────────┐
│                         │                  │  cuota 30/h (Redis)         │ ──────▶ │ AI Vision  │
│ receipt.ts / notebook.ts│ ◀─ ocr+tags ──── │  puerto ImageAnalyzer       │ ◀────── │ read, tags │
│ bill.ts (reglas puras)  │                  └─────────────────────────────┘         └────────────┘
│ → BORRADOR editable     │
│ usuario confirma        │   sync/push      ┌─────────────────────────────┐
│ Dexie + outbox          │ ───────────────▶ │ movimientos (Postgres)      │
│                         │                  │                             │
│ «Adjuntar comprobante»  │  POST …/attachments  guarda en disco + indexa   │
│ miniatura 320 px        │ ───────────────▶ │ módulo attachments          │
│ «Buscar comprobantes»   │  GET /attachments/search?q=…  ILIKE sobre texto │
└─────────────────────────┘                  └─────────────────────────────┘
```

**Backend (BackFinanzas).** Módulos nuevos `vision` y `attachments`, con la misma separación de capas del resto: dominio → aplicación (puertos `Protocol`) → infraestructura → API.

| Pieza | Dónde |
|---|---|
| Análisis de imágenes | `backend/app/modules/vision/` (`POST /vision/analyze`) |
| Fotos adjuntas y buscador | `backend/app/modules/attachments/` (7 endpoints) |
| Almacén en disco tras un puerto | `attachments/infrastructure/local_disk_storage.py` |
| Migración | `backend/migrations/versions/0002_attachments.py` |
| Errores y CORS | `app/shared/errors.py` (`NotFoundError` 404), `app/main.py` |

**Frontend (FrontFinanzas).**

| Pieza | Dónde |
|---|---|
| Servicio de visión | `src/app/core/vision/` |
| Foto de la compra y comprobantes | `features/movimientos/domain/receipt.ts` |
| Libreta | `features/movimientos/domain/notebook.ts` y `components/notebook-drafts.*` |
| Factura → regla | `features/recurrentes/domain/bill.ts` y `pages/rule-form.page.ts` |
| Adjuntos y miniaturas | `core/attachments/`, `components/tx-attachments.*`, `shared/attachment-thumb.ts` |
| Buscador de comprobantes | `components/receipt-search.*` |
| Estadísticas | `features/graficos/domain/stats.ts` |
| Resumen | `features/resumen/` y `features/presupuestos/components/budget-glance.*` |

### 4.1 Decisiones del humano

| Decisión | Estado |
|---|---|
| **D3-04** Foto adjunta guardada en el **servidor** (opción B), en disco tras un puerto | Aceptada (2026-12-01) |
| **D3-09** Buscador por **texto OCR y etiquetas**, sin embeddings ni `pgvector` | Aceptada (2026-12-01) |
| Privacidad: solo el dueño; borrar el movimiento o la foto borra el archivo | Aceptada (2026-12-01) |
| D3-01 a D3-03, D3-05 a D3-08, D3-10 | **Pendientes de respuesta** en `AI-LOG.md` |

La IA propuso las demás decisiones, pero solo cuentan como decididas las que el humano aceptó explícitamente.

## 5. Historias de usuario

Detalle completo, con reglas y Gherkin, en [MVP3.md §5.4](MVP3.md). Resumen del estado:

| HU | Historia | Criterio de aceptación principal | Prueba que lo verifica |
|---|---|---|---|
| **HU20** | Como desarrollador, necesito un endpoint que analice una imagen | `POST /vision/analyze` devuelve líneas OCR y etiquetas; 413, 415, 429 y 503 con código | `tests/integration/vision/test_vision_api.py`, `tests/unit/vision/` |
| **HU21** | Como usuario, fotografío una compra y obtengo un borrador con categoría sugerida | Total, fecha y comercio extraídos; categoría solo de las existentes | `receipt.spec.ts` |
| **HU22** | Como usuario, fotografío un comprobante de mi banco y se crea el borrador | «Enviaste» → gasto; «Recibiste» → ingreso; ambiguo → borrador vacío con aviso | `receipt.spec.ts` |
| **HU23** | Como usuario, fotografío mi libreta y confirmo cada línea | Un borrador por línea con monto válido; las demás quedan como descartadas | `notebook.spec.ts` (18 pruebas) |
| **HU24** | Como usuario, fotografío una factura y se propone una regla recurrente | Valor y fecha límite; la fecha límite no es la de inicio; no se crea sin confirmar | `bill.spec.ts` (33 pruebas) |
| **HU25** | Como usuario con baja visión, oigo lo detectado antes de guardar | Lectura bajo demanda, nunca automática | `receipt.spec.ts` (`describeReceipt`) |
| **HU26** | Como usuario, adjunto la foto del recibo al movimiento | Hasta 5 fotos, 4 MB, miniatura; solo el dueño; se borra con el movimiento | `tests/integration/attachments/`, `tests/security/test_attachments_security.py`, `tx-attachments.spec.ts` |
| **HU27** | Como usuario, busco recibos escribiendo «restaurante» | Coincidencia por texto y etiquetas, con diccionario español → inglés | `test_attachments_api.py`, `receipt-search.spec.ts` |
| **HU15+** | Como usuario, quiero estadísticas y un Resumen más claro | Promedio, mediana, proyección, comparación con el mes anterior, descarga de imagen | `stats.spec.ts`, `summary.spec.ts`, `home.page.spec.ts` |

## 6. Implementación y pruebas (rúbrica 3)

### 6.1 Cifras

| | Antes del MVP 3 (MVP 2) | Ahora |
|---|---|---|
| Pruebas del backend | 319 (según `EVALUACIONMVP.md`) | **636** en verde, cobertura total 98,29 % |
| Pruebas del frontend | no medido | **387** en verde, 26 archivos |
| Cobertura de `domain` y `application` (módulos `vision` y `attachments`) | n/a | 100 % |

Comandos que se ejecutaron y quedaron en verde:

- Backend (`backend/`): `uv run ruff check . && uv run ruff format --check . && uv run mypy app && uv run pytest`, y `uv run python scripts/export_openapi.py --check`.
- Frontend (`FrontFinanzas/`, con Node 22): `npm run lint && npm test && npm run build`.

### 6.2 Tipos de prueba

- **Dominio puro con valores exactos:** montos (`15.000` → 1.500.000 centavos), fechas, categorías, variaciones, presupuestos.
- **Integración con PostgreSQL real:** subida, búsqueda, borrado físico del archivo.
- **Seguridad:** otro usuario recibe 404, bytes falsos con cabecera de imagen reciben 415, rutas con `..` no escapan de la carpeta, sin texto OCR ni bytes en logs, el `user_id` sale del token.
- **Componentes (jsdom + TestBed):** adjuntos, buscador, tarjeta de presupuestos, accesos rápidos, página de inicio.
- **Prueba de punta a punta por `curl`** contra el backend real: crear movimiento, subir foto y miniatura, reintentar con el mismo id (200), descargar y comparar byte a byte, buscar, borrar (204) y comprobar 404.

### 6.3 Lo que no se probó

Ver §9. En resumen: **ninguna foto real, ningún navegador real.**

## 7. Prompts utilizados

Los prompts planificados con su plantilla están en [MVP3.md §6](MVP3.md). Aquí van los que realmente se usaron en la ejecución, en orden. Se omiten los mensajes que contenían claves de Azure.

### 7.1 Prompts del humano (resumidos)

| # | Prompt | Resultado |
|---|---|---|
| 1 | Las 7 ideas de Azure Image Analysis 4.0 + «Me ayudas armar un plan que quede registrado… cómo se usa la IA y las decisiones que toma el humano» | `MVP3.md` y `AI-LOG.md` |
| 2 | «Clona el repo del frontend… y ejecuta el plan tanto para el backend como el frontend» | HU20, HU21, HU25 |
| 3 | «Instala con nvm la versión de node que hace falta» | Node 22 |
| 4 | «Ayúdame a ejecutar ambos proyectos para mirarlo funcionando» y «Me creas una cuenta» | Servidores locales y cuenta de prueba |
| 5 | «Mira que subí un comprobante de pago y no se cargó» → «¿Se puede hacer algún ajuste para soportar esos documentos de los métodos de pago de bancos?» | HU22 genérico |
| 6 | «Entonces debería de salir otra alerta referente a números muy grandes» | Mensaje «El monto es demasiado grande» |
| 7 | «¿Cómo funciona lo de sugerir categoría en base a la foto?» y varias preguntas de «¿qué falta por probar?» | Explicaciones y lista de pruebas |
| 8 | «¿Qué más se puede agregar de visión Azure IA… generar gráficos de gastos o descargar una imagen de las estadísticas?» | Gráficos descargables |
| 9 | «Podés mejorar las estadísticas y agregar estadísticas descriptivas del sistema» | Estadísticas y 3 gráficos nuevos |
| 10 | «De esto qué falta por hacer, lo que falte hazlo con agente» | HU23 y HU24 con agentes |
| 11 | «Se guarda en el servidor y haz el buscador» | HU26 y HU27 |
| 12 | «Podés mejorar esta vista» (Resumen) | Resumen renovado |
| 13 | «Hagamos el commit y yo hago el push a main» | Seis commits |
| 14 | «¿Cumplimos con todo o falta algo?» (con el enunciado del taller) y «Genérame el docs» | Este documento |

### 7.2 Prompts a agentes de código

Se usaron agentes en segundo plano para trabajo acotado, cada uno con: **objetivo y contexto** (archivos a leer primero), **decisiones ya tomadas por el humano** (no se discuten), **diseño pedido por capas**, **reglas que no se rompen** (sin dependencias nuevas, sin secretos, sin commit), **verificación obligatoria** (comandos exactos) y **formato de reporte** (cambios, pruebas, criterios → prueba, pendientes).

| Agente | Tarea | Duración |
|---|---|---|
| Exploración del backend | Mapa de migraciones, sync, estructura de módulos, Dexie, CORS | 110 s |
| HU24 (factura → regla) | Dominio y 33 pruebas, luego la interfaz | 157 s + 60 s |
| HU23 (libreta) | Dominio y 18 pruebas, luego componentes | 162 s + 96 s |
| Backend de adjuntos y buscador | Módulo `attachments`, migración, 164 pruebas, documentación | **1.303 s (21,7 min)** |
| Frontend de adjuntos y buscador | Servicio, miniaturas, buscador, 19 pruebas nuevas | 393 s |
| Resumen renovado | Variación, presupuestos, accesos rápidos, rejilla, 31 pruebas | 340 s |

El prompt completo del backend de adjuntos y el del Resumen siguen la plantilla anterior; el texto íntegro está en la conversación de esa sesión.

### 7.3 Buenas prácticas aplicadas a los prompts

Heredadas de [PROMPTS.md](PROMPTS.md): una tarea por prompt, contexto y reglas explícitas, criterios de aceptación verificables, formato de salida fijo, y **modo plan antes de cada historia** (`CLAUDE.md`), con aprobación del humano antes de escribir código.

## 8. Tiempos de respuesta

### 8.1 Azure AI Vision (medido)

Medición del 2026-12-01 contra nuestro recurso en `northcentralus`, con `read,tags`, desde esta máquina, con una **imagen sintética de 1,5 KB** (dos líneas de texto), 8 llamadas seguidas:

| Llamada | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| ms | 638 | 988 | 1.239 | 1.331 | **5.727** | 896 | 786 | 627 |

- **Mediana de las 7 últimas: 988 ms.** Mínimo 627 ms; máximo 5.727 ms.
- Hay un valor atípico de casi 6 s. El tiempo máximo configurado es 10 s (`AZURE_VISION_TIMEOUT_SECONDS`), así que ese caso no habría fallado, pero se notaría.
- Es una imagen mínima: **una foto real de recibo de 300 a 800 KB tardará más** en subir y en leerse. No medido.
- A esto se suma el tiempo del redimensionado en el navegador y de la subida: no medido.

### 8.2 IA de código (Claude Code, modelo Sonnet 5.5)

Solo se registraron las duraciones de los agentes de la tabla de §7.2. Las demás sesiones de esta ejecución, incluidas HU20, HU21, HU22 y HU25, **no tienen tiempo medido**. Para el taller conviene medir las próximas desde el inicio (hora de la petición, hora de la respuesta).

### 8.3 Latencia de nuestros endpoints

No medida con carga. Las pruebas de integración corren las 636 en unos 95 segundos en total.

## 9. Limitaciones y pendientes

1. **Ninguna foto real.** Todo se probó con texto simulado e imagen sintética. La calidad del OCR sobre **letra manuscrita en español**, los comprobantes de Nequi, Daviplata y Bancolombia y las facturas colombianas es desconocida. Las reglas de etiquetas («total a pagar», «fecha límite») son suposiciones por validar con muestras (D3-10).
2. **Nada probado en navegador real:** cámara, selector de fotos, `canvas`, miniaturas con `blob:`, el diálogo de la foto ampliada, los gráficos y el Resumen renovado, ni el tema claro y oscuro.
3. **Buscador:** depende de etiquetas en inglés y de un diccionario aproximado; busca por trozo de palabra («bus» encuentra «business»). Sin conexión no funciona.
4. **Las fotos solo existen en el servidor:** sin conexión no se ven.
5. **Habilitar Speech:** «Escuchar lo detectado» necesita `AZURE_SPEECH_KEY` y `AZURE_SPEECH_REGION`. Están en el `.env` local; en el servidor `app-de-gastos` falta configurar las variables de Vision y reiniciar.
6. **Servidor de producción:** aplicar la migración `0002`, crear la carpeta de fotos y respaldarla junto con la base de datos.
7. **Seguridad de claves:** las claves de Azure se compartieron en el chat y conviene rotarlas.
8. **Riesgo conocido:** dos subidas simultáneas con el mismo id sobre un movimiento nuevo producirían un error 500 en la segunda.
9. **Sin borrado de cuenta:** cuando exista deberá borrar también la carpeta de fotos del usuario.
10. **Decisiones sin responder:** D3-01 a D3-03, D3-05 a D3-08 y D3-10.
11. **Reglas del proyecto sin actualizar:** las propuestas para `AGENTS.md` y `BLUEPRINT.md` están en [MVP3.md §7](MVP3.md) y no se aplicaron.

## 10. Lecciones aprendidas

**Sobre Azure AI Vision**
1. **Probar el servicio real antes de diseñar sobre él.** `caption` parecía una característica más y no existe en nuestra región. Hacer una llamada real desde el primer día habría ahorrado la corrección. Dejar las características configurables fue la solución barata.
2. **Un servicio anunciado como deprecado no es un error si se aísla.** Tener un puerto (`ImageAnalyzer`) permite cambiar de proveedor sin tocar dominio ni pantallas.
3. **Las etiquetas vienen en inglés** y el OCR no «entiende»: devuelve texto. La inteligencia útil (monto, fecha, tipo) está en nuestras reglas, no en Azure.
4. **La latencia varía mucho** (de 0,6 a casi 6 s en 8 llamadas). La interfaz necesita estados de carga claros y un tiempo máximo.

**Sobre trabajar con IA**
5. **Modo plan antes del código.** Para HU26 y HU27, el plan sacó a la luz tres cosas que cambiaban el diseño: el CORS no permitía `DELETE`, no existía un error 404 en el proyecto y el navegador no puede mostrar una foto protegida con `<img src>`. Se resolvieron en el plan, no en la implementación.
6. **El humano decide lo que cambia datos o servicios.** Guardar fotos en el servidor y reabrir el buscador fueron decisiones suyas, con sus costos explicados. La IA propuso y recomendó, pero no decidió.
7. **Los agentes en paralelo funcionan si no comparten archivos.** HU23 y HU24 se hicieron a la vez porque tocaban carpetas distintas. Cuando el modo plan interrumpió a ambos, quedaron a medias y hubo que reanudarlos con un mensaje.
8. **Verificar lo que dice el agente.** Se volvieron a correr lint, pruebas y build después de cada reporte. Un agente reportó que una prueba fallaba «por el entorno»; la causa real era que yo había añadido la clave de Speech al `.env` y esa prueba leía el archivo real. Se arregló haciendo la prueba hermética, sin debilitarla.
9. **Las herramientas de formato pueden reescribir código ajeno.** Prettier reformateó archivos que nadie había tocado. Desde entonces se formatea solo lo creado.
10. **Decir lo que no se probó.** Nada visual se vio en un navegador y ninguna foto fue real; esta sección y la §9 existen para que la nota no dependa de suposiciones.

**Sobre el proceso**
11. **Registrar la IA mientras se usa,** no al final: los tiempos de las primeras sesiones no se midieron y ya no se pueden recuperar.
12. **Pruebas de valores exactos para dinero.** Entero en centavos y casos como `15.000`, `15,000`, `2.500,50` evitaron los errores de interpretación que más cuestan.

## 11. Guion de presentación (5 minutos)

| Min | Qué se muestra | Qué se dice |
|---|---|---|
| 0:00 | Resumen renovado (variación, presupuestos, accesos rápidos) | El MVP 2 ya registraba sin conexión y por voz; el MVP 3 le añade visión con Azure AI Vision |
| 0:30 | Diapositiva de §2 | Qué hace Read y Tags; por qué la IA solo lee y el código decide |
| 1:00 | **Demo 1:** «Foto de la compra» | Borrador con monto, fecha, comercio y categoría; el usuario confirma |
| 2:00 | **Demo 2:** comprobante bancario («Enviaste») | Gasto o ingreso según la palabra; sin reglas por banco |
| 2:30 | **Demo 3:** «Foto de la libreta» | Varios borradores; líneas descartadas visibles |
| 3:00 | **Demo 4:** «Foto de la factura» | Regla recurrente propuesta, confirmación manual |
| 3:30 | **Demo 5:** «Escuchar lo detectado» | Accesibilidad antes de guardar |
| 3:45 | **Demo 6:** adjuntar comprobante y buscar «restaurante» | Foto en el servidor, miniatura, búsqueda por texto y etiquetas |
| 4:15 | Estadísticas y descarga de imagen | Análisis descriptivo sin servidor |
| 4:30 | Pruebas y límites | 636 y 387 pruebas; qué falta validar con fotos reales |
| 4:50 | Lecciones | Probar el servicio real primero; puerto para cambiarlo; humano decide |

**Antes de la demo:** tener fotos reales listas (un recibo, un comprobante, una libreta y una factura), la cuenta de prueba cargada, las claves de Vision y Speech en el `.env`, y conexión. Si la cámara falla, usar el selector de archivos.

## 12. Referencias al repositorio

| Repo | URL | Integración a `main` |
|---|---|---|
| BackFinanzas | `https://github.com/Pr0yecto-Integrador-II/BackFinanzas` | PR #11, commits `0506fe5` (HU20) y `46630ed` (HU26, HU27) |
| FrontFinanzas | `https://github.com/Pr0yecto-Integrador-II/FrontFinanzas` | PR #5, commits `a252aa7` (HU21, HU25), `3302b52` (HU22), `bebbcd8` (estadísticas y Resumen) y `54bc458` (HU23, HU24, HU26, HU27) |

Documentación relacionada: [MVP3.md](MVP3.md) (plan, decisiones y prompts), [AI-LOG.md](AI-LOG.md) (registro de IA y decisiones del humano), [PROMPTS.md](PROMPTS.md), [TECHNICAL.md](TECHNICAL.md), [TESTING.md](TESTING.md).
