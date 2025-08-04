from django.shortcuts import render, get_object_or_404
from datetime import date, timedelta, datetime
from contratos.models import Contrato
from clientes.models import Cliente
from imoveis.models import Imovel
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from contratos.models import CobrancaMensal
from django.views.decorators.http import require_POST
from dashboard.utils import gerar_link_whatsapp, gerar_link_email
from decimal import Decimal, ROUND_HALF_UP
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from imoveis.models import Despesa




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

    # AGORA DEFINIMOS O CONTEXTO
    context = {
        'contratos_vencendo': contratos_vencendo,
        'receita_mensal': receita_mensal,
        'total_clientes': Cliente.objects.count(),
        'total_imoveis': Imovel.objects.count(),
        'hoje': hoje,
        'status_cobrancas': status_cobrancas,
        'contratos_a_vencer': contratos_a_vencer,
    }

    return render(request, 'dashboard/painel.html', context)


#COBRANCA PAINEL
from contratos.utils import gerar_cobrancas_mensais
from dashboard.scripts.atualizar_cobrancas import atualizar_cobrancas

@login_required
def gerar_cobrancas_view(request):
    gerar_cobrancas_mensais()
    messages.success(request, "Cobranças do mês geradas com sucesso!")
    return redirect('painel')

@login_required
def atualizar_cobrancas_view(request):
    atualizar_cobrancas()
    messages.success(request, "Status das cobranças atualizado com sucesso!")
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
        messages.success(request, "Cobrança marcada como paga com sucesso.")
    except CobrancaMensal.DoesNotExist:
        messages.error(request, "Cobrança não encontrada.")
    return redirect('painel')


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
        multa = contrato.valor_aluguel * (contrato.multa / Decimal('100'))
        cobranca.valor = (contrato.valor_aluguel + multa).quantize(Decimal('0.01'))
        cobranca.aplicar_multa = True
        cobranca.save()
        messages.success(request, "Multa aplicada com sucesso.")
    else:
        messages.warning(request, "A multa já foi aplicada ou a cobrança não está marcada como atrasada.")

    return redirect('painel')





# LISTA DE CLIENTES
from django.contrib import messages
from dashboard.forms import ClienteForm
from django.db.models import Q
from django.shortcuts import redirect, render
from django.contrib.auth.decorators import login_required
from clientes.models import Cliente

# LISTA DE CLIENTES COM FILTRO
@login_required
def lista_clientes(request):
    termo_busca = request.GET.get('q', '')

    if termo_busca:
        clientes = Cliente.objects.filter(
            Q(nome__icontains=termo_busca) | Q(email__icontains=termo_busca)
        )
    else:
        clientes = Cliente.objects.all()

    return render(request, 'dashboard/clientes.html', {
        'clientes': clientes,
        'termo_busca': termo_busca
    })

# NOVA PÁGINA DE ADIÇÃO DE CLIENTE
@login_required
def adicionar_cliente(request):
    if request.method == 'POST':
        form = ClienteForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Cliente cadastrado com sucesso!")
            return redirect('lista_clientes')
        else:
            messages.error(request, "Erro ao cadastrar o cliente. Verifique os dados.")
    else:
        form = ClienteForm()
    return render(request, 'dashboard/adicionar_cliente.html', {'form': form})



# LISTA DE IMÓVEIS DE UM CLIENTE
@login_required
def imoveis_do_cliente(request, cliente_id):
    cliente = get_object_or_404(Cliente, id=cliente_id)
    imoveis = Imovel.objects.filter(cliente=cliente)

    # Cria dicionário de imóvel -> contrato (se existir)
    contratos_por_imovel = {
        contrato.imovel.id: contrato.valor_aluguel
        for contrato in Contrato.objects.filter(imovel__in=imoveis)
    }

    return render(request, 'dashboard/imoveis_do_cliente.html', {
        'cliente': cliente,
        'imoveis': imoveis,
        'contratos_por_imovel': contratos_por_imovel,
    })
#DETALHES DO IMOVEL
from django.shortcuts import get_object_or_404

from imoveis.forms import DespesaForm
from django.db.models import Sum

