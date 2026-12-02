import calendar
import hmac
import json
import re
from datetime import datetime, timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import ExtractHour
from django.http import Http404, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.urls import reverse_lazy
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .forms import ImportarLlamadasForm, InformeLlamadaForm
from .guardias import filtrar_queryset_por_operador, obtener_mapa_guardias, operador_para_registro
from .models import EventoWhatsApp, Guardia, InformeLlamada, Operador, RegistroLlamada, SincronizacionNAS
from .sync import abrir_audio_nas, importar_csv_desde_texto, nas_configurado, sincronizar_desde_nas
from .whatsapp import (
    desconectar_instancia,
    evolution_configurado,
    obtener_estado_instancia,
    procesar_webhook_evolution,
    solicitar_qr_instancia,
)


MESES = [
    (1, 'Enero'),
    (2, 'Febrero'),
    (3, 'Marzo'),
    (4, 'Abril'),
    (5, 'Mayo'),
    (6, 'Junio'),
    (7, 'Julio'),
    (8, 'Agosto'),
    (9, 'Septiembre'),
    (10, 'Octubre'),
    (11, 'Noviembre'),
    (12, 'Diciembre'),
]

ESTADO_COLORES = {
    RegistroLlamada.Estado.ANSWERED: '#17633a',
    RegistroLlamada.Estado.NO_ANSWER: '#d99a00',
    RegistroLlamada.Estado.FAILED: '#b42318',
    RegistroLlamada.Estado.BUSY: '#0b6bcb',
}

WA_TIPO_COLORES = {
    EventoWhatsApp.Tipo.LLAMADA: '#17633a',
    EventoWhatsApp.Tipo.MENSAJE: '#0b6bcb',
    EventoWhatsApp.Tipo.AUDIO: '#7c3aed',
    EventoWhatsApp.Tipo.IMAGEN: '#d97706',
    EventoWhatsApp.Tipo.DOCUMENTO: '#0f766e',
    EventoWhatsApp.Tipo.OTRO: '#64748b',
}

WA_ESTADO_COLORES = {
    EventoWhatsApp.Estado.ATENDIDA: '#17633a',
    EventoWhatsApp.Estado.RECIBIDA: '#0b6bcb',
    EventoWhatsApp.Estado.ENVIADO: '#0f766e',
    EventoWhatsApp.Estado.PERDIDA: '#d99a00',
    EventoWhatsApp.Estado.RECHAZADA: '#b42318',
}

EXTENSIONES_OPERADORES = {
    '200': 'Operador 1',
}


def parse_filter_int(request, name, minimum=None, maximum=None):
    value = request.GET.get(name, '').strip()
    if not value:
        return None
    try:
        value = int(value)
    except ValueError:
        return None
    if minimum is not None and value < minimum:
        return None
    if maximum is not None and value > maximum:
        return None
    return value


def format_seconds(seconds):
    seconds = int(seconds or 0)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f'{hours}h {minutes}m {seconds}s'
    if minutes:
        return f'{minutes}m {seconds}s'
    return f'{seconds}s'


def format_minutes(seconds):
    minutes = (int(seconds or 0) / 60)
    return f'{minutes:.1f} min'


def format_extension(value, only_operator=False):
    value = str(value or '').strip()
    if not value:
        return ''
    operador = EXTENSIONES_OPERADORES.get(value)
    if operador:
        if only_operator:
            return operador
        return f'{value} ({operador})'
    return value


class InformeLlamadaListView(LoginRequiredMixin, ListView):
    model = InformeLlamada
    context_object_name = 'informes'
    paginate_by = 15
    template_name = 'llamadas/informe_list.html'

    def get_queryset(self):
        queryset = super().get_queryset().select_related('creado_por')
        search = self.request.GET.get('q', '').strip()
        estado = self.request.GET.get('estado', '').strip()

        if search:
            queryset = queryset.filter(
                Q(motivo__icontains=search)
                | Q(descripcion__icontains=search)
                | Q(telefono__icontains=search)
                | Q(nombre_llamante__icontains=search)
            )

        if estado:
            queryset = queryset.filter(estado=estado)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['estados'] = InformeLlamada.Estado.choices
        context['q'] = self.request.GET.get('q', '')
        context['estado_actual'] = self.request.GET.get('estado', '')
        return context


