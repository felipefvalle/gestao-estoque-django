from django.contrib import admin

from .models import Categoria, Fornecedor, Movimentacao, Produto, Tag


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    search_fields = ['identificacao']


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ['identificacao']


@admin.register(Fornecedor)
class FornecedorAdmin(admin.ModelAdmin):
    list_display = ['nome', 'cnpj', 'contato', 'telefone', 'ativo']
    list_filter = ['ativo']
    search_fields = ['nome', 'cnpj', 'contato']


class MovimentacaoInline(admin.TabularInline):
    model = Movimentacao
    extra = 0
    can_delete = False
    fields = ['data', 'tipo', 'quantidade', 'saldo_anterior', 'saldo_posterior', 'fornecedor', 'usuario', 'motivo']
    readonly_fields = fields
    ordering = ['-data']

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Produto)
class ProdutoAdmin(admin.ModelAdmin):
    list_display = ['sku', 'nome', 'categoria', 'fornecedor', 'preco', 'custo', 'estoque', 'estoque_minimo', 'disponivel']
    list_filter = ['disponivel', 'categoria', 'fornecedor']
    list_select_related = ['categoria', 'fornecedor']
    search_fields = ['sku', 'codigo_barras', 'nome']
    readonly_fields = ['estoque', 'data_criacao', 'data_atualizacao']
    filter_horizontal = ['tag']
    inlines = [MovimentacaoInline]


@admin.register(Movimentacao)
class MovimentacaoAdmin(admin.ModelAdmin):
    """Histórico é imutável: pode ser consultado, mas não criado/alterado/excluído pelo admin.

    Novas movimentações devem ser feitas pelo sistema (que atualiza o saldo).
    """
    list_display = ['data', 'produto', 'tipo', 'quantidade', 'saldo_anterior', 'saldo_posterior', 'usuario']
    list_filter = ['tipo', 'data']
    search_fields = ['produto__nome', 'produto__sku', 'motivo']
    list_select_related = ['produto', 'usuario']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
