import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone as dt_timezone

from django.conf import settings
from django.utils import timezone

from .models import EventoWhatsApp


def evolution_configurado():
    return bool(
        getattr(settings, 'EVOLUTION_API_URL', '')
        and getattr(settings, 'EVOLUTION_API_KEY', '')
    )


def _evo_request(method, path, payload=None, timeout=15):
    base = settings.EVOLUTION_API_URL.rstrip('/')
    url = f'{base}/{path.lstrip("/")}'
    headers = {
        'apikey': settings.EVOLUTION_API_KEY,
        'Accept': 'application/json',
    }
    data = None
    if payload is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(payload).encode('utf-8')

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode('utf-8', errors='replace')
            return resp.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')
        try:
            parsed = json.loads(body) if body else {}
        except ValueError:
            parsed = {'message': body}
        return exc.code, parsed


def _webhook_target_url():
    base_url = getattr(settings, 'WHATSAPP_WEBHOOK_URL', '').strip()
    token = getattr(settings, 'WHATSAPP_WEBHOOK_TOKEN', '').strip()
    if not base_url:
        return ''
    if token and 'token=' not in base_url:
        sep = '&' if '?' in base_url else '?'
        return f'{base_url}{sep}token={urllib.parse.quote(token)}'
    return base_url


def _configurar_webhook_instancia(instance_name):
    target_url = _webhook_target_url()
    if not target_url:
        return
    _evo_request(
        'POST',
        f'/webhook/set/{urllib.parse.quote(instance_name)}',
        payload={
            'webhook': {
                'enabled': True,
                'url': target_url,
                'webhookByEvents': False,
                'webhookBase64': False,
                'events': [
                    'CALL',
                    'MESSAGES_UPSERT',
                    'CONNECTION_UPDATE',
                ],
            }
        },
    )


def obtener_estado_instancia():
    instance_name = getattr(settings, 'EVOLUTION_INSTANCE_NAME', 'linea102')
    if not evolution_configurado():
        return {
            'configured': False,
            'connected': False,
            'state': 'unconfigured',
            'instance_name': instance_name,
            'error': 'Evolution API no esta configurada.',
        }

    try:
        status_code, data = _evo_request(
            'GET',
            f'/instance/connectionState/{urllib.parse.quote(instance_name)}',
        )
    except Exception as exc:
        return {
            'configured': True,
            'connected': False,
            'state': 'error',
            'instance_name': instance_name,
            'error': f'No se pudo conectar con Evolution API: {exc}',
        }

    if status_code == 404:
        return {
            'configured': True,
            'connected': False,
            'state': 'not_created',
            'instance_name': instance_name,
            'error': '',
        }

    if status_code >= 400:
        return {
            'configured': True,
            'connected': False,
            'state': 'error',
            'instance_name': instance_name,
            'error': str(data.get('message') or data),
        }

    state = (
        (data.get('instance') or {}).get('state')
        or data.get('state')
        or 'close'
    )
    return {
        'configured': True,
        'connected': state == 'open',
        'state': state,
        'instance_name': instance_name,
        'error': '',
    }


def solicitar_qr_instancia():
    instance_name = getattr(settings, 'EVOLUTION_INSTANCE_NAME', 'linea102')
    if not evolution_configurado():
        return {'error': 'Evolution API no esta configurada.'}

    estado = obtener_estado_instancia()
    if estado.get('connected'):
        _configurar_webhook_instancia(instance_name)
        return {'connected': True, 'state': 'open', 'qr_base64': ''}

    try:
        if estado.get('state') == 'not_created':
            create_payload = {
                'instanceName': instance_name,
                'integration': 'WHATSAPP-BAILEYS',
                'qrcode': True,
            }
            target_url = _webhook_target_url()
            if target_url:
                create_payload['webhook'] = {
                    'url': target_url,
                    'byEvents': False,
                    'base64': False,
                    'events': ['CALL', 'MESSAGES_UPSERT', 'CONNECTION_UPDATE'],
                }
            status_code, data = _evo_request('POST', '/instance/create', payload=create_payload)
            qr_data = (data.get('qrcode') or {}).get('base64') or data.get('base64') or ''
            if status_code < 400 and qr_data:
                return {'connected': False, 'state': 'connecting', 'qr_base64': qr_data}

        _configurar_webhook_instancia(instance_name)
        status_code, data = _evo_request(
            'GET',
            f'/instance/connect/{urllib.parse.quote(instance_name)}',
        )
        if status_code >= 400:
            return {'error': str(data.get('message') or data)}

        qr_data = data.get('base64') or (data.get('qrcode') or {}).get('base64') or ''
        return {
            'connected': False,
            'state': 'connecting',
            'qr_base64': qr_data,
            'pairing_code': data.get('pairingCode') or '',
        }
    except Exception as exc:
        return {'error': f'Error al solicitar QR: {exc}'}


