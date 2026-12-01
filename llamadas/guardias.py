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
