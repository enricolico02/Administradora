
from django.db.models import Q
from django.forms import modelform_factory
from .models import AuditLog, ReceitaAdministracao
from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.contrib.auth import logout
from django.views.decorators.csrf import csrf_protect
from django.contrib.auth.decorators import login_required, user_passes_test
from django.views.decorators.http import require_POST, require_http_methods
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse
from datetime import date, timedelta, datetime
from calendar import monthrange
from imoveis.models import Imovel, Despesa
from contratos.models import Contrato, CobrancaMensal, PagamentoHistorico
from clientes.models import Cliente
from django.shortcuts import render, get_object_or_404
from datetime import date, timedelta, datetime
from django.contrib.auth.decorators import user_passes_test
from django.views.decorators.http import require_http_methods
from calendar import monthrange
from contratos.models import Contrato
from clientes.models import Cliente
from imoveis.models import Imovel
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from contratos.models import CobrancaMensal
from django.views.decorators.http import require_POST
from dashboard.utils import gerar_link_whatsapp, gerar_link_email

# Para validação de next (redirect seguro)
from django.utils.http import url_has_allowed_host_and_scheme

# Helper para admin
def eh_admin(user):
    return user.is_superuser

# Formata Decimal/float no padrão brasileiro: 1.234,56
def br_money(value):
    """
    Formata Decimal/float no padrão brasileiro: 1.234,56.
    """
    if value is None:
        value = 0
    s = f"{float(value):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


# ========== LOGIN VIEW ==========
@csrf_protect
def login_view(request):
    # Se já está logado, vai direto para o painel
    if request.user.is_authenticated:
        return redirect('painel')

    error = None
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect('painel')
        else:
            error = 'Usuário ou senha inválidos.'

    # Tenta renderizar template se existir; caso não, devolve HTML simples
    try:
        return render(request, 'dashboard/login.html', {'error': error})
    except Exception:
        html = f"""
        <!doctype html>
        <html lang='pt-br'><head><meta charset='utf-8'><title>Login</title>
        <style>body{{font-family:Arial,sans-serif;padding:24px;}}</style></head><body>
        <h1>Login</h1>
        {('<div style="color:#b00;">'+error+'</div>') if error else ''}
        <form method='post'>
          {{csrf_input}}
          <div><label>Usuário: <input name='username' required></label></div>
          <div><label>Senha: <input type='password' name='password' required></label></div>
          <button type='submit'>Entrar</button>
        </form>
        </body></html>
        """
        # Inserir token CSRF corretamente
        from django.middleware.csrf import get_token
        csrf_token = get_token(request)
        html = html.replace('{csrf_input}', f"<input type='hidden' name='csrfmiddlewaretoken' value='{csrf_token}'>")
        return HttpResponse(html)

# ========== LOGOUT VIEW ==========
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
@login_required
def logout_view(request):
    logout(request)
    return redirect('login')

# ===== GERAR CONTAS A PAGAR GLOBAL (ADMIN) =====
from calendar import monthrange

# Helper para gerar contas a pagar do mês atual para TODOS os imóveis
def _gerar_contas_pagar_mes_atual():
    """
    Gera despesas (contas a pagar) para o mês atual para TODOS os imóveis.
    Retorna o total de despesas criadas.
    """
    hoje = date.today()
    ano = hoje.year
    mes = hoje.month
    ultimo = monthrange(ano, mes)[1]

    data_ref = date(ano, mes, 1)

    criadas_total = 0

    from contratos.models import Contrato
    def _contrato_vigente_para(imovel, ref_date):
        return (Contrato.objects
                .filter(imovel=imovel, data_inicio__lte=ref_date, data_fim__gte=ref_date)
                .order_by('-data_inicio')
                .first())

    def criar(imovel, tipo, valor, dia):
        nonlocal criadas_total
        if not valor or valor <= 0 or not dia:
            return
        dia = int(dia)
        dia = min(max(dia, 1), ultimo)
        dt = date(ano, mes, dia)
        if not Despesa.objects.filter(imovel=imovel, tipo=tipo, data__year=ano, data__month=mes).exists():
            Despesa.objects.create(
                imovel=imovel,
                descricao=f'{tipo.title().replace("_"," ")} {mes:02d}/{ano}',
                valor=valor,
                data=dt,
                tipo=tipo,
                pago=False,
            )
            criadas_total += 1

    for imovel in Imovel.objects.all():
        vigente = _contrato_vigente_para(imovel, data_ref)

        # CONDOMINIO
        if not (vigente and getattr(vigente, 'pagador_condominio', 'PROPRIETARIO') == 'INQUILINO'):
            criar(imovel, 'CONDOMINIO', getattr(imovel, 'valor_condominio', 0), getattr(imovel, 'dia_condominio', None))

        # IPTU
        if not (vigente and getattr(vigente, 'pagador_iptu', 'PROPRIETARIO') == 'INQUILINO'):
            criar(imovel, 'IPTU', getattr(imovel, 'valor_iptu', 0), getattr(imovel, 'dia_iptu', None))

        # IPTU_VAGA (se houver valor)
        valor_iptu_vaga = getattr(imovel, 'valor_iptu_vaga', None)
        if valor_iptu_vaga:
            if not (vigente and getattr(vigente, 'pagador_iptu_vaga', 'PROPRIETARIO') == 'INQUILINO'):
                criar(imovel, 'IPTU_VAGA', valor_iptu_vaga, getattr(imovel, 'dia_iptu', None))

    return criadas_total

# Gera contas a pagar para TODOS os imóveis do mês atual (admin only)
@login_required
@user_passes_test(eh_admin)
@require_POST
def gerar_contas_pagar_global(request):
    hoje = date.today()
    mes = hoje.month
    ano = hoje.year
    criadas_total = _gerar_contas_pagar_mes_atual()
    if criadas_total:
        messages.success(request, f'{criadas_total} conta(s) a pagar gerada(s) para {mes:02d}/{ano}.')
    else:
        messages.info(request, 'Nenhuma conta gerada (já existem para este mês ou valores/dias não definidos).')
    return redirect('painel')

# View combinada: gerar cobranças e contas a pagar
from contratos.utils import gerar_cobrancas_mensais

# ===== Redirect helper for 'next' param =====
def _redirect_next(request, fallback_name='painel'):
    next_url = request.POST.get('next') or request.GET.get('next')
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect(fallback_name)


# View combinada: gerar cobranças e contas a pagar
@login_required
@user_passes_test(eh_admin)
@require_POST
def gerar_tudo_view(request):
    # 1) Aluguéis
    gerar_cobrancas_mensais()
    # 2) Contas a pagar
    criadas_total = _gerar_contas_pagar_mes_atual()
    # Mensagem única
    if criadas_total:
        messages.success(request, f'Cobranças geradas e {criadas_total} conta(s) a pagar criada(s).')
    else:
        messages.success(request, 'Cobranças geradas. Nenhuma conta a pagar adicional (já existiam ou dados ausentes).')
    return _redirect_next(request, 'painel')
from decimal import Decimal, ROUND_HALF_UP
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from imoveis.models import Despesa
from django.utils import timezone
from contratos.models import PagamentoHistorico
from django.db.models import Q



# GERA LINK DE WHATSAPP
def gerar_link_whatsapp(contrato):
    telefone = contrato.inquilino.telefone
    mensagem = f"Olá, lembrando que seu aluguel vence no dia {contrato.dia_vencimento}. Valor: R$ {contrato.valor_aluguel:.2f}."
    return f"https://api.whatsapp.com/send?phone=55{telefone}&text={mensagem.replace(' ', '%20')}"


# GERA LINK DE EMAIL
def gerar_link_email(contrato):
    email = contrato.inquilino.email
    assunto = "Aviso de vencimento do aluguel"
    mensagem = f"Olá, lembrando que seu aluguel vence no dia {contrato.dia_vencimento}. Valor: R$ {contrato.valor_aluguel:.2f}."
    return f"mailto:{email}?subject={assunto}&body={mensagem.replace(' ', '%20')}"


from datetime import date, timedelta
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from contratos.models import Contrato, CobrancaMensal
from dashboard.utils import gerar_link_whatsapp, gerar_link_email

# Helper: próximos 7 dias úteis
def proximos_sete_dias_uteis(inicio=None):
    """Retorna um set de datas (date) contendo os próximos 7 dias úteis (seg-sex), incluindo hoje."""
    if inicio is None:
        inicio = date.today()
    dias = set()
    d = inicio
    while len(dias) < 7:
        if d.weekday() < 5:  # 0=segunda .. 4=sexta
            dias.add(d)
        d += timedelta(days=1)
    return dias

# PAINEL PRINCIPAL
@login_required
def painel(request):
    hoje = date.today()
    alerta_dias = 7
    contratos_vencendo = []
    receita_mensal = 0

    for contrato in Contrato.objects.all():
        try:
            venc = date(hoje.year, hoje.month, contrato.dia_vencimento)
        except ValueError:
            proximo_mes = hoje.replace(day=28) + timedelta(days=4)
            ultimo_dia_mes = proximo_mes - timedelta(days=proximo_mes.day)
            venc = ultimo_dia_mes

        if venc < hoje:
            try:
                if hoje.month == 12:
                    venc = date(hoje.year + 1, 1, contrato.dia_vencimento)
                else:
                    venc = date(hoje.year, hoje.month + 1, contrato.dia_vencimento)
            except ValueError:
                proximo_mes = (hoje.replace(day=28) + timedelta(days=35)).replace(day=1)
                venc = proximo_mes - timedelta(days=1)

        dias = (venc - hoje).days
        if 0 <= dias <= alerta_dias:
            contratos_vencendo.append({
                'contrato': contrato,
                'vencimento': venc,
                'link_whatsapp': gerar_link_whatsapp(contrato),
                'link_email': gerar_link_email(contrato),
            })

        if contrato.data_inicio <= hoje <= contrato.data_fim:
            receita_mensal += contrato.valor_aluguel

    # 🧾 Situação das cobranças do mês atual
    status_cobrancas = {
        'pendente': [],
        'atrasado': [],
        'pago': []
    }

    for contrato in Contrato.objects.all():
        cobranca = CobrancaMensal.objects.filter(
            contrato=contrato,
            mes=hoje.month,
            ano=hoje.year
        ).first()

        if cobranca:
            item = {
                'contrato': contrato,
                'inquilino': contrato.inquilino.nome,
                'vencimento': cobranca.data_vencimento,
                'valor': cobranca.valor,
                'status': cobranca.status,
                'data_pagamento': cobranca.data_pagamento,
                'id': cobranca.id,
            }
            status = cobranca.status.lower()
            if status in status_cobrancas:
                status_cobrancas[status].append(item)

    # 🧾 Despesas do mês atual (CONDOMINIO/IPTU/IPTU_VAGA)
    despesas_status = {
        'pendente': [],
        'atrasada': [],
        'pago': []
    }

    despesas_mes = Despesa.objects.select_related('imovel').filter(
        data__year=hoje.year,
        data__month=hoje.month,
    )

    for d in despesas_mes:
        item = {
            'id': d.id,
            'imovel': d.imovel,
            'tipo': d.tipo,
            'valor': d.valor,
            'vencimento': d.data,
            'data_pagamento': d.data_pagamento,
            'pago': d.pago,
        }
        if d.pago:
            despesas_status['pago'].append(item)
        else:
            if d.data and d.data < hoje:
                despesas_status['atrasada'].append(item)
            else:
                despesas_status['pendente'].append(item)

    # --- Indicadores do dia (vencimentos de hoje, não pagos) ---
    today = timezone.localdate()

    # Aluguéis (cobranças) que vencem hoje e não pagos
    alugueis_hoje_qs = CobrancaMensal.objects.filter(
        data_vencimento=today, status__in=['PENDENTE', 'ATRASADO']
    )

    # Contas a pagar (despesas) que vencem hoje e não pagas
    despesas_hoje_qs = Despesa.objects.filter(
        data=today, pago=False
    )

    qtd_alugueis_hoje = alugueis_hoje_qs.count()
    qtd_cobrancas_hoje = despesas_hoje_qs.count()

    total_alugueis_hoje = alugueis_hoje_qs.aggregate(total=Sum('valor'))['total'] or 0
    total_despesas_hoje = despesas_hoje_qs.aggregate(total=Sum('valor'))['total'] or 0
    caixa_hoje = (total_alugueis_hoje or 0) + (total_despesas_hoje or 0)

    # 🚨 Contratos com data_fim em até 30 dias
    fim_alerta = hoje + timedelta(days=30)
    contratos_a_vencer_raw = Contrato.objects.filter(data_fim__range=(hoje, fim_alerta))
    contratos_a_vencer = []

    for contrato in contratos_a_vencer_raw:
        dias_restantes = (contrato.data_fim - hoje).days
        contratos_a_vencer.append({
            'contrato': contrato,
            'dias_restantes': dias_restantes,
        })

    # Auditoria: logs do dia para superuser
    audit_logs = None
    if request.user.is_superuser:
        today = timezone.localdate()
        audit_logs = (
            AuditLog.objects.select_related("actor")
            .filter(created_at__date=today)
            .order_by("-created_at")[:50]
        )

    # AGORA DEFINIMOS O CONTEXTO
    context = {
        'contratos_vencendo': contratos_vencendo,
        'receita_mensal': receita_mensal,
        'total_clientes': Cliente.objects.count(),
        'total_imoveis': Imovel.objects.count(),
        'hoje': hoje,
        'status_cobrancas': status_cobrancas,
        'despesas_status': despesas_status,
        'contratos_a_vencer': contratos_a_vencer,
        # Indicadores do dia
        'qtd_alugueis_hoje': qtd_alugueis_hoje,
        'qtd_cobrancas_hoje': qtd_cobrancas_hoje,
        'total_alugueis_hoje': total_alugueis_hoje,
        'total_despesas_hoje': total_despesas_hoje,
        'caixa_hoje': caixa_hoje,
        # Formatações BR
        'receita_mensal_fmt': br_money(receita_mensal),
        'total_alugueis_hoje_fmt': br_money(total_alugueis_hoje),
        'total_despesas_hoje_fmt': br_money(total_despesas_hoje),
        'caixa_hoje_fmt': br_money(caixa_hoje),
        'audit_logs': audit_logs,
    }

    return render(request, 'dashboard/painel.html', context)


# HISTÓRICO DE PAGAMENTOS (aluguel e contas a pagar)

from django.shortcuts import render
from django.db.models import Q
from datetime import datetime

from django.shortcuts import render

