from django.urls import re_path

from apps.identidad import views

urlpatterns = [
    re_path(
        r'^identidad/verificar/?$',
        views.verificar_identidad,
        name='identidad-verificar',
    ),
    re_path(
        r'^api/jugadores/?$',
        views.coleccion_jugadores,
        name='jugadores-coleccion',
    ),
    re_path(
        r'^api/jugadores/(?P<identificador>[^/]+)/sanciones/?$',
        views.sanciones_jugador,
        name='jugadores-sanciones',
    ),
    re_path(
        r'^api/jugadores/(?P<identificador>[^/]+)/?$',
        views.detalle_jugador,
        name='jugadores-detalle',
    ),
]
