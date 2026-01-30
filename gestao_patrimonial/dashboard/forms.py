# dashboard/forms.py

from django import forms
from clientes.models import Cliente
from contratos.models import Contrato
from inquilinos.models import Inquilino
from imoveis.models import Imovel

class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = [
            'nome',
            'rg',
            'cpf',
            'profissao',
            'estado_civil',
            'email',
            'telefone',
            'chave_pix',
            'banco',
            'agencia',
            'conta_corrente',
        ]
class ContratoForm(forms.ModelForm):
    GARANTIAS_CHOICES = [
        ('Fiador', 'Fiador'),
        ('Seguro Fiança', 'Seguro Fiança'),
        ('Caução de imóvel', 'Caução de imóvel'),
        ('Depósito/Título de Capitalização', 'Depósito/Título de Capitalização'),
    ]

    garantias = forms.MultipleChoiceField(
        choices=GARANTIAS_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False
    )

    multa = forms.DecimalField(
        max_digits=5,
        decimal_places=2,
        required=False,
        label="Multa (%)",
        widget=forms.NumberInput(attrs={'placeholder': 'Ex: 10 para 10%'})
    )

    INDICE_REAJUSTE_CHOICES = [
        ('IPCA', 'IPCA'),
        ('IGPM', 'IGPM'),
    ]

    indice_reajuste = forms.ChoiceField(
        choices=INDICE_REAJUSTE_CHOICES,
        label="Índice de Reajuste",
        widget=forms.Select()
    )

    # --- Explicit pagador fields as ChoiceField with default static choices ---
    PAGADOR_BASE_CHOICES = [
        ('PROPRIETARIO', 'Proprietário'),
        ('INQUILINO', 'Inquilino'),
    ]

    pagador_condominio = forms.ChoiceField(
        choices=PAGADOR_BASE_CHOICES,
        label="Condomínio pago por",
        widget=forms.Select(attrs={'id': 'id_pagador_condominio'}),
        required=True,
    )

    pagador_iptu = forms.ChoiceField(
        choices=PAGADOR_BASE_CHOICES,
        label="IPTU pago por",
        widget=forms.Select(attrs={'id': 'id_pagador_iptu'}),
        required=True,
    )

    pagador_iptu_vaga = forms.ChoiceField(
        choices=PAGADOR_BASE_CHOICES,
        label="IPTU (Vaga) pago por",
        widget=forms.Select(attrs={'id': 'id_pagador_iptu_vaga'}),
        required=True,
    )

    class Meta:
        model = Contrato
        fields = [
            'cliente', 'imovel', 'inquilino',
            'valor_aluguel', 'multa', 'dia_vencimento',
            'data_inicio', 'data_fim', 'garantias', 'indice_reajuste', 'taxa_administracao',
            'pagador_condominio', 'pagador_iptu', 'pagador_iptu_vaga',
        ]
        widgets = {
            'data_inicio': forms.DateInput(attrs={'type': 'date'}),
            'data_fim': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['imovel'].queryset = Imovel.objects.none()

        if 'cliente' in self.data:
            try:
                cliente_id = int(self.data.get('cliente'))
                self.fields['imovel'].queryset = Imovel.objects.filter(cliente_id=cliente_id)
            except (ValueError, TypeError):
                pass
        elif self.instance.pk:
            self.fields['imovel'].queryset = Imovel.objects.filter(cliente=self.instance.cliente)
        # Iniciais simples para os campos de pagador (sem rótulos dinâmicos)
        for fname in ['pagador_condominio', 'pagador_iptu', 'pagador_iptu_vaga']:
            if fname in self.fields:
                self.fields[fname].initial = (
                    self.data.get(fname)
                    or getattr(self.instance, fname, None)
                    or 'PROPRIETARIO'
                )

class InquilinoForm(forms.ModelForm):
    class Meta:
        model = Inquilino
        fields = [
            'nome', 'rg', 'cpf', 'estado_civil', 'profissao',
            'telefone', 'email'
        ]




class ImovelForm(forms.ModelForm):
    class Meta:
        model = Imovel
        fields = [
            'tipo',
            'endereco',
            'cliente',
            'matriculas',
            'contribuinte',
            'cep',
            'cidade',
            'estado',
            'valor_condominio',
            'valor_iptu',
            'valor_iptu_vaga',
            'dia_condominio',
            'dia_iptu',
        ]
        widgets = {
            'dia_condominio': forms.NumberInput(attrs={'min': 1, 'max': 31, 'placeholder': 'Dia do mês (1-31)'}),
            'dia_iptu': forms.NumberInput(attrs={'min': 1, 'max': 31, 'placeholder': 'Dia do mês (1-31)'}),
        }

from django import forms
from contratos.models import IndiceReajuste

class IndiceReajusteForm(forms.ModelForm):
    class Meta:
        model = IndiceReajuste
        fields = ['nome', 'valor']
        widgets = {
            'nome': forms.Select(attrs={'class': 'form-control'}),
            'valor': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.0001'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        nome = cleaned_data.get("nome")
        valor = cleaned_data.get("valor")

        # Corrige o valor: se for maior que 1, assume que foi digitado como porcentagem (ex: 9 vira 0.09)
        if valor and valor > 1:
            cleaned_data["valor"] = valor / 100

        # Permitir update_or_create sem erro de unique
        if nome and IndiceReajuste.objects.filter(nome=nome).exists():
            self.instance = IndiceReajuste.objects.get(nome=nome)

        return cleaned_data

