from django.core.management.base import BaseCommand
from contratos.utils import gerar_cobrancas_mensais

class Command(BaseCommand):
    help = 'Gera cobranças mensais para contratos ativos'

    def handle(self, *args, **kwargs):
        gerar_cobrancas_mensais()
        self.stdout.write(self.style.SUCCESS('Cobranças mensais geradas com sucesso.'))
