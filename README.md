# Servicio Externo de Identidad, Anticheat y Evidencias — Python / Django

Microservicio satélite desarrollado en **Python 3.12 + Django 5.x + Django REST Framework + Django Channels (ASGI/Daphne)** para el Trabajo Práctico Final Integrador de Programación IV (UTN FRRe).

> **Guía interactiva paso a paso:** Una vez levantado el servidor, abrí **[`GUIA_USO_Y_PRUEBAS.md`](./GUIA_USO_Y_PRUEBAS.md)** para probar todos los endpoints uno por uno (cómo obtener un JWT, registrar jugadores, aplicar sanciones Anticheat, subir imágenes con Pillow, verificar hashes SHA-256, simular fallas *Fail-Closed* y escuchar eventos por WebSocket).

---

## 1. Arquitectura de 2 Servicios (¿Por qué Express + Django?)

El sistema está dividido en dos repositorios independientes que se comunican por HTTP autenticado:

- **API Principal (`API-NODEJS-Gestor-Torneos-Esports` — puerto `3000`):** núcleo transaccional del torneo (usuarios, emisión de JWT `HS256`, torneos, equipos, inscripciones con bloqueo pesimista en PostgreSQL, check-in, llaves con *byes*, doble reporte de resultados y arbitraje).
- **Servicio Externo (este repositorio — puerto `8000`):** actúa como proveedor oficial del servidor del juego (**Identidad y Anticheat**) y almacén forense de capturas (**Pillow + SHA-256**). Separarlo permite demostrar aislamiento de fallas bajo política **Fail-Closed** (`503 ServicioExternoNoDisponibleError` en Express si este servicio cae o supera `3000ms`) y notificaciones en tiempo real por **WebSockets**.

### Responsabilidad de cada módulo

| Carpeta | Responsabilidad |
| :--- | :--- |
| `core/` | Configuración Django/ASGI (`settings.py`, `asgi.py`, `urls.py`), autenticación JWT y de servicio (`auth.py`), cliente HTTP hacia Express (`express_client.py`), simulador de fallas *Fail-Closed* (`simulador.py`) y canal WebSocket (`ws.py`). |
| `apps/identidad/` | Padrón oficial de cuentas de juego (`Jugador`), sanciones Anticheat (`SancionAnticheat`) y verificación en lote para inscripciones desde Express (`POST /identidad/verificar`). |
| `apps/evidencias/` | Almacén forense de capturas (`Evidencia`), validación binaria con `Pillow`, cálculo y auditoría de integridad `SHA-256`, dictámenes arbitrales y estadísticas. |
| `media/evidencias/` | Directorio en disco donde se guardan las capturas subidas por multipart y servidas públicamente. |

---

## 2. Instalación Desde Cero (Sin Nada Configurado)

Este proyecto usa **SQLite** (`db.sqlite3`) y **Channel Layer en memoria**, por lo que **no requiere instalar PostgreSQL ni Redis** para funcionar.

### Requisitos previos
- **Git**
- **Python 3.11 o 3.12+** (recomendado `3.12`)
- *(Opcional)* **Docker Desktop** si preferís levantarlo en contenedor sin instalar Python.

---

### Opción A — Windows (PowerShell)

