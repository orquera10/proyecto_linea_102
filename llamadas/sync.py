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

            sync_log.estado = SincronizacionNAS.Estado.OK
            sync_log.archivos_procesados = archivos
            sync_log.registros_creados = creados
            sync_log.registros_duplicados = duplicados
            sync_log.errores = len(errores_lista)
            resumen = f'Fuente: {fuente_desc}. Ventana: {"completa" if cutoff_date is None else f"desde {cutoff_date}"}.'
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
