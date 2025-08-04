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

    def __str__(self):
        return f"{self.tipo.title()} - {self.endereco[:30]}..."

from django.db import models

class Despesa(models.Model):
    imovel = models.ForeignKey('Imovel', on_delete=models.CASCADE, related_name='despesas')
    descricao = models.CharField(max_length=255)
    valor = models.DecimalField(max_digits=10, decimal_places=2)
    data = models.DateField()

    def __str__(self):
        return f"{self.descricao} - R$ {self.valor} em {self.data}"
