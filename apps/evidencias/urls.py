from django.urls import re_path

from apps.evidencias import (
    vistas_carga,
    vistas_consulta,
    vistas_integridad,
    vistas_revision,
    vistas_servicio,
)

urlpatterns = [
    re_path(r'^evidencias/?$', vistas_servicio.registrar_evidencia, name='evidencia-registrar'),
    re_path(r'^api/evidencias/upload/?$', vistas_carga.subir_evidencia, name='evidencia-subir'),
    re_path(
        r'^api/evidencias/verificar-integridad/?$',
        vistas_integridad.verificar_integridad,
        name='evidencia-verificar-integridad',
    ),
    re_path(
        r'^api/estadisticas/evidencias/?$',
        vistas_integridad.estadisticas_evidencias,
        name='evidencia-estadisticas',
    ),
    re_path(r'^api/evidencias/?$', vistas_consulta.listar_evidencias, name='evidencia-listar'),
    re_path(
        r'^api/evidencias/(?P<evidencia_id>[0-9a-fA-F-]{36})/?$',
        vistas_revision.detalle_evidencia,
        name='evidencia-detalle',
    ),
    re_path(
        r'^api/evidencias/(?P<evidencia_id>[0-9a-fA-F-]{36})/revision/?$',
        vistas_revision.revisar_evidencia,
        name='evidencia-revision',
    ),
    re_path(
        r'^api/partidos/(?P<partido_id>[^/]+)/evidencias/?$',
        vistas_revision.listar_evidencias_de_partido,
        name='evidencia-por-partido',
    ),
    re_path(
        r'^media/evidencias/(?P<nombre>[^/]+)$',
        vistas_carga.servir_evidencia,
        name='evidencia-archivo',
    ),
]