@login_required
def detalhes_imovel(request, imovel_id):
    imovel = get_object_or_404(Imovel, id=imovel_id)
    despesas = imovel.despesas.all().order_by('-data')

    # Formulário para adicionar nova despesa
    if request.method == 'POST':
        form = DespesaForm(request.POST)
        if form.is_valid():
            nova_despesa = form.save(commit=False)
            nova_despesa.imovel = imovel
            nova_despesa.save()
            messages.success(request, "Despesa adicionada com sucesso.")
            return redirect('detalhes_imovel', imovel_id=imovel.id)
    else:
        form = DespesaForm()

    # Soma total das despesas
    total_despesas = despesas.aggregate(Sum('valor'))['valor__sum'] or 0

    return render(request, 'dashboard/detalhes_imovel.html', {
        'imovel': imovel,
        'despesas': despesas,
        'form': form,
        'total_despesas': total_despesas,
    })


#REPASSE - PROPRIETARIOS

from contratos.models import CobrancaMensal, Contrato
from imoveis.models import Despesa
from decimal import Decimal, ROUND_HALF_UP
from django.db.models import Sum
from datetime import date
from django.contrib.auth.decorators import login_required

@login_required
def repasse_clientes(request):
    hoje = date.today()

    # Pegamos SOMENTE as Cobrancas que já foram pagas e não foram repassadas
    cobrancas = CobrancaMensal.objects.filter(
        status='PAGO',
        repassado=False
    ).select_related('contrato', 'contrato__cliente', 'contrato__imovel')

    detalhes_repasses = {}

    for cobranca in cobrancas:
        contrato = cobranca.contrato
        cliente = contrato.imovel.cliente

        if cliente not in detalhes_repasses:
            detalhes_repasses[cliente] = {
                'itens': [],
                'total': Decimal('0.00')
            }

        aluguel = cobranca.valor
        iptu = contrato.imovel.valor_iptu or Decimal('0.00')
        condominio = contrato.imovel.valor_condominio or Decimal('0.00')
        taxa_percentual = contrato.taxa_administracao or Decimal('0.00')
        taxa_adm = (aluguel * (taxa_percentual / Decimal('100'))).quantize(Decimal('0.01'))

        # Soma de despesas do mesmo mês e ano da cobrança
        despesas_extras = Despesa.objects.filter(
            imovel=contrato.imovel,
            data__year=cobranca.ano,
            data__month=cobranca.mes
        ).aggregate(total=Sum('valor'))['total'] or Decimal('0.00')

        valor_liquido = aluguel - iptu - condominio - taxa_adm - despesas_extras
        valor_liquido = valor_liquido.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        detalhes_repasses[cliente]['itens'].append({
            'cobranca_id': cobranca.id,
            'contrato_id': contrato.id,
            'mes': cobranca.mes,
            'ano': cobranca.ano,
            'aluguel': aluguel,
            'iptu': iptu,
            'condominio': condominio,
            'taxa_adm': taxa_adm,
            'despesas_extras': despesas_extras,
            'valor_liquido': valor_liquido
        })

        detalhes_repasses[cliente]['total'] += valor_liquido

    # ❗ Remove clientes com repasse exato igual a 0
    detalhes_repasses = {
        cliente: info for cliente, info in detalhes_repasses.items()
        if info['total'] != Decimal('0.00')
    }

    return render(request, 'dashboard/repasse.html', {
        'detalhes_repasses': detalhes_repasses
    })


from django.shortcuts import redirect, get_object_or_404
from contratos.models import CobrancaMensal
from clientes.models import Cliente
from django.contrib.auth.decorators import login_required

@login_required
def marcar_repassado(request, cliente_id):
    if request.method == 'POST':
        cobrancas = CobrancaMensal.objects.filter(
            contrato__imovel__cliente_id=cliente_id,
            status='PAGO',
            repassado=False
        )

        from datetime import date
        for cobranca in cobrancas:
            cobranca.repassado = True
            cobranca.data_repassado = date.today()
            cobranca.save()

    return redirect('repasse_clientes')

@login_required
def historico_repasses(request):
    cobrancas_repassadas = CobrancaMensal.objects.filter(
        repassado=True
    ).select_related('contrato', 'contrato__cliente', 'contrato__imovel').order_by('-data_repassado')

    return render(request, 'dashboard/historico_repasses.html', {
        'cobrancas_repassadas': cobrancas_repassadas
    })


