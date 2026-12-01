import calendar
from datetime import date, datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone

from .models import Guardia


def fecha_y_turno_para_dt(dt):
    """Mapea un datetime (aware o naive) a (fecha_operativa, codigo_turno)."""
    if dt is None:
        return None, None
    local_dt = timezone.localtime(dt) if timezone.is_aware(dt) else dt
    hour = local_dt.hour
    fecha = local_dt.date()

    if 7 <= hour < 13:
        return fecha, Guardia.Turno.T07_13
    if 13 <= hour < 19:
        return fecha, Guardia.Turno.T13_19
    if hour >= 19:
        return fecha, Guardia.Turno.T19_01
    if hour < 1:
        return fecha - timedelta(days=1), Guardia.Turno.T19_01
    return fecha - timedelta(days=1), Guardia.Turno.T01_07


def obtener_mapa_guardias(registros):
    """Carga en bloque las guardias de los registros dados: {(fecha, turno): {'texto': ..., 'operadores': [...], 'turno_label': ...}}."""
    fechas = set()
    for reg in registros:
        fecha, _turno = fecha_y_turno_para_dt(reg.inicio)
        if fecha:
            fechas.add(fecha)

    if not fechas:
        return {}

    mapa = {}
    guardias = (
        Guardia.objects.filter(fecha__in=fechas)
        .prefetch_related('operadores')
        .order_by('fecha', 'turno')
    )
    for g in guardias:
        ops = [
            {
                'id': op.id,
                'nombre_corto': op.nombre_corto,
                'apellido': op.apellido,
                'nombre': op.nombre,
                'cuil': op.cuil or '-',
                'email': op.email or '-',
                'turno': g.get_turno_display(),
                'fecha': f'{g.fecha:%d/%m/%Y}',
            }
            for op in g.operadores.all()
            if op.activo
        ]
        if ops:
            mapa[(g.fecha, g.turno)] = {
                'texto': ' / '.join(op['nombre_corto'] for op in ops),
                'operadores': ops,
                'turno_label': g.get_turno_display(),
            }
    return mapa


def operador_para_registro(registro, mapa_guardias):
    """Devuelve el dict de guardia {'texto', 'operadores', 'turno_label'} si existe, o None."""
    fecha, turno = fecha_y_turno_para_dt(registro.inicio)
    if not fecha or not turno:
        return None
    return mapa_guardias.get((fecha, turno))


def rango_horario_guardia(fecha, turno):
    """Convierte (fecha_operativa, turno) al intervalo [inicio_dt, fin_dt) en zona local."""
    tz = timezone.get_current_timezone()
    if turno == Guardia.Turno.T07_13:
        start = datetime.combine(fecha, time(7, 0))
        end = datetime.combine(fecha, time(13, 0))
    elif turno == Guardia.Turno.T13_19:
        start = datetime.combine(fecha, time(13, 0))
        end = datetime.combine(fecha, time(19, 0))
    elif turno == Guardia.Turno.T19_01:
        start = datetime.combine(fecha, time(19, 0))
        end = datetime.combine(fecha + timedelta(days=1), time(1, 0))
    else:
        start = datetime.combine(fecha + timedelta(days=1), time(1, 0))
        end = datetime.combine(fecha + timedelta(days=1), time(7, 0))
    return timezone.make_aware(start, tz), timezone.make_aware(end, tz)


def filtrar_queryset_por_operador(queryset, operador, year=None, month=None, day=None, extensiones=None):
    """Filtra RegistroLlamada a los intervalos cubiertos por el operador y devuelve (qs, guardias_cubiertas)."""
    guardias_periodo = Guardia.objects.filter(operadores=operador)
    if year:
        guardias_periodo = guardias_periodo.filter(fecha__year=year)
    if month:
        guardias_periodo = guardias_periodo.filter(fecha__month=month)
    if day:
        guardias_periodo = guardias_periodo.filter(fecha__day=day)
    guardias_cubiertas = guardias_periodo.count()

    # Para cubrir madrugadas (00:00-06:59) del primer dia del filtro, incluimos tambien el dia previo
    guardias_rango = Guardia.objects.filter(operadores=operador)
    if year and month and day:
        d = date(year, month, min(day, calendar.monthrange(year, month)[1]))
        guardias_rango = guardias_rango.filter(fecha__gte=d - timedelta(days=1), fecha__lte=d)
    elif year and month:
        first_d = date(year, month, 1)
        last_d = date(year, month, calendar.monthrange(year, month)[1])
        guardias_rango = guardias_rango.filter(fecha__gte=first_d - timedelta(days=1), fecha__lte=last_d)
    elif year:
        first_d = date(year, 1, 1)
        last_d = date(year, 12, 31)
        guardias_rango = guardias_rango.filter(fecha__gte=first_d - timedelta(days=1), fecha__lte=last_d)

    intervalos = sorted(
        rango_horario_guardia(f, t)
        for f, t in guardias_rango.values_list('fecha', 'turno')
    )
    if not intervalos:
        return queryset.none(), guardias_cubiertas

    # Fusionar intervalos contiguos para una consulta SQL mas compacta
    fusionados = [list(intervalos[0])]
    for start, end in intervalos[1:]:
        if start <= fusionados[-1][1]:
            if end > fusionados[-1][1]:
                fusionados[-1][1] = end
        else:
            fusionados.append([start, end])

    cond = Q()
    for start, end in fusionados:
        cond |= Q(inicio__gte=start, inicio__lt=end)

    if extensiones:
        queryset = queryset.filter(numero_destino__in=extensiones)
    return queryset.filter(cond), guardias_cubiertas
