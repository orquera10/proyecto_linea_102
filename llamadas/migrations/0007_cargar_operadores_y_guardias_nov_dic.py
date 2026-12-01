from datetime import date

from django.db import migrations


OPERADORES = [
    ('AGUSTIN', 'BIANCO NARVAEZ', 'AGUSTIN', '20408984301', 'agusnico1998@gmail.com'),
    ('RODRIGO', 'BIONDI', 'RODRIGO SEBASTIAN', '20285372926', 'rodbiondi@gmail.com'),
    ('IVANA', 'BURGOS', 'IVANA MARIEL', '27296530765', 'ivbizkit82@gmail.com'),
    ('DAIANA', 'GASPAR', 'DAIANA CELESTE', '27377314625', 'daiananare.141620@gmail.com'),
    ('SOFIA', 'GASPAR', 'SOFIA NAHIR', '27442807375', 'sofi.gaspar.11@gmail.com'),
    ('PAOLA', 'GONZALEZ', 'PAOLA ELIZABETH', '27377306320', 'gonzalezpaolaelizabeth10@gmail.com'),
    ('LUCIANA', 'MONTIEL', 'LUCIANA', '27285434268', 'lumontial86@gmail.com'),
    ('ARI', 'TAPIA', 'ARIADNA GABRIELA', '27375324127', 'galuar1423@gmail.com'),
]