class InformeLlamadaDetailView(LoginRequiredMixin, DetailView):
    model = InformeLlamada
    context_object_name = 'informe'
    template_name = 'llamadas/informe_detail.html'


class InformeLlamadaCreateView(LoginRequiredMixin, CreateView):
    model = InformeLlamada
    form_class = InformeLlamadaForm
    template_name = 'llamadas/informe_form.html'

    def form_valid(self, form):
        form.instance.creado_por = self.request.user
        return super().form_valid(form)


class InformeLlamadaUpdateView(LoginRequiredMixin, UpdateView):
    model = InformeLlamada
    form_class = InformeLlamadaForm
    template_name = 'llamadas/informe_form.html'
    success_url = reverse_lazy('llamadas:list')


class EstadisticasLlamadasView(LoginRequiredMixin, View):
    template_name = 'llamadas/estadisticas.html'

    def _build_hourly_series(self, counts_by_hour):
        serie = [
            {'label': f'{hour:02d}:00', 'total': counts_by_hour.get(hour, 0)}
            for hour in range(24)
        ]
        max_serie = max([item['total'] for item in serie] or [0])
        chart_width = 720
        padding_x = 34
        top = 20
        bottom = 178
        plot_width = chart_width - (padding_x * 2)
        divisor = max(len(serie) - 1, 1)
        points = []
        for index, item in enumerate(serie):
            item['bar_height'] = int((item['total'] / max_serie) * 100) if max_serie else 0
            x = padding_x + (index * plot_width / divisor)
            y = bottom if not max_serie else bottom - ((item['total'] / max_serie) * (bottom - top))
            item['point_x'] = f'{x:.2f}'
            item['point_y'] = f'{y:.2f}'
            item['label_y'] = f'{max(y - 10, 12):.2f}'
            points.append(f'{item["point_x"]},{item["point_y"]}')
        line_points = ' '.join(points)
        line_area_points = f'{padding_x},{bottom} {line_points} {chart_width - padding_x},{bottom}' if points else ''
        return serie, line_points, line_area_points

    def _get_whatsapp_context(self, request, today, year, month, day, selected_month_days):
        queryset = EventoWhatsApp.objects.all()
        if year:
            queryset = queryset.filter(fecha_hora__year=year)
        if month:
            queryset = queryset.filter(fecha_hora__month=month)
        if day:
            queryset = queryset.filter(fecha_hora__day=day)

        total = queryset.count()
        conteos_por_tipo = {
            row['tipo']: row['total']
            for row in queryset.values('tipo').annotate(total=Count('id'))
        }
        llamadas_qs = queryset.filter(tipo=EventoWhatsApp.Tipo.LLAMADA)
        total_llamadas = llamadas_qs.count()
        llamadas_atendidas = llamadas_qs.filter(estado=EventoWhatsApp.Estado.ATENDIDA).count()
        llamadas_perdidas = llamadas_qs.filter(
            estado__in=[EventoWhatsApp.Estado.PERDIDA, EventoWhatsApp.Estado.RECHAZADA]
        ).count()
        mensajes_entrantes = queryset.filter(
            direccion=EventoWhatsApp.Direccion.ENTRANTE,
        ).exclude(tipo=EventoWhatsApp.Tipo.LLAMADA).count()
        respuestas_enviadas = queryset.filter(
            direccion=EventoWhatsApp.Direccion.SALIENTE,
        ).count()

        tipos_wa = []
        for value, label in EventoWhatsApp.Tipo.choices:
            count = conteos_por_tipo.get(value, 0)
            tipos_wa.append(
                {
                    'value': value,
                    'label': label,
                    'count': count,
                    'color': WA_TIPO_COLORES.get(value, '#0b6bcb'),
                }
            )
        max_tipo = max([t['count'] for t in tipos_wa] or [0])
        for t in tipos_wa:
            t['bar_height'] = int((t['count'] / max_tipo) * 100) if max_tipo else 0

        counts_by_hour = {
            row['periodo']: row['total']
            for row in queryset.annotate(periodo=ExtractHour('fecha_hora'))
            .values('periodo')
            .annotate(total=Count('id'))
        }
        serie, line_points, line_area_points = self._build_hourly_series(counts_by_hour)

        years = (
            EventoWhatsApp.objects.dates('fecha_hora', 'year', order='DESC')
            if EventoWhatsApp.objects.exists()
            else []
        )
        years = sorted({today.year, *[date.year for date in years]}, reverse=True)

        paginator = Paginator(queryset.order_by('-fecha_hora'), 50)
        page_obj = paginator.get_page(request.GET.get('page'))
        filter_params = {'canal': 'whatsapp'}
        if year:
            filter_params['year'] = year
        if month:
            filter_params['month'] = month
        if day:
            filter_params['day'] = day

        eventos_wa = [
            {
                'fecha_hora': ev.fecha_hora,
                'tipo': f'{ev.get_tipo_display()} (Video)' if ev.es_video else ev.get_tipo_display(),
                'tipo_color': WA_TIPO_COLORES.get(ev.tipo, '#0b6bcb'),
                'direccion': ev.get_direccion_display(),
                'telefono': ev.telefono,
                'lid': ev.lid,
                'estado': ev.get_estado_display(),
                'estado_color': WA_ESTADO_COLORES.get(ev.estado, '#0b6bcb'),
            }
            for ev in page_obj.object_list
        ]

        return {
            'canal': 'whatsapp',
            'total': total,
            'wa_total_llamadas': total_llamadas,
            'wa_llamadas_atendidas': llamadas_atendidas,
            'wa_llamadas_perdidas': llamadas_perdidas,
            'wa_mensajes_entrantes': mensajes_entrantes,
            'wa_respuestas_enviadas': respuestas_enviadas,
            'estados': tipos_wa,
            'serie': serie,
            'serie_titulo': 'Actividad de WhatsApp por hora',
            'line_points': line_points,
            'line_area_points': line_area_points,
            'years': years,
            'months': MESES,
            'days': selected_month_days,
            'selected_year': year,
            'selected_month': month,
            'selected_day': day,
            'eventos_wa': eventos_wa,
            'page_obj': page_obj,
            'filter_query': urlencode(filter_params),
        }

    def get(self, request):
        today = timezone.localdate()
        canal = request.GET.get('canal', 'central').strip().lower()
        if canal not in {'central', 'whatsapp'}:
            canal = 'central'

        year = parse_filter_int(request, 'year', 1, 9999)
        month = parse_filter_int(request, 'month', 1, 12)
        day = parse_filter_int(request, 'day', 1, 31)
        if not year:
            year = today.year
        if not month:
            month = today.month

        selected_month_days = range(1, 32)
        if year and month:
            selected_month_days = range(1, calendar.monthrange(year, month)[1] + 1)

        if canal == 'whatsapp':
            context = self._get_whatsapp_context(request, today, year, month, day, selected_month_days)
            return render(request, self.template_name, context)

        operadores_filtro = list(Operador.objects.filter(activo=True).order_by('nombre_corto'))
        operador_id = parse_filter_int(request, 'operador', 1)
        selected_operador = (
            Operador.objects.filter(pk=operador_id).first() if operador_id else None
        )

        queryset = RegistroLlamada.objects.all()
        if year:
            queryset = queryset.filter(inicio__year=year)
        if month:
            queryset = queryset.filter(inicio__month=month)
        if day:
            queryset = queryset.filter(inicio__day=day)

        guardias_cubiertas = 0
        if selected_operador:
            queryset, guardias_cubiertas = filtrar_queryset_por_operador(
                queryset,
                selected_operador,
                year=year,
                month=month,
                day=day,
                extensiones=list(EXTENSIONES_OPERADORES.keys()),
            )

        total = queryset.count()
        agregados = queryset.aggregate(
            duracion_promedio=Avg('duracion_segundos'),
            conversacion_promedio=Avg('conversacion_segundos'),
            conversacion_total=Sum('conversacion_segundos'),
        )

        conteos_por_estado = {
            row['estado']: row['total']
            for row in queryset.values('estado').annotate(total=Count('id'))
        }
        atendidas = conteos_por_estado.get(RegistroLlamada.Estado.ANSWERED, 0)
        no_atendidas = total - atendidas
        porcentaje_atendidas = round((atendidas / total) * 100, 1) if total else 0
        porcentaje_no_atendidas = round((no_atendidas / total) * 100, 1) if total else 0
        efectivas_si = queryset.filter(duracion_segundos__gt=120).count()
        efectivas_no = total - efectivas_si
        efectivas = [
            {'label': 'Si', 'count': efectivas_si, 'color': '#17633a'},
            {'label': 'No', 'count': efectivas_no, 'color': '#b42318'},
        ]
        estados = []
        for value, label in RegistroLlamada.Estado.choices:
            count = conteos_por_estado.get(value, 0)
            estados.append(
                {
                    'value': value,
                    'label': label,
                    'count': count,
                    'percent': round((count / total) * 100, 1) if total else 0,
                    'color': ESTADO_COLORES.get(value, '#0b6bcb'),
                }
            )

        counts_by_hour = {
            row['periodo']: row['total']
            for row in queryset.annotate(periodo=ExtractHour('inicio'))
            .values('periodo')
            .annotate(total=Count('id'))
        }
        serie, line_points, line_area_points = self._build_hourly_series(counts_by_hour)
        serie_titulo = 'Llamadas por hora'

        max_estado = max([estado['count'] for estado in estados] or [0])
        for estado in estados:
            estado['bar_height'] = int((estado['count'] / max_estado) * 100) if max_estado else 0
        max_efectiva = max([item['count'] for item in efectivas] or [0])
        for item in efectivas:
            item['bar_height'] = int((item['count'] / max_efectiva) * 100) if max_efectiva else 0

        years = (
            RegistroLlamada.objects.dates('inicio', 'year', order='DESC')
            if RegistroLlamada.objects.exists()
            else []
        )
        years = sorted({today.year, *[date.year for date in years]}, reverse=True)
        paginator = Paginator(queryset.order_by('-inicio'), 50)
        page_obj = paginator.get_page(request.GET.get('page'))

        filter_params = {'canal': 'central'}
        if selected_operador:
            filter_params['operador'] = selected_operador.id
        if year:
            filter_params['year'] = year
        if month:
            filter_params['month'] = month
        if day:
            filter_params['day'] = day
        filter_query = urlencode(filter_params)

        registros_objs = list(page_obj.object_list)
        mapa_guardias = obtener_mapa_guardias(registros_objs)

        registros = []
        for registro in registros_objs:
            destino_str = format_extension(registro.numero_destino, only_operator=True)
            destino_operadores = []
            if (registro.numero_destino or '').strip() in EXTENSIONES_OPERADORES:
                guardia_info = operador_para_registro(registro, mapa_guardias)
                if guardia_info:
                    destino_str = guardia_info['texto']
                    destino_operadores = guardia_info['operadores']

            registros.append(
                {
                    'id': registro.id,
                    'inicio': registro.inicio,
                    'numero_origen': format_extension(registro.numero_origen),
                    'numero_destino': destino_str,
                    'destino_operadores': destino_operadores,
                    'estado': registro.get_estado_display(),
                    'estado_color': ESTADO_COLORES.get(registro.estado, '#0b6bcb'),
                    'duracion': format_minutes(registro.duracion_segundos),
                    'conversacion': format_minutes(registro.conversacion_segundos),
                    'efectiva': 'Si' if registro.duracion_segundos > 120 else 'No',
                    'efectiva_color': '#17633a' if registro.duracion_segundos > 120 else '#b42318',
                    'linea_origen': registro.linea_origen,
                    'tiene_audio': bool(registro.archivo_audio),
                }
            )

        ultima_sync = SincronizacionNAS.objects.filter(
            estado=SincronizacionNAS.Estado.OK,
        ).first()

        return render(
            request,
            self.template_name,
            {
                'canal': 'central',
                'total': total,
                'estados': estados,
                'efectivas': efectivas,
                'serie': serie,
                'serie_titulo': serie_titulo,
                'line_points': line_points,
                'line_area_points': line_area_points,
                'years': years,
                'months': MESES,
                'days': selected_month_days,
                'selected_year': year,
                'selected_month': month,
                'selected_day': day,
                'operadores_filtro': operadores_filtro,
                'selected_operador': selected_operador,
                'guardias_cubiertas': guardias_cubiertas,
                'conversacion_total': format_seconds(agregados['conversacion_total']),
                'porcentaje_atendidas': porcentaje_atendidas,
                'porcentaje_no_atendidas': porcentaje_no_atendidas,
                'duracion_promedio': format_seconds(agregados['duracion_promedio']),
                'conversacion_promedio': format_seconds(agregados['conversacion_promedio']),
                'registros': registros,
                'page_obj': page_obj,
                'filter_query': filter_query,
                'registros_mostrados': len(registros),
                'ultima_sync': ultima_sync,
                'nas_configurado': nas_configurado(),
            },
        )


