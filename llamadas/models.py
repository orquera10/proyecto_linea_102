from django.conf import settings
from django.db import models
from django.urls import reverse


class InformeLlamada(models.Model):
    class TipoLlamada(models.TextChoices):
        CONSULTA = 'consulta', 'Consulta'
        EMERGENCIA = 'emergencia', 'Emergencia'
        DENUNCIA = 'denuncia', 'Denuncia'
        SEGUIMIENTO = 'seguimiento', 'Seguimiento'
        OTRO = 'otro', 'Otro'

    class Estado(models.TextChoices):
        ABIERTA = 'abierta', 'Abierta'
        EN_PROCESO = 'en_proceso', 'En proceso'
        DERIVADA = 'derivada', 'Derivada'
        CERRADA = 'cerrada', 'Cerrada'

    fecha = models.DateField()
    hora = models.TimeField()
    telefono = models.CharField(max_length=30, blank=True)
    nombre_llamante = models.CharField('nombre del llamante', max_length=120, blank=True)
    tipo = models.CharField(max_length=20, choices=TipoLlamada.choices, default=TipoLlamada.CONSULTA)
    motivo = models.CharField(max_length=180)
    descripcion = models.TextField()
    intervencion = models.TextField(blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ABIERTA)
    requiere_seguimiento = models.BooleanField(default=False)
    fecha_seguimiento = models.DateField(blank=True, null=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='informes_llamadas',
    )
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-fecha', '-hora', '-creado']
        verbose_name = 'informe de llamada'
        verbose_name_plural = 'informes de llamadas'

    def __str__(self):
        return f'{self.fecha} {self.hora} - {self.motivo}'

    def get_absolute_url(self):
        return reverse('llamadas:detail', kwargs={'pk': self.pk})


class RegistroLlamada(models.Model):
    class Estado(models.TextChoices):
        ANSWERED = 'ANSWERED', 'Contestada'
        NO_ANSWER = 'NO ANSWER', 'No contestada'
        FAILED = 'FAILED', 'Fallida'
        BUSY = 'BUSY', 'Ocupada'

    id_unico = models.CharField(max_length=80, unique=True)
    numero_origen = models.CharField(max_length=60, blank=True)
    numero_destino = models.CharField(max_length=60, blank=True)
    nombre_llamante = models.CharField(max_length=120, blank=True)
    respondido_por = models.CharField(max_length=80, blank=True)
    linea_origen = models.CharField(max_length=80, blank=True)
    tipo_registro = models.CharField(max_length=40, blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices)
    inicio = models.DateTimeField()
    respondida = models.DateTimeField(blank=True, null=True)
    finalizacion = models.DateTimeField(blank=True, null=True)
    duracion_segundos = models.PositiveIntegerField(default=0)
    conversacion_segundos = models.PositiveIntegerField(default=0)
    archivo_audio = models.CharField(max_length=255, blank=True, default='')
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-inicio']
        verbose_name = 'registro de llamada'
        verbose_name_plural = 'registros de llamadas'
        indexes = [
            models.Index(fields=['inicio']),
            models.Index(fields=['estado']),
            models.Index(fields=['linea_origen']),
        ]

    def __str__(self):
        return f'{self.inicio:%Y-%m-%d %H:%M} - {self.get_estado_display()}'


class SincronizacionNAS(models.Model):
    class Estado(models.TextChoices):
        OK = 'ok', 'Exitosa'
        ERROR = 'error', 'Error'

    iniciada = models.DateTimeField(auto_now_add=True)
    finalizada = models.DateTimeField(blank=True, null=True)
    origen = models.CharField(max_length=30, default='automatica')
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.OK)
    archivos_procesados = models.PositiveIntegerField(default=0)
    registros_creados = models.PositiveIntegerField(default=0)
    registros_duplicados = models.PositiveIntegerField(default=0)
    errores = models.PositiveIntegerField(default=0)
    detalle = models.TextField(blank=True)

    class Meta:
        ordering = ['-iniciada']
        verbose_name = 'sincronizacion NAS'
        verbose_name_plural = 'sincronizaciones NAS'

    def __str__(self):
        return f'{self.iniciada:%Y-%m-%d %H:%M} ({self.get_estado_display()}) +{self.registros_creados}'


class IdentidadWhatsApp(models.Model):
    lid = models.CharField(max_length=120)
    telefono = models.CharField(max_length=60)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['lid', 'telefono'], name='wa_lid_telefono_unico'),
        ]


class EventoWhatsApp(models.Model):
    class Tipo(models.TextChoices):
        LLAMADA = 'llamada', 'Llamada'
        MENSAJE = 'mensaje', 'Mensaje'
        AUDIO = 'audio', 'Nota de voz'
        IMAGEN = 'imagen', 'Imagen'
        DOCUMENTO = 'documento', 'Documento'
        OTRO = 'otro', 'Otro'

    class Direccion(models.TextChoices):
        ENTRANTE = 'entrante', 'Entrante'
        SALIENTE = 'saliente', 'Saliente'

    class Estado(models.TextChoices):
        ATENDIDA = 'atendida', 'Atendida'
        PERDIDA = 'perdida', 'Perdida'
        RECHAZADA = 'rechazada', 'Rechazada'
        RECIBIDA = 'recibida', 'Recibida'
        ENVIADO = 'enviado', 'Enviado'

    id_evento = models.CharField(max_length=120, unique=True)
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.MENSAJE)
    direccion = models.CharField(max_length=15, choices=Direccion.choices, default=Direccion.ENTRANTE)
    telefono = models.CharField(max_length=60, blank=True)
    lid = models.CharField(max_length=120, blank=True, default='')
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.RECIBIDA)
    es_video = models.BooleanField(default=False)
    fecha_hora = models.DateTimeField()
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha_hora']
        verbose_name = 'evento de WhatsApp'
        verbose_name_plural = 'eventos de WhatsApp'
        indexes = [
            models.Index(fields=['fecha_hora']),
            models.Index(fields=['tipo']),
            models.Index(fields=['estado']),
        ]

    def __str__(self):
        return f'{self.fecha_hora:%Y-%m-%d %H:%M} - {self.get_tipo_display()} ({self.telefono})'


class Operador(models.Model):
    nombre_corto = models.CharField(max_length=40, unique=True)
    apellido = models.CharField(max_length=120)
    nombre = models.CharField(max_length=120)
    cuil = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['nombre_corto']
        verbose_name = 'operador'
        verbose_name_plural = 'operadores'

    def __str__(self):
        return f'{self.nombre_corto} ({self.apellido}, {self.nombre})'


class Guardia(models.Model):
    class Turno(models.TextChoices):
        T07_13 = '07_13', '07 a 13'
        T13_19 = '13_19', '13 a 19'
        T19_01 = '19_01', '19 a 01'
        T01_07 = '01_07', '01 a 07'

    fecha = models.DateField()
    turno = models.CharField(max_length=10, choices=Turno.choices)
    operadores = models.ManyToManyField(Operador, related_name='guardias', blank=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-fecha', 'turno']
        unique_together = ('fecha', 'turno')
        verbose_name = 'guardia'
        verbose_name_plural = 'guardias'
        indexes = [
            models.Index(fields=['fecha', 'turno']),
        ]

    def __str__(self):
        nombres = ' / '.join(self.operadores.values_list('nombre_corto', flat=True))
        return f'{self.fecha:%d/%m/%Y} {self.get_turno_display()} - {nombres or "Sin asignar"}'
