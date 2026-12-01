import csv
import io
import os
import posixpath
import re
from contextlib import contextmanager
from datetime import datetime, timedelta

from django.conf import settings
from django.db import connection
from django.utils import timezone

from .models import RegistroLlamada, SincronizacionNAS

DATE_DIR_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
MONTH_DIR_RE = re.compile(r'^\d{4}-\d{2}$')
AUDIO_FILE_RE = re.compile(r'^auto-(\d+)-([^-]+)-([^.]+)\.wav$', re.IGNORECASE)
ADVISORY_LOCK_KEY = 102102

REQUIRED_COLUMN_GROUPS = [
    ('Start Time', 'Tiempo de inicio'),
    ('Disposition', 'Estado de la llamada'),
    ('Unique ID', 'ID unico', 'ID único', 'ID Ãºnico'),
]


def csv_value(row, *names):
    for name in names:
        if name in row:
            return (row.get(name) or '').strip()
    return ''


def csv_has_column(headers, *names):
    return any(name in headers for name in names)


def parse_int(value):
    try:
        return int(float(str(value or '0').strip()))
    except ValueError:
        return 0


def parse_datetime(value):
    value = str(value or '').strip()
    if not value:
        return None
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S'):
        try:
            return timezone.make_aware(datetime.strptime(value, fmt))
        except ValueError:
            continue
    return None


def normalize_status(value):
    status = str(value or '').strip().upper()
    valid_statuses = {choice[0] for choice in RegistroLlamada.Estado.choices}
    return status if status in valid_statuses else ''


def importar_csv_desde_texto(contenido):
    """Importa un archivo CSV de CDR (encabezados en ingles o espanol) de forma idempotente."""
    archivo = io.StringIO(contenido)
    muestra = archivo.read(4096)
    archivo.seek(0)
    try:
        dialect = csv.Sniffer().sniff(muestra, delimiters=',;')
    except csv.Error:
        dialect = csv.excel

    reader = csv.DictReader(archivo, dialect=dialect)
    headers = set(reader.fieldnames or [])

    resultado = {
        'procesados': 0,
        'creados': 0,
        'duplicados': 0,
        'errores': [],
        'estadisticas': {
            'contestadas': 0,
            'no_contestadas': 0,
            'fallidas': 0,
            'ocupadas': 0,
        },
        'faltantes': [],
        'vacio': False,
    }

    if not headers:
        resultado['vacio'] = True
        resultado['errores'].append('No se encontraron encabezados en el archivo.')
        return resultado

    faltantes = [
        ' / '.join(names)
        for names in REQUIRED_COLUMN_GROUPS
        if not csv_has_column(headers, *names)
    ]
    if faltantes:
        resultado['faltantes'] = faltantes
        resultado['errores'] = [f'Falta la columna: {columna}.' for columna in faltantes]
        return resultado

    candidatos = {}
    for numero_fila, row in enumerate(reader, start=2):
        resultado['procesados'] += 1
        status = normalize_status(csv_value(row, 'Disposition', 'Estado de la llamada'))
        inicio = parse_datetime(csv_value(row, 'Start Time', 'Tiempo de inicio'))
        id_unico = csv_value(row, 'Unique ID', 'ID unico', 'ID único', 'ID Ãºnico')

        if not id_unico:
            resultado['errores'].append(f'Fila {numero_fila}: falta ID unico.')
            continue
        if not inicio:
            resultado['errores'].append(f'Fila {numero_fila}: fecha de inicio invalida.')
            continue
        if not status:
            resultado['errores'].append(f'Fila {numero_fila}: estado de llamada invalido.')
            continue

        if id_unico in candidatos:
            resultado['duplicados'] += 1
            continue

        candidatos[id_unico] = RegistroLlamada(
            id_unico=id_unico,
            numero_origen=csv_value(row, 'Caller Number', 'Numero de llamadas', 'Número de llamadas'),
            numero_destino=csv_value(row, 'Callee Number', 'Numero de destinatario'),
            nombre_llamante=csv_value(row, 'Caller Name', 'Nombre del llamante'),
            respondido_por=csv_value(row, 'Answered by', 'Respondido Por'),
            linea_origen=csv_value(row, 'Source Trunk Name', 'Nombre de origen de la troncal'),
            tipo_registro=csv_value(row, 'Log Userfield', 'Campo de usuario de registro'),
            estado=status,
            inicio=inicio,
            respondida=parse_datetime(csv_value(row, 'Answer Time', 'Hora de respondida')),
            finalizacion=parse_datetime(
                csv_value(row, 'End Time', 'Hora de finalizacion', 'Hora de finalización')
            ),
            duracion_segundos=parse_int(
                csv_value(row, 'Call Time', 'Duracion de la llamada', 'Duración de la llamada')
            ),
            conversacion_segundos=parse_int(
                csv_value(row, 'Talk Time', 'Tiempo de Conversacion', 'Tiempo de Conversación')
            ),
        )

    if not candidatos:
        return resultado

    ids = list(candidatos.keys())
    existentes = set()
    chunk_size = 500
    for i in range(0, len(ids), chunk_size):
        chunk = ids[i : i + chunk_size]
        existentes.update(
            RegistroLlamada.objects.filter(id_unico__in=chunk).values_list('id_unico', flat=True)
        )

    nuevos = [obj for uid, obj in candidatos.items() if uid not in existentes]
    resultado['duplicados'] += len(candidatos) - len(nuevos)

    if nuevos:
        RegistroLlamada.objects.bulk_create(nuevos, batch_size=500, ignore_conflicts=True)
        resultado['creados'] = len(nuevos)
        for obj in nuevos:
            if obj.estado == RegistroLlamada.Estado.ANSWERED:
                resultado['estadisticas']['contestadas'] += 1
            elif obj.estado == RegistroLlamada.Estado.NO_ANSWER:
                resultado['estadisticas']['no_contestadas'] += 1
            elif obj.estado == RegistroLlamada.Estado.FAILED:
                resultado['estadisticas']['fallidas'] += 1
            elif obj.estado == RegistroLlamada.Estado.BUSY:
                resultado['estadisticas']['ocupadas'] += 1

    return resultado


