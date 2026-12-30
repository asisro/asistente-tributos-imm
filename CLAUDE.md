# Asistente de Tributos Intendencia Montevideo — contexto para quien continúe el trabajo

Este archivo resume todo lo hablado y decidido en la sesión anterior. Léelo completo antes de tocar nada.
El usuario trabaja en un estudio contable de Montevideo (Uruguay), escribe en **español rioplatense**: respondele en
español, con voseo, claro y breve. El personal que usa los programas no es técnico.

## Qué es

Automatización con Python + Playwright de "Mi gestión de facturas" de la Intendencia de Montevideo
(https://mi.montevideo.gub.uy/app/migf/, acceso con ID Uruguay). Tres programas, una ventana y un `.exe`:

| Archivo | Función | ¿Modifica la cuenta en la Intendencia? |
|---|---|---|
| `descargar_facturas_migf.py` | Descarga el PDF de la factura más reciente de cada cuenta | No |
| `agregar_cuentas_migf.py` | Agrega cuentas de Contribución, Tributos Domiciliarios, Adicional Mercantil o Saneamiento leyendo su planilla | **Sí** |
| `eliminar_cuentas_migf.py` | Quita cuentas de la grilla "NO PAGAR o PAGAN LOS PROP." | **Sí, irreversible** |
| `verificar_pagos_migf.py` | Verificador de pagos: estado de la última factura de cada cuenta de una planilla → copia con columna "Pago" | No |
| `consultar_deuda_migf.py` | Consultar deuda (Consulta de Deuda Web, otra app): deuda de más de 50 días por cuenta → copia con columna "Deuda" + hoja "Detalle deuda" | No |
| `gui_migf.py` | Ventana tkinter (barra lateral en la rama `interfaz-barra-lateral`): corre los programas como subprocesos y muestra su salida | — |
| `migf.py` | Punto de entrada del `.exe`: sin argumentos abre la ventana; `facturas`/`agregar`/`quitar` + opciones = línea de comandos | — |
| `construir.bat` | Genera el `.exe` con PyInstaller en `dist\` y al final llama a `armar_actualizador.py` | — |
| `actualizador_migf.py` / `armar_actualizador.py` | Actualizador de un solo archivo `dist\Actualizar Asistente de Tributos.exe` (ver "Empaquetado") | — |
| `INSTRUCCIONES.md` | Manual para el personal (mantenerlo al día cuando cambie el comportamiento) | — |
| `pruebas/`, `correr_pruebas.bat` | Unit tests (`pruebas/unitarias`, pytest) y sitios simulados; el .bat corre todo y resume (ver "Pruebas") | — |
| `.claude/skills/desktop-ui-expert/` | Skill del proyecto (pedida por el usuario el 2026-12-17) para diseñar UI de escritorio; usarla al tocar `gui_migf.py` | — |

Cada programa tiene `ayuda` (`python <programa>.py ayuda`). El `.exe` se llama
**"Asistente de Tributos Intendencia Montevideo"** (nombre pedido por el usuario).

Opciones de cada programa (detalle en `ayuda` e `INSTRUCCIONES.md`):
- descargar: `abrir` (solo abre Mis cuentas y deja la sesión para navegar a mano), `explorar`, `descargar`,
  `descargar "TIPO"` (filtra por "Tipo de cuenta", parcial, sin tildes; `"ADICIONAL MERCANTIL"` = TD con ese concepto en la factura), `descargar cuenta N [N...]`. Cualquier `descargar`
  acepta al final `saltear` (por defecto) o `sobrescribir` (global `SOBRESCRIBIR`; `CONTEO` resume bajadas/salteadas/reemplazadas).
  Carpeta de destino: `SALIDA` = `MIGF_SALIDA` o `facturas_descargadas`; la ventana la elige ("Elegir carpeta…", config
  `carpeta_facturas`; opción `si_existe`) y la pasa como `MIGF_SALIDA`.
- agregar: `[contribucion|tributos|mercantil] revisar|explorar|cargar N|cargar todas|verificar` (sin tipo = contribucion). Ver "Tributos
  domiciliarios" abajo.
  - `verificar` (2026-12-14, pedido porque había "agregadas" de Tributos que el usuario no encontraba en el sitio): recorre Mis
    cuentas con `listar_cuentas(page, avisar)`, escribe `verificacion[_tributos].csv` (está / falta / está pero como otro tipo /
    en el sitio pero no en la planilla) y a las que faltan con registro "agregada" les agrega una línea `no figura` → Cargar las
    reintenta; desde 2026-12-18 también anota `agregada` ("ya figura en Mis cuentas") las que están en el sitio y el registro no
    tenía (el exe no tenía el registro de Contribución, cargada con Python, y mostraba 252 pendientes). Solo lectura en el sitio. `ultimo_estado()`: vale la última línea del registro por cuenta (ignorando "omitida").
  - Causa probable de las falsas "agregada": el éxito se aceptaba con cualquier cartel de éxito visible. Desde 2026-12-14 exige
    "Cuenta registrada con éxito" **y** el número de cuenta visible; el error "ya está registrada" se anota como agregada.
    Cuenta 1752592 (Tributos) quedó "rechazada: ya está registrada" en el registro del exe.
- pagos (2026-12-16, pestaña "Verificador de pagos"): `migf pagos contribucion|tributos "planilla.xlsx"`. Lee la 1.ª hoja (encabezado =
  fila con "CUENTA CORRIENTE", corta en "NO PAGAR o PAGAN"), recorre Mis cuentas abriendo solo las del tipo que están en la planilla
  (compara sin ceros a la izquierda; corta al encontrarlas todas) y lee la 1.ª fila del histórico con `LEER_PRIMERA_FILA` (por
  encabezado; la fecha de pago es un `<input type=submit>`, se toma su `value`; se quitan `.ui-column-title`). Escribe "Pago en fecha
  dd/mm/aaaa" / "Pago con atraso dd/mm/aaaa" (texto del sitio; el usuario escribió "Paga con atraso", se usó el del sitio) / otro estado
  "(vence …)" / "No está en Mis cuentas", con color, en una columna "Pago" nueva al final (la de Contribución ya tiene otra "PAGO": la
  nuestra se reconoce por un comentario en el encabezado). Guarda una COPIA `<nombre> - pagos AAAA-MM-DD HHMM.xlsx` (la original no se
  toca; openpyxl puede perder imágenes/gráficos). Informa la ruta con `@@PAGOS {json}` (la ventana guarda `pagos_resultado`). Config:
  `pagos_tipo`, `pagos_planilla_<tipo>` (si no, usa la planilla de Agregar). Probado con `pruebas/sitio_simulado_pagos.py` y con las
  capturas reales `exploracion/historico_*`; falta probarlo en el sitio real.
- eliminar: `revisar`, `eliminar <cuenta> [...]`, `eliminar todas` (pide escribir `SI`).
  La ventana solo permite quitar UNA cuenta por número (decisión del usuario); "todas" queda por línea de comandos.

## Reglas de trabajo (importante)

1. **Nunca ejecutes los programas contra el sitio real.** Necesitan el login del usuario (ID Uruguay + código por
   correo) y modifican su cuenta (altas/bajas, correos). Probá con los sitios simulados de `pruebas/` y leé las
   capturas que dejan las corridas reales del usuario en `exploracion/` y `resultados/`. Si hace falta
   confirmar algo en el sitio real, pedile al usuario que lo corra y te pase el registro o la captura.
2. Antes de acciones irreversibles o salientes (git push, bajas) confirmar con el usuario. Las bajas de cuentas
   no se deshacen y mandan un correo por cada una.
3. Solo un programa a la vez (ni siquiera uno del .exe y otro de Python): comparten el perfil del navegador y queda bloqueado.
4. Seguridad del descargador: nunca hace clic en el tacho ni en elementos con texto eliminar/borrar/quitar/
   agregar/pagar/generar/avisos, y rechaza diálogos de confirmación. Solo `eliminar_cuentas_migf.py` quita.
5. Si una fila/cuenta falla, se anota la causa y se **continúa con la siguiente** (pedido del usuario). Solo se
   detiene si se cierra la ventana, vence la sesión, o muchos errores seguidos.
6. Cerrar el navegador a mitad de camino NO debe mostrar un error: `ejecutar()` (en `descargar_facturas_migf.py`)
   atrapa `TargetClosedError`/Ctrl+C y muestra "Proceso cancelado…".
7. Después de cambiar código que usa el `.exe`, el usuario espera que lo **regeneres** ("actualizá el exe también").
   Ver "Empaquetado". Si no lo regeneraste, decilo.
8. Los datos personales (`perfil_navegador/`, `resultados/`, `exploracion/`, `facturas_descargadas/`,
   `Planillas/*`) están en `.gitignore` y nunca se suben ni se copian a `dist` para repartir.

## Datos y planilla

- Planilla: `Planillas/Copia de Contribución.xlsx` (9 hojas; se usa **la primera**, "3° cuota 2026"). Columnas:
  N°, DIRECCIÓN, PADRÓN, CUENTA CORRIENTE, MONTO, VENCIMIENTO, PAGO, COMENTARIOS. Se puede elegir otra desde la
  ventana (se guarda en `configuracion.json`) o con la variable de entorno `MIGF_PLANILLA`.
- La hoja tiene dos grillas: la de arriba (292 filas con datos; 253 a cargar, 39 omitidas) y, debajo de una fila
  cuya DIRECCIÓN empieza con "NO PAGAR o PAGAN LOS PROP." (fila 297), otra de 150 cuentas que **no** había que
  cargar. `leer_planilla()` corta en ese marcador. **Error ya cometido**: el cargador subió por error 133 cuentas de la
  grilla de abajo; por eso existe el programa de bajas.
- La unidad se obtiene del final de la DIRECCIÓN (p. ej. "18 de Julio 1018 loc 047"). Sin unidad → algunas se
  rechazan por copropiedad (el sitio pide unidad, planta o bloque).
- Resultados (CSV con `;`, utf-8-sig): `resultados/cuentas_agregadas.csv` (fila;direccion;padron;cuenta;unidad;estado;nota;
  estados: agregada/rechazada/revisar/omitida/error), `resultados/cuentas_eliminadas.csv`
  (estados: eliminada/no encontrada/no se quitó/error/revisar), más `vista_previa*.csv`.
  Lo ya agregado no se repite (clave: número de cuenta).
- **Estado al 2026-12-09**: `cuentas_agregadas.csv` tiene 239 agregadas, 117 omitidas, 37 rechazadas (se limpiaron las
  filas de cuentas ya eliminadas; copia previa en `cuentas_agregadas_antes_de_limpiar.csv`).
  `cuentas_eliminadas.csv`: 132 eliminadas, 20 no encontradas, 1 error (el error de la 242608 fue falso: sí se quitó).
  Cuentas eliminadas de "Mis cuentas": las 150 de la grilla de abajo (17 nunca se habían cargado).
- Limitación conocida: una cuenta quitada sigue figurando "agregada" en `cuentas_agregadas.csv`; para volver a
  agregarla hay que borrar esa línea.

### Tributos domiciliarios (desde 2026-12-14)

- Planilla `Planillas/Tributos domiciliarios.xlsx` (18 hojas, una por bimestre; se usa **solo la primera**, "DICIEMBRE 2026",
  confirmado por el usuario). Fila 1 encabezados (DIRECCIÓN, PADRÓN, CUENTA CORRIENTE, MONTO, VENCIMIENTO, COMENTARIOS, FACTURA),
  fila 2 título "PAGAMOS NOSOTROS" (se saltea), y corte en "NO PAGAR o PAGAN LOS INQUILINOS". `revisar`: 160 filas, 150 a cargar, 10 omitidas.
- `agregar_cuentas_migf.TIPOS` define por tipo: nombre de la opción del desplegable "Tipo de cuenta" del sitio, planilla
  (`MIGF_PLANILLA` / `MIGF_PLANILLA_TRIBUTOS`), `vista_previa[_tributos].csv`, `cuentas_agregadas[_tributos].csv` y si la unidad
  ilegible omite la fila (Contribución sí; Tributos solo avisa). `usar_tipo(clave)` fija los globales `TIPO, PLANILLA, REGISTRO, ...`
  (por defecto contribucion: eliminar y la pestaña Quitar dependen de eso).
- **No se sabe todavía cómo es el formulario real de Tributos** (¿tiene Unidad?): `agregar` solo completa Unidad si hay un campo visible
  con esa etiqueta, y `campo()` solo usa campos visibles. Pedirle al usuario `tributos explorar` (captura
  `exploracion/agregar_cuenta_tributos_*`) y ajustar `pruebas/sitio_simulado_agregar_tributos.py` al HTML real.
- Ventana: la pestaña Agregar tiene opciones de tipo; `configuracion.json` guarda `planilla` (Contribución) y `planilla_tributos`.

### Consultar deuda (desde 2026-12-21, rama local `consultar-deuda`, sale de `interfaz-barra-lateral`)

- Pedido del usuario, dictado paso a paso con capturas del sitio real **https://mi.montevideo.gub.uy/app/consdeudaweb/**
  ("Consulta de Deuda Web", otra app; mismo login de ID Uruguay, que el usuario hace a mano si lo pide). Asistente de 4
  etapas por cuenta: "Consentimiento Informado" (Acepto los términos: NO/**SI** → Siguiente) → "Datos de la persona" (Seleccione
  responsable: **Titular**, que despliega en la misma página los datos del titular ya completos y "Datos de la cuenta a consultar":
  "N° de cuenta" con placeholder "Introduzca el número de cuenta" → Siguiente) → "Términos y condiciones" (SI → Siguiente; hay un
  enlace "Anterior") → "Datos de la cuenta": Nº de cuenta, Tipo de cuenta, Descripción de la cuenta, "Deuda por tributo" con un
  rótulo (VENCIDA) y tabla Desde/Hasta/Deuda/Multas/Recargos/TOTAL (importes "$5,788.39"), "Multa y recargos calculados al:
  dd/mm/aaaa" y "Para consultar otra cuenta presione **aquí**" (vuelve a empezar).
- **Trampa**: los nombres de las etapas están siempre visibles en la barra de arriba; para saber en qué etapa se está se usan los
  títulos propios ("Cláusula de consentimiento", "Seleccione responsable", "Términos y condiciones generales", "Deuda por tributo").
  Hay dos "SI" y varios "Siguiente": `marcar()`/`siguiente()` usan solo lo visible.
- **Texto pedido (2026-12-21)**, planilla real `Planillas/Tributos a revisar si esta pagando inquilino.xlsx` (de Drive; 1.ª
  pestaña "A controlar", encabezado fila 1, 246 cuentas): se completa la columna existente "¿Pagó? / deuda" con "Sin deuda" o
  "$importe desde dd/mm/aaaa (N días)" (suma de lo no "a vencer", desde la fecha más vieja), "Fecha de control" = hoy, y
  "Observación" (pedido del usuario: casos especiales, se agrega a lo que había) vía `observacion()`: deuda VENCIDA sin
  Desde/Hasta (real, cuenta 5159798: "$50.00") o el motivo del error. Lo "a vencer" solo, = "Sin deuda" (sin nota: es lo normal).
  Sin esas columnas, se agrega "Deuda" al final como antes. Copia en la misma carpeta (Drive: `Planillas/Google Drive/`;
  no se sube a Drive). Rojo si la deuda más vieja pasa de 50 días, amarillo si no.
- "Más de 50 días" (`DIAS`, `MIGF_DEUDA_DIAS`): filas cuya fecha **Desde** es de hace más de 50 días; las de rótulo "a vencer" no
  cuentan (interpretación propia: confirmar con el usuario cuando vea resultados reales). No separa por tipo de cuenta (lo dijo el
  usuario; quizá cambie cuando defina el formato de la planilla de entrada). Planilla: `verificar_pagos_migf.leer_planilla`
  (CUENTA CORRIENTE, corta en "NO PAGAR o PAGAN").
- `migf deuda planilla RUTA | cuentas N... | explorar N` (explorar = captura de cada pantalla). Marca `@@DEUDA {json}`. Ventana:
  tarea "Consultar deuda" (Ctrl+5), origen planilla (PC o Drive: config `deuda_planilla`, `deuda_planilla_drive`) o cuentas
  escritas (`deuda_cuentas`); `deuda_resultado`. **Probado en el sitio real el 2026-12-21** (solo lectura, cuenta 844562 dos veces, la
  2.ª pasando por "aquí": $6,671.15 desde 01/03/2026). Trampas reales: el ícono Font Awesome entra en el nombre accesible ("
  Siguiente"; botón `boton-siguiente`/`boton-siguiente-paso1`); el campo "Nº de cuenta" (`input_form1:cuentaId`) lo agrega un AJAX
  ~0,5 s después de marcar Titular y las etiquetas no tienen `for=` (`campo_cuenta` usa placeholder `.or_()` label). Nunca tocar
  "Cerrar Sesión". Cada "Siguiente" es una navegación completa: leer la página con `evaluar()` (reintenta ante "Execution context
  was destroyed", error real del usuario 2026-12-21) y `esperar_alguno` también lo tolera. Si falla, pedir `migf deuda explorar <cuenta>` y ajustar `pruebas/sitio_simulado_deuda.py` al HTML real.

### Adicional Mercantil (desde 2026-12-16)

- Planilla `Planillas/Adicional Mercantil.xlsx`: mismo formato que Tributos (1.ª hoja "DICIEMBRE 2026", fila 2 "PAGAMOS NOSOTROS",
  corte "NO PAGAR o PAGAN LOS INQUILINOS" en la fila 37). `revisar`: 32 filas, 28 a cargar, 4 omitidas (sin cuenta corriente).
- El desplegable del sitio no tiene "Adicional mercantil": **el usuario indicó agregarlas como "Tributos domiciliarios"**. Son cuentas
  distintas de las de Tributos (p. ej. 18 de Julio 1018 local 1: Tributos 660171, Mercantil 660172).
- Tercer tipo `mercantil` en `agregar_cuentas_migf.TIPOS`: `nombre` = "Tributos domiciliarios" (opción del sitio / tipo en Mis cuentas),
  `titulo` = "Adicional mercantil" (lo que se muestra; global `TITULO`), `variable` = `MIGF_PLANILLA_MERCANTIL` (la ventana arma el entorno
  con la `variable` de cada tipo), registros `*_mercantil.csv`, config `planilla_mercantil`. Sirve también en el Verificador de pagos.
- **Cómo se distinguen (lo dijo el usuario, con una factura de ejemplo, cuenta 6063397)**: en los CONCEPTOS de la última factura,
  "ADICIONAL MERCANTIL" ⇒ Mercantil; "TASA GENERAL" ⇒ Tributos domiciliarios. (Los de Tributos también traen "ADIC.ILUMINACIÓN": la
  regex `adic(ional|\.)?\s*mercantil` no lo confunde.)
- `descargar_facturas_migf`: `texto_pdf()` lee el PDF **sin librerías** (zlib + cadenas `(...)Tj`; el instalar `pypdf` fue denegado por
  el clasificador de permisos y no hizo falta: las facturas son PDF simples; probado con las 61 reales de Tributos → todas "TASA
  GENERAL"). `clase_factura()` → "mercantil"/"tributos"/None; `resultados/clasificacion_tributos.json` recuerda la clase por cuenta.
  `obtener_pdf()` devuelve los bytes (`guardar_factura` lo envuelve). `descargar "ADICIONAL MERCANTIL"` recorre las TD y guarda solo
  Mercantil en `ADICIONAL MERCANTIL/<cuenta>_ADICIONAL_MERCANTIL_<nro>.pdf`; `descargar "TRIBUTOS..."` saltea las Mercantil (sin abrirlas
  si ya están clasificadas); sin filtro, cada una a su carpeta. `CONTEO["otro_tributo"]`. Sin ningún concepto ⇒ se toma como Tributos.
- Verificador de pagos (`tributos`/`mercantil`): `clase_de()` (clasificación recordada o baja el PDF) y si no coincide agrega
  " · OJO: la factura es de …" en negrita roja.
- `agregar verificar`: `de_otro_tributo()` excluye de los "sobrantes" las cuentas de la planilla del otro tributo con el mismo `nombre`
  y las clasificadas como del otro (guarda y restaura TODOS los globales de `usar_tipo`: los tests cambian las rutas).
- Prueba: `pruebas/sitio_simulado_mercantil.py` (PDF sintéticos con cada concepto). Los tests deben redirigir `d.CLASIFICACION`.

### Saneamiento (desde 2026-12-28, rama `consultar-deuda`)

- Pedido del usuario: cuarto tipo `saneamiento` en `agregar_cuentas_migf.TIPOS`: `nombre` = "Tarifa de saneamiento" (opción del
  desplegable del sitio, captura del usuario), `titulo` = "Saneamiento", `buscar` = "saneamiento" (lo que se busca en el "Tipo de
  cuenta" de Mis cuentas al verificar/pagos: **no se sabe aún si ahí dice "TARIFA DE SANEAMIENTO" o "SANEAMIENTO"**),
  `MIGF_PLANILLA_SANEAMIENTO`, config `planilla_saneamiento`, registros `*_saneamiento.csv`, sin unidad obligatoria.
- Planilla `Planillas/Saneamiento.xlsx` (24 hojas, se usa la 1.ª "Diciembre 2026"): formato Tributos, corte "NO PAGAR o PAGAN LOS
  INQUILINOS" en la fila 80. `revisar`: 74 filas, 52 a cargar, 22 omitidas (sin cuenta: celdas combinadas que comparten la
  cuenta de la fila de arriba, o "hay que crear un saneamiento").
- Quitar ahora acepta tipo: `eliminar_cuentas_migf.py [tipo] revisar|eliminar ...` (`usar_tipo`; vista previa
  `vista_previa_eliminar_<tipo>.csv`; registro de bajas común). La ventana tiene selector de tipo en Quitar (config `quitar_tipo`)
  y corre `quitar <tipo> eliminar N`. Saneamiento: 174 a quitar en la grilla de abajo (no se quitó nada). El control del padrón
  ("PADRON n" en la descripción de la fila) **no está confirmado para Saneamiento**: si no figura, la baja se niega ("no se quitó").
- Descargar: "SANEAMIENTO" en la lista de la ventana (filtro parcial). Carpeta = el tipo que muestre el sitio.
- Falta probar en el sitio real: `migf agregar saneamiento explorar` (formulario) y `cargar 1`.

### Google Drive (desde 2026-12-14; sus planillas son Hojas de cálculo de Google)

- Primero se hizo con OAuth/API de Drive (credenciales `.json` de Google Cloud); **el usuario no supo crear el json y pidió
  otra forma: se eliminó** (`google_drive_migf.py`, librerías google-* desinstaladas). No volver a eso sin que lo pida.
- `drive_migf.py` (`migf drive ...`), usa el mismo perfil de Edge del asistente (la sesión de Google queda ahí, junto a la de la
  Intendencia): `elegir [url_carpeta]` abre Drive (con `SIGILO`: sin `--enable-automation` y con
  `--disable-blink-features=AutomationControlled`, para que Google no bloquee el login), el usuario inicia sesión y abre la hoja; el
  programa vigila las pestañas hasta ver `/spreadsheets/d/<id>`, toma el nombre del título y baja
  `docs.google.com/spreadsheets/d/<id>/export?format=xlsx` con `ctx.request` (cookies de la sesión; si no empieza con `PK` = no hay
  sesión). `bajar ID "NOMBRE"` hace lo mismo con navegador oculto (`headless=True`; `lanzar_navegador` ahora acepta `headless`).
  Informa el resultado con una línea `@@DRIVE {json}` que la ventana captura (no se muestra).
- Ventana: `correr(..., al_terminar=cb)` → `cb(codigo, marcas)`. Config por tipo: `planilla[_tributos]` = copia local en
  `Planillas/Google Drive/` y `planilla[_tributos]_drive` = {id, nombre, carpeta}; `drive_carpeta` = última carpeta.
  `con_planillas_al_dia` corre `drive bajar` antes de agregar/quitar; si falla, pregunta si seguir con la última copia.
  La línea de comandos de agregar/quitar NO baja de Drive: usa la copia local.
- **Riesgo no verificado**: que Google rechace el inicio de sesión en el navegador automatizado ("Este navegador o app pueden no ser
  seguros"). Falta que el usuario lo pruebe con su cuenta.
- Prueba: `pruebas/prueba_drive_navegador.py` (Google simulado con `MIGF_DRIVE_URL`/`MIGF_HOJAS_URL`/`MIGF_PERFIL`). Ojo: pisa
  `resultados/vista_previa_tributos.csv`; después correr `agregar_cuentas_migf.py tributos revisar`.
- `ir_a(page, url)` reemplaza a `page.goto(START_URL)`: tolera `net::ERR_ABORTED` (redirección durante la carga; el usuario lo vio al
  agregar). El `.exe` ignora `PYTHONUNBUFFERED` y `PYTHONIOENCODING`, así que `migf.py` hace `reconfigure(encoding="utf-8", line_buffering=True)`
  (sin eso la ventana mostraba los mensajes desordenados, y desde el exe los acentos como "p�gina").
- Primera verificación real de Tributos (2026-12-14, desde el exe): las 150 filas a cargar "está" en Mis cuentas (incluida la 1752592).

## Cómo es el sitio (aprendido con capturas reales)

- JSF/PrimeFaces con AJAX y un spinner de carga: hay que esperar elementos de la pantalla siguiente, no solo la red.
- "Mis cuentas": tabla `form1:id_tabla_cuenta_data`, **5 filas por página**, paginador `*_paginator_bottom` que muestra
  como máximo ~10 números de página (por eso `ir_a_pagina` salta al número visible más cercano). ~370 cuentas ⇒ ~75 páginas.
- Cada fila: engranaje azul "Gestionar cuenta" (`title="Gestionar cuenta"`) y tacho rojo "Quitar cuenta".
- **Trampa**: la primera celda trae un `<span class="ui-column-title">Cuenta corriente</span>` oculto. Comparar con
  `inner_text()` (texto visible), NO con `has_text` (usa textContent y no coincide). Esto fue el bug "no hace clic
  en el engranaje" que rompió el descargador por páginas.
- Gestionar cuenta → botón "Ver histórico de facturas" → tabla `form1:id_factura_cuenta_data`. El "Nro. de documento"
  es un `<input type="submit" onclick="this.form.target='_blank'">`, no un `<a>`. La respuesta es un PDF inline en pestaña
  nueva; para guardarlo se intercepta la respuesta con `ctx.route` (volver a pedir la URL no devuelve el PDF).
  Solo se baja la factura de la primera fila (la más reciente). Salida: `facturas_descargadas/<Tipo de cuenta>/<cuenta>_<TIPO>_<nro>.pdf`.
- Agregar cuenta: formulario con Cuenta corriente, Padrón, Unidad, Planta, Bloque. Éxito: "Cuenta registrada con éxito."
  Errores típicos: "En caso de pertenecer a una copropiedad se debe ingresar el número de unidad, planta o bloque…",
  "Los datos ingresados no son válidos." Diálogo "La cuenta está dada de baja. ¿Deseas continuar?" → **nunca se confirma**
  (se registra como rechazada).
- Quitar cuenta: tacho → diálogo `form1:dilogDesasociar` ("¿…quitar esta cuenta?") → "Confirmar" → mensaje
  "La cuenta se ha quitado con éxito. Recibirás un correo…". El diálogo acumula copias duplicadas ⇒ usar `.last`, esperar el
  mensaje de éxito y recargar la lista después de cada baja. Cada cuenta se verifica por cuenta corriente **y** padrón
  (en la descripción de la fila: "PADRON n").
- Descargar recorre página por página y descarga sobre la marcha (antes armaba primero la lista de todas las páginas y
  parecía que "solo pasaba de página").

## Detalles técnicos / trampas del entorno (Windows 11)

- Python 3.14, venv `.venv` (playwright 1.65, openpyxl, pyinstaller). PowerShell y Git Bash están disponibles. Usar
  `PYTHONIOENCODING=utf-8` y `PYTHONDONTWRITEBYTECODE=1` en Git Bash. Los archivos `.py` son UTF-8 con LF.
- Sesión: `launch_persistent_context` con un perfil **común al .exe y a Python** (desde 2026-12-11):
  `%LOCALAPPDATA%\Asistente de Tributos Intendencia Montevideo\perfil_navegador` (`PERFIL`; `MIGF_PERFIL` lo cambia). Los dos usan
  **Microsoft Edge** (`channel="msedge"`); `MIGF_NAVEGADOR=chrome|chromium` usa otra subcarpeta `perfil_navegador_<canal>` (no mezclar
  perfiles de navegadores distintos). Si el perfil está abierto, Edge no da un error claro: `verificar_perfil_libre()` intenta borrar
  `lockfile` y, si Windows no deja, termina con "La sesión ya está en uso". El `perfil_navegador/` viejo del proyecto (Chromium) ya no se usa.
  Opcionales: `IDUY_USER`/`IDUY_PASS` para rellenar el login; el código del correo lo escribe el usuario en la ventana.
- Rutas de datos: junto al `.exe` si está empaquetado (`sys.frozen`), junto al script si no (`BASE` en `descargar_facturas_migf.py`).
- "Detener" de la ventana crea `detener.flag`; los bucles lo revisan entre cuenta y cuenta (`detener_pedido()`).
- La ventana corre cada programa como subproceso con `PYTHONIOENCODING=utf-8` y lo lee por tubería. El `.exe` es "windowed"
  (sin consola); `migf.py` reemplaza `sys.stdout/stderr` por devnull si son `None`.
- **Al editar archivos con scripts Python escritos por heredoc, los `\n` dentro de textos se convirtieron más de una
  vez en saltos de línea reales** (rompía f-strings). Usá la herramienta Edit, o `print()` separados en lugar de `"\n..."`.
- El `python.exe` del venv en Windows lanza un proceso hijo; para encontrar la ventana de la GUI buscá por título, no por PID.
- Cerrar la ventana/terminar todos los procesos del `.exe` de `dist` antes de regenerarlo (`construir.bat` avisa y no cambia nada).

## Empaquetado

`construir.bat` (desde PowerShell: `cmd /c ".\construir.bat"`; tarda ~1 min) deja `dist\Asistente de Tributos Intendencia Montevideo\`
(~142 MB, ~1190 archivos). Desde el 2026-12-16 PyInstaller construye en `build\nuevo` y el .bat reemplaza en `dist` **solo** el exe y
`_internal` (aparta los viejos en `_version_anterior`, deshace si falla y reintenta hasta 20 veces mover `_internal`, que el antivirus
retiene unos segundos recién creado). Los datos junto al exe (`Planillas`, `resultados`, `facturas_descargadas`, `configuracion.json`…) no
se tocan. Antes los apartaba en `respaldo_datos_exe\` y fallaba si alguna carpeta estaba abierta en otro programa (Explorador, LibreOffice
o un diálogo Abrir/Guardar que no se pudo identificar). El .bat borra `build/` y el `.spec` al final. Para repartir: copiar la carpeta completa **sin** `perfil_navegador`, `resultados`, etc.
**Actualizador** (2026-12-14, pedido para mandar las versiones nuevas a otras PC): `armar_actualizador.py` (lo llama `construir.bat`)
escribe `version.txt` (fecha y hora) junto al exe, zipea SOLO exe + `_internal` + `INSTRUCCIONES.md` + `version.txt` en
`build\actualizador\programa.zip` (~57 MB) y lo mete con `--onefile --add-data` en `dist\Actualizar Asistente de Tributos.exe` (~68 MB).
`actualizador_migf.py`: busca la instalación en `%LOCALAPPDATA%\<NOMBRE>\ubicacion.txt` (lo anota `migf.py` al arrancar el exe), la carpeta del
actualizador o la que se elija; si corre un asistente **desde esa carpeta** se niega (**Windows deja mover el exe en uso**, por eso no alcanza con
intentar mover; se mira `ExecutablePath` de Win32_Process: con `tasklist` se frenaba en un servidor porque otro usuario tenía abierta
SU copia, 2026-12-15); aparta el programa viejo en `_version_anterior`, mueve el nuevo desde `_version_nueva` y deshace si falla. Sin asistente en
la carpeta, instala. Prueba por línea de comandos: `--carpeta RUTA --sin-preguntar` (con `LOCALAPPDATA` apuntando a una carpeta temporal
para no pisar `ubicacion.txt`). La ventana del asistente muestra la versión en el título.
Verificación rápida del `.exe`: `... .exe facturas ayuda` y `... .exe --probar-navegador`. Los antivirus a veces marcan los `.exe`
de PyInstaller (modo carpeta, no archivo único, ayuda).

## Pruebas (`pruebas/`)

**Todo junto (desde 2026-12-29, rama `pruebas-unitarias`)**: `correr_pruebas.bat [rapidas | palabra...]` →
`pruebas/correr_pruebas.py`: primero los unit tests y después cada simulada (lista `SIMULADAS`, con sus args/entorno), cada una
con límite de 450 s, y una tabla OK/FALLA/salteada con las últimas líneas de las que fallan (logs en una carpeta temporal).
Las simuladas corren **de a 4 a la vez** (`MIGF_PRUEBAS_A_LA_VEZ`; primero las lentas según los segundos aproximados de la lista):
todo tarda ~4,5 min en vez de ~15 (lo lento son las pausas fijas del programa para el sitio real, que no se tocaron). Las marcadas
"aparte" (Drive y las dos de la ventana: escriben en `resultados/` y `configuracion.json`) van después, de a una, con copia y
restauración de esos datos. **Toda simulada debe terminar con `RESULTADO: OK|FALLA|SALTEADA`**: el runner se basa en eso (sin esa
línea = FALLA). Al agregar una prueba nueva, sumarla a `SIMULADAS` (si usa datos del proyecto, como "aparte"; si no, debe usar solo
su carpeta temporal y un puerto libre). Correrlo antes de cada versión.

**Unit tests** (`pruebas/unitarias/`, pytest instalado solo en `.venv`, no va al exe; `pytest.ini` apunta ahí): `test_planillas.py`
(extraer_unidad, leer_planilla de Saneamiento con celdas combinadas/sin cuenta/repetidas/corte, unidad obligatoria en
Contribución, registro y `ultimo_estado`, `objetivos` de quitar, planilla de pagos/deuda, TIPOS consistentes), `test_deuda.py`
(importe, fecha, `interpretar` con fecha fija, límite de `DIAS`, `observacion`, `guardar_planilla` en formato real y sin columnas),
`test_facturas.py` (texto_pdf con PDF sintéticos, clase_factura, carpetas, `describir` de pagos, que la ventana y las ayudas
conozcan todos los tipos). La fixture `tipo(clave, planilla)` de `conftest.py` redirige registros a `tmp_path` y restaura
`usar_tipo("contribucion")`. Al agregar un tipo o una regla de planilla, sumar casos acá.

Sitios simulados locales (no tocan el sitio real). Se corren desde la carpeta del proyecto:
`.venv\Scripts\python.exe pruebas\<archivo>.py "<carpeta_del_proyecto>" "<carpeta_temporal>" [args]`
- `sitio_simulado_descargar.py` (paginación, engranaje con título oculto, histórico, PDF por POST; args: nada, `tributos`, o `cuenta 1001 1007`;
  con `PRUEBA_REPETIR=1` corre otra vez saltear y otra sobrescribir y controla los conteos).
- `sitio_simulado_verificar.py` (Mis cuentas paginado + planilla y registro de prueba; controla verificacion.csv y los pendientes).
- `sitio_simulado_mercantil.py` (Tributos vs Adicional Mercantil por los conceptos del PDF: descargar filtrado, verificador con "OJO",
  `de_otro_tributo`).
- `sitio_simulado_pagos.py` (histórico como el real, "Pagar factura" que no debe tocarse; controla la columna Pago y la 2.ª corrida).
- `sitio_simulado_deuda.py` (Consulta de Deuda Web: login simulado, 4 etapas con las ocultas en el HTML, deuda vieja/reciente/a vencer/
  sin deuda/cuenta inexistente; controla la planilla de salida y corre `migf.py deuda cuentas` como proceso aparte).
  Ojo en los mocks: el engranaje debe ser un botón con `title="Gestionar cuenta"` y SIN texto (con texto, el nombre accesible cambia).
- `sitio_simulado_eliminar.py` (tacho + diálogo de confirmación duplicado), `sitio_simulado_agregar.py` (éxito, rechazo, diálogo, formulario roto),
  `sitio_simulado_agregar_tributos.py` (desplegable de tipos; Tributos sin campo Unidad; registros separados),
  `prueba_drive_navegador.py` (Google simulado: elegir en el navegador, bajar oculto, sin sesión),
  `sitio_simulado_pdf.py` (botón submit con target=_blank), `prueba_cierre_navegador.py`, `prueba_gui_revisar.py`, `prueba_gui_descargar_cuenta.py`
  (estos tres sin argumentos).
Los mocks deben reflejar el HTML real; si el sitio cambia, actualizarlos con las capturas de `exploracion/*.html`.

## Estado y pendientes (al 2026-12-10)

- Git: repo privado https://github.com/asisro/asistente-tributos-imm (renombrado el 2026-12-18). Al principio `main` tenía solo `dd52bc0`; todo lo demás
  está en la rama `mejoras-tributos-y-actualizador` (`30aa4de` subido el 2026-12-16; `2b15b2d` Verificador de pagos + Mercantil, sin
  subir; sin PR ni merge a `main`).
- **Versiones (desde 2026-12-18, pedido del usuario)**: `main` en GitHub ya tiene el merge del PR #1 (`c1cd37a` = contenido de
  `2b15b2d`) y está tageado **`v1.0.0`**, con Release en GitHub y el actualizador adjunto (armado desde ese commit en un `git worktree`
  aparte con un junction a `.venv`, para no tocar `dist`). Se versiona con semver y solo en cambios importantes, cuando el usuario lo
  pida: mergear a `main`, `git tag -a vX.Y.Z` en `main`, push del tag, construir el actualizador desde ese commit y
  `publicar_version.py vX.Y.Z "Versión X.Y.Z" notas.md "dist\Actualizar Asistente de Tributos.exe"` (no hay `gh`; usa las credenciales de
  git). Nunca borrar releases viejos: el usuario quiere poder volver a cualquiera (bajando su actualizador).
- **v1.1.0 (2026-12-21)**: `main` = merge `5a6d6f6` de `interfaz-barra-lateral` (sobre el README del PR); tag `v1.1.0` + Release
  con el actualizador (armado en un worktree temporal con junction a `.venv`; borrar la junction con `rmdir` ANTES de
  `git worktree remove --force`, si no se borra el venv real). v1.0.0 = interfaz vieja de pestañas.
- **v1.1.1 (2026-12-29, pedido del usuario)**: `main` = merge `621fbd3` de `consultar-deuda` (Consultar deuda + Saneamiento) +
  `0eef561` (README y `ejemplos/Ejemplo - Saneamiento.xlsx`); tag `v1.1.1` + Release con el actualizador (mismo procedimiento:
  worktree temporal; la junction se creó con `New-Item -ItemType Junction` de PowerShell, `mklink` desde Git Bash falla).
  Rama `consultar-deuda` también subida.
- **Rama `interfaz-barra-lateral`** (2026-12-18, sale de `2b15b2d`; mergeada en v1.1.0): `gui_migf.py` rehecha como la "opción B" de las propuestas
  de interfaz (el usuario la pidió en rama aparte para poder deshacerla). Barra lateral oscura (tareas con Ctrl+1..4 e insignia roja
  de pendientes en Agregar; accesos a Planillas/facturas/registros), columna central con una vista por tarea (`self.vistas`,
  `mostrar_vista`, config `vista`), registro abajo en un PanedWindow (Ctrl+L), barra de estado con avance determinado (`== i/N`,
  `(faltan N)`), tiempo y Detener (Esc); F5 = acción principal. Columna derecha: última actividad (config `actividad`), archivos
  recientes y atajos. Agregar muestra tarjetas (filas/agregadas/pendientes/omitidas) y la tabla de pendientes con
  `resumen_planilla(clave)` (guarda/restaura los globales de agregar; cache por mtime). Se conservan los atributos que usan las pruebas
  (`tipo_alta`, `etiqueta_planilla`, `drive_de`, `correr`, `cuenta_descarga`, `estado`, `registro`, `botones`, `etiqueta_salida`…).
  Para volver atrás: `git checkout mejoras-tributos-y-actualizador` y regenerar el exe.
  Autor configurado en el repo: `asisro <asisro@users.noreply.github.com>`. No subir sin que el usuario lo pida.
- Pestañas en blanco del visor del PDF (2026-12-11): cerrarlas después no funcionó en el sitio real, así que `guardar_factura`
  neutraliza antes del clic el `onclick="this.form.target = '_blank'"` del botón (lo pone en `_self`): el PDF se intercepta y se
  responde 204, y la pestaña de MIGF no cambia ni se abre otra. Queda de respaldo `cerrar_otras_pestanas(page)`. El descargador ya no guarda captura por cuenta (pedido del usuario: solo capturas de error).
  `sitio_simulado_descargar.py` con `PRUEBA_EDGE=1` usa Edge con perfil persistente, como el uso real.
- El descargador por páginas, el arreglo de la fila y `descargar cuenta` están **probados solo en sitio simulado**; falta que el usuario
  los confirme en el sitio real (si falla, ahora deja capturas `exploracion/error_cuenta_*` / `error_fila_*` y el mensaje en el registro).
- La baja con el mensaje de éxito está probada en simulado y en bajas reales sueltas; la baja masiva (`eliminar todas`) ya se corrió.
- Ideas ofrecidas al usuario, sin respuesta (no implementar sin confirmar): interpretar Planta/Bloque de direcciones (`404A` → unidad 404
  bloque A) para recuperar rechazos por copropiedad; consultar "Mis cuentas" antes de agregar para saltar las existentes; descargar todas o
  las últimas N facturas en vez de solo la más reciente; publicar el `.exe` como Release de GitHub; filas de la grilla principal que quizá
  deberían quitarse (fila 6, cuenta 2003168 "no administramos más, se vendió"; filas 165-166 "No pagar, solo chequear y avisar").
