
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import uuid

from django.conf import settings
from django.test import TestCase
import jwt

from apps.identidad.models import Jugador, SancionAnticheat
from core.simulador import configurar_estado, reiniciar_estado


def generar_jwt(rol='ORGANIZADOR'):
    payload = {
        'sub': 'usuario-identidad-test',
        'rol': rol,
        'iss': settings.JWT_ISSUER,
        'aud': settings.JWT_AUDIENCE,
        'exp': datetime.now(timezone.utc) + timedelta(minutes=30),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


class IdentidadBloque2Test(TestCase):
    def setUp(self):
        reiniciar_estado()
        self.token_organizador = generar_jwt('ORGANIZADOR')
        self.token_arbitro = generar_jwt('ARBITRO')
        self.token_capitan = generar_jwt('CAPITAN')
        self.service_headers = {'HTTP_X_SERVICE_TOKEN': settings.INTERNAL_SERVICE_SECRET}

    def tearDown(self):
        reiniciar_estado()

    def test_verificar_identidad_requiere_token_servicio(self):
        respuesta = self.client.post(
            '/identidad/verificar',
            data={'jugadoresIds': [str(uuid.uuid4())]},
            content_type='application/json',
        )
        self.assertEqual(respuesta.status_code, 401)

    def test_verificar_identidad_acepta_uuids_validos_y_rechaza_no_verificados(self):
        id_libre = str(uuid.uuid4())
        verificado = Jugador.objects.create(
            gamer_tag='ProPlayer#LAS',
            juego='Valorant',
            verificado=True,
        )
        no_verificado = Jugador.objects.create(
            gamer_tag='Smurf#LAS',
            juego='Valorant',
            verificado=False,
        )

        respuesta = self.client.post(
            '/identidad/verificar',
            data={
                'jugadoresIds': [
                    id_libre,
                    str(verificado.id),
                    str(no_verificado.id),
                    'no-es-uuid-ni-tag',
                ]
            },
            content_type='application/json',
            **self.service_headers,
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.json(),
            {'invalidos': [str(no_verificado.id), 'no-es-uuid-ni-tag']},
        )

    def test_verificar_identidad_respeta_simulador_error_500_y_header(self):
        configurar_estado('error_500')
        resp_global = self.client.post(
            '/identidad/verificar',
            data={'jugadoresIds': [str(uuid.uuid4())]},
            content_type='application/json',
            **self.service_headers,
        )
        self.assertEqual(resp_global.status_code, 500)

        reiniciar_estado()
        resp_header = self.client.post(
            '/identidad/verificar',
            data={'jugadoresIds': [str(uuid.uuid4())]},
            content_type='application/json',
            HTTP_X_SERVICE_TOKEN=settings.INTERNAL_SERVICE_SECRET,
            HTTP_X_SIMULATE_ERROR='503',
        )
        self.assertEqual(resp_header.status_code, 503)

    def test_verificar_identidad_valida_payload(self):
        respuesta = self.client.post(
            '/identidad/verificar',
            data={'jugadoresIds': 'no-es-lista'},
            content_type='application/json',
            **self.service_headers,
        )
        self.assertEqual(respuesta.status_code, 400)

    def test_crear_jugador_requiere_jwt_organizador_o_arbitro(self):
        resp_sin_token = self.client.post(
            '/api/jugadores',
            data={'gamerTag': 'Neo#LAS', 'juego': 'Valorant'},
            content_type='application/json',
        )
        self.assertEqual(resp_sin_token.status_code, 401)

        resp_capitan = self.client.post(
            '/api/jugadores',
            data={'gamerTag': 'Neo#LAS', 'juego': 'Valorant'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_capitan}',
        )
        self.assertEqual(resp_capitan.status_code, 403)

    def test_crear_jugador_y_rechazar_duplicado(self):
        id_personalizado = str(uuid.uuid4())
        respuesta = self.client.post(
            '/api/jugadores',
            data={
                'id': id_personalizado,
                'gamerTag': 'FakerLAS#01',
                'juego': 'League of Legends',
                'region': 'LAS',
                'rango': 'Challenger',
                'verificado': True,
            },
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_organizador}',
        )
        self.assertEqual(respuesta.status_code, 201)
        datos = respuesta.json()
        self.assertEqual(datos['id'], id_personalizado)
        self.assertEqual(datos['gamerTag'], 'FakerLAS#01')
        self.assertEqual(datos['rango'], 'Challenger')

        duplicado = self.client.post(
            '/api/jugadores',
            data={'gamerTag': 'fakerlas#01', 'juego': 'League of Legends'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_arbitro}',
        )
        self.assertEqual(duplicado.status_code, 409)

    def test_listar_jugadores_con_filtros(self):
        Jugador.objects.create(
            gamer_tag='Valo1#LAS',
            juego='Valorant',
            region='LAS',
            verificado=True,
        )
        Jugador.objects.create(
            gamer_tag='Valo2#NA',
            juego='Valorant',
            region='NA',
            verificado=False,
        )
        Jugador.objects.create(
            gamer_tag='CS1#LAS',
            juego='CS2',
            region='LAS',
            verificado=True,
        )

        respuesta = self.client.get('/api/jugadores?juego=Valorant&region=LAS&verificado=true')
        self.assertEqual(respuesta.status_code, 200)
        cuerpo = respuesta.json()
        self.assertEqual(cuerpo['total'], 1)
        self.assertEqual(cuerpo['jugadores'][0]['gamerTag'], 'Valo1#LAS')

    def test_detalle_jugador_por_id_y_por_gamer_tag(self):
        jugador = Jugador.objects.create(
            gamer_tag='Kaze#BR',
            juego='Valorant',
            region='BR',
            rango='Inmortal',
        )

        por_id = self.client.get(f'/api/jugadores/{jugador.id}')
        self.assertEqual(por_id.status_code, 200)
        self.assertEqual(por_id.json()['gamerTag'], 'Kaze#BR')

        por_tag = self.client.get('/api/jugadores/kaze%23br')
        self.assertEqual(por_tag.status_code, 200)
        self.assertEqual(por_tag.json()['id'], str(jugador.id))

        inexistente = self.client.get(f'/api/jugadores/{uuid.uuid4()}')
        self.assertEqual(inexistente.status_code, 404)

    def test_actualizar_jugador_con_patch(self):
        jugador = Jugador.objects.create(
            gamer_tag='OldTag#LAS',
            juego='Valorant',
            region='LAS',
            rango='Oro',
            verificado=True,
        )

        sin_permiso = self.client.patch(
            f'/api/jugadores/{jugador.id}',
            data={'rango': 'Diamante'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_capitan}',
        )
        self.assertEqual(sin_permiso.status_code, 403)

        actualizado = self.client.patch(
            f'/api/jugadores/{jugador.id}',
            data={'gamerTag': 'NewTag#LAS', 'rango': 'Diamante', 'verificado': False},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_arbitro}',
        )
        self.assertEqual(actualizado.status_code, 200)
        datos = actualizado.json()
        self.assertEqual(datos['gamerTag'], 'NewTag#LAS')
        self.assertEqual(datos['rango'], 'Diamante')
        self.assertFalse(datos['verificado'])