def _debe_incluir_carpeta(nombre_carpeta, cutoff_date):
    if cutoff_date is None:
        return True
    if not DATE_DIR_RE.match(nombre_carpeta):
        return True
    try:
        fecha = datetime.strptime(nombre_carpeta, '%Y-%m-%d').date()
    except ValueError:
        return True
    return fecha >= cutoff_date


def _iterar_csvs_locales(base_dir, cutoff_date):
    if not os.path.isdir(base_dir):
        raise FileNotFoundError(f'No existe la carpeta local de CDR: {base_dir}')

    for entry in sorted(os.listdir(base_dir)):
        full_entry = os.path.join(base_dir, entry)
        if os.path.isfile(full_entry) and entry.lower().endswith('.csv'):
            with open(full_entry, 'r', encoding='utf-8-sig', errors='replace') as fh:
                yield entry, fh.read()
        elif os.path.isdir(full_entry) and _debe_incluir_carpeta(entry, cutoff_date):
            for root, _dirs, files in os.walk(full_entry):
                for fname in sorted(files):
                    if fname.lower().endswith('.csv'):
                        fpath = os.path.join(root, fname)
                        rel = os.path.relpath(fpath, base_dir)
                        with open(fpath, 'r', encoding='utf-8-sig', errors='replace') as fh:
                            yield rel, fh.read()


