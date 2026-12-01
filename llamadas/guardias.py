from datetime import timedelta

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
    """Carga en bloque las guardias de los registros dados: {(fecha, turno): 'OP1 / OP2'}."""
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
        nombres = [op.nombre_corto for op in g.operadores.all() if op.activo]
        if nombres:
            mapa[(g.fecha, g.turno)] = ' / '.join(nombres)
    return mapa


def operador_para_registro(registro, mapa_guardias):
    """Devuelve el nombre del operador de guardia si existe para esa fecha/turno, o None."""
    fecha, turno = fecha_y_turno_para_dt(registro.inicio)
    if not fecha or not turno:
        return None
    return mapa_guardias.get((fecha, turno))
