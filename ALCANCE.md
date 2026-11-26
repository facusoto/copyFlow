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
