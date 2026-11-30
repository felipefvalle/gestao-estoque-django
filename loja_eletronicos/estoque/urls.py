# imports
from django.urls import path 

# Importamos as views da nossa aplicação (o arquivo views.py)
from . import views 

# Define o "namespace" para a aplicação
app_name = 'estoque' 

urlpatterns = [
    # O caminho vazio '' significa a raiz da nossa aplicação 'produtos'
    path('', views.index, name='index'),

    ##
    # Produtos
    ##
    path('produtos/', views.ProdutoListView.as_view(), name='produto_list'),
    path('produtos/listar/', views.ProdutoTabelaListView.as_view(), name='produto_tabela_list'),
    path('produtos/exportar/', views.ProdutoExportarCsvView.as_view(), name='produto_exportar_csv'),
    path('reposicao/', views.ReposicaoView.as_view(), name='reposicao'),
    path('reposicao/exportar/', views.ReposicaoExportarCsvView.as_view(), name='reposicao_exportar_csv'),
    path('produtos/<int:pk>/', views.ProdutoDetailView.as_view(), name='produto_detail'),
    path('produtos/novo/', views.ProdutoCreateView.as_view(), name='produto_create'),
    path('produtos/<int:pk>/editar/', views.ProdutoUpdateView.as_view(), name='produto_update'),
    path('produtos/<int:pk>/deletar/', views.ProdutoDeleteView.as_view(), name='produto_delete'),
    path('categorias/', views.CategoriaListView.as_view(), name='categoria_list'),
    path('categorias/<int:pk>/', views.CategoriaDetailView.as_view(), name='categoria_detail'),
    path('categorias/novo/', views.CategoriaCreateView.as_view(), name='categoria_create'),
    path('categorias/<int:pk>/editar/', views.CategoriaUpdateView.as_view(), name='categoria_update'),
    path('categorias/<int:pk>/deletar/', views.CategoriaDeleteView.as_view(), name='categoria_delete'),
    path('tags/', views.TagListView.as_view(), name='tag_list'),
    path('tags/<int:pk>/', views.TagDetailView.as_view(), name='tag_detail'),
    path('tags/novo/', views.TagCreateView.as_view(), name='tag_create'),
    path('tags/<int:pk>/editar/', views.TagUpdateView.as_view(), name='tag_update'),
    path('tags/<int:pk>/deletar/', views.TagDeleteView.as_view(), name='tag_delete'),

    # Fornecedores
    path('fornecedores/', views.FornecedorListView.as_view(), name='fornecedor_list'),
    path('fornecedores/novo/', views.FornecedorCreateView.as_view(), name='fornecedor_create'),
    path('fornecedores/<int:pk>/', views.FornecedorDetailView.as_view(), name='fornecedor_detail'),
    path('fornecedores/<int:pk>/editar/', views.FornecedorUpdateView.as_view(), name='fornecedor_update'),
    path('fornecedores/<int:pk>/deletar/', views.FornecedorDeleteView.as_view(), name='fornecedor_delete'),

    # Movimentações
    path('movimentacoes/', views.MovimentacaoListView.as_view(), name='movimentacao_list'),
    path('movimentacoes/exportar/', views.MovimentacaoExportarCsvView.as_view(), name='movimentacao_exportar_csv'),
    path('relatorios/saidas/', views.RelatorioSaidasView.as_view(), name='relatorio_saidas'),
    path('relatorios/saidas/exportar/', views.RelatorioSaidasCsvView.as_view(), name='relatorio_saidas_csv'),
    path('movimentacoes/nova/', views.MovimentacaoCreateView.as_view(), name='movimentacao_create'),

]
