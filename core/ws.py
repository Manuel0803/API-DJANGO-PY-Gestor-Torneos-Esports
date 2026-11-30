import json
import logging

from asgiref.sync import async_to_sync
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)

GRUPO_EVENTOS_TORNEOS = 'torneos_eventos'


class EventosTorneoConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        await self.channel_layer.group_add(GRUPO_EVENTOS_TORNEOS, self.channel_name)
        await self.accept()
        await self.send(
            text_data=json.dumps(
                {
                    'evento': 'conexion_establecida',
                    'datos': {'canal': GRUPO_EVENTOS_TORNEOS},
                }
            )
        )

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(GRUPO_EVENTOS_TORNEOS, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        texto = text_data.strip()
        if texto.lower() == 'ping':
            await self.send(text_data=json.dumps({'evento': 'pong', 'datos': {}}))
            return
        try:
            mensaje = json.loads(texto)
        except json.JSONDecodeError:
            return
        if isinstance(mensaje, dict) and mensaje.get('tipo') == 'ping':
            await self.send(text_data=json.dumps({'evento': 'pong', 'datos': {}}))

    async def evento_torneo(self, event):
        await self.send(text_data=json.dumps(event['payload']))


def emitir_evento_ws(evento, datos):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return False
    try:
        async_to_sync(channel_layer.group_send)(
            GRUPO_EVENTOS_TORNEOS,
            {
                'type': 'evento_torneo',
                'payload': {
                    'evento': evento,
                    'datos': datos,
                },
            },
        )
        return True
    except Exception as exc:
        logger.warning('No se pudo emitir evento WebSocket %s: %s', evento, exc)
        return False