def desconectar_instancia():
    instance_name = getattr(settings, 'EVOLUTION_INSTANCE_NAME', 'linea102')
    if not evolution_configurado():
        return {'error': 'Evolution API no esta configurada.'}
    try:
        status_code, data = _evo_request(
            'DELETE',
            f'/instance/logout/{urllib.parse.quote(instance_name)}',
        )
        if status_code >= 400 and status_code != 404:
            return {'error': str(data.get('message') or data)}
        return {'ok': True}
    except Exception as exc:
        return {'error': str(exc)}


def _limpiar_telefono(jid):
    value = str(jid or '').strip()
    if '@' in value:
        value = value.split('@', 1)[0]
    if ':' in value:
        value = value.split(':', 1)[0]
    return value[:60]


def _parse_timestamp(ts_value):
    try:
        ts = int(ts_value)
        if ts > 10_000_000_000:
            ts = ts // 1000
        return datetime.fromtimestamp(ts, tz=dt_timezone.utc)
    except (TypeError, ValueError, OSError):
        return timezone.now()


def _detectar_tipo_mensaje(message_dict):
    if not isinstance(message_dict, dict):
        return EventoWhatsApp.Tipo.OTRO
    if 'audioMessage' in message_dict or 'pttMessage' in message_dict:
        return EventoWhatsApp.Tipo.AUDIO
    if 'imageMessage' in message_dict:
        return EventoWhatsApp.Tipo.IMAGEN
    if 'documentMessage' in message_dict or 'documentWithCaptionMessage' in message_dict:
        return EventoWhatsApp.Tipo.DOCUMENTO
    if (
        'conversation' in message_dict
        or 'extendedTextMessage' in message_dict
        or 'ephemeralMessage' in message_dict
    ):
        return EventoWhatsApp.Tipo.MENSAJE
    return EventoWhatsApp.Tipo.OTRO


def procesar_webhook_evolution(payload):
    """Guarda solo metadatos (sin contenido de chat) de llamadas y mensajes de WhatsApp."""
    if not isinstance(payload, dict):
        return {'guardados': 0}

    event = str(payload.get('event') or '').strip().lower()
    data = payload.get('data')
    if not data:
        return {'guardados': 0}

    guardados = 0

    if event in {'call', 'call.upsert'}:
        items = data if isinstance(data, list) else [data]
        status_map = {
            'accept': EventoWhatsApp.Estado.ATENDIDA,
            'reject': EventoWhatsApp.Estado.RECHAZADA,
            'timeout': EventoWhatsApp.Estado.PERDIDA,
            'missed': EventoWhatsApp.Estado.PERDIDA,
            'offer': EventoWhatsApp.Estado.RECIBIDA,
            'ringing': EventoWhatsApp.Estado.RECIBIDA,
        }
        for item in items:
            if not isinstance(item, dict):
                continue
            call_id = str(item.get('id') or item.get('callId') or '').strip()
            if not call_id:
                continue
            raw_status = str(item.get('status') or 'offer').strip().lower()
            estado = status_map.get(raw_status, EventoWhatsApp.Estado.RECIBIDA)
            telefono = _limpiar_telefono(item.get('from') or item.get('chatId') or '')
            es_video = bool(item.get('isVideo'))
            fecha_hora = _parse_timestamp(item.get('date') or item.get('timestamp'))

            obj, created = EventoWhatsApp.objects.get_or_create(
                id_evento=f'call:{call_id}',
                defaults={
                    'tipo': EventoWhatsApp.Tipo.LLAMADA,
                    'direccion': EventoWhatsApp.Direccion.ENTRANTE,
                    'telefono': telefono,
                    'estado': estado,
                    'es_video': es_video,
                    'fecha_hora': fecha_hora,
                },
            )
            if created:
                guardados += 1
            elif raw_status in {'accept', 'reject', 'timeout', 'missed'} and obj.estado != estado:
                obj.estado = estado
                obj.save(update_fields=['estado'])
        return {'guardados': guardados}

    if event in {'messages.upsert', 'messages_upsert'}:
        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            key = item.get('key') or {}
            msg_id = str(key.get('id') or '').strip()
            remote_jid = str(key.get('remoteJid') or '').strip()
            if not msg_id or remote_jid.endswith('@g.us') or remote_jid == 'status@broadcast':
                continue
            from_me = bool(key.get('fromMe'))
            telefono = _limpiar_telefono(remote_jid)
            tipo = _detectar_tipo_mensaje(item.get('message') or {})
            direccion = (
                EventoWhatsApp.Direccion.SALIENTE
                if from_me
                else EventoWhatsApp.Direccion.ENTRANTE
            )
            estado = (
                EventoWhatsApp.Estado.ENVIADO
                if from_me
                else EventoWhatsApp.Estado.RECIBIDA
            )
            fecha_hora = _parse_timestamp(item.get('messageTimestamp'))

            _, created = EventoWhatsApp.objects.get_or_create(
                id_evento=f'msg:{msg_id}',
                defaults={
                    'tipo': tipo,
                    'direccion': direccion,
                    'telefono': telefono,
                    'estado': estado,
                    'es_video': False,
                    'fecha_hora': fecha_hora,
                },
            )
            if created:
                guardados += 1
        return {'guardados': guardados}

    return {'guardados': 0}