def historico_pagamentos(request):
    """Histórico unificado vindo de PagamentoHistorico, com filtros e template."""
    # --- Filtros (GET) ---
    dp_ini = request.GET.get('dp_ini', '').strip()
    dp_fim = request.GET.get('dp_fim', '').strip()
    dia_unico = request.GET.get('dia', '').strip()
    termo_imovel = request.GET.get('imovel', '').strip()
    inquilino_id_sel = request.GET.get('inquilino_id', '').strip()
    proprietario_id_sel = request.GET.get('proprietario_id', '').strip()
    tipo_despesa_sel = request.GET.get('tipo', '').strip()            # só para despesas
    tipo_registro = request.GET.get('tipo_registro', 'todos').strip() # 'todos'|'cobrancas'|'despesas'

    if dia_unico and not dp_ini and not dp_fim:
        dp_ini = dp_fim = dia_unico

    # --- Opções para selects ---
    inquilinos_opts, proprietarios_opts, tipos_despesa_opts = [], [], []
    try:
        from inquilinos.models import Inquilino
        inquilinos_opts = list(Inquilino.objects.order_by('nome').values_list('id', 'nome'))
    except Exception:
        pass
    try:
        from clientes.models import Cliente
        proprietarios_opts = list(Cliente.objects.order_by('nome').values_list('id', 'nome'))
    except Exception:
        pass
    try:
        from imoveis.models import Despesa
        tipos_despesa_opts = list(
            Despesa.objects.exclude(tipo__isnull=True).exclude(tipo='')
            .values_list('tipo', flat=True).distinct().order_by('tipo')
        )
    except Exception:
        tipos_despesa_opts = []

    # --- Query principal: PagamentoHistorico ---
    try:
        from contratos.models import PagamentoHistorico
    except Exception:
        PagamentoHistorico = None

    historicos = []
    if PagamentoHistorico:
        qs = (PagamentoHistorico.objects
              .select_related('imovel', 'contrato', 'inquilino', 'proprietario', 'marcado_por'))

        if dp_ini:
            qs = qs.filter(data_pagamento__gte=dp_ini)
        if dp_fim:
            qs = qs.filter(data_pagamento__lte=dp_fim)
        if termo_imovel:
            qs = qs.filter(imovel__endereco__icontains=termo_imovel)
        if inquilino_id_sel and inquilino_id_sel.isdigit():
            qs = qs.filter(inquilino__id=int(inquilino_id_sel))
        if proprietario_id_sel and proprietario_id_sel.isdigit():
            qs = qs.filter(proprietario__id=int(proprietario_id_sel))
        if tipo_despesa_sel:
            qs = qs.filter(tipo=tipo_despesa_sel)
        if tipo_registro == 'cobrancas':
            qs = qs.filter(tipo='ALUGUEL')
        elif tipo_registro == 'despesas':
            qs = qs.exclude(tipo='ALUGUEL')

        historicos = list(qs.order_by('-data_pagamento', '-id'))

    context = {
        'historicos': historicos,
        'dp_ini': dp_ini, 'dp_fim': dp_fim, 'dia_unico': dia_unico, 'termo_imovel': termo_imovel,
        'inquilino_id_sel': inquilino_id_sel, 'proprietario_id_sel': proprietario_id_sel,
        'tipo_despesa_sel': tipo_despesa_sel, 'tipo_registro': tipo_registro,
        'inquilinos_opts': inquilinos_opts, 'proprietarios_opts': proprietarios_opts,
        'tipos_despesa_opts': tipos_despesa_opts,
    }

    return render(request, 'dashboard/historico_pagamentos.html', context)
# Helper para reverter histórico de pagamento (um item)
def _reverter_historico_obj(h: PagamentoHistorico) -> bool:
    """Aplica a reversão para um único registro de histórico. Retorna True se reverteu."""
    revertido = False
    if h.tipo == 'ALUGUEL' and h.contrato:
        cobranca = None
        if h.data_vencimento:
            cobranca = CobrancaMensal.objects.filter(
                contrato=h.contrato,
                data_vencimento=h.data_vencimento
            ).first()
        if not cobranca and h.data_vencimento:
            cobranca = CobrancaMensal.objects.filter(
                contrato=h.contrato,
                mes=h.data_vencimento.month,
                ano=h.data_vencimento.year
            ).first()
        if cobranca:
            cobranca.status = 'PENDENTE'
            cobranca.data_pagamento = None
            cobranca.save()
            revertido = True
    else:
        despesa = None
        if h.imovel and h.data_vencimento:
            despesa = Despesa.objects.filter(
                imovel=h.imovel,
                tipo=h.tipo,
                data=h.data_vencimento,
                valor=h.valor
            ).first()
            if not despesa:
                despesa = Despesa.objects.filter(
                    imovel=h.imovel,
                    tipo=h.tipo,
                    data=h.data_vencimento
                ).first()
        if despesa:
            despesa.pago = False
            despesa.data_pagamento = None
            despesa.save()
            revertido = True
    return revertido

@login_required
@user_passes_test(eh_admin)
@require_POST
def reverter_historico_pagamento(request, historico_id):
    h = get_object_or_404(PagamentoHistorico, id=historico_id)
    if _reverter_historico_obj(h):
        h.delete()
        messages.success(request, 'Pagamento revertido com sucesso. O item voltou a ficar pendente.')
    else:
        messages.error(request, 'Não foi possível reverter: não encontrei o registro original correspondente.')
    return redirect('historico_pagamentos')

# Bulk reversão de histórico de pagamentos
@login_required
@user_passes_test(eh_admin)
@require_POST
def reverter_historico_bulk(request):
    ids = request.POST.getlist('ids')
    ok = 0
    fail = 0
    for sid in ids:
        try:
            h = PagamentoHistorico.objects.get(id=sid)
            if _reverter_historico_obj(h):
                h.delete()
                ok += 1
            else:
                fail += 1
        except PagamentoHistorico.DoesNotExist:
            fail += 1
    if ok:
        messages.success(request, f'{ok} pagamento(s) revertido(s).')
    if fail:
        messages.warning(request, f'{fail} item(ns) não puderam ser revertidos.')
    return redirect('historico_pagamentos')

# Helper para reverter histórico de pagamento (um item)
def _reverter_historico_obj(h: PagamentoHistorico) -> bool:
    """Aplica a reversão para um único registro de histórico. Retorna True se reverteu."""
    revertido = False
    if h.tipo == 'ALUGUEL' and h.contrato:
        cobranca = None
        if h.data_vencimento:
            cobranca = CobrancaMensal.objects.filter(
                contrato=h.contrato,
                data_vencimento=h.data_vencimento
            ).first()
        if not cobranca and h.data_vencimento:
            cobranca = CobrancaMensal.objects.filter(
                contrato=h.contrato,
                mes=h.data_vencimento.month,
                ano=h.data_vencimento.year
            ).first()
        if cobranca:
            cobranca.status = 'PENDENTE'
            cobranca.data_pagamento = None
            cobranca.save()
            revertido = True
    else:
        despesa = None
        if h.imovel and h.data_vencimento:
            despesa = Despesa.objects.filter(
                imovel=h.imovel,
                tipo=h.tipo,
                data=h.data_vencimento,
                valor=h.valor
            ).first()
            if not despesa:
                despesa = Despesa.objects.filter(
                    imovel=h.imovel,
                    tipo=h.tipo,
                    data=h.data_vencimento
                ).first()
        if despesa:
            despesa.pago = False
            despesa.data_pagamento = None
            despesa.save()
            revertido = True
    return revertido

@login_required
@user_passes_test(eh_admin)
@require_POST
def reverter_historico_pagamento(request, historico_id):
    h = get_object_or_404(PagamentoHistorico, id=historico_id)
    if _reverter_historico_obj(h):
        h.delete()
        messages.success(request, 'Pagamento revertido com sucesso. O item voltou a ficar pendente.')
    else:
        messages.error(request, 'Não foi possível reverter: não encontrei o registro original correspondente.')
    return redirect('historico_pagamentos')

# Bulk reversão de histórico de pagamentos
@login_required
@user_passes_test(eh_admin)
@require_POST
def reverter_historico_bulk(request):
    ids = request.POST.getlist('ids')
    ok = 0
    fail = 0
    for sid in ids:
        try:
            h = PagamentoHistorico.objects.get(id=sid)
            if _reverter_historico_obj(h):
                h.delete()
                ok += 1
            else:
                fail += 1
        except PagamentoHistorico.DoesNotExist:
            fail += 1
    if ok:
        messages.success(request, f'{ok} pagamento(s) revertido(s).')
    if fail:
        messages.warning(request, f'{fail} item(ns) não puderam ser revertidos.')
    return redirect('historico_pagamentos')
#COBRANCA PAINEL
from contratos.utils import gerar_cobrancas_mensais

@login_required
def gerar_cobrancas_view(request):
    gerar_cobrancas_mensais()
    messages.success(request, "Cobranças do mês geradas com sucesso!")
    return redirect('painel')


#MARCAR COBRANCA

@login_required
@require_POST
def marcar_cobranca_paga(request, cobranca_id):
    try:
        cobranca = CobrancaMensal.objects.get(id=cobranca_id)
        cobranca.status = 'PAGO'
        cobranca.data_pagamento = date.today()
        cobranca.save()
        # --- Registrar no histórico de pagamentos (aluguel) ---
        try:
            contrato = cobranca.contrato
            hist = PagamentoHistorico.objects.create(
                imovel=contrato.imovel,
                contrato=contrato,
                inquilino=contrato.inquilino,
                proprietario=contrato.cliente,  # proprietário
                tipo='ALUGUEL',
                descricao=f'Aluguel {cobranca.mes:02d}/{cobranca.ano}',
                valor=cobranca.valor,
                data_vencimento=cobranca.data_vencimento,
                data_pagamento=cobranca.data_pagamento or timezone.now().date(),
                marcado_por=request.user if request.user.is_authenticated else None,
            )
            # Receita da administradora (taxa de administração)
            try:
                perc = getattr(contrato, 'taxa_administracao', 0) or 0
                try:
                    perc = Decimal(str(perc))
                except Exception:
                    perc = Decimal('0')
                base = Decimal(str(hist.valor or 0))
                taxa_valor = (base * (perc / Decimal('100'))).quantize(Decimal('0.01'))
                if perc > 0:
                    ReceitaAdministracao.objects.get_or_create(
                        historico=hist,
                        defaults={
                            'contrato': contrato,
                            'percentual': perc,
                            'base_calculo': base,
                            'valor': taxa_valor,
                        }
                    )
            except Exception as e:
                print(f'[receita_adm] Falhou ao registrar taxa de administração: {e}')
        except Exception as e:
            # opcional: troque por logging se preferir
            print(f'[historico] Falhou ao registrar pagamento no histórico: {e}')
        # --- fim histórico ---
        messages.success(request, "Cobrança marcada como paga com sucesso.")
    except CobrancaMensal.DoesNotExist:
        messages.error(request, "Cobrança não encontrada.")
    return _redirect_next(request, 'painel')

# ===== NOVA VIEW: marcar_despesa_paga =====
from django.utils.decorators import method_decorator

@login_required
@require_POST
def marcar_despesa_paga(request, despesa_id):
    despesa = get_object_or_404(Despesa, id=despesa_id)
    if not getattr(despesa, 'pago', False):
        despesa.pago = True
        despesa.data_pagamento = date.today()
        despesa.save()
        # Registrar no histórico como conta (condomínio/IPTU/IPTU_VAGA)
        try:
            PagamentoHistorico.objects.create(
                imovel=despesa.imovel,
                contrato=None,
                inquilino=None,
                proprietario=getattr(despesa.imovel, 'cliente', None),
                tipo=despesa.tipo,  # 'CONDOMINIO' | 'IPTU' | 'IPTU_VAGA'
                descricao=despesa.descricao,
                valor=despesa.valor,
                data_vencimento=despesa.data,
                data_pagamento=despesa.data_pagamento,
                marcado_por=request.user if request.user.is_authenticated else None,
            )
        except Exception as e:
            print(f'[historico] Falhou ao registrar despesa no histórico: {e}')
        messages.success(request, 'Despesa marcada como paga e registrada no histórico.')
    else:
        messages.info(request, 'Esta despesa já estava marcada como paga.')
    return _redirect_next(request, 'painel')
# ===== RELATORIOS VIEW =====

from datetime import timedelta, date
from django.contrib.auth.decorators import login_required

