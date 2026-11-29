from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.evidencias.models import Evidencia
from apps.evidencias.utilidades import (
    cuerpo_como_dict,
    no_encontrada,
    parsear_uuid,
    serializar,
    solicitud_invalida,
)
from apps.evidencias.vistas_carga import directorio_evidencias
from apps.evidencias.vistas_consulta import obtener_evidencia
from core.auth import error_json, requiere_jwt
from core.express_client import notificar_evento_express

ROLES_REVISORES = ('ORGANIZADOR', 'ARBITRO')
TIPO_EVENTO_REVISION = 'EVIDENCIA_REVISADA'
DECISIONES = (Evidencia.Estado.APROBADA, Evidencia.Estado.RECHAZADA)


@api_view(['GET'])
@requiere_jwt()
def listar_evidencias_de_partido(request, partido_id):
    identificador = parsear_uuid(partido_id)
    if identificador is None:
        return solicitud_invalida('partidoId debe ser un UUID valido.')

    evidencias = Evidencia.objects.filter(partido_id=identificador).order_by('creado_en')
    return Response(
        {
            'partidoId': str(identificador),
            'total': evidencias.count(),
            'resultados': [serializar(evidencia) for evidencia in evidencias],
        },
        status=200,
    )


@api_view(['PATCH'])
@requiere_jwt(ROLES_REVISORES)
def revisar_evidencia(request, evidencia_id):
    identificador = parsear_uuid(evidencia_id)
    if identificador is None:
        return solicitud_invalida('El identificador debe ser un UUID valido.')

    cuerpo = cuerpo_como_dict(request)
    if cuerpo is None:
        return solicitud_invalida('El cuerpo debe ser un objeto JSON.')

    sobrantes = set(cuerpo) - {'estadoRevision', 'motivo'}
    if sobrantes:
        return solicitud_invalida(f'Campos no permitidos: {", ".join(sorted(sobrantes))}.')

    estado = str(cuerpo.get('estadoRevision', '')).strip().upper()
    if estado not in DECISIONES:
        return solicitud_invalida('estadoRevision debe ser APROBADA o RECHAZADA.')

    motivo = cuerpo.get('motivo', '')
    if not isinstance(motivo, str) or len(motivo) > 500:
        return solicitud_invalida('motivo debe ser texto de hasta 500 caracteres.')
    motivo = motivo.strip()
    if estado == Evidencia.Estado.RECHAZADA and len(motivo) < 3:
        return solicitud_invalida('Rechazar una evidencia exige un motivo de al menos 3 caracteres.')

    actualizadas = Evidencia.objects.filter(
        pk=identificador, estado_revision=Evidencia.Estado.PENDIENTE
    ).update(
        estado_revision=estado,
        motivo_revision=motivo,
        revisado_por=str(request.jwt_payload.get('sub', '')),
        revisado_en=timezone.now(),
    )

    if actualizadas == 0:
        if not Evidencia.objects.filter(pk=identificador).exists():
            return no_encontrada()
        return error_json(409, 'Conflicto', 'La evidencia ya fue revisada.')

    evidencia = Evidencia.objects.get(pk=identificador)
    notificacion = notificar_evento_express(
        TIPO_EVENTO_REVISION,
        {
            'evidenciaId': str(evidencia.id),
            'partidoId': str(evidencia.partido_id),
            'equipoId': str(evidencia.equipo_id),
            'estadoRevision': evidencia.estado_revision,
            'motivo': evidencia.motivo_revision,
            'revisadoPor': evidencia.revisado_por,
        },
    )
    respuesta = serializar(evidencia)
    respuesta['notificacionExpress'] = notificacion
    return Response(respuesta, status=200)


@requiere_jwt(ROLES_REVISORES)
def _eliminar_evidencia(request, evidencia_id):
    identificador = parsear_uuid(evidencia_id)
    if identificador is None:
        return solicitud_invalida('El identificador debe ser un UUID valido.')

    evidencia = Evidencia.objects.filter(pk=identificador).first()
    if evidencia is None:
        return no_encontrada()

    if evidencia.estado_revision == Evidencia.Estado.APROBADA:
        return error_json(409, 'Conflicto', 'No se puede eliminar una evidencia aprobada.')

    eliminadas, _ = Evidencia.objects.filter(pk=identificador).exclude(
        estado_revision=Evidencia.Estado.APROBADA
    ).delete()
    if eliminadas == 0:
        return error_json(409, 'Conflicto', 'No se puede eliminar una evidencia aprobada.')

    if evidencia.archivo:
        (directorio_evidencias() / evidencia.archivo).unlink(missing_ok=True)

    return Response(status=204)


@api_view(['GET', 'DELETE'])
def detalle_evidencia(request, evidencia_id):
    if request.method == 'GET':
        return obtener_evidencia(request, evidencia_id)
    return _eliminar_evidencia(request, evidencia_id)
