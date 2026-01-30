
from django.urls import path, include
from django.views.generic import RedirectView
from . import views
from django.contrib.auth import views as auth_views

# Tenta importar views do app imoveis, se existir
try:
    from imoveis import views as imoveis_views
except Exception:
    imoveis_views = None

# Tenta importar views do app inquilinos, se existir
try:
    from inquilinos import views as inquilinos_views
except Exception:
    inquilinos_views = None

# Helper para resolver views do app imoveis, caindo em dashboard.views se não existir
def _from_imoveis(*candidates, fallback=None):
    # tenta nomes candidatos em imoveis.views
    if imoveis_views:
        for name in candidates:
            if hasattr(imoveis_views, name):
                return getattr(imoveis_views, name)
    # se nada encontrado, usa fallback explícito ou o primeiro candidato em dashboard.views
    target = fallback or (candidates[0] if candidates else None)
    return getattr(views, target) if target else views.lista_imoveis

# Helper para resolver views do app inquilinos, caindo em dashboard.views se não existir
def _from_inquilinos(*candidates, fallback=None):
    # tenta nomes candidatos em inquilinos.views
    if inquilinos_views:
        for name in candidates:
            if hasattr(inquilinos_views, name):
                return getattr(inquilinos_views, name)
    # se nada encontrado, usa fallback explícito ou o primeiro candidato em dashboard.views
    target = fallback or (candidates[0] if candidates else None)
    return getattr(views, target) if target else views.lista_inquilinos

