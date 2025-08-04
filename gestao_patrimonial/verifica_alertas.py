import os
import django
from datetime import date, timedelta

# Inicializa o Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'gestao_patrimonial.settings')
django.setup()

from contratos.models import Contrato

hoje = date.today()
alerta_dias = 7

print("\n📢 Contratos com vencimento nos próximos 7 dias:\n")

contratos = Contrato.objects.all()
encontrados = False

for contrato in contratos:
    # Calcula a próxima data de vencimento
    dia_venc = contrato.dia_vencimento
    proximo_venc = date(hoje.year, hoje.month, dia_venc)

    # Se o dia já passou este mês, usa o mês seguinte
    if proximo_venc < hoje:
        if hoje.month == 12:
            proximo_venc = date(hoje.year + 1, 1, dia_venc)
        else:
            proximo_venc = date(hoje.year, hoje.month + 1, dia_venc)

    dias_faltando = (proximo_venc - hoje).days

    if dias_faltando == alerta_dias:
        print(f"- {contrato.cliente.nome} / Imóvel: {contrato.imovel} → Vence em {dias_faltando} dias ({proximo_venc})")
        encontrados = True

if not encontrados:
    print("Nenhum contrato com vencimento em 7 dias.\n")
