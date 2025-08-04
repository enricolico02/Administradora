from imoveis.models import Imovel
from django.http import JsonResponse

def imoveis_por_cliente(request):
    cliente_id = request.GET.get('cliente_id')
    imoveis = Imovel.objects.filter(cliente_id=cliente_id).values('id', 'endereco')
    return JsonResponse(list(imoveis), safe=False)
