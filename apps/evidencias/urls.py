from django.urls import re_path

from apps.evidencias import vistas_carga, vistas_consulta, vistas_servicio

urlpatterns = [
    re_path(r'^evidencias/?$', vistas_servicio.registrar_evidencia, name='evidencia-registrar'),
    re_path(r'^api/evidencias/upload/?$', vistas_carga.subir_evidencia, name='evidencia-subir'),
    re_path(r'^api/evidencias/?$', vistas_consulta.listar_evidencias, name='evidencia-listar'),
    re_path(
        r'^api/evidencias/(?P<evidencia_id>[0-9a-fA-F-]{36})/?$',
        vistas_consulta.detalle_evidencia,
        name='evidencia-detalle',
    ),
    re_path(
        r'^media/evidencias/(?P<nombre>[^/]+)$',
        vistas_carga.servir_evidencia,
        name='evidencia-archivo',
    ),
]
