from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Avg, Count, ProtectedError, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from .forms import FornecedorForm, MovimentacaoFiltroForm, MovimentacaoForm, ProdutoCreateForm, ProdutoForm
from .models import Categoria, Fornecedor, Movimentacao, Produto, Tag
from .services import registrar_movimentacao


def _resumo_produtos(produtos):
    """Indicadores de um conjunto de produtos, calculados no banco."""
    agregado = produtos.aggregate(total=Count('id'), unidades=Sum('estoque'), preco_medio=Avg('preco'))
    return {
        'total': agregado['total'],
        'unidades': agregado['unidades'] or 0,
        'preco_medio': agregado['preco_medio'],
        'em_alerta': produtos.em_alerta().count(),
    }


def _id_do_get(request, nome):
    """Lê um id numérico da querystring (ou None)."""
    valor = request.GET.get(nome, '')
    return int(valor) if valor.isdigit() else None


# ======================
# PÁGINA INICIAL
# ======================
@login_required
def index(request):
    """Painel inicial: indicadores, produtos em alerta e últimas movimentações."""
    context = {'titulo': 'Bem-vindo à Gestão de Estoque!'}
    user = request.user
    if user.has_perm('estoque.view_produto'):
        produtos = Produto.objects.all()
        em_alerta = produtos.em_alerta()
        context.update({
            'total_produtos': produtos.count(),
            'total_unidades': produtos.aggregate(total=Sum('estoque'))['total'] or 0,
            'total_em_alerta': em_alerta.count(),
            'total_sem_estoque': produtos.filter(estoque=0).count(),
            'produtos_em_alerta': em_alerta.select_related('categoria').order_by('estoque', 'nome')[:8],
        })
    if user.has_perm('estoque.view_movimentacao'):
        context['ultimas_movimentacoes'] = Movimentacao.objects.select_related('produto', 'usuario', 'fornecedor')[:5]
    return render(request, 'estoque/index_estoque.html', context)


# ======================
# PRODUTOS
# ======================
class ProdutoFiltroMixin:
    """Busca (nome, SKU, código de barras), filtro por categoria e por alerta de estoque."""

    def get_queryset(self):
        qs = Produto.objects.select_related('categoria').order_by('nome')
        self.busca = self.request.GET.get('q', '').strip()
        self.categoria_id = _id_do_get(self.request, 'categoria')
        self.so_alerta = self.request.GET.get('alerta') == '1'
        if self.busca:
            qs = qs.filter(
                Q(nome__icontains=self.busca) | Q(sku__icontains=self.busca) | Q(codigo_barras=self.busca)
            )
        if self.categoria_id:
            qs = qs.filter(categoria_id=self.categoria_id)
        if self.so_alerta:
            qs = qs.em_alerta()
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop('page', None)
        context.update({
            'busca': self.busca,
            'categoria_id': self.categoria_id,
            'so_alerta': self.so_alerta,
            'querystring': params.urlencode(),
            'categorias': Categoria.objects.annotate(total_produtos=Count('produtos')).order_by('identificacao'),
        })
        return context


class ProdutoListView(PermissionRequiredMixin, ProdutoFiltroMixin, ListView):
    """Produtos em cards."""
    permission_required = 'estoque.view_produto'
    template_name = 'estoque/produto_list.html'
    context_object_name = 'produtos'
    paginate_by = 12  # múltiplo de 2, 3 e 4: as linhas da grade ficam sempre completas


class ProdutoTabelaListView(PermissionRequiredMixin, ProdutoFiltroMixin, ListView):
    """Produtos em tabela."""
    permission_required = 'estoque.view_produto'
    template_name = 'estoque/produto_tabela_list.html'
    context_object_name = 'produtos'
    paginate_by = 20


class ProdutoDetailView(PermissionRequiredMixin, DetailView):
    permission_required = 'estoque.view_produto'
    model = Produto
    template_name = 'estoque/produto_detail.html'
    context_object_name = 'produto'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['movimentacoes'] = self.object.movimentacoes.select_related('usuario', 'fornecedor')[:10]
        return context


