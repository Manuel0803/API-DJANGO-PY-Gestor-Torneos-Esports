import hashlib
import uuid

from rest_framework.response import Response

from core.auth import error_json

LIMITE_URL = 2048


def sha256_de_bytes(contenido):
    return hashlib.sha256(contenido).hexdigest()


def sha256_de_texto(texto):
    return sha256_de_bytes(texto.encode('utf-8'))


def parsear_uuid(valor):
    if not isinstance(valor, str):
        return None
    try:
        return uuid.UUID(valor.strip())
    except ValueError:
        return None


def cuerpo_como_dict(request):
    datos = request.data
    if hasattr(datos, 'dict'):
        return datos.dict()
    return datos if isinstance(datos, dict) else None


def solicitud_invalida(detalle):
    return error_json(400, 'Solicitud invalida', detalle)


def no_encontrada(detalle='Evidencia no encontrada.'):
    return error_json(404, 'No encontrado', detalle)


def serializar(evidencia):
    return {
        'id': str(evidencia.id),
        'partidoId': str(evidencia.partido_id),
        'equipoId': str(evidencia.equipo_id),
        'origen': evidencia.origen,
        'url': evidencia.url,
        'sha256': evidencia.sha256,
        'tamanoBytes': evidencia.tamano_bytes,
        'estadoRevision': evidencia.estado_revision,
        'motivoRevision': evidencia.motivo_revision,
        'subidoPor': evidencia.subido_por,
        'revisadoPor': evidencia.revisado_por,
        'creadoEn': evidencia.creado_en.isoformat(),
        'revisadoEn': evidencia.revisado_en.isoformat() if evidencia.revisado_en else None,
    }


def respuesta_evidencia(evidencia, status):
    return Response(serializar(evidencia), status=status)
