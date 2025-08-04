from datetime import date
from .models import Contrato, CobrancaMensal
from calendar import monthrange

def gerar_cobrancas_mensais():
    hoje = date.today()
    mes_atual = hoje.month
    ano_atual = hoje.year

    contratos = Contrato.objects.filter(data_inicio__lte=hoje, data_fim__gte=hoje)

    for contrato in contratos:
        # Evita duplicidade
        if CobrancaMensal.objects.filter(contrato=contrato, mes=mes_atual, ano=ano_atual).exists():
            continue

        # Define a data de vencimento
        ultimo_dia = monthrange(ano_atual, mes_atual)[1]
        dia_venc = min(contrato.dia_vencimento, ultimo_dia)
        vencimento = date(ano_atual, mes_atual, dia_venc)

        # Cria a cobrança
        CobrancaMensal.objects.create(
            contrato=contrato,
            mes=mes_atual,
            ano=ano_atual,
            valor=contrato.valor_aluguel,
            status='PENDENTE' if vencimento >= hoje else 'ATRASADO',
            data_vencimento=vencimento
        )
