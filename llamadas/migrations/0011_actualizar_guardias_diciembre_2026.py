from datetime import date

from django.db import migrations


ACTUALIZACIONES = [
    (date(2026, 12, 10), '19_01', ['RODRIGO']),
    (date(2026, 12, 10), '01_07', ['IVANA']),
    (date(2026, 12, 11), '19_01', ['AGUSTIN']),
    (date(2026, 12, 11), '01_07', ['AGUSTIN']),
]


def actualizar_guardias(apps, schema_editor):
    Operador = apps.get_model('llamadas', 'Operador')
    Guardia = apps.get_model('llamadas', 'Guardia')

    ops_map = {op.nombre_corto: op for op in Operador.objects.all()}
    for fecha, turno, cortos in ACTUALIZACIONES:
        ops = [ops_map[c] for c in cortos if c in ops_map]
        if not ops:
            continue
        guardia, _ = Guardia.objects.get_or_create(fecha=fecha, turno=turno)
        guardia.operadores.set(ops)


def revertir_guardias(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('llamadas', '0010_cargar_guardias_diciembre_2026'),
    ]

    operations = [
        migrations.RunPython(actualizar_guardias, revertir_guardias),
    ]
