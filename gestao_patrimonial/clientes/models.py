from django.db import models

class Cliente(models.Model):
    nome = models.CharField(max_length=100)
    rg = models.CharField(max_length=20, blank=True, null=True)
    cpf = models.CharField(max_length=14)
    profissao = models.CharField(max_length=100, blank=True, null=True)
    estado_civil = models.CharField(max_length=20, blank=True, null=True)
    email = models.EmailField()
    telefone = models.CharField(max_length=20)
    chave_pix = models.CharField(max_length=100, blank=True, null=True)
    banco = models.CharField(max_length=50, blank=True, null=True)
    agencia = models.CharField(max_length=10, blank=True, null=True)
    conta_corrente = models.CharField(max_length=20, blank=True, null=True)

    def __str__(self):
        return self.nome
