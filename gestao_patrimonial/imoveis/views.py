# imoveis/views.py
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django import forms
from .models import Imovel

class ImovelForm(forms.ModelForm):
    class Meta:
        model = Imovel
        fields = [
            'tipo', 'endereco', 'cliente',
            'matriculas', 'contribuinte', 'cep', 'cidade', 'estado',
            'valor_condominio', 'valor_iptu', 'valor_iptu_vaga',
            'dia_condominio', 'dia_iptu',
        ]

@login_required
def editar_imovel(request, imovel_id):
    imovel = get_object_or_404(Imovel, id=imovel_id)
    if request.method == 'POST':
        form = ImovelForm(request.POST, instance=imovel)
        if form.is_valid():
            form.save()
            return redirect('detalhes_imovel', imovel_id=imovel.id)
    else:
        form = ImovelForm(instance=imovel)
    return render(request, 'dashboard/editar_imovel.html', {'form': form, 'imovel': imovel})