def _iterar_csvs_sftp(host, port, user, password, remote_dir, cutoff_date):
    import paramiko

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(
        hostname=host,
        port=port,
        username=user,
        password=password,
        timeout=15,
        banner_timeout=15,
    )
    try:
        sftp = ssh.open_sftp()
        try:
            entries = sorted(sftp.listdir(remote_dir))
            for entry in entries:
                if entry.lower().endswith('.csv'):
                    rpath = posixpath.join(remote_dir, entry)
                    with sftp.open(rpath, 'rb') as fh:
                        yield entry, fh.read().decode('utf-8-sig', errors='replace')
                    continue

                if not _debe_incluir_carpeta(entry, cutoff_date):
                    continue

                day_dir = posixpath.join(remote_dir, entry)
                cdr_dir = posixpath.join(day_dir, 'cdr')
                try:
                    cdr_files = sorted(sftp.listdir(cdr_dir))
                except OSError:
                    continue

                for fname in cdr_files:
                    if fname.lower().endswith('.csv'):
                        rpath = posixpath.join(cdr_dir, fname)
                        with sftp.open(rpath, 'rb') as fh:
                            yield f'{entry}/cdr/{fname}', fh.read().decode('utf-8-sig', errors='replace')
        finally:
            sftp.close()
    finally:
        ssh.close()


@contextmanager
def _sync_lock():
    if connection.vendor != 'postgresql':
        yield True
        return

    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_try_advisory_lock(%s)', [ADVISORY_LOCK_KEY])
        acquired = cursor.fetchone()[0]
    try:
        yield acquired
    finally:
        if acquired:
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_advisory_unlock(%s)', [ADVISORY_LOCK_KEY])


def nas_configurado():
    return bool(
        getattr(settings, 'NAS_CDR_LOCAL_PATH', '')
        or (getattr(settings, 'NAS_SFTP_HOST', '') and getattr(settings, 'NAS_SFTP_CDR_PATH', ''))
    )


def nas_audio_configurado():
    return bool(
        getattr(settings, 'NAS_AUDIO_LOCAL_PATH', '')
        or (getattr(settings, 'NAS_SFTP_HOST', '') and getattr(settings, 'NAS_SFTP_AUDIO_PATH', ''))
    )


def _meses_incluidos(cutoff_date):
    if cutoff_date is None:
        return None
    today = timezone.localdate()
    meses = set()
    cur = cutoff_date.replace(day=1)
    end = today.replace(day=1)
    while cur <= end:
        meses.add(cur.strftime('%Y-%m'))
        if cur.month == 12:
            cur = cur.replace(year=cur.year + 1, month=1)
        else:
            cur = cur.replace(month=cur.month + 1)
    return meses


def _listar_audios_locales(base_dir, allowed_months):
    if not os.path.isdir(base_dir):
        return {}
    por_mes = {}
    for top in sorted(os.listdir(base_dir)):
        if not top.startswith('PBX_Recordings_'):
            continue
        top_path = os.path.join(base_dir, top)
        if not os.path.isdir(top_path):
            continue
        for ym in sorted(os.listdir(top_path)):
            if not MONTH_DIR_RE.match(ym):
                continue
            if allowed_months is not None and ym not in allowed_months:
                continue
            ym_path = os.path.join(top_path, ym)
            if not os.path.isdir(ym_path):
                continue
            for fname in sorted(os.listdir(ym_path)):
                if AUDIO_FILE_RE.match(fname):
                    por_mes.setdefault(ym, []).append(f'{top}/{ym}/{fname}')
    return por_mes


def _listar_audios_sftp(host, port, user, password, remote_dir, allowed_months):
    import paramiko

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(
        hostname=host,
        port=port,
        username=user,
        password=password,
        timeout=15,
        banner_timeout=15,
    )
    por_mes = {}
    try:
        sftp = ssh.open_sftp()
        try:
            for top in sorted(sftp.listdir(remote_dir)):
                if not top.startswith('PBX_Recordings_'):
                    continue
                top_path = posixpath.join(remote_dir, top)
                try:
                    ym_entries = sorted(sftp.listdir(top_path))
                except OSError:
                    continue
                for ym in ym_entries:
                    if not MONTH_DIR_RE.match(ym):
                        continue
                    if allowed_months is not None and ym not in allowed_months:
                        continue
                    ym_path = posixpath.join(top_path, ym)
                    try:
                        files = sorted(sftp.listdir(ym_path))
                    except OSError:
                        continue
                    for fname in files:
                        if AUDIO_FILE_RE.match(fname):
                            por_mes.setdefault(ym, []).append(f'{top}/{ym}/{fname}')
        finally:
            sftp.close()
    finally:
        ssh.close()
    return por_mes