@login_required
def relatorios(request):
    hoje = date.today()
    limite = hoje + timedelta(days=7)

    # Cobrancas (aluguéis)
    cobrancas_qs = (
        CobrancaMensal.objects
        .select_related('contrato', 'contrato__inquilino', 'contrato__imovel')
    )

    alugueis_a_pagar = []
    for c in cobrancas_qs.filter(status='PENDENTE', data_vencimento__range=(hoje, limite)):
        dias = (c.data_vencimento - hoje).days
        # classe de semáforo para template
        if dias is None:
            classe = ''
        elif 5 <= dias <= 7:
            classe = 'due-5-7'
        elif 2 <= dias <= 4:
            classe = 'due-2-4'
        elif dias == 1:
            classe = 'due-1'
        elif dias == 0:
            classe = 'due-0'
        else:
            classe = ''
        alugueis_a_pagar.append({
            'id': c.id,
            'contrato': c.contrato,
            'inquilino': c.contrato.inquilino,
            'vencimento': c.data_vencimento,
            'dias': dias,
            'valor': c.valor,
            'classe': classe,
        })

    alugueis_atrasados = []
    for c in (cobrancas_qs.filter(status='ATRASADO') | cobrancas_qs.filter(status='PENDENTE', data_vencimento__lt=hoje)):
        alugueis_atrasados.append({
            'id': c.id,
            'contrato': c.contrato,
            'inquilino': c.contrato.inquilino,
            'vencimento': c.data_vencimento,
            'valor': c.valor,
        })

    # Despesas (contas a pagar)
    despesas_qs = Despesa.objects.select_related('imovel', 'imovel__cliente')

    contas_a_pagar = []
    for d in despesas_qs.filter(pago=False, data__range=(hoje, limite)):
        dias = (d.data - hoje).days if d.data else None
        # classe de semáforo para template
        if dias is None:
            classe = ''
        elif 5 <= dias <= 7:
            classe = 'due-5-7'
        elif 2 <= dias <= 4:
            classe = 'due-2-4'
        elif dias == 1:
            classe = 'due-1'
        elif dias == 0:
            classe = 'due-0'
        else:
            classe = ''
        contas_a_pagar.append({
            'id': d.id,
            'imovel': d.imovel,
            'tipo': d.tipo,
            'vencimento': d.data,
            'dias': dias,
            'valor': d.valor,
            'classe': classe,
        })

    contas_atrasadas = []
    for d in despesas_qs.filter(pago=False, data__lt=hoje):
        contas_atrasadas.append({
            'id': d.id,
            'imovel': d.imovel,
            'tipo': d.tipo,
            'vencimento': d.data,
            'valor': d.valor,
        })

    # utilidades comunicação
    def _digits(s):
        return ''.join(ch for ch in (s or '') if ch.isdigit())

    def wpp_link(phone_digits, message):
        if not phone_digits:
            return None
        return f"https://api.whatsapp.com/send?phone=55{phone_digits}&text={message.replace(' ', '%20')}"

    def mail_link(email, subject, body):
        if not email:
            return None
        return f"mailto:{email}?subject={subject}&body={body.replace(' ', '%20')}"

    def msg_apagar(dt, valor):
        return f"Olá! Lembrete de vencimento em {dt.strftime('%d/%m/%Y')}. Valor: R$ {valor:.2f}."

    def msg_atraso(dt, valor):
        return f"Olá! Seu pagamento venceu em {dt.strftime('%d/%m/%Y')}. Valor pendente: R$ {valor:.2f}."

    for item in alugueis_a_pagar:
        inq = item['inquilino']
        tel = _digits(getattr(inq, 'telefone', ''))
        email = getattr(inq, 'email', '')
        texto = msg_apagar(item['vencimento'], item['valor'])
        item['wpp'] = wpp_link(tel, texto)
        item['mail'] = mail_link(email, 'Aviso de vencimento', texto)

    for item in alugueis_atrasados:
        inq = item['inquilino']
        tel = _digits(getattr(inq, 'telefone', ''))
        email = getattr(inq, 'email', '')
        texto = msg_atraso(item['vencimento'], item['valor'])
        item['wpp'] = wpp_link(tel, texto)
        item['mail'] = mail_link(email, 'Pagamento em atraso', texto)

    for item in contas_a_pagar:
        cli = getattr(item['imovel'], 'cliente', None)
        tel = _digits(getattr(cli, 'telefone', '')) if cli else ''
        email = getattr(cli, 'email', '') if cli else ''
        texto = msg_apagar(item['vencimento'], item['valor'])
        item['wpp'] = wpp_link(tel, texto)
        item['mail'] = mail_link(email, 'Lembrete de vencimento', texto)

    for item in contas_atrasadas:
        cli = getattr(item['imovel'], 'cliente', None)
        tel = _digits(getattr(cli, 'telefone', '')) if cli else ''
        email = getattr(cli, 'email', '') if cli else ''
        texto = msg_atraso(item['vencimento'], item['valor'])
        item['wpp'] = wpp_link(tel, texto)
        item['mail'] = mail_link(email, 'Conta em atraso', texto)

    return render(request, 'dashboard/relatorios.html', {
        'hoje': hoje,
        'alugueis_a_pagar': alugueis_a_pagar,
        'contas_a_pagar': contas_a_pagar,
        'alugueis_atrasados': alugueis_atrasados,
        'contas_atrasadas': contas_atrasadas,
    })


# ===== EXTRATO REPASSES CLIENTE =====
from decimal import Decimal
from django.utils.html import escape
from django.db import models

@login_required
def extrato_repasses_cliente(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)

    # Coleta do histórico (aluguéis e despesas) associados ao proprietário
    historicos = (
        PagamentoHistorico.objects
        .select_related('imovel', 'contrato', 'inquilino')
        .filter(proprietario=cliente)
        .order_by('-data_pagamento', '-id')
    )

    # Totais por tipo
    totais = {}
    total_entradas = Decimal('0.00')
    total_saidas = Decimal('0.00')

    for h in historicos:
        valor = h.valor or Decimal('0.00')
        tipo = h.tipo or 'OUTROS'
        if tipo not in totais:
            totais[tipo] = Decimal('0.00')
        totais[tipo] += valor

        # Convenção: ALUGUEL = entrada; demais tipos (CONDOMINIO/IPTU/IPTU_VAGA etc.) tratamos como saída
        if (h.tipo or '').upper() == 'ALUGUEL':
            total_entradas += valor
        else:
            total_saidas += valor

    saldo = total_entradas - total_saidas

    # HTML simples (evita depender de template "em construção")
    rows = []
    for h in historicos:
        imovel_txt = escape(getattr(h.imovel, 'endereco', '') or '-')
        inq_txt = escape(getattr(h.inquilino, 'nome', '') or '-')
        contrato_id = getattr(h.contrato, 'id', None)
        contrato_link = f"/dashboard/contratos/{contrato_id}/" if contrato_id else '#'
        rows.append(f"""
            <tr>
                <td>{(h.data_pagamento or h.data_vencimento or '').strftime('%d/%m/%Y') if (h.data_pagamento or h.data_vencimento) else '-'}</td>
                <td>{escape(h.tipo or '-')}</td>
                <td>{imovel_txt}</td>
                <td>{inq_txt}</td>
                <td style="text-align:right;">R$ {float(h.valor or 0):,.2f}</td>
                <td><a href="{contrato_link}">{'Ver contrato' if contrato_id else '-'}</a></td>
            </tr>
        """)

    tot_rows = "".join(f"""
        <tr>
            <td colspan="4" style="text-align:right;"><strong>{escape(tipo)}</strong></td>
            <td style="text-align:right;"><strong>R$ {float(v):,.2f}</strong></td>
            <td></td>
        </tr>
    """ for tipo, v in sorted(totais.items()))

    html = f"""
    <!doctype html>
    <html lang="pt-br">
    <head>
      <meta charset="utf-8">
      <title>Extrato – {escape(cliente.nome)}</title>
      <style>
        body {{ font-family: Arial, sans-serif; background:#f7f8fb; margin:0; }}
        header {{ background:#0a3d62; color:#fff; padding:16px 24px; }}
        .container {{ max-width: 1100px; margin: 24px auto; background:#fff; padding:24px; border-radius:8px; box-shadow:0 2px 10px rgba(0,0,0,.06); }}
        h1 {{ margin:0; font-size:20px; }}
        table {{ width:100%; border-collapse: collapse; margin-top: 12px; }}
        th, td {{ padding: 10px; border-bottom: 1px solid #eee; }}
        th {{ text-align:left; background:#fafafa; }}
        .grid {{ display:grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-top:8px; }}
        .card {{ background:#fafafa; padding:12px; border:1px solid #eee; border-radius:6px; }}
        .badge {{ background:#0a3d62; color:#fff; padding:2px 8px; border-radius:999px; font-size:12px; }}
        a.btn {{ display:inline-block; background:#0a3d62; color:#fff; padding:8px 12px; border-radius:6px; text-decoration:none; }}
      </style>
    </head>
    <body>
      <header>
        <h1>Extrato do Cliente – {escape(cliente.nome)}</h1>
      </header>
      <div class="container">
        <div>
          <a class="btn" href="/dashboard/clientes/">← Voltar para clientes</a>
        </div>

        <div class="grid">
          <div class="card"><strong>Total de Entradas (Aluguéis):</strong><br> <span class="badge">R$ {float(total_entradas):,.2f}</span></div>
          <div class="card"><strong>Total de Saídas (Despesas):</strong><br> <span class="badge">R$ {float(total_saidas):,.2f}</span></div>
          <div class="card"><strong>Saldo:</strong><br> <span class="badge">R$ {float(saldo):,.2f}</span></div>
        </div>

        <h3 style="margin-top:24px;">Movimentações</h3>
        <table>
          <thead>
            <tr>
              <th>Data</th>
              <th>Tipo</th>
              <th>Imóvel</th>
              <th>Inquilino</th>
              <th style="text-align:right;">Valor</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {''.join(rows) if rows else '<tr><td colspan="6">Nenhuma movimentação encontrada.</td></tr>'}
          </tbody>
          <tfoot>
            {tot_rows}
          </tfoot>
        </table>
      </div>
    </body>
    </html>
    """
    return HttpResponse(html)


# APLICAR MULTA

from decimal import Decimal
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from contratos.models import CobrancaMensal

@login_required
@require_POST
def aplicar_multa(request, cobranca_id):
    cobranca = get_object_or_404(CobrancaMensal, id=cobranca_id)
    contrato = cobranca.contrato

    # DEBUG
    print('STATUS:', cobranca.status)
    print('MULTA APLICADA?', cobranca.aplicar_multa)

    if cobranca.status == 'ATRASADO' and not cobranca.aplicar_multa:
        # Garanta valores padrão se algum campo vier nulo
        valor_base = contrato.valor_aluguel or Decimal('0')
        multa_percent = contrato.multa
        try:
            multa_percent = Decimal(str(multa_percent)) if multa_percent is not None else Decimal('0')
        except Exception:
            multa_percent = Decimal('0')

        multa = (valor_base * (multa_percent / Decimal('100'))).quantize(Decimal('0.01'))
        cobranca.valor = (valor_base + multa).quantize(Decimal('0.01'))
        cobranca.aplicar_multa = True
        cobranca.save()
        messages.success(request, "Multa aplicada com sucesso.")
    else:
        messages.warning(request, "A multa já foi aplicada ou a cobrança não está marcada como atrasada.")

    return redirect('painel')





@login_required
def historico_repasses(request):
    """
    Compat: algumas templates usam {% url 'historico_repasses' %}.
    Até termos uma tela específica de histórico de repasses, redireciona para
    o Histórico de Pagamentos (que já existe e lista itens registrados).
    """
    return redirect('historico_pagamentos')


