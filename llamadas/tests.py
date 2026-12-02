from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import EventoWhatsApp, Guardia, InformeLlamada, Operador, RegistroLlamada, SincronizacionNAS
from .sync import sincronizar_desde_nas
from .whatsapp import procesar_webhook_evolution


class InformeLlamadaTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='operador',
            password='ClaveSegura123',
        )

    def test_create_requires_login(self):
        response = self.client.get(reverse('llamadas:create'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])

    def test_user_can_create_informe(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse('llamadas:create'),
            {
                'fecha': '2026-06-19',
                'hora': '10:30',
                'telefono': '123456',
                'nombre_llamante': 'Maria',
                'tipo': InformeLlamada.TipoLlamada.CONSULTA,
                'motivo': 'Consulta inicial',
                'descripcion': 'Descripcion de la llamada',
                'intervencion': 'Se orienta a la persona',
                'estado': InformeLlamada.Estado.ABIERTA,
                'requiere_seguimiento': 'on',
                'fecha_seguimiento': '2026-06-20',
            },
        )

        informe = InformeLlamada.objects.get()
        self.assertRedirects(response, informe.get_absolute_url())
        self.assertEqual(informe.creado_por, self.user)

    def test_sync_logs_nav_and_page_only_staff_and_clean_stats(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('llamadas:stats'))
        self.assertNotContains(response, 'Importar CSV')
        self.assertNotContains(response, 'Sincronizar ahora')
        self.assertNotContains(response, 'Registros sincronizados automaticamente desde el NAS')
        self.assertNotContains(response, 'Administracion')
        self.assertContains(response, 'WhatsApp')

        logs_denied = self.client.get(reverse('llamadas:admin_panel'))
        self.assertRedirects(logs_denied, reverse('llamadas:stats'))

        self.user.is_staff = True
        self.user.save()
        SincronizacionNAS.objects.create(
            origen='cron',
            estado=SincronizacionNAS.Estado.OK,
            archivos_procesados=7,
            registros_creados=12,
            registros_duplicados=50,
            errores=0,
            detalle='Fuente: sftp://100.68.82.17/Backup_102',
            finalizada=timezone.now(),
        )
        response = self.client.get(reverse('llamadas:stats'))
        self.assertNotContains(response, 'Importar CSV')
        self.assertNotContains(response, 'Sincronizar ahora')
        self.assertContains(response, 'Administracion')

        admin_ok = self.client.get(reverse('llamadas:admin_panel'))
        self.assertEqual(admin_ok.status_code, 200)
        self.assertContains(admin_ok, 'Log de sincronizaciones')
        self.assertContains(admin_ok, 'WhatsApp (QR)')
        self.assertContains(admin_ok, 'cron')
        self.assertContains(admin_ok, 'Exitosa')

    def test_llamada_saliente_con_destino_y_llamada_con_lid(self):
        procesar_webhook_evolution({'event': 'call', 'sender': '111@s.whatsapp.net', 'data': {
            'id': 'saliente', 'from': '111@s.whatsapp.net', 'to': '222@s.whatsapp.net',
        }})
        evento = EventoWhatsApp.objects.get(id_evento='call:saliente')
        self.assertEqual((evento.direccion, evento.telefono), (EventoWhatsApp.Direccion.SALIENTE, '222'))
        item = {'id': 'entrante', 'from': '333@lid'}
        procesar_webhook_evolution({'event': 'call', 'data': item})
        self.assertEqual(EventoWhatsApp.objects.get(id_evento='call:entrante').telefono, '')
        self.assertEqual(EventoWhatsApp.objects.get(id_evento='call:entrante').lid, '333@lid')
        item.update(fromPn='444@s.whatsapp.net', status='accept')
        procesar_webhook_evolution({'event': 'call', 'data': item})
        self.assertEqual(EventoWhatsApp.objects.get(id_evento='call:entrante').telefono, '444')

    @override_settings(EVOLUTION_API_URL='https://example.invalid', EVOLUTION_API_KEY='test')
    @patch('llamadas.whatsapp._evo_request')
    def test_resuelve_numero_por_par_del_mismo_lid(self, api):
        api.return_value = 200, {'messages': {'records': [
            {'key': {'remoteJid': '888@lid', 'remoteJidAlt': '999@s.whatsapp.net'}},
            {'key': {'remoteJid': '333@lid', 'remoteJidAlt': '444@s.whatsapp.net'}},
        ]}}
        procesar_webhook_evolution({'event': 'call', 'data': {'id': 'c', 'from': '333@lid'}})
        self.assertEqual(EventoWhatsApp.objects.get(id_evento='call:c').telefono, '444')

    @override_settings(EVOLUTION_API_URL='')
    def test_mensaje_asocia_lid_a_llamadas_anteriores_y_nuevas(self):
        def llamada(id_evento, lid):
            procesar_webhook_evolution({'event': 'call', 'data': {'id': id_evento, 'from': lid}})

        llamada('antes', '333@lid')
        llamada('otra', '555@lid')
        mensaje = {'key': {'id': 'msg1', 'remoteJid': '444@s.whatsapp.net', 'remoteJidAlt': '333@lid'}}
        procesar_webhook_evolution({'event': 'messages.upsert', 'data': mensaje})
        llamada('despues', '333@lid')
        for evento in ('call:antes', 'call:despues'):
            self.assertEqual(EventoWhatsApp.objects.get(id_evento=evento).telefono, '444')
        self.assertEqual(EventoWhatsApp.objects.get(id_evento='call:otra').telefono, '')

    def test_whatsapp_webhook_and_channel_stats(self):
        with override_settings(WHATSAPP_WEBHOOK_TOKEN='secret-token'):
            forbidden = self.client.post(
                reverse('llamadas:wa_webhook'),
                data='{"event":"call","data":{"id":"c1"}}',
                content_type='application/json',
            )
            self.assertEqual(forbidden.status_code, 403)

            ok_call = self.client.post(
                f"{reverse('llamadas:wa_webhook')}?token=secret-token",
                data=(
                    '{"event":"call","data":{"id":"call-100","from":"5493884001122@s.whatsapp.net",'
                    '"status":"accept","isVideo":false,"date":1796040000}}'
                ),
                content_type='application/json',
            )
            self.assertEqual(ok_call.status_code, 200)
            ok_msg = self.client.post(
                f"{reverse('llamadas:wa_webhook')}?token=secret-token",
                data=(
                    '{"event":"messages.upsert","data":{"key":{"id":"msg-1","remoteJid":"5493884001122@s.whatsapp.net",'
                    '"fromMe":false},"message":{"conversation":"texto sensible no guardado"},'
                    '"messageTimestamp":1796040100}}'
                ),
                content_type='application/json',
            )
            self.assertEqual(ok_msg.status_code, 200)

        self.assertEqual(EventoWhatsApp.objects.count(), 2)
        self.client.force_login(self.user)
        resp = self.client.get(
            reverse('llamadas:stats'),
            {'canal': 'whatsapp', 'year': 2026, 'month': 11},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Estadisticas de WhatsApp')
        self.assertContains(resp, '5493884001122')
        self.assertNotContains(resp, 'texto sensible no guardado')

    def test_guardia_muestra_operador_solo_si_hay_guardia_cargada(self):
        self.client.force_login(self.user)
        # 2026-11-03 10:00 tiene guardia DAIANA / PAOLA (cargada en migracion 0007)
        RegistroLlamada.objects.create(
            id_unico='g-con-guardia',
            numero_origen='12345',
            numero_destino='200',
            estado=RegistroLlamada.Estado.ANSWERED,
            inicio=timezone.make_aware(datetime(2026, 11, 3, 10, 0, 0)),
            duracion_segundos=60,
            conversacion_segundos=50,
        )
        # 2025-02-10 10:00 NO tiene guardia cargada -> debe seguir mostrando Operador 1
        RegistroLlamada.objects.create(
            id_unico='g-sin-guardia',
            numero_origen='67890',
            numero_destino='200',
            estado=RegistroLlamada.Estado.ANSWERED,
            inicio=timezone.make_aware(datetime(2025, 2, 10, 10, 0, 0)),
            duracion_segundos=60,
            conversacion_segundos=50,
        )

        resp_con = self.client.get(reverse('llamadas:stats'), {'year': 2026, 'month': 11, 'day': 3})
        self.assertContains(resp_con, 'open-operator-modal')
        self.assertContains(resp_con, 'DAIANA')
        self.assertContains(resp_con, 'PAOLA')
        self.assertContains(resp_con, '27377314625')
        self.assertNotContains(resp_con, 'Operador 1')

        resp_sin = self.client.get(reverse('llamadas:stats'), {'year': 2025, 'month': 2, 'day': 10})
        self.assertContains(resp_sin, 'Operador 1')

    def test_admin_crud_operadores(self):
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)

        # Crear
        self.client.post(
            reverse('llamadas:admin_panel'),
            {
                'accion': 'agregar_operador',
                'semana': '2026-12-01',
                'nombre_corto': 'MARCOS',
                'apellido': 'PEREZ',
                'nombre': 'MARCOS',
                'cuil': '20301234567',
                'email': 'marcos@example.com',
            },
        )
        op = Operador.objects.get(nombre_corto='MARCOS')

        # Editar
        self.client.post(
            reverse('llamadas:admin_panel'),
            {
                'accion': 'editar_operador',
                'semana': '2026-12-01',
                'operador_id': str(op.id),
                'nombre_corto': 'MARCOS',
                'apellido': 'PEREZ GOMEZ',
                'nombre': 'MARCOS ANTONIO',
                'cuil': '20301234567',
                'email': 'marcos2@example.com',
                'activo': 'on',
            },
        )
        op.refresh_from_db()
        self.assertEqual(op.apellido, 'PEREZ GOMEZ')

        # Desactivar
        self.client.post(
            reverse('llamadas:admin_panel'),
            {
                'accion': 'toggle_operador',
                'semana': '2026-12-01',
                'operador_id': str(op.id),
            },
        )
        op.refresh_from_db()
        self.assertFalse(op.activo)

        # Eliminar
        self.client.post(
            reverse('llamadas:admin_panel'),
            {
                'accion': 'eliminar_operador',
                'semana': '2026-12-01',
                'operador_id': str(op.id),
            },
        )
        self.assertFalse(Operador.objects.filter(pk=op.id).exists())

    def test_stats_filter_by_operador_isolates_shift_calls(self):
        self.client.force_login(self.user)
        rodrigo = Operador.objects.get(nombre_corto='RODRIGO')
        paola = Operador.objects.get(nombre_corto='PAOLA')

        # 2026-11-02 10:00 -> turno 07_13 de RODRIGO
        RegistroLlamada.objects.create(
            id_unico='op-filter-rodrigo',
            numero_origen='111111',
            numero_destino='200',
            estado=RegistroLlamada.Estado.ANSWERED,
            inicio=timezone.make_aware(datetime(2026, 11, 2, 10, 0, 0)),
            duracion_segundos=180,
            conversacion_segundos=150,
        )
        # 2026-11-05 10:00 -> turno 07_13 de PAOLA
        RegistroLlamada.objects.create(
            id_unico='op-filter-paola',
            numero_origen='222222',
            numero_destino='200',
            estado=RegistroLlamada.Estado.ANSWERED,
            inicio=timezone.make_aware(datetime(2026, 11, 5, 10, 0, 0)),
            duracion_segundos=90,
            conversacion_segundos=75,
        )

        resp = self.client.get(
            reverse('llamadas:stats'),
            {'year': 2026, 'month': 11, 'operador': rodrigo.id},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Estadisticas de RODRIGO')
        self.assertContains(resp, '111111')
        self.assertNotContains(resp, '222222')
        self.assertContains(resp, 'Guardias en el periodo')
        self.assertEqual(resp.context['total'], 1)
        self.assertNotEqual(rodrigo.id, paola.id)

    def test_admin_puede_guardar_guardias_semanales(self):
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)

        rodrigo = Operador.objects.get(nombre_corto='RODRIGO')
        resp = self.client.post(
            reverse('llamadas:admin_panel'),
            {
                'accion': 'guardar_guardias',
                'semana': '2026-12-07',
                'g_2026-12-07_07_13': [str(rodrigo.id)],
            },
        )
        self.assertRedirects(resp, '/llamadas/administracion/?tab=guardias&semana=2026-12-07')
        guardia = Guardia.objects.get(fecha='2026-12-07', turno=Guardia.Turno.T07_13)
        self.assertEqual(list(guardia.operadores.all()), [rodrigo])

    def test_sincronizar_desde_nas_local_english_grandstream_csv(self):
        today = timezone.localdate().strftime('%Y-%m-%d')
        with TemporaryDirectory() as tmpdir:
            cdr_dir = Path(tmpdir) / today / 'cdr'
            cdr_dir.mkdir(parents=True)
            (cdr_dir / f'cdr_{today}.csv').write_text(
                'Caller Number,Callee Number,Start Time,Answer Time,End Time,Call Time,Talk Time,'
                'Disposition,Unique ID,Log Userfield,Caller Name,Answered by,Source Trunk Name\n'
                f'543884548414,200,{today} 01:38:30,{today} 01:39:07,{today} 01:39:07,36,0,'
                'NO ANSWER,1795667910.4128,Inbound,,,Linea2\n'
                f'543883319367,200,{today} 03:01:02,{today} 03:01:26,{today} 03:01:40,38,14,'
                'ANSWERED,1795672862.4132,Inbound,,200,Linea2\n',
                encoding='utf-8',
            )

            with override_settings(
                NAS_CDR_LOCAL_PATH=tmpdir,
                NAS_AUDIO_LOCAL_PATH='',
                NAS_SFTP_AUDIO_PATH='',
                NAS_SYNC_LOOKBACK_DAYS=7,
            ):
                sync1 = sincronizar_desde_nas(origen='test')
                self.assertEqual(sync1.estado, SincronizacionNAS.Estado.OK)
                self.assertEqual(sync1.archivos_procesados, 1)
                self.assertEqual(sync1.registros_creados, 2)
                self.assertEqual(RegistroLlamada.objects.count(), 2)

                sync2 = sincronizar_desde_nas(origen='test')
                self.assertEqual(sync2.registros_creados, 0)
                self.assertEqual(sync2.registros_duplicados, 2)
                self.assertEqual(RegistroLlamada.objects.count(), 2)

    def test_sincronizar_audios_y_reproducir_solo_online(self):
        inicio = timezone.make_aware(datetime(2026, 11, 1, 0, 42, 54))
        fin = timezone.make_aware(datetime(2026, 11, 1, 0, 46, 49))
        reg = RegistroLlamada.objects.create(
            id_unico='1793504574.1151',
            numero_origen='543874020016',
            numero_destino='200',
            estado=RegistroLlamada.Estado.ANSWERED,
            inicio=inicio,
            finalizacion=fin,
            duracion_segundos=235,
            conversacion_segundos=211,
        )
        wav_ts = int(inicio.timestamp()) + 11
        wav_bytes = b'RIFF\x24\x00\x00\x00WAVEfmt ' + b'\x00' * 32

        reg_priv = RegistroLlamada.objects.create(
            id_unico='1795978637.4515',
            numero_origen='PRIVATE',
            numero_destino='200',
            estado=RegistroLlamada.Estado.ANSWERED,
            inicio=timezone.make_aware(datetime(2026, 11, 29, 15, 57, 17)),
            finalizacion=timezone.make_aware(datetime(2026, 11, 29, 16, 16, 28)),
            duracion_segundos=1151,
            conversacion_segundos=1128,
        )
        priv_ts = int(reg_priv.inicio.timestamp()) + 11

        with TemporaryDirectory() as tmpdir:
            cdr_root = Path(tmpdir) / 'cdr'
            cdr_root.mkdir()
            audio_dir = Path(tmpdir) / 'audios' / 'PBX_Recordings_C074AD2AF0D6' / '2026-11'
            audio_dir.mkdir(parents=True)
            wav_name = f'auto-{wav_ts}-543874020016-200.wav'
            (audio_dir / wav_name).write_bytes(wav_bytes)
            priv_wav_name = f'auto-{priv_ts}-private-200.wav'
            (audio_dir / priv_wav_name).write_bytes(wav_bytes)

            with override_settings(
                NAS_CDR_LOCAL_PATH=str(cdr_root),
                NAS_AUDIO_LOCAL_PATH=str(Path(tmpdir) / 'audios'),
            ):
                sincronizar_desde_nas(full=True, origen='test')
                reg.refresh_from_db()
                reg_priv.refresh_from_db()
                self.assertEqual(
                    reg.archivo_audio,
                    f'PBX_Recordings_C074AD2AF0D6/2026-11/{wav_name}',
                )
                self.assertEqual(
                    reg_priv.archivo_audio,
                    f'PBX_Recordings_C074AD2AF0D6/2026-11/{priv_wav_name}',
                )

                # Requiere login
                anon = self.client.get(reverse('llamadas:audio', args=[reg.pk]))
                self.assertEqual(anon.status_code, 302)

                # Usuario autenticado puede reproducir con soporte Range e inline
                self.client.force_login(self.user)
                resp = self.client.get(reverse('llamadas:audio', args=[reg.pk]))
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp['Content-Type'], 'audio/wav')
                self.assertEqual(resp['Content-Disposition'], 'inline')
                self.assertEqual(b''.join(resp.streaming_content), wav_bytes)

                partial = self.client.get(
                    reverse('llamadas:audio', args=[reg.pk]),
                    HTTP_RANGE='bytes=0-11',
                )
                self.assertEqual(partial.status_code, 206)
                self.assertEqual(b''.join(partial.streaming_content), wav_bytes[:12])

                dl = self.client.get(reverse('llamadas:audio', args=[reg.pk]) + '?download=1')
                self.assertEqual(dl.status_code, 200)
                self.assertIn('attachment; filename="llamada_', dl['Content-Disposition'])
                self.assertEqual(b''.join(dl.streaming_content), wav_bytes)

    def test_non_staff_cannot_access_import_screen(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse('llamadas:import'))

        self.assertRedirects(response, reverse('llamadas:stats'))

    def test_staff_can_import_only_new_cdr_records(self):
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)
        csv_data = (
            'Numero de llamadas,Numero de destinatario,Tiempo de inicio,Hora de respondida,'
            'Hora de finalizacion,Duracion de la llamada,Tiempo de Conversacion,'
            'Estado de la llamada,ID unico,Campo de usuario de registro,Nombre de origen de la troncal\n'
            '123,200,2026-06-19 10:00:00,2026-06-19 10:00:05,2026-06-19 10:01:00,60,55,ANSWERED,abc-1,Inbound,Linea1\n'
            '456,200,2026-06-19 11:00:00,2026-06-19 11:00:00,2026-06-19 11:00:10,10,0,NO ANSWER,abc-2,Inbound,Linea1\n'
        )
        upload = SimpleUploadedFile('cdr.csv', csv_data.encode('utf-8'), content_type='text/csv')

        response = self.client.post(
            reverse('llamadas:import'),
            {'archivo': upload},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(RegistroLlamada.objects.count(), 2)
        self.assertContains(response, '<td>1</td>', html=True)

        duplicate_upload = SimpleUploadedFile('cdr.csv', csv_data.encode('utf-8'), content_type='text/csv')
        response = self.client.post(
            reverse('llamadas:import'),
            {'archivo': duplicate_upload},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(RegistroLlamada.objects.count(), 2)
        self.assertContains(response, 'Duplicados omitidos')

    def test_staff_can_import_semicolon_csv(self):
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)
        csv_data = (
            'Numero de llamadas;Numero de destinatario;Tiempo de inicio;Hora de respondida;'
            'Hora de finalizacion;Duracion de la llamada;Tiempo de Conversacion;'
            'Estado de la llamada;ID unico;Campo de usuario de registro;Nombre de origen de la troncal\n'
            '123;200;2026-06-19 10:00:00;2026-06-19 10:00:05;2026-06-19 10:01:00;60;55;ANSWERED;abc-3;Inbound;Linea1\n'
        )
        upload = SimpleUploadedFile('cdr.csv', csv_data.encode('utf-8'), content_type='text/csv')

        response = self.client.post(
            reverse('llamadas:import'),
            {'archivo': upload},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(RegistroLlamada.objects.count(), 1)
        self.assertContains(response, 'Filas procesadas')

    def test_stats_view_requires_login(self):
        response = self.client.get(reverse('llamadas:stats'))

        self.assertEqual(response.status_code, 302)
        self.assertIn('/login/', response['Location'])

    def test_stats_view_shows_imported_call_metrics_and_filters(self):
        self.client.force_login(self.user)
        RegistroLlamada.objects.create(
            id_unico='stats-1',
            numero_origen='123',
            numero_destino='200',
            linea_origen='Linea 1',
            estado=RegistroLlamada.Estado.ANSWERED,
            inicio=timezone.make_aware(datetime(2026, 6, 19, 10, 0, 0)),
            duracion_segundos=121,
            conversacion_segundos=45,
        )
        RegistroLlamada.objects.create(
            id_unico='stats-2',
            estado=RegistroLlamada.Estado.NO_ANSWER,
            inicio=timezone.make_aware(datetime(2026, 6, 20, 11, 0, 0)),
            duracion_segundos=10,
            conversacion_segundos=0,
        )

        response = self.client.get(reverse('llamadas:stats'), {'year': 2026, 'month': 6, 'day': 19})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Estadisticas de llamadas')
        self.assertContains(response, 'filter-bar')
        self.assertNotContains(response, '>Volver</a>')
        self.assertContains(response, 'Total de llamadas')
        self.assertContains(response, 'Contestada')
        self.assertContains(response, 'Llamadas por hora')
        self.assertContains(response, '<polyline class="line-chart-line"')
        self.assertContains(response, 'Llamadas por tipo')
        self.assertContains(response, 'Llamadas atendidas')
        self.assertContains(response, 'Llamadas no atendidas')
        self.assertContains(response, 'Llamadas efectivas (mayores a 2min)')
        self.assertNotContains(response, 'Duracion total')
        self.assertNotContains(response, 'Conversacion total')
        self.assertContains(response, 'Registros de llamadas')
        self.assertContains(response, '123')
        self.assertContains(response, 'Operador 1')
        self.assertNotContains(response, '200 (Operador 1)')
        self.assertContains(response, 'Efectiva')
        self.assertContains(response, 'Si')
        self.assertNotContains(response, '<th>Linea</th>', html=True)
        self.assertContains(response, '2.0 min')
        self.assertContains(response, '0.8 min')
        self.assertContains(response, 'background: #17633a;')
        self.assertContains(response, '>1</strong>', html=False)

    def test_stats_view_defaults_to_current_month(self):
        self.client.force_login(self.user)
        today = timezone.localdate()
        RegistroLlamada.objects.create(
            id_unico='stats-current',
            estado=RegistroLlamada.Estado.ANSWERED,
            inicio=timezone.make_aware(datetime(today.year, today.month, 1, 10, 0, 0)),
            duracion_segundos=60,
            conversacion_segundos=45,
        )
        RegistroLlamada.objects.create(
            id_unico='stats-old',
            estado=RegistroLlamada.Estado.ANSWERED,
            inicio=timezone.make_aware(datetime(2020, 1, 1, 10, 0, 0)),
            duracion_segundos=60,
            conversacion_segundos=45,
        )

        response = self.client.get(reverse('llamadas:stats'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<strong>1</strong>', html=True)
        self.assertContains(response, f'<option value="{today.year}" selected>{today.year}</option>', html=True)
        self.assertContains(response, f'<option value="{today.month}" selected>')

    def test_stats_view_empty_filters_default_to_current_month_all_days(self):
        self.client.force_login(self.user)
        today = timezone.localdate()

        response = self.client.get(reverse('llamadas:stats'), {'year': '', 'month': '', 'day': ''})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'<option value="{today.year}" selected>{today.year}</option>', html=True)
        self.assertContains(response, f'<option value="{today.month}" selected>')
        self.assertContains(response, '<option value="" selected>Todos</option>', html=True)

    def test_stats_view_paginates_records_by_50(self):
        self.client.force_login(self.user)
        base_dt = timezone.make_aware(datetime(2026, 6, 15, 10, 0, 0))
        RegistroLlamada.objects.bulk_create(
            [
                RegistroLlamada(
                    id_unico=f'page-rec-{i}',
                    estado=RegistroLlamada.Estado.ANSWERED,
                    inicio=base_dt,
                    duracion_segundos=30,
                    conversacion_segundos=20,
                )
                for i in range(65)
            ]
        )

        page1 = self.client.get(reverse('llamadas:stats'), {'year': 2026, 'month': 6})
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(len(page1.context['registros']), 50)
        self.assertContains(page1, 'Pagina 1 de 2')
        self.assertContains(page1, 'SECNAF Jujuy')

        page2 = self.client.get(reverse('llamadas:stats'), {'year': 2026, 'month': 6, 'page': 2})
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context['registros']), 15)
        self.assertContains(page2, 'Pagina 2 de 2')

# Create your tests here.
