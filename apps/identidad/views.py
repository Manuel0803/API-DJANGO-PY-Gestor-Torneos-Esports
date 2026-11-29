import time
import uuid

from django.db import IntegrityError
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.identidad.models import Jugador
from core.auth import error_json, requiere_jwt, requiere_token_servicio
from core.simulador import LATENCIA_TIMEOUT_POR_DEFECTO_MS, evaluar_simulacion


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


def serializar_jugador(jugador):
    return {
        'id': str(jugador.id),
        'gamerTag': jugador.gamer_tag,
        'juego': jugador.juego,
        'region': jugador.region,
        'rango': jugador.rango,
        'verificado': jugador.verificado,
        'creadoEn': jugador.creado_en.isoformat(),
    }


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
        if valor.upper() == 'TIMEOUT':
            time.sleep(LATENCIA_TIMEOUT_POR_DEFECTO_MS / 1000.0)
            continue

        uuid_valido = _parsear_uuid(valor)
        if uuid_valido is not None:
            jugador = Jugador.objects.filter(id=uuid_valido).first()
            if jugador is not None and not jugador.verificado:
                invalidos.append(valor)
        else:
            jugador = Jugador.objects.filter(gamer_tag__iexact=valor).first()
            if jugador is None or not jugador.verificado:
                invalidos.append(valor)

    return Response({'invalidos': invalidos}, status=200)


def _listar_jugadores(request):
    queryset = Jugador.objects.all()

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

    if not isinstance(gamer_tag, str) or not gamer_tag.strip():
        return error_json(400, 'Solicitud invalida', 'El campo gamerTag es obligatorio.')

    if not isinstance(juego, str) or not juego.strip():
        return error_json(400, 'Solicitud invalida', 'El campo juego es obligatorio.')

    if not isinstance(region, str) or not region.strip():
        return error_json(400, 'Solicitud invalida', 'El campo region debe ser texto.')

    if not isinstance(rango, str) or not rango.strip():
        return error_json(400, 'Solicitud invalida', 'El campo rango debe ser texto.')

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
        if not isinstance(nuevo_tag, str) or not nuevo_tag.strip():
            return error_json(400, 'Solicitud invalida', 'El campo gamerTag debe ser texto no vacio.')
        nuevo_tag_limpio = nuevo_tag.strip()
        if Jugador.objects.filter(gamer_tag__iexact=nuevo_tag_limpio).exclude(id=jugador.id).exists():
            return error_json(409, 'Conflicto', 'Ya existe otro jugador con ese gamerTag.')
        jugador.gamer_tag = nuevo_tag_limpio
        campos_actualizados.append('gamer_tag')

    if 'juego' in payload:
        nuevo_juego = payload['juego']
        if not isinstance(nuevo_juego, str) or not nuevo_juego.strip():
            return error_json(400, 'Solicitud invalida', 'El campo juego debe ser texto no vacio.')
        jugador.juego = nuevo_juego.strip()
        campos_actualizados.append('juego')

    if 'region' in payload:
        nueva_region = payload['region']
        if not isinstance(nueva_region, str) or not nueva_region.strip():
            return error_json(400, 'Solicitud invalida', 'El campo region debe ser texto no vacio.')
        jugador.region = nueva_region.strip()
        campos_actualizados.append('region')

    if 'rango' in payload:
        nuevo_rango = payload['rango']
        if not isinstance(nuevo_rango, str) or not nuevo_rango.strip():
            return error_json(400, 'Solicitud invalida', 'El campo rango debe ser texto no vacio.')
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
