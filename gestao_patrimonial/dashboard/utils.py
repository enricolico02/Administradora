# dashboard/utils.py

from urllib.parse import quote

def gerar_link_whatsapp(contrato):
    telefone = contrato.inquilino.telefone
    nome = contrato.inquilino.nome
    mensagem = (
        f"Olá {nome}, tudo bem? "
        f"Aqui é da administração. "
        f"Estamos entrando em contato pois seu aluguel vence em breve. "
        f"Por gentileza, verifique o boleto ou entre em contato conosco. "
        f"Se já estiver pago, desconsidere. Obrigado!"
    )
    link = f"https://wa.me/55{telefone}?text={quote(mensagem)}"
    return link


def gerar_link_email(contrato):
    email = contrato.inquilino.email
    assunto = "🔔 Lembrete de Vencimento do Aluguel"
    corpo = (
        f"Olá {contrato.inquilino.nome},\n\n"
        f"Este é um lembrete de que o aluguel do imóvel localizado em "
        f"{contrato.imovel.endereco} está prestes a vencer.\n\n"
        f"Se já foi pago, por favor desconsidere. Caso contrário, entre em contato conosco.\n\n"
        f"Atenciosamente,\n"
        f"Equipe da Administração"
    )
    return f"mailto:{email}?subject={quote(assunto)}&body={quote(corpo)}"

#AJUSTE IPCA E IGPM

from contratos.models import Contrato
from datetime import date

# Valores inputados para IPCA e IGPM
from contratos.models import IndiceReajuste

def obter_indice(nome):
    try:
        return IndiceReajuste.objects.get(nome=nome).valor
    except IndiceReajuste.DoesNotExist:
        return Decimal('0.05')  # valor padrão


from decimal import Decimal, ROUND_HALF_UP
from datetime import date

def aplicar_reajuste_contrato(contrato):
    hoje = date.today()

    # ✅ Verifica se já foi reajustado hoje
    if contrato.data_ultimo_reajuste == hoje:
        return None  # já foi reajustado hoje, não faz nada

    indice = contrato.indice_reajuste.upper() if contrato.indice_reajuste else 'IPCA'
    percentual = obter_indice(indice)  # já está retornando Decimal

    novo_valor = contrato.valor_aluguel * (Decimal('1') + percentual)

    # ✅ Salva valor anterior antes de reajustar
    contrato.valor_aluguel_anterior = contrato.valor_aluguel

    contrato.valor_aluguel = novo_valor.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    contrato.data_ultimo_reajuste = hoje
    contrato.save()

    return contrato




def aplicar_reajuste_automatico():
    hoje = date.today()
    contratos_reajustados = []

    contratos = Contrato.objects.all()
    for contrato in contratos:
        if contrato.data_inicio.month == hoje.month and contrato.data_inicio.day == hoje.day:
            contrato_reajustado = aplicar_reajuste_contrato(contrato)
            contratos_reajustados.append(contrato_reajustado)

    return contratos_reajustados

