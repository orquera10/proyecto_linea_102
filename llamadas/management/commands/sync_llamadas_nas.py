from django.core.management.base import BaseCommand

from llamadas.sync import nas_configurado, sincronizar_desde_nas


class Command(BaseCommand):
    help = 'Sincroniza los registros de llamadas (CDR CSV) automaticamente desde el NAS.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--full',
            action='store_true',
            help='Recorre todo el historico del NAS sin limitar por ventana de dias.',
        )
        parser.add_argument(
            '--days',
            type=int,
            default=None,
            help='Cantidad de dias hacia atras a revisar (por defecto NAS_SYNC_LOOKBACK_DAYS).',
        )
        parser.add_argument(
            '--origen',
            type=str,
            default='automatica',
            help='Etiqueta de origen para registrar en SincronizacionNAS.',
        )

    def handle(self, *args, **options):
        if not nas_configurado():
            self.stdout.write(
                self.style.WARNING('Sincronizacion NAS omitida: no hay origen NAS configurado.')
            )
            return

        sync_log = sincronizar_desde_nas(
            full=options['full'],
            lookback_days=options['days'],
            origen=options['origen'],
        )
        if sync_log is None:
            self.stdout.write(self.style.WARNING('Ya hay una sincronizacion en curso; se omite esta ejecucion.'))
            return

        self.stdout.write(
            self.style.SUCCESS(
                f'Sincronizacion NAS finalizada: {sync_log.archivos_procesados} archivos, '
                f'{sync_log.registros_creados} nuevos, {sync_log.registros_duplicados} duplicados, '
                f'{sync_log.errores} errores.'
            )
        )
