# Instrucciones

Tres programas para "Mi gestión de facturas" de la Intendencia de Montevideo
(https://mi.montevideo.gub.uy/app/migf/):

| Programa | Para qué sirve | ¿Modifica algo en la Intendencia? |
|---|---|---|
| `descargar_facturas_migf.py` | Descarga en PDF la factura más reciente de cada cuenta | No |
| `agregar_cuentas_migf.py` | Agrega cuentas de Contribución Inmobiliaria desde la planilla | **Sí** |
| `eliminar_cuentas_migf.py` | Quita las cuentas de la grilla "NO PAGAR o PAGAN LOS PROP." | **Sí** |

## Versión con ventana: "Asistente de Tributos Intendencia Montevideo"

Es la forma más simple de usar los tres programas: no requiere instalar Python ni escribir comandos.

1. Copiar la carpeta completa `Asistente de Tributos Intendencia Montevideo` a la computadora
   (sirve cualquier Windows 10/11; usa el Microsoft Edge que ya trae).
2. Poner la planilla en la subcarpeta `Planillas`, o elegirla desde la pestaña "Agregar cuentas"
   con el botón "Elegir planilla…" (queda recordada).
3. Abrir `Asistente de Tributos Intendencia Montevideo.exe`. Tiene tres pestañas:
   - **Descargar facturas**: elegir el tipo de cuenta (o dejar "(todos)") y "Descargar", o abrir
     "Mis cuentas" para navegar a mano.
   - **Agregar cuentas**: "Revisar", luego cargar una cantidad chica de prueba y después todas.
   - **Quitar una cuenta**: escribir la cuenta corriente y "Quitar cuenta". Solo quita cuentas de la
     grilla "NO PAGAR o PAGAN LOS PROP." y pide confirmación. Para quitar varias a la vez se usa
     la línea de comandos (`migf quitar eliminar todas`, ver abajo).
4. El inicio de sesión (ID Uruguay y código del correo) se hace en la ventana del navegador que se abre.
   Lo que va pasando se ve en el panel de registro. **Detener** frena entre una cuenta y la siguiente.

Los resultados quedan junto al `.exe`, en `resultados`, `facturas_descargadas` y `exploracion`.
No se comparte la carpeta `perfil_navegador` (guarda la sesión iniciada).

Desde la línea de comandos el mismo `.exe` acepta: `facturas`, `agregar` o `quitar` seguidos de las
opciones de cada programa, por ejemplo `"Asistente de Tributos Intendencia Montevideo.exe" quitar eliminar 242607`
(y `... quitar ayuda` para verlas).

Para generar el `.exe` (solo en la computadora de desarrollo): ejecutar `construir.bat`; el resultado queda
en `dist`. Hay que repetirlo cada vez que se cambie el código.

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

Se abre una ventana de Chromium. En ella:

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
el perfil del navegador.

### Todas las cuentas

```powershell
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar
```

Recorre todas las páginas de "Mis cuentas" y baja la factura más reciente de cada cuenta.

### Un solo tipo de cuenta

```powershell
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar "TRIBUTOS DOMICILIARIOS"
.\.venv\Scripts\python.exe descargar_facturas_migf.py descargar "CONTRIBUCION INMOBILIARIA"
```

- El nombre se compara con la columna "Tipo de cuenta".
- No importan las mayúsculas ni las tildes, y alcanza con una parte (`"contribucion"`).
- Si tiene espacios, va entre comillas.
- Si no coincide ninguna, muestra los tipos disponibles.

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
    CONTRIBUCION INMOBILIARIA\
```

Cada archivo se llama `cuenta_tipo_numero-de-documento.pdf`. Si la factura más reciente ya está
descargada, no se vuelve a bajar.

Si una cuenta falla, sigue con las demás y al final lista las que quedaron sin descargar. Con
3 fallos seguidos se detiene.

## 2. Agregar cuentas de Contribución Inmobiliaria

Lee la **primera hoja** de `Planillas\Copia de Contribución.xlsx`. Usa las columnas
DIRECCIÓN, PADRÓN, CUENTA CORRIENTE y COMENTARIOS. **Solo carga la grilla de arriba**: lo que
está debajo de la fila "NO PAGAR o PAGAN LOS PROP." no se carga. La unidad se toma del final de la dirección
(`ap 503` da `503`).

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

Se omiten las filas sin cuenta corriente o padrón numérico, las cuentas repetidas y las
direcciones donde no se puede saber cuál es la unidad.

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
| `agregada` | El sitio confirmó el alta. No se vuelve a intentar |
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

## 3. Quitar las cuentas que no se pagan

Toma las cuentas de la grilla **"NO PAGAR o PAGAN LOS PROP."** de la primera hoja. Nunca quita
una cuenta que no esté en esa grilla, y solo la quita si coinciden cuenta corriente y padrón.

```powershell
.\.venv\Scripts\python.exe eliminar_cuentas_migf.py revisar
```

No abre el navegador. Genera `resultados\vista_previa_eliminar.csv` con lo que se quitaría y las
filas que no se pueden identificar (sin cuenta corriente o sin padrón).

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

## Problemas frecuentes

- **Se quedó esperando después del login:** verificar que se haya completado el código del correo.
- **Falló en alguna pantalla:** en `exploracion\` queda una captura (los errores empiezan con
  `error_` o `alta_`).
- **"No such file or directory":** PowerShell no está parado en la carpeta del proyecto.

## Cuidado con los datos

`perfil_navegador\` puede conservar la sesión iniciada, y `exploracion\`, `resultados\`,
`facturas_descargadas\` y `Planillas\` contienen datos de propietarios y cuentas. No compartir
esas carpetas.
