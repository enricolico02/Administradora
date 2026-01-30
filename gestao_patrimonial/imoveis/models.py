from django.db import models
from clientes.models import Cliente


class Imovel(models.Model):
    TIPOS = [
        ('casa', 'Casa'),
        ('apartamento', 'Apartamento'),
        ('sala', 'Sala Comercial'),
        ('outro', 'Outro'),
    ]

    tipo = models.CharField(max_length=20, choices=TIPOS)
    endereco = models.TextField()
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='imoveis')

    # Novos campos
    matriculas = models.CharField(max_length=255, blank=True)
    contribuinte = models.CharField(max_length=100, blank=True)
    cep = models.CharField(max_length=10, blank=True)
    cidade = models.CharField(max_length=100, blank=True)
    estado = models.CharField(max_length=2, blank=True)
    valor_condominio = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    valor_iptu = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Novo(s) campos
    valor_iptu_vaga = models.DecimalField(max_digits=10, decimal_places=2, default=0, blank=True, null=True)
    dia_condominio = models.PositiveSmallIntegerField(blank=True, null=True, help_text="Dia do mês de vencimento do condomínio (1-31)")
    dia_iptu = models.PositiveSmallIntegerField(blank=True, null=True, help_text="Dia do mês de vencimento do IPTU (1-31)")

    def __str__(self):
        return f"{self.tipo.title()} - {self.endereco[:30]}..."

from django.db import models

class Despesa(models.Model):
    imovel = models.ForeignKey('Imovel', on_delete=models.CASCADE, related_name='despesas')
    descricao = models.CharField(max_length=255)
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    # Novo bloco
    TIPO_CHOICES = [
        ('CONDOMINIO', 'Condomínio'),
        ('IPTU', 'IPTU'),
        ('IPTU_VAGA', 'IPTU (Vaga)'),
    ]
    tipo = models.CharField(max_length=12, choices=TIPO_CHOICES, default='CONDOMINIO')
    pago = models.BooleanField(default=False)
    data_pagamento = models.DateField(null=True, blank=True)
    data = models.DateField()

    def __str__(self):
        return f"{self.descricao} - R$ {self.valor} em {self.data}"

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['imovel', 'tipo', 'data'], name='uniq_despesa_por_imovel_tipo_data')
        ]
