from contratos.models import Contrato, CobrancaMensal
from datetime import date
from decimal import Decimal, ROUND_HALF_UP


def atualizar_cobrancas():
    hoje = date.today()
    contratos = Contrato.objects.all()

    for contrato in contratos:
        vencimento = date(hoje.year, hoje.month, contrato.dia_vencimento)
        cobranca, criada = CobrancaMensal.objects.get_or_create(
            contrato=contrato,
            mes=hoje.month,
            ano=hoje.year,
            defaults={
                'valor': contrato.valor_aluguel,
                'data_vencimento': vencimento,
                'status': 'PENDENTE',
                'aplicar_multa': False  # default desmarcado
            }
        )

        # Se a cobrança já existia e está vencida e ainda não foi paga → marcar como ATRASADO
        if not criada and cobranca.status != 'PAGO' and cobranca.data_vencimento < hoje:
            cobranca.status = 'ATRASADO'
            cobranca.save()

#atualizar_cobrancas()