@login_required
# LEGACY: mantido para referência; não usado nas URLs.
def historico_pagamentos_legacy(request):
    """
    Histórico consolidado do que já foi marcado como PAGO.
    Mostra duas seções:
      1) Cobranças pagas (aluguéis)
      2) Despesas pagas (condomínio / IPTU / IPTU Vaga)
    A view evita quebrar caso algum app/model esteja ausente.
    """
    # Imports locais/seguros para evitar quebra quando apps não existem
    from django.utils.safestring import mark_safe
    from django.db.models import Q

    # ==== Filtros via GET ====
    dp_ini = request.GET.get('dp_ini', '').strip()        # data pagamento início (YYYY-MM-DD)
    dp_fim = request.GET.get('dp_fim', '').strip()        # data pagamento fim (YYYY-MM-DD)
    termo_imovel = request.GET.get('imovel', '').strip()
    termo_inquilino = request.GET.get('inquilino', '').strip()
    termo_proprietario = request.GET.get('proprietario', '').strip()
    mes_ref_filter = request.GET.get('mes_ref', '').strip()
    tipo_despesa = request.GET.get('tipo', '').strip()    # para despesas

    # Tenta importar modelos; se não existirem, usa listas vazias
    try:
        from contratos.models import Cobranca  # type: ignore
        has_cobranca = True
    except Exception:
        Cobranca = None  # type: ignore
        has_cobranca = False

    try:
        from imoveis.models import Despesa, Imovel  # type: ignore
        has_despesa = True
    except Exception:
        Despesa = None  # type: ignore
        Imovel = None   # type: ignore
        has_despesa = False

    # Helper para formatar valores como BRL de forma simples
    def brl(v):
        try:
            n = float(v or 0)
            return ("R$ {:,.2f}".format(n)).replace(",", "X").replace(".", ",").replace("X", ".")
        except Exception:
            return f"R$ {v}"

    # ==== Consulta: Cobranças pagas (aluguéis) ====
    cobrancas_rows = []
    if has_cobranca:
        qs = (
            Cobranca.objects
            .filter(pago=True)
            .select_related(
                'contrato',
                'contrato__imovel',
                'contrato__inquilino',
                'contrato__cliente',
            )
            .order_by('-data_pagamento', '-id')
        )
        # Filtros aplicados a cobranças
        if dp_ini:
            try:
                qs = qs.filter(data_pagamento__date__gte=dp_ini)
            except Exception:
                qs = qs.filter(data_pagamento__gte=dp_ini)
        if dp_fim:
            try:
                qs = qs.filter(data_pagamento__date__lte=dp_fim)
            except Exception:
                qs = qs.filter(data_pagamento__lte=dp_fim)
        if termo_imovel:
            qs = qs.filter(contrato__imovel__endereco__icontains=termo_imovel)
        if termo_inquilino:
            qs = qs.filter(contrato__inquilino__nome__icontains=termo_inquilino)
        if termo_proprietario:
            qs = qs.filter(contrato__cliente__nome__icontains=termo_proprietario)
        if mes_ref_filter:
            qs = qs.filter(Q(mes_referencia__icontains=mes_ref_filter) | Q(competencia__icontains=mes_ref_filter))
        for c in qs[:1000]:  # limite defensivo
            contrato = getattr(c, 'contrato', None)
            imovel = getattr(contrato, 'imovel', None)
            inq = getattr(contrato, 'inquilino', None)
            prop = getattr(contrato, 'cliente', None)
            mes_ref = getattr(c, 'mes_referencia', None) or getattr(c, 'competencia', None)
            data_pag = getattr(c, 'data_pagamento', None)
            data_pag_fmt = data_pag.strftime('%d/%m/%Y') if data_pag else '—'
            link_imovel = f"/dashboard/imoveis/{getattr(imovel,'id','')}/" if getattr(imovel, 'id', None) else "#"
            link_contrato = f"/dashboard/contratos/{getattr(contrato,'id','')}/" if getattr(contrato, 'id', None) else "#"
            inq_nome = getattr(inq, 'nome', '—')
            prop_nome = getattr(prop, 'nome', '—')
            end = getattr(imovel, 'endereco', '—')
            valor = brl(getattr(c, 'valor', 0))
            # Identifica usuário responsável pela marcação/edição
            user_edit = (
                getattr(c, 'atualizado_por', None)
                or getattr(c, 'marcado_por', None)
                or getattr(c, 'usuario_ultima_edicao', None)
                or getattr(c, 'usuario', None)
            )
            if user_edit and hasattr(user_edit, 'get_username'):
                user_edit = user_edit.get_username()
            elif user_edit and hasattr(user_edit, 'username'):
                user_edit = getattr(user_edit, 'username')
            elif not user_edit:
                user_edit = '—'
            rows = f"""
            <tr>
              <td><a href='{link_contrato}'>#{getattr(contrato,'id','—')}</a></td>
              <td><a href='{link_imovel}'>{end}</a></td>
              <td>{inq_nome}</td>
              <td>{prop_nome}</td>
              <td style='text-align:center'>{mes_ref or '—'}</td>
              <td style='text-align:right'>{valor}</td>
              <td style='text-align:center'>{data_pag_fmt}</td>
              <td style='text-align:center'>{user_edit}</td>
            </tr>
            """
            cobrancas_rows.append(rows)

    # ==== Consulta: Despesas pagas (condomínio/IPTU) ====
    despesas_rows = []
    if has_despesa:
        qs2 = (
            Despesa.objects
            .filter(pago=True)
            .select_related('imovel')
            .order_by('-data_pagamento', '-id')
        )
        # Filtros aplicados a despesas
        if dp_ini:
            try:
                qs2 = qs2.filter(data_pagamento__date__gte=dp_ini)
            except Exception:
                qs2 = qs2.filter(data_pagamento__gte=dp_ini)
        if dp_fim:
            try:
                qs2 = qs2.filter(data_pagamento__date__lte=dp_fim)
            except Exception:
                qs2 = qs2.filter(data_pagamento__lte=dp_fim)
        if termo_imovel:
            qs2 = qs2.filter(imovel__endereco__icontains=termo_imovel)
        if termo_proprietario:
            qs2 = qs2.filter(imovel__cliente__nome__icontains=termo_proprietario)
        if tipo_despesa:
            qs2 = qs2.filter(tipo__icontains=tipo_despesa)
        if mes_ref_filter:
            qs2 = qs2.filter(Q(data__icontains=mes_ref_filter))
        for d in qs2[:1000]:
            imovel = getattr(d, 'imovel', None)
            link_imovel = f"/dashboard/imoveis/{getattr(imovel,'id','')}/" if getattr(imovel, 'id', None) else "#"
            end = getattr(imovel, 'endereco', '—')
            tipo = getattr(d, 'tipo', '—')
            data_ref = getattr(d, 'data', None)
            data_ref_fmt = data_ref.strftime('%m/%Y') if data_ref else '—'
            data_pag = getattr(d, 'data_pagamento', None)
            data_pag_fmt = data_pag.strftime('%d/%m/%Y') if data_pag else '—'
            valor = brl(getattr(d, 'valor', 0))
            user_edit = (
                getattr(d, 'atualizado_por', None)
                or getattr(d, 'marcado_por', None)
                or getattr(d, 'usuario_ultima_edicao', None)
                or getattr(d, 'usuario', None)
            )
            if user_edit and hasattr(user_edit, 'get_username'):
                user_edit = user_edit.get_username()
            elif user_edit and hasattr(user_edit, 'username'):
                user_edit = getattr(user_edit, 'username')
            elif not user_edit:
                user_edit = '—'
            despesas_rows.append(
                f"""
                <tr>
                  <td><a href='{link_imovel}'>#{getattr(imovel,'id','—')}</a></td>
                  <td>{end}</td>
                  <td>{tipo.replace('_',' ').title()}</td>
                  <td style='text-align:center'>{data_ref_fmt}</td>
                  <td style='text-align:right'>{valor}</td>
                  <td style='text-align:center'>{data_pag_fmt}</td>
                  <td style='text-align:center'>{user_edit}</td>
                </tr>
                """
            )

    # ==== Monta HTML (sem template) ====
    html = f"""
    <!doctype html>
    <html lang='pt-br'>
    <head>
      <meta charset='utf-8'>
      <title>Histórico de Pagamentos</title>
      <style>
        body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:#f4f6f9;margin:0;}}
        header{{background:#0a3d62;color:#fff;padding:16px 20px;}}
        .wrap{{max-width:1200px;margin:20px auto;background:#fff;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.05);padding:18px;}}
        .toolbar{{display:flex;gap:8px;}}
        a.btn{{display:inline-block;padding:8px 12px;border:1px solid #d0d7de;border-radius:6px;text-decoration:none;color:#111827;background:#fff;font-weight:600;}}
        a.btn.primary{{background:#0a3d62;color:#fff;border-color:#0a3d62;}}
        h2{{margin-top:6px;margin-bottom:6px;color:#0a3d62;}}
        table{{width:100%;border-collapse:collapse;margin-top:10px;}}
        th,td{{padding:10px;border-bottom:1px solid #e5e7eb;text-align:left;}}
        th{{background:#0a3d62;color:#fff;}}
        tbody tr:nth-child(even){{background:#f9fafb;}}
        .empty{{padding:18px;color:#6b7280;}}
        .section{{margin-top:20px;}}
        form.filters input, form.filters button, form.filters a.btn {{
          font-size: 14px;
          padding: 7px 8px;
          border-radius: 5px;
          border: 1px solid #d1d5db;
        }}
        form.filters input[type="date"] {{
          min-width: 120px;
        }}
        form.filters input[type="text"] {{
          min-width: 110px;
        }}
        form.filters button.primary {{
          background: #0a3d62; color: #fff; border-color: #0a3d62;
        }}
      </style>
    </head>
    <body>
      <header><h1>Histórico de Pagamentos</h1></header>
      <div class='wrap'>
        <div class='toolbar'>
          <a class='btn' href='/dashboard/painel/'>← Voltar ao painel</a>
        </div>
        <form method='get' class='filters' style='margin:10px 0 6px; display:grid; grid-template-columns: repeat(6, 1fr); gap:8px;'>
          <input type='date' name='dp_ini' value='{dp_ini}' placeholder='Pagos de'>
          <input type='date' name='dp_fim' value='{dp_fim}' placeholder='Pagos até'>
          <input type='text' name='imovel' value='{termo_imovel}' placeholder='Endereço do imóvel'>
          <input type='text' name='inquilino' value='{termo_inquilino}' placeholder='Inquilino'>
          <input type='text' name='proprietario' value='{termo_proprietario}' placeholder='Proprietário'>
          <input type='text' name='mes_ref' value='{mes_ref_filter}' placeholder='Mês ref. (ex: 08/2025)'>
          <input type='text' name='tipo' value='{tipo_despesa}' placeholder='Tipo despesa (condomínio/IPTU)' style='grid-column: 1 / 3;'>
          <div style='grid-column: 3 / -1; display:flex; gap:8px; align-items:center;'>
            <button class='btn primary' type='submit'>Filtrar</button>
            <a class='btn' href='/dashboard/historico/pagamentos/'>Limpar</a>
          </div>
        </form>
        <div class='section'>
          <h2>Cobranças pagas (aluguéis)</h2>
          <div style='overflow:auto;'>
            <table>
              <thead>
                <tr>
                  <th style='width:80px;'>Contrato</th>
                  <th>Imóvel</th>
                  <th>Inquilino</th>
                  <th>Proprietário</th>
                  <th style='width:110px;text-align:center;'>Mês ref.</th>
                  <th style='width:140px;text-align:right;'>Valor</th>
                  <th style='width:130px;text-align:center;'>Pago em</th>
                  <th style='width:160px;text-align:center;'>Atualizado por</th>
                </tr>
              </thead>
              <tbody>
                {''.join(cobrancas_rows) if cobrancas_rows else "<tr><td colspan='8' class='empty'>Nenhuma cobrança paga encontrada.</td></tr>"}
              </tbody>
            </table>
          </div>
        </div>

        <div class='section'>
          <h2>Despesas pagas</h2>
          <div style='overflow:auto;'>
            <table>
              <thead>
                <tr>
                  <th style='width:80px;'>Imóvel</th>
                  <th>Endereço</th>
                  <th style='width:140px;'>Tipo</th>
                  <th style='width:110px;text-align:center;'>Competência</th>
                  <th style='width:140px;text-align:right;'>Valor</th>
                  <th style='width:130px;text-align:center;'>Pago em</th>
                  <th style='width:160px;text-align:center;'>Atualizado por</th>
                </tr>
              </thead>
              <tbody>
                {''.join(despesas_rows) if despesas_rows else "<tr><td colspan='7' class='empty'>Nenhuma despesa paga encontrada.</td></tr>"}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </body>
    </html>
    """
    return HttpResponse(html)

# ==== PLACEHOLDERS para rotas antigas que templates ainda chamam ====
from django.http import HttpResponse

@login_required
def lista_inquilinos(request):
    from django.db.models import Q
    try:
        from inquilinos.models import Inquilino
    except Exception:
        Inquilino = None

    termo_busca = request.GET.get('q', '').strip()
    inquilinos = []
    if Inquilino is not None:
        qs = Inquilino.objects.all()
        if termo_busca:
            qs = qs.filter(Q(nome__icontains=termo_busca) | Q(email__icontains=termo_busca))
        inquilinos = qs

    return render(request, 'dashboard/inquilinos.html', {
        'inquilinos': inquilinos,
        'termo_busca': termo_busca,
    })

@login_required
def detalhes_inquilino(request, inquilino_id):
    """
    Detalhes do inquilino com fallback:
    - tenta usar templates existentes (projeto antigo/atual)
    - se não houver, renderiza um HTML mínimo com os campos mais comuns
    """
    try:
        from inquilinos.models import Inquilino  # type: ignore
    except Exception:
        return HttpResponse(f"<h1>Inquilino #{inquilino_id}</h1><p>Modelo de inquilinos não disponível.</p>")

    inquilino = get_object_or_404(Inquilino, id=inquilino_id)

    # 1) tenta templates legados/atuais
    candidate_templates = [
        'dashboard/inquilino_detalhes.html',
        'dashboard/detalhes_inquilino.html',
        'inquilinos/detalhes.html',
        'inquilinos/detalhes_inquilino.html',
    ]
    for tpl in candidate_templates:
        try:
            return render(request, tpl, {'inquilino': inquilino})
        except Exception:
            continue

    # 2) fallback mínimo
    campos = [
        ('Nome', getattr(inquilino, 'nome', '—')),
        ('E-mail', getattr(inquilino, 'email', '—')),
        ('Telefone', getattr(inquilino, 'telefone', '—')),
        ('CPF', getattr(inquilino, 'cpf', '—') if hasattr(inquilino, 'cpf') else '—'),
        ('RG', getattr(inquilino, 'rg', '—') if hasattr(inquilino, 'rg') else '—'),
        ('Endereço', getattr(inquilino, 'endereco', '—') if hasattr(inquilino, 'endereco') else '—'),
        ('Cidade', getattr(inquilino, 'cidade', '—') if hasattr(inquilino, 'cidade') else '—'),
        ('Estado', getattr(inquilino, 'estado', '—') if hasattr(inquilino, 'estado') else '—'),
        ('CEP', getattr(inquilino, 'cep', '—') if hasattr(inquilino, 'cep') else '—'),
        ('Observações', getattr(inquilino, 'observacoes', '—') if hasattr(inquilino, 'observacoes') else '—'),
    ]
    rows = ''.join([
        f"<tr><th style='text-align:left;padding:6px 8px;background:#f8fafc;border:1px solid #e5e7eb;width:160px'>{k}</th>"
        f"<td style='padding:6px 8px;border:1px solid #e5e7eb'>{v}</td></tr>"
        for k, v in campos
    ])
    html = f"""
    <!doctype html><html lang='pt-br'><head><meta charset='utf-8'><title>Locatário #{inquilino.id}</title>
    <style>body{{font-family:system-ui;background:#f4f6f9;margin:0}} .wrap{{max-width:900px;margin:20px auto;background:#fff;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.05);padding:18px}}</style>
    </head><body>
      <div class='wrap'>
        <p><a href='/dashboard/inquilinos/'>← Voltar</a></p>
        <h1>Locatário #{inquilino.id}</h1>
        <table style='border-collapse:collapse;margin-top:10px'>{rows}</table>
        <p style='margin-top:12px;'><a href='/dashboard/inquilinos/{inquilino.id}/editar/'>Editar</a> | <a href='/dashboard/inquilinos/{inquilino.id}/excluir/'>Excluir</a></p>
      </div>
    </body></html>
    """
    return HttpResponse(html)

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect

@login_required
def adicionar_inquilino(request):
    # Importa o modelo do app inquilinos (onde ele normalmente vive)
    try:
        from inquilinos.models import Inquilino
    except Exception:
        # fallback (só se você tiver esse modelo no app dashboard)
        try:
            from .models import Inquilino
        except Exception:
            messages.error(request, "Modelo Inquilino não encontrado.")
            return redirect('lista_inquilinos')

    # Campos que seu template usa
    desired_fields = [
        'nome', 'rg', 'cpf', 'estado_civil', 'profissao', 'telefone', 'email'
    ]

    # Filtra apenas os campos que existem no modelo para evitar erros
    model_field_names = {f.name for f in Inquilino._meta.get_fields()
                         if getattr(f, "concrete", False) and not getattr(f, "many_to_many", False)}
    used_fields = [f for f in desired_fields if f in model_field_names]

    # Cria o ModelForm dinamicamente
    from django.forms import modelform_factory
    InquilinoForm = modelform_factory(Inquilino, fields=used_fields)

    if request.method == 'POST':
        form = InquilinoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Locatário criado com sucesso.")
            return redirect('lista_inquilinos')
    else:
        form = InquilinoForm()

    # Renderiza o SEU template (já com os {{ form.campo }} que você mostrou)
    return render(request, 'dashboard/adicionar_inquilino.html', {'form': form})
# ====== PLACEHOLDER HANDLERS for editar_inquilino and excluir_inquilino ======

@login_required
def editar_inquilino(request, inquilino_id):
    messages.info(request, "Tela de edição de inquilino em construção.")
    return redirect('detalhes_inquilino', inquilino_id=inquilino_id)

@login_required
def excluir_inquilino(request, inquilino_id):
    try:
        from inquilinos.models import Inquilino
        obj = Inquilino.objects.get(id=inquilino_id)
        obj.delete()
        messages.success(request, f"Inquilino #{inquilino_id} excluído.")
    except Exception:
        messages.error(request, f"Não foi possível excluir o inquilino #{inquilino_id}.")
    return redirect('lista_inquilinos')

