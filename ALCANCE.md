# Alcance de copyFlow

Referencia para decidir qué entra al proyecto y qué no.

## Idea central

**La producción es la unidad y todo cuelga de ella:** el material en bruto, quién lo filmó, en
qué PC está, qué versiones se mandaron, qué pidió el productor y cuál es el archivo final.

Una función nueva entra si le agrega algo a la producción. Si no, no entra.

## Nivel 1: lo que ya existe

- **Ingesta:** copia verificada de tarjetas con estructura fija de carpetas.
- **Catálogo:** todas las producciones, por cliente y fecha.
- **Sincronización:** qué producción está en qué PC, con Syncthing.
- **Portadas:** cuadros de los videos de cada producción.

## Para la v1: ejecutable autónomo

El objetivo es un `.exe` con todo adentro, que no necesite Syncthing instalado de antes.

1. **Bandeja e inicio con Windows.**
   - Cerrar la ventana la esconde en la bandeja; el menú del ícono ofrece Abrir, Pausar sincronización y Salir.
   - Una opción de la configuración lo hace arrancar con Windows, solo para el usuario y escondido en la bandeja.
   - Solo puede haber una copia abierta: si se abre de nuevo, se muestra la ventana que ya estaba.
2. **ffmpeg incluido.** Ya viene en el `.exe`. Solo la versión que corre desde el código lo busca en la PC.
3. **Syncthing propio.**
   - `syncthing.exe` va dentro del paquete (licencia MPL 2.0).
   - Su configuración vive aparte, en `%LOCALAPPDATA%\copyFlow\syncthing`.
   - Arranca sin consola junto con CopyFlow y se cierra prolijo con "Salir".
   - El panel queda solo en `127.0.0.1`, con una clave que genera CopyFlow.
   - No se actualiza solo: viaja con cada versión de CopyFlow.
   - Plan B: si no puede usar el suyo, funciona con un Syncthing instalado, como hasta ahora.
4. **Adoptar la instalación existente.**
   - Se copian la identidad (`cert.pem`/`key.pem`) y la configuración, así se mantiene el mismo ID y el otro no tiene que volver a enlazar.
   - Se apaga el arranque automático del Syncthing viejo; nunca pueden correr los dos con la misma identidad.
   - Antes de hacer nada se muestra qué se copia y qué se apaga, y el usuario lo confirma.
   - Hay que revisar primero la versión instalada, porque la 2.x cambió su base de datos.
5. **Asistente de PC nueva en Sincronización.** Los pasos se hacen en este orden:
   1. Nombre de la PC o de la persona, que también sirve para saber quién hizo cada cosa.
   2. El código propio, con un botón Copiar y, si suma, un QR.
   3. Se pega el código del otro, y el otro acepta o rechaza la conexión desde CopyFlow.
   4. Al llegar la carpeta compartida, se elige dónde va la raíz.
   5. La carpeta se crea en pausa y recién se arranca después de escribir el `.stignore` sin ninguna producción elegida. Así una PC nueva no baja todo de golpe. La Papelera queda puesta como versionado.
6. **Panel de Syncthing.** No se borra: queda escondido detrás de un "Abrir panel avanzado" para emergencias.

Orden: bandeja → Syncthing propio, probado con una configuración de prueba → asistente → adopción
en la PC real, con confirmación, y `.exe` nuevo.

## Nivel 2: lo próximo (uso interno, dos PCs)

1. **Entregables y archivo final.**
   - Una producción tiene uno o más entregables (por ejemplo "Reel 9:16" o "Institucional 16:9").
   - Cada entregable tiene versiones (v1, v2…) y una de ellas queda marcada como **final**.
   - Cuando hay final, la portada sale de ahí y no del material en bruto.
2. **Revisión enlazada.** El sistema de review sigue siendo un servicio aparte; CopyFlow solo se conecta a él.
   - Cada versión se manda a revisión desde CopyFlow.
   - Se ve a quién le toca (al productor o a nosotros), los cambios pendientes y un resumen por cliente.
   - El cliente sale de la producción, así que la review no necesita conocer los clientes.
   - Los comentarios se exportan como marcadores de Resolve.
   - Si la review no responde, CopyFlow sigue funcionando igual.
3. **Ficha de la producción.** Incluye solo campos que algo use:
   - los entregables, con formato y duración;
   - quién filmó, que ya se conoce por la ingesta;
   - el estado: en rodaje, edición, revisión o entregada.
4. **Cierre.** Cuando una producción queda entregada, CopyFlow propone liberar el material en
   bruto en una de las PCs.

### Preparación para roles, sin cuentas todavía

- **Quién hizo cada acción.** Cada acción importante queda en el registro de la producción con el
  nombre de quien la hizo, o de la PC: ingesta, envío a revisión, marcado como final.
- **Ids estables.** Producciones y entregables tienen ids que no dependen solo de la ruta.

Con eso el nivel 2 queda listo para el nivel 3 sin cerrar ninguna puerta.

## Nivel 3: producto para otras productoras (a futuro)

Usuarios con roles (editor, productor, camarógrafo), varias productoras y trazabilidad de quién
hizo qué.

Es **otro producto**, no una extensión de este:

- Hoy CopyFlow corre en el escritorio y se apoya en Syncthing, sin servidor.
- Este nivel necesita:
  - un servidor central con cuentas y permisos;
  - los datos de cada productora separados;
  - instalación sin asistencia;
  - soporte y licencias.

Se decide cuando otra productora quiera usarlo. Mientras tanto, el uso propio es el caso de prueba.

## Fuera de alcance (por ahora)

- Editar video, que sigue siendo Resolve.
- Presupuestos y facturación.
- Calendario de rodajes y agenda.
