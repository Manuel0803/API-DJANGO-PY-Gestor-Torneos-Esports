# Servicio Externo de Identidad, Anticheat y Evidencias — Python/Django

Microservicio satélite desarrollado en **Python 3.12 + Django 5.x + Django REST Framework + Django Channels** para el Trabajo Práctico Final Integrador de Programación IV (UTN FRRe).

---

## 1. Arquitectura de 2 Servicios (¿Por qué Express + Django?)

- **API Principal (Node.js / Express — puerto `3000`):** núcleo transaccional del torneo (usuarios, emisión de JWT, torneos, equipos, inscripciones con bloqueo pesimista, check-in, llaves con *byes*, doble reporte de resultados y arbitraje).
- **Servicio Externo (Python / Django — puerto `8000`):** actúa como proveedor oficial externo del servidor del juego (**Identidad y Anticheat**) y almacén forense de capturas (**Pillow + SHA-256**), permitiendo demostrar aislamiento de fallas bajo política **Fail-Closed** (`503 ServicioExternoNoDisponibleError` en Express ante caída o timeout `> 3000ms`) y eventos en tiempo real por **WebSockets**.

### Responsabilidad de cada módulo

- **`core/` (Manu):** configuración Django/ASGI (`settings.py`, `asgi.py`, `urls.py`), autenticación y secretos (`auth.py`), cliente bidireccional hacia Express (`express_client.py`), simulador de fallas Fail-Closed (`simulador.py`) y canal WebSocket (`ws.py`).
- **`apps/identidad/` (Manu):** padrón oficial de cuentas de juego (`Jugador`), sanciones Anticheat (`SancionAnticheat`) y verificación en lote para inscripciones desde Express.
- **`apps/evidencias/` (Tofa):** almacenamiento forense de capturas (`Evidencia`), validación binaria con `Pillow`, verificación criptográfica `SHA-256`, dictámenes arbitrales y estadísticas.
- **`media/evidencias/`:** almacenamiento en disco de las capturas servidas por HTTP.

---

## 2. Secretos, Autenticación Bidireccional y Tiempo Real

| Nivel | Variable `.env` | Transporte | Quién valida |
| :--- | :--- | :--- | :--- |
| **Express ↔ Django** | `INTERNAL_SERVICE_SECRET` | Header `X-Service-Token` | Django en `POST /identidad/verificar` y `POST /evidencias`; Express en `POST /api/integracion/eventos`. |
| **Usuarios / Roles en Python** | `JWT_SECRET` (`iss`: `api-torneos-esports`, `aud`: `clientes-torneos-esports`) | Header `Authorization: Bearer <jwt>` | Django (`core/auth.py`) verifica firma HS256, expiración y rol (`ORGANIZADOR` / `ARBITRO`) sin duplicar usuarios (`401` / `403`). |

### Canal WebSocket en Tiempo Real
- **URL:** `ws://localhost:8000/ws/torneos/eventos/` (servido con `daphne` + `channels` usando `InMemoryChannelLayer`, sin requerir Redis externo).
- **Eventos emitidos:**
  - `sancion_anticheat_aplicada` / `sancion_anticheat_levantada`
  - `evidencia_registrada` / `evidencia_revisada`

---

## 3. Arranque Rápido

### Con entorno virtual (`venv`)

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
python manage.py migrate
daphne -b 0.0.0.0 -p 8000 core.asgi:application
```

*(También puede iniciarse con `python manage.py runserver 8000`, ya que `daphne` está integrado en `INSTALLED_APPS`.)*

### Con Docker

```bash
cp .env.example .env
docker compose up --build -d
```

### Tests Automatizados

```bash
python manage.py test core apps.identidad apps.evidencias -v 2
```

---

## 4. Catálogo Oficial de los 20 Endpoints (50/50)

### Core e Identidad / Anticheat (Manu — 10 endpoints)

| # | Método | Ruta | Auth | Descripción |
| :-: | :--- | :--- | :--- | :--- |
| **1** | `GET` | `/health` (`/api/health`) | Público | Healthcheck del servicio. |
| **2** | `GET` | `/api/estado-simulador` | Público | Consulta el estado activo del simulador Fail-Closed. |
| **3** | `POST` | `/api/estado-simulador` | JWT `ORGANIZADOR` | Configura modo (`normal`, `timeout`, `error_500`) y `latenciaMs`. |
| **4** | `POST` | `/identidad/verificar` | `X-Service-Token` | Verifica lote `{"jugadoresIds": [...]}` para Express (`{"invalidos": [...]}`). |
| **5** | `POST` | `/api/jugadores` | JWT `ORGANIZADOR`/`ARBITRO` | Registra un jugador en el padrón oficial (`201`). |
| **6** | `GET` | `/api/jugadores` | Público | Lista jugadores con filtros `?juego=&region=&verificado=`. |
| **7** | `GET` | `/api/jugadores/<id>` | Público | Detalle por UUID o `gamerTag` con sanciones activas. |
| **8** | `PATCH` | `/api/jugadores/<id>` | JWT `ORGANIZADOR`/`ARBITRO` | Actualiza datos o verificación del jugador. |
| **9** | `POST` | `/api/jugadores/<id>/sanciones` | JWT `ORGANIZADOR`/`ARBITRO` | Aplica sanción Anticheat, notifica a Express y emite evento WS. |
| **10** | `DELETE` | `/api/jugadores/<id>/sanciones` | JWT `ORGANIZADOR`/`ARBITRO` | Levanta sanciones activas, notifica a Express y emite evento WS. |

### Almacén Forense de Evidencias (Tofa — 10 endpoints)

| # | Método | Ruta | Auth | Descripción |
| :-: | :--- | :--- | :--- | :--- |
| **11** | `POST` | `/evidencias` | `X-Service-Token` | Registra evidencia desde Express con huella SHA-256 (`201`). |
| **12** | `POST` | `/api/evidencias/upload` | JWT | Subida multipart validada con `Pillow` (`PNG`/`JPEG`/`WEBP` `<= 5 MB`). |
| **13** | `GET` | `/api/evidencias` | Público | Lista evidencias con filtros `?equipoId=&estadoRevision=`. |
| **14** | `GET` | `/api/evidencias/<id>` | Público | Metadatos completos de una evidencia. |
| **15** | `GET` | `/api/partidos/<partido_id>/evidencias` | Público | Evidencias cronológicas de un partido. |
| **16** | `PATCH` | `/api/evidencias/<id>/revision` | JWT `ORGANIZADOR`/`ARBITRO` | Dictamen arbitral (`APROBADA` / `RECHAZADA_ALTERADA`) y notificación a Express. |
| **17** | `DELETE` | `/api/evidencias/<id>` | JWT `ORGANIZADOR`/`ARBITRO` | Elimina evidencia no aprobada (`200` o `409`). |
| **18** | `POST` | `/api/evidencias/verificar-integridad` | Público | Verifica criptográficamente el hash SHA-256. |
| **19** | `GET` | `/api/estadisticas/evidencias` | Público | Métricas consolidadas del almacén. |
| **20** | `GET` | `/media/evidencias/<nombre>` | Público | Sirve el archivo de imagen almacenado. |
