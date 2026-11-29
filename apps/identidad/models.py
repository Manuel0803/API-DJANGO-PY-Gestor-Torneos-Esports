import uuid

from django.db import models


class Jugador(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    gamer_tag = models.CharField(max_length=64, unique=True)
    juego = models.CharField(max_length=64)
    region = models.CharField(max_length=32, default='LAS')
    rango = models.CharField(max_length=64, default='Sin rango')
    verificado = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'identidad_jugadores'
        ordering = ['-creado_en']

    def __str__(self):
        return f'{self.gamer_tag} ({self.juego})'
