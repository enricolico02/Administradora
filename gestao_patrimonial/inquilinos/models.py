from django.db import models

class Inquilino(models.Model):
    nome = models.CharField(max_length=100)
    rg = models.CharField(max_length=20, blank=True)
    cpf = models.CharField(max_length=14)
    estado_civil = models.CharField(max_length=30, blank=True)
    profissao = models.CharField(max_length=50, blank=True)
    telefone = models.CharField(max_length=20)
    email = models.EmailField()

    def __str__(self):
        return self.nome
