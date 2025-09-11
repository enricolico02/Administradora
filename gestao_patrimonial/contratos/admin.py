from django.contrib import admin
from .models import Contrato, PagamentoHistorico

@admin.register(Contrato)
class ContratoAdmin(admin.ModelAdmin):
    list_display = ('imovel', 'cliente', 'inquilino', 'valor_aluguel', 'data_inicio', 'data_fim', 'dia_vencimento')
    list_filter = ('data_inicio', 'data_fim')
    search_fields = ('imovel__endereco', 'inquilino__nome', 'cliente__nome')

@admin.register(PagamentoHistorico)
class PagamentoHistoricoAdmin(admin.ModelAdmin):
    list_display = ('tipo', 'imovel', 'inquilino', 'proprietario', 'valor', 'data_vencimento', 'data_pagamento', 'marcado_por')
    list_filter = ('tipo', 'data_pagamento')
    search_fields = ('imovel__endereco', 'inquilino__nome', 'proprietario__nome', 'descricao')