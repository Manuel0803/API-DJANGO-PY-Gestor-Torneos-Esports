import uuid

from django.db import IntegrityError
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.identidad.models import Jugador, SancionAnticheat
from core.auth import error_json, requiere_jwt, requiere_token_servicio
from core.express_client import notificar_evento_express
from core.simulador import evaluar_simulacion
from core.ws import emitir_evento_ws

SEVERIDADES_VALIDAS = {'BAJA', 'MEDIA', 'ALTA', 'PERMANENTE'}


def _parsear_uuid(valor):
    try:
        return uuid.UUID(str(valor))
    except (ValueError, TypeError, AttributeError):
        return None


def _buscar_jugador(identificador):
    uuid_valido = _parsear_uuid(identificador)
    if uuid_valido is not None:
        return Jugador.objects.filter(id=uuid_valido).first()
    return Jugador.objects.filter(gamer_tag__iexact=str(identificador).strip()).first()


def serializar_sancion(sancion):
    return {
        'id': str(sancion.id),
        'jugadorId': str(sancion.jugador_id),
        'motivo': sancion.motivo,
        'severidad': sancion.severidad,
        'activa': sancion.activa,
        'creadaEn': sancion.creada_en.isoformat(),
        'levantadaEn': sancion.levantada_en.isoformat() if sancion.levantada_en else None,
    }


def serializar_jugador(jugador):
    sanciones_activas = [
        serializar_sancion(s) for s in jugador.sanciones.filter(activa=True)
    ]
    return {
        'id': str(jugador.id),
        'gamerTag': jugador.gamer_tag,
        'juego': jugador.juego,
        'region': jugador.region,
        'rango': jugador.rango,
        'verificado': jugador.verificado,
        'habilitado': jugador.verificado and len(sanciones_activas) == 0,
        'sancionesActivas': sanciones_activas,
        'creadoEn': jugador.creado_en.isoformat(),
    }


def _jugador_inhabilitado(jugador):
    return (not jugador.verificado) or jugador.sanciones.filter(activa=True).exists()


@api_view(['POST'])
@requiere_token_servicio
def verificar_identidad(request):
    respuesta_simulada = evaluar_simulacion(request)
    if respuesta_simulada is not None:
        return respuesta_simulada

    payload = request.data if isinstance(request.data, dict) else {}
    jugadores_ids = payload.get('jugadoresIds')

    if not isinstance(jugadores_ids, list):
        return error_json(
            400,
            'Solicitud invalida',
            'El campo jugadoresIds debe ser una lista.',
        )

    invalidos = []
    for item in jugadores_ids:
        if not isinstance(item, str) or not item.strip():
            invalidos.append(item)
            continue

        valor = item.strip()
        uuid_valido = _parsear_uuid(valor)
        if uuid_valido is not None:
            jugador = Jugador.objects.filter(id=uuid_valido).first()
            if jugador is not None and _jugador_inhabilitado(jugador):
                invalidos.append(valor)
        else:
            jugador = Jugador.objects.filter(gamer_tag__iexact=valor).first()
            if jugador is None or _jugador_inhabilitado(jugador):
                invalidos.append(valor)

    return Response({'invalidos': invalidos}, status=200)


def _listar_jugadores(request):
    queryset = Jugador.objects.prefetch_related('sanciones').all()

    juego = request.query_params.get('juego', '').strip()
    if juego:
        queryset = queryset.filter(juego__iexact=juego)

    region = request.query_params.get('region', '').strip()
    if region:
        queryset = queryset.filter(region__iexact=region)

    verificado_param = request.query_params.get('verificado', '').strip().lower()
    if verificado_param:
        if verificado_param in ('true', '1'):
            queryset = queryset.filter(verificado=True)
        elif verificado_param in ('false', '0'):
            queryset = queryset.filter(verificado=False)
        else:
            return error_json(
                400,
                'Solicitud invalida',
                'El filtro verificado debe ser true o false.',
            )

    jugadores = [serializar_jugador(j) for j in queryset]
    return Response({'jugadores': jugadores, 'total': len(jugadores)}, status=200)