# Importante: expor nomes sem namespace para que {% url 'painel' %} funcione
urlpatterns = [
    # /dashboard/ -> redireciona para o painel
    path('', RedirectView.as_view(pattern_name='painel', permanent=False)),

    # Painel principal
    path('painel/', views.painel, name='painel'),
    path('logout/', auth_views.LogoutView.as_view(next_page='/dashboard/painel/'), name='logout'),

    # Relatórios
    path('relatorios/', views.relatorios, name='relatorios'),

    # Inquilinos (aliases sem namespace p/ compatibilidade com templates antigos)
    path(
        'inquilinos/lista/',
        _from_inquilinos('lista_inquilinos', fallback='lista_inquilinos'),
        name='lista_inquilinos',
    ),
    path(
        'inquilinos/novo/',
        _from_inquilinos('adicionar_inquilino', 'novo_inquilino', 'criar_inquilino', fallback='adicionar_inquilino'),
        name='adicionar_inquilino',
    ),
    path(
        'inquilinos/<int:inquilino_id>/',
        _from_inquilinos('detalhes_inquilino', 'detalhe_inquilino', 'ver_inquilino', fallback='detalhes_inquilino'),
        name='detalhes_inquilino',
    ),
    path(
        'inquilinos/<int:inquilino_id>/editar/',
        _from_inquilinos('editar_inquilino', 'editar', 'update_inquilino', fallback='editar_inquilino'),
        name='editar_inquilino',
    ),
    path(
        'inquilinos/<int:inquilino_id>/excluir/',
        _from_inquilinos('excluir_inquilino', 'deletar_inquilino', 'remover_inquilino', fallback='excluir_inquilino'),
        name='excluir_inquilino',
    ),
    # Inquilinos (lista/detalhes/etc. ficam no app inquilinos)
    path('ir/inquilinos/', RedirectView.as_view(pattern_name='inquilinos:lista_inquilinos', permanent=False), name='ir_inquilinos'),
    path('inquilinos/', include(('inquilinos.urls', 'inquilinos'), namespace='inquilinos')),

    # Clientes
    path('clientes/', views.lista_clientes, name='lista_clientes'),
    path('clientes/novo/', views.adicionar_cliente, name='adicionar_cliente'),
    path('clientes/<int:cliente_id>/imoveis/', views.imoveis_do_cliente, name='imoveis_do_cliente'),
    path('clientes/<int:cliente_id>/imoveis/novo/', views.adicionar_imovel_para_cliente, name='adicionar_imovel_para_cliente'),
    path('clientes/<int:cliente_id>/extrato-repasses/', views.extrato_repasses_cliente, name='extrato_repasses_cliente'),

    # Imóveis
    path(
        'imoveis/',
        _from_imoveis('lista_imoveis', fallback='lista_imoveis'),
        name='lista_imoveis'
    ),
    path(
        'imoveis/novo/',
        _from_imoveis('adicionar_imovel', 'novo_imovel', 'criar_imovel', fallback='adicionar_imovel'),
        name='adicionar_imovel'
    ),
    path(
        'imoveis/<int:imovel_id>/',
        _from_imoveis('detalhes_imovel', 'detalhe_imovel', 'ver_imovel', 'imovel_detalhes', fallback='detalhes_imovel'),
        name='detalhes_imovel'
    ),
    path(
        'imoveis/<int:imovel_id>/editar/',
        _from_imoveis(
            'editar_imovel',          # padrão atual
            'editar',                 # variação comum
            'edit_imovel',            # variação em inglês
            'atualizar_imovel',       # legado pt-br
            'update_imovel',          # legado/en
            'imovel_editar',          # prefixado
            'imovel_update',          # prefixado/en
            fallback='editar_imovel'  # cai no placeholder apenas se nada existir
        ),
        name='editar_imovel'
    ),
    path(
        'imoveis/<int:imovel_id>/excluir/',
        _from_imoveis('excluir_imovel', 'deletar_imovel', 'remover_imovel', fallback='excluir_imovel'),
        name='excluir_imovel'
    ),
    path(
        'imoveis/<int:imovel_id>/gerar-despesas/',
        _from_imoveis('gerar_despesas_imovel', 'gerar_despesas', fallback='gerar_despesas_imovel'),
        name='gerar_despesas_imovel'
    ),

    # Contratos (placeholders em views)
    path('contratos/', views.lista_contratos, name='lista_contratos'),
    path('contratos/adicionar/', views.adicionar_contrato, name='adicionar_contrato'),
    path('contratos/<int:contrato_id>/', views.detalhes_contrato, name='detalhes_contrato'),
    path('ajax/imoveis-por-cliente/', views.ajax_imoveis_por_cliente, name='ajax_imoveis_por_cliente'),

    # Cobranças e despesas
    path('cobrancas/<int:cobranca_id>/marcar-paga/', views.marcar_cobranca_paga, name='marcar_cobranca_paga'),
    path('cobrancas/<int:cobranca_id>/aplicar-multa/', views.aplicar_multa, name='aplicar_multa'),
    path('despesas/<int:despesa_id>/marcar-paga/', views.marcar_despesa_paga, name='marcar_despesa_paga'),

    # Índices e rotinas
    path('indices/atualizar/', views.atualizar_indices, name='atualizar_indices'),
    path('reajuste/aplicar/', views.reajustar_alugueis, name='reajustar_alugueis'),
    path('reajuste/desfazer/', views.desfazer_reajuste_hoje, name='desfazer_reajuste_hoje'),
    path('gerar-tudo/', views.gerar_tudo_view, name='gerar_tudo'),

    # Repasses
    path('historico/pagamentos/', views.historico_pagamentos, name='historico_pagamentos'),
    path('historico/repasses/', views.historico_repasses, name='historico_repasses'),
    path('repasses/', views.repasse_clientes, name='repasse_clientes'),
    path('repasses/<int:cliente_id>/marcar/', views.marcar_repassado, name='marcar_repassado'),
    path('repasses/<int:historico_id>/iniciar/', views.iniciar_repasse, name='iniciar_repasse'),
    path('historico/pagamentos/reverter/<int:historico_id>/', views.reverter_historico_pagamento, name='reverter_historico_pagamento'),
    path('historico/pagamentos/reverter-bulk/', views.reverter_historico_bulk, name='reverter_historico_bulk'),
    path('contratos/<int:contrato_id>/editar/', views.editar_contrato, name='editar_contrato'),
    path('tx-adm/', views.tx_adm, name='tx_adm'),
]