#### 1. Instalar Git y Python (si todavía no los tenés)
Abrí **PowerShell** y ejecutá:
```powershell
winget install --id Git.Git -e
winget install --id Python.Python.3.12 -e
```
*(Si instalás Python desde [python.org](https://www.python.org/downloads/), marcá obligatoriamente la casilla **"Add python.exe to PATH"** antes de tocar Install. Luego cerrá y volvé a abrir PowerShell).*

Verificá que quedaron bien instalados:
```powershell
git --version
python --version
```

#### 2. Clonar el repositorio y entrar a la carpeta
```powershell
git clone https://github.com/Manuel0803/API-DJANGO-PY-Gestor-Torneos-Esports.git
cd API-DJANGO-PY-Gestor-Torneos-Esports
```

#### 3. Crear y activar el entorno virtual (`.venv`)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
> **Si PowerShell muestra un error de política de ejecución (`UnauthorizedAccess` / `running scripts is disabled`):** ejecutá una sola vez:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```
> y volvé a correr `.\.venv\Scripts\Activate.ps1`. *(Alternativa sin activar: podés prefijar todos los comandos con `.\.venv\Scripts\python.exe` en lugar de `python`).*

#### 4. Instalar dependencias y crear el archivo `.env`
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

#### 5. Aplicar migraciones y levantar el servidor (HTTP + WebSockets)
```powershell
python manage.py migrate
daphne -b 0.0.0.0 -p 8000 core.asgi:application
```
*(También podés usar `python manage.py runserver 8000`, ya que `daphne` está registrado en `INSTALLED_APPS` y habilita WebSockets automáticamente).*

#### 6. Comprobar que está vivo
Abrí en tu navegador `http://localhost:8000/health` o ejecutá en otra terminal PowerShell:
```powershell
Invoke-RestMethod http://localhost:8000/health
```
Deberías ver: `status: ok`, `service: esports-identity-evidence-provider`.

---

### Opción B — macOS y Linux (Terminal `zsh` / `bash`)

#### 1. Instalar Git y Python (si todavía no los tenés)
- **macOS (con Homebrew):**
  ```bash
  brew install git python@3.12
  ```
- **Ubuntu / Debian:**
  ```bash
  sudo apt update && sudo apt install -y git python3 python3-venv python3-pip
  ```

Verificá las versiones:
```bash
git --version
python3 --version
```

#### 2. Clonar el repositorio y entrar a la carpeta
```bash
git clone https://github.com/Manuel0803/API-DJANGO-PY-Gestor-Torneos-Esports.git
cd API-DJANGO-PY-Gestor-Torneos-Esports
```

#### 3. Crear y activar el entorno virtual (`.venv`)
```bash
python3 -m venv .venv
source .venv/bin/activate
```

#### 4. Instalar dependencias y crear el archivo `.env`
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
```

#### 5. Aplicar migraciones y levantar el servidor (HTTP + WebSockets)
```bash
python manage.py migrate
daphne -b 0.0.0.0 -p 8000 core.asgi:application
```

#### 6. Comprobar que está vivo
En otra terminal ejecutá:
```bash
curl http://localhost:8000/health
```
Respuesta esperada:
```json
{"status":"ok","service":"esports-identity-evidence-provider"}
```

---

### Opción C — Con Docker (Windows, macOS y Linux)

Solo necesitás **Docker Desktop** abierto y corriendo:

- **Windows (PowerShell):**
  ```powershell
  Copy-Item .env.example .env
  docker compose up --build -d
  ```
- **macOS / Linux:**
  ```bash
  cp .env.example .env
  docker compose up --build -d
  ```

El `Dockerfile` ejecuta `python manage.py migrate --noinput` automáticamente y levanta `daphne` en `http://localhost:8000`. Para ver logs: `docker compose logs -f`. Para apagarlo: `docker compose down`.

> Si corrés Django dentro de Docker y la API de Express corre directamente en tu máquina (fuera de Docker), configurá `EXPRESS_SERVICE_URL=http://host.docker.internal:3000` en `.env` para que las notificaciones Django → Express lleguen al host.

---

## 3. Variables de Entorno (`.env`) y Secretos Compartidos con Express

El archivo `.env.example` ya trae valores listos para desarrollo local y **100% alineados con el `.env.example` de Express**:

| Variable | Valor por defecto | Para qué sirve |
| :--- | :--- | :--- |
| `PORT` | `8000` | Puerto HTTP/WebSocket del servicio. |
| `DEBUG` | `True` | Modo depuración de Django. |
| `SECRET_KEY` | `insecure-default-key` | Clave interna de Django. |
| `ALLOWED_HOSTS` | `*` | Hosts aceptados por Django. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Orígenes permitidos (Express y Frontend Vite). |
| `INTERNAL_SERVICE_SECRET` | `dev-internal-service-secret` | Secreto compartido **Express ↔ Django** enviado en header `X-Service-Token`. **Debe ser idéntico en ambos `.env`.** |
| `JWT_SECRET` | `super_secret_jwt_key_esports_2026` | Clave compartida para validar firma `HS256` de los JWT emitidos por Express. **Debe ser idéntica en ambos `.env`.** |
| `JWT_ISSUER` | `api-torneos-esports` | Claim `iss` esperada en el JWT de Express. |
| `JWT_AUDIENCE` | `clientes-torneos-esports` | Claim `aud` esperada en el JWT de Express. |
| `EXPRESS_SERVICE_URL` | `http://localhost:3000` | URL base de la API de Express para enviar eventos (`POST /api/integracion/eventos`). |
| `EXPRESS_SYNC_ENABLED` | `True` | Activa o desactiva notificaciones HTTP hacia Express (útil poner `False` en pruebas aisladas). |
| `EXPRESS_TIMEOUT_SECONDS` | `3` | Timeout máximo al notificar a Express. |

### Modelo de Autenticación y Secretos

| Nivel | Header | Qué verifica Django (`core/auth.py`) |
| :--- | :--- | :--- |
| **Servicio a Servicio** | `X-Service-Token: dev-internal-service-secret` | Comparación en tiempo constante (`hmac.compare_digest`) contra `INTERNAL_SERVICE_SECRET`. Sin token válido → `401`. |
| **Usuarios / Roles** | `Authorization: Bearer <accessToken>` | Verifica firma `HS256`, vencimiento (`exp`), `iss`, `aud` y rol (`ORGANIZADOR` / `ARBITRO`) del JWT emitido por Express sin duplicar usuarios ni contraseñas. Sin token → `401`; rol insuficiente → `403`. |

---

## 4. Ejecutar Tests Automatizados (58 Tests)

Con el entorno virtual activado (funciona igual en Windows, macOS y Linux):
```bash
python manage.py test core apps.identidad apps.evidencias -v 2
```
Debe finalizar con `Ran 59 tests ... OK`. No necesita tener Express levantado ni Docker corriendo.

---

## 5. Catálogo Oficial de los 20 Endpoints + WebSockets

### Core e Identidad / Anticheat (Manu — 10 endpoints)

| # | Método | Ruta | Auth | Descripción |
| :-: | :--- | :--- | :--- | :--- |
| **1** | `GET` | `/health` (`/api/health`) | Público | Healthcheck del servicio (`200 OK`). |
| **2** | `GET` | `/api/estado-simulador` | Público | Consulta el estado activo del simulador *Fail-Closed* (`modo`, `latenciaMs`). |
| **3** | `POST` | `/api/estado-simulador` | JWT `ORGANIZADOR` | Configura modo (`normal`, `timeout`, `error_500`) y `latenciaMs`. |
| **4** | `POST` | `/identidad/verificar` | `X-Service-Token` | Verifica lote `{"jugadoresIds": [...]}` para Express y devuelve `{"invalidos": [...]}`. |
| **5** | `POST` | `/api/jugadores` | JWT `ORGANIZADOR`/`ARBITRO` | Registra un jugador en el padrón oficial (`201 Created`). |
| **6** | `GET` | `/api/jugadores` | Público | Lista jugadores con filtros `?juego=&region=&verificado=true\|false`. |
| **7** | `GET` | `/api/jugadores/<id>` | Público | Detalle por UUID o `gamerTag` incluyendo `habilitado` y `sancionesActivas`. |
| **8** | `PATCH` | `/api/jugadores/<id>` | JWT `ORGANIZADOR`/`ARBITRO` | Actualiza `gamerTag`, `juego`, `region`, `rango` o `verificado`. |
| **9** | `POST` | `/api/jugadores/<id>/sanciones` | JWT `ORGANIZADOR`/`ARBITRO` | Aplica sanción Anticheat (`BAJA`/`MEDIA`/`ALTA`/`PERMANENTE`), notifica a Express y emite evento WebSocket. |
| **10** | `DELETE` | `/api/jugadores/<id>/sanciones` | JWT `ORGANIZADOR`/`ARBITRO` | Levanta sanciones activas, restaura habilitación, notifica a Express y emite evento WebSocket. |

### Almacén Forense de Evidencias (Tofa — 10 endpoints)

| # | Método | Ruta | Auth | Descripción |
| :-: | :--- | :--- | :--- | :--- |
| **11** | `POST` | `/evidencias` | `X-Service-Token` | Registra evidencia externa por URL desde Express con huella `SHA-256` (`201` o `200` idempotente). |
| **12** | `POST` | `/api/evidencias/upload` | JWT (cualquier rol) | Subida `multipart/form-data` (`archivo`, `partidoId`, `equipoId`) validada con `Pillow` (`PNG`/`JPEG`/`WEBP` `<= 5 MB`) y `SHA-256`. |
| **13** | `GET` | `/api/evidencias` | JWT (cualquier rol) | Lista paginada (`?equipoId=&estadoRevision=PENDIENTE\|APROBADA\|RECHAZADA&limite=&desplazamiento=`). |
| **14** | `GET` | `/api/evidencias/<id>` | JWT (cualquier rol) | Metadatos completos de una evidencia por UUID. |
| **15** | `GET` | `/api/partidos/<partido_id>/evidencias` | JWT (cualquier rol) | Lista cronológica de todas las evidencias de un partido. |
| **16** | `PATCH` | `/api/evidencias/<id>/revision` | JWT `ORGANIZADOR`/`ARBITRO` | Dictamen arbitral (`estadoRevision`: `APROBADA` o `RECHAZADA`, `motivo`) y notificación a Express (`409` si ya fue revisada). |
| **17** | `DELETE` | `/api/evidencias/<id>` | JWT `ORGANIZADOR`/`ARBITRO` | Elimina una evidencia y su archivo físico (`204 No Content`), bloqueando con `409 Conflict` si está `APROBADA`. |
| **18** | `POST` | `/api/evidencias/verificar-integridad` | JWT `ORGANIZADOR`/`ARBITRO` | Recalcula `SHA-256` en disco/URL para todas o una lista `{"ids": [...]}` devolviendo `esIntegro`, `corruptas` y `faltantes`. |
| **19** | `GET` | `/api/estadisticas/evidencias` | JWT `ORGANIZADOR`/`ARBITRO` | Métricas consolidadas (`total`, `porEstado`, `porOrigen`, `tamanoTotalBytes`, `ultimaEvidenciaEn`). |
| **20** | `GET` | `/media/evidencias/<nombre>` | Público | Sirve el archivo de imagen almacenado en `media/evidencias/`. |

### Canal WebSocket en Tiempo Real
- **URL:** `ws://localhost:8000/ws/torneos/eventos/`
- Al conectarse responde `{"evento": "conexion_establecida", "datos": {"canal": "torneos_eventos"}}`.
- Soporta keepalive enviando `"ping"` o `{"tipo": "ping"}` → responde `{"evento": "pong", "datos": {}}`.
- Emite en vivo `sancion_anticheat_aplicada` y `sancion_anticheat_levantada` a todos los clientes suscriptos.

---

## 6. Solución Rápida de Problemas Comunes

| Problema | Causa probable | Solución |
| :--- | :--- | :--- |
| `python` no se reconoce en macOS/Linux | En Unix el binario es `python3` | Usá `python3` para crear el `.venv`; una vez activado (`source .venv/bin/activate`), `python` ya funciona. |
| Error de `ExecutionPolicy` en Windows PowerShell | Windows bloquea scripts `.ps1` por defecto | Ejecutá `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` o usá `.\.venv\Scripts\python.exe` directo. |
| Todos los endpoints protegidos devuelven `401` | El `JWT_SECRET` de Django no coincide con el de Express, o el token expiró (dura 2h) | Verificá que ambos `.env` tengan exactamente `JWT_SECRET=super_secret_jwt_key_esports_2026` y volvé a hacer login en Express. |
| `POST /identidad/verificar` o `POST /evidencias` devuelven `401` | Falta o no coincide `X-Service-Token` | Verificá que ambos `.env` tengan el mismo `INTERNAL_SERVICE_SECRET=dev-internal-service-secret`. |
| Puerto `8000` ocupado | Otra instancia de Django quedó abierta | Cerrá la terminal anterior o levantá temporalmente en otro puerto: `daphne -b 0.0.0.0 -p 8001 core.asgi:application`. |
| Warning `No se pudo notificar evento ... a Express` | Express no está corriendo en `localhost:3000` | Es normal si estás probando Django solo: la operación en Django igual se guarda correctamente. |
