from django.contrib import admin
from .models import Contrato

@admin.register(Contrato)
class ContratoAdmin(admin.ModelAdmin):
    list_display = ('imovel', 'cliente', 'inquilino', 'valor_aluguel', 'data_inicio', 'data_fim', 'dia_vencimento')
    list_filter = ('data_inicio', 'data_fim')
    search_fields = ('imovel__endereco', 'inquilino__nome', 'cliente__nome')