@login_required
def lista_contratos(request):
    """
    Lista contratos com busca e links clicáveis, em HTML minimalista (sem template).
    Campos: ID, Imóvel, Inquilino, Proprietário, Valor, Dia venc., Início, Fim, Status.
    """
    from django.db.models import Q
    qs = (
        Contrato.objects
        .select_related('imovel', 'inquilino', 'cliente')
        .all()
        .order_by('id')
    )

    termo = request.GET.get('q', '').strip()
    if termo:
        qs = qs.filter(
            Q(id__icontains=termo) |
            Q(imovel__endereco__icontains=termo) |
            Q(inquilino__nome__icontains=termo) |
            Q(cliente__nome__icontains=termo)
        )

    rows = []
    for c in qs:
        imovel_txt = getattr(c.imovel, 'endereco', '—')
        inq_txt = getattr(c.inquilino, 'nome', '—')
        cli_txt = getattr(c.cliente, 'nome', '—')
        valor = getattr(c, 'valor_aluguel', 0) or 0
        try:
            valor_fmt = f"R$ {float(valor):,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')
        except Exception:
            valor_fmt = f"R$ {valor}"
        inicio = getattr(c, 'data_inicio', None)
        fim = getattr(c, 'data_fim', None)
        inicio_fmt = inicio.strftime('%d/%m/%Y') if inicio else '—'
        fim_fmt = fim.strftime('%d/%m/%Y') if fim else '—'
        status = getattr(c, 'status', '—')
        dia_venc = getattr(c, 'dia_vencimento', '—')
        # Monta link para detalhes
        link = "/dashboard/contratos/%s/" % c.id
        rows.append(f"""
            <tr>
              <td><a href='{link}'>#{c.id}</a></td>
              <td>{imovel_txt}</td>
              <td>{inq_txt}</td>
              <td>{cli_txt}</td>
              <td style='text-align:right;'>{valor_fmt}</td>
              <td style='text-align:center;'>{dia_venc}</td>
              <td style='text-align:center;'>{inicio_fmt}</td>
              <td style='text-align:center;'>{fim_fmt}</td>
              <td style='text-transform:capitalize;'>{status}</td>
            </tr>
        """)

    # Botões (usando as rotas já existentes)
    add_url = "/dashboard/contratos/adicionar/"
    voltar_url = "/dashboard/painel/"

    html = f"""
    <!doctype html>
    <html lang='pt-br'>
    <head>
      <meta charset='utf-8'>
      <title>Contratos</title>
      <style>
        body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:#f4f6f9;margin:0;}}
        header{{background:#0a3d62;color:#fff;padding:16px 20px;}}
        .wrap{{max-width:1100px;margin:20px auto;background:#fff;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.05);padding:18px;}}
        .toolbar{{display:flex;gap:8px;align-items:center;flex-wrap:wrap;}}
        .btn{{display:inline-block;padding:8px 12px;border:1px solid #d0d7de;border-radius:6px;text-decoration:none;color:#111827;background:#fff;font-weight:600;}}
        .btn.primary{{background:#0a3d62;color:#fff;border-color:#0a3d62;}}
        .btn:hover{{filter:brightness(0.98);}}
        form.search{{margin-left:auto;display:flex;gap:8px;}}
        input[type='text']{{padding:8px 10px;border:1px solid #d1d5db;border-radius:6px;min-width:260px;}}
        table{{width:100%;border-collapse:collapse;margin-top:14px;}}
        th,td{{padding:10px;border-bottom:1px solid #e5e7eb;text-align:left;}}
        th{{background:#0a3d62;color:#fff;position:sticky;top:0;}}
        tbody tr:nth-child(even){{background:#f9fafb;}}
        .empty{{padding:24px;color:#6b7280;}}
      </style>
    </head>
    <body>
      <header><h1>Contratos</h1></header>
      <div class='wrap'>
        <div class='toolbar'>
          <a class='btn' href='{voltar_url}'>← Voltar ao painel</a>
          <a class='btn primary' href='{add_url}'>+ Adicionar contrato</a>
          <form class='search' method='get'>
            <input type='text' name='q' placeholder='Buscar por endereço, inquilino, proprietário...' value='{termo}'>
            <button class='btn' type='submit'>Buscar</button>
          </form>
        </div>

        <div style='overflow:auto;'>
          <table>
            <thead>
              <tr>
                <th style='width:80px;'>#</th>
                <th>Imóvel</th>
                <th>Inquilino</th>
                <th>Proprietário</th>
                <th style='width:140px;text-align:right;'>Valor</th>
                <th style='width:110px;text-align:center;'>Dia venc.</th>
                <th style='width:120px;text-align:center;'>Início</th>
                <th style='width:120px;text-align:center;'>Fim</th>
                <th style='width:120px;'>Status</th>
              </tr>
            </thead>
            <tbody>
              {''.join(rows) if rows else "<tr><td colspan='9' class='empty'>Nenhum contrato encontrado.</td></tr>"}
            </tbody>
          </table>
        </div>
      </div>
    </body>
    </html>
    """
    return HttpResponse(html)

@login_required
def detalhes_contrato(request, contrato_id):
    return HttpResponse(
        f"""
        <!doctype html><html><head><meta charset='utf-8'><title>Detalhes do Contrato</title></head><body>
        <h1>Detalhes do Contrato #{contrato_id}</h1>
        <p>Em construção.</p>
        <p><a href='/dashboard/painel/'>← Voltar ao painel</a></p>
        </body></html>
        """
    )

@login_required
def adicionar_contrato(request):
    messages.info(request, "Tela de adicionar contrato em construção.")
    return redirect('painel')

@login_required
def lista_imoveis(request):
    from django.db.models import Q
    termo_busca = request.GET.get('q', '').strip()

    qs = Imovel.objects.select_related('cliente').all()
    if termo_busca:
        qs = qs.filter(
            Q(endereco__icontains=termo_busca) |
            Q(cidade__icontains=termo_busca) |
            Q(estado__icontains=termo_busca) |
            Q(cliente__nome__icontains=termo_busca)
        )

    return render(request, 'dashboard/imoveis.html', {
        'imoveis': qs,
        'termo_busca': termo_busca,
    })

@login_required
def adicionar_imovel(request):
    """
    Tela única de cadastro de imóvel:
    - Exibe o formulário completo (com seletor de proprietário/cliente).
    - Aceita ?cliente=<id> para pré-selecionar o proprietário.
    - Ao salvar, redireciona para os detalhes do imóvel recém-criado.
    """
    from django.forms import modelform_factory
    try:
        from imoveis.models import Imovel
        from clientes.models import Cliente
    except Exception:
        messages.error(request, "Modelos de Imóvel/Cliente não encontrados.")
        return redirect('lista_imoveis')

    # ModelForm com todos os campos do modelo usados no template
    ImovelForm = modelform_factory(
        Imovel,
        fields=[
            'cliente', 'tipo', 'endereco', 'cep', 'cidade', 'estado',
            'matriculas', 'contribuinte', 'valor_condominio', 'valor_iptu',
            'valor_iptu_vaga', 'dia_condominio', 'dia_iptu'
        ]
    )

    # Pré-seleção opcional do cliente via querystring (?cliente=ID)
    initial = {}
    pre_cli = request.GET.get('cliente') or request.POST.get('cliente')
    if pre_cli and str(pre_cli).isdigit() and Cliente.objects.filter(id=int(pre_cli)).exists():
        initial['cliente'] = int(pre_cli)

    if request.method == 'POST':
        form = ImovelForm(request.POST, initial=initial)
        if form.is_valid():
            obj = form.save()
            messages.success(request, f"Imóvel cadastrado com sucesso (#{obj.id}).")
            return redirect('detalhes_imovel', imovel_id=obj.id)
    else:
        form = ImovelForm(initial=initial)

    # Renderiza o template unificado
    return render(
        request,
        'dashboard/adicionar_imovel.html',
        {
            'form': form,
            'editar': False,
            'cliente': None,  # campo de cliente fica no próprio formulário
        }
    )


# ====== NOVA VIEW: atualizar_indices ======
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.contrib import messages

@login_required
def atualizar_indices(request):
    """Placeholder para a rota de atualização de índices.
    Se existir uma rotina utilitária, ela será chamada; caso contrário,
    apenas informa que não está configurada ainda.
    """
    try:
        # Se houver um utilitário centralizado, tente usar
        from indices.utils import atualizar_indices as atualizar_indices_util  # type: ignore
        atualizar_indices_util()
        messages.success(request, "Índices atualizados com sucesso.")
    except Exception:
        messages.info(request, "Rotina de atualização de índices não está configurada ainda.")
    return redirect('painel')
from decimal import Decimal
from django.utils.html import escape

@login_required
def tx_adm(request):
    """Resumo da Receita de Administração a partir do HISTÓRICO DE REPASSES.

    Regras:
    - Considera exclusivamente itens do PagamentoHistorico referentes à taxa de administração:
      tipos aceitos: 'TAXA_ADM', 'TAXA_ADMINISTRACAO', 'TAXA_ADMINISTRAÇÃO'.
    - Cada item já representa um valor líquido de taxa gerado SOMENTE após o repasse do aluguel.
    - Opcionalmente, tenta inferir a base e o percentual a partir do contrato:
        * percentual = contrato.taxa_adm | contrato.percentual_taxa_adm | contrato.percentual_adm
        * base ≈ valor_da_taxa * 100 / percentual (quando percentual > 0)
      (apenas para exibição/estimativa; nada é gravado no banco.)
    - Data de referência para filtros = data_pagamento (se nula, usa data_vencimento).

    Filtros via querystring:
      ?mes=1..12  ?ano=YYYY  ?contrato=<id>
    """
    from django.db import models
    from decimal import Decimal, ROUND_HALF_UP
    from django.utils import timezone

    try:
        from dashboard.models import PagamentoHistorico
    except Exception:
        PagamentoHistorico = None

    # --- Filtros vindos da querystring ---
    mes = request.GET.get('mes')
    ano = request.GET.get('ano')
    contrato_id = request.GET.get('contrato')

    def _to_int(s):
        try:
            return int(s) if s not in (None, "") else None
        except Exception:
            return None

    mes_i = _to_int(mes)
    ano_i = _to_int(ano)
    contrato_i = _to_int(contrato_id)

    registros = []
    total = Decimal('0.00')

    MESES = [
        (1, 'Jan'), (2, 'Fev'), (3, 'Mar'), (4, 'Abr'), (5, 'Mai'), (6, 'Jun'),
        (7, 'Jul'), (8, 'Ago'), (9, 'Set'), (10, 'Out'), (11, 'Nov'), (12, 'Dez')
    ]
    anos_opcoes = []

    if PagamentoHistorico:
        tipos_taxa = ('TAXA_ADM', 'TAXA_ADMINISTRACAO', 'TAXA_ADMINISTRAÇÃO')

        qs = (
            PagamentoHistorico.objects
            .select_related('contrato', 'imovel', 'inquilino', 'proprietario')
            .filter(tipo__in=tipos_taxa)
            .order_by('-data_pagamento', '-data_vencimento', '-id')
        )

        # Filtros por ano/mês/contrato na data de referência
        if ano_i:
            qs = qs.filter(
                models.Q(data_pagamento__year=ano_i) |
                models.Q(data_pagamento__isnull=True, data_vencimento__year=ano_i)
            )
        if mes_i:
            qs = qs.filter(
                models.Q(data_pagamento__month=mes_i) |
                models.Q(data_pagamento__isnull=True, data_vencimento__month=mes_i)
            )
        if contrato_i:
            qs = qs.filter(contrato_id=contrato_i)

        for h in qs[:800]:
            contrato = getattr(h, 'contrato', None)

            # valor da taxa já lançado no histórico de repasses
            valor_taxa = Decimal(str(getattr(h, 'valor', 0) or 0)).quantize(Decimal('0.01'))

            # tenta inferir percentual do contrato
            percentual = None
            for attr in ('taxa_adm', 'percentual_taxa_adm', 'percentual_adm'):
                if contrato and hasattr(contrato, attr):
                    try:
                        val = getattr(contrato, attr)
                        if val is not None:
                            percentual = Decimal(str(val))
                            break
                    except Exception:
                        pass

            # aproxima a base a partir do percentual (se possível)
            base = None
            if percentual is not None:
                try:
                    if percentual != 0:
                        base = (valor_taxa * Decimal('100') / percentual).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                except Exception:
                    base = None

            # Data de referência para exibição
            data_ref = getattr(h, 'data_pagamento', None) or getattr(h, 'data_vencimento', None)

            registros.append({
                'id': getattr(h, 'id', None),
                'contrato': getattr(contrato, 'id', '—'),
                'percentual': f"{percentual}" if percentual is not None else '',
                'base': base if base is not None else Decimal('0.00'),
                'valor': valor_taxa,
                'criado_em': data_ref,
            })
            total += valor_taxa

        # opções de anos disponíveis a partir da própria série de taxas
        try:
            anos_qs = (
                PagamentoHistorico.objects
                .filter(tipo__in=tipos_taxa)
                .dates('data_pagamento', 'year', order='DESC')
            )
            anos_opcoes = [d.year for d in anos_qs]
            if not anos_opcoes:
                anos_qs = (
                    PagamentoHistorico.objects
                    .filter(tipo__in=tipos_taxa)
                    .dates('data_vencimento', 'year', order='DESC')
                )
                anos_opcoes = [d.year for d in anos_qs]
        except Exception:
            y = timezone.now().year
            anos_opcoes = [y, y-1, y-2]

    contexto = {
        'registros': registros,
        'total': total,
        'filtros': {
            'mes': mes_i,
            'ano': ano_i,
            'contrato': contrato_i,
        },
        'meses': MESES,
        'anos': anos_opcoes,
    }

    return render(request, "dashboard/tx_adm.html", contexto)

@login_required
def adicionar_imovel_para_cliente(request, cliente_id):
    """Exibe formulário completo para cadastrar um imóvel já vinculado ao cliente.
    Compatível com o botão em imoveis_do_cliente.html.
    """
    from clientes.models import Cliente
    from imoveis.models import Imovel
    from django.forms import modelform_factory

    cliente = get_object_or_404(Cliente, id=cliente_id)

    # ModelForm com os campos do modelo Imovel que estão no template
    ImovelForm = modelform_factory(
        Imovel,
        fields=['cliente', 'tipo', 'endereco', 'cep', 'cidade', 'estado',
                'matriculas', 'contribuinte', 'valor_condominio', 'valor_iptu',
                'valor_iptu_vaga', 'dia_condominio', 'dia_iptu']
    )

    if request.method == 'POST':
        form = ImovelForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            # Força o vínculo ao cliente da URL (evita troca indevida via POST)
            obj.cliente = cliente
            obj.save()
            messages.success(request, f"Imóvel cadastrado para {cliente.nome}.")
            return redirect('imoveis_do_cliente', cliente_id=cliente.id)
    else:
        form = ImovelForm(initial={'cliente': cliente.id})

    # Opcional: tornar o campo cliente somente leitura no formulário
    if 'cliente' in form.fields:
        try:
            form.fields['cliente'].disabled = True
        except Exception:
            pass

    return render(
        request,
        'dashboard/adicionar_imovel.html',
        {
            'form': form,
            'editar': False,
            'cliente': cliente,
        }
    )
