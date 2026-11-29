import io
import mimetypes
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError
from django.http import FileResponse
from django.views.decorators.http import require_GET
from PIL import Image, UnidentifiedImageError
from rest_framework.decorators import api_view

from apps.evidencias.models import Evidencia
from apps.evidencias.utilidades import (
    cuerpo_como_dict,
    no_encontrada,
    parsear_uuid,
    respuesta_evidencia,
    sha256_de_bytes,
    solicitud_invalida,
)
from core.auth import error_json, requiere_jwt

TAMANO_MAXIMO_BYTES = 5 * 1024 * 1024
EXTENSIONES_POR_FORMATO = {'PNG': 'png', 'JPEG': 'jpg', 'WEBP': 'webp'}
PATRON_NOMBRE = re.compile(r'^[0-9a-f]{32}\.(png|jpg|webp)$')
PREFIJO_URL = '/media/evidencias/'


def directorio_evidencias():
    directorio = Path(settings.MEDIA_ROOT) / 'evidencias'
    directorio.mkdir(parents=True, exist_ok=True)
    return directorio


def _detectar_formato(contenido):
    try:
        with Image.open(io.BytesIO(contenido)) as imagen:
            formato = imagen.format
            imagen.verify()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
        return None
    return formato


@api_view(['POST'])
@requiere_jwt()
def subir_evidencia(request):
    cuerpo = cuerpo_como_dict(request) or {}

    partido_id = parsear_uuid(cuerpo.get('partidoId'))
    equipo_id = parsear_uuid(cuerpo.get('equipoId'))
    if partido_id is None or equipo_id is None:
        return solicitud_invalida('partidoId y equipoId deben ser UUID validos.')

    archivo = request.FILES.get('archivo')
    if archivo is None:
        return solicitud_invalida('El campo archivo es obligatorio.')

    if archivo.size > TAMANO_MAXIMO_BYTES:
        return error_json(413, 'Archivo demasiado grande', 'El tamano maximo permitido es 5 MB.')

    contenido = archivo.read()
    formato = _detectar_formato(contenido)
    if formato not in EXTENSIONES_POR_FORMATO:
        return error_json(
            415,
            'Formato no soportado',
            'El archivo debe ser una imagen PNG, JPEG o WEBP valida.',
        )

    huella = sha256_de_bytes(contenido)
    existente = Evidencia.objects.filter(
        partido_id=partido_id, equipo_id=equipo_id, sha256=huella
    ).first()
    if existente:
        return respuesta_evidencia(existente, 200)

    nombre = f'{uuid.uuid4().hex}.{EXTENSIONES_POR_FORMATO[formato]}'
    ruta = directorio_evidencias() / nombre
    ruta.write_bytes(contenido)

    try:
        evidencia = Evidencia.objects.create(
            partido_id=partido_id,
            equipo_id=equipo_id,
            origen=Evidencia.Origen.CARGA,
            url=f'{PREFIJO_URL}{nombre}',
            archivo=nombre,
            sha256=huella,
            tamano_bytes=len(contenido),
            subido_por=str(request.jwt_payload.get('sub', '')),
        )
    except IntegrityError:
        ruta.unlink(missing_ok=True)
        evidencia = Evidencia.objects.get(
            partido_id=partido_id, equipo_id=equipo_id, sha256=huella
        )
        return respuesta_evidencia(evidencia, 200)

    return respuesta_evidencia(evidencia, 201)


@require_GET
def servir_evidencia(request, nombre):
    if not PATRON_NOMBRE.match(nombre):
        return no_encontrada('Archivo no encontrado.')

    ruta = directorio_evidencias() / nombre
    if not ruta.is_file():
        return no_encontrada('Archivo no encontrado.')

    tipo, _ = mimetypes.guess_type(nombre)
    return FileResponse(open(ruta, 'rb'), content_type=tipo or 'application/octet-stream')
