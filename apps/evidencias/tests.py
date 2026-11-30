import io
import shutil
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from apps.evidencias.models import Evidencia
from core.tests import generar_jwt

TOKEN_SERVICIO = 'secreto-de-servicio-de-prueba'
PARTIDO = str(uuid.uuid4())
EQUIPO = str(uuid.uuid4())
URL_EXTERNA = 'https://capturas.example.com/partido-1.png'


def imagen_en_bytes(formato='PNG', color=(200, 30, 30), tamano=(16, 16)):
    buffer = io.BytesIO()
    Image.new('RGB', tamano, color).save(buffer, format=formato)
    return buffer.getvalue()


def auth(rol='JUGADOR'):
    return {'HTTP_AUTHORIZATION': f'Bearer {generar_jwt(rol=rol)}'}


class BaseEvidenciasTest(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        configuracion = override_settings(
            MEDIA_ROOT=self.media, INTERNAL_SERVICE_SECRET=TOKEN_SERVICIO
        )
        configuracion.enable()
        self.addCleanup(configuracion.disable)

    def subir(self, contenido=None, nombre='captura.png', partido=PARTIDO, equipo=EQUIPO, **extra):
        archivo = SimpleUploadedFile(
            nombre, contenido if contenido is not None else imagen_en_bytes(), content_type='image/png'
        )
        return self.client.post(
            '/api/evidencias/upload',
            {'partidoId': partido, 'equipoId': equipo, 'archivo': archivo},
            **(extra or auth()),
        )

    def registrar_externa(self, url=URL_EXTERNA, partido=PARTIDO, equipo=EQUIPO):
        return self.client.post(
            '/evidencias',
            {'partidoId': partido, 'equipoId': equipo, 'evidenciaUrl': url},
            content_type='application/json',
            HTTP_X_SERVICE_TOKEN=TOKEN_SERVICIO,
        )


class RegistroDeServicioTest(BaseEvidenciasTest):
    def test_registra_evidencia_y_devuelve_url_con_sha256(self):
        respuesta = self.registrar_externa()
        self.assertEqual(respuesta.status_code, 201)
        cuerpo = respuesta.json()
        self.assertEqual(cuerpo['url'], URL_EXTERNA)
        self.assertEqual(len(cuerpo['sha256']), 64)
        self.assertEqual(cuerpo['estadoRevision'], 'PENDIENTE')
        self.assertEqual(Evidencia.objects.count(), 1)

    def test_repetir_el_mismo_registro_es_idempotente(self):
        self.registrar_externa()
        segunda = self.registrar_externa()
        self.assertEqual(segunda.status_code, 200)
        self.assertEqual(Evidencia.objects.count(), 1)

    def test_exige_token_de_servicio(self):
        sin_token = self.client.post(
            '/evidencias',
            {'partidoId': PARTIDO, 'equipoId': EQUIPO, 'evidenciaUrl': URL_EXTERNA},
            content_type='application/json',
        )
        token_malo = self.client.post(
            '/evidencias',
            {'partidoId': PARTIDO, 'equipoId': EQUIPO, 'evidenciaUrl': URL_EXTERNA},
            content_type='application/json',
            HTTP_X_SERVICE_TOKEN='otro',
        )
        con_jwt = self.client.post(
            '/evidencias',
            {'partidoId': PARTIDO, 'equipoId': EQUIPO, 'evidenciaUrl': URL_EXTERNA},
            content_type='application/json',
            **auth('ORGANIZADOR'),
        )
        self.assertEqual(sin_token.status_code, 401)
        self.assertEqual(token_malo.status_code, 401)
        self.assertEqual(con_jwt.status_code, 401)
        self.assertEqual(Evidencia.objects.count(), 0)

    def test_valida_la_entrada(self):
        casos = [
            {'partidoId': 'no-uuid', 'equipoId': EQUIPO, 'evidenciaUrl': URL_EXTERNA},
            {'partidoId': PARTIDO, 'equipoId': EQUIPO, 'evidenciaUrl': 'ftp://x.com/a.png'},
            {'partidoId': PARTIDO, 'equipoId': EQUIPO, 'evidenciaUrl': 'javascript:alert(1)'},
            {'partidoId': PARTIDO, 'equipoId': EQUIPO},
            {'partidoId': PARTIDO, 'equipoId': EQUIPO, 'evidenciaUrl': URL_EXTERNA, 'extra': 1},
        ]
        for cuerpo in casos:
            respuesta = self.client.post(
                '/evidencias', cuerpo, content_type='application/json', HTTP_X_SERVICE_TOKEN=TOKEN_SERVICIO
            )
            self.assertEqual(respuesta.status_code, 400, cuerpo)
        self.assertEqual(Evidencia.objects.count(), 0)


class CargaYArchivosTest(BaseEvidenciasTest):
    def test_sube_una_imagen_valida_y_la_sirve(self):
        contenido = imagen_en_bytes()
        respuesta = self.subir(contenido)
        self.assertEqual(respuesta.status_code, 201)
        cuerpo = respuesta.json()
        self.assertTrue(cuerpo['url'].startswith('/media/evidencias/'))
        self.assertEqual(cuerpo['tamanoBytes'], len(contenido))

        servido = self.client.get(cuerpo['url'])
        self.assertEqual(servido.status_code, 200)
        self.assertEqual(servido['Content-Type'], 'image/png')
        self.assertEqual(b''.join(servido.streaming_content), contenido)

    def test_el_nombre_del_archivo_lo_decide_el_servidor(self):
        respuesta = self.subir(nombre='../../etc/passwd.png')
        nombre = respuesta.json()['url'].rsplit('/', 1)[1]
        self.assertRegex(nombre, r'^[0-9a-f]{32}\.png$')
        self.assertTrue((Path(self.media) / 'evidencias' / nombre).is_file())

    def test_rechaza_archivos_que_no_son_imagenes(self):
        respuesta = self.subir(b'<?php echo 1; ?>', nombre='x.png')
        self.assertEqual(respuesta.status_code, 415)
        falso_gif = self.subir(imagen_en_bytes('GIF'), nombre='x.png')
        self.assertEqual(falso_gif.status_code, 415)
        self.assertEqual(Evidencia.objects.count(), 0)

    def test_rechaza_archivos_de_mas_de_5_mb(self):
        grande = imagen_en_bytes() + b'0' * (5 * 1024 * 1024)
        respuesta = self.subir(grande)
        self.assertEqual(respuesta.status_code, 413)

    def test_exige_jwt_y_campos(self):
        archivo = SimpleUploadedFile('a.png', imagen_en_bytes(), content_type='image/png')
        sin_jwt = self.client.post(
            '/api/evidencias/upload', {'partidoId': PARTIDO, 'equipoId': EQUIPO, 'archivo': archivo}
        )
        self.assertEqual(sin_jwt.status_code, 401)
        sin_archivo = self.client.post(
            '/api/evidencias/upload', {'partidoId': PARTIDO, 'equipoId': EQUIPO}, **auth()
        )
        self.assertEqual(sin_archivo.status_code, 400)
        uuid_malo = self.subir(partido='1 OR 1=1')
        self.assertEqual(uuid_malo.status_code, 400)

    def test_la_misma_imagen_para_el_mismo_partido_y_equipo_no_se_duplica(self):
        contenido = imagen_en_bytes()
        self.assertEqual(self.subir(contenido).status_code, 201)
        self.assertEqual(self.subir(contenido).status_code, 200)
        self.assertEqual(Evidencia.objects.count(), 1)
        self.assertEqual(len(list((Path(self.media) / 'evidencias').iterdir())), 1)

    def test_no_sirve_nombres_arbitrarios(self):
        for ruta in (
            '/media/evidencias/..%2F..%2Fmanage.py',
            '/media/evidencias/inexistente.png',
            '/media/evidencias/' + 'a' * 32 + '.exe',
        ):
            self.assertEqual(self.client.get(ruta).status_code, 404, ruta)


class ConsultaTest(BaseEvidenciasTest):
    def setUp(self):
        super().setUp()
        self.otro_equipo = str(uuid.uuid4())
        self.a = self.subir().json()
        self.b = self.registrar_externa(equipo=self.otro_equipo).json()
        Evidencia.objects.filter(pk=self.b['id']).update(estado_revision='APROBADA')

    def test_lista_con_filtros(self):
        todas = self.client.get('/api/evidencias', **auth()).json()
        self.assertEqual(todas['total'], 2)
        por_equipo = self.client.get(f'/api/evidencias?equipoId={self.otro_equipo}', **auth()).json()
        self.assertEqual([e['id'] for e in por_equipo['resultados']], [self.b['id']])
        por_estado = self.client.get('/api/evidencias?estadoRevision=pendiente', **auth()).json()
        self.assertEqual([e['id'] for e in por_estado['resultados']], [self.a['id']])

    def test_filtros_invalidos_devuelven_400(self):
        for consulta in ('equipoId=x', 'estadoRevision=OTRA', 'limite=0', 'limite=9999', 'desplazamiento=-1'):
            respuesta = self.client.get(f'/api/evidencias?{consulta}', **auth())
            self.assertEqual(respuesta.status_code, 400, consulta)

    def test_detalle_y_no_encontrado(self):
        encontrado = self.client.get(f"/api/evidencias/{self.a['id']}", **auth())
        self.assertEqual(encontrado.status_code, 200)
        self.assertEqual(encontrado.json()['id'], self.a['id'])
        self.assertEqual(self.client.get(f'/api/evidencias/{uuid.uuid4()}', **auth()).status_code, 404)

    def test_evidencias_por_partido(self):
        respuesta = self.client.get(f'/api/partidos/{PARTIDO}/evidencias', **auth()).json()
        self.assertEqual(respuesta['total'], 2)
        vacio = self.client.get(f'/api/partidos/{uuid.uuid4()}/evidencias', **auth()).json()
        self.assertEqual(vacio['total'], 0)
        self.assertEqual(self.client.get('/api/partidos/xyz/evidencias', **auth()).status_code, 400)

    def test_exigen_jwt(self):
        for ruta in (
            '/api/evidencias',
            f"/api/evidencias/{self.a['id']}",
            f'/api/partidos/{PARTIDO}/evidencias',
        ):
            self.assertEqual(self.client.get(ruta).status_code, 401, ruta)
        vencido = {'HTTP_AUTHORIZATION': f"Bearer {generar_jwt(expirado=True)}"}
        self.assertEqual(self.client.get('/api/evidencias', **vencido).status_code, 401)
        emisor_malo = {'HTTP_AUTHORIZATION': f"Bearer {generar_jwt(issuer='otro')}"}
        self.assertEqual(self.client.get('/api/evidencias', **emisor_malo).status_code, 401)


class RevisionYEliminacionTest(BaseEvidenciasTest):
    def setUp(self):
        super().setUp()
        self.evidencia = self.subir().json()

    def revisar(self, cuerpo, rol='ARBITRO', evidencia_id=None):
        return self.client.patch(
            f"/api/evidencias/{evidencia_id or self.evidencia['id']}/revision",
            cuerpo,
            content_type='application/json',
            **auth(rol),
        )

    @patch('apps.evidencias.vistas_revision.notificar_evento_express')
    def test_aprobar_notifica_a_express(self, notificar):
        notificar.return_value = {'enviado': True, 'status': 202}
        respuesta = self.revisar({'estadoRevision': 'APROBADA'})
        self.assertEqual(respuesta.status_code, 200)
        cuerpo = respuesta.json()
        self.assertEqual(cuerpo['estadoRevision'], 'APROBADA')
        self.assertTrue(cuerpo['revisadoPor'])
        self.assertEqual(cuerpo['notificacionExpress'], {'enviado': True, 'status': 202})
        tipo, datos = notificar.call_args.args
        self.assertEqual(tipo, 'EVIDENCIA_REVISADA')
        self.assertEqual(datos['evidenciaId'], self.evidencia['id'])
        self.assertEqual(datos['estadoRevision'], 'APROBADA')
        self.assertEqual(datos['partidoId'], PARTIDO)

    @patch('apps.evidencias.vistas_revision.notificar_evento_express')
    def test_si_express_no_responde_la_revision_igual_se_guarda(self, notificar):
        notificar.return_value = {'enviado': False, 'motivo': 'express_no_disponible'}
        respuesta = self.revisar({'estadoRevision': 'RECHAZADA', 'motivo': 'captura ilegible'})
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(respuesta.json()['notificacionExpress']['enviado'])
        self.assertEqual(Evidencia.objects.get().estado_revision, 'RECHAZADA')

    @patch('apps.evidencias.vistas_revision.notificar_evento_express')
    def test_validaciones_de_la_revision(self, notificar):
        self.assertEqual(self.revisar({'estadoRevision': 'PENDIENTE'}).status_code, 400)
        self.assertEqual(self.revisar({'estadoRevision': 'RECHAZADA'}).status_code, 400)
        self.assertEqual(self.revisar({'estadoRevision': 'APROBADA', 'x': 1}).status_code, 400)
        self.assertEqual(self.revisar({'estadoRevision': 'APROBADA'}, evidencia_id=uuid.uuid4()).status_code, 404)
        notificar.assert_not_called()

    @patch('apps.evidencias.vistas_revision.notificar_evento_express')
    def test_una_evidencia_ya_revisada_no_se_revisa_dos_veces(self, notificar):
        notificar.return_value = {'enviado': True, 'status': 202}
        self.assertEqual(self.revisar({'estadoRevision': 'APROBADA'}).status_code, 200)
        self.assertEqual(self.revisar({'estadoRevision': 'RECHAZADA', 'motivo': 'tarde'}).status_code, 409)
        self.assertEqual(notificar.call_count, 1)

    @patch('apps.evidencias.vistas_revision.notificar_evento_express')
    def test_solo_organizador_y_arbitro_revisan(self, notificar):
        for rol in ('CAPITAN', 'JUGADOR'):
            self.assertEqual(self.revisar({'estadoRevision': 'APROBADA'}, rol=rol).status_code, 403)
        sin_jwt = self.client.patch(
            f"/api/evidencias/{self.evidencia['id']}/revision",
            {'estadoRevision': 'APROBADA'},
            content_type='application/json',
        )
        self.assertEqual(sin_jwt.status_code, 401)
        notificar.assert_not_called()
        self.assertEqual(Evidencia.objects.get().estado_revision, 'PENDIENTE')

    def test_elimina_una_evidencia_pendiente_y_su_archivo(self):
        nombre = self.evidencia['url'].rsplit('/', 1)[1]
        archivo = Path(self.media) / 'evidencias' / nombre
        self.assertTrue(archivo.is_file())
        respuesta = self.client.delete(f"/api/evidencias/{self.evidencia['id']}", **auth('ORGANIZADOR'))
        self.assertEqual(respuesta.status_code, 204)
        self.assertEqual(Evidencia.objects.count(), 0)
        self.assertFalse(archivo.exists())

    @patch('apps.evidencias.vistas_revision.notificar_evento_express')
    def test_no_elimina_una_evidencia_aprobada(self, notificar):
        notificar.return_value = {'enviado': True, 'status': 202}
        self.revisar({'estadoRevision': 'APROBADA'})
        respuesta = self.client.delete(f"/api/evidencias/{self.evidencia['id']}", **auth('ARBITRO'))
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(Evidencia.objects.count(), 1)

    def test_permisos_y_errores_de_eliminacion(self):
        ruta = f"/api/evidencias/{self.evidencia['id']}"
        self.assertEqual(self.client.delete(ruta, **auth('CAPITAN')).status_code, 403)
        self.assertEqual(self.client.delete(ruta).status_code, 401)
        self.assertEqual(self.client.delete(f'/api/evidencias/{uuid.uuid4()}', **auth('ARBITRO')).status_code, 404)
        self.assertEqual(Evidencia.objects.count(), 1)


class IntegridadYEstadisticasTest(BaseEvidenciasTest):
    def setUp(self):
        super().setUp()
        self.carga = self.subir().json()
        self.externa = self.registrar_externa().json()

    def verificar(self, cuerpo=None, rol='ARBITRO'):
        return self.client.post(
            '/api/evidencias/verificar-integridad',
            cuerpo or {},
            content_type='application/json',
            **auth(rol),
        )

    def test_todo_integro(self):
        cuerpo = self.verificar().json()
        self.assertEqual(cuerpo['total'], 2)
        self.assertEqual(cuerpo['integras'], 2)
        self.assertTrue(cuerpo['esIntegro'])

    def test_detecta_archivo_alterado(self):
        nombre = self.carga['url'].rsplit('/', 1)[1]
        (Path(self.media) / 'evidencias' / nombre).write_bytes(imagen_en_bytes(color=(0, 0, 255)))
        cuerpo = self.verificar().json()
        self.assertEqual(cuerpo['corruptas'], [self.carga['id']])
        self.assertFalse(cuerpo['esIntegro'])

    def test_detecta_archivo_faltante_y_url_alterada(self):
        nombre = self.carga['url'].rsplit('/', 1)[1]
        (Path(self.media) / 'evidencias' / nombre).unlink()
        Evidencia.objects.filter(pk=self.externa['id']).update(url='https://otro.example.com/x.png')
        cuerpo = self.verificar().json()
        self.assertEqual(cuerpo['faltantes'], [self.carga['id']])
        self.assertEqual(cuerpo['corruptas'], [self.externa['id']])

    def test_verifica_solo_los_ids_pedidos(self):
        cuerpo = self.verificar({'ids': [self.externa['id']]}).json()
        self.assertEqual(cuerpo['total'], 1)

    def test_validaciones_y_permisos_de_la_verificacion(self):
        self.assertEqual(self.verificar({'ids': 'x'}).status_code, 400)
        self.assertEqual(self.verificar({'ids': ['no-uuid']}).status_code, 400)
        self.assertEqual(self.verificar({'otro': 1}).status_code, 400)
        self.assertEqual(self.verificar(rol='JUGADOR').status_code, 403)
        sin_jwt = self.client.post('/api/evidencias/verificar-integridad', {}, content_type='application/json')
        self.assertEqual(sin_jwt.status_code, 401)

    def test_estadisticas(self):
        Evidencia.objects.filter(pk=self.externa['id']).update(estado_revision='APROBADA')
        cuerpo = self.client.get('/api/estadisticas/evidencias', **auth('ORGANIZADOR')).json()
        self.assertEqual(cuerpo['total'], 2)
        self.assertEqual(cuerpo['porEstado'], {'PENDIENTE': 1, 'APROBADA': 1, 'RECHAZADA': 0})
        self.assertEqual(cuerpo['porOrigen'], {'EXTERNA': 1, 'CARGA': 1})
        self.assertEqual(cuerpo['tamanoTotalBytes'], self.carga['tamanoBytes'])
        self.assertIsNotNone(cuerpo['ultimaEvidenciaEn'])

    def test_estadisticas_vacias_y_permisos(self):
        Evidencia.objects.all().delete()
        cuerpo = self.client.get('/api/estadisticas/evidencias', **auth('ARBITRO')).json()
        self.assertEqual(cuerpo['total'], 0)
        self.assertEqual(cuerpo['tamanoTotalBytes'], 0)
        self.assertIsNone(cuerpo['ultimaEvidenciaEn'])
        self.assertEqual(self.client.get('/api/estadisticas/evidencias', **auth('CAPITAN')).status_code, 403)
        self.assertEqual(self.client.get('/api/estadisticas/evidencias').status_code, 401)