from django.contrib.auth import authenticate, login
from django.shortcuts import redirect

def login_view(request):
    # Se for um envio de formulário (POST), processa os dados
    if request.method == 'POST':
        username = request.POST.get('username')  # pega o nome de usuário do formulário
        senha = request.POST.get('senha')        # pega a senha do formulário

        # Autentica o usuário
        user = authenticate(request, username=username, password=senha)

        if user is not None:
            # Se o usuário for válido, faz login e redireciona para o painel
            login(request, user)
            return redirect('painel')  # <- este 'painel' é o nome da view definida em dashboard/urls.py
        else:
            # Se não conseguir autenticar, exibe a tela de login novamente com erro
            erro = "Usuário ou senha inválidos"
            return render(request, 'dashboard/login.html', {'erro': erro})

    # Se for um acesso comum (GET), mostra apenas o formulário de login
    return render(request, 'dashboard/login.html')

from inquilinos.models import Inquilino  # se ainda não tiver importado

#LISTA DE CONTRATOS

from django.db.models import Q

@login_required
def lista_contratos(request):
    termo_busca = request.GET.get('q', '')

    if termo_busca:
        contratos = Contrato.objects.select_related('imovel', 'inquilino').filter(
            Q(id__iexact=termo_busca) |
            Q(imovel__endereco__icontains=termo_busca) |
            Q(inquilino__nome__icontains=termo_busca)
        )
    else:
        contratos = Contrato.objects.select_related('imovel', 'inquilino').all()

    return render(request, 'dashboard/contratos.html', {
        'contratos': contratos,
        'termo_busca': termo_busca
    })

def logout_view(request):
    logout(request)
    return redirect('login')  # redireciona para a página de login

# ADICIONAR CONTRATO
from dashboard.forms import ContratoForm  # criaremos no próximo passo

@login_required
def adicionar_contrato(request):
    if request.method == 'POST':
        form = ContratoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Contrato cadastrado com sucesso!")
            return redirect('lista_contratos')
        else:
            messages.error(request, "Erro ao cadastrar o contrato. Verifique os dados.")
    else:
        form = ContratoForm()

    return render(request, 'dashboard/adicionar_contrato.html', {'form': form})

#DETALHE CONTRATO
@login_required
def detalhes_contrato(request, contrato_id):
    contrato = get_object_or_404(Contrato, id=contrato_id)
    return render(request, 'dashboard/detalhes_contrato.html', {'contrato': contrato})


#LISTA DE INQUILINOS
from inquilinos.models import Inquilino
from dashboard.forms import InquilinoForm  # criaremos no próximo passo
from django.db.models import Q

@login_required
def lista_inquilinos(request):
    termo_busca = request.GET.get('q', '')
    if termo_busca:
        inquilinos = Inquilino.objects.filter(Q(nome__icontains=termo_busca) | Q(email__icontains=termo_busca))
    else:
        inquilinos = Inquilino.objects.all()

    if request.method == 'POST':
        form = InquilinoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Inquilino cadastrado com sucesso!")
            return redirect('lista_inquilinos')
        else:
            messages.error(request, "Erro ao cadastrar o inquilino. Verifique os dados.")
    else:
        form = InquilinoForm()

    return render(request, 'dashboard/inquilinos.html', {
        'inquilinos': inquilinos,
        'form': form,
        'termo_busca': termo_busca
    })
from dashboard.forms import InquilinoForm  # já foi criado

@login_required
def adicionar_inquilino(request):
    if request.method == 'POST':
        form = InquilinoForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Inquilino adicionado com sucesso!")
            return redirect('lista_inquilinos')
        else:
            messages.error(request, "Erro ao adicionar o inquilino. Verifique os dados.")
    else:
        form = InquilinoForm()

    return render(request, 'dashboard/adicionar_inquilino.html', {'form': form})

#DETALHES INQUILINO
from inquilinos.models import Inquilino
from contratos.models import Contrato

@login_required
def detalhes_inquilino(request, inquilino_id):
    inquilino = get_object_or_404(Inquilino, id=inquilino_id)
    contratos = Contrato.objects.filter(inquilino=inquilino).select_related('imovel')

    return render(request, 'dashboard/detalhes_inquilino.html', {
        'inquilino': inquilino,
        'contratos': contratos,
    })


