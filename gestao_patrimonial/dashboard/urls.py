from django.urls import path
from . import views
from .views import marcar_cobranca_paga
from .views import detalhes_inquilino
from dashboard.views import reajustar_alugueis
from .views import atualizar_indices
from contratos.views import imoveis_por_cliente
from dashboard.views import gerar_cobrancas_view, atualizar_cobrancas_view



urlpatterns = [
    path('', views.login_view, name='login'),  # Página de login
    path('painel/', views.painel, name='painel'),
    path('atualizar-indices/', atualizar_indices, name='atualizar_indices'),
    path('clientes/', views.lista_clientes, name='lista_clientes'),
    path('clientes/adicionar/', views.adicionar_cliente, name='adicionar_cliente'),  # <- ADICIONADA
    path('clientes/<int:cliente_id>/', views.imoveis_do_cliente, name='imoveis_do_cliente'),
    path('gerar-cobrancas/', gerar_cobrancas_view, name='gerar_cobrancas'),
    path('atualizar-cobrancas/', atualizar_cobrancas_view, name='atualizar_cobrancas'),
    path('aplicar-multa/<int:cobranca_id>/', views.aplicar_multa, name='aplicar_multa'),
    path('repasse/', views.repasse_clientes, name='repasse_clientes'),
    path('marcar_repassado/<int:cliente_id>/', views.marcar_repassado, name='marcar_repassado'),
    path('historico_repasses/', views.historico_repasses, name='historico_repasses'),
    path('historico_repasses_pdf/', views.historico_repasses_pdf, name='historico_repasses_pdf'),
    path('extrato_repasses_cliente/<int:cliente_id>/', views.extrato_repasses_cliente, name='extrato_repasses_cliente'),
    path('marcar-cobranca-paga/<int:cobranca_id>/', marcar_cobranca_paga, name='marcar_cobranca_paga'),
    path('contratos/', views.lista_contratos, name='lista_contratos'),
    path('contratos/<int:contrato_id>/', views.detalhes_contrato, name='detalhes_contrato'),
    path('contratos/adicionar/', views.adicionar_contrato, name='adicionar_contrato'),
    path('inquilinos/', views.lista_inquilinos, name='lista_inquilinos'),
    path('inquilinos/<int:inquilino_id>/', detalhes_inquilino, name='detalhes_inquilino'),
    path('inquilinos/novo/', views.adicionar_inquilino, name='adicionar_inquilino'),
    path('imoveis/<int:imovel_id>/editar/', views.editar_imovel, name='editar_imovel'),
    path('imoveis/<int:imovel_id>/excluir/', views.excluir_imovel, name='excluir_imovel'),
    path('imoveis/<int:imovel_id>/gerar-despesas/', views.gerar_despesas_imovel, name='gerar_despesas_imovel'),
    path('imoveis/', views.lista_imoveis, name='lista_imoveis'),
    path('imoveis/novo/', views.adicionar_imovel, name='adicionar_imovel'),
    path('imoveis/adicionar/<int:cliente_id>/', views.adicionar_imovel, name='adicionar_imovel'),
    path('imoveis/<int:imovel_id>/', views.detalhes_imovel, name='detalhes_imovel'),
    path('reajustar-alugueis/', reajustar_alugueis, name='reajustar_alugueis'),
    path('desfazer-reajuste-hoje/', views.desfazer_reajuste_hoje, name='desfazer_reajuste_hoje'),
    path('ajax/imoveis-por-cliente/', imoveis_por_cliente, name='imoveis_por_cliente'),
    path('logout/', views.logout_view, name='logout'),
    path('historico/pagamentos/', views.historico_pagamentos, name='historico_pagamentos'),
]
