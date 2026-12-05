# RGB-69 · Copias de seguridad y prueba de restauración

Estado: en curso en Notion; diseño adelantado. Falta configurar el destino europeo y ejecutar una restauración controlada. Tarea Notion: [Copias de seguridad y prueba de restauración](https://app.notion.com/p/eb57179bc2fa8374afce816bb3094560) (ID interno 42, orden 45).

## Objetivo y criterios

- Crear una copia diaria completa de PostgreSQL.
- Retener 30 días de copias dentro de la Unión Europea.
- Documentar y probar una restauración completa en un entorno separado, sin sobrescribir producción.
- Conservar evidencia de fecha, integridad, versión del esquema y resultado de la restauración.

## Diseño recomendado

1. Ejecutar el proceso desde un job de GCP en una región europea, con una cuenta de servicio de permisos mínimos y el secreto de base leído desde Secret Manager.
2. Escribir la copia en un bucket cuya ubicación europea y política de retención estén configuradas y verificadas. La tarea diaria no debe depender de una variable opcional para que la copia se conserve.
3. Configurar retención de 30 días en el bucket y cifrado conforme a la política del proyecto.
4. Separar la copia diaria de la prueba mensual de restauración. Esta última restaura a una base aislada dentro de la UE y valida esquema/migraciones, tablas con RLS y una lectura de aplicación; contar filas de `audit_events` por sí solo no demuestra que la restauración sea completa.
5. Registrar alertas de fallo y una guía de restauración operativa.

## Límites

- No leer `PROD_DATABASE_URL` en un workflow de PR.
- No transferir un dump de producción a un runner de GitHub.
- No restaurar sobre producción.
- No ejecutar el job productivo hasta confirmar URL de conexión apta para `pg_dump`, ubicación del bucket, cuenta de servicio, retención y destino aislado de restauración.

## Pendiente antes de implementar

- Confirmar el bucket/ubicación europeos y su ciclo de vida de 30 días.
- Confirmar la conexión directa o pooler compatible con el volcado completo.
- Elegir el destino aislado mensual para PostgreSQL 16 y definir el borrado seguro del entorno temporal.
- Añadir alarmas y evidencia de ejecución y restauración.