GUARDIAS_NOV_DIC = [
    # Semana 1: 02/11 - 08/11
    (date(2026, 11, 2), '07_13', ['RODRIGO']),
    (date(2026, 11, 2), '13_19', ['RODRIGO']),
    (date(2026, 11, 2), '19_01', ['ARI']),
    (date(2026, 11, 2), '01_07', ['ARI']),
    (date(2026, 11, 3), '07_13', ['DAIANA', 'PAOLA']),
    (date(2026, 11, 3), '13_19', ['DAIANA', 'PAOLA']),
    (date(2026, 11, 3), '19_01', ['RODRIGO']),
    (date(2026, 11, 3), '01_07', ['IVANA']),
    (date(2026, 11, 4), '07_13', ['AGUSTIN', 'ARI']),
    (date(2026, 11, 4), '13_19', ['AGUSTIN', 'ARI']),
    (date(2026, 11, 4), '19_01', ['LUCIANA']),
    (date(2026, 11, 4), '01_07', ['LUCIANA']),
    (date(2026, 11, 5), '07_13', ['PAOLA']),
    (date(2026, 11, 5), '13_19', ['PAOLA']),
    (date(2026, 11, 5), '19_01', ['RODRIGO']),
    (date(2026, 11, 5), '01_07', ['IVANA']),
    (date(2026, 11, 6), '07_13', ['SOFIA']),
    (date(2026, 11, 6), '13_19', ['SOFIA']),
    (date(2026, 11, 6), '19_01', ['LUCIANA']),
    (date(2026, 11, 6), '01_07', ['LUCIANA']),
    (date(2026, 11, 7), '07_13', ['DAIANA']),
    (date(2026, 11, 7), '13_19', ['DAIANA']),
    (date(2026, 11, 7), '19_01', ['AGUSTIN']),
    (date(2026, 11, 7), '01_07', ['AGUSTIN']),
    (date(2026, 11, 8), '07_13', ['SOFIA']),
    (date(2026, 11, 8), '13_19', ['SOFIA']),
    (date(2026, 11, 8), '19_01', ['IVANA']),
    (date(2026, 11, 8), '01_07', ['IVANA']),
    # Semana 2: 09/11 - 15/11
    (date(2026, 11, 9), '07_13', ['ARI']),
    (date(2026, 11, 9), '13_19', ['ARI']),
    (date(2026, 11, 9), '19_01', ['ARI']),
    (date(2026, 11, 9), '01_07', ['ARI']),
    (date(2026, 11, 10), '07_13', ['AGUSTIN']),
    (date(2026, 11, 10), '13_19', ['AGUSTIN']),
    (date(2026, 11, 10), '19_01', ['RODRIGO']),
    (date(2026, 11, 10), '01_07', ['IVANA']),
    (date(2026, 11, 11), '07_13', ['DAIANA', 'PAOLA']),
    (date(2026, 11, 11), '13_19', ['DAIANA', 'PAOLA']),
    (date(2026, 11, 11), '19_01', ['SOFIA']),
    (date(2026, 11, 11), '01_07', ['SOFIA']),
    (date(2026, 11, 12), '07_13', ['AGUSTIN']),
    (date(2026, 11, 12), '13_19', ['AGUSTIN']),
    (date(2026, 11, 12), '19_01', ['RODRIGO']),
    (date(2026, 11, 12), '01_07', ['IVANA']),
    (date(2026, 11, 13), '07_13', ['PAOLA', 'DAIANA']),
    (date(2026, 11, 13), '13_19', ['PAOLA', 'DAIANA']),
    (date(2026, 11, 13), '19_01', ['LUCIANA']),
    (date(2026, 11, 13), '01_07', ['LUCIANA']),
    (date(2026, 11, 14), '07_13', ['LUCIANA']),
    (date(2026, 11, 14), '13_19', ['LUCIANA']),
    (date(2026, 11, 14), '19_01', ['IVANA']),
    (date(2026, 11, 14), '01_07', ['IVANA']),
    (date(2026, 11, 15), '07_13', ['RODRIGO']),
    (date(2026, 11, 15), '13_19', ['RODRIGO']),
    (date(2026, 11, 15), '19_01', ['SOFIA']),
    (date(2026, 11, 15), '01_07', ['SOFIA']),
    # Semana 3: 16/11 - 22/11
    (date(2026, 11, 16), '07_13', ['AGUSTIN']),
    (date(2026, 11, 16), '13_19', ['AGUSTIN']),
    (date(2026, 11, 16), '19_01', ['RODRIGO']),
    (date(2026, 11, 16), '01_07', ['IVANA']),
    (date(2026, 11, 17), '07_13', ['DAIANA', 'PAOLA']),
    (date(2026, 11, 17), '13_19', ['DAIANA', 'PAOLA']),
    (date(2026, 11, 17), '19_01', ['RODRIGO']),
    (date(2026, 11, 17), '01_07', ['IVANA']),
    (date(2026, 11, 18), '07_13', ['IVANA']),
    (date(2026, 11, 18), '13_19', ['IVANA']),
    (date(2026, 11, 18), '19_01', ['SOFIA']),
    (date(2026, 11, 18), '01_07', ['SOFIA']),
    (date(2026, 11, 19), '07_13', ['DAIANA']),
    (date(2026, 11, 19), '13_19', ['DAIANA']),
    (date(2026, 11, 19), '19_01', ['LUCIANA']),
    (date(2026, 11, 19), '01_07', ['LUCIANA']),
    (date(2026, 11, 20), '07_13', ['ARI', 'SOFIA']),
    (date(2026, 11, 20), '13_19', ['ARI', 'SOFIA']),
    (date(2026, 11, 20), '19_01', ['AGUSTIN']),
    (date(2026, 11, 20), '01_07', ['AGUSTIN']),
    (date(2026, 11, 21), '07_13', ['LUCIANA']),
    (date(2026, 11, 21), '13_19', ['LUCIANA']),
    (date(2026, 11, 21), '19_01', ['PAOLA']),
    (date(2026, 11, 21), '01_07', ['PAOLA']),
    (date(2026, 11, 22), '07_13', ['ARI']),
    (date(2026, 11, 22), '13_19', ['ARI']),
    (date(2026, 11, 22), '19_01', ['IVANA']),
    (date(2026, 11, 22), '01_07', ['IVANA']),
    # Semana 4: 23/11 - 29/11
    (date(2026, 11, 23), '07_13', ['RODRIGO']),
    (date(2026, 11, 23), '13_19', ['RODRIGO']),
    (date(2026, 11, 23), '19_01', ['SOFIA']),
    (date(2026, 11, 23), '01_07', ['IVANA']),
    (date(2026, 11, 24), '07_13', ['DAIANA', 'AGUSTIN']),
    (date(2026, 11, 24), '13_19', ['DAIANA', 'AGUSTIN']),
    (date(2026, 11, 24), '19_01', ['LUCIANA']),
    (date(2026, 11, 24), '01_07', ['LUCIANA']),
    (date(2026, 11, 25), '07_13', ['PAOLA']),
    (date(2026, 11, 25), '13_19', ['PAOLA']),
    (date(2026, 11, 25), '19_01', ['RODRIGO']),
    (date(2026, 11, 25), '01_07', ['IVANA']),
    (date(2026, 11, 26), '07_13', ['ARI', 'DAIANA']),
    (date(2026, 11, 26), '13_19', ['ARI', 'DAIANA']),
    (date(2026, 11, 26), '19_01', ['LUCIANA']),
    (date(2026, 11, 26), '01_07', ['LUCIANA']),
    (date(2026, 11, 27), '07_13', ['SOFIA']),
    (date(2026, 11, 27), '13_19', ['SOFIA']),
    (date(2026, 11, 27), '19_01', ['SOFIA']),
    (date(2026, 11, 27), '01_07', ['SOFIA']),
    (date(2026, 11, 28), '07_13', ['ARI']),
    (date(2026, 11, 28), '13_19', ['ARI']),
    (date(2026, 11, 28), '19_01', ['AGUSTIN']),
    (date(2026, 11, 28), '01_07', ['AGUSTIN']),
    (date(2026, 11, 29), '07_13', ['PAOLA']),
    (date(2026, 11, 29), '13_19', ['PAOLA']),
    (date(2026, 11, 29), '19_01', ['RODRIGO']),
    (date(2026, 11, 29), '01_07', ['RODRIGO']),
    # Semana 5: 30/11 - 06/12
    (date(2026, 11, 30), '07_13', ['AGUSTIN']),
    (date(2026, 11, 30), '13_19', ['AGUSTIN', 'IVANA']),
    (date(2026, 11, 30), '19_01', ['RODRIGO']),
    (date(2026, 11, 30), '01_07', ['IVANA']),
    (date(2026, 12, 1), '07_13', ['ARI']),
    (date(2026, 12, 1), '13_19', ['ARI', 'IVANA']),
    (date(2026, 12, 1), '19_01', ['RODRIGO']),
    (date(2026, 12, 1), '01_07', ['IVANA']),
    (date(2026, 12, 2), '07_13', ['PAOLA']),
    (date(2026, 12, 2), '13_19', ['PAOLA']),
    (date(2026, 12, 2), '19_01', ['AGUSTIN']),
    (date(2026, 12, 2), '01_07', ['AGUSTIN']),
    (date(2026, 12, 3), '07_13', ['DAIANA']),
    (date(2026, 12, 3), '13_19', ['DAIANA']),
    (date(2026, 12, 3), '19_01', ['LUCIANA']),
    (date(2026, 12, 3), '01_07', ['LUCIANA']),
    (date(2026, 12, 4), '07_13', ['PAOLA', 'ARI']),
    (date(2026, 12, 4), '13_19', ['PAOLA', 'ARI']),
    (date(2026, 12, 4), '19_01', ['SOFIA']),
    (date(2026, 12, 4), '01_07', ['SOFIA']),
    (date(2026, 12, 5), '07_13', ['DAIANA']),
    (date(2026, 12, 5), '13_19', ['DAIANA']),
    (date(2026, 12, 5), '19_01', ['LUCIANA']),
    (date(2026, 12, 5), '01_07', ['LUCIANA']),
    (date(2026, 12, 6), '07_13', ['SOFIA']),
    (date(2026, 12, 6), '13_19', ['RODRIGO']),
    (date(2026, 12, 6), '19_01', ['RODRIGO']),
    (date(2026, 12, 6), '01_07', ['RODRIGO']),
]


def cargar_datos(apps, schema_editor):
    Operador = apps.get_model('llamadas', 'Operador')
    Guardia = apps.get_model('llamadas', 'Guardia')

    ops_map = {}
    for corto, apellido, nombre, cuil, email in OPERADORES:
        op, _ = Operador.objects.get_or_create(
            nombre_corto=corto,
            defaults={
                'apellido': apellido,
                'nombre': nombre,
                'cuil': cuil,
                'email': email,
                'activo': True,
            },
        )
        ops_map[corto] = op

    for fecha, turno, cortos in GUARDIAS_NOV_DIC:
        guardia, created = Guardia.objects.get_or_create(fecha=fecha, turno=turno)
        if created or not guardia.operadores.exists():
            guardia.operadores.set([ops_map[c] for c in cortos])


def revertir_datos(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ('llamadas', '0006_operador_guardia'),
    ]

    operations = [
        migrations.RunPython(cargar_datos, revertir_datos),
    ]