#LISTA IMOVEIS
from imoveis.models import Imovel
from django.db.models import Q

@login_required
def lista_imoveis(request):
    termo_busca = request.GET.get('q', '')
    if termo_busca:
        imoveis = Imovel.objects.filter(
            Q(cliente__nome__icontains=termo_busca) |
            Q(endereco__icontains=termo_busca)
        ).select_related('cliente')
    else:
        imoveis = Imovel.objects.select_related('cliente').all()

    return render(request, 'dashboard/imoveis.html', {
        'imoveis': imoveis,
        'termo_busca': termo_busca
    })

#ADICIONAR IMOVEL

from dashboard.forms import ImovelForm  # certifique-se de importar
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages

def adicionar_imovel(request, cliente_id=None):
    cliente = None
    if cliente_id:
        cliente = get_object_or_404(Cliente, id=cliente_id)

    if request.method == 'POST':
        form = ImovelForm(request.POST)
        if form.is_valid():
            imovel = form.save(commit=False)
            if cliente:
                imovel.cliente = cliente  # associa o cliente automaticamente
            imovel.save()
            messages.success(request, "Imóvel cadastrado com sucesso!")
            return redirect('imoveis_do_cliente', cliente.id if cliente else imovel.cliente.id)
        else:
            messages.error(request, "Erro ao cadastrar o imóvel. Verifique os dados.")
    else:
        form = ImovelForm(initial={'cliente': cliente}) if cliente else ImovelForm()

    return render(request, 'dashboard/adicionar_imovel.html', {'form': form, 'cliente': cliente})

#REAJUSTE IPCA IGPM
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, get_object_or_404
from datetime import date
from contratos.models import Contrato
from dashboard.utils import aplicar_reajuste_contrato, aplicar_reajuste_automatico

# Reajustar apenas um contrato, se for o dia do aniversário
@login_required
def reajustar_contrato(request, contrato_id):
    contrato = get_object_or_404(Contrato, id=contrato_id)
    hoje = date.today()

    if hoje.month == contrato.data_inicio.month and hoje.day == contrato.data_inicio.day:
        contrato_reajustado = aplicar_reajuste_contrato(contrato)
        if contrato_reajustado:
            messages.success(request, f"Contrato {contrato.id} reajustado com sucesso.")
        else:
            messages.info(request, f"Contrato {contrato.id} já foi reajustado hoje.")
    else:
        messages.warning(request, f"Contrato {contrato.id} não está no aniversário. Reajuste não aplicado.")

    return redirect('painel')

# Reajustar todos os contratos com aniversário hoje
@login_required
def reajustar_alugueis(request):
    contratos_reajustados = aplicar_reajuste_automatico()

    # Remove os que não foram reajustados (retornam None)
    contratos_reajustados = [c for c in contratos_reajustados if c is not None]

    if contratos_reajustados:
        messages.success(request, f"{len(contratos_reajustados)} contrato(s) reajustado(s) com sucesso.")
    else:
        messages.warning(request, "Nenhum contrato foi reajustado hoje.")

    return redirect('painel')

from dashboard.forms import IndiceReajusteForm
from contratos.models import IndiceReajuste

@login_required
def atualizar_indices(request):
    if request.method == 'POST':
        form = IndiceReajusteForm(request.POST)
        if form.is_valid():
            indice, _ = IndiceReajuste.objects.update_or_create(
                nome=form.cleaned_data['nome'],
                defaults={'valor': form.cleaned_data['valor']}
            )
            messages.success(request, f"{indice.nome} atualizado com sucesso!")
            return redirect('painel')
    else:
        form = IndiceReajusteForm()

    return render(request, 'dashboard/atualizar_indices.html', {'form': form})

@login_required
def desfazer_reajuste_hoje(request):
    hoje = date.today()
    contratos = Contrato.objects.filter(data_ultimo_reajuste=hoje)

    reajustes_desfeitos = 0
    for contrato in contratos:
        if contrato.valor_aluguel_anterior:
            contrato.valor_aluguel = contrato.valor_aluguel_anterior
            contrato.valor_aluguel_anterior = None
            contrato.data_ultimo_reajuste = None
            contrato.save()
            reajustes_desfeitos += 1

    if reajustes_desfeitos:
        messages.success(request, f"{reajustes_desfeitos} reajuste(s) desfeito(s) com sucesso.")
    else:
        messages.warning(request, "Nenhum reajuste foi desfeito (talvez nada tenha sido reajustado hoje).")

    return redirect('painel')

