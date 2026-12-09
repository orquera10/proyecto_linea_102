from datetime import date

from django.db import migrations


GUARDIAS_DIC_2026 = [
    # Semana 1: 07/12/2026 - 13/12/2026
    (date(2026, 12, 7), '07_13', ['PAOLA']),
    (date(2026, 12, 7), '13_19', ['PAOLA']),
    (date(2026, 12, 7), '19_01', ['SOFIA']),
    (date(2026, 12, 7), '01_07', ['SOFIA']),
    (date(2026, 12, 8), '07_13', ['ARI']),
    (date(2026, 12, 8), '13_19', ['ARI']),
    (date(2026, 12, 8), '19_01', ['IVANA']),
    (date(2026, 12, 8), '01_07', ['IVANA']),
    (date(2026, 12, 9), '07_13', ['PAOLA', 'AGUSTIN']),
    (date(2026, 12, 9), '13_19', ['PAOLA', 'AGUSTIN']),
    (date(2026, 12, 9), '19_01', ['RODRIGO']),
    (date(2026, 12, 9), '01_07', ['IVANA']),
    (date(2026, 12, 10), '07_13', ['ARI', 'DAIANA']),
    (date(2026, 12, 10), '13_19', ['ARI', 'DAIANA']),
    (date(2026, 12, 10), '19_01', ['AGUSTIN']),
    (date(2026, 12, 10), '01_07', ['AGUSTIN']),
    (date(2026, 12, 11), '07_13', ['SOFIA']),
    (date(2026, 12, 11), '13_19', ['SOFIA']),
    (date(2026, 12, 11), '19_01', ['RODRIGO']),
    (date(2026, 12, 11), '01_07', ['IVANA']),
    (date(2026, 12, 12), '07_13', ['LUCIANA']),
    (date(2026, 12, 12), '13_19', ['LUCIANA']),
    (date(2026, 12, 12), '19_01', ['LUCIANA']),
    (date(2026, 12, 12), '01_07', ['LUCIANA']),
    (date(2026, 12, 13), '07_13', ['DAIANA']),
    (date(2026, 12, 13), '13_19', ['DAIANA']),
    (date(2026, 12, 13), '19_01', ['RODRIGO']),
    (date(2026, 12, 13), '01_07', ['RODRIGO']),
    # Semana 2: 14/12/2026 - 20/12/2026
    (date(2026, 12, 14), '07_13', ['AGUSTIN']),
    (date(2026, 12, 14), '13_19', ['AGUSTIN', 'IVANA']),
    (date(2026, 12, 14), '19_01', ['RODRIGO']),
    (date(2026, 12, 14), '01_07', ['IVANA']),
    (date(2026, 12, 15), '07_13', ['ARI']),
    (date(2026, 12, 15), '13_19', ['ARI']),
    (date(2026, 12, 15), '19_01', ['RODRIGO']),
    (date(2026, 12, 15), '01_07', ['IVANA']),
    (date(2026, 12, 16), '07_13', ['DAIANA', 'PAOLA']),
    (date(2026, 12, 16), '13_19', ['DAIANA', 'PAOLA']),
    (date(2026, 12, 16), '19_01', ['LUCIANA']),
    (date(2026, 12, 16), '01_07', ['LUCIANA']),
    (date(2026, 12, 17), '07_13', ['AGUSTIN']),
    (date(2026, 12, 17), '13_19', ['AGUSTIN']),
    (date(2026, 12, 17), '19_01', ['SOFIA']),
    (date(2026, 12, 17), '01_07', ['IVANA']),
    (date(2026, 12, 18), '07_13', ['DAIANA']),
    (date(2026, 12, 18), '13_19', ['DAIANA']),
    (date(2026, 12, 18), '19_01', ['LUCIANA']),
    (date(2026, 12, 18), '01_07', ['LUCIANA']),
    (date(2026, 12, 19), '07_13', ['SOFIA']),
    (date(2026, 12, 19), '13_19', ['SOFIA']),
    (date(2026, 12, 19), '19_01', ['ARI']),
    (date(2026, 12, 19), '01_07', ['ARI']),
    (date(2026, 12, 20), '07_13', ['PAOLA']),
    (date(2026, 12, 20), '13_19', ['PAOLA']),
    (date(2026, 12, 20), '19_01', ['RODRIGO']),
    (date(2026, 12, 20), '01_07', ['RODRIGO']),
    # Semana 3: 21/12/2026 - 27/12/2026
    (date(2026, 12, 21), '07_13', ['LUCIANA']),
    (date(2026, 12, 21), '13_19', ['LUCIANA']),
    (date(2026, 12, 21), '19_01', ['RODRIGO']),
    (date(2026, 12, 21), '01_07', ['RODRIGO']),
    (date(2026, 12, 22), '07_13', ['DAIANA', 'ARI']),
    (date(2026, 12, 22), '13_19', ['DAIANA', 'ARI']),
    (date(2026, 12, 22), '19_01', ['RODRIGO']),
    (date(2026, 12, 22), '01_07', ['RODRIGO']),
    (date(2026, 12, 23), '07_13', ['SOFIA', 'IVANA']),
    (date(2026, 12, 23), '13_19', ['SOFIA', 'IVANA']),
    (date(2026, 12, 23), '19_01', ['SOFIA']),
    (date(2026, 12, 23), '01_07', ['SOFIA']),
    (date(2026, 12, 24), '07_13', ['PAOLA']),
    (date(2026, 12, 24), '13_19', ['PAOLA']),
    (date(2026, 12, 24), '19_01', ['DAIANA']),
    (date(2026, 12, 24), '01_07', ['DAIANA']),
    (date(2026, 12, 25), '07_13', ['AGUSTIN']),
    (date(2026, 12, 25), '13_19', ['AGUSTIN']),
    (date(2026, 12, 25), '19_01', ['LUCIANA']),
    (date(2026, 12, 25), '01_07', ['LUCIANA']),
    (date(2026, 12, 26), '07_13', ['PAOLA']),
    (date(2026, 12, 26), '13_19', ['PAOLA']),
    (date(2026, 12, 26), '19_01', ['AGUSTIN']),
    (date(2026, 12, 26), '01_07', ['AGUSTIN']),
    (date(2026, 12, 27), '07_13', ['ARI']),
    (date(2026, 12, 27), '13_19', ['ARI']),
    (date(2026, 12, 27), '19_01', ['IVANA']),
    (date(2026, 12, 27), '01_07', ['IVANA']),
    # Semana 4: 28/12/2026 - 03/01/2027
    (date(2026, 12, 28), '07_13', ['PAOLA', 'AGUSTIN']),
    (date(2026, 12, 28), '13_19', ['PAOLA', 'AGUSTIN']),
    (date(2026, 12, 28), '19_01', ['RODRIGO']),
    (date(2026, 12, 28), '01_07', ['IVANA']),
    (date(2026, 12, 29), '07_13', ['PAOLA', 'AGUSTIN']),
    (date(2026, 12, 29), '13_19', ['PAOLA', 'AGUSTIN']),
    (date(2026, 12, 29), '19_01', ['ARI']),
    (date(2026, 12, 29), '01_07', ['ARI']),
    (date(2026, 12, 30), '07_13', ['DAIANA']),
    (date(2026, 12, 30), '13_19', ['DAIANA']),
    (date(2026, 12, 30), '19_01', ['LUCIANA']),
    (date(2026, 12, 30), '01_07', ['LUCIANA']),
    (date(2026, 12, 31), '07_13', ['ARI']),
    (date(2026, 12, 31), '13_19', ['ARI']),
    (date(2026, 12, 31), '19_01', ['SOFIA']),
    (date(2026, 12, 31), '01_07', ['SOFIA']),
    (date(2027, 1, 1), '07_13', ['RODRIGO']),
    (date(2027, 1, 1), '13_19', ['RODRIGO']),
    (date(2027, 1, 1), '19_01', ['IVANA']),
    (date(2027, 1, 1), '01_07', ['IVANA']),
    (date(2027, 1, 2), '07_13', ['DAIANA']),
    (date(2027, 1, 2), '13_19', ['DAIANA']),
    (date(2027, 1, 2), '19_01', ['LUCIANA']),
    (date(2027, 1, 2), '01_07', ['LUCIANA']),
    (date(2027, 1, 3), '07_13', ['SOFIA']),
    (date(2027, 1, 3), '13_19', ['SOFIA']),
    (date(2027, 1, 3), '19_01', ['RODRIGO']),
    (date(2027, 1, 3), '01_07', ['IVANA']),
]


def cargar_guardias_diciembre(apps, schema_editor):
    Operador = apps.get_model('llamadas', 'Operador')
    Guardia = apps.get_model('llamadas', 'Guardia')

    ops_map = {op.nombre_corto: op for op in Operador.objects.all()}
    for fecha, turno, cortos in GUARDIAS_DIC_2026:
        ops = [ops_map[c] for c in cortos if c in ops_map]
        if not ops:
            continue
        guardia, created = Guardia.objects.get_or_create(fecha=fecha, turno=turno)
        if created or not guardia.operadores.exists():
            guardia.operadores.set(ops)


def revertir_guardias_diciembre(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('llamadas', '0009_identidadwhatsapp'),
    ]

    operations = [
        migrations.RunPython(cargar_guardias_diciembre, revertir_guardias_diciembre),
    ]