@requiere_jwt(roles_permitidos=('ORGANIZADOR', 'ARBITRO'))
def _crear_jugador(request):
    payload = request.data if isinstance(request.data, dict) else {}

    gamer_tag = payload.get('gamerTag')
    juego = payload.get('juego')
    region = payload.get('region', 'LAS')
    rango = payload.get('rango', 'Sin rango')
    verificado = payload.get('verificado', True)
    id_opcional = payload.get('id')

    if not isinstance(gamer_tag, str) or not gamer_tag.strip() or len(gamer_tag.strip()) > 64:
        return error_json(400, 'Solicitud invalida', 'El campo gamerTag es obligatorio (maximo 64 caracteres).')

    if not isinstance(juego, str) or not juego.strip() or len(juego.strip()) > 64:
        return error_json(400, 'Solicitud invalida', 'El campo juego es obligatorio (maximo 64 caracteres).')

    if not isinstance(region, str) or not region.strip() or len(region.strip()) > 32:
        return error_json(400, 'Solicitud invalida', 'El campo region debe ser texto (maximo 32 caracteres).')

    if not isinstance(rango, str) or not rango.strip() or len(rango.strip()) > 64:
        return error_json(400, 'Solicitud invalida', 'El campo rango debe ser texto (maximo 64 caracteres).')

    if not isinstance(verificado, bool):
        return error_json(400, 'Solicitud invalida', 'El campo verificado debe ser booleano.')

    uuid_jugador = uuid.uuid4()
    if id_opcional is not None:
        uuid_jugador = _parsear_uuid(id_opcional)
        if uuid_jugador is None:
            return error_json(400, 'Solicitud invalida', 'El campo id debe ser un UUID valido.')
        if Jugador.objects.filter(id=uuid_jugador).exists():
            return error_json(409, 'Conflicto', 'Ya existe un jugador registrado con ese id.')

    gamer_tag_limpio = gamer_tag.strip()
    if Jugador.objects.filter(gamer_tag__iexact=gamer_tag_limpio).exists():
        return error_json(409, 'Conflicto', 'Ya existe un jugador registrado con ese gamerTag.')

    try:
        jugador = Jugador.objects.create(
            id=uuid_jugador,
            gamer_tag=gamer_tag_limpio,
            juego=juego.strip(),
            region=region.strip(),
            rango=rango.strip(),
            verificado=verificado,
        )
    except IntegrityError:
        return error_json(409, 'Conflicto', 'No se pudo registrar el jugador por datos duplicados.')

    return Response(serializar_jugador(jugador), status=201)


@api_view(['GET', 'POST'])
def coleccion_jugadores(request):
    if request.method == 'GET':
        return _listar_jugadores(request)
    return _crear_jugador(request)


@requiere_jwt(roles_permitidos=('ORGANIZADOR', 'ARBITRO'))
def _actualizar_jugador(request, identificador):
    jugador = _buscar_jugador(identificador)
    if jugador is None:
        return error_json(404, 'No encontrado', 'Jugador no encontrado.')

    payload = request.data if isinstance(request.data, dict) else {}
    campos_actualizados = []

    if 'gamerTag' in payload:
        nuevo_tag = payload['gamerTag']
        if not isinstance(nuevo_tag, str) or not nuevo_tag.strip() or len(nuevo_tag.strip()) > 64:
            return error_json(400, 'Solicitud invalida', 'El campo gamerTag debe ser texto no vacio (maximo 64 caracteres).')
        nuevo_tag_limpio = nuevo_tag.strip()
        if Jugador.objects.filter(gamer_tag__iexact=nuevo_tag_limpio).exclude(id=jugador.id).exists():
            return error_json(409, 'Conflicto', 'Ya existe otro jugador con ese gamerTag.')
        jugador.gamer_tag = nuevo_tag_limpio
        campos_actualizados.append('gamer_tag')

    if 'juego' in payload:
        nuevo_juego = payload['juego']
        if not isinstance(nuevo_juego, str) or not nuevo_juego.strip() or len(nuevo_juego.strip()) > 64:
            return error_json(400, 'Solicitud invalida', 'El campo juego debe ser texto no vacio (maximo 64 caracteres).')
        jugador.juego = nuevo_juego.strip()
        campos_actualizados.append('juego')

    if 'region' in payload:
        nueva_region = payload['region']
        if not isinstance(nueva_region, str) or not nueva_region.strip() or len(nueva_region.strip()) > 32:
            return error_json(400, 'Solicitud invalida', 'El campo region debe ser texto no vacio (maximo 32 caracteres).')
        jugador.region = nueva_region.strip()
        campos_actualizados.append('region')

    if 'rango' in payload:
        nuevo_rango = payload['rango']
        if not isinstance(nuevo_rango, str) or not nuevo_rango.strip() or len(nuevo_rango.strip()) > 64:
            return error_json(400, 'Solicitud invalida', 'El campo rango debe ser texto no vacio (maximo 64 caracteres).')
        jugador.rango = nuevo_rango.strip()
        campos_actualizados.append('rango')

    if 'verificado' in payload:
        nuevo_verificado = payload['verificado']
        if not isinstance(nuevo_verificado, bool):
            return error_json(400, 'Solicitud invalida', 'El campo verificado debe ser booleano.')
        jugador.verificado = nuevo_verificado
        campos_actualizados.append('verificado')

    if not campos_actualizados:
        return error_json(400, 'Solicitud invalida', 'Debe enviar al menos un campo para actualizar.')

    jugador.save(update_fields=campos_actualizados)
    return Response(serializar_jugador(jugador), status=200)


