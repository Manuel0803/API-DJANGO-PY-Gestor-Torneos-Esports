from django.urls import re_path

from apps.evidencias import vistas_servicio

urlpatterns = [
    re_path(r'^evidencias/?$', vistas_servicio.registrar_evidencia, name='evidencia-registrar'),
]
