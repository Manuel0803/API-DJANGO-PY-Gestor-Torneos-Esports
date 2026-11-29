from django.db.models import Count, Max, Sum
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.evidencias.models import Evidencia
from apps.evidencias.utilidades import (
    cuerpo_como_dict,
    parsear_uuid,
    sha256_de_bytes,
    sha256_de_texto,
    solicitud_invalida,
)
from apps.evidencias.vistas_carga import directorio_evidencias
from core.auth import requiere_jwt

ROLES_AUDITORES = ('ORGANIZADOR', 'ARBITRO')
MAXIMO_IDS = 500


def _huella_actual(evidencia):
    if evidencia.origen == Evidencia.Origen.EXTERNA:
        return sha256_de_texto(evidencia.url)
    ruta = directorio_evidencias() / evidencia.archivo
    if not evidencia.archivo or not ruta.is_file():
        return None
    return sha256_de_bytes(ruta.read_bytes())


@api_view(['POST'])
@requiere_jwt(ROLES_AUDITORES)
def verificar_integridad(request):
    cuerpo = cuerpo_como_dict(request)
    if cuerpo is None:
        return solicitud_invalida('El cuerpo debe ser un objeto JSON.')

    sobrantes = set(cuerpo) - {'ids'}
    if sobrantes:
        return solicitud_invalida(f'Campos no permitidos: {", ".join(sorted(sobrantes))}.')

    consulta = Evidencia.objects.all()
    if 'ids' in cuerpo:
        ids = cuerpo['ids']
        if not isinstance(ids, list) or len(ids) > MAXIMO_IDS:
            return solicitud_invalida(f'ids debe ser una lista de hasta {MAXIMO_IDS} UUID.')
        parseados = [parsear_uuid(valor) for valor in ids]
        if any(valor is None for valor in parseados):
            return solicitud_invalida('Todos los ids deben ser UUID validos.')
        consulta = consulta.filter(pk__in=parseados)

    integras = 0
    corruptas = []
    faltantes = []
    total = 0
    for evidencia in consulta.iterator():
        total += 1
        huella = _huella_actual(evidencia)
        if huella is None:
            faltantes.append(str(evidencia.id))
        elif huella == evidencia.sha256:
            integras += 1
        else:
            corruptas.append(str(evidencia.id))

    return Response(
        {
            'total': total,
            'integras': integras,
            'corruptas': corruptas,
            'faltantes': faltantes,
            'esIntegro': not corruptas and not faltantes,
        },
        status=200,
    )


@api_view(['GET'])
@requiere_jwt(ROLES_AUDITORES)
def estadisticas_evidencias(request):
    por_estado = {estado: 0 for estado in Evidencia.Estado.values}
    for fila in Evidencia.objects.values('estado_revision').annotate(cantidad=Count('id')):
        por_estado[fila['estado_revision']] = fila['cantidad']

    por_origen = {origen: 0 for origen in Evidencia.Origen.values}
    for fila in Evidencia.objects.values('origen').annotate(cantidad=Count('id')):
        por_origen[fila['origen']] = fila['cantidad']

    agregados = Evidencia.objects.aggregate(
        total=Count('id'),
        bytes_totales=Sum('tamano_bytes'),
        ultima=Max('creado_en'),
    )
    return Response(
        {
            'total': agregados['total'],
            'porEstado': por_estado,
            'porOrigen': por_origen,
            'tamanoTotalBytes': agregados['bytes_totales'] or 0,
            'ultimaEvidenciaEn': agregados['ultima'].isoformat() if agregados['ultima'] else None,
        },
        status=200,
    )
