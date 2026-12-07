# Diccionario de datos

Los tiempos persistidos en SQLite están en UTC. Los tiempos de procesamiento están en milisegundos.

| Tabla | Campos | Integridad y significado |
| --- | --- | --- |
| `participants` | `id` entero, `name`, `description`, `model`, `consent_at`, `updated_at` | ID primario. La fecha inicial proviene del primer consentimiento. La actualización indica la última renovación de referencias. |
| `consents` | `id`, `participant_id`, `purpose`, `policy`, `created_at` | Una fila por registro o renovación. Las filas migradas conservan su fecha con política v1. |
| `face_references` | `id`, `participant_id`, `slot`, `pose`, `model`, `dimensions`, `embedding`, `created_at` | Referencia y vector cifrado unidos en la misma fila. El paso 1–8 es único por perfil. El contenido cifrado representa float32 little-endian. |
| `verifications` | `id`, `participant_id`, `created_at`, `distance`, `threshold`, `matched`, `outcome`, `duration`, `model`, `reference_count`, `margin` | Una fila por comparación válida. `outcome` distingue suficiente, insuficiente y no concluyente. El campo `matched` conserva compatibilidad histórica. Campos técnicos anteriores pueden estar ausentes. |
| `settings` | `name`, `value`, `updated_at` | Clave primaria textual. Se guardan el umbral y margen configurados. |
| `events` | `id`, `participant_id`, `kind`, `vectors`, `duration`, `created_at` | Registra el volumen y tiempo de operaciones completadas. La exploración agrega una fila anónima. Los tiempos históricos desconocidos son nulos. |

Las referencias, consentimientos, verificaciones y eventos vinculados tienen claves foráneas con borrado en cascada. Los índices cubren historial por participante y fecha, consentimientos por participante y eventos por tipo y fecha.
