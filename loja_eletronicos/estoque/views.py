from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Avg, Count, F, Max, ProtectedError, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from .exportacao import resposta_csv
from .forms import (
    FornecedorForm, MovimentacaoFiltroForm, MovimentacaoForm, ProdutoCreateForm, ProdutoForm, RelatorioSaidasForm,
)
from .models import Categoria, Fornecedor, Movimentacao, Produto, Tag
from .services import registrar_movimentacao


def pode_ver_custo(user):
    return user.has_perm('estoque.ver_preco_custo')


def _valores_em_estoque(produtos, user):
    """Valores do card "Valor em estoque". Sem permissão de custo, só o valor de venda sai daqui."""
    valores = produtos.valores_em_estoque()
    if not pode_ver_custo(user):
        valores = {'venda': valores['venda'], 'custo': None, 'sem_custo': 0, 'destacar_custo': False}
    return valores


def _resumo_produtos(produtos, user):
    """Indicadores de um conjunto de produtos, calculados no banco."""
    agregado = produtos.aggregate(total=Count('id'), unidades=Sum('estoque'), preco_medio=Avg('preco'))
    return {
        'total': agregado['total'],
        'unidades': agregado['unidades'] or 0,
        'preco_medio': agregado['preco_medio'],
        'em_alerta': produtos.em_alerta().count(),
        'valores': _valores_em_estoque(produtos, user),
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
            'valores_estoque': _valores_em_estoque(produtos, user),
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
    """Busca (nome, SKU, código de barras), filtro por categoria e por alerta, e ordenação."""

    # ?ordem=<chave> (crescente) ou ?ordem=-<chave> (decrescente). Só estas chaves são aceitas.
    ORDENACOES = {
        'nome': 'nome',
        'categoria': 'categoria__identificacao',
        'preco': 'preco',
        'estoque': 'estoque',
        'minimo': 'estoque_minimo',
    }

    def _ordem(self):
        ordem = self.request.GET.get('ordem', 'nome')
        return ordem if ordem.lstrip('-') in self.ORDENACOES else 'nome'

    def get_queryset(self):
        self.ordem = self._ordem()
        campo = self.ORDENACOES[self.ordem.lstrip('-')]
        sentido = '-' if self.ordem.startswith('-') else ''
        qs = Produto.objects.select_related('categoria', 'fornecedor').order_by(f'{sentido}{campo}', 'nome', 'pk')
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
        sem_ordem = params.copy()
        sem_ordem.pop('ordem', None)
        context.update({
            'busca': self.busca,
            'categoria_id': self.categoria_id,
            'so_alerta': self.so_alerta,
            'ordem': self.ordem,
            'querystring': params.urlencode(),
            'querystring_sem_ordem': sem_ordem.urlencode(),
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


class ProdutoExportarCsvView(PermissionRequiredMixin, ProdutoFiltroMixin, ListView):
    """Baixa a lista de produtos em CSV, com os mesmos filtros da tela."""
    permission_required = 'estoque.view_produto'

    def get(self, request, *args, **kwargs):
        produtos = self.get_queryset().prefetch_related('tag')
        com_custo = pode_ver_custo(request.user)
        cabecalho = ['SKU', 'Código de barras', 'Nome', 'Categoria', 'Fornecedor principal', 'Tags', 'Preço']
        if com_custo:
            cabecalho += ['Custo', 'Margem (%)']
        cabecalho += ['Saldo', 'Estoque mínimo', 'Em alerta', 'Valor em estoque (venda)']
        if com_custo:
            cabecalho += ['Valor em estoque (custo)']
        cabecalho += ['Disponível', 'Atualizado em']

        def linha(p):
            valores = [p.sku, p.codigo_barras, p.nome, p.categoria, p.fornecedor,
                       ', '.join(t.identificacao for t in p.tag.all()), p.preco]
            if com_custo:
                valores += [p.custo or None,
                            p.margem_percentual.quantize(Decimal('0.1')) if p.margem_percentual is not None else None]
            valores += [p.estoque, p.estoque_minimo, p.em_alerta, p.valor_em_estoque]
            if com_custo:
                valores += [p.custo_em_estoque if p.custo else None]
            return valores + [p.disponivel, p.data_atualizacao]

        return resposta_csv('produtos', cabecalho, (linha(p) for p in produtos))


class ProdutoDetailView(PermissionRequiredMixin, DetailView):
    permission_required = 'estoque.view_produto'
    model = Produto
    template_name = 'estoque/produto_detail.html'
    context_object_name = 'produto'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['movimentacoes'] = self.object.movimentacoes.select_related('usuario', 'fornecedor')[:10]
        return context


class ComUsuarioNoFormMixin:
    """Entrega o usuário ao formulário (para esconder campos de custo de quem não pode vê-los)."""

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['usuario'] = self.request.user
        return kwargs


class ProdutoCreateView(PermissionRequiredMixin, SuccessMessageMixin, ComUsuarioNoFormMixin, CreateView):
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


class ProdutoUpdateView(PermissionRequiredMixin, SuccessMessageMixin, ComUsuarioNoFormMixin, UpdateView):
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
        context['resumo'] = _resumo_produtos(produtos, self.request.user)
        return context


class CategoriaCreateView(PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    permission_required = 'estoque.add_categoria'
    success_message = 'Categoria "%(identificacao)s" criada.'
    model = Categoria
    template_name = 'estoque/form_generico.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:categoria_list')
    extra_context = {'view_title': 'Nova categoria', 'icone': 'bi-bookmark-star',
                     'cancelar_url': reverse_lazy('estoque:categoria_list')}


class CategoriaUpdateView(PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    permission_required = 'estoque.change_categoria'
    success_message = 'Categoria "%(identificacao)s" atualizada.'
    model = Categoria
    template_name = 'estoque/form_generico.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:categoria_list')
    extra_context = {'view_title': 'Editar categoria', 'icone': 'bi-bookmark-star',
                     'cancelar_url': reverse_lazy('estoque:categoria_list')}


class CategoriaDeleteView(PermissionRequiredMixin, SuccessMessageMixin, DeleteView):
    permission_required = 'estoque.delete_categoria'
    success_message = 'Categoria excluída.'
    model = Categoria
    template_name = 'estoque/confirmar_exclusao.html'
    success_url = reverse_lazy('estoque:categoria_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        total = self.object.produtos.count()
        context.update({
            'tipo_objeto': 'categoria',
            'cancelar_url': reverse_lazy('estoque:categoria_detail', args=[self.object.pk]),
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
        context['resumo'] = _resumo_produtos(produtos, self.request.user)
        return context


class TagCreateView(PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    """Cadastro de uma nova Tag de produto."""
    permission_required = 'estoque.add_tag'
    success_message = 'Tag "%(identificacao)s" criada.'
    model = Tag
    template_name = 'estoque/form_generico.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:tag_list')
    extra_context = {'view_title': 'Nova tag', 'icone': 'bi-tag', 'cancelar_url': reverse_lazy('estoque:tag_list')}


class TagUpdateView(PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    permission_required = 'estoque.change_tag'
    success_message = 'Tag "%(identificacao)s" atualizada.'
    model = Tag
    template_name = 'estoque/form_generico.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:tag_list')
    extra_context = {'view_title': 'Editar tag', 'icone': 'bi-tag', 'cancelar_url': reverse_lazy('estoque:tag_list')}


class TagDeleteView(PermissionRequiredMixin, SuccessMessageMixin, DeleteView):
    permission_required = 'estoque.delete_tag'
    success_message = 'Tag excluída.'
    model = Tag
    template_name = 'estoque/confirmar_exclusao.html'
    success_url = reverse_lazy('estoque:tag_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        total = self.object.produtos.count()
        context.update({
            'tipo_objeto': 'tag',
            'cancelar_url': reverse_lazy('estoque:tag_detail', args=[self.object.pk]),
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


class MovimentacaoExportarCsvView(MovimentacaoListView):
    """Baixa o histórico em CSV, com os mesmos filtros da tela (sem paginação)."""

    def get(self, request, *args, **kwargs):
        com_custo = pode_ver_custo(request.user)
        return resposta_csv(
            'movimentacoes',
            ['Data', 'SKU', 'Produto', 'Tipo', 'Quantidade', 'Saldo anterior', 'Saldo posterior', 'Variação']
            + (['Custo unitário'] if com_custo else [])
            + ['Fornecedor', 'Usuário', 'Motivo'],
            ([m.data, m.produto.sku, m.produto.nome, m.get_tipo_display(), m.quantidade, m.saldo_anterior,
              m.saldo_posterior, m.variacao]
             + ([m.custo_unitario] if com_custo else [])
             + [m.fornecedor, m.usuario, m.motivo]
             for m in self.get_queryset().iterator()),
        )


class MovimentacaoCreateView(PermissionRequiredMixin, ComUsuarioNoFormMixin, CreateView):
    """Registra entrada, saída ou ajuste. O saldo é alterado pelo serviço, nunca direto."""
    permission_required = 'estoque.add_movimentacao'
    model = Movimentacao
    form_class = MovimentacaoForm
    template_name = 'estoque/movimentacao_form.html'

    def get_initial(self):
        initial = super().get_initial()
        produto_id = _id_do_get(self.request, 'produto')
        produto = get_object_or_404(Produto, pk=produto_id) if produto_id else None
        if produto:
            initial['produto'] = produto
        tipo = self.request.GET.get('tipo')
        if tipo in dict(Movimentacao.TIPOS):
            initial['tipo'] = tipo
        # Entrada de um produto com fornecedor principal ativo: já vem selecionado.
        if tipo == Movimentacao.ENTRADA and produto and produto.fornecedor and produto.fornecedor.ativo:
            initial['fornecedor'] = produto.fornecedor
        return initial

    def form_valid(self, form):
        dados = form.cleaned_data
        try:
            mov = registrar_movimentacao(
                dados['produto'], dados['tipo'], dados['quantidade'],
                usuario=self.request.user, motivo=dados['motivo'], fornecedor=dados['fornecedor'],
                custo_unitario=dados.get('custo_unitario'),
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
# RELATÓRIO DE SAÍDAS
# ======================
class RelatorioSaidasView(PermissionRequiredMixin, TemplateView):
    """Quanto saiu de cada produto num período, com média diária e cobertura do saldo atual."""
    permission_required = 'estoque.view_movimentacao'
    template_name = 'estoque/relatorio_saidas.html'
    DIAS_PADRAO = 30
    COBERTURA_CURTA = 7  # dias: abaixo disso o saldo acaba em menos de uma semana

    def _periodo(self):
        from datetime import timedelta
        from django.utils import timezone
        # Datas em branco viram os últimos 30 dias, e o formulário já mostra esse período preenchido.
        dados_get = self.request.GET.copy()
        hoje = timezone.localdate()
        if not dados_get.get('data_fim'):
            dados_get['data_fim'] = hoje.isoformat()
        if not dados_get.get('data_inicio'):
            try:
                fim_informado = RelatorioSaidasForm.base_fields['data_fim'].to_python(dados_get['data_fim']) or hoje
            except ValidationError:
                fim_informado = hoje
            dados_get['data_inicio'] = (fim_informado - timedelta(days=self.DIAS_PADRAO - 1)).isoformat()
        self.form = RelatorioSaidasForm(dados_get)
        if self.form.is_valid():
            dados = self.form.cleaned_data
            return dados['data_inicio'], dados['data_fim'], dados['categoria']
        return hoje - timedelta(days=self.DIAS_PADRAO - 1), hoje, None

    def linhas(self):
        inicio, fim, categoria = self.periodo = self._periodo()
        saidas = Movimentacao.objects.filter(tipo=Movimentacao.SAIDA, data__date__range=(inicio, fim))
        if categoria:
            saidas = saidas.filter(produto__categoria=categoria)
        agregado = (saidas.values('produto')
                    .annotate(total=Sum('quantidade'), vezes=Count('id'), ultima=Max('data'))
                    .order_by('-total', 'produto'))
        produtos = Produto.objects.select_related('categoria').in_bulk([a['produto'] for a in agregado])
        dias = (fim - inicio).days + 1
        resultado = []
        for a in agregado:
            produto = produtos[a['produto']]
            media = a['total'] / dias
            resultado.append({
                'produto': produto,
                'total': a['total'],
                'vezes': a['vezes'],
                'ultima': a['ultima'],
                'media_diaria': media,
                'cobertura': int(produto.estoque / media),
            })
        return resultado, dias

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        linhas, dias = self.linhas()
        inicio, fim, _ = self.periodo
        params = self.request.GET.copy()
        context.update({
            'form': self.form,
            'linhas': linhas,
            'inicio': inicio,
            'fim': fim,
            'dias': dias,
            'total_unidades': sum(l['total'] for l in linhas),
            'cobertura_curta': self.COBERTURA_CURTA,
            'querystring': params.urlencode(),
        })
        return context


class RelatorioSaidasCsvView(RelatorioSaidasView):
    def get(self, request, *args, **kwargs):
        linhas, dias = self.linhas()
        inicio, fim, _ = self.periodo
        return resposta_csv(
            f'saidas_{inicio:%Y-%m-%d}_a_{fim:%Y-%m-%d}',
            ['SKU', 'Produto', 'Categoria', 'Unidades vendidas/baixadas', 'Nº de saídas', 'Média por dia',
             'Saldo atual', 'Estoque mínimo', 'Cobertura (dias)', 'Última saída'],
            ([l['produto'].sku, l['produto'].nome, l['produto'].categoria, l['total'], l['vezes'],
              Decimal(l['media_diaria']).quantize(Decimal('0.01')), l['produto'].estoque,
              l['produto'].estoque_minimo, l['cobertura'], l['ultima']] for l in linhas),
        )


# ======================
# REPOSIÇÃO
# ======================
class ReposicaoView(PermissionRequiredMixin, ListView):
    """Produtos disponíveis em alerta, agrupados por fornecedor, com a quantidade sugerida."""
    permission_required = 'estoque.view_produto'
    template_name = 'estoque/reposicao.html'
    context_object_name = 'produtos'

    def get_queryset(self):
        return (
            Produto.objects.em_alerta().filter(disponivel=True)
            .select_related('fornecedor', 'categoria')
            .order_by(F('fornecedor__nome').asc(nulls_last=True), 'estoque', 'nome')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        produtos = context['produtos']
        context['total_unidades_sugeridas'] = sum(p.sugestao_reposicao for p in produtos)
        if pode_ver_custo(self.request.user):
            context['custo_estimado'] = sum(p.custo_reposicao or 0 for p in produtos)
            context['sem_custo_na_reposicao'] = sum(1 for p in produtos if not p.custo)
        context['total_sem_estoque'] = sum(1 for p in produtos if p.estoque == 0)
        context['indisponiveis_em_alerta'] = Produto.objects.em_alerta().filter(disponivel=False).count()
        return context


class ReposicaoExportarCsvView(ReposicaoView):
    def get(self, request, *args, **kwargs):
        com_custo = pode_ver_custo(request.user)
        return resposta_csv(
            'reposicao',
            ['Fornecedor', 'Telefone', 'E-mail', 'SKU', 'Código de barras', 'Produto', 'Saldo',
             'Estoque mínimo', 'Quantidade sugerida'] + (['Custo unitário', 'Custo estimado'] if com_custo else []),
            ([p.fornecedor or 'Sem fornecedor', p.fornecedor.telefone if p.fornecedor else '',
              p.fornecedor.email if p.fornecedor else '', p.sku, p.codigo_barras, p.nome, p.estoque,
              p.estoque_minimo, p.sugestao_reposicao] + ([p.custo or None, p.custo_reposicao] if com_custo else [])
             for p in self.get_queryset()),
        )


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
        if self.request.user.has_perm('estoque.view_produto'):
            context['produtos'] = self.object.produtos.order_by('nome')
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