class SancionesAnticheatBloque3Test(TestCase):
    def setUp(self):
        reiniciar_estado()
        self.token_organizador = generar_jwt('ORGANIZADOR')
        self.token_arbitro = generar_jwt('ARBITRO')
        self.token_capitan = generar_jwt('CAPITAN')
        self.service_headers = {'HTTP_X_SERVICE_TOKEN': settings.INTERNAL_SERVICE_SECRET}
        self.jugador = Jugador.objects.create(
            gamer_tag='CheaterTest#LAS',
            juego='Valorant',
            region='LAS',
            rango='Radiante',
            verificado=True,
        )

    def tearDown(self):
        reiniciar_estado()

    def test_sanciones_requieren_jwt_organizador_o_arbitro(self):
        sin_token = self.client.post(
            f'/api/jugadores/{self.jugador.id}/sanciones',
            data={'motivo': 'Aimbot', 'severidad': 'ALTA'},
            content_type='application/json',
        )
        self.assertEqual(sin_token.status_code, 401)

        capitan_post = self.client.post(
            f'/api/jugadores/{self.jugador.id}/sanciones',
            data={'motivo': 'Aimbot', 'severidad': 'ALTA'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_capitan}',
        )
        self.assertEqual(capitan_post.status_code, 403)

        capitan_delete = self.client.delete(
            f'/api/jugadores/{self.jugador.id}/sanciones',
            HTTP_AUTHORIZATION=f'Bearer {self.token_capitan}',
        )
        self.assertEqual(capitan_delete.status_code, 403)

    @patch('apps.identidad.views.notificar_evento_express')
    def test_aplicar_y_levantar_sancion_bloquea_y_restaura_en_verificar(self, mock_notificar):
        mock_notificar.return_value = {'enviado': True, 'status': 202}

        creada = self.client.post(
            f'/api/jugadores/{self.jugador.id}/sanciones',
            data={'motivo': 'Uso de software no autorizado', 'severidad': 'PERMANENTE'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_arbitro}',
        )
        self.assertEqual(creada.status_code, 201)
        datos_sancion = creada.json()
        self.assertEqual(datos_sancion['severidad'], 'PERMANENTE')
        self.assertTrue(datos_sancion['activa'])
        self.assertEqual(datos_sancion['notificacionExpress'], {'enviado': True, 'status': 202})

        mock_notificar.assert_called_once()
        tipo_enviado, payload_enviado = mock_notificar.call_args[0]
        self.assertEqual(tipo_enviado, 'SANCION_ANTICHEAT')
        self.assertEqual(payload_enviado['accion'], 'APLICADA')
        self.assertEqual(payload_enviado['jugadorId'], str(self.jugador.id))

        verificar_bloqueado = self.client.post(
            '/identidad/verificar',
            data={'jugadoresIds': [str(self.jugador.id)]},
            content_type='application/json',
            **self.service_headers,
        )
        self.assertEqual(verificar_bloqueado.status_code, 200)
        self.assertEqual(verificar_bloqueado.json(), {'invalidos': [str(self.jugador.id)]})

        detalle_bloqueado = self.client.get(f'/api/jugadores/{self.jugador.id}')
        self.assertFalse(detalle_bloqueado.json()['habilitado'])
        self.assertEqual(len(detalle_bloqueado.json()['sancionesActivas']), 1)

        mock_notificar.reset_mock()
        levantada = self.client.delete(
            f'/api/jugadores/{self.jugador.id}/sanciones',
            HTTP_AUTHORIZATION=f'Bearer {self.token_organizador}',
        )
        self.assertEqual(levantada.status_code, 200)
        self.assertEqual(levantada.json()['sancionesLevantadas'], 1)
        self.assertTrue(levantada.json()['habilitado'])

        mock_notificar.assert_called_once()
        tipo_lev, payload_lev = mock_notificar.call_args[0]
        self.assertEqual(tipo_lev, 'SANCION_ANTICHEAT')
        self.assertEqual(payload_lev['accion'], 'LEVANTADA')
        self.assertEqual(payload_lev['sancionesLevantadas'], 1)

        verificar_restaurado = self.client.post(
            '/identidad/verificar',
            data={'jugadoresIds': [str(self.jugador.id)]},
            content_type='application/json',
            **self.service_headers,
        )
        self.assertEqual(verificar_restaurado.status_code, 200)
        self.assertEqual(verificar_restaurado.json(), {'invalidos': []})
        self.assertEqual(SancionAnticheat.objects.filter(activa=True).count(), 0)

    def test_aplicar_sancion_valida_datos_y_jugador_inexistente(self):
        motivo_vacio = self.client.post(
            f'/api/jugadores/{self.jugador.id}/sanciones',
            data={'motivo': '', 'severidad': 'ALTA'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_arbitro}',
        )
        self.assertEqual(motivo_vacio.status_code, 400)

        severidad_invalida = self.client.post(
            f'/api/jugadores/{self.jugador.id}/sanciones',
            data={'motivo': 'Wallhack', 'severidad': 'EXTREMA'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_arbitro}',
        )
        self.assertEqual(severidad_invalida.status_code, 400)

        inexistente = self.client.post(
            f'/api/jugadores/{uuid.uuid4()}/sanciones',
            data={'motivo': 'Wallhack', 'severidad': 'ALTA'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_arbitro}',
        )
        self.assertEqual(inexistente.status_code, 404)

    def test_rechaza_textos_que_superan_longitud_maxima(self):
        alta_larga = self.client.post(
            '/api/jugadores',
            data={'gamerTag': 'A' * 65, 'juego': 'Valorant'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_organizador}',
        )
        self.assertEqual(alta_larga.status_code, 400)

        patch_largo = self.client.patch(
            f'/api/jugadores/{self.jugador.id}',
            data={'region': 'R' * 33},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_organizador}',
        )
        self.assertEqual(patch_largo.status_code, 400)

        sancion_larga = self.client.post(
            f'/api/jugadores/{self.jugador.id}/sanciones',
            data={'motivo': 'M' * 256, 'severidad': 'ALTA'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_arbitro}',
        )
        self.assertEqual(sancion_larga.status_code, 400)

    def test_rechaza_textos_que_superan_longitud_maxima(self):
        alta_larga = self.client.post(
            '/api/jugadores',
            data={'gamerTag': 'A' * 65, 'juego': 'Valorant'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_organizador}',
        )
        self.assertEqual(alta_larga.status_code, 400)

        patch_largo = self.client.patch(
            f'/api/jugadores/{self.jugador.id}',
            data={'region': 'R' * 33},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_organizador}',
        )
        self.assertEqual(patch_largo.status_code, 400)

        sancion_larga = self.client.post(
            f'/api/jugadores/{self.jugador.id}/sanciones',
            data={'motivo': 'M' * 256, 'severidad': 'ALTA'},
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {self.token_arbitro}',
        )
        self.assertEqual(sancion_larga.status_code, 400)