class ProdutoCreateView(PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    permission_required = 'estoque.add_produto'
    success_message = 'Produto "%(nome)s" cadastrado com sucesso.'
    model = Produto
    template_name = 'estoque/produto_form.html'
    success_url = reverse_lazy('estoque:produto_list')

    def get_form_class(self):
        # Só quem pode movimentar o estoque informa saldo inicial.
        if self.request.user.has_perm('estoque.add_movimentacao'):
            return ProdutoCreateForm
        return ProdutoForm

    def form_valid(self, form):
        estoque_inicial = form.cleaned_data.get('estoque_inicial') or 0
        with transaction.atomic():
            response = super().form_valid(form)
            if estoque_inicial > 0:
                registrar_movimentacao(
                    self.object, Movimentacao.ENTRADA, estoque_inicial,
                    usuario=self.request.user, motivo='Saldo inicial no cadastro',
                )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['view_title'] = 'Cadastrar Novo Produto'
        return context


class ProdutoUpdateView(PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    permission_required = 'estoque.change_produto'
    success_message = 'Produto "%(nome)s" atualizado.'
    model = Produto
    form_class = ProdutoForm
    template_name = 'estoque/produto_form.html'
    success_url = reverse_lazy('estoque:produto_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['view_title'] = 'Editar Produto'
        return context


class ProdutoDeleteView(PermissionRequiredMixin, SuccessMessageMixin, DeleteView):
    permission_required = 'estoque.delete_produto'
    success_message = 'Produto excluído.'
    model = Produto
    template_name = 'estoque/confirmar_exclusao.html'
    success_url = reverse_lazy('estoque:produto_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tem_historico = self.object.movimentacoes.exists()
        context.update({
            'tipo_objeto': 'produto',
            'cancelar_url': reverse_lazy('estoque:produto_detail', args=[self.object.pk]),
            'aviso': ('Este produto tem movimentações registradas e não poderá ser excluído. '
                      'Marque-o como indisponível.') if tem_historico else '',
        })
        return context

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                f'"{self.object.nome}" possui movimentações registradas e não pode ser excluído, '
                'para preservar o histórico. Marque-o como indisponível.',
            )
            return redirect('estoque:produto_detail', pk=self.object.pk)


# ======================
# CATEGORIAS
# ======================
class CategoriaListView(PermissionRequiredMixin, ListView):
    permission_required = 'estoque.view_categoria'
    model = Categoria
    queryset = Categoria.objects.annotate(total_produtos=Count('produtos'))
    template_name = 'estoque/categoria_list.html'
    context_object_name = 'categorias'
    ordering = ['identificacao']
    paginate_by = 10


class CategoriaDetailView(PermissionRequiredMixin, DetailView):
    permission_required = 'estoque.view_categoria'
    model = Categoria
    template_name = 'estoque/categoria_detail.html'
    context_object_name = 'categoria'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        produtos = self.object.produtos.select_related('categoria').order_by('nome')
        context['produtos'] = produtos
        context['resumo'] = _resumo_produtos(produtos)
        return context


class CategoriaCreateView(PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    permission_required = 'estoque.add_categoria'
    success_message = 'Categoria "%(identificacao)s" criada.'
    model = Categoria
    template_name = 'estoque/form_generico.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:categoria-list')
    extra_context = {'view_title': 'Nova categoria', 'icone': 'bi-bookmark-star',
                     'cancelar_url': reverse_lazy('estoque:categoria-list')}


class CategoriaUpdateView(PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    permission_required = 'estoque.change_categoria'
    success_message = 'Categoria "%(identificacao)s" atualizada.'
    model = Categoria
    template_name = 'estoque/form_generico.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:categoria-list')
    extra_context = {'view_title': 'Editar categoria', 'icone': 'bi-bookmark-star',
                     'cancelar_url': reverse_lazy('estoque:categoria-list')}


class CategoriaDeleteView(PermissionRequiredMixin, SuccessMessageMixin, DeleteView):
    permission_required = 'estoque.delete_categoria'
    success_message = 'Categoria excluída.'
    model = Categoria
    template_name = 'estoque/confirmar_exclusao.html'
    success_url = reverse_lazy('estoque:categoria-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        total = self.object.produtos.count()
        context.update({
            'tipo_objeto': 'categoria',
            'cancelar_url': reverse_lazy('estoque:categoria-detail', args=[self.object.pk]),
            'aviso': f'{total} produto(s) desta categoria ficarão sem categoria.' if total else '',
        })
        return context


# ======================
# TAGS
# ======================
class TagListView(PermissionRequiredMixin, ListView):
    permission_required = 'estoque.view_tag'
    model = Tag
    queryset = Tag.objects.annotate(total_produtos=Count('produtos'))
    template_name = 'estoque/tag_list.html'
    context_object_name = 'tags'
    ordering = ['identificacao']
    paginate_by = 10


class TagDetailView(PermissionRequiredMixin, DetailView):
    permission_required = 'estoque.view_tag'
    model = Tag
    template_name = 'estoque/tag_detail.html'
    context_object_name = 'tag'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        produtos = self.object.produtos.select_related('categoria').order_by('nome')
        context['produtos'] = produtos
        context['resumo'] = _resumo_produtos(produtos)
        return context


class TagCreateView(PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    """Cadastro de uma nova Tag de produto."""
    permission_required = 'estoque.add_tag'
    success_message = 'Tag "%(identificacao)s" criada.'
    model = Tag
    template_name = 'estoque/form_generico.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:tags-list')
    extra_context = {'view_title': 'Nova tag', 'icone': 'bi-tag', 'cancelar_url': reverse_lazy('estoque:tags-list')}


class TagUpdateView(PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    permission_required = 'estoque.change_tag'
    success_message = 'Tag "%(identificacao)s" atualizada.'
    model = Tag
    template_name = 'estoque/form_generico.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:tags-list')
    extra_context = {'view_title': 'Editar tag', 'icone': 'bi-tag', 'cancelar_url': reverse_lazy('estoque:tags-list')}


class TagDeleteView(PermissionRequiredMixin, SuccessMessageMixin, DeleteView):
    permission_required = 'estoque.delete_tag'
    success_message = 'Tag excluída.'
    model = Tag
    template_name = 'estoque/confirmar_exclusao.html'
    success_url = reverse_lazy('estoque:tags-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        total = self.object.produtos.count()
        context.update({
            'tipo_objeto': 'tag',
            'cancelar_url': reverse_lazy('estoque:tag-detail', args=[self.object.pk]),
            'aviso': f'A tag será removida de {total} produto(s).' if total else '',
        })
        return context


# ======================
# MOVIMENTAÇÕES
# ======================
class MovimentacaoListView(PermissionRequiredMixin, ListView):
    """Histórico de entradas, saídas e ajustes, com filtros."""
    permission_required = 'estoque.view_movimentacao'
    model = Movimentacao
    template_name = 'estoque/movimentacao_list.html'
    context_object_name = 'movimentacoes'
    paginate_by = 25

    def get_queryset(self):
        qs = Movimentacao.objects.select_related('produto', 'usuario', 'fornecedor')
        self.produto_id = _id_do_get(self.request, 'produto')
        if self.produto_id:
            qs = qs.filter(produto_id=self.produto_id)
        self.filtro = MovimentacaoFiltroForm(self.request.GET or None)
        if self.filtro.is_valid():
            dados = self.filtro.cleaned_data
            if dados['q']:
                qs = qs.filter(Q(produto__nome__icontains=dados['q']) | Q(produto__sku__icontains=dados['q']))
            if dados['tipo']:
                qs = qs.filter(tipo=dados['tipo'])
            if dados['data_inicio']:
                qs = qs.filter(data__date__gte=dados['data_inicio'])
            if dados['data_fim']:
                qs = qs.filter(data__date__lte=dados['data_fim'])
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filtro'] = self.filtro
        if self.produto_id:
            context['produto_filtrado'] = Produto.objects.filter(pk=self.produto_id).first()
        # Mantém os filtros ao trocar de página.
        params = self.request.GET.copy()
        params.pop('page', None)
        context['querystring'] = params.urlencode()
        return context


class MovimentacaoCreateView(PermissionRequiredMixin, CreateView):
    """Registra entrada, saída ou ajuste. O saldo é alterado pelo serviço, nunca direto."""
    permission_required = 'estoque.add_movimentacao'
    model = Movimentacao
    form_class = MovimentacaoForm
    template_name = 'estoque/movimentacao_form.html'

    def get_initial(self):
        initial = super().get_initial()
        produto_id = _id_do_get(self.request, 'produto')
        if produto_id:
            initial['produto'] = get_object_or_404(Produto, pk=produto_id)
        tipo = self.request.GET.get('tipo')
        if tipo in dict(Movimentacao.TIPOS):
            initial['tipo'] = tipo
        return initial

    def form_valid(self, form):
        dados = form.cleaned_data
        try:
            mov = registrar_movimentacao(
                dados['produto'], dados['tipo'], dados['quantidade'],
                usuario=self.request.user, motivo=dados['motivo'], fornecedor=dados['fornecedor'],
            )
        except ValidationError as erro:
            form.add_error(None, erro)
            return self.form_invalid(form)
        messages.success(
            self.request,
            f'{mov.get_tipo_display()} registrada: {mov.produto.nome} '
            f'passou de {mov.saldo_anterior} para {mov.saldo_posterior} un.',
        )
        return redirect('estoque:produto_detail', pk=mov.produto_id)


# ======================
# FORNECEDORES
# ======================
class FornecedorListView(PermissionRequiredMixin, ListView):
    permission_required = 'estoque.view_fornecedor'
    model = Fornecedor
    template_name = 'estoque/fornecedor_list.html'
    context_object_name = 'fornecedores'
    paginate_by = 20

    def get_queryset(self):
        qs = Fornecedor.objects.annotate(total_entradas=Count('movimentacoes'))
        self.busca = self.request.GET.get('q', '').strip()
        if self.busca:
            qs = qs.filter(Q(nome__icontains=self.busca) | Q(cnpj__icontains=self.busca) | Q(contato__icontains=self.busca))
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['busca'] = self.busca
        context['querystring'] = f'q={self.busca}' if self.busca else ''
        return context


class FornecedorDetailView(PermissionRequiredMixin, DetailView):
    permission_required = 'estoque.view_fornecedor'
    model = Fornecedor
    template_name = 'estoque/fornecedor_detail.html'
    context_object_name = 'fornecedor'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['movimentacoes'] = self.object.movimentacoes.select_related('produto', 'usuario')[:20]
        return context


class FornecedorCreateView(PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    permission_required = 'estoque.add_fornecedor'
    success_message = 'Fornecedor "%(nome)s" cadastrado.'
    model = Fornecedor
    form_class = FornecedorForm
    template_name = 'estoque/fornecedor_form.html'
    success_url = reverse_lazy('estoque:fornecedor_list')
    extra_context = {'view_title': 'Novo fornecedor'}


class FornecedorUpdateView(PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    permission_required = 'estoque.change_fornecedor'
    success_message = 'Fornecedor "%(nome)s" atualizado.'
    model = Fornecedor
    form_class = FornecedorForm
    template_name = 'estoque/fornecedor_form.html'
    success_url = reverse_lazy('estoque:fornecedor_list')
    extra_context = {'view_title': 'Editar fornecedor'}


class FornecedorDeleteView(PermissionRequiredMixin, SuccessMessageMixin, DeleteView):
    permission_required = 'estoque.delete_fornecedor'
    success_message = 'Fornecedor excluído.'
    model = Fornecedor
    template_name = 'estoque/confirmar_exclusao.html'
    success_url = reverse_lazy('estoque:fornecedor_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tem_entradas = self.object.movimentacoes.exists()
        context.update({
            'tipo_objeto': 'fornecedor',
            'cancelar_url': reverse_lazy('estoque:fornecedor_detail', args=[self.object.pk]),
            'aviso': ('Este fornecedor tem entradas registradas e não poderá ser excluído. '
                      'Desmarque "Ativo" para ocultá-lo.') if tem_entradas else '',
        })
        return context

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                f'"{self.object.nome}" está vinculado a entradas de estoque e não pode ser excluído. '
                'Desmarque "Ativo" para ocultá-lo das novas entradas.',
            )
            return redirect('estoque:fornecedor_detail', pk=self.object.pk)
