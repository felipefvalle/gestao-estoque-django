from django.shortcuts import render
from django.urls import reverse_lazy
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView, TemplateView
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import PermissionRequiredMixin
from .models import Produto, Protuto_Tag, Categoria


# ======================
# PÁGINA INICIAL
# ======================
@login_required
def index(request):
    """
    Página inicial do sistema de estoque.
    """
    context = {'titulo': 'Bem-vindo à Gestão de Estoque!'}
    return render(request, 'estoque/index_estoque.html', context)


# ======================
# PRODUTOS
# ======================
class ProdutoListView(PermissionRequiredMixin, ListView):
    permission_required = 'estoque.view_produto'
    model = Produto
    template_name = 'estoque/produto_list.html'
    context_object_name = 'produtos'
    ordering = ['nome']
    paginate_by = 10

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['categorias'] = Categoria.objects.all()
        return context


class ProdutoTabelaListView(PermissionRequiredMixin, ListView):
    permission_required = 'estoque.view_produto'
    model = Produto
    template_name = 'estoque/produto_tabela_list.html'
    context_object_name = 'produtos'
    ordering = ['nome']
    paginate_by = 10


class ProdutoDetailView(PermissionRequiredMixin, DetailView):
    permission_required = 'estoque.view_produto'
    model = Produto
    template_name = 'estoque/produto_detail.html'
    context_object_name = 'produto'


class ProdutoCreateView(PermissionRequiredMixin, CreateView):
    permission_required = 'estoque.add_produto'
    model = Produto
    template_name = 'estoque/produto_form.html'
    fields = ['nome', 'descricao', 'preco', 'estoque', 'disponivel', 'imagem', 'categoria', 'tag']
    success_url = reverse_lazy('estoque:produto_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['view_title'] = 'Cadastrar Novo Produto'
        return context


class ProdutoUpdateView(PermissionRequiredMixin, UpdateView):
    permission_required = 'estoque.change_produto'
    model = Produto
    template_name = 'estoque/produto_form.html'
    fields = ['nome', 'descricao', 'preco', 'estoque', 'disponivel', 'imagem', 'categoria', 'tag']
    success_url = reverse_lazy('estoque:produto_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['view_title'] = 'Editar Produto'
        return context


class ProdutoDeleteView(PermissionRequiredMixin, DeleteView):
    permission_required = 'estoque.delete_produto'
    model = Produto
    template_name = 'estoque/produto_confirm_delete.html'
    success_url = reverse_lazy('estoque:produto_list')
    context_object_name = 'produto'


# ======================
# CATEGORIAS
# ======================
class CategoriaListView(PermissionRequiredMixin, ListView):
    permission_required = 'estoque.view_categoria'
    model = Categoria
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
        context['produtos'] = self.object.produtos.all()
        return context


class CategoriaCreateView(PermissionRequiredMixin, CreateView):
    permission_required = 'estoque.add_categoria'
    model = Categoria
    template_name = 'estoque/categoria_form.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:categoria-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['view_title'] = 'Cadastrar Nova Categoria'
        return context


class CategoriaUpdateView(PermissionRequiredMixin, UpdateView):
    permission_required = 'estoque.change_categoria'
    model = Categoria
    template_name = 'estoque/categoria_update.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:categoria-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['view_title'] = 'Editar Categoria'
        return context


class CategoriaDeleteView(PermissionRequiredMixin, DeleteView):
    permission_required = 'estoque.delete_categoria'
    model = Categoria
    template_name = 'estoque/categoria_delete.html'
    context_object_name = 'categoria'
    success_url = reverse_lazy('estoque:categoria-list')


# ======================
# TAGS
# ======================
class TagListView(PermissionRequiredMixin, ListView):
    permission_required = 'estoque.view_protuto_tag'
    model = Protuto_Tag
    template_name = 'estoque/tag_list.html'
    context_object_name = 'tags'
    ordering = ['identificacao']
    paginate_by = 10


class TagDetailView(PermissionRequiredMixin, DetailView):
    permission_required = 'estoque.view_protuto_tag'
    model = Protuto_Tag
    template_name = 'estoque/tag_detail.html'
    context_object_name = 'tag'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['produtos_relacionados'] = Produto.objects.filter(tag=self.object)
        return context


class TagCreateView(PermissionRequiredMixin, CreateView):
    permission_required = 'estoque.add_protuto_tag'
    """
    View responsável por cadastrar uma nova Tag de produto.
    """
    model = Protuto_Tag
    template_name = 'estoque/tag_form.html'
    fields = ['identificacao', 'descricao']
    success_url = reverse_lazy('estoque:tags-list')  # redireciona para a lista após salvar

    def get_context_data(self, **kwargs):
        """
        Adiciona contexto extra para o template — usado no título e cabeçalho.
        """
        context = super().get_context_data(**kwargs)
        context['view_title'] = 'Cadastrar Nova Tag'
        context['button_text'] = 'Salvar Tag'
        context['cancel_url'] = reverse_lazy('estoque:tags-list')
        return context

    def form_valid(self, form):
        """
        Lógica adicional antes de salvar (caso queira adicionar logs ou mensagens).
        """
        response = super().form_valid(form)
        # Exemplo: enviar mensagem de sucesso se estiver usando Django messages
        # messages.success(self.request, "Tag criada com sucesso!")
        return response

class TagUpdateView(PermissionRequiredMixin, UpdateView):
    permission_required = 'estoque.change_protuto_tag'
    model = Protuto_Tag
    template_name = 'estoque/tag_form.html'
    fields = ['identificacao', 'descricao']
    context_object_name = 'tag'
    success_url = reverse_lazy('estoque:tags-list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['view_title'] = 'Editar Tag'
        return context


class TagDeleteView(PermissionRequiredMixin, DeleteView):
    permission_required = 'estoque.delete_protuto_tag'
    model = Protuto_Tag
    template_name = 'estoque/tag_delete.html'
    context_object_name = 'tag'
    success_url = reverse_lazy('estoque:tags-list')