def sincronizar_audios_nas(full=False, lookback_days=None):
    """Vincula archivos .wav del NAS con RegistroLlamada por fecha/hora y numero de origen."""
    if not nas_audio_configurado():
        return 0

    days = lookback_days if lookback_days is not None else getattr(settings, 'NAS_SYNC_LOOKBACK_DAYS', 7)
    cutoff_date = None if full or days <= 0 else (timezone.localdate() - timedelta(days=days))
    allowed_months = _meses_incluidos(cutoff_date)

    local_path = getattr(settings, 'NAS_AUDIO_LOCAL_PATH', '')
    if local_path:
        por_mes = _listar_audios_locales(local_path, allowed_months)
    else:
        por_mes = _listar_audios_sftp(
            host=settings.NAS_SFTP_HOST,
            port=settings.NAS_SFTP_PORT,
            user=settings.NAS_SFTP_USER,
            password=settings.NAS_SFTP_PASSWORD,
            remote_dir=settings.NAS_SFTP_AUDIO_PATH,
            allowed_months=allowed_months,
        )

    total_vinculados = 0
    for ym, rel_paths in sorted(por_mes.items()):
        year_int, month_int = map(int, ym.split('-'))
        registros = list(
            RegistroLlamada.objects.filter(
                inicio__year=year_int,
                inicio__month=month_int,
                archivo_audio='',
            ).only('id', 'numero_origen', 'numero_destino', 'inicio', 'finalizacion', 'archivo_audio')
        )
        if not registros:
            continue

        por_origen = {}
        for reg in registros:
            src = (reg.numero_origen or '').strip().upper()
            if src:
                por_origen.setdefault(src, []).append(reg)

        actualizados = []
        usados = set()
        for rel_path in rel_paths:
            fname = posixpath.basename(rel_path)
            match = AUDIO_FILE_RE.match(fname)
            if not match:
                continue
            ts = int(match.group(1))
            src = match.group(2).strip().upper()
            dst = match.group(3).strip().upper()

            candidatos = por_origen.get(src)
            if not candidatos:
                continue

            mejor = None
            mejor_diff = None
            for reg in candidatos:
                if reg.id in usados:
                    continue
                start_ts = int(reg.inicio.timestamp())
                end_ts = int(reg.finalizacion.timestamp()) if reg.finalizacion else (start_ts + 120)
                if not (start_ts - 15 <= ts <= max(end_ts, start_ts + 120) + 15):
                    continue
                diff = abs(ts - start_ts)
                if reg.numero_destino and dst and reg.numero_destino.strip().upper() != dst:
                    diff += 30
                if mejor is None or diff < mejor_diff:
                    mejor = reg
                    mejor_diff = diff

            if mejor is not None:
                mejor.archivo_audio = rel_path
                actualizados.append(mejor)
                usados.add(mejor.id)

        if actualizados:
            RegistroLlamada.objects.bulk_update(actualizados, ['archivo_audio'], batch_size=500)
            total_vinculados += len(actualizados)

    return total_vinculados


