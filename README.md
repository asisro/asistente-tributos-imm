# Asistente de Tributos — Intendencia de Montevideo

Un programa para Windows que hace por vos las tareas repetitivas de
**"Mi gestión de facturas"** de la Intendencia de Montevideo
([mi.montevideo.gub.uy](https://mi.montevideo.gub.uy/app/migf/)).

En lugar de entrar cuenta por cuenta a la página, el asistente abre el navegador, recorre las cuentas
y hace el trabajo solo, mientras vos ves en pantalla lo que va haciendo.

---

## ¿Qué hace?

| Tarea | En palabras simples | ¿Cambia algo en la Intendencia? |
|---|---|---|
| **Descargar facturas** | Baja la factura más reciente (en PDF) de cada cuenta y la guarda en una carpeta, ordenada por tipo de tributo. | No |
| **Agregar cuentas** | Lee una planilla de Excel con la lista de cuentas y las va agregando a "Mis cuentas", una por una. | Sí |
| **Quitar una cuenta** | Saca de "Mis cuentas" una cuenta que ya no corresponde. | Sí, y **no se puede deshacer** |
| **Verificar pagos** | Mira si la última factura de cada cuenta de la planilla está paga, en fecha o con atraso, y lo anota en una copia de la planilla. | No |
| **Consultar deuda** | En "Consulta de Deuda Web" consulta la deuda de cada cuenta de la planilla y anota "Sin deuda" o el importe, desde cuándo y cuántos días, en una copia de la planilla. Marca en rojo la deuda de más de 50 días. | No |

Funciona con **Contribución inmobiliaria**, **Tributos domiciliarios**, **Adicional mercantil** y **Saneamiento**.
Las facturas de Adicional mercantil se reconocen solas (por los conceptos de la factura) y se guardan aparte.

---

## Cómo se usa

1. **Abrís el asistente** y elegís la tarea.
2. **Elegís la planilla** de Excel con las cuentas, si la tarea la necesita. Puede estar en la computadora
   o en Google Drive.
3. **Apretás el botón** de la tarea.
4. Se abre una ventana del navegador en la página de la Intendencia. **La primera vez iniciás sesión vos**
   con tu ID Uruguay y el código que llega por correo. La sesión queda guardada para las próximas veces.
5. El asistente trabaja solo. En la ventana ves cada cuenta que procesa y si salió bien o no.
   Con **Detener** se frena entre una cuenta y la siguiente.

Si una cuenta da error, el asistente lo anota y **sigue con la siguiente**: no hace falta empezar de nuevo.

### Qué conviene saber

- **Tu contraseña no se guarda en el programa.** El inicio de sesión se hace en la página oficial, como siempre.
- **Todo queda en tu computadora**: facturas, planillas y registros de lo que se hizo.
  No se manda nada a ningún otro lado.
- **De a una tarea por vez.** No abras dos copias del asistente al mismo tiempo.
- **Probá primero con pocas cuentas.** Al agregar cuentas se puede elegir una cantidad chica para probar.
- **Quitar cuentas no tiene vuelta atrás**: la Intendencia manda un correo por cada cuenta quitada.
  Por eso el asistente siempre pide confirmación antes.
- La planilla original **nunca se modifica**: el verificador de pagos y la consulta de deuda guardan una copia nueva.

### Planillas de ejemplo

En la carpeta [**ejemplos/**](ejemplos) hay una planilla vacía de cada tipo, con el formato y los nombres de
columnas que espera el asistente:

- [Ejemplo - Contribución inmobiliaria.xlsx](ejemplos/Ejemplo%20-%20Contribuci%C3%B3n%20inmobiliaria.xlsx)
- [Ejemplo - Tributos domiciliarios.xlsx](ejemplos/Ejemplo%20-%20Tributos%20domiciliarios.xlsx)
- [Ejemplo - Adicional mercantil.xlsx](ejemplos/Ejemplo%20-%20Adicional%20mercantil.xlsx)
- [Ejemplo - Saneamiento.xlsx](ejemplos/Ejemplo%20-%20Saneamiento.xlsx)

Lo importante:
- Se usa **la primera hoja** del archivo. Los encabezados van en la fila 1 y no se les cambia el nombre:
  **DIRECCIÓN**, **PADRÓN**, **CUENTA CORRIENTE** y **COMENTARIOS** son obligatorias.
- Hay **dos grillas**: arriba, las cuentas que se manejan; abajo de la fila **"NO PAGAR o PAGAN LOS …"**, las
  que no. Esa fila separadora tiene que estar, aunque no haya nada debajo.
- Si es un apartamento o local, la dirección termina con la unidad ("Av. Ejemplo 1234 ap 501").

Cada archivo trae una hoja **"Cómo completar"** que explica cada columna.

---

## Instalarlo o actualizarlo

Necesitás una computadora con **Windows 10 u 11**. Usa el **Microsoft Edge** que ya viene con Windows,
así que no hay que instalar nada más.

1. Entrá a [**Releases**](https://github.com/asisro/asistente-tributos-imm/releases) (la lista de versiones) y abrí la más nueva.
2. En "Assets", bajá **`Actualizar.Asistente.de.Tributos.exe`**.
3. Cerrá el asistente si está abierto y ejecutá el archivo que bajaste.
   - Si el asistente ya estaba instalado, lo encuentra y lo actualiza. **Se conservan** la sesión,
     las planillas, las facturas y los registros.
   - Si es la primera vez, te pregunta en qué carpeta instalarlo.
4. Si Windows muestra "Windows protegió su PC", tocá **"Más información"** y después **"Ejecutar de todas formas"**.

**¿Querés volver a una versión anterior?** En [Releases](https://github.com/asisro/asistente-tributos-imm/releases) están todas las versiones.
Bajás el actualizador de la que quieras y lo ejecutás de la misma forma.

---

## Más información

- [**INSTRUCCIONES.md**](INSTRUCCIONES.md): el manual completo, con el detalle de cada tarea, las
  opciones y qué hacer si algo falla.
- [**Información técnica**](#información-técnica) (abajo): para quien mantenga o modifique el programa.

---

## Información técnica

### Tecnologías

| Pieza | Para qué se usa |
|---|---|
| **Python 3** | Lenguaje de todo el proyecto. |
| **[Playwright](https://playwright.dev/python/)** | Maneja el navegador: abre páginas, hace clics, completa formularios, lee tablas e intercepta las descargas. |
| **Microsoft Edge** (`channel="msedge"`) | El navegador que se automatiza. Viene con Windows, así que el ejecutable no tiene que traer uno propio. |
| **openpyxl** | Lee las planillas de Excel y escribe la copia con la columna "Pago" (colores, comentarios). |
| **tkinter / ttk** | La ventana del asistente (viene con Python, sin dependencias extra). |
| **PyInstaller** | Empaqueta todo en un `.exe` que no necesita Python instalado, y arma el actualizador de un solo archivo. |
| **Biblioteca estándar** (`zlib`, `csv`, `json`, `urllib`…) | Lectura del texto de los PDF, registros CSV, configuración y descargas. |

### Cómo está organizado

| Archivo | Qué hace |
|---|---|
| `descargar_facturas_migf.py` | Descarga de facturas. También tiene lo común: abrir el navegador, iniciar sesión, recorrer "Mis cuentas". |
| `agregar_cuentas_migf.py` | Lee la planilla, agrega cuentas y verifica cuáles están realmente en el sitio. |
| `eliminar_cuentas_migf.py` | Quita cuentas (con controles: la cuenta y el padrón deben coincidir con la planilla). |
| `verificar_pagos_migf.py` | Lee el estado de la última factura y escribe la copia de la planilla. |
| `consultar_deuda_migf.py` | Consulta la deuda en "Consulta de Deuda Web" (otra aplicación de la Intendencia, con el mismo inicio de sesión) y escribe la copia de la planilla. |
| `drive_migf.py` | Baja planillas de Google Drive. |
| `gui_migf.py` | La ventana. Corre cada tarea como un proceso aparte y muestra lo que va escribiendo. |
| `migf.py` | Punto de entrada del `.exe`: sin argumentos abre la ventana; con argumentos funciona por línea de comandos. |
| `construir.bat`, `armar_actualizador.py`, `actualizador_migf.py` | Armado del ejecutable y del actualizador. |
| `pruebas/` | Sitios simulados para probar sin tocar cuentas reales. |

Cada tarea es también un programa de línea de comandos (`python <archivo>.py ayuda` muestra sus opciones).
La ventana no repite la lógica: lanza esos mismos programas y lee su salida línea por línea. Para pasarle
datos a la ventana (por ejemplo, dónde quedó la planilla de pagos) usan líneas especiales como `@@PAGOS {...}`.
Para "Detener", la ventana crea un archivo `detener.flag` que los programas revisan entre cuenta y cuenta.

### Problemas de la automatización y cómo se resolvieron

El sitio de la Intendencia está hecho con **JSF / PrimeFaces**: casi todo se actualiza por AJAX, sin
recargar la página. Estos fueron los puntos difíciles:

- **Esperar a que la página termine.** La red queda quieta antes de que aparezca la pantalla siguiente
  (hay un indicador de carga propio). En lugar de esperar "a la red", se espera a que aparezca un elemento
  concreto de la pantalla siguiente (la tabla del histórico, el mensaje de éxito, etc.).
- **Texto oculto en las tablas.** Cada celda trae un título oculto (`<span class="ui-column-title">`) para la
  vista de celular. Comparar con `textContent` fallaba. Se compara con el texto **visible** (`inner_text()`),
  y al leer tablas se descartan esos títulos.
- **Paginado.** "Mis cuentas" muestra 5 cuentas por página y el paginador solo muestra unos 10 números a la vez.
  Para ir a una página lejana se salta al número visible más cercano y se repite. Se descarga mientras se
  recorre, página por página, para no tener que leer primero cientos de cuentas.
- **El PDF de la factura.** El número de factura es un botón de formulario con
  `onclick="this.form.target='_blank'"`: abre el PDF en una pestaña nueva, y volver a pedir esa dirección
  no devuelve el PDF. La solución: antes del clic se cambia el destino del formulario a la misma pestaña, y se
  **intercepta la respuesta** con `context.route()`. Se guardan los bytes del PDF y al navegador se le contesta
  "204 sin contenido", así la página no cambia y no quedan pestañas en blanco.
- **Distinguir Adicional mercantil de Tributos domiciliarios.** En el sitio las dos son "Tributos domiciliarios".
  La diferencia está en los conceptos de la factura ("ADICIONAL MERCANTIL" o "TASA GENERAL"). El texto del PDF
  se lee **sin bibliotecas externas**: se descomprimen los bloques del PDF con `zlib` y se extraen las cadenas
  de texto. El resultado se recuerda por cuenta para no volver a abrir la factura.
- **Diálogos de confirmación.** Al quitar una cuenta, PrimeFaces va acumulando copias ocultas del mismo diálogo:
  se usa siempre la última copia, se espera el mensaje de éxito y se recarga la lista después de cada baja.
  El diálogo "La cuenta está dada de baja, ¿deseas continuar?" nunca se confirma.
- **Saber si algo salió bien de verdad.** Una cuenta se da por agregada solo si aparece "Cuenta registrada
  con éxito" **y** el número de cuenta en pantalla. Además, "Verificar en Mis cuentas" recorre el sitio y
  compara contra la planilla, para detectar diferencias.
- **Seguridad.** El descargador y el verificador de pagos solo leen: nunca hacen clic en elementos con textos
  como eliminar, quitar, agregar o pagar, y rechazan cualquier diálogo de confirmación.
- **Iniciar sesión.** El login con ID Uruguay pide un código por correo, así que lo hace la persona. El navegador
  usa un **perfil persistente** (en `%LOCALAPPDATA%`), así la sesión dura entre usos. Como Edge no da un error
  claro si ese perfil ya está abierto, el programa lo detecta antes (por el archivo de bloqueo) y avisa.
- **Redirecciones durante la carga.** A veces el sitio redirige mientras carga y Playwright informa
  `net::ERR_ABORTED`. Se tolera ese caso y se sigue con la página a la que se llegó.
- **Consulta de deuda: cada "Siguiente" recarga la página entera.** Leer la pantalla justo en ese momento daba
  "Execution context was destroyed"; la lectura se reintenta cuando la página termina de cargar. Además, el campo
  del número de cuenta aparece por AJAX medio segundo después de elegir "Titular", y sus etiquetas no están
  asociadas al campo: se lo busca por el texto de ayuda o por la etiqueta, lo que aparezca primero.
- **Errores sueltos.** Si una cuenta falla, se guarda una captura de la pantalla y el motivo, y se sigue con la
  siguiente. Solo se frena si se cierra el navegador, vence la sesión o hay muchos errores seguidos.

### Google Drive sin credenciales técnicas

Para no exigir crear credenciales en Google Cloud, las planillas de Drive se bajan **usando la sesión del navegador**:
la persona inicia sesión en Google en la misma ventana de Edge del asistente, abre la planilla, y el programa
detecta su identificador y la baja con la exportación a Excel de Google Sheets
(`/export?format=xlsx`), aprovechando las cookies de esa sesión. Para que Google no bloquee el inicio de sesión,
ese navegador se abre sin las marcas de automatización. Si la respuesta no es un archivo de Excel válido, se
avisa que falta iniciar sesión.

### Ejecutable y actualizador

- **PyInstaller en modo carpeta** (no "un solo archivo"): arranca más rápido y los antivirus lo marcan menos.
- `construir.bat` construye en una carpeta aparte y después reemplaza **solo** el `.exe` y `_internal`, sin
  tocar los datos que hay al lado (sesión, planillas, facturas, registros). Reintenta el reemplazo porque los
  antivirus retienen unos segundos los archivos recién creados.
- El ejecutable no tiene consola: `migf.py` redirige la salida y fuerza UTF-8, porque si no la ventana
  mostraba los acentos rotos y los mensajes desordenados.
- El **actualizador** es un `.exe` de un solo archivo que lleva adentro un `.zip` con la versión nueva. Encuentra
  la instalación, se niega a actualizar si el asistente está abierto **desde esa carpeta** (mirando la ruta de
  cada proceso, para no confundirse con copias de otros usuarios en un servidor), aparta la versión anterior y
  la restaura si algo falla.

### Pruebas

No se prueba contra el sitio real: hace falta un login personal, y agregar o quitar cuentas cambia datos de
verdad. Hay dos niveles:

- **Unit tests** (`pruebas/unitarias/`, con **pytest**): la lógica sin navegador. Prueban cómo se leen las
  planillas, qué filas se omiten y por qué, la unidad que se saca de la dirección, el texto de la deuda, la
  columna "Pago", el texto de los PDF y que todos los tipos de tributo estén en todos lados. Tardan un par de segundos.
- **Sitios simulados** (`pruebas/sitio_simulado_*.py`, `pruebas/prueba_*.py`): pequeños servidores web locales
  que reproducen el HTML real (tomado de capturas), con sus trampas: títulos ocultos, paginado, diálogos
  duplicados, PDF por formulario y páginas que se recargan. Cada prueba corre el programa de verdad con un
  navegador y termina con `RESULTADO: OK` o `RESULTADO: FALLA`.

Para correr todo y ver un resumen:

```
correr_pruebas.bat              todas (unos 5 minutos)
correr_pruebas.bat rapidas      solo los unit tests
correr_pruebas.bat deuda        solo las que tienen "deuda" en el nombre
```

Conviene correrlo antes de cada versión nueva.

### Preparar el entorno de desarrollo

```
python -m venv .venv
.venv\Scripts\pip install playwright openpyxl pyinstaller pytest
.venv\Scripts\python.exe gui_migf.py        # abre la ventana
construir.bat                               # arma dist\ con el .exe y el actualizador
```

Los datos personales (sesión del navegador, planillas, facturas, registros) están excluidos del repositorio
en `.gitignore`.