@api_view(['GET', 'PATCH'])
def detalle_jugador(request, identificador):
    if request.method == 'GET':
        jugador = _buscar_jugador(identificador)
        if jugador is None:
            return error_json(404, 'No encontrado', 'Jugador no encontrado.')
        return Response(serializar_jugador(jugador), status=200)
    return _actualizar_jugador(request, identificador)


@requiere_jwt(roles_permitidos=('ORGANIZADOR', 'ARBITRO'))
def _aplicar_sancion(request, identificador):
    jugador = _buscar_jugador(identificador)
    if jugador is None:
        return error_json(404, 'No encontrado', 'Jugador no encontrado.')

    payload = request.data if isinstance(request.data, dict) else {}
    motivo = payload.get('motivo')
    severidad = payload.get('severidad', 'ALTA')

    if not isinstance(motivo, str) or not motivo.strip() or len(motivo.strip()) > 255:
        return error_json(400, 'Solicitud invalida', 'El campo motivo es obligatorio (maximo 255 caracteres).')

    if not isinstance(severidad, str) or severidad.strip().upper() not in SEVERIDADES_VALIDAS:
        return error_json(
            400,
            'Solicitud invalida',
            'La severidad debe ser BAJA, MEDIA, ALTA o PERMANENTE.',
        )

    sancion = SancionAnticheat.objects.create(
        jugador=jugador,
        motivo=motivo.strip(),
        severidad=severidad.strip().upper(),
        activa=True,
    )

    datos_evento = {
        'accion': 'APLICADA',
        'jugadorId': str(jugador.id),
        'gamerTag': jugador.gamer_tag,
        'sancionId': str(sancion.id),
        'motivo': sancion.motivo,
        'severidad': sancion.severidad,
    }
    notificacion = notificar_evento_express('SANCION_ANTICHEAT', datos_evento)
    emitir_evento_ws('sancion_anticheat_aplicada', datos_evento)

    respuesta = serializar_sancion(sancion)
    respuesta['notificacionExpress'] = notificacion
    return Response(respuesta, status=201)


@requiere_jwt(roles_permitidos=('ORGANIZADOR', 'ARBITRO'))
def _levantar_sanciones(request, identificador):
    jugador = _buscar_jugador(identificador)
    if jugador is None:
        return error_json(404, 'No encontrado', 'Jugador no encontrado.')

    ahora = timezone.now()
    cantidad = jugador.sanciones.filter(activa=True).update(
        activa=False,
        levantada_en=ahora,
    )

    datos_evento = {
        'accion': 'LEVANTADA',
        'jugadorId': str(jugador.id),
        'gamerTag': jugador.gamer_tag,
        'sancionesLevantadas': cantidad,
    }
    notificacion = notificar_evento_express('SANCION_ANTICHEAT', datos_evento)
    emitir_evento_ws('sancion_anticheat_levantada', datos_evento)

    return Response(
        {
            'jugadorId': str(jugador.id),
            'sancionesLevantadas': cantidad,
            'habilitado': jugador.verificado,
            'notificacionExpress': notificacion,
        },
        status=200,
    )


@api_view(['POST', 'DELETE'])
def sanciones_jugador(request, identificador):
    if request.method == 'POST':
        return _aplicar_sancion(request, identificador)
    return _levantar_sanciones(request, identificador)
