# Guía Práctica Paso a Paso y Ejercicios — Servicio Externo Django (`:8000`)

Esta guía explica **exactamente qué comando ejecutar, qué token pegar y qué respuesta esperar** para probar los **20 endpoints + WebSockets** de este servicio.

Todos los ejemplos tienen versión para **macOS / Linux (`curl`)** y para **Windows (PowerShell)**, y pueden replicarse en **Postman / Insomnia / Bruno** copiando el método, la URL, los headers y el JSON.

> **Requisito:** Tener el servidor de Django levantado en `http://localhost:8000` (ver [`README.md`](./README.md)).

---

## Paso 0 — Obtener tus Tokens JWT (Necesarios para las rutas protegidas)

Django **no emite tokens**: valida los JWT firmados por Express (`HS256`, `iss: api-torneos-esports`, `aud: clientes-torneos-esports`). Tenés **2 formas** de obtener los tokens:

### Opción A (Recomendada): Logueándote contra la API de Express (`:3000`)
Con Express corriendo (`npm run dev`) y los usuarios semilla cargados (`npm run setup`, contraseña por defecto `pinocchio`):

- **macOS / Linux (`bash`/`zsh`):**
  ```bash
  TOKEN_ORG=$(curl -s -X POST http://localhost:3000/auth/login \
    -H "Content-Type: application/json" \
    -d '{"email":"organizador@torneos.test","password":"pinocchio"}' \
    | python3 -c "import sys,json; print(json.load(sys.stdin)['accessToken'])")

  TOKEN_ARB=$(curl -s -X POST http://localhost:3000/auth/login \
    -H "Content-Type: application/json" \
    -d '{"email":"arbitro@torneos.test","password":"pinocchio"}' \
    | python3 -c "import sys,json; print(json.load(sys.stdin)['accessToken'])")

  TOKEN_CAP=$(curl -s -X POST http://localhost:3000/auth/login \
    -H "Content-Type: application/json" \
    -d '{"email":"capitan@torneos.test","password":"pinocchio"}' \
    | python3 -c "import sys,json; print(json.load(sys.stdin)['accessToken'])")

  SERVICE_TOKEN="dev-internal-service-secret"
  ```

- **Windows (PowerShell):**
  ```powershell
  $TOKEN_ORG = (Invoke-RestMethod -Method Post -Uri http://localhost:3000/auth/login -ContentType "application/json" -Body '{"email":"organizador@torneos.test","password":"pinocchio"}').accessToken
  $TOKEN_ARB = (Invoke-RestMethod -Method Post -Uri http://localhost:3000/auth/login -ContentType "application/json" -Body '{"email":"arbitro@torneos.test","password":"pinocchio"}').accessToken
  $TOKEN_CAP = (Invoke-RestMethod -Method Post -Uri http://localhost:3000/auth/login -ContentType "application/json" -Body '{"email":"capitan@torneos.test","password":"pinocchio"}').accessToken
  $SERVICE_TOKEN = "dev-internal-service-secret"
  ```

### Opción B (Sin levantar Express): Generar tokens válidos localmente con Python
Si querés probar Django completamente aislado sin prender Express ni PostgreSQL, ejecutá esto con tu `.venv` activado:

- **macOS / Linux:**
  ```bash
  TOKEN_ORG=$(python -c "import jwt,datetime; print(jwt.encode({'sub':'org-1','rol':'ORGANIZADOR','iss':'api-torneos-esports','aud':'clientes-torneos-esports','exp':datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=2)},'super_secret_jwt_key_esports_2026',algorithm='HS256'))")
  TOKEN_ARB=$(python -c "import jwt,datetime; print(jwt.encode({'sub':'arb-1','rol':'ARBITRO','iss':'api-torneos-esports','aud':'clientes-torneos-esports','exp':datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=2)},'super_secret_jwt_key_esports_2026',algorithm='HS256'))")
  TOKEN_CAP=$(python -c "import jwt,datetime; print(jwt.encode({'sub':'cap-1','rol':'CAPITAN','iss':'api-torneos-esports','aud':'clientes-torneos-esports','exp':datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=2)},'super_secret_jwt_key_esports_2026',algorithm='HS256'))")
  SERVICE_TOKEN="dev-internal-service-secret"
  ```