RANGE_RE = re.compile(r'bytes=(\d+)-(\d*)')


def _stream_file_range(fh, closer, start, length, chunk_size=65536):
    try:
        fh.seek(start)
        remaining = length
        while remaining > 0:
            data = fh.read(min(chunk_size, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data
    finally:
        closer()


class ReproducirAudioView(LoginRequiredMixin, View):
    def get(self, request, pk):
        registro = get_object_or_404(RegistroLlamada, pk=pk)
        if not registro.archivo_audio:
            raise Http404('Esta llamada no tiene grabacion disponible.')

        try:
            file_size, fh, closer = abrir_audio_nas(registro.archivo_audio)
        except Exception as exc:
            raise Http404('No se pudo cargar la grabacion desde el NAS.') from exc

        range_header = request.META.get('HTTP_RANGE', '').strip()
        match = RANGE_RE.match(range_header) if range_header else None

        if match:
            start = int(match.group(1))
            end = int(match.group(2)) if match.group(2) else file_size - 1
            if start >= file_size or end < start:
                closer()
                response = StreamingHttpResponse(status=416)
                response['Content-Range'] = f'bytes */{file_size}'
                return response
            end = min(end, file_size - 1)
            length = end - start + 1
            response = StreamingHttpResponse(
                _stream_file_range(fh, closer, start, length),
                status=206,
                content_type='audio/wav',
            )
            response['Content-Range'] = f'bytes {start}-{end}/{file_size}'
            response['Content-Length'] = str(length)
        else:
            response = StreamingHttpResponse(
                _stream_file_range(fh, closer, 0, file_size),
                status=200,
                content_type='audio/wav',
            )
            response['Content-Length'] = str(file_size)

        response['Accept-Ranges'] = 'bytes'
        if request.GET.get('download') == '1':
            fecha_str = timezone.localtime(registro.inicio).strftime('%Y%m%d_%H%M%S')
            origen_slug = re.sub(r'[^A-Za-z0-9_-]+', '', registro.numero_origen or 'llamada') or 'llamada'
            filename = f'llamada_{fecha_str}_{origen_slug}.wav'
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
        else:
            response['Content-Disposition'] = 'inline'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-store'
        return response


class AdministracionView(LoginRequiredMixin, UserPassesTestMixin, View):
    template_name = 'llamadas/administracion.html'

    def test_func(self):
        return self.request.user.is_staff

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            messages.error(self.request, 'No tenes permiso para acceder a Administracion.')
            return redirect('llamadas:stats')
        return super().handle_no_permission()

    def _resolver_semana(self, semana_str):
        base = timezone.localdate()
        if semana_str:
            try:
                base = datetime.strptime(semana_str.strip(), '%Y-%m-%d').date()
            except ValueError:
                pass
        lunes = base - timedelta(days=base.weekday())
        return lunes

    def get(self, request):
        tab = request.GET.get('tab', 'sync').strip().lower()
        if tab not in {'sync', 'whatsapp', 'guardias'}:
            tab = 'sync'

        sync_qs = SincronizacionNAS.objects.all()
        paginator = Paginator(sync_qs, 25)
        page_obj = paginator.get_page(request.GET.get('page'))

        wa_estado = obtener_estado_instancia() if evolution_configurado() else {
            'configured': False,
            'connected': False,
            'state': 'unconfigured',
            'instance_name': getattr(settings, 'EVOLUTION_INSTANCE_NAME', 'linea102'),
            'error': 'Evolution API no esta configurada.',
        }

        context = {
            'tab': tab,
            'sincronizaciones': page_obj.object_list,
            'page_obj': page_obj,
            'is_paginated': page_obj.paginator.num_pages > 1,
            'total_registros': RegistroLlamada.objects.count(),
            'total_syncs': sync_qs.count(),
            'ultima_ok': SincronizacionNAS.objects.filter(
                estado=SincronizacionNAS.Estado.OK,
            ).first(),
            'total_errores': SincronizacionNAS.objects.filter(
                estado=SincronizacionNAS.Estado.ERROR,
            ).count(),
            'wa_estado': wa_estado,
            'total_eventos_wa': EventoWhatsApp.objects.count(),
            'total_llamadas_wa': EventoWhatsApp.objects.filter(
                tipo=EventoWhatsApp.Tipo.LLAMADA,
            ).count(),
        }

        if tab == 'guardias':
            lunes = self._resolver_semana(request.GET.get('semana', ''))
            dias = [lunes + timedelta(days=i) for i in range(7)]
            operadores = list(Operador.objects.filter(activo=True).order_by('nombre_corto'))
            todos_operadores = list(Operador.objects.all().order_by('-activo', 'nombre_corto'))
            guardias_qs = Guardia.objects.filter(fecha__in=dias).prefetch_related('operadores')
            asignados = {
                (g.fecha, g.turno): set(g.operadores.values_list('id', flat=True))
                for g in guardias_qs
            }
            filas_turnos = []
            for turno_code, turno_label in Guardia.Turno.choices:
                celdas = []
                for dia in dias:
                    celdas.append(
                        {
                            'fecha': dia,
                            'fecha_iso': dia.strftime('%Y-%m-%d'),
                            'seleccionados': asignados.get((dia, turno_code), set()),
                        }
                    )
                filas_turnos.append(
                    {
                        'code': turno_code,
                        'label': turno_label,
                        'celdas': celdas,
                    }
                )
            context.update(
                {
                    'semana_lunes': lunes,
                    'semana_domingo': dias[-1],
                    'semana_anterior': (lunes - timedelta(days=7)).strftime('%Y-%m-%d'),
                    'semana_siguiente': (lunes + timedelta(days=7)).strftime('%Y-%m-%d'),
                    'dias_semana': dias,
                    'filas_turnos': filas_turnos,
                    'operadores': operadores,
                    'todos_operadores': todos_operadores,
                }
            )

        return render(request, self.template_name, context)

    def post(self, request):
        accion = request.POST.get('accion', 'guardar_guardias')
        semana_str = request.POST.get('semana', '')
        redirect_url = f'/llamadas/administracion/?tab=guardias&semana={semana_str}'

        if accion == 'agregar_operador':
            corto = request.POST.get('nombre_corto', '').strip().upper()
            apellido = request.POST.get('apellido', '').strip().upper()
            nombre = request.POST.get('nombre', '').strip().upper()
            cuil = request.POST.get('cuil', '').strip()
            email = request.POST.get('email', '').strip()
            if not corto or not apellido or not nombre:
                messages.error(request, 'Completa alias, apellido y nombre del operador.')
            else:
                Operador.objects.update_or_create(
                    nombre_corto=corto,
                    defaults={
                        'apellido': apellido,
                        'nombre': nombre,
                        'cuil': cuil,
                        'email': email,
                        'activo': True,
                    },
                )
                messages.success(request, f'Operador {corto} guardado.')
            return redirect(redirect_url)

        if accion == 'editar_operador':
            op_id = request.POST.get('operador_id', '').strip()
            op = get_object_or_404(Operador, pk=op_id)
            corto = request.POST.get('nombre_corto', '').strip().upper()
            apellido = request.POST.get('apellido', '').strip().upper()
            nombre = request.POST.get('nombre', '').strip().upper()
            cuil = request.POST.get('cuil', '').strip()
            email = request.POST.get('email', '').strip()
            activo = request.POST.get('activo') == 'on'
            if not corto or not apellido or not nombre:
                messages.error(request, 'Completa alias, apellido y nombre del operador.')
            elif Operador.objects.exclude(pk=op.pk).filter(nombre_corto=corto).exists():
                messages.error(request, f'Ya existe otro operador con el alias {corto}.')
            else:
                op.nombre_corto = corto
                op.apellido = apellido
                op.nombre = nombre
                op.cuil = cuil
                op.email = email
                op.activo = activo
                op.save()
                messages.success(request, f'Operador {corto} actualizado.')
            return redirect(redirect_url)

        if accion == 'toggle_operador':
            op = get_object_or_404(Operador, pk=request.POST.get('operador_id', '').strip())
            op.activo = not op.activo
            op.save(update_fields=['activo'])
            estado_txt = 'activado' if op.activo else 'desactivado'
            messages.success(request, f'Operador {op.nombre_corto} {estado_txt}.')
            return redirect(redirect_url)

        if accion == 'eliminar_operador':
            op = get_object_or_404(Operador, pk=request.POST.get('operador_id', '').strip())
            nombre_op = op.nombre_corto
            op.delete()
            messages.success(request, f'Operador {nombre_op} eliminado.')
            return redirect(redirect_url)

        lunes = self._resolver_semana(semana_str)
        dias = [lunes + timedelta(days=i) for i in range(7)]
        valid_op_ids = set(Operador.objects.filter(activo=True).values_list('id', flat=True))

        for dia in dias:
            dia_iso = dia.strftime('%Y-%m-%d')
            for turno_code, _label in Guardia.Turno.choices:
                field_name = f'g_{dia_iso}_{turno_code}'
                raw_ids = request.POST.getlist(field_name)
                op_ids = [int(v) for v in raw_ids if v.isdigit() and int(v) in valid_op_ids]
                if op_ids:
                    guardia, _ = Guardia.objects.get_or_create(fecha=dia, turno=turno_code)
                    guardia.operadores.set(op_ids)
                else:
                    Guardia.objects.filter(fecha=dia, turno=turno_code).delete()

        messages.success(
            request,
            f'Guardias guardadas para la semana del {lunes:%d/%m/%Y} al {dias[-1]:%d/%m/%Y}.',
        )
        return redirect(f'/llamadas/administracion/?tab=guardias&semana={lunes:%Y-%m-%d}')


class WhatsAppEstadoApiView(LoginRequiredMixin, UserPassesTestMixin, View):
    def test_func(self):
        return self.request.user.is_staff

    def get(self, request):
        return JsonResponse(obtener_estado_instancia())


class WhatsAppQRApiView(LoginRequiredMixin, UserPassesTestMixin, View):
    def test_func(self):
        return self.request.user.is_staff

    def get(self, request):
        return JsonResponse(solicitar_qr_instancia())


class WhatsAppDesconectarView(LoginRequiredMixin, UserPassesTestMixin, View):
    def test_func(self):
        return self.request.user.is_staff

    def post(self, request):
        res = desconectar_instancia()
        if res.get('error'):
            messages.error(request, f'No se pudo desconectar WhatsApp: {res["error"]}')
        else:
            messages.success(request, 'Instancia de WhatsApp desconectada.')
        return redirect('/llamadas/administracion/?tab=whatsapp')


@method_decorator(csrf_exempt, name='dispatch')
class WhatsAppWebhookView(View):
    def post(self, request):
        expected = getattr(settings, 'WHATSAPP_WEBHOOK_TOKEN', '').strip()
        if expected:
            provided = (
                request.META.get('HTTP_X_WEBHOOK_TOKEN', '').strip()
                or request.GET.get('token', '').strip()
            )
            if not provided or not hmac.compare_digest(provided, expected):
                return JsonResponse({'error': 'Token invalido'}, status=403)

        try:
            payload = json.loads(request.body.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({'error': 'JSON invalido'}, status=400)

        res = procesar_webhook_evolution(payload)
        return JsonResponse({'ok': True, **res})


class SincronizacionNASListView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    model = SincronizacionNAS
    context_object_name = 'sincronizaciones'
    paginate_by = 25
    template_name = 'llamadas/sincronizaciones_list.html'

    def test_func(self):
        return self.request.user.is_staff

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            messages.error(self.request, 'No tenes permiso para ver el log de sincronizaciones.')
            return redirect('llamadas:stats')
        return super().handle_no_permission()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['total_registros'] = RegistroLlamada.objects.count()
        context['total_syncs'] = SincronizacionNAS.objects.count()
        context['ultima_ok'] = SincronizacionNAS.objects.filter(
            estado=SincronizacionNAS.Estado.OK,
        ).first()
        context['total_errores'] = SincronizacionNAS.objects.filter(
            estado=SincronizacionNAS.Estado.ERROR,
        ).count()
        return context


class SincronizarNASView(LoginRequiredMixin, UserPassesTestMixin, View):
    def test_func(self):
        return self.request.user.is_staff

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            messages.error(self.request, 'No tenes permiso para sincronizar llamadas.')
            return redirect('llamadas:stats')
        return super().handle_no_permission()

    def post(self, request):
        if not nas_configurado():
            messages.error(request, 'La sincronizacion con el NAS no esta configurada.')
            return redirect('llamadas:stats')

        try:
            sync_log = sincronizar_desde_nas(origen='manual')
        except Exception as exc:
            messages.error(request, f'Error al sincronizar con el NAS: {exc}')
            return redirect('llamadas:stats')

        if sync_log is None:
            messages.warning(request, 'Ya hay una sincronizacion en curso.')
        elif sync_log.registros_creados:
            messages.success(
                request,
                f'Sincronizacion completada: {sync_log.registros_creados} registros nuevos '
                f'({sync_log.archivos_procesados} archivos revisados).',
            )
        else:
            messages.success(
                request,
                f'Sincronizacion completada: sin registros nuevos '
                f'({sync_log.archivos_procesados} archivos revisados).',
            )
        return redirect('llamadas:stats')


class ImportarLlamadasView(LoginRequiredMixin, UserPassesTestMixin, View):
    template_name = 'llamadas/importar.html'

    def test_func(self):
        return self.request.user.is_staff

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            messages.error(self.request, 'No tenes permiso para importar llamadas.')
            return redirect('llamadas:stats')
        return super().handle_no_permission()

    def get(self, request):
        return render(
            request,
            self.template_name,
            {
                'form': ImportarLlamadasForm(),
                'total_registros': RegistroLlamada.objects.count(),
            },
        )

    def post(self, request):
        form = ImportarLlamadasForm(request.POST, request.FILES)
        if not form.is_valid():
            return render(
                request,
                self.template_name,
                {
                    'form': form,
                    'total_registros': RegistroLlamada.objects.count(),
                },
            )

        contenido = form.cleaned_data['archivo'].read().decode('utf-8-sig', errors='replace')
        resultado = importar_csv_desde_texto(contenido)

        if resultado['vacio']:
            messages.error(request, 'El CSV esta vacio o no tiene encabezados.')
            return render(
                request,
                self.template_name,
                {
                    'form': ImportarLlamadasForm(),
                    'errores': resultado['errores'],
                    'total_registros': RegistroLlamada.objects.count(),
                },
            )

        if resultado['faltantes']:
            messages.error(request, 'El CSV no tiene todas las columnas necesarias.')
            return render(
                request,
                self.template_name,
                {
                    'form': ImportarLlamadasForm(),
                    'errores': resultado['errores'],
                    'total_registros': RegistroLlamada.objects.count(),
                },
            )

        creados = resultado['creados']
        duplicados = resultado['duplicados']
        errores = resultado['errores']
        procesados = resultado['procesados']
        estadisticas = resultado['estadisticas']

        if creados:
            messages.success(request, f'Se importaron {creados} registros de llamadas.')
        if duplicados:
            messages.warning(request, f'Se omitieron {duplicados} registros duplicados.')
        if errores:
            messages.error(request, 'Algunas filas no se importaron.')

        return render(
            request,
            self.template_name,
            {
                'form': ImportarLlamadasForm(),
                'errores': errores[:100],
                'estadisticas': estadisticas,
                'procesados': procesados,
                'creados': creados,
                'duplicados': duplicados,
                'total_registros': RegistroLlamada.objects.count(),
            },
        )