def abrir_audio_nas(rel_path):
    """Abre un archivo .wav desde el NAS (local o SFTP) y devuelve (size, handle, closer)."""
    rel_clean = posixpath.normpath(rel_path.replace('\\', '/')).lstrip('/')
    if not rel_clean or rel_clean.startswith('..') or '/../' in f'/{rel_clean}/':
        raise ValueError('Ruta de audio invalida.')
    if not rel_clean.lower().endswith('.wav'):
        raise ValueError('Formato de audio no permitido.')

    local_root = getattr(settings, 'NAS_AUDIO_LOCAL_PATH', '')
    if local_root:
        full_path = os.path.abspath(os.path.join(local_root, *rel_clean.split('/')))
        root_abs = os.path.abspath(local_root)
        if not full_path.startswith(root_abs + os.sep):
            raise ValueError('Ruta fuera del directorio de audios.')
        size = os.path.getsize(full_path)
        fh = open(full_path, 'rb')
        return size, fh, fh.close

    if not (getattr(settings, 'NAS_SFTP_HOST', '') and getattr(settings, 'NAS_SFTP_AUDIO_PATH', '')):
        raise FileNotFoundError('Origen de audios NAS no configurado.')

    import paramiko

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(
        hostname=settings.NAS_SFTP_HOST,
        port=settings.NAS_SFTP_PORT,
        username=settings.NAS_SFTP_USER,
        password=settings.NAS_SFTP_PASSWORD,
        timeout=15,
        banner_timeout=15,
    )
    sftp = ssh.open_sftp()
    remote_path = posixpath.join(settings.NAS_SFTP_AUDIO_PATH, rel_clean)
    try:
        stat = sftp.stat(remote_path)
        fh = sftp.open(remote_path, 'rb')
    except Exception:
        sftp.close()
        ssh.close()
        raise

    def closer():
        try:
            fh.close()
        finally:
            try:
                sftp.close()
            finally:
                ssh.close()

    return stat.st_size, fh, closer


def sincronizar_desde_nas(full=False, lookback_days=None, origen='automatica'):
    if not nas_configurado():
        raise RuntimeError('No hay origen NAS configurado (NAS_CDR_LOCAL_PATH o NAS_SFTP_HOST/NAS_SFTP_CDR_PATH).')

    with _sync_lock() as acquired:
        if not acquired:
            return None

        sync_log = SincronizacionNAS.objects.create(origen=origen)
        days = lookback_days if lookback_days is not None else getattr(settings, 'NAS_SYNC_LOOKBACK_DAYS', 7)
        cutoff_date = None if full or days <= 0 else (timezone.localdate() - timedelta(days=days))

        archivos = 0
        creados = 0
        duplicados = 0
        errores_lista = []

        try:
            local_path = getattr(settings, 'NAS_CDR_LOCAL_PATH', '')
            if local_path:
                fuente = _iterar_csvs_locales(local_path, cutoff_date)
                fuente_desc = f'local:{local_path}'
            else:
                fuente = _iterar_csvs_sftp(
                    host=settings.NAS_SFTP_HOST,
                    port=settings.NAS_SFTP_PORT,
                    user=settings.NAS_SFTP_USER,
                    password=settings.NAS_SFTP_PASSWORD,
                    remote_dir=settings.NAS_SFTP_CDR_PATH,
                    cutoff_date=cutoff_date,
                )
                fuente_desc = f'sftp://{settings.NAS_SFTP_HOST}{settings.NAS_SFTP_CDR_PATH}'

            for nombre_archivo, contenido in fuente:
                archivos += 1
                res = importar_csv_desde_texto(contenido)
                creados += res['creados']
                duplicados += res['duplicados']
                if res['errores']:
                    errores_lista.extend(f'{nombre_archivo}: {e}' for e in res['errores'][:5])

            audios_vinculados = 0
            if nas_audio_configurado():
                audios_vinculados = sincronizar_audios_nas(full=full, lookback_days=lookback_days)

            sync_log.estado = SincronizacionNAS.Estado.OK
            sync_log.archivos_procesados = archivos
            sync_log.registros_creados = creados
            sync_log.registros_duplicados = duplicados
            sync_log.errores = len(errores_lista)
            resumen = (
                f'Fuente: {fuente_desc}. '
                f'Ventana: {"completa" if cutoff_date is None else f"desde {cutoff_date}"}. '
                f'Audios vinculados: {audios_vinculados}.'
            )
            if errores_lista:
                resumen += '\n' + '\n'.join(errores_lista[:20])
            sync_log.detalle = resumen
        except Exception as exc:
            sync_log.estado = SincronizacionNAS.Estado.ERROR
            sync_log.archivos_procesados = archivos
            sync_log.registros_creados = creados
            sync_log.registros_duplicados = duplicados
            sync_log.errores = len(errores_lista) + 1
            sync_log.detalle = str(exc)
            raise
        finally:
            sync_log.finalizada = timezone.now()
            sync_log.save()

        return sync_log
