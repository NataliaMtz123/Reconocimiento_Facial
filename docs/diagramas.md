# Diagramas de FaceVector AI

## Arquitectura

```mermaid
flowchart LR
    U["Participante · navegador local"] -->|"Foto y consentimiento"| R["Flask · rutas y controladores"]
    R -->|"Detección y calidad"| V["Pillow y OpenCV"]
    V -->|"Rostro RGB"| M["Keras + TensorFlow · FaceNet"]
    M -->|"Embedding real"| R
    R --> B["Borrador efímero · RAM"]
    R --> P["Repositorio SQLite"]
    P -->|"Fernet"| D[("SQLite · referencias cifradas")]
    R -->|"Continuación, resultado o datos del visor"| U
```

## Procesamiento facial

```mermaid
flowchart TD
    A["Leer JPG, PNG o WebP autorizado"] --> B{"¿Formato y tamaño válidos?"}
    B -->|Sí| C{"¿Un rostro frontal?"}
    C -->|Sí| D["Recortar con margen y evaluar tamaño, luz y nitidez"]
    D --> E{"¿Calidad suficiente?"}
    B -->|No| X["Indicar problema y permitir una nueva captura"]
    C -->|No| X
    E -->|No| X
    E -->|Sí| F["Redimensionar a 160 × 160 RGB"]
    F --> G["Tensor float32 · píxeles de −1 a 1"]
    G --> H["Inferencia FaceNet en TensorFlow"]
    H --> I["Validar salida y normalizar embedding"]
    I --> J["Referencia cifrada, comparación o exploración en memoria"]
```

La cascada detecta un rostro sin verificar poses o expresiones. La aplicación conserva el recorte sin alineación por puntos faciales. El participante confirma la instrucción de cada paso.

## Entidad-relación

```mermaid
erDiagram
    PARTICIPANTS ||--o{ CONSENTS : autoriza
    PARTICIPANTS ||--o{ FACE_REFERENCES : contiene
    PARTICIPANTS ||--o{ VERIFICATIONS : verifica
    PARTICIPANTS o|--o{ EVENTS : origina
    PARTICIPANTS {
        int id PK
        text name
        text description
        text consent_at
        text model
        text updated_at
    }
    FACE_REFERENCES {
        int id PK
        int participant_id FK
        int slot
        text pose
        blob embedding
        int dimensions
        text model
        text created_at
    }
    CONSENTS {
        int id PK
        int participant_id FK
        text purpose
        text policy
        text created_at
    }
    VERIFICATIONS {
        int id PK
        int participant_id FK
        real distance
        real threshold
        real margin
        text outcome
        real duration
    }
    EVENTS {
        int id PK
        int participant_id FK
        text kind
        int vectors
        real duration
    }
    SETTINGS {
        text name PK
        text value
        text updated_at
    }
```

## Casos de uso

```mermaid
flowchart LR
    P(["Participante voluntario"])
    T(["Docente u operador local"])
    subgraph F["FaceVector AI"]
        R(["Registrar o actualizar ocho referencias"])
        C(["Verificar un perfil elegido"])
        E(["Explorar y exportar pruebas autorizadas"])
        L(["Comparar vectores sintéticos"])
        D(["Consultar perfiles y retirar datos"])
        H(["Consultar historial y descargar reporte"])
        S(["Configurar umbral y margen"])
    end
    P --- R
    P --- C
    P --- E
    P --- D
    T --- L
    T --- E
    T --- H
    T --- S
```

Los actores describen responsabilidades de la demostración. La aplicación local no implementa roles o cuentas de acceso.

## Secuencia de registro

```mermaid
sequenceDiagram
    actor P as Participante
    participant N as Navegador
    participant A as API Flask
    participant F as FaceNet
    participant D as SQLite
    P->>N: Acepta consentimiento y confirma la pose
    loop Ocho referencias
        N->>A: Envía fotografía del paso confirmado
        A->>A: Valida archivo, rostro y calidad
        alt Captura válida
            A->>F: Ejecuta inferencia TensorFlow
            F-->>A: Devuelve embedding
            A-->>N: Conserva referencia en borrador y confirma el paso
        else Captura inválida
            A-->>N: Indica motivo y permite repetir
        end
    end
    P->>N: Guarda el perfil
    N->>A: Envía alias, consentimiento y clave efímera
    A->>D: Guarda perfil, autorización, ocho referencias cifradas y eventos
    D-->>A: Confirma transacción
    A-->>N: Confirma registro y limpia borrador
```

## Secuencia de verificación

```mermaid
sequenceDiagram
    actor P as Participante
    participant N as Navegador
    participant A as API Flask
    participant F as FaceNet
    participant D as SQLite
    P->>N: Vincula su perfil y autoriza la sesión una vez
    N->>A: Vincula perfil y recibe cookie de sesión
    P->>N: Activa la cámara
    loop Hasta tres encuadres válidos y estables
        N->>A: Solicita calidad de un fotograma reducido
        A-->>N: Devuelve encuadre, iluminación y nitidez
    end
    N->>A: Envía la captura final y el identificador del intento
    A->>D: Lee las referencias del único perfil elegido
    A->>F: Valida la imagen y genera embedding
    F-->>A: Devuelve vector unitario
    A->>A: Calcula la mediana de distancias y aplica umbral y margen
    A->>D: Confirma referencias vigentes y registra la comparación
    A-->>N: Devuelve decisión, distancia, umbral y tiempo
    N->>N: Detiene la cámara y conserva el resultado visible
    N->>A: El Explorador solicita el tensor y vector de ese resultado
```