#GERAR_PDF

from django.template.loader import get_template
from django.http import HttpResponse
from xhtml2pdf import pisa
from contratos.models import CobrancaMensal
from django.contrib.auth.decorators import login_required

@login_required
def historico_repasses_pdf(request):
    cobrancas_repassadas = CobrancaMensal.objects.filter(
        repassado=True
    ).select_related('contrato', 'contrato__cliente', 'contrato__imovel').order_by('-data_repassado')

    # Carrega o template HTML
    template_path = 'dashboard/historico_repasses_pdf.html'
    context = {'cobrancas_repassadas': cobrancas_repassadas}
    template = get_template(template_path)
    html = template.render(context)

    # Cria o PDF
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="historico_repasses.pdf"'

    pisa_status = pisa.CreatePDF(html, dest=response)

    if pisa_status.err:
        return HttpResponse('Erro ao gerar PDF: %s' % pisa_status.err)

    return response

from django.shortcuts import get_object_or_404
from clientes.models import Cliente
from django.template.loader import get_template
from django.http import HttpResponse
from xhtml2pdf import pisa
from contratos.models import CobrancaMensal
from django.contrib.auth.decorators import login_required
import os   # <----- ADICIONA ESTA LINHA
from django.conf import settings


@login_required
def extrato_repasses_cliente(request, cliente_id):
    from django.utils import timezone
    now = timezone.now()

    cliente = get_object_or_404(Cliente, id=cliente_id)

    # Busca as cobranças repassadas desse cliente
    cobrancas_repassadas = CobrancaMensal.objects.filter(
        contrato__imovel__cliente=cliente,
        repassado=True
    ).select_related('contrato', 'contrato__imovel').order_by('-data_repassado')

    # Monta os dados para o extrato
    itens_extrato = []

    for cobranca in cobrancas_repassadas:
        contrato = cobranca.contrato
        imovel = contrato.imovel

        aluguel = contrato.valor_aluguel
        iptu = imovel.valor_iptu or Decimal('0.00')
        condominio = imovel.valor_condominio or Decimal('0.00')
        taxa_percentual = contrato.taxa_administracao or Decimal('0.00')
        taxa_adm = (aluguel * (taxa_percentual / Decimal('100'))).quantize(Decimal('0.01'))

        # Soma de despesas do mesmo mês/ano da cobrança
        despesas_extras = Despesa.objects.filter(
            imovel=imovel,
            data__year=cobranca.ano,
            data__month=cobranca.mes
        ).aggregate(total=Sum('valor'))['total'] or Decimal('0.00')

        valor_liquido = aluguel - iptu - condominio - taxa_adm - despesas_extras
        valor_liquido = valor_liquido.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        itens_extrato.append({
            'imovel': imovel,
            'contrato_id': contrato.id,
            'mes': cobranca.mes,
            'ano': cobranca.ano,
            'aluguel': aluguel,
            'iptu': iptu,
            'condominio': condominio,
            'taxa_adm': taxa_adm,
            'despesas_extras': despesas_extras,
            'valor_liquido': valor_liquido,
            'data_repassado': cobranca.data_repassado,
        })

    # Caminho absoluto da logo
    logo_path = os.path.join(settings.BASE_DIR, 'dashboard', 'static', 'nova_era_logo.png')

    template_path = 'dashboard/extrato_repasses_cliente_pdf.html'
    context = {
        'cliente': cliente,
        'itens_extrato': itens_extrato,  # agora mandamos a lista completa
        'logo_path': logo_path,
        'now': now,  # opcional para rodapé
    }
    template = get_template(template_path)
    html = template.render(context)

    # Gera o PDF
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="extrato_repasses_{cliente.nome}.pdf"'

    pisa_status = pisa.CreatePDF(html, dest=response)

    if pisa_status.err:
        return HttpResponse('Erro ao gerar PDF: %s' % pisa_status.err)

    return response




#LOGOUT

from django.contrib.auth import logout
from django.shortcuts import redirect, render

def logout_view(request):
    logout(request)
    return render(request, 'dashboard/logout.html')
