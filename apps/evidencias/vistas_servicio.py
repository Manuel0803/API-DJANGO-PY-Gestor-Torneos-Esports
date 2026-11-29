from urllib.parse import urlparse

from django.db import IntegrityError
from rest_framework.decorators import api_view

from apps.evidencias.models import Evidencia
from apps.evidencias.utilidades import (
    LIMITE_URL,
    cuerpo_como_dict,
    parsear_uuid,
    respuesta_evidencia,
    sha256_de_texto,
    solicitud_invalida,
)
from core.auth import requiere_token_servicio

CAMPOS_PERMITIDOS = {'partidoId', 'equipoId', 'evidenciaUrl'}


def _url_http_valida(valor):
    if not isinstance(valor, str):
        return False
    valor = valor.strip()
    if not valor or len(valor) > LIMITE_URL:
        return False
    partes = urlparse(valor)
    return partes.scheme in ('http', 'https') and bool(partes.netloc)


@api_view(['POST'])
@requiere_token_servicio
def registrar_evidencia(request):
    cuerpo = cuerpo_como_dict(request)
    if cuerpo is None:
        return solicitud_invalida('El cuerpo debe ser un objeto JSON.')

    sobrantes = set(cuerpo) - CAMPOS_PERMITIDOS
    if sobrantes:
        return solicitud_invalida(f'Campos no permitidos: {", ".join(sorted(sobrantes))}.')

    partido_id = parsear_uuid(cuerpo.get('partidoId'))
    equipo_id = parsear_uuid(cuerpo.get('equipoId'))
    if partido_id is None or equipo_id is None:
        return solicitud_invalida('partidoId y equipoId deben ser UUID validos.')

    if not _url_http_valida(cuerpo.get('evidenciaUrl')):
        return solicitud_invalida('evidenciaUrl debe ser una URL http o https valida.')

    url = cuerpo['evidenciaUrl'].strip()
    huella = sha256_de_texto(url)

    existente = Evidencia.objects.filter(
        partido_id=partido_id, equipo_id=equipo_id, sha256=huella
    ).first()
    if existente:
        return respuesta_evidencia(existente, 200)

    try:
        evidencia = Evidencia.objects.create(
            partido_id=partido_id,
            equipo_id=equipo_id,
            origen=Evidencia.Origen.EXTERNA,
            url=url,
            sha256=huella,
            tamano_bytes=0,
            subido_por='express',
        )
    except IntegrityError:
        evidencia = Evidencia.objects.get(
            partido_id=partido_id, equipo_id=equipo_id, sha256=huella
        )
        return respuesta_evidencia(evidencia, 200)

    return respuesta_evidencia(evidencia, 201)