@login_required
def lista_clientes(request):
    """Lista simples de clientes com busca por nome/email/telefone.
    Se o template 'dashboard/clientes.html' não existir, cai para um HTML básico.
    """
    try:
        from clientes.models import Cliente
    except Exception:
        messages.error(request, "Modelo Cliente não encontrado.")
        return redirect('painel')

    termo = request.GET.get('q', '').strip()
    clientes = Cliente.objects.all().order_by('nome')
    if termo:
        clientes = clientes.filter(
            Q(nome__icontains=termo) | Q(email__icontains=termo) | Q(telefone__icontains=termo)
        )

    # Tenta renderizar template se existir
    try:
        return render(request, 'dashboard/clientes.html', {
            'clientes': clientes,
            'termo_busca': termo,
        })
    except Exception:
        # Fallback: HTML mínimo
        rows = []
        for c in clientes:
            nome = getattr(c, 'nome', '—')
            email = getattr(c, 'email', '—')
            tel = getattr(c, 'telefone', '—')
            rows.append(f"<tr><td>#{c.id}</td><td>{nome}</td><td>{email}</td><td>{tel}</td></tr>")

        html = f"""
        <!doctype html>
        <html lang='pt-br'>
        <head>
          <meta charset='utf-8'>
          <title>Clientes</title>
          <style>
            body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:#f4f6f9;margin:0;}}
            header{{background:#0a3d62;color:#fff;padding:16px 20px;}}
            .wrap{{max-width:1000px;margin:20px auto;background:#fff;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.05);padding:18px;}}
            table{{width:100%;border-collapse:collapse;margin-top:12px;}}
            th,td{{padding:10px;border-bottom:1px solid #e5e7eb;text-align:left;}}
            th{{background:#0a3d62;color:#fff;}}
            input[type='text']{{padding:8px 10px;border:1px solid #d1d5db;border-radius:6px;min-width:260px;}}
            .toolbar{{display:flex;gap:8px;align-items:center;}}
            a.btn,button.btn{{display:inline-block;padding:8px 12px;border:1px solid #d0d7de;border-radius:6px;text-decoration:none;color:#111827;background:#fff;font-weight:600;}}
            a.btn.primary,button.btn.primary{{background:#0a3d62;color:#fff;border-color:#0a3d62;}}
          </style>
        </head>
        <body>
          <header><h1>Clientes</h1></header>
          <div class='wrap'>
            <form class='toolbar' method='get'>
              <input type='text' name='q' placeholder='Buscar por nome, email ou telefone' value='{termo}'>
              <button class='btn' type='submit'>Buscar</button>
              <a class='btn primary' href='/dashboard/clientes/novo/'>+ Novo</a>
            </form>
            <div style='overflow:auto;'>
              <table>
                <thead><tr><th>#</th><th>Nome</th><th>Email</th><th>Telefone</th></tr></thead>
                <tbody>
                  {''.join(rows) if rows else "<tr><td colspan='4'>Nenhum cliente encontrado.</td></tr>"}
                </tbody>
              </table>
            </div>
          </div>
        </body>
        </html>
        """
        return HttpResponse(html)



# ====== NOVA VIEW: adicionar_cliente ======
@login_required
def adicionar_cliente(request):
    # tenta modelo no app clientes; se não houver, tenta no próprio app
    try:
        from clientes.models import Cliente
    except Exception:
        try:
            from .models import Cliente
        except Exception:
            messages.error(request, "Modelo Cliente não encontrado.")
            return redirect('lista_clientes')

    ClienteForm = modelform_factory(
        Cliente,
        fields=[
            'nome', 'rg', 'cpf', 'profissao', 'estado_civil',
            'email', 'telefone', 'chave_pix', 'banco',
            'agencia', 'conta_corrente'
        ]
    )

    if request.method == 'POST':
        form = ClienteForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Proprietário criado com sucesso.')
            return redirect('lista_clientes')
    else:
        form = ClienteForm()

    return render(request, 'dashboard/adicionar_cliente.html', {'form': form})

# ===== PLACEHOLDER VIEWS for reajustar_alugueis, desfazer_reajuste_hoje, gerar_tudo_view =====
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import redirect

@login_required
def reajustar_alugueis(request):
    """Dispara a rotina de reajuste de aluguéis (placeholder)."""
    try:
        from contratos.utils import reajustar_alugueis as executar
        count = executar()
        messages.success(request, f"Reajuste aplicado em {count} contrato(s).")
    except Exception:
        messages.info(request, "Rotina de reajuste não configurada ainda.")
    return redirect('painel')

@login_required
def desfazer_reajuste_hoje(request):
    """Desfaz reajustes aplicados hoje (placeholder)."""
    try:
        from contratos.utils import desfazer_reajuste_hoje as desfazer
        count = desfazer()
        messages.success(request, f"Desfiz reajuste de {count} contrato(s).")
    except Exception:
        messages.info(request, "Rotina de desfazer reajuste não configurada ainda.")
    return redirect('painel')

@login_required
def gerar_tudo_view(request):
    """Gera cobranças do mês e atualiza status (placeholder)."""
    try:
        from contratos.utils import gerar_cobrancas_mensais
        from dashboard.scripts.atualizar_cobrancas import atualizar_cobrancas
        gerar_cobrancas_mensais()
        atualizar_cobrancas()
        messages.success(request, "Cobranças geradas e status atualizado com sucesso.")
    except Exception as e:
        messages.error(request, f"Falha ao gerar/atualizar cobranças: {e}")
    return redirect('painel')


@login_required
def imoveis_do_cliente(request, cliente_id):
    """Placeholder: lista de imóveis do proprietário."""
    try:
        from imoveis.models import Imovel
        from clientes.models import Cliente
    except Exception:
        return HttpResponse(f"<h1>Imóveis do Cliente #{cliente_id}</h1><p>(módulos não disponíveis)</p>")

    cliente = get_object_or_404(Cliente, id=cliente_id)
    qs = Imovel.objects.filter(cliente=cliente).order_by('id')
    rows = []
    for imv in qs:
        end = getattr(imv, 'endereco', '—')
        rows.append(f"<tr><td>#{imv.id}</td><td>{end}</td></tr>")

    html = f"""
    <!doctype html><html lang='pt-br'><head><meta charset='utf-8'><title>Imóveis do Cliente</title>
    <style>body{{font-family:system-ui;}} table{{border-collapse:collapse}} td,th{{border:1px solid #ddd;padding:8px}}</style>
    </head><body>
      <h1>Imóveis de {getattr(cliente,'nome','(sem nome)')}</h1>
      <p><a href='/dashboard/clientes/'>← Voltar</a> | <a href='/dashboard/imoveis/novo/'>+ Adicionar Imóvel</a></p>
      <table><thead><tr><th>#</th><th>Endereço</th></tr></thead><tbody>
        {''.join(rows) if rows else "<tr><td colspan='2'>Nenhum imóvel.</td></tr>"}
      </tbody></table>
    </body></html>
    """
    return HttpResponse(html)
@login_required
def extrato_repasses_cliente(request, cliente_id):
    from collections import defaultdict
    from django.utils import timezone

    cliente = get_object_or_404(Cliente, id=cliente_id)

    # Histórico de pagamentos do proprietário
    historicos = (
        PagamentoHistorico.objects
        .select_related('imovel', 'contrato', 'inquilino')
        .filter(proprietario=cliente)
        .order_by('-data_pagamento', '-id')
    )

    # Agrupamento por (imóvel, mês, ano)
    grouped = defaultdict(lambda: {
        'imovel': None,
        'mes': None,
        'ano': None,
        'aluguel': 0.0,
        'iptu': 0.0,
        'condominio': 0.0,
        'taxa_adm': 0.0,
        'despesas_extras': 0.0,
        'valor_liquido': 0.0,
        'data_repassado': None,
    })

    for h in historicos:
        dt = h.data_pagamento or h.data_vencimento
        if not dt:
            continue
        mes, ano = dt.month, dt.year
        imovel_nome = getattr(h.imovel, 'endereco', None) or f'Imóvel #{getattr(h.imovel, "id", "-")}'

        key = (imovel_nome, mes, ano)
        g = grouped[key]
        g['imovel'] = imovel_nome
        g['mes'] = mes
        g['ano'] = ano

        valor = float(h.valor or 0)
        tipo = (h.tipo or '').upper()

        if tipo == 'ALUGUEL':
            g['aluguel'] += valor
        elif tipo in ('CONDOMINIO', 'CONDOMÍNIO'):
            g['condominio'] += valor
        elif tipo == 'IPTU':
            g['iptu'] += valor
        elif tipo == 'IPTU_VAGA':
            g['despesas_extras'] += valor
        elif tipo in ('TAXA_ADM', 'TAXA_ADMINISTRACAO', 'TAXA_ADMINISTRAÇÃO'):
            g['taxa_adm'] += valor
        else:
            g['despesas_extras'] += valor

        # usa a última data_pagamento do grupo como "data do repasse" (heurística simples)
        if h.data_pagamento and (not g['data_repassado'] or h.data_pagamento > g['data_repassado']):
            g['data_repassado'] = h.data_pagamento

    # Calcula líquido e ordena
    itens_extrato = []
    for _, item in grouped.items():
        total_despesas = item['iptu'] + item['condominio'] + item['taxa_adm'] + item['despesas_extras']
        item['valor_liquido'] = item['aluguel'] - total_despesas
        itens_extrato.append(item)

    itens_extrato.sort(key=lambda x: (x['ano'], x['mes'], x['imovel']))

    return render(
        request,
        'dashboard/extrato_repasses_cliente_pdf.html',
        {
            'cliente': cliente,
            'itens_extrato': itens_extrato,
            'now': timezone.now(),
        }
    )
# ====== PLACEHOLDER VIEWS required by dashboard/urls.py ======
from django.http import HttpResponse
from django.contrib import messages
from django.shortcuts import redirect, get_object_or_404
from django.contrib.auth.decorators import login_required

@login_required
def detalhes_imovel(request, imovel_id):
    """
    Tenta usar a tela real de detalhes do imóvel se existir template próprio.
    Caso contrário, mostra um HTML mínimo com os dados do imóvel.
    """
    try:
        from imoveis.models import Imovel
    except Exception:
        # Modelo não disponível: mantém compat até termos o app isolado
        return HttpResponse(f"<h1>Detalhes do Imóvel #{imovel_id}</h1><p>Em construção.</p>")

    imovel = get_object_or_404(Imovel, id=imovel_id)

    # 1) tenta renderizar templates que podem existir no projeto antigo
    candidate_templates = [
        'dashboard/detalhes_imovel.html',
        'dashboard/imovel_detalhes.html',
        'imoveis/detalhes_imovel.html',
        'imoveis/detalhe.html',
    ]
    for tpl in candidate_templates:
        try:
            return render(request, tpl, {'imovel': imovel})
        except Exception:
            continue

    # 2) fallback mínimo com informações úteis
    props = [
        ('Endereço', getattr(imovel, 'endereco', '—')),
        ('Cidade', getattr(imovel, 'cidade', '—')),
        ('Estado', getattr(imovel, 'estado', '—')),
        ('Proprietário', getattr(getattr(imovel, 'cliente', None), 'nome', '—')),
        ('Aluguel', getattr(imovel, 'valor_aluguel', '—') if hasattr(imovel, 'valor_aluguel') else '—'),
    ]
    rows = ''.join([f"<tr><th style='text-align:left;padding:6px 8px;background:#f8fafc;border:1px solid #e5e7eb;width:160px'>{k}</th><td style='padding:6px 8px;border:1px solid #e5e7eb'>{v}</td></tr>" for k, v in props])

    html = f"""
    <!doctype html><html lang='pt-br'><head><meta charset='utf-8'><title>Imóvel #{imovel.id}</title>
    <style>body{{font-family:system-ui;background:#f4f6f9;margin:0}} .wrap{{max-width:900px;margin:20px auto;background:#fff;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.05);padding:18px}}</style>
    </head><body>
      <div class='wrap'>
        <p><a href='/dashboard/imoveis/'>← Voltar</a></p>
        <h1>Imóvel #{imovel.id}</h1>
        <table style='border-collapse:collapse;margin-top:10px'>{rows}</table>
      </div>
    </body></html>
    """
    return HttpResponse(html)

@login_required
def editar_imovel(request, imovel_id):
    """
    Fallback de edição rápida de imóvel (endereço/cidade/estado).
    Se existir um `imoveis.views.editar_imovel`, a url de roteamento em `dashboard/urls.py`
    já irá apontar para lá. Este handler só cobre o cenário em que não há view dedicada.
    """
    try:
        from imoveis.models import Imovel  # type: ignore
    except Exception:
        return HttpResponse(f"<h1>Editar Imóvel #{imovel_id}</h1><p>Módulo de imóveis não disponível.</p>")

    imovel = get_object_or_404(Imovel, id=imovel_id)

    if request.method == 'POST':
        endereco = request.POST.get('endereco', '').strip()
        cidade = request.POST.get('cidade', '').strip()
        estado = request.POST.get('estado', '').strip()

        if not endereco:
            messages.error(request, 'Informe ao menos o endereço.')
        else:
            try:
                if hasattr(imovel, 'endereco'):
                    imovel.endereco = endereco
                if hasattr(imovel, 'cidade'):
                    imovel.cidade = cidade
                if hasattr(imovel, 'estado'):
                    imovel.estado = estado
                imovel.save()
                messages.success(request, 'Imóvel atualizado com sucesso.')
                return redirect('detalhes_imovel', imovel_id=imovel.id)
            except Exception as e:
                messages.error(request, f'Não foi possível atualizar: {e}')

    # GET (ou POST com erro) – formulário mínimo
    from django.middleware.csrf import get_token
    csrf = get_token(request)
    getv = lambda a: getattr(imovel, a, '') if hasattr(imovel, a) else ''
    html = f"""
    <!doctype html><html lang='pt-br'><head><meta charset='utf-8'><title>Editar Imóvel #{imovel.id}</title>
    <style>body{{font-family:system-ui;background:#f4f6f9;margin:0}} .wrap{{max-width:700px;margin:20px auto;background:#fff;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.05);padding:18px}}
    label{{display:block;font-size:12px;color:#374151;margin-bottom:4px}} input{{width:100%;padding:10px;border:1px solid #d1d5db;border-radius:6px}}</style>
    </head><body>
      <div class='wrap'>
        <p><a href='/dashboard/imoveis/{imovel.id}/'>← Voltar</a></p>
        <h1>Editar Imóvel #{imovel.id}</h1>
        <form method='post'>
          <input type='hidden' name='csrfmiddlewaretoken' value='{csrf}'>
          <div class='field'><label for='endereco'>Endereço</label><input id='endereco' name='endereco' type='text' value='{getv('endereco')}'></div>
          <div class='field'><label for='cidade'>Cidade</label><input id='cidade' name='cidade' type='text' value='{getv('cidade')}'></div>
          <div class='field'><label for='estado'>Estado</label><input id='estado' name='estado' type='text' value='{getv('estado')}'></div>
          <div class='actions' style='margin-top:12px;display:flex;gap:8px'>
            <button class='btn primary' type='submit' style='padding:8px 12px;border-radius:6px;border:1px solid #0a3d62;background:#0a3d62;color:#fff;'>Salvar</button>
            <a class='btn' href='/dashboard/imoveis/{imovel.id}/' style='padding:8px 12px;border-radius:6px;border:1px solid #d0d7de;text-decoration:none;color:#111827;background:#fff;'>Cancelar</a>
          </div>
        </form>
      </div>
    </body></html>
    """
    return HttpResponse(html)

