import uuid

from django.db import models


class Evidencia(models.Model):
    class Origen(models.TextChoices):
        EXTERNA = 'EXTERNA', 'Externa'
        CARGA = 'CARGA', 'Carga'

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        APROBADA = 'APROBADA', 'Aprobada'
        RECHAZADA = 'RECHAZADA', 'Rechazada'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    partido_id = models.UUIDField(db_index=True)
    equipo_id = models.UUIDField(db_index=True)
    origen = models.CharField(max_length=10, choices=Origen.choices)
    url = models.CharField(max_length=2048)
    archivo = models.CharField(max_length=100, blank=True, default='')
    sha256 = models.CharField(max_length=64)
    tamano_bytes = models.PositiveIntegerField(default=0)
    estado_revision = models.CharField(
        max_length=10,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        db_index=True,
    )
    motivo_revision = models.TextField(blank=True, default='')
    subido_por = models.CharField(max_length=64, blank=True, default='')
    revisado_por = models.CharField(max_length=64, blank=True, default='')
    creado_en = models.DateTimeField(auto_now_add=True)
    revisado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-creado_en']
        constraints = [
            models.UniqueConstraint(
                fields=['partido_id', 'equipo_id', 'sha256'],
                name='evidencia_unica_por_partido_equipo_hash',
            ),
        ]
