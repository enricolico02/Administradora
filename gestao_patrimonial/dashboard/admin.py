from django.contrib import admin
from .models import AuditLog, ReceitaAdministracao

@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "object_repr", "ref_id")
    list_filter = ("action", "created_at")
    search_fields = ("message", "object_repr", "ref_id", "actor__username")
    date_hierarchy = "created_at"


# Admin para ReceitaAdministracao
@admin.register(ReceitaAdministracao)
class ReceitaAdministracaoAdmin(admin.ModelAdmin):
    list_display = ('id', 'contrato', 'valor', 'percentual', 'base_calculo', 'criado_em')
    list_filter = ('criado_em', 'contrato')
    search_fields = ('contrato__id', 'historico__id')