- **Windows (PowerShell):**
  ```powershell
  $TOKEN_ORG = .\.venv\Scripts\python.exe -c "import jwt,datetime; print(jwt.encode({'sub':'org-1','rol':'ORGANIZADOR','iss':'api-torneos-esports','aud':'clientes-torneos-esports','exp':datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=2)},'super_secret_jwt_key_esports_2026',algorithm='HS256'))"
  $TOKEN_ARB = .\.venv\Scripts\python.exe -c "import jwt,datetime; print(jwt.encode({'sub':'arb-1','rol':'ARBITRO','iss':'api-torneos-esports','aud':'clientes-torneos-esports','exp':datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=2)},'super_secret_jwt_key_esports_2026',algorithm='HS256'))"
  $TOKEN_CAP = .\.venv\Scripts\python.exe -c "import jwt,datetime; print(jwt.encode({'sub':'cap-1','rol':'CAPITAN','iss':'api-torneos-esports','aud':'clientes-torneos-esports','exp':datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=2)},'super_secret_jwt_key_esports_2026',algorithm='HS256'))"
  $SERVICE_TOKEN = "dev-internal-service-secret"
  ```

> **En Postman / Insomnia:** creá una variable de entorno `TOKEN_ORG` con el valor del `accessToken` y usá el header `Authorization: Bearer {{TOKEN_ORG}}`.

---

## Ejercicio 1 — Healthcheck (`GET /health`) [Endpoint #1]

Verifica que el microservicio está levantado. Es público (no lleva token).

- **macOS / Linux:**
  ```bash
  curl http://localhost:8000/health
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod http://localhost:8000/health
  ```
- **Resultado esperado (`200 OK`):**
  ```json
  { "status": "ok", "service": "esports-identity-evidence-provider" }
  ```

---

## Ejercicio 2 — Padrón de Jugadores y Control de Roles [Endpoints #5, #6, #7 y #8]

### 2.1 Comprobar que la seguridad bloquea accesos indebidos (`401` y `403`)
Intentá crear un jugador **sin token** (debe dar `401`) y luego con token de **`CAPITAN`** (debe dar `403`):

- **macOS / Linux:**
  ```bash
  curl -i -X POST http://localhost:8000/api/jugadores \
    -H "Content-Type: application/json" \
    -d '{"gamerTag":"Intruso#LAS","juego":"Valorant"}'

  curl -i -X POST http://localhost:8000/api/jugadores \
    -H "Authorization: Bearer $TOKEN_CAP" \
    -H "Content-Type: application/json" \
    -d '{"gamerTag":"Intruso#LAS","juego":"Valorant"}'
  ```
- **Windows (PowerShell):**
  ```powershell
  try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/jugadores -ContentType "application/json" -Body '{"gamerTag":"Intruso#LAS","juego":"Valorant"}' } catch { $_.Exception.Response.StatusCode }
  try { Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/jugadores -Headers @{Authorization="Bearer $TOKEN_CAP"} -ContentType "application/json" -Body '{"gamerTag":"Intruso#LAS","juego":"Valorant"}' } catch { $_.Exception.Response.StatusCode }
  ```

### 2.2 Registrar un jugador válido (`POST /api/jugadores`) [Endpoint #5]
Usando el token de `ORGANIZADOR` (o `ARBITRO`). Guardamos el `id` para los ejercicios siguientes:

- **macOS / Linux:**
  ```bash
  JUGADOR_JSON=$(curl -s -X POST http://localhost:8000/api/jugadores \
    -H "Authorization: Bearer $TOKEN_ORG" \
    -H "Content-Type: application/json" \
    -d '{"gamerTag":"FakerLAS#01","juego":"Valorant","region":"LAS","rango":"Radiante","verificado":true}')
  echo "$JUGADOR_JSON"
  JUGADOR_ID=$(echo "$JUGADOR_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
  ```
- **Windows (PowerShell):**
  ```powershell
  $jugador = Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/jugadores `
    -Headers @{ Authorization = "Bearer $TOKEN_ORG" } `
    -ContentType "application/json" `
    -Body '{"gamerTag":"FakerLAS#01","juego":"Valorant","region":"LAS","rango":"Radiante","verificado":true}'
  $jugador
  $JUGADOR_ID = $jugador.id
  ```
- **Resultado esperado (`201 Created`):** objeto con `id`, `gamerTag`, `juego`, `region`, `rango`, `verificado: true`, `habilitado: true`, `sancionesActivas: []`. *(Si repetís el mismo `gamerTag`, devuelve `409 Conflict`).*

### 2.3 Listar con filtros y ver detalle (`GET /api/jugadores` y `GET /api/jugadores/<id>`) [Endpoints #6 y #7]
- **macOS / Linux:**
  ```bash
  curl "http://localhost:8000/api/jugadores?juego=Valorant&region=LAS&verificado=true"
  curl "http://localhost:8000/api/jugadores/$JUGADOR_ID"
  curl "http://localhost:8000/api/jugadores/FakerLAS%2301"
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod "http://localhost:8000/api/jugadores?juego=Valorant&region=LAS&verificado=true"
  Invoke-RestMethod "http://localhost:8000/api/jugadores/$JUGADOR_ID"
  Invoke-RestMethod "http://localhost:8000/api/jugadores/FakerLAS%2301"
  ```

### 2.4 Actualizar rango del jugador (`PATCH /api/jugadores/<id>`) [Endpoint #8]
- **macOS / Linux:**
  ```bash
  curl -X PATCH "http://localhost:8000/api/jugadores/$JUGADOR_ID" \
    -H "Authorization: Bearer $TOKEN_ARB" \
    -H "Content-Type: application/json" \
    -d '{"rango":"Inmortal 3"}'
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Method Patch -Uri "http://localhost:8000/api/jugadores/$JUGADOR_ID" `
    -Headers @{ Authorization = "Bearer $TOKEN_ARB" } `
    -ContentType "application/json" `
    -Body '{"rango":"Inmortal 3"}'
  ```

---

## Ejercicio 3 — Verificación de Identidad desde Express + Sanciones Anticheat [Endpoints #4, #9 y #10]

Este ejercicio reproduce exactamente el flujo **Express ↔ Django**:

### 3.1 Verificar jugador habilitado (`POST /identidad/verificar`) [Endpoint #4]
Requiere el secreto servicio-a-servicio `X-Service-Token`:

- **macOS / Linux:**
  ```bash
  curl -X POST http://localhost:8000/identidad/verificar \
    -H "X-Service-Token: $SERVICE_TOKEN" \
    -H "Content-Type: application/json" \
    -d "{\"jugadoresIds\":[\"$JUGADOR_ID\"]}"
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Method Post -Uri http://localhost:8000/identidad/verificar `
    -Headers @{ "X-Service-Token" = $SERVICE_TOKEN } `
    -ContentType "application/json" `
    -Body "{`"jugadoresIds`":[`"$JUGADOR_ID`"]}"
  ```
- **Resultado esperado (`200 OK`):** `{"invalidos": []}` (el jugador puede inscribirse en Express).

### 3.2 Aplicar sanción Anticheat (`POST /api/jugadores/<id>/sanciones`) [Endpoint #9]
Al aplicar la sanción con JWT `ARBITRO`, Django: (1) guarda la sanción, (2) notifica a Express en `POST /api/integracion/eventos` y (3) emite `sancion_anticheat_aplicada` por WebSocket.

- **macOS / Linux:**
  ```bash
  curl -X POST "http://localhost:8000/api/jugadores/$JUGADOR_ID/sanciones" \
    -H "Authorization: Bearer $TOKEN_ARB" \
    -H "Content-Type: application/json" \
    -d '{"motivo":"Deteccion de software no autorizado","severidad":"PERMANENTE"}'
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/jugadores/$JUGADOR_ID/sanciones" `
    -Headers @{ Authorization = "Bearer $TOKEN_ARB" } `
    -ContentType "application/json" `
    -Body '{"motivo":"Deteccion de software no autorizado","severidad":"PERMANENTE"}'
  ```

### 3.3 Volver a verificar identidad → Ahora aparece bloqueado
Repetí el comando del paso **3.1**. Ahora devuelve:
```json
{ "invalidos": ["<JUGADOR_ID>"] }
```
Si en Express intentás inscribir un equipo con este jugador (en modo `EXTERNAL_ADAPTER_MODE=http`), Express rechaza la inscripción automáticamente (`422`).

### 3.4 Levantar la sanción (`DELETE /api/jugadores/<id>/sanciones`) [Endpoint #10]
- **macOS / Linux:**
  ```bash
  curl -X DELETE "http://localhost:8000/api/jugadores/$JUGADOR_ID/sanciones" \
    -H "Authorization: Bearer $TOKEN_ORG"
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Method Delete -Uri "http://localhost:8000/api/jugadores/$JUGADOR_ID/sanciones" `
    -Headers @{ Authorization = "Bearer $TOKEN_ORG" }
  ```
