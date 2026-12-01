from django.contrib import admin

from .models import EventoWhatsApp, Guardia, InformeLlamada, Operador, RegistroLlamada, SincronizacionNAS


@admin.register(InformeLlamada)
class InformeLlamadaAdmin(admin.ModelAdmin):
    list_display = (
        'fecha',
        'hora',
        'motivo',
        'tipo',
        'estado',
        'requiere_seguimiento',
        'creado_por',
    )
    list_filter = ('tipo', 'estado', 'requiere_seguimiento', 'fecha')
    search_fields = ('motivo', 'descripcion', 'telefono', 'nombre_llamante')
    readonly_fields = ('creado', 'actualizado')


@admin.register(RegistroLlamada)
class RegistroLlamadaAdmin(admin.ModelAdmin):
    list_display = (
        'inicio',
        'numero_origen',
        'numero_destino',
        'estado',
        'duracion_segundos',
        'conversacion_segundos',
        'linea_origen',
    )
    list_filter = ('estado', 'linea_origen', 'inicio')
    search_fields = ('numero_origen', 'numero_destino', 'nombre_llamante', 'id_unico')
    readonly_fields = ('creado',)


@admin.register(SincronizacionNAS)
class SincronizacionNASAdmin(admin.ModelAdmin):
    list_display = (
        'iniciada',
        'finalizada',
        'origen',
        'estado',
        'archivos_procesados',
        'registros_creados',
        'registros_duplicados',
        'errores',
    )
    list_filter = ('estado', 'origen', 'iniciada')
    readonly_fields = (
        'iniciada',
        'finalizada',
        'origen',
        'estado',
        'archivos_procesados',
        'registros_creados',
        'registros_duplicados',
        'errores',
        'detalle',
    )


@admin.register(EventoWhatsApp)
class EventoWhatsAppAdmin(admin.ModelAdmin):
    list_display = (
        'fecha_hora',
        'tipo',
        'direccion',
        'telefono',
        'estado',
        'es_video',
    )
    list_filter = ('tipo', 'direccion', 'estado', 'es_video', 'fecha_hora')
    search_fields = ('telefono', 'id_evento')
    readonly_fields = ('creado',)


@admin.register(Operador)
class OperadorAdmin(admin.ModelAdmin):
    list_display = ('nombre_corto', 'apellido', 'nombre', 'cuil', 'email', 'activo')
    list_filter = ('activo',)
    search_fields = ('nombre_corto', 'apellido', 'nombre', 'cuil', 'email')


@admin.register(Guardia)
class GuardiaAdmin(admin.ModelAdmin):
    list_display = ('fecha', 'turno', 'lista_operadores')
    list_filter = ('turno', 'fecha')
    filter_horizontal = ('operadores',)

    @admin.display(description='Operadores')
    def lista_operadores(self, obj):
        return ' / '.join(obj.operadores.values_list('nombre_corto', flat=True)) or '-'
