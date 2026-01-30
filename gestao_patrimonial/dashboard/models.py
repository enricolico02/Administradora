from django.db import models
from django.conf import settings


class AuditLog(models.Model):
    ACTION_CHOICES = [
        ("LOGIN", "Login"),
        ("LOGOUT", "Logout"),
        ("GERAR_TUDO", "Gerar cobranças + contas"),
        ("PAGAR_COBRANCA", "Marcar cobrança paga"),
        ("PAGAR_DESPESA", "Marcar despesa paga"),
        ("APLICAR_MULTA", "Aplicar multa"),
        ("REVERTER_HIST", "Reverter histórico"),
        ("OUTRO", "Outro"),
    ]

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_events",
    )
    action = models.CharField(max_length=32, choices=ACTION_CHOICES)
    message = models.TextField(blank=True, default="")
    details = models.JSONField(null=True, blank=True)
    object_repr = models.CharField(max_length=255, blank=True, default="")
    ref_id = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["created_at"]),
            models.Index(fields=["action"]),
        ]

    def __str__(self):
        who = self.actor.username if self.actor else "sistema"
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {who} - {self.action}: {self.message}"


# ---- RepasseRegistro model (top-level) ----
class RepasseRegistro(models.Model):
    historico = models.OneToOneField(
        'contratos.PagamentoHistorico',
        on_delete=models.CASCADE,
        related_name='repasse_registro',
    )
    cliente = models.ForeignKey(
        'clientes.Cliente',
        on_delete=models.PROTECT,
        related_name='repasses_registrados',
    )
    data_repassado = models.DateField()
    comprovante = models.FileField(upload_to='repasses/%Y/%m/', blank=True, null=True)
    observacao = models.TextField(blank=True, null=True)

    # Campos financeiros do repasse
    valor_bruto = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    taxa_adm_percentual = models.DecimalField(max_digits=5, decimal_places=2, default=0)  # ex.: 8.00 = 8%
    taxa_adm_valor = models.DecimalField(max_digits=12, decimal_places=2, default=0)      # R$ abatido da adm
    descontos_condominio = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    descontos_iptu = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    descontos_extras = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    valor_liquido = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    criado_em = models.DateTimeField(auto_now_add=True)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='repasses_criados'
    )

    class Meta:
        verbose_name = 'Repasse Registrado'
        verbose_name_plural = 'Repasses Registrados'
        ordering = ['-data_repassado', '-id']

    def __str__(self):
        return f"Repasse #{self.id} – hist {getattr(self.historico, 'id', '-')} – {getattr(self.cliente, 'nome', '')}"


class ReceitaAdministracao(models.Model):
    """
    Receita da administradora referente à taxa de administração sobre um aluguel efetivamente pago.
    Uma linha por PagamentoHistorico (ALUGUEL).
    """
    historico = models.OneToOneField(
        'contratos.PagamentoHistorico',
        on_delete=models.PROTECT,
        related_name='receita_adm'
    )
    contrato = models.ForeignKey(
        'contratos.Contrato',
        on_delete=models.PROTECT,
        related_name='receitas_adm'
    )
    percentual = models.DecimalField(max_digits=5, decimal_places=2, default=0)  # ex.: 8.00 = 8%
    base_calculo = models.DecimalField(max_digits=12, decimal_places=2, default=0)  # valor do aluguel recebido
    valor = models.DecimalField(max_digits=12, decimal_places=2, default=0)        # taxa efetiva (R$)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Receita de Administração"
        verbose_name_plural = "Receitas de Administração"
        ordering = ("-criado_em",)

    def __str__(self):
        return f"Tx.adm R$ {self.valor} (contrato #{getattr(self.contrato,'id','?')}, hist #{getattr(self.historico,'id','?')})"