Volvé a ejecutar el paso **3.1**: vuelve a devolver `{"invalidos": []}`.

---

## Ejercicio 4 — Almacén Forense de Evidencias, Pillow y SHA-256 [Endpoints #11 al #20]

Generemos dos UUIDs estándar (o usá los `PARTIDO_ID` y `EQUIPO_ID` reales que te devolvió Express):
- **macOS / Linux:**
  ```bash
  PARTIDO_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
  EQUIPO_ID=$(python3 -c "import uuid; print(uuid.uuid4())")
  ```
- **Windows (PowerShell):**
  ```powershell
  $PARTIDO_ID = [guid]::NewGuid().ToString()
  $EQUIPO_ID  = [guid]::NewGuid().ToString()
  ```

### 4.1 Registrar evidencia por URL desde Express (`POST /evidencias`) [Endpoint #11]
Protegido con `X-Service-Token`:

- **macOS / Linux:**
  ```bash
  curl -X POST http://localhost:8000/evidencias \
    -H "X-Service-Token: $SERVICE_TOKEN" \
    -H "Content-Type: application/json" \
    -d "{\"partidoId\":\"$PARTIDO_ID\",\"equipoId\":\"$EQUIPO_ID\",\"evidenciaUrl\":\"https://capturas.test/partida-final.png\"}"
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Method Post -Uri http://localhost:8000/evidencias `
    -Headers @{ "X-Service-Token" = $SERVICE_TOKEN } `
    -ContentType "application/json" `
    -Body "{`"partidoId`":`"$PARTIDO_ID`",`"equipoId`":`"$EQUIPO_ID`",`"evidenciaUrl`":`"https://capturas.test/partida-final.png`"}"
  ```
- **Resultado esperado (`201 Created`):** registra con `origen: "EXTERNA"` y su huella `sha256`. Si lo repetís idéntico, devuelve `200 OK` (idempotente).

### 4.2 Subir una captura real PNG validada con Pillow (`POST /api/evidencias/upload`) [Endpoints #12 y #20]
Primero creamos una imagen PNG de prueba de 1 línea con Python (o usá cualquier `.png`/`.jpg`/`.webp` menor a 5 MB que tengas):

- **macOS / Linux:**
  ```bash
  python -c "from PIL import Image; Image.new('RGB',(100,100),(30,180,120)).save('captura_demo.png')"

  EVIDENCIA_JSON=$(curl -s -X POST http://localhost:8000/api/evidencias/upload \
    -H "Authorization: Bearer $TOKEN_CAP" \
    -F "partidoId=$PARTIDO_ID" \
    -F "equipoId=$EQUIPO_ID" \
    -F "archivo=@captura_demo.png")
  echo "$EVIDENCIA_JSON"
  EVIDENCIA_ID=$(echo "$EVIDENCIA_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
  EVIDENCIA_URL=$(echo "$EVIDENCIA_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin)['url'])")
  ```
- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\python.exe -c "from PIL import Image; Image.new('RGB',(100,100),(30,180,120)).save('captura_demo.png')"

  $EVIDENCIA_JSON = curl.exe -s -X POST http://localhost:8000/api/evidencias/upload `
    -H "Authorization: Bearer $TOKEN_CAP" `
    -F "partidoId=$PARTIDO_ID" `
    -F "equipoId=$EQUIPO_ID" `
    -F "archivo=@captura_demo.png"
  $ev = $EVIDENCIA_JSON | ConvertFrom-Json
  $ev
  $EVIDENCIA_ID  = $ev.id
  $EVIDENCIA_URL = $ev.url
  ```
- **Ver la imagen servida [Endpoint #20]:** abrí `http://localhost:8000<EVIDENCIA_URL>` en tu navegador (por ejemplo `http://localhost:8000/media/evidencias/<hash>.png`). *(Si intentás subir un `.txt` renombrado a `.png`, Pillow lo detecta y devuelve `415 Formato no soportado`).*

### 4.3 Listar evidencias, ver detalle y consultar por partido [Endpoints #13, #14 y #15]
- **macOS / Linux:**
  ```bash
  curl -H "Authorization: Bearer $TOKEN_ARB" "http://localhost:8000/api/evidencias?estadoRevision=PENDIENTE"
  curl -H "Authorization: Bearer $TOKEN_ARB" "http://localhost:8000/api/evidencias/$EVIDENCIA_ID"
  curl -H "Authorization: Bearer $TOKEN_ARB" "http://localhost:8000/api/partidos/$PARTIDO_ID/evidencias"
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Headers @{ Authorization = "Bearer $TOKEN_ARB" } "http://localhost:8000/api/evidencias?estadoRevision=PENDIENTE"
  Invoke-RestMethod -Headers @{ Authorization = "Bearer $TOKEN_ARB" } "http://localhost:8000/api/evidencias/$EVIDENCIA_ID"
  Invoke-RestMethod -Headers @{ Authorization = "Bearer $TOKEN_ARB" } "http://localhost:8000/api/partidos/$PARTIDO_ID/evidencias"
  ```

### 4.4 Revisión arbitral (`PATCH /api/evidencias/<id>/revision`) y bloqueo de borrado (`DELETE`) [Endpoints #16 y #17]
Aprobamos la evidencia como `ARBITRO` (envía evento `EVIDENCIA_REVISADA` a Express) y comprobamos que luego **no se puede eliminar** (`409 Conflict`):

- **macOS / Linux:**
  ```bash
  curl -X PATCH "http://localhost:8000/api/evidencias/$EVIDENCIA_ID/revision" \
    -H "Authorization: Bearer $TOKEN_ARB" \
    -H "Content-Type: application/json" \
    -d '{"estadoRevision":"APROBADA","motivo":"Captura nitida y marcador verificado"}'

  curl -i -X DELETE "http://localhost:8000/api/evidencias/$EVIDENCIA_ID" \
    -H "Authorization: Bearer $TOKEN_ARB"
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Method Patch -Uri "http://localhost:8000/api/evidencias/$EVIDENCIA_ID/revision" `
    -Headers @{ Authorization = "Bearer $TOKEN_ARB" } `
    -ContentType "application/json" `
    -Body '{"estadoRevision":"APROBADA","motivo":"Captura nitida y marcador verificado"}'

  try {
    Invoke-RestMethod -Method Delete -Uri "http://localhost:8000/api/evidencias/$EVIDENCIA_ID" -Headers @{ Authorization = "Bearer $TOKEN_ARB" }
  } catch { $_.Exception.Response.StatusCode }
  ```
*(Para probar un borrado exitoso `204 No Content`, subí otra evidencia en estado `PENDIENTE` o rechazada con `"estadoRevision": "RECHAZADA"` y borrala con `DELETE`).*

### 4.5 Auditoría criptográfica SHA-256 y Estadísticas [Endpoints #18 y #19]
- **macOS / Linux:**
  ```bash
  curl -X POST http://localhost:8000/api/evidencias/verificar-integridad \
    -H "Authorization: Bearer $TOKEN_ARB" \
    -H "Content-Type: application/json" \
    -d '{}'

  curl -H "Authorization: Bearer $TOKEN_ARB" http://localhost:8000/api/estadisticas/evidencias
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/evidencias/verificar-integridad `
    -Headers @{ Authorization = "Bearer $TOKEN_ARB" } `
    -ContentType "application/json" `
    -Body '{}'

  Invoke-RestMethod -Headers @{ Authorization = "Bearer $TOKEN_ARB" } http://localhost:8000/api/estadisticas/evidencias
  ```
- **Resultado esperado:** `esIntegro: true`, `corruptas: []`, `faltantes: []` y el desglose `porEstado` / `porOrigen` / `tamanoTotalBytes`.

---

## Ejercicio 5 — Simulador de Fallas *Fail-Closed* [Endpoints #2 y #3]

Sirve para demostrar cómo Express aborta seguro (`503 ServicioExternoNoDisponibleError`) cuando Django falla o tarda más de `3000ms`.

### 5.1 Consultar estado actual (`GET /api/estado-simulador`)
```bash
curl http://localhost:8000/api/estado-simulador
```

### 5.2 Activar modo `error_500` o `timeout` (`POST /api/estado-simulador`, solo `ORGANIZADOR`)
- **macOS / Linux:**
  ```bash
  curl -X POST http://localhost:8000/api/estado-simulador \
    -H "Authorization: Bearer $TOKEN_ORG" \
    -H "Content-Type: application/json" \
    -d '{"modo":"error_500"}'

  # Probar /identidad/verificar -> devuelve 500 Falla simulada
  curl -i -X POST http://localhost:8000/identidad/verificar \
    -H "X-Service-Token: $SERVICE_TOKEN" \
    -H "Content-Type: application/json" \
    -d '{"jugadoresIds":["11111111-1111-4111-8111-111111111111"]}'

  # Volver a modo normal
  curl -X POST http://localhost:8000/api/estado-simulador \
    -H "Authorization: Bearer $TOKEN_ORG" \
    -H "Content-Type: application/json" \
    -d '{"modo":"normal"}'
  ```
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/estado-simulador `
    -Headers @{ Authorization = "Bearer $TOKEN_ORG" } `
    -ContentType "application/json" `
    -Body '{"modo":"error_500"}'

  # Para probar modo timeout (> 3000ms de Express):
  # -Body '{"modo":"timeout","latenciaMs":4000}'

  # Volver a modo normal:
  Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/estado-simulador `
    -Headers @{ Authorization = "Bearer $TOKEN_ORG" } `
    -ContentType "application/json" `
    -Body '{"modo":"normal"}'
  ```
*(También podés simular una falla en una sola petición mandando los headers `X-Simulate-Error: 503` o `X-Simulate-Timeout: true` sin cambiar el estado global).*

---

## Ejercicio 6 — Probar WebSockets en Tiempo Real (`ws://localhost:8000/ws/torneos/eventos/`)

### Opción rápida desde el navegador (Chrome / Edge / Firefox — F12 → Consola)
1. Abrí cualquier pestaña, presioná `F12` → pestaña **Console** y pegá:
   ```js
   const ws = new WebSocket('ws://localhost:8000/ws/torneos/eventos/');
   ws.onmessage = (e) => console.log('Evento en vivo:', JSON.parse(e.data));
   ws.onopen = () => ws.send('ping');
   ```
2. Al instante vas a ver:
   - `{"evento": "conexion_establecida", "datos": {"canal": "torneos_eventos"}}`
   - `{"evento": "pong", "datos": {}}`
3. Sin cerrar esa pestaña, ejecutá en tu terminal el **Ejercicio 3.2** (aplicar sanción Anticheat) o **3.4** (levantar sanción): vas a ver aparecer automáticamente en la consola el evento `sancion_anticheat_aplicada` / `sancion_anticheat_levantada` en tiempo real.

*(También funciona conectando una pestaña WebSocket de **Postman** o **Hoppscotch** a `ws://localhost:8000/ws/torneos/eventos/`).*
