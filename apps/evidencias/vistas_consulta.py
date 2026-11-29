from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.evidencias.models import Evidencia
from apps.evidencias.utilidades import (
    no_encontrada,
    parsear_uuid,
    serializar,
    solicitud_invalida,
)
from core.auth import requiere_jwt

LIMITE_POR_DEFECTO = 100
LIMITE_MAXIMO = 500


def _entero_no_negativo(valor, por_defecto):
    if valor is None or valor == '':
        return por_defecto
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return None
    return numero if numero >= 0 else None


@api_view(['GET'])
@requiere_jwt()
def listar_evidencias(request):
    consulta = Evidencia.objects.all()

    equipo_param = request.query_params.get('equipoId')
    if equipo_param is not None:
        equipo_id = parsear_uuid(equipo_param)
        if equipo_id is None:
            return solicitud_invalida('equipoId debe ser un UUID valido.')
        consulta = consulta.filter(equipo_id=equipo_id)

    estado_param = request.query_params.get('estadoRevision')
    if estado_param is not None:
        estado = estado_param.strip().upper()
        if estado not in Evidencia.Estado.values:
            return solicitud_invalida(
                f'estadoRevision debe ser uno de: {", ".join(Evidencia.Estado.values)}.'
            )
        consulta = consulta.filter(estado_revision=estado)

    limite = _entero_no_negativo(request.query_params.get('limite'), LIMITE_POR_DEFECTO)
    desplazamiento = _entero_no_negativo(request.query_params.get('desplazamiento'), 0)
    if limite is None or desplazamiento is None or limite == 0 or limite > LIMITE_MAXIMO:
        return solicitud_invalida(
            f'limite debe estar entre 1 y {LIMITE_MAXIMO} y desplazamiento no puede ser negativo.'
        )

    total = consulta.count()
    pagina = consulta[desplazamiento:desplazamiento + limite]
    return Response(
        {
            'total': total,
            'limite': limite,
            'desplazamiento': desplazamiento,
            'resultados': [serializar(evidencia) for evidencia in pagina],
        },
        status=200,
    )


@requiere_jwt()
def obtener_evidencia(request, evidencia_id):
    identificador = parsear_uuid(evidencia_id)
    if identificador is None:
        return solicitud_invalida('El identificador debe ser un UUID valido.')

    evidencia = Evidencia.objects.filter(pk=identificador).first()
    if evidencia is None:
        return no_encontrada()
    return Response(serializar(evidencia), status=200)


@api_view(['GET'])
def detalle_evidencia(request, evidencia_id):
    return obtener_evidencia(request, evidencia_id)