@login_required
def excluir_imovel(request, imovel_id):
    try:
        from imoveis.models import Imovel
        imovel = Imovel.objects.get(id=imovel_id)
        imovel.delete()
        messages.success(request, f"Imóvel #{imovel_id} excluído.")
    except Exception:
        messages.error(request, f"Não foi possível excluir o imóvel #{imovel_id}.")
    return redirect('lista_imoveis')

@login_required
def gerar_despesas_imovel(request, imovel_id):
    messages.info(request, "Rotina de geração de despesas por imóvel ainda não configurada.")
    return redirect('detalhes_imovel', imovel_id=imovel_id)

from django.shortcuts import render
from django.db.models import Sum
from django.contrib.auth.decorators import login_required

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render
from django.http import HttpResponse

@login_required
def repasse_clientes(request):
    """
    Monta a tela de 'Repasses' pegando tudo que já foi PAGO e (se existir)
    ainda não tem registro de repasse em RepasseRegistro.
    - Pago = data_pagamento != null
    - Tipo: normaliza ALUGUEL / CONDOMINIO / IPTU / IPTU_VAGA / OUTROS
    - Proprietário (cliente): proprietario -> imovel.cliente -> contrato.cliente -> cliente
    - Valor usado: valor

    Modo debug: /dashboard/repasses/?debug=1
    """
    try:
        from contratos.models import PagamentoHistorico
    except Exception:
        return render(request, "dashboard/repasse.html", {
            "entrada_total": 0.0,
            "saida_total": 0.0,
            "detalhes_repasses": {},
        })

    pagos_q = Q(data_pagamento__isnull=False)
    qs = (
        PagamentoHistorico.objects
        .select_related('proprietario', 'inquilino', 'imovel', 'contrato')
        .filter(pagos_q)
        .order_by('-id')
    )

    # Exclui o que já foi repassado
    try:
        from dashboard.models import RepasseRegistro
        qs = qs.exclude(id__in=RepasseRegistro.objects.values('historico_id'))
    except Exception:
        pass

    def normaliza_tipo(raw):
        t = (raw or '').strip().upper()
        if t in {'ALUGUEL', 'ALUGUEL_RECEBIDO', 'RECEBIMENTO_ALUGUEL', 'RECEBIMENTO'}:
            return 'ALUGUEL'
        if t in {'CONDOMINIO', 'CONDOMÍNIO'}:
            return 'CONDOMINIO'
        if t in {'IPTU', 'IPTU_VAGA'}:
            return t
        return t or 'OUTROS'

    if request.GET.get('debug') == '1':
        rows = []
        for h in qs[:50]:
            tipo_raw = getattr(h, 'tipo', None) or getattr(h, 'categoria', None) or getattr(h, 'nome', None)
            tipo = normaliza_tipo(tipo_raw)
            raw_valor = getattr(h, 'valor', None) or 0
            cliente = (getattr(h, 'proprietario', None) or
                       getattr(getattr(h, 'imovel', None), 'cliente', None) or
                       getattr(getattr(h, 'contrato', None), 'cliente', None) or
                       getattr(h, 'cliente', None))
            cliente_txt = getattr(cliente, 'nome', None) or str(cliente) if cliente else '—'
            data_pag = getattr(h, 'data_pagamento', None)
            rows.append(
                f"<tr>"
                f"<td>{getattr(h,'id','')}</td>"
                f"<td>{(tipo_raw or '—')}</td>"
                f"<td><b>{tipo}</b></td>"
                f"<td>{raw_valor}</td>"
                f"<td>{data_pag or '—'}</td>"
                f"<td>{cliente_txt}</td>"
                f"<td><a href='/dashboard/repasses/{h.id}/iniciar/'>Marcar repassado</a></td>"
                f"</tr>"
            )
        html = f"""
        <!doctype html><html lang="pt-br"><head><meta charset="utf-8">
        <title>Debug Repasses</title>
        <style>
          body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;}}
          table{{width:100%;border-collapse:collapse}} th,td{{border:1px solid #e5e7eb;padding:6px;text-align:left}}
          th{{background:#0a3d62;color:#fff}}
          .bar{{background:#0a3d62;color:#fff;padding:10px 12px;margin-bottom:10px}}
        </style></head><body>
          <div class="bar">
            <div><b>Debug Repasses</b></div>
            <div>Total 'pagos' considerados: {qs.count()}</div>
            <a href="/dashboard/repasses/">Voltar para a tela de repasses</a>
          </div>
          <table>
            <thead><tr>
              <th>#</th><th>tipo(raw)</th><th>tipo(norm)</th><th>valor(used)</th>
              <th>data_pagamento</th><th>proprietário</th><th>ação</th>
            </tr></thead>
            <tbody>
              {''.join(rows) if rows else '<tr><td colspan="7">Nenhum registro pago encontrado.</td></tr>'}
            </tbody>
          </table>
        </body></html>
        """
        return HttpResponse(html)

    entrada_total = 0.0
    saida_total = 0.0
    detalhes_repasses = {}
    fmt = lambda n: f"{n:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')

    for h in qs:
        cliente = (getattr(h, 'proprietario', None) or
                   getattr(getattr(h, 'imovel', None), 'cliente', None) or
                   getattr(getattr(h, 'contrato', None), 'cliente', None) or
                   getattr(h, 'cliente', None))
        if not cliente:
            continue

        tipo = normaliza_tipo(getattr(h, 'tipo', None) or getattr(h, 'categoria', None) or getattr(h, 'nome', None))
        raw_valor = getattr(h, 'valor', None) or 0
        try:
            valor = float(raw_valor or 0)
        except Exception:
            valor = 0.0

        contrato = getattr(h, 'contrato', None)
        contrato_id = getattr(contrato, 'id', None) or getattr(h, 'contrato_id', None) or '—'

        aluguel = iptu = condominio = taxa_adm = despesas_extras = 0.0

        if tipo == 'ALUGUEL':
            aluguel = valor
            entrada_total += valor
            taxa_perc = 0.0
            for fname in ('taxa_administracao', 'taxa_administracao_percentual'):
                if contrato is not None and hasattr(contrato, fname):
                    try:
                        taxa_perc = float(getattr(contrato, fname) or 0)
                        break
                    except Exception:
                        taxa_perc = 0.0
            if taxa_perc > 0:
                taxa_adm = round(aluguel * (taxa_perc / 100.0), 2)
        elif tipo in {'IPTU', 'IPTU_VAGA'}:
            iptu = valor
        elif tipo == 'CONDOMINIO':
            condominio = valor
        else:
            despesas_extras = valor

        valor_liquido = aluguel - (iptu + condominio + taxa_adm + despesas_extras)

        if cliente not in detalhes_repasses:
            detalhes_repasses[cliente] = {"itens": [], "total": 0.0}

        detalhes_repasses[cliente]["itens"].append({
            "contrato_id": contrato_id,
            "aluguel": fmt(aluguel),
            "iptu": fmt(iptu),
            "condominio": fmt(condominio),
            "taxa_adm": fmt(taxa_adm),
            "despesas_extras": fmt(despesas_extras),
            "historico_id": getattr(h, 'id', None),
            "iniciar_url": f"/dashboard/repasses/{getattr(h,'id','')}/iniciar/",
            "valor_liquido": valor_liquido,  # número cru p/ classe 'negativo'
            "valor_liquido_fmt": fmt(valor_liquido),
        })
        detalhes_repasses[cliente]["total"] += valor_liquido
        detalhes_repasses[cliente]["total_fmt"] = fmt(detalhes_repasses[cliente]["total"])

        saida_total += max(valor_liquido, 0)
        saida_total += iptu + condominio + despesas_extras

    return render(request, "dashboard/repasse.html", {
        "entrada_total": entrada_total,
        "saida_total": saida_total,
        "entrada_total_fmt": fmt(entrada_total),
        "saida_total_fmt": fmt(saida_total),
        "detalhes_repasses": detalhes_repasses,
    })
    # ====== NOVAS VIEWS PARA REPASSE FLUXO ======
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.middleware.csrf import get_token
from django.utils.dateparse import parse_date
from django.contrib import messages
from django.http import HttpResponse

@login_required
def iniciar_repasse(request, historico_id: int):
    from contratos.models import PagamentoHistorico
    from dashboard.models import RepasseRegistro

    h = get_object_or_404(
        PagamentoHistorico.objects.select_related('proprietario', 'imovel', 'contrato'),
        id=historico_id
    )

    # resolve cliente (proprietário)
    cliente = (getattr(h, 'proprietario', None) or
               getattr(getattr(h, 'imovel', None), 'cliente', None) or
               getattr(getattr(h, 'contrato', None), 'cliente', None))

    if request.method == "POST":
        data_repassado = request.POST.get("data_repassado", "")
        observacao = request.POST.get("observacao", "").strip()
        arquivo = request.FILES.get("comprovante")

        if not data_repassado:
            messages.error(request, "Informe a data do repasse.")
        else:
            try:
                if RepasseRegistro.objects.filter(historico=h).exists():
                    messages.info(request, "Este histórico já foi registrado como repassado.")
                    return redirect('historico_repasses')

                # === cálculo de valores do repasse ===
                def _normaliza_tipo(raw):
                    t = (raw or '').strip().upper()
                    if t in {'ALUGUEL', 'ALUGUEL_RECEBIDO', 'RECEBIMENTO_ALUGUEL', 'RECEBIMENTO'}:
                        return 'ALUGUEL'
                    if t in {'CONDOMINIO', 'CONDOMÍNIO'}:
                        return 'CONDOMINIO'
                    if t in {'IPTU', 'IPTU_VAGA'}:
                        return t
                    return t or 'OUTROS'

                tipo_norm = _normaliza_tipo(getattr(h, 'tipo', None) or getattr(h, 'categoria', None) or getattr(h, 'nome', None))

                # valor do registro do histórico
                try:
                    _valor_h = float(getattr(h, 'valor', 0) or 0)
                except Exception:
                    _valor_h = 0.0

                # Bruto só existe para aluguel
                valor_bruto = _valor_h if tipo_norm == 'ALUGUEL' else 0.0

                # Descontos por tipo (cada RepasseRegistro é 1 histórico)
                descontos_iptu = _valor_h if tipo_norm in {'IPTU', 'IPTU_VAGA'} else 0.0
                descontos_condominio = _valor_h if tipo_norm == 'CONDOMINIO' else 0.0
                descontos_extras = _valor_h if (tipo_norm not in {'ALUGUEL', 'IPTU', 'IPTU_VAGA', 'CONDOMINIO'}) else 0.0

                # Taxa de administração (somente sobre o aluguel)
                taxa_adm_percentual = 0.0
                contrato = getattr(h, 'contrato', None)
                for fname in ('taxa_administracao', 'taxa_administracao_percentual'):
                    if contrato is not None and hasattr(contrato, fname):
                        try:
                            taxa_adm_percentual = float(getattr(contrato, fname) or 0)
                            break
                        except Exception:
                            taxa_adm_percentual = 0.0

                taxa_adm_valor = round(valor_bruto * (taxa_adm_percentual / 100.0), 2) if valor_bruto > 0 else 0.0

                # Líquido deste registro (aluguel - taxa - descontos)
                valor_liquido = valor_bruto - (taxa_adm_valor + descontos_iptu + descontos_condominio + descontos_extras)

                rr = RepasseRegistro.objects.create(
                    historico=h,
                    cliente=cliente,
                    data_repassado=parse_date(data_repassado),
                    observacao=observacao or None,
                    criado_por=request.user,
                    # campos calculados
                    valor_bruto=valor_bruto,
                    taxa_adm_percentual=taxa_adm_percentual,
                    taxa_adm_valor=taxa_adm_valor,
                    descontos_iptu=descontos_iptu,
                    descontos_condominio=descontos_condominio,
                    descontos_extras=descontos_extras,
                    valor_liquido=valor_liquido,
                )

                if arquivo:
                    rr.comprovante = arquivo
                    rr.save(update_fields=["comprovante"])

                messages.success(request, "Repasse registrado com sucesso.")
                return redirect('historico_repasses')
            except Exception as e:
                messages.error(request, f"Não foi possível registrar o repasse: {e}")

    # GET (ou POST com erro) – formulário
    csrf = get_token(request)
    tipo_txt = getattr(h, 'tipo', '') or '—'
    valor = getattr(h, 'valor', 0)
    endereco = getattr(getattr(h, 'imovel', None), 'endereco', '—')
    contrato_id = getattr(getattr(h, 'contrato', None), 'id', '—')
    cliente_nome = getattr(cliente, 'nome', '—')

    html = f"""
    <!doctype html>
    <html lang="pt-br">
    <head>
      <meta charset="utf-8">
      <title>Confirmar repasse</title>
      <style>
        body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:#f4f6f9;margin:0}}
        .wrap{{max-width:900px;margin:20px auto;background:#fff;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.05);padding:18px}}
        label{{display:block;font-size:12px;color:#374151;margin:6px 0 4px}}
        input,textarea{{width:100%;padding:10px;border:1px solid #d1d5db;border-radius:6px}}
        .row{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
        .actions{{margin-top:14px;display:flex;gap:8px}}
        .btn{{display:inline-block;padding:10px 14px;border:1px solid #d0d7de;border-radius:6px;text-decoration:none;color:#111827;background:#fff;font-weight:600;cursor:pointer}}
        .primary{{background:#0a3d62;color:#fff;border-color:#0a3d62}}
        .summary{{background:#f8fafc;border:1px solid #e5e7eb;border-radius:8px;padding:12px;margin-bottom:14px}}
        .summary b{{color:#0a3d62}}
      </style>
    </head>
    <body>
      <div class="wrap">
        <p><a class="btn" href="/dashboard/repasses/">← Voltar</a></p>
        <h1>Confirmar repasse – histórico #{h.id}</h1>
        <div class="summary">
          <div><b>Cliente:</b> {cliente_nome}</div>
          <div><b>Contrato:</b> {contrato_id} · <b>Imóvel:</b> {endereco}</div>
          <div><b>Tipo:</b> {tipo_txt} · <b>Valor:</b> R$ {valor}</div>
          <div><b>Pago em:</b> {getattr(h, 'data_pagamento', '—')}</div>
        </div>
        <form method="post" enctype="multipart/form-data">
          <input type="hidden" name="csrfmiddlewaretoken" value="{csrf}">
          <div class="row">
            <div>
              <label for="data_repassado">Data do repasse</label>
              <input id="data_repassado" type="date" name="data_repassado" value="">
            </div>
            <div>
              <label for="comprovante">Comprovante (opcional)</label>
              <input id="comprovante" type="file" name="comprovante" />
            </div>
          </div>
          <label for="observacao">Observação (opcional)</label>
          <textarea id="observacao" name="observacao" rows="4" placeholder="Ex.: TED 123, banco X, referência..."></textarea>
          <div class="actions">
            <button class="btn primary" type="submit">Repassado</button>
            <a class="btn" href="/dashboard/repasses/">Cancelar</a>
          </div>
        </form>
      </div>
    </body>
    </html>
    """
    return HttpResponse(html)

