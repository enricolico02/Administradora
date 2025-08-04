from django.db import models
from clientes.models import Cliente
from imoveis.models import Imovel
from inquilinos.models import Inquilino
from datetime import date
from django.db import models
from decimal import Decimal



class IndiceReajuste(models.Model):
    nome = models.CharField(max_length=10, choices=[('IPCA', 'IPCA'), ('IGPM', 'IGPM')], unique=True)
    valor = models.DecimalField(max_digits=6, decimal_places=4)  # Ex: 0.0450 para 4,50%

    def __str__(self):
        return f"{self.nome}: {self.valor * 100:.2f}%"


class Contrato(models.Model):
    GARANTIAS_CHOICES = [
        ('fiador', 'Fiador'),
        ('seguro_fianca', 'Seguro Fiança'),
        ('calcao', 'Caução de imóvel'),
        ('titulo_capitalizacao', 'Depósito/Título de Capitalização'),
    ]
    INDICE_REAJUSTE_CHOICES = [
        ('IPCA', 'IPCA'),
        ('IGPM', 'IGPM'),
    ]


    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE)
    imovel = models.ForeignKey(Imovel, on_delete=models.CASCADE)
    inquilino = models.ForeignKey(Inquilino, on_delete=models.CASCADE)
    data_inicio = models.DateField()
    data_fim = models.DateField()
    valor_aluguel = models.DecimalField(max_digits=10, decimal_places=2)
    valor_aluguel_anterior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    multa = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    taxa_administracao = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('10.00'), help_text="Percentual da taxa de administração (ex: 10.00 para 10%)")
    dia_vencimento = models.IntegerField()
    pago = models.BooleanField(default=False)
    indice_reajuste = models.CharField(max_length=4, choices=INDICE_REAJUSTE_CHOICES, default='IPCA')
    garantias = models.JSONField(default=list, blank=True)  # Armazena uma lista com as garantias
    data_ultimo_reajuste = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"{self.imovel} alugado por {self.inquilino} até {self.data_fim}"

class CobrancaMensal(models.Model):
    contrato = models.ForeignKey(Contrato, on_delete=models.CASCADE)
    mes = models.IntegerField()  # 1 a 12
    ano = models.IntegerField()
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    aplicar_multa = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=[
        ('PENDENTE', 'Pendente'),
        ('PAGO', 'Pago'),
        ('ATRASADO', 'Atrasado'),
    ], default='PENDENTE')
    data_vencimento = models.DateField()
    data_pagamento = models.DateField(null=True, blank=True)
    repassado = models.BooleanField(default=False)
    data_repassado = models.DateField(null=True, blank=True)

    class Meta:
        unique_together = ('contrato', 'mes', 'ano')

    def __str__(self):
        return f'{self.contrato} - {self.mes}/{self.ano} - {self.status}'