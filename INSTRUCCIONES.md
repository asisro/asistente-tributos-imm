# Instrucciones

Tres programas para "Mi gestión de facturas" de la Intendencia de Montevideo
(https://mi.montevideo.gub.uy/app/migf/):

| Programa | Para qué sirve | ¿Modifica algo en la Intendencia? |
|---|---|---|
| `descargar_facturas_migf.py` | Descarga en PDF la factura más reciente de cada cuenta | No |
| `agregar_cuentas_migf.py` | Agrega cuentas de Contribución Inmobiliaria, Tributos Domiciliarios, Adicional Mercantil o Saneamiento desde su planilla | **Sí** |
| `eliminar_cuentas_migf.py` | Quita las cuentas de la grilla "NO PAGAR o PAGAN LOS ..." de la planilla de cada tipo | **Sí** |

## Versión con ventana: "Asistente de Tributos Intendencia Montevideo"

Es la forma más simple de usar los tres programas: no requiere instalar Python ni escribir comandos.

1. Copiar la carpeta completa `Asistente de Tributos Intendencia Montevideo` a la computadora
   (sirve cualquier Windows 10/11; usa el Microsoft Edge que ya trae).
2. Poner las planillas (`Copia de Contribución.xlsx`, `Tributos domiciliarios.xlsx`, `Adicional Mercantil.xlsx`, `Saneamiento.xlsx`) en la subcarpeta
   `Planillas`, o elegirlas en "Agregar cuentas" con "De la PC…" o "De Google Drive…" (queda recordada
   la de cada tipo; ver "Planillas desde Google Drive").
3. Abrir `Asistente de Tributos Intendencia Montevideo.exe`. A la izquierda está la lista de tareas (se
   cambia con un clic o con Ctrl+1 a Ctrl+5) y accesos a las carpetas Planillas, facturas y registros:
   - **Descargar facturas**: elegir el tipo de cuenta (o dejar "(todos)") y "Descargar"; o escribir
     una o varias cuentas corrientes y "Descargar esas cuentas"; o abrir "Mis cuentas" para navegar a mano.
   - **Agregar cuentas**: elegir el tipo (Contribución inmobiliaria, Tributos domiciliarios, Adicional mercantil o
     Saneamiento).
     Se ven los números de la planilla (filas, ya agregadas, pendientes, omitidas) y la lista de pendientes;
     el número rojo junto a "Agregar cuentas" son las pendientes. "Revisar planilla", luego "Probar con" una
     cantidad chica y después "Cargar las N pendientes".
   - **Quitar una cuenta**: elegir el tipo, escribir la cuenta corriente y "Quitar cuenta…". Solo quita cuentas
     de la grilla "NO PAGAR o PAGAN LOS ..." de la planilla de ese tipo y pide confirmación. Para quitar varias a la vez se usa
     la línea de comandos (`migf quitar eliminar todas`, ver abajo).
   - **Verificar pagos**: elegir el tributo y la planilla, y "Verificar pagos". Anota el estado de la
     última factura de cada cuenta en una columna "Pago" (ver "4. Verificar pagos").
   - **Consultar deuda**: elegir una planilla o escribir cuentas, y "Consultar deuda". Marca las cuentas con
     deuda de más de 50 días (ver "5. Consultar deuda").
4. El inicio de sesión (ID Uruguay y código del correo) se hace en la ventana del navegador que se abre.
   Lo que va pasando se ve en el **Registro** (abajo; Ctrl+L lo muestra u oculta) y en la barra de estado
   (cuenta actual, avance y tiempo). **Detener** (o Esc) frena entre una cuenta y la siguiente.
   F5 hace la acción principal de la tarea elegida. A la derecha: última actividad y archivos recientes.

Los resultados quedan junto al `.exe`, en `resultados`, `facturas_descargadas` y `exploracion`.
La sesión iniciada no queda junto al `.exe`: se guarda en
`%LOCALAPPDATA%\Asistente de Tributos Intendencia Montevideo\perfil_navegador` y la comparten la
ventana y los programas en Python, así que alcanza con iniciar sesión una vez. Solo puede haber
un navegador del asistente abierto a la vez.

Desde la línea de comandos el mismo `.exe` acepta: `facturas`, `agregar` o `quitar` seguidos de las
opciones de cada programa, por ejemplo `"Asistente de Tributos Intendencia Montevideo.exe" quitar eliminar 242607`
(y `... quitar ayuda` para verlas).

Para generar el `.exe` (solo en la computadora de desarrollo): ejecutar `construir.bat`; el resultado queda
en `dist`. Hay que repetirlo cada vez que se cambie el código.

### Instalar o actualizar en otra computadora: `Actualizar Asistente de Tributos.exe`

`construir.bat` también arma `dist\Actualizar Asistente de Tributos.exe`: un solo archivo (~70 MB) que lleva
adentro la última versión. Se manda ese archivo (por correo, pendrive, Drive…) y en la otra computadora:

1. Cerrar el asistente si está abierto (si no, el actualizador avisa y no cambia nada).
2. Ejecutar `Actualizar Asistente de Tributos.exe`. Muestra la versión que trae y la carpeta donde encontró el
   asistente (la versión instalada se ve también en el título de la ventana del asistente). Si no lo encuentra,
   o es otra carpeta, "Cambiar carpeta…" y elegir la carpeta donde está el `.exe`. Si se elige una carpeta sin
   asistente, lo **instala** ahí (sirve también para la primera instalación).
3. "Actualizar". Reemplaza solo el programa; **conserva** `configuracion.json`, `Planillas`, `resultados`,
   `facturas_descargadas`, `exploracion` y la sesión de ID Uruguay. Opcionalmente crea el acceso directo en
   el Escritorio.

Windows puede mostrar "Windows protegió su PC" la primera vez: "Más información" → "Ejecutar de todas formas".

El resto de este documento explica los programas Python originales.

## Antes de empezar

### Instalación (una sola vez por computadora)

Requiere Python instalado. Abrir PowerShell en la carpeta del proyecto y ejecutar:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install playwright openpyxl
.\.venv\Scripts\python.exe -m playwright install chromium
```

Si la carpeta se copia a otra computadora, borrar `.venv` y repetir estos pasos.

### Cómo ejecutar

Todos los comandos se escriben en PowerShell, parado en la carpeta del proyecto
(en el Explorador de archivos: clic derecho en la carpeta > "Abrir en Terminal").

Para ver las opciones de cualquier programa, con una breve explicación de cada una, agregar `ayuda`:

```powershell
.\.venv\Scripts\python.exe descargar_facturas_migf.py ayuda
.\.venv\Scripts\python.exe agregar_cuentas_migf.py ayuda
.\.venv\Scripts\python.exe eliminar_cuentas_migf.py ayuda
```

El mismo texto aparece si se escribe una opción que no existe.

### Inicio de sesión

Se abre una ventana de Microsoft Edge. En ella:

1. Elegir el método de identificación (por ejemplo, "Usuario Gub.uy").
2. Ingresar usuario y contraseña.
3. Ingresar el código que llega por correo, y el CAPTCHA si aparece.

El programa espera hasta 5 minutos y después sigue solo. No tocar la ventana mientras trabaja.

**Revisar con qué usuario se inicia sesión** (se ve arriba a la derecha): las cuentas que se
agregan quedan en ese usuario, y solo se descargan las facturas de sus cuentas.

Opcional, para que complete usuario y contraseña (vale solo para esa ventana de PowerShell):

```powershell
$env:IDUY_USER = "documento_o_correo"
$env:IDUY_PASS = "contraseña"
```

Solo funciona si se llega al formulario de contraseña dentro de los primeros 15 segundos.

## 1. Descargar facturas

### Solo abrir "Mis cuentas" (para navegar a mano)

```powershell
.\.venv\Scripts\python.exe descargar_facturas_migf.py abrir
```

Inicia sesión, muestra "Mis cuentas" y no hace nada más. La ventana queda abierta hasta que la
cierre. En este modo los clics son suyos: el programa no protege contra eliminar cuentas ni pagar.
Lo que descargue queda en `facturas_descargadas\manual\`.

Mientras esa ventana esté abierta no se puede ejecutar otro de los programas, porque comparten
el perfil del navegador (aparece el aviso "La sesión ya está en uso").

### Todas las cuentas

```powershell
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar
```

Recorre todas las páginas de "Mis cuentas" y baja la factura más reciente de cada cuenta.

### Un solo tipo de cuenta

```powershell
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar "TRIBUTOS DOMICILIARIOS"
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar "CONTRIBUCION INMOBILIARIA"
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar "SANEAMIENTO"
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar "ADICIONAL MERCANTIL"
```

- El nombre se compara con la columna "Tipo de cuenta".
- No importan las mayúsculas ni las tildes, y alcanza con una parte (`"contribucion"`).
- Si tiene espacios, va entre comillas.
- Si no coincide ninguna, muestra los tipos disponibles.

**Tributos domiciliarios y Adicional Mercantil.** En el sitio las dos son cuentas "TRIBUTOS
DOMICILIARIOS". Se distinguen por los conceptos de la última factura: si tiene **"ADICIONAL
MERCANTIL"** es de Adicional Mercantil; si tiene **"TASA GENERAL"**, de Tributos domiciliarios.

- Al bajar una factura de esas cuentas, el programa la lee y la guarda en la carpeta que corresponde
  (`ADICIONAL MERCANTIL` o `TRIBUTOS DOMICILIARIOS`).
- `descargar "ADICIONAL MERCANTIL"` guarda solo las de Adicional Mercantil y `descargar "TRIBUTOS
  DOMICILIARIOS"` solo las de Tributos. La primera vez tiene que abrir todas las cuentas de Tributos
  domiciliarios para saber de cuál es cada una. Después lo recuerda
  (`resultados\clasificacion_tributos.json`) y saltea las del otro tributo sin abrirlas.
- Si una factura no tiene ninguno de los dos conceptos, avisa y la toma como Tributos domiciliarios.

### Una o varias cuentas por número de cuenta corriente

```powershell
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar cuenta 242564
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar cuenta 242564 5185880
```

- Recorre las páginas de "Mis cuentas" hasta encontrar todas las pedidas y se detiene ahí.
- Al final avisa de las que no están en "Mis cuentas".
- Con el `.exe`: `... .exe facturas descargar cuenta 242564`.

### Explorar (solo para diagnóstico)

```powershell
.\.venv\Scripts\python.exe descargar_facturas_migf.py explorar
```

Abre la primera cuenta y su histórico y guarda capturas. No descarga nada. Sirve para revisar
qué pasó si el sitio cambia y la descarga deja de funcionar.

### Dónde quedan los PDF

```
facturas_descargadas\
    TRIBUTOS DOMICILIARIOS\
    ADICIONAL MERCANTIL\
    CONTRIBUCION INMOBILIARIA\
```

Cada archivo se llama `cuenta_tipo_numero-de-documento.pdf`.

**Otra carpeta de destino:** en la ventana, "Cambiar…" (tarea "Descargar facturas") elige
dónde se guardan los recibos; se recuerda para la próxima vez y "Abrir carpeta de PDF" abre esa.
Dentro se crea igual una subcarpeta por tipo de cuenta. Por línea de comandos, con la variable
`MIGF_SALIDA` (`$env:MIGF_SALIDA = "D:\Recibos"` en PowerShell).

**Si el recibo ya existe en la carpeta:** en la ventana se elige "Saltearlo" (no se baja de nuevo;
es lo que pasa si no se indica nada) o "Sobrescribirlo" (se baja otra vez y reemplaza al que estaba).
Por línea de comandos se agrega `saltear` o `sobrescribir` al final:

```powershell
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar tributos sobrescribir
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar cuenta 242564 sobrescribir
```

Al terminar muestra cuántos se bajaron, cuántos se saltearon y cuántos se reemplazaron.

Si una cuenta falla, sigue con las demás y al final lista las que quedaron sin descargar. Con
3 fallos seguidos se detiene.

## 2. Agregar cuentas (Contribución Inmobiliaria, Tributos Domiciliarios, Adicional Mercantil o Saneamiento)

Sirve para cuatro tipos de cuenta, cada uno con su planilla:

| Tipo | Planilla | Se indica con |
|---|---|---|
| Contribución inmobiliaria | `Planillas\Copia de Contribución.xlsx` | nada (es el tipo por defecto) |
| Tributos domiciliarios | `Planillas\Tributos domiciliarios.xlsx` | `tributos` antes de la opción |
| Adicional mercantil | `Planillas\Adicional Mercantil.xlsx` | `mercantil` antes de la opción |
| Saneamiento | `Planillas\Saneamiento.xlsx` | `saneamiento` antes de la opción |

**Saneamiento**: en el sitio se elige "Tarifa de saneamiento". La planilla tiene el mismo formato que la de
Tributos (fila "PAGAMOS NOSOTROS" arriba y "NO PAGAR o PAGAN LOS INQUILINOS" abajo); solo se carga lo de
arriba. Las filas sin cuenta corriente (por ejemplo, varias direcciones que comparten una cuenta en celdas
combinadas) se omiten: la cuenta se carga una vez, desde la primera fila. Registros con `_saneamiento`.

**Adicional mercantil**: el sitio no tiene ese tipo, así que estas cuentas se agregan como
"Tributos domiciliarios". Igual se manejan aparte: tienen su propia planilla y sus propios
registros (`_mercantil` en el nombre de los archivos). Por ahora, al verificar Tributos aparecen como
"en Mis cuentas pero no en la planilla" (y al verificar Mercantil, las de Tributos): es esperable.

En la ventana se elige el tipo con las opciones de "Agregar cuentas". Cada tipo recuerda
su propia planilla ("De la PC…" cambia la del tipo elegido).

Lee **solo la primera hoja** de la planilla (en Tributos, la del mes más reciente, por ejemplo
"DICIEMBRE 2026"). Usa las columnas DIRECCIÓN, PADRÓN, CUENTA CORRIENTE y COMENTARIOS. **Solo carga
la grilla de arriba** ("PAGAMOS NOSOTROS"): lo que está debajo de la fila "NO PAGAR o PAGAN LOS PROP."
o "NO PAGAR o PAGAN LOS INQUILINOS" no se carga. En el sitio elige el tipo correspondiente en
"Tipo de cuenta". La unidad se toma del final de la dirección (`ap 503` da `503`) y se completa
solo si el formulario tiene el campo Unidad.

Ejemplos para Tributos domiciliarios:

```powershell
.\.venv\Scripts\python.exe agregar_cuentas_migf.py tributos revisar
.\.venv\Scripts\python.exe agregar_cuentas_migf.py tributos explorar
.\.venv\Scripts\python.exe agregar_cuentas_migf.py tributos cargar 1
.\.venv\Scripts\python.exe agregar_cuentas_migf.py tributos cargar todas
```

### Planillas desde Google Drive (solo en la ventana)

En "Agregar cuentas", **"De Google Drive…"** abre Google Drive en el navegador
del asistente (Edge). No hace falta configurar nada:

1. La primera vez, iniciar sesión con la cuenta de Google del estudio, como en cualquier navegador.
2. Navegar hasta la planilla y **abrirla con doble clic**.
3. El asistente detecta la planilla abierta, la baja como Excel (con todas sus pestañas) y cierra
   el navegador.

- **Cada vez que se usa** (Revisar, Cargar, Quitar) se baja la versión actual de Drive, sin mostrar
  el navegador, así que siempre se trabaja con la planilla al día. La copia queda en
  `Planillas\Google Drive\`. Si no se puede bajar (por ejemplo, se cerró la sesión de Google),
  pregunta si seguir con la última copia.
- La sesión de Google queda guardada en el mismo perfil del navegador que la de la Intendencia.
  Para cerrarla, entrar con "Abrir Mis cuentas para navegar a mano", ir a google.com y salir.
- La próxima vez, Drive se abre en la última carpeta usada.
- Para volver a una planilla de la PC, usar "De la PC…".
- El asistente solo **lee**: no modifica nada en Drive.
- Si Google no deja iniciar sesión ("Este navegador o app pueden no ser seguros"), avisar: es una
  protección de Google contra navegadores automatizados.

Los pasos que siguen se muestran para Contribución; para Tributos es igual agregando `tributos`.
Los archivos de Tributos llevan `_tributos` en el nombre (`vista_previa_tributos.csv`,
`cuentas_agregadas_tributos.csv`); los de Adicional mercantil, `_mercantil`.

Seguir este orden:

### Paso 1: revisar (no abre el navegador)

```powershell
.\.venv\Scripts\python.exe agregar_cuentas_migf.py revisar
```

Genera `resultados\vista_previa.csv` (se abre con Excel), que indica por cada fila si se va a
cargar o se va a omitir, y por qué. **Leerlo antes de cargar.** Prestar atención a las notas:

- **"OJO: dice 'no administramos' o 'no pagar'"**: esas filas **se cargan igual**. Si no se
  quieren agregar, quitarlas de la planilla antes.
- **"sin unidad"**: se carga con la unidad vacía.
- **"unidad con letras"**: confirmar que el sitio la acepta.

Se omiten las filas sin cuenta corriente o padrón numérico, las cuentas repetidas y (solo en
Contribución) las direcciones donde no se puede saber cuál es la unidad. En Tributos eso queda
como aviso y la fila se carga igual.

### Paso 2: explorar (opcional, no guarda nada)

```powershell
.\.venv\Scripts\python.exe agregar_cuentas_migf.py explorar
```

Abre el formulario "Agregar cuenta" y lo captura. Sirve para diagnosticar si el formulario cambia.

### Paso 3: cargar una cantidad limitada

```powershell
.\.venv\Scripts\python.exe agregar_cuentas_migf.py cargar 1
.\.venv\Scripts\python.exe agregar_cuentas_migf.py cargar 20
```

Agrega solo esa cantidad de cuentas pendientes. Conviene revisar el resultado en "Mis cuentas"
antes de seguir.

### Paso 4: cargar todas

```powershell
.\.venv\Scripts\python.exe agregar_cuentas_migf.py cargar todas
```

**La Intendencia envía un correo por cada cuenta agregada.**

### Resultados

`resultados\cuentas_agregadas.csv` registra cada intento:

| Estado | Significado |
|---|---|
| `agregada` | El sitio confirmó el alta (o avisó que la cuenta ya estaba registrada). No se vuelve a intentar |
| `no figura` | La anota "Verificar": figuraba agregada pero no está en "Mis cuentas". Se vuelve a intentar |
| `rechazada` | El sitio mostró un error o pidió confirmación (ver la columna `nota`) |
| `omitida` | La fila no se intentó porque faltan datos o son dudosos (ver `nota`) |
| `revisar` | El sitio no respondió nada reconocible: verificar en "Mis cuentas" |
| `error` | El programa no pudo completar el formulario |

Si una fila falla, se anota la causa y se sigue con la siguiente. Se cargan primero las filas
nunca intentadas y al final se reintentan las que fallaron. Una cuenta reintentada aparece más
de una vez: vale la línea de más abajo.

Cuando el sitio pregunta "La cuenta está dada de baja. ¿Deseas continuar?", el programa **no
confirma**. Si corresponde agregarla, hacerlo a mano.

El programa solo se detiene si se cierra la ventana, vence la sesión o hay 10 errores seguidos
sin respuesta del sitio.

No borrar este archivo: es lo que evita repetir altas. No dejarlo abierto en Excel mientras se
carga, porque el programa no podría escribir en él.

### Verificar que las cuentas estén en "Mis cuentas"

```powershell
.\.venv\Scripts\python.exe agregar_cuentas_migf.py tributos verificar
```

En la ventana: botón **"Verificar en Mis cuentas"** (del tipo elegido). Recorre todas las páginas de
"Mis cuentas" y controla, fila por fila de la planilla (las que corresponde cargar), que la cuenta
esté en el sitio. **No modifica nada en la Intendencia.** Tarda unos minutos (recorre ~75 páginas).

- Genera `resultados\verificacion.csv` (o `verificacion_tributos.csv`; botón "Abrir verificación")
  con el resultado de cada fila: `está`, `falta`, o `está pero como <otro tipo>`. También lista las
  cuentas que están en el sitio con ese tipo pero no en la grilla de arriba de la planilla. En
  Tributos domiciliarios y Adicional mercantil no cuenta ahí las del otro tributo: las de la planilla
  del otro y las que el descargador o el verificador de pagos ya identificaron por su factura.
- Las que **faltan** y figuraban `agregada` en el registro se anotan como `no figura`, así que
  "Cargar" las vuelve a intentar.
- Las que **están** en el sitio y el registro de esta PC no tenía como agregadas (por ejemplo, se
  cargaron desde otra computadora o con la versión de Python) se anotan como `agregada`: dejan de
  figurar como pendientes y "Cargar" no las vuelve a intentar.
- Si se aprieta "Detener" a mitad de camino, no se escribe nada.

Cada copia del programa tiene su propio registro (el que está junto al programa que se usa). En una
PC nueva, o si los números de "Agregar cuentas" no coinciden con lo que hay en el sitio, correr
primero "Verificar en Mis cuentas": deja el registro de esa PC al día.

## 3. Quitar las cuentas que no se pagan

Toma las cuentas de la grilla **"NO PAGAR o PAGAN LOS ..."** de la primera hoja (en Contribución "PROP.", en
Saneamiento "INQUILINOS"). Nunca quita una cuenta que no esté en esa grilla, y solo la quita si coinciden
cuenta corriente y padrón. El tipo va primero (si no se indica, Contribución):
`eliminar_cuentas_migf.py saneamiento revisar`, `eliminar_cuentas_migf.py saneamiento eliminar 2753259`.

```powershell
.\.venv\Scripts\python.exe eliminar_cuentas_migf.py revisar
```

No abre el navegador. Genera `resultados\vista_previa_eliminar.csv` con lo que se quitaría y las
filas que no se pueden identificar (sin cuenta corriente o sin padrón). Para los otros tipos,
`vista_previa_eliminar_<tipo>.csv`.

```powershell
.\.venv\Scripts\python.exe eliminar_cuentas_migf.py eliminar 242607
.\.venv\Scripts\python.exe eliminar_cuentas_migf.py eliminar 242607 242608
```

Quita solo las cuentas corrientes indicadas. **Probar primero con una.**

```powershell
.\.venv\Scripts\python.exe eliminar_cuentas_migf.py eliminar todas
```

Quita todas las de la grilla. Antes pide escribir `SI` (en mayúsculas).

El resultado queda en `resultados\cuentas_eliminadas.csv`: `eliminada`, `no encontrada` (no estaba
en "Mis cuentas"), `no se quitó` (no coincide el padrón), `error` o `revisar`. Al final vuelve a
recorrer la lista para comprobar que las quitadas ya no estén.

Si más adelante una cuenta quitada vuelve a la grilla de arriba, borrar sus líneas de
`resultados\cuentas_agregadas.csv` para que el programa de alta la cargue de nuevo.

## 4. Verificar pagos

Tarea **Verificar pagos** de la ventana (o `migf pagos contribucion|tributos|mercantil|saneamiento "RUTA\planilla.xlsx"`).

1. Elegir el tributo (Contribución inmobiliaria, Tributos domiciliarios, Adicional mercantil o Saneamiento).
2. Elegir la planilla de Excel con "Elegir planilla…" (si no se elige, usa la de "Agregar cuentas").
   Se lee la primera hoja; la fila de encabezados es la que tiene "CUENTA CORRIENTE". Si hay una fila
   "NO PAGAR o PAGAN LOS …", solo se revisa la grilla de arriba.
3. "Verificar pagos". Se abre el navegador (iniciar sesión si lo pide), recorre las páginas de Mis cuentas y,
   para cada cuenta del tributo que está en la planilla, entra a "Ver histórico de facturas" y mira la
   **primera fila (la factura más reciente)**. Solo mira: nunca toca "Pagar factura" ni cambia nada.

Resultado: una **copia** de la planilla en la misma carpeta, `<nombre> - pagos AAAA-MM-DD HHMM.xlsx`, con una
columna **Pago** al final de la tabla (la planilla original no se modifica). Valores:

| Pago | Color |
|---|---|
| `Pago en fecha 02/12/2026` (fecha de pago del sitio) | verde |
| `Pago con atraso 21/10/2026` | amarillo |
| `A vencer (vence 22/12/2026)` u otro estado, tal como lo muestra el sitio | rojo |
| `No está en Mis cuentas` (no figura, o figura como otro tributo) | rojo |
| `Error al revisar: …` / `Sin revisar (se detuvo antes)` | rojo |

En **Tributos domiciliarios** y **Adicional mercantil** además se controla que la cuenta sea de ese
tributo. Para eso se mira la última factura (los mismos conceptos que en "Descargar facturas"). Si es del
otro, se agrega al final, en rojo y negrita, por ejemplo `· OJO: la factura es de Tributos domiciliarios`.
Lo averiguado se recuerda, así la próxima vez no se vuelve a bajar la factura.

Al terminar, la ventana ofrece abrirla; "Abrir última planilla con pagos" la vuelve a abrir. Si se corta
(Detener, se cierra el navegador), igual se guarda lo revisado hasta ese momento. Si se vuelve a verificar
una copia ya verificada, se reusa su columna "Pago".

## 5. Consultar deuda

Tarea **Consultar deuda** de la ventana (Ctrl+5), o por línea de comandos:
`migf deuda planilla "RUTA\planilla.xlsx"` o `migf deuda cuentas 844562 660171 …`.

Usa otra página de la Intendencia, **Consulta de Deuda Web** (https://mi.montevideo.gub.uy/app/consdeudaweb/).
La consulta es por número de cuenta corriente, así que sirve para cualquier tributo.

1. Elegir de dónde salen las cuentas:
   - **De una planilla**: "De la PC…" o "De Google Drive…" (la de Drive se baja actualizada en cada uso). Se lee
     la primera hoja, la columna **CUENTA CORRIENTE**; si hay una fila "NO PAGAR o PAGAN LOS …", solo la grilla de
     arriba. Las cuentas repetidas se consultan una sola vez.
   - **Escribir cuentas**: los números separados por espacio, coma o renglón.
2. "Consultar deuda" (o F5). Se abre el navegador; si pide iniciar sesión (ID Uruguay), se hace ahí a mano.
3. Para cada cuenta el asistente hace solo lo mismo que se haría a mano: en "Consentimiento Informado" marca **SI**
   → Siguiente; en "Datos de la persona" marca **Titular**, escribe la cuenta en "N° de cuenta" → Siguiente; en
   "Términos y condiciones" marca **SI** → Siguiente; lee la **Deuda por tributo** y vuelve a empezar con "Para
   consultar otra cuenta presione aquí". **Solo consulta**: no cambia nada.

En la planilla se escribe **"Sin deuda"** o el **importe, desde cuándo y los días** entre paréntesis, por ejemplo
`$6,671.15 desde 01/03/2026 (295 días)`: es la suma de todo lo vencido de "Deuda por tributo", desde la fecha
**Desde** más vieja. Las filas marcadas "a vencer" no cuentan.

Resultado:
- Con planilla: una **copia** en la misma carpeta, `<nombre> - deuda AAAA-MM-DD HHMM.xlsx`. Se completa la columna
  **¿Pagó? / deuda** si la planilla la tiene (si no, se agrega una columna **Deuda** al final) y, si hay columna
  **Fecha de control**, la fecha de la consulta. Los casos especiales se anotan en **Observación** (sin borrar lo
  que ya decía): deuda vencida que el sitio muestra sin fecha, o el motivo cuando una cuenta no se pudo consultar. También una hoja **Detalle deuda** con cada fila de deuda (desde,
  hasta, deuda, multas, recargos, total, días). La planilla original no se modifica. Si es de Google Drive, la copia
  queda en `Planillas\Google Drive\` (en Drive no se cambia nada).
- Con cuentas escritas: `resultados\Consulta de deuda AAAA-MM-DD HHMM.xlsx` (hojas "Resumen" y "Detalle deuda").

| Texto | Color |
|---|---|
| `$6,671.15 desde 01/03/2026 (295 días)`: la deuda más vieja tiene más de 50 días | rojo, negrita |
| `$1,200.00 desde 01/12/2026 (20 días)`: deuda de menos de 50 días | amarillo |
| `Sin deuda` | verde |
| `$50.00` (Observación: deuda vencida sin fecha en el sitio) | amarillo |
| `No se pudo consultar: …` (cuenta inexistente, error del sitio) | gris |

Si se corta (Detener, se cierra el navegador), igual se guarda lo consultado. Si el sitio cambia y algo falla,
`migf deuda explorar <cuenta>` consulta una sola cuenta y guarda una captura de cada pantalla en `exploracion\`.

## Problemas frecuentes

- **Se quedó esperando después del login:** verificar que se haya completado el código del correo.
- **Falló en alguna pantalla:** en `exploracion\` queda una captura (los errores empiezan con
  `error_` o `alta_`).
- **"No such file or directory":** PowerShell no está parado en la carpeta del proyecto.

## Cuidado con los datos

La sesión iniciada se guarda en
`%LOCALAPPDATA%\Asistente de Tributos Intendencia Montevideo\perfil_navegador` (de cada usuario de
Windows), y `exploracion\`, `resultados\`, `facturas_descargadas\` y `Planillas\` contienen datos de
propietarios y cuentas. No compartir esas carpetas.
