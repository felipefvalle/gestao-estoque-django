from django import forms
from django.db.models import Q

from .imagens import TAMANHO_MAXIMO_MB
from .models import Categoria, Fornecedor, Movimentacao, Produto

CAMPOS_PRODUTO = [
    'sku', 'codigo_barras', 'nome', 'descricao', 'preco', 'custo', 'estoque_minimo',
    'disponivel', 'imagem', 'categoria', 'fornecedor', 'tag',
]


class ProdutoForm(forms.ModelForm):
    """Edição de produto. O saldo NÃO é editável aqui: use movimentações."""

    class Meta:
        model = Produto
        fields = CAMPOS_PRODUTO

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Quem não pode ver o custo também não o vê nem altera aqui (o valor salvo é mantido).
        if usuario is not None and not usuario.has_perm('estoque.ver_preco_custo'):
            del self.fields['custo']
        # Só fornecedores ativos, mas sem perder o atual caso ele tenha sido desativado.
        ativos = Q(ativo=True)
        if self.instance.fornecedor_id:
            ativos |= Q(pk=self.instance.fornecedor_id)
        self.fields['fornecedor'].queryset = Fornecedor.objects.filter(ativos)
        self.fields['fornecedor'].empty_label = 'Nenhum'
        self.fields['categoria'].empty_label = 'Nenhuma'
        # Custo é opcional: em branco vale 0 ("ainda não informado").
        if 'custo' in self.fields:
            self.fields['custo'].required = False

    def clean_custo(self):
        from decimal import Decimal
        return self.cleaned_data.get('custo') or Decimal('0')

    def clean_sku(self):
        return self.cleaned_data['sku'].strip().upper()

    def clean_imagem(self):
        imagem = self.cleaned_data.get('imagem')
        # Só arquivos recém-enviados têm content_type; a imagem que já estava salva passa direto.
        if imagem and hasattr(imagem, 'content_type') and imagem.size > TAMANHO_MAXIMO_MB * 1024 * 1024:
            raise forms.ValidationError(f'A imagem deve ter no máximo {TAMANHO_MAXIMO_MB} MB.')
        return imagem


class ProdutoCreateForm(ProdutoForm):
    """Cadastro de produto, com saldo inicial opcional (gera uma entrada no histórico)."""

    estoque_inicial = forms.IntegerField(
        label='Saldo inicial', min_value=0, initial=0, required=False,
    )


class MovimentacaoForm(forms.ModelForm):
    quantidade = forms.IntegerField(
        label='Quantidade', min_value=0,
        help_text='Entrada/saída: quantidade movimentada. Ajuste: novo saldo contado no inventário.',
    )

    class Meta:
        model = Movimentacao
        fields = ['produto', 'tipo', 'quantidade', 'fornecedor', 'custo_unitario', 'motivo']
        widgets = {'tipo': forms.RadioSelect(attrs={'class': 'btn-check'})}

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        if usuario is not None and not usuario.has_perm('estoque.ver_preco_custo'):
            del self.fields['custo_unitario']
        else:
            self.fields['custo_unitario'].help_text = 'Opcional, só em entradas. Atualiza o custo médio do produto.'
        self.fields['tipo'].choices = Movimentacao.TIPOS  # sem a opção vazia
        self.fields['produto'].queryset = Produto.objects.order_by('nome')
        self.fields['produto'].label_from_instance = lambda p: f'{p.sku} - {p.nome} (saldo: {p.estoque})'
        self.fields['fornecedor'].queryset = Fornecedor.objects.filter(ativo=True)
        self.fields['fornecedor'].help_text = 'Apenas para entradas.'

    def clean(self):
        dados = super().clean()
        tipo = dados.get('tipo')
        quantidade = dados.get('quantidade')
        if dados.get('fornecedor') and tipo != Movimentacao.ENTRADA:
            self.add_error('fornecedor', 'Fornecedor só pode ser informado em entradas.')
        if tipo in (Movimentacao.ENTRADA, Movimentacao.SAIDA) and quantidade == 0:
            self.add_error('quantidade', 'A quantidade deve ser maior que zero.')
        custo = dados.get('custo_unitario')
        if custo is not None:
            if tipo != Movimentacao.ENTRADA:
                self.add_error('custo_unitario', 'Custo unitário só pode ser informado em entradas.')
            elif custo <= 0:
                self.add_error('custo_unitario', 'O custo unitário deve ser maior que zero.')
        if tipo == Movimentacao.AJUSTE and not dados.get('motivo'):
            self.add_error('motivo', 'Informe o motivo do ajuste (ex.: inventário, avaria, perda).')
        return dados


class MovimentacaoFiltroForm(forms.Form):
    q = forms.CharField(label='Produto (nome ou SKU)', required=False)
    tipo = forms.ChoiceField(label='Tipo', required=False, choices=[('', 'Todos')] + Movimentacao.TIPOS)
    data_inicio = forms.DateField(label='De', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    data_fim = forms.DateField(label='Até', required=False, widget=forms.DateInput(attrs={'type': 'date'}))


class RelatorioSaidasForm(forms.Form):
    data_inicio = forms.DateField(label='De', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    data_fim = forms.DateField(label='Até', required=False, widget=forms.DateInput(attrs={'type': 'date'}))
    categoria = forms.ModelChoiceField(
        label='Categoria', required=False, empty_label='Todas',
        queryset=Categoria.objects.order_by('identificacao'),
    )

    def clean(self):
        dados = super().clean()
        inicio, fim = dados.get('data_inicio'), dados.get('data_fim')
        if inicio and fim and inicio > fim:
            raise forms.ValidationError('A data inicial deve ser anterior ou igual à data final.')
        return dados


class FornecedorForm(forms.ModelForm):
    # Campo do formulário aceita a máscara; o model valida os 14 dígitos depois da limpeza.
    cnpj = forms.CharField(
        label='CNPJ', max_length=18, required=False,
        help_text='Pode digitar com ou sem pontuação.',
    )

    class Meta:
        model = Fornecedor
        fields = ['nome', 'cnpj', 'contato', 'email', 'telefone', 'observacoes', 'ativo']
        widgets = {'observacoes': forms.Textarea(attrs={'rows': 3})}

    def clean_cnpj(self):
        # Aceita CNPJ digitado com pontuação (12.345.678/0001-90).
        cnpj = self.cleaned_data.get('cnpj') or ''
        return ''.join(c for c in cnpj if c.isdigit()) or None