@login_required
def historico_repasses(request):
    """
    Tela com seletor de cliente. Ao escolher um cliente, lista os repasses
    (RepasseRegistro) desse cliente agrupados por mês/ano, com alguns detalhes.
    URL: /dashboard/historico/repasses/?cliente_id=<id>
    """
    from dashboard.models import RepasseRegistro
    from clientes.models import Cliente

    # Coleta clientes para o <select>
    clientes = Cliente.objects.all().order_by('nome')
    cliente_id = request.GET.get('cliente_id', '').strip()

    # Se há cliente selecionado, carrega os repasses dele
    registros = []
    if cliente_id.isdigit():
        registros = (
            RepasseRegistro.objects
            .select_related('cliente', 'historico', 'historico__contrato', 'historico__imovel')
            .filter(cliente_id=int(cliente_id))
            .order_by('-data_repassado', '-id')
        )

    # Agrupa por (ano, mes)
    from collections import OrderedDict
    grupos = OrderedDict()
    for r in registros:
        ano = r.data_repassado.year if r.data_repassado else 0
        mes = r.data_repassado.month if r.data_repassado else 0
        key = (ano, mes)
        if key not in grupos:
            grupos[key] = []
        grupos[key].append(r)

    # Helpers
    def mes_nome(m):
        nomes = ["—", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
        try:
            return nomes[m]
        except Exception:
            return str(m)

    # Monta opções do select
    options = ["<option value=''>— selecione —</option>"]
    for c in clientes:
        sel = " selected" if cliente_id and cliente_id.isdigit() and int(cliente_id) == c.id else ""
        nome = getattr(c, 'nome', str(c))
        options.append(f"<option value='{c.id}'{sel}>{nome}</option>")

    # Se houver repasses, monta as linhas agrupadas
    blocos = []
    for (ano, mes), items in grupos.items():
        header = f"<h3 style='margin:18px 0 8px;color:#0a3d62'>{mes_nome(mes)}/{ano}</h3>"
        rows = []
        for r in items:
            comp = getattr(r, 'comprovante', None)
            link = f"<a href='{comp.url}' target='_blank'>Abrir</a>" if comp else '—'
            hist = getattr(r, 'historico', None)
            tipo = getattr(hist, 'tipo', '—') if hist else '—'
            valor = getattr(hist, 'valor', '') if hist else ''
            contrato_id = getattr(getattr(hist, 'contrato', None), 'id', '—') if hist else '—'
            imovel = getattr(getattr(hist, 'imovel', None), 'endereco', '—') if hist else '—'
            rows.append(
                f"<tr>"
                f"<td>#{r.id}</td>"
                f"<td>{r.data_repassado}</td>"
                f"<td>Hist #{getattr(hist,'id','')}</td>"
                f"<td>{tipo}</td>"
                f"<td>R$ {valor}</td>"
                f"<td>Contrato {contrato_id}</td>"
                f"<td>{imovel}</td>"
                f"<td>{link}</td>"
                f"<td>{(r.observacao or '—')[:120]}</td>"
                f"</tr>"
            )
        bloco = (
            header +
            "<div style='overflow:auto'>"+
            "<table style='width:100%;border-collapse:collapse'>"
            "<thead><tr>"
            "<th style='background:#0a3d62;color:#fff;padding:8px;text-align:left'>#</th>"
            "<th style='background:#0a3d62;color:#fff;padding:8px;text-align:left'>Data</th>"
            "<th style='background:#0a3d62;color:#fff;padding:8px;text-align:left'>Histórico</th>"
            "<th style='background:#0a3d62;color:#fff;padding:8px;text-align:left'>Tipo</th>"
            "<th style='background:#0a3d62;color:#fff;padding:8px;text-align:left'>Valor</th>"
            "<th style='background:#0a3d62;color:#fff;padding:8px;text-align:left'>Contrato</th>"
            "<th style='background:#0a3d62;color:#fff;padding:8px;text-align:left'>Imóvel</th>"
            "<th style='background:#0a3d62;color:#fff;padding:8px;text-align:left'>Comprovante</th>"
            "<th style='background:#0a3d62;color:#fff;padding:8px;text-align:left'>Obs</th>"
            "</tr></thead><tbody>"+
            ("".join(rows) if rows else "<tr><td colspan='9'>Sem registros.</td></tr>")+
            "</tbody></table></div>"
        )
        blocos.append(bloco)

    html = f"""
    <!doctype html>
    <html lang="pt-br">
    <head>
      <meta charset="utf-8">
      <title>Histórico de Repasses</title>
      <style>
        body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:#f4f6f9;margin:0}}
        header{{background:#0a3d62;color:#fff;padding:16px 20px}}
        .wrap{{max-width:1100px;margin:20px auto;background:#fff;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.05);padding:18px}}
        .toolbar{{display:flex;gap:8px;align-items:center;margin-bottom:12px}}
        select,button{{padding:8px 12px;border:1px solid #d0d7de;border-radius:6px;background:#fff;font-weight:600;color:#111827}}
        a.btn{{display:inline-block;padding:8px 12px;border:1px solid #d0d7de;border-radius:6px;text-decoration:none;color:#111827;background:#fff;font-weight:600}}
        a.primary{{background:#0a3d62;color:#fff;border-color:#0a3d62}}
      </style>
    </head>
    <body>
      <header><h1>Histórico de Repasses</h1></header>
      <div class="wrap">
        <p><a class="btn" href="/dashboard/painel/">← Voltar ao painel</a></p>
        <form class="toolbar" method="get" action="">
          <label for="cliente_id" style="font-weight:600;color:#374151">Cliente</label>
          <select id="cliente_id" name="cliente_id" onchange="this.form.submit()">
            {''.join(options)}
          </select>
          <noscript><button type="submit">Filtrar</button></noscript>
        </form>
        {(''.join(blocos)) if blocos else ("<p>Selecione um cliente para ver o histórico de repasses.</p>" if not cliente_id else "<p>Nenhum repasse encontrado para o cliente selecionado.</p>")}
      </div>
    </body>
    </html>
    """
    return HttpResponse(html)
@login_required
def marcar_repassado(request, cliente_id):
    messages.info(request, f"Marcando repasse do cliente #{cliente_id} (placeholder).")
    return redirect('repasse_clientes')

from datetime import date, timedelta

def _dias_restantes(contrato):
    fim = getattr(contrato, 'data_fim', None)
    if not fim:
        return None
    return (fim - date.today()).days

# ----------------------------- CONTRATOS: LISTA -----------------------------
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, Http404
from django.db.models import Q
from django import forms
@login_required
def lista_contratos(request):
    try:
        from contratos.models import Contrato
    except Exception:
        return render(request, 'dashboard/contratos.html', {
            'contratos': [],
            'termo_busca': request.GET.get('q', '').strip(),
        })

    q = request.GET.get('q', '').strip()
    qs = Contrato.objects.select_related('imovel', 'cliente', 'inquilino').all()

    if q:
        from django.db.models import Q
        qs = qs.filter(
            Q(inquilino__nome__icontains=q) |
            Q(imovel__endereco__icontains=q)
        )

    contratos = list(qs.order_by('-id'))
    # anexa atributo calculado para facilitar no template
    for c in contratos:
        try:
            c.dias_restantes = _dias_restantes(c)
        except Exception:
            c.dias_restantes = None

    return render(request, 'dashboard/contratos.html', {
        'contratos': contratos,
        'termo_busca': q,
    })
# --------------------------- CONTRATOS: DETALHES ----------------------------
@login_required
def detalhes_contrato(request, contrato_id: int):
    """Detalhes de um contrato específico."""
    try:
        from contratos.models import Contrato
    except Exception:
        raise Http404("Modelo Contrato não encontrado.")

    contrato = get_object_or_404(
        Contrato.objects.select_related('imovel', 'cliente', 'inquilino'),
        pk=contrato_id
    )
    return render(request, 'dashboard/detalhes_contrato.html', {'contrato': contrato})

# --------------------------- CONTRATOS: ADICIONAR ---------------------------
@login_required
def adicionar_contrato(request):
    """Formulário de criação de contrato usando o template customizado."""
    try:
        from contratos.models import Contrato
    except Exception:
        raise Http404("Modelo Contrato não encontrado.")

    class ContratoForm(forms.ModelForm):
        class Meta:
            model = Contrato
            fields = [
                'cliente', 'imovel', 'inquilino', 'valor_aluguel', 'multa',
                'taxa_administracao', 'dia_vencimento', 'data_inicio', 'data_fim',
                'garantias', 'indice_reajuste'
            ]

    if request.method == 'POST':
        form = ContratoForm(request.POST)
        if form.is_valid():
            contrato = form.save()
            return redirect('detalhes_contrato', contrato_id=contrato.id)
    else:
        form = ContratoForm()

    return render(request, 'dashboard/adicionar_contrato.html', {'form': form})

@login_required
def editar_contrato(request, contrato_id: int):
    """Edita contrato. Se ?renovar=1, pré-preenche novas datas para renovação."""
    try:
        from contratos.models import Contrato
    except Exception:
        raise Http404("Modelo Contrato não encontrado.")

    contrato = get_object_or_404(
        Contrato.objects.select_related('imovel', 'cliente', 'inquilino'),
        pk=contrato_id
    )

    class ContratoForm(forms.ModelForm):
        class Meta:
            model = Contrato
            fields = [
                'cliente', 'imovel', 'inquilino', 'valor_aluguel', 'multa',
                'taxa_administracao', 'dia_vencimento', 'data_inicio', 'data_fim',
                'garantias', 'indice_reajuste'
            ]

    initial = {}
    if request.GET.get('renovar') == '1':
        # Pré-preenche novas datas de vigência
        start_base = getattr(contrato, 'data_fim', None) or date.today()
        nova_data_inicio = start_base + timedelta(days=1)
        # tenta +12 meses; sem dependência externa
        try:
            # tentativa com dateutil, se existir no projeto
            from dateutil.relativedelta import relativedelta
            nova_data_fim = nova_data_inicio + relativedelta(years=1)
        except Exception:
            # fallback simples: ~365 dias
            nova_data_fim = nova_data_inicio + timedelta(days=365)

        initial.update({
            'data_inicio': nova_data_inicio,
            'data_fim': nova_data_fim,
        })

    if request.method == 'POST':
        form = ContratoForm(request.POST, instance=contrato)
        if form.is_valid():
            form.save()
            messages.success(request, 'Contrato atualizado com sucesso.')
            return redirect('detalhes_contrato', contrato_id=contrato.id)
    else:
        form = ContratoForm(instance=contrato, initial=initial or None)

    # Flag para mostrar botão "Renovar" também dentro da edição
    dias_restantes = _dias_restantes(contrato)

    return render(request, 'dashboard/editar_contrato.html', {
        'form': form,
        'contrato': contrato,
        'dias_restantes': dias_restantes,
        'pode_renovar': (dias_restantes is not None and dias_restantes <= 7),
    })

# ---------------------- AJAX: IMÓVEIS POR CLIENTE (JSON) --------------------
@login_required
def ajax_imoveis_por_cliente(request):
    """Retorna lista de imóveis (id, endereco) para um cliente (usado no adicionar_contrato)."""
    try:
        from imoveis.models import Imovel
    except Exception:
        return JsonResponse([], safe=False)

    cliente_id = request.GET.get('cliente_id')
    qs = Imovel.objects.all()
    if cliente_id and cliente_id.isdigit():
        qs = qs.filter(cliente_id=int(cliente_id))

    data = [{'id': imv.id, 'endereco': getattr(imv, 'endereco', str(imv))} for imv in qs.order_by('id')]
    return JsonResponse(data, safe=False)


# ====== VIEW: TAXA DE ADMINISTRAÇÃO (tx_adm) ======
@login_required
def tx_adm(request):
    from django.utils import timezone

    # filtros
    mes = (request.GET.get('mes') or '').strip()
    ano = (request.GET.get('ano') or '').strip()
    contrato_id = (request.GET.get('contrato') or '').strip()

    # coleta taxas a partir dos registros de repasse
    from dashboard.models import RepasseRegistro
    qs = (RepasseRegistro.objects
          .select_related('historico', 'historico__contrato', 'historico__contrato__cliente', 'historico__contrato__imovel')
          .all())

    if ano.isdigit():
        qs = qs.filter(data_repassado__year=int(ano))
    if mes.isdigit():
        qs = qs.filter(data_repassado__month=int(mes))
    if contrato_id.isdigit():
        qs = qs.filter(historico__contrato_id=int(contrato_id))

    qs = qs.order_by('-data_repassado', '-id')

    # monta lista no formato esperado pelo template
    registros = []
    total = 0.0
    for r in qs:
        hist = getattr(r, 'historico', None)
        contrato = getattr(hist, 'contrato', None)
        item = {
            'id': r.id,
            'contrato': contrato,
            'percentual': f"{(r.taxa_adm_percentual or 0):.2f}",
            # base de cálculo da taxa é o bruto (aluguel)
            'base': float(r.valor_bruto or 0),
            'base_calculo': float(r.valor_bruto or 0),  # compat: usado no template antigo
            'valor': float(r.taxa_adm_valor or 0),
            'criado_em': getattr(r, 'criado_em', getattr(r, 'data_repassado', None)),
        }
        registros.append(item)
        total += float(r.taxa_adm_valor or 0)

    # meses/anos para os filtros (compatível com o template)
    meses = [
        (1, 'Jan'), (2, 'Fev'), (3, 'Mar'), (4, 'Abr'), (5, 'Mai'), (6, 'Jun'),
        (7, 'Jul'), (8, 'Ago'), (9, 'Set'), (10, 'Out'), (11, 'Nov'), (12, 'Dez'),
    ]

    # anos a partir dos registros; fallback para ano atual
    anos_set = set(qs.values_list('data_repassado__year', flat=True))
    anos = sorted([a for a in anos_set if a] or [timezone.now().year])

    context = {
        'meses': meses,
        'anos': anos,
        'filtros': {
            'mes': int(mes) if mes.isdigit() else '',
            'ano': int(ano) if ano.isdigit() else '',
            'contrato': int(contrato_id) if contrato_id.isdigit() else '',
        },
        'registros': registros,
        'total': total,
    }

    return render(request, 'dashboard/tx_adm.html', context)