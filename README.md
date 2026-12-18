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

Funciona con **Contribución inmobiliaria**, **Tributos domiciliarios** y **Adicional mercantil**.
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
- La planilla original **nunca se modifica**: el verificador de pagos guarda una copia nueva.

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
- Para quien mantiene el programa: está hecho en Python (con Playwright para manejar el navegador y
  openpyxl para las planillas). `construir.bat` arma el ejecutable y el actualizador. En la carpeta
  `pruebas/` hay copias simuladas del sitio para probar los cambios sin tocar cuentas reales.
