from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import Categoria, Fornecedor, Produto


class LoggedInTestCase(TestCase):
    """Base para testes de views: cria e loga um usuário com acesso total."""

    def setUp(self):
        self.user = User.objects.create_superuser('admin', 'admin@example.com', 'senha-forte-123')
        self.client.force_login(self.user)


class CategoriaViewsTests(LoggedInTestCase):
    def test_editar_categoria_redireciona_para_lista(self):
        # Bug: o success_url apontava para 'categoria_list' (inexistente) e gerava erro 500.
        categoria = Categoria.objects.create(identificacao='Mouses')
        response = self.client.post(
            reverse('estoque:categoria_update', args=[categoria.pk]),
            {'identificacao': 'Mouses e Teclados', 'descricao': 'Periféricos'},
        )
        self.assertRedirects(response, reverse('estoque:categoria_list'))
        categoria.refresh_from_db()
        self.assertEqual(categoria.identificacao, 'Mouses e Teclados')


class AcessoTests(TestCase):
    """Login obrigatório e permissões por modelo."""

    def setUp(self):
        self.categoria = Categoria.objects.create(identificacao='Notebooks')

    def test_raiz_redireciona_para_estoque(self):
        response = self.client.get('/')
        self.assertRedirects(response, reverse('estoque:index'), fetch_redirect_response=False)

    def test_anonimo_e_redirecionado_para_login(self):
        for url in [reverse('estoque:index'), reverse('estoque:produto_list'), reverse('estoque:categoria_list')]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response['Location'].startswith(reverse('login')))

    def test_usuario_sem_permissao_recebe_403(self):
        user = User.objects.create_user('novato', password='senha-forte-123')
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('estoque:produto_list')).status_code, 403)
        response = self.client.post(
            reverse('estoque:categoria_delete', args=[self.categoria.pk])
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Categoria.objects.filter(pk=self.categoria.pk).exists())

    def test_permissao_de_leitura_nao_permite_excluir(self):
        from django.contrib.auth.models import Permission
        user = User.objects.create_user('leitor', password='senha-forte-123')
        user.user_permissions.add(Permission.objects.get(codename='view_categoria'))
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('estoque:categoria_list')).status_code, 200)
        response = self.client.post(reverse('estoque:categoria_delete', args=[self.categoria.pk]))
        self.assertEqual(response.status_code, 403)


class ProdutoModelTests(TestCase):
    def test_preco_negativo_e_invalido(self):
        # Bug: o formulário aceitava preço negativo.
        produto = Produto(sku='X-1', nome='Mouse', preco=Decimal('-5'))
        with self.assertRaises(ValidationError) as ctx:
            produto.full_clean()
        self.assertIn('preco', ctx.exception.message_dict)

    def test_banco_recusa_saldo_negativo(self):
        produto = Produto.objects.create(sku='X-1', nome='Mouse')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Produto.objects.filter(pk=produto.pk).update(estoque=-1)

    def test_sku_e_unico(self):
        Produto.objects.create(sku='X-1', nome='Mouse')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Produto.objects.create(sku='X-1', nome='Outro mouse')

    def test_codigo_de_barras_vazio_nao_conflita(self):
        Produto.objects.create(sku='A', nome='A', codigo_barras='')
        Produto.objects.create(sku='B', nome='B', codigo_barras='')
        self.assertEqual(Produto.objects.filter(codigo_barras__isnull=True).count(), 2)

    def test_codigo_de_barras_invalido(self):
        with self.assertRaises(ValidationError):
            Produto(sku='A', nome='A', codigo_barras='12AB').full_clean()

    def test_produto_pode_ser_salvo_sem_tag(self):
        # Bug: o campo tag era obrigatório no formulário.
        self.assertTrue(Produto._meta.get_field('tag').blank)

    def test_alerta_de_estoque_minimo(self):
        produto = Produto(sku='A', nome='A', estoque=3, estoque_minimo=5)
        self.assertTrue(produto.em_alerta)
        produto.estoque = 6
        self.assertFalse(produto.em_alerta)


class FornecedorModelTests(TestCase):
    def test_cnpj_vazio_nao_conflita(self):
        Fornecedor.objects.create(nome='Fornecedor A', cnpj='')
        Fornecedor.objects.create(nome='Fornecedor B', cnpj='')
        self.assertEqual(Fornecedor.objects.filter(cnpj__isnull=True).count(), 2)

    def test_cnpj_precisa_de_14_digitos(self):
        with self.assertRaises(ValidationError):
            Fornecedor(nome='X', cnpj='123').full_clean()


class ProdutoFormViewTests(LoggedInTestCase):
    def dados(self, **extra):
        dados = {'sku': 'NOTE-001', 'nome': 'Notebook', 'descricao': 'x', 'preco': '3500.00',
                 'estoque_minimo': '2', 'disponivel': 'on'}
        dados.update(extra)
        return dados

    def test_cria_produto_sem_tag(self):
        response = self.client.post(reverse('estoque:produto_create'), self.dados())
        self.assertRedirects(response, reverse('estoque:produto_list'))
        self.assertTrue(Produto.objects.filter(sku='NOTE-001').exists())

    def test_formulario_recusa_preco_negativo(self):
        response = self.client.post(reverse('estoque:produto_create'), self.dados(preco='-5'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('preco', response.context['form'].errors)
        self.assertFalse(Produto.objects.exists())

    def test_formulario_nao_altera_saldo(self):
        produto = Produto.objects.create(sku='NOTE-001', nome='Notebook', estoque=5)
        self.client.post(reverse('estoque:produto_update', args=[produto.pk]), self.dados(estoque='999'))
        produto.refresh_from_db()
        self.assertEqual(produto.estoque, 5)


class MensagensTests(LoggedInTestCase):
    def test_mensagens_sao_exibidas_no_layout(self):
        # Bug: o base.html não renderizava as mensagens do Django.
        response = self.client.post(reverse('estoque:categoria_create'),
                                    {'identificacao': 'Cabos', 'descricao': 'x'}, follow=True)
        self.assertContains(response, 'class="mensagens"')
        self.assertContains(response, 'Categoria &quot;Cabos&quot; criada.')


class FornecedorViewsTests(LoggedInTestCase):
    def test_cadastra_fornecedor_com_cnpj_formatado(self):
        response = self.client.post(reverse('estoque:fornecedor_create'), {
            'nome': 'Distribuidora Sul', 'cnpj': '12.345.678/0001-90', 'ativo': 'on',
        })
        self.assertRedirects(response, reverse('estoque:fornecedor_list'))
        self.assertEqual(Fornecedor.objects.get().cnpj, '12345678000190')

    def test_cnpj_incompleto_e_recusado(self):
        response = self.client.post(reverse('estoque:fornecedor_create'), {'nome': 'X', 'cnpj': '123'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('cnpj', response.context['form'].errors)

    def test_lista_e_busca(self):
        Fornecedor.objects.create(nome='Alfa Eletrônicos')
        Fornecedor.objects.create(nome='Beta Distribuidora')
        response = self.client.get(reverse('estoque:fornecedor_list'), {'q': 'beta'})
        self.assertEqual([f.nome for f in response.context['fornecedores']], ['Beta Distribuidora'])

    def test_fornecedor_com_entradas_nao_e_excluido(self):
        from .models import Movimentacao
        from .services import registrar_movimentacao
        fornecedor = Fornecedor.objects.create(nome='Alfa')
        produto = Produto.objects.create(sku='P1', nome='Cabo')
        registrar_movimentacao(produto, Movimentacao.ENTRADA, 3, fornecedor=fornecedor)
        response = self.client.post(reverse('estoque:fornecedor_delete', args=[fornecedor.pk]), follow=True)
        self.assertContains(response, 'não pode ser excluído')
        self.assertTrue(Fornecedor.objects.filter(pk=fornecedor.pk).exists())

    def test_paginas_do_fornecedor_abrem(self):
        fornecedor = Fornecedor.objects.create(nome='Alfa')
        for nome in ['fornecedor_detail', 'fornecedor_update', 'fornecedor_delete']:
            with self.subTest(nome=nome):
                self.assertEqual(self.client.get(reverse(f'estoque:{nome}', args=[fornecedor.pk])).status_code, 200)


class ListasDeProdutosTests(LoggedInTestCase):
    def setUp(self):
        super().setUp()
        self.notebooks = Categoria.objects.create(identificacao='Notebooks')
        for i in range(15):
            Produto.objects.create(sku=f'P{i:02}', nome=f'Produto {i:02}', categoria=self.notebooks,
                                   estoque=10, estoque_minimo=2)
        Produto.objects.create(sku='FALTA', nome='Mouse em falta', estoque=1, estoque_minimo=5)

    def test_lista_em_cards_tem_paginacao(self):
        # Bug: a view paginava, mas o template não tinha links; do 11º em diante sumiam.
        response = self.client.get(reverse('estoque:produto_list'))
        self.assertContains(response, '?page=2')
        self.assertEqual(response.context['paginator'].count, 16)
        self.assertEqual(len(self.client.get(reverse('estoque:produto_list'), {'page': 2}).context['produtos']), 4)

    def test_contador_mostra_total_e_nao_so_a_pagina(self):
        response = self.client.get(reverse('estoque:produto_list'))
        self.assertContains(response, '16 produtos cadastrados')

    def test_badges_contam_produtos_por_categoria(self):
        # Bug: o template usava categoria.produto_set (inexistente) e o badge ficava vazio.
        response = self.client.get(reverse('estoque:produto_list'))
        self.assertContains(response, '<span class="contagem">15</span>', html=True)
        response = self.client.get(reverse('estoque:categoria_list'))
        self.assertEqual(response.context['categorias'][0].total_produtos, 15)

    def test_busca_por_sku_e_nome(self):
        response = self.client.get(reverse('estoque:produto_tabela_list'), {'q': 'falta'})
        self.assertEqual([p.sku for p in response.context['produtos']], ['FALTA'])

    def test_filtro_de_alerta(self):
        response = self.client.get(reverse('estoque:produto_tabela_list'), {'alerta': '1'})
        self.assertEqual([p.sku for p in response.context['produtos']], ['FALTA'])

    def test_paginacao_preserva_filtros(self):
        response = self.client.get(reverse('estoque:produto_tabela_list'), {'categoria': self.notebooks.pk})
        self.assertEqual(response.context['querystring'], f'categoria={self.notebooks.pk}')

    def test_painel_mostra_alertas(self):
        response = self.client.get(reverse('estoque:index'))
        self.assertEqual(response.context['total_em_alerta'], 1)
        self.assertContains(response, 'Mouse em falta')


class GruposDeAcessoTests(TestCase):
    def test_estoquista_movimenta_mas_nao_altera_historico(self):
        from django.contrib.auth.models import Group
        user = User.objects.create_user('joao')
        user.groups.add(Group.objects.get(name='Estoquista'))
        self.assertTrue(user.has_perm('estoque.add_movimentacao'))
        self.assertTrue(user.has_perm('estoque.change_produto'))
        self.assertFalse(user.has_perm('estoque.change_movimentacao'))
        self.assertFalse(user.has_perm('estoque.delete_movimentacao'))

    def test_consulta_so_visualiza(self):
        from django.contrib.auth.models import Group
        user = User.objects.create_user('maria')
        user.groups.add(Group.objects.get(name='Consulta'))
        self.assertTrue(user.has_perm('estoque.view_produto'))
        self.assertTrue(user.has_perm('estoque.view_movimentacao'))
        self.assertFalse(user.has_perm('estoque.add_produto'))
        self.assertFalse(user.has_perm('estoque.add_movimentacao'))


class DetalheCategoriaETagTests(LoggedInTestCase):
    def setUp(self):
        super().setUp()
        from .models import Tag
        self.tag = Tag.objects.create(identificacao='Gamer')
        self.categoria = Categoria.objects.create(identificacao='Games')
        for sku, preco, estoque, minimo in [('A', '100', 10, 2), ('B', '300', 0, 1)]:
            p = Produto.objects.create(sku=sku, nome=sku, preco=Decimal(preco), estoque=estoque,
                                       estoque_minimo=minimo, categoria=self.categoria)
            p.tag.add(self.tag)

    def test_resumo_da_tag(self):
        # Bug: "Preço médio" mostrava o preço do primeiro produto e "disponíveis" repetia o total.
        response = self.client.get(reverse('estoque:tag_detail', args=[self.tag.pk]))
        resumo = response.context['resumo']
        self.assertEqual(resumo['total'], 2)
        self.assertEqual(resumo['unidades'], 10)
        self.assertEqual(resumo['em_alerta'], 1)
        self.assertEqual(resumo['preco_medio'], Decimal('200'))

    def test_categoria_usa_o_mesmo_card(self):
        response = self.client.get(reverse('estoque:categoria_detail', args=[self.categoria.pk]))
        self.assertContains(response, 'class="card-produto"', count=2)
        self.assertTemplateUsed(response, 'estoque/_card_produto.html')


class TelasPadronizadasTests(LoggedInTestCase):
    def test_formularios_e_exclusoes_abrem(self):
        from .models import Tag
        categoria = Categoria.objects.create(identificacao='Cabos')
        tag = Tag.objects.create(identificacao='Promo')
        produto = Produto.objects.create(sku='C1', nome='Cabo', categoria=categoria)
        produto.tag.add(tag)
        urls = [
            reverse('estoque:categoria_create'), reverse('estoque:categoria_update', args=[categoria.pk]),
            reverse('estoque:categoria_delete', args=[categoria.pk]),
            reverse('estoque:tag_create'), reverse('estoque:tag_update', args=[tag.pk]),
            reverse('estoque:tag_delete', args=[tag.pk]),
            reverse('estoque:produto_create'), reverse('estoque:produto_update', args=[produto.pk]),
            reverse('estoque:produto_delete', args=[produto.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_exclusao_de_categoria_avisa_produtos_afetados(self):
        categoria = Categoria.objects.create(identificacao='Cabos')
        Produto.objects.create(sku='C1', nome='Cabo', categoria=categoria)
        response = self.client.get(reverse('estoque:categoria_delete', args=[categoria.pk]))
        self.assertContains(response, '1 produto(s) desta categoria ficarão sem categoria')

    def test_nenhum_template_usa_bloco_inexistente(self):
        # Bug: blocos extra_css/extra_js não existem no base.html e o CSS era descartado.
        from pathlib import Path
        pasta = Path(__file__).parent / 'templates'
        for arquivo in pasta.rglob('*.html'):
            texto = arquivo.read_text(encoding='utf-8')
            with self.subTest(arquivo=arquivo.name):
                self.assertNotIn('block extra_css', texto)
                self.assertNotIn('block extra_js', texto)


class PaginacaoCategoriasETagsTests(LoggedInTestCase):
    def test_categorias_e_tags_alem_da_primeira_pagina_sao_acessiveis(self):
        # Bug: paginate_by=10 sem links de página; a 11ª categoria/tag em diante sumia.
        from .models import Tag
        for i in range(12):
            Categoria.objects.create(identificacao=f'Cat {i:02}')
            Tag.objects.create(identificacao=f'Tag {i:02}')
        for nome in ['estoque:categoria_list', 'estoque:tag_list']:
            with self.subTest(nome=nome):
                response = self.client.get(reverse(nome))
                self.assertContains(response, '?page=2')
                self.assertContains(response, '12 ')


class DetalheProdutoTests(TestCase):
    """Tela de detalhe: só os botões de movimentação, conforme a permissão."""

    def setUp(self):
        from django.contrib.auth.models import Group
        self.Group = Group
        self.produto = Produto.objects.create(sku='DET-001', nome='Teclado mecânico', preco=Decimal('250'))
        self.url = reverse('estoque:produto_detail', args=[self.produto.pk])
        self.entrada = reverse('estoque:movimentacao_create') + f'?produto={self.produto.pk}&tipo=ENTRADA'

    def _logar_no_grupo(self, nome_grupo):
        user = User.objects.create_user(nome_grupo.lower())
        user.groups.add(self.Group.objects.get(name=nome_grupo))
        self.client.force_login(user)

    def test_admin_ve_movimentacoes_e_as_datas(self):
        self.client.force_login(User.objects.create_superuser('admin', 'admin@example.com', 'senha-forte-123'))
        response = self.client.get(self.url)
        self.assertContains(response, self.entrada)
        self.assertContains(response, 'tipo=SAIDA')
        self.assertContains(response, 'tipo=AJUSTE')
        self.assertContains(response, 'Cadastrado em')
        self.assertContains(response, 'Atualizado em')

    def test_estoquista_ve_os_botoes_de_movimentacao(self):
        self._logar_no_grupo('Estoquista')
        self.assertContains(self.client.get(self.url), self.entrada)

    def test_consulta_nao_ve_botoes_de_movimentacao(self):
        self._logar_no_grupo('Consulta')
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, reverse('estoque:movimentacao_create'))


class FornecedorPrincipalTests(LoggedInTestCase):
    def setUp(self):
        super().setUp()
        self.fornecedor = Fornecedor.objects.create(nome='Distribuidora Alfa')
        self.produto = Produto.objects.create(sku='FP-001', nome='Monitor', fornecedor=self.fornecedor)

    def test_entrada_ja_vem_com_o_fornecedor_do_produto(self):
        url = reverse('estoque:movimentacao_create') + f'?produto={self.produto.pk}&tipo=ENTRADA'
        response = self.client.get(url)
        self.assertEqual(response.context['form'].initial['fornecedor'], self.fornecedor)

    def test_saida_nao_sugere_fornecedor(self):
        url = reverse('estoque:movimentacao_create') + f'?produto={self.produto.pk}&tipo=SAIDA'
        response = self.client.get(url)
        self.assertNotIn('fornecedor', response.context['form'].initial)

    def test_fornecedor_inativo_nao_e_sugerido_mas_continua_no_produto(self):
        self.fornecedor.ativo = False
        self.fornecedor.save()
        url = reverse('estoque:movimentacao_create') + f'?produto={self.produto.pk}&tipo=ENTRADA'
        self.assertNotIn('fornecedor', self.client.get(url).context['form'].initial)
        # Na edição do produto, o fornecedor inativo atual continua selecionável; outros inativos não.
        Fornecedor.objects.create(nome='Inativo Beta', ativo=False)
        form = self.client.get(reverse('estoque:produto_update', args=[self.produto.pk])).context['form']
        self.assertEqual(list(form.fields['fornecedor'].queryset), [self.fornecedor])

    def test_detalhes_mostram_o_vinculo(self):
        response = self.client.get(reverse('estoque:produto_detail', args=[self.produto.pk]))
        self.assertContains(response, 'Distribuidora Alfa')
        response = self.client.get(reverse('estoque:fornecedor_detail', args=[self.fornecedor.pk]))
        self.assertContains(response, 'Produtos fornecidos (1)')
        self.assertContains(response, 'Monitor')


class ValorEmEstoqueTests(LoggedInTestCase):
    def test_valor_total_e_exibido_no_painel(self):
        a = Produto.objects.create(sku='VE-1', nome='A', preco=Decimal('10.50'))
        b = Produto.objects.create(sku='VE-2', nome='B', preco=Decimal('100'))
        Produto.objects.filter(pk=a.pk).update(estoque=4)   # 42,00
        Produto.objects.filter(pk=b.pk).update(estoque=3)   # 300,00
        self.assertEqual(Produto.objects.valor_total(), Decimal('342.00'))
        response = self.client.get(reverse('estoque:index'))
        self.assertContains(response, 'R$ 342,00')

    def test_valor_total_sem_produtos_e_zero(self):
        self.assertEqual(Produto.objects.valor_total(), 0)


class ReposicaoTests(LoggedInTestCase):
    def setUp(self):
        super().setUp()
        self.alfa = Fornecedor.objects.create(nome='Alfa', telefone='(11) 1111-1111')
        self.zerado = Produto.objects.create(sku='R-1', nome='Zerado', estoque_minimo=5, fornecedor=self.alfa)
        self.baixo = Produto.objects.create(sku='R-2', nome='Baixo', estoque_minimo=5)
        Produto.objects.filter(pk=self.baixo.pk).update(estoque=3)
        self.ok = Produto.objects.create(sku='R-3', nome='Folgado', estoque_minimo=1)
        Produto.objects.filter(pk=self.ok.pk).update(estoque=10)
        self.inativo = Produto.objects.create(sku='R-4', nome='Descontinuado', estoque_minimo=2, disponivel=False)

    def test_sugestao_leva_ao_dobro_do_minimo(self):
        self.baixo.refresh_from_db()
        self.assertEqual(self.zerado.sugestao_reposicao, 10)
        self.assertEqual(self.baixo.sugestao_reposicao, 7)
        # Mínimo zero e saldo zero ainda está em alerta: sugere ao menos 1.
        self.assertEqual(Produto(estoque=0, estoque_minimo=0).sugestao_reposicao, 1)

    def test_lista_apenas_disponiveis_em_alerta_agrupados(self):
        response = self.client.get(reverse('estoque:reposicao'))
        # Alfa primeiro; produtos sem fornecedor ficam no fim.
        self.assertEqual([p.sku for p in response.context['produtos']], ['R-1', 'R-2'])
        self.assertEqual(response.context['total_unidades_sugeridas'], 17)
        self.assertContains(response, 'Sem fornecedor principal')
        self.assertNotContains(response, 'Folgado')
        self.assertNotContains(response, 'Descontinuado')
        self.assertContains(response, '1 produto(s) marcado(s) como indisponível(is)')

    def test_csv_da_reposicao(self):
        response = self.client.get(reverse('estoque:reposicao_exportar_csv'))
        linhas = response.content.decode('utf-8-sig').splitlines()
        self.assertEqual(linhas[1], 'Alfa;(11) 1111-1111;;R-1;;Zerado;0;5;10;;')
        self.assertEqual(linhas[2], 'Sem fornecedor;;;R-2;;Baixo;3;5;7;;')


class ExportarCsvTests(LoggedInTestCase):
    def setUp(self):
        super().setUp()
        self.mouse = Produto.objects.create(sku='CSV-1', nome='Mouse', preco=Decimal('89.90'))
        Produto.objects.create(sku='CSV-2', nome='=HYPERLINK("http://exemplo")', preco=Decimal('1'))

    def _linhas(self, response):
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('attachment;', response['Content-Disposition'])
        self.assertTrue(response.content.startswith('﻿'.encode('utf-8')))
        return response.content.decode('utf-8-sig').splitlines()

    def test_produtos_respeitam_o_filtro_e_usam_virgula_decimal(self):
        linhas = self._linhas(self.client.get(reverse('estoque:produto_exportar_csv') + '?q=mouse'))
        self.assertEqual(len(linhas), 2)
        self.assertIn('CSV-1;;Mouse;;;;89,90;;;0;0;Sim;0,00;;Sim;', linhas[1])  # sem custo: colunas vazias

    def test_texto_que_parece_formula_e_neutralizado(self):
        import csv
        linhas = self._linhas(self.client.get(reverse('estoque:produto_exportar_csv') + '?q=CSV-2'))
        celulas = next(csv.reader([linhas[1]], delimiter=';'))
        self.assertEqual(celulas[2], '\'=HYPERLINK("http://exemplo")')

    def test_movimentacoes_respeitam_o_filtro_de_tipo(self):
        from .models import Movimentacao
        from .services import registrar_movimentacao
        registrar_movimentacao(self.mouse, Movimentacao.ENTRADA, 10, usuario=self.user)
        registrar_movimentacao(self.mouse, Movimentacao.SAIDA, 3, usuario=self.user, motivo='Venda')
        linhas = self._linhas(self.client.get(reverse('estoque:movimentacao_exportar_csv') + '?tipo=SAIDA'))
        self.assertEqual(len(linhas), 2)
        self.assertTrue(linhas[1].endswith(';CSV-1;Mouse;Saída;3;10;7;-3;;;admin;Venda'), linhas[1])

    def test_exportar_exige_permissao(self):
        self.client.force_login(User.objects.create_user('sem-acesso'))
        self.assertEqual(self.client.get(reverse('estoque:produto_exportar_csv')).status_code, 403)
        self.assertEqual(self.client.get(reverse('estoque:movimentacao_exportar_csv')).status_code, 403)
        self.assertEqual(self.client.get(reverse('estoque:reposicao')).status_code, 403)


class LayoutConsistenteTests(TestCase):
    """Estilos ficam em static/css/: um <style> dentro de template já mudou fonte e cor do header."""

    def test_templates_nao_tem_bloco_style(self):
        from pathlib import Path
        from django.conf import settings
        pastas = [Path(settings.BASE_DIR) / 'templates', Path(__file__).parent / 'templates']
        for pasta in pastas:
            for arquivo in pasta.rglob('*.html'):
                with self.subTest(template=str(arquivo.relative_to(pasta))):
                    self.assertNotIn('<style', arquivo.read_text(encoding='utf-8'))


class PainelInicialTests(TestCase):
    def test_usuario_sem_permissao_ve_aviso_e_nenhum_atalho(self):
        self.client.force_login(User.objects.create_user('novato'))
        response = self.client.get(reverse('estoque:index'))
        self.assertContains(response, 'Seu acesso ainda não foi liberado')
        self.assertNotContains(response, reverse('estoque:categoria_list') + '" class="card-grupo')

    def test_admin_ve_indicadores_e_atalhos(self):
        self.client.force_login(User.objects.create_superuser('admin', 'admin@example.com', 'senha-forte-123'))
        response = self.client.get(reverse('estoque:index'))
        self.assertNotContains(response, 'Seu acesso ainda não foi liberado')
        self.assertContains(response, 'Valor em estoque')
        self.assertContains(response, reverse('estoque:tag_list') + '" class="card-grupo atalho')


class ListasDeCategoriasETagsTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import Group
        Categoria.objects.create(identificacao='Notebooks')
        user = User.objects.create_user('consulta')
        user.groups.add(Group.objects.get(name='Consulta'))
        self.client.force_login(user)

    def test_consulta_nao_ve_botoes_de_criar_editar_excluir(self):
        response = self.client.get(reverse('estoque:categoria_list'))
        self.assertContains(response, 'Notebooks')
        self.assertNotContains(response, reverse('estoque:categoria_create'))
        self.assertNotContains(response, '/editar/')
        self.assertNotContains(response, '/deletar/')
        self.assertNotContains(self.client.get(reverse('estoque:tag_list')), reverse('estoque:tag_create'))


def _png(nome='foto.png', extra=0):
    """PNG válido de 1x1; `extra` acrescenta bytes no fim para simular um arquivo grande."""
    import io
    from PIL import Image
    from django.core.files.uploadedfile import SimpleUploadedFile
    buffer = io.BytesIO()
    Image.new('RGB', (1, 1), 'orange').save(buffer, 'PNG')
    return SimpleUploadedFile(nome, buffer.getvalue() + b'\0' * extra, content_type='image/png')


class LimpezaDeImagensTests(LoggedInTestCase):
    def setUp(self):
        import shutil
        import tempfile
        from django.test import override_settings
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)

    def _existe(self, nome):
        from django.core.files.storage import default_storage
        return default_storage.exists(nome)

    def test_trocar_a_foto_apaga_a_antiga(self):
        produto = Produto.objects.create(sku='IMG-1', nome='Mouse', imagem=_png('antiga.png'))
        antiga = produto.imagem.name
        with self.captureOnCommitCallbacks(execute=True):
            produto.imagem = _png('nova.png')
            produto.save()
        self.assertFalse(self._existe(antiga))
        self.assertTrue(self._existe(produto.imagem.name))

    def test_excluir_produto_apaga_a_foto(self):
        produto = Produto.objects.create(sku='IMG-2', nome='Teclado', imagem=_png())
        nome = produto.imagem.name
        with self.captureOnCommitCallbacks(execute=True):
            produto.delete()
        self.assertFalse(self._existe(nome))

    def test_foto_usada_por_outro_produto_nao_e_apagada(self):
        a = Produto.objects.create(sku='IMG-3', nome='A', imagem=_png())
        Produto.objects.create(sku='IMG-4', nome='B', imagem=a.imagem.name)
        with self.captureOnCommitCallbacks(execute=True):
            a.delete()
        self.assertTrue(self._existe(a.imagem.name))

    def test_imagem_de_demonstracao_nunca_e_apagada(self):
        from django.core.files.base import ContentFile
        from django.core.files.storage import default_storage
        nome = default_storage.save('produtos/asus.jpg', ContentFile(b'demo'))
        produto = Produto.objects.create(sku='IMG-5', nome='Notebook', imagem=nome)
        with self.captureOnCommitCallbacks(execute=True):
            produto.delete()
        self.assertTrue(self._existe('produtos/asus.jpg'))

    def test_salvar_sem_trocar_a_foto_nao_apaga_nada(self):
        produto = Produto.objects.create(sku='IMG-6', nome='Fone', imagem=_png())
        with self.captureOnCommitCallbacks(execute=True):
            produto.nome = 'Fone Bluetooth'
            produto.save()
        self.assertTrue(self._existe(produto.imagem.name))

    def test_imagem_acima_do_limite_e_recusada(self):
        from .imagens import TAMANHO_MAXIMO_MB
        response = self.client.post(reverse('estoque:produto_create'), {
            'sku': 'IMG-7', 'nome': 'Câmera', 'descricao': 'x', 'preco': '10', 'estoque_minimo': '0',
            'imagem': _png(extra=TAMANHO_MAXIMO_MB * 1024 * 1024),
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'no máximo {TAMANHO_MAXIMO_MB} MB')
        self.assertFalse(Produto.objects.filter(sku='IMG-7').exists())

    def test_comando_lista_e_apaga_imagens_sem_uso(self):
        from io import StringIO
        from django.core.files.base import ContentFile
        from django.core.files.storage import default_storage
        from django.core.management import call_command
        Produto.objects.create(sku='IMG-8', nome='Usada', imagem=_png('usada.png'))
        orfa = default_storage.save('produtos/orfa.png', ContentFile(b'x'))
        saida = StringIO()
        call_command('limpar_imagens', stdout=saida)
        self.assertIn(orfa, saida.getvalue())
        self.assertNotIn('usada', saida.getvalue())
        self.assertTrue(self._existe(orfa))  # sem --apagar, só lista
        call_command('limpar_imagens', '--apagar', stdout=StringIO())
        self.assertFalse(self._existe(orfa))


class OrdenacaoProdutosTests(LoggedInTestCase):
    def setUp(self):
        super().setUp()
        for sku, nome, preco, saldo in [('O-1', 'Beta', '50', 3), ('O-2', 'Alfa', '300', 1), ('O-3', 'Gama', '10', 9)]:
            p = Produto.objects.create(sku=sku, nome=nome, preco=Decimal(preco))
            Produto.objects.filter(pk=p.pk).update(estoque=saldo)

    def _nomes(self, ordem=None, url='estoque:produto_tabela_list'):
        sufixo = f'?ordem={ordem}' if ordem is not None else ''
        return [p.nome for p in self.client.get(reverse(url) + sufixo).context['produtos']]

    def test_padrao_e_por_nome(self):
        self.assertEqual(self._nomes(), ['Alfa', 'Beta', 'Gama'])

    def test_ordena_por_preco_e_saldo_nos_dois_sentidos(self):
        self.assertEqual(self._nomes('preco'), ['Gama', 'Beta', 'Alfa'])
        self.assertEqual(self._nomes('-preco'), ['Alfa', 'Beta', 'Gama'])
        self.assertEqual(self._nomes('-estoque'), ['Gama', 'Beta', 'Alfa'])

    def test_campo_desconhecido_volta_para_nome(self):
        self.assertEqual(self._nomes('senha'), ['Alfa', 'Beta', 'Gama'])
        self.assertEqual(self._nomes('-imagem'), ['Alfa', 'Beta', 'Gama'])

    def test_cabecalho_inverte_o_sentido_e_mantem_filtros(self):
        response = self.client.get(reverse('estoque:produto_tabela_list') + '?ordem=preco&q=a&page=1')
        self.assertContains(response, 'href="?ordem=-preco&q=a"')  # sem page: volta à página 1
        self.assertContains(response, 'aria-sort="ascending"')
        self.assertContains(response, 'name="ordem" value="preco"')  # o filtro preserva a ordem

    def test_cards_e_csv_respeitam_a_ordem(self):
        self.assertEqual(self._nomes('-preco', 'estoque:produto_list'), ['Alfa', 'Beta', 'Gama'])
        csv = self.client.get(reverse('estoque:produto_exportar_csv') + '?ordem=preco').content.decode('utf-8-sig')
        self.assertEqual([linha.split(';')[2] for linha in csv.splitlines()[1:]], ['Gama', 'Beta', 'Alfa'])


class RelatorioSaidasTests(LoggedInTestCase):
    def setUp(self):
        from datetime import timedelta
        from django.utils import timezone
        from .models import Movimentacao
        from .services import registrar_movimentacao
        super().setUp()
        self.notebooks = Categoria.objects.create(identificacao='Notebooks')
        self.mouse = Produto.objects.create(sku='S-1', nome='Mouse')
        self.note = Produto.objects.create(sku='S-2', nome='Notebook', categoria=self.notebooks)
        registrar_movimentacao(self.mouse, Movimentacao.ENTRADA, 100)
        registrar_movimentacao(self.note, Movimentacao.ENTRADA, 10)
        for _ in range(3):
            registrar_movimentacao(self.mouse, Movimentacao.SAIDA, 10)   # 30 no total
        registrar_movimentacao(self.note, Movimentacao.SAIDA, 6)
        registrar_movimentacao(self.note, Movimentacao.AJUSTE, 2, motivo='Avaria')  # ajuste não conta
        # Uma saída antiga, fora dos últimos 30 dias.
        antiga = registrar_movimentacao(self.mouse, Movimentacao.SAIDA, 5)
        Movimentacao.objects.filter(pk=antiga.pk).update(data=timezone.now() - timedelta(days=40))

    def test_padrao_ultimos_30_dias_ordenado_pelo_que_mais_saiu(self):
        response = self.client.get(reverse('estoque:relatorio_saidas'))
        linhas = response.context['linhas']
        self.assertEqual([(l['produto'].sku, l['total'], l['vezes']) for l in linhas], [('S-1', 30, 3), ('S-2', 6, 1)])
        self.assertEqual(response.context['dias'], 30)
        self.assertEqual(response.context['total_unidades'], 36)
        # Mouse: saldo 65, média 1/dia -> 65 dias de cobertura.
        self.assertEqual(linhas[0]['cobertura'], 65)

    def test_filtra_por_categoria_e_periodo(self):
        from datetime import timedelta
        from django.utils import timezone
        response = self.client.get(reverse('estoque:relatorio_saidas'), {'categoria': self.notebooks.pk})
        self.assertEqual([l['produto'].sku for l in response.context['linhas']], ['S-2'])
        hoje = timezone.localdate()
        response = self.client.get(reverse('estoque:relatorio_saidas'), {
            'data_inicio': (hoje - timedelta(days=60)).isoformat(), 'data_fim': hoje.isoformat(),
        })
        self.assertEqual(response.context['linhas'][0]['total'], 35)  # inclui a saída antiga

    def test_datas_invertidas_ou_invalidas_nao_quebram(self):
        response = self.client.get(reverse('estoque:relatorio_saidas'), {'data_inicio': '2026-12-31', 'data_fim': '2026-01-01'})
        self.assertContains(response, 'A data inicial deve ser anterior')
        response = self.client.get(reverse('estoque:relatorio_saidas'), {'data_fim': 'ontem'})
        self.assertEqual(response.status_code, 200)

    def test_csv(self):
        response = self.client.get(reverse('estoque:relatorio_saidas_csv'))
        linhas = response.content.decode('utf-8-sig').splitlines()
        self.assertTrue(linhas[1].startswith('S-1;Mouse;;30;3;1,00;65;0;65;'))

    def test_exige_permissao_de_ver_movimentacoes(self):
        self.client.force_login(User.objects.create_user('sem-acesso'))
        self.assertEqual(self.client.get(reverse('estoque:relatorio_saidas')).status_code, 403)


class PrecoDeCustoTests(LoggedInTestCase):
    def _produto(self, sku, preco, custo, saldo):
        p = Produto.objects.create(sku=sku, nome=sku, preco=Decimal(preco), custo=Decimal(custo))
        Produto.objects.filter(pk=p.pk).update(estoque=saldo)
        p.refresh_from_db()
        return p

    def test_margem_e_valores(self):
        p = self._produto('C-1', '100', '60', 5)
        self.assertEqual(p.margem, Decimal('40'))
        self.assertEqual(p.margem_percentual, Decimal('40'))
        self.assertEqual(p.custo_em_estoque, Decimal('300'))
        sem_custo = self._produto('C-2', '50', '0', 2)
        self.assertIsNone(sem_custo.margem)
        self.assertIsNone(sem_custo.margem_percentual)
        self.assertEqual(Produto.objects.custo_total(), Decimal('300'))
        self.assertEqual(Produto.objects.sem_custo().count(), 1)

    def test_painel_com_custo_parcial_destaca_a_venda_e_avisa_quem_esta_sem_custo(self):
        self._produto('C-1', '100', '60', 5)   # custo 300, venda 500
        self._produto('C-2', '50', '0', 2)     # venda 100: só 83% do valor tem custo
        response = self.client.get(reverse('estoque:index'))
        self.assertContains(response, 'Valor em estoque (venda)')
        self.assertContains(response, 'R$ 600,00')
        self.assertContains(response, 'a preço de custo: R$ 300,00 (parcial)')
        self.assertContains(response, '1 produto sem preço de custo')

    def test_sem_nenhum_custo_o_painel_mostra_o_valor_de_venda(self):
        self._produto('C-3', '10', '0', 4)
        response = self.client.get(reverse('estoque:index'))
        self.assertContains(response, 'Valor em estoque (venda)')
        self.assertContains(response, 'R$ 40,00')

    def test_custo_em_branco_no_formulario_vale_zero(self):
        response = self.client.post(reverse('estoque:produto_create'), {
            'sku': 'C-4', 'nome': 'Cabo', 'descricao': 'x', 'preco': '10', 'custo': '', 'estoque_minimo': '0',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Produto.objects.get(sku='C-4').custo, 0)

    def test_custo_negativo_e_recusado(self):
        response = self.client.post(reverse('estoque:produto_create'), {
            'sku': 'C-5', 'nome': 'Cabo', 'descricao': 'x', 'preco': '10', 'custo': '-1', 'estoque_minimo': '0',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Produto.objects.filter(sku='C-5').exists())

    def test_reposicao_estima_o_custo_do_pedido(self):
        self._produto('C-6', '100', '25', 0).__class__.objects.filter(sku='C-6').update(estoque_minimo=2)
        response = self.client.get(reverse('estoque:reposicao'))
        self.assertEqual(response.context['custo_estimado'], Decimal('100'))  # sugere 4 × R$ 25
        self.assertContains(response, 'R$ 100,00')

    def test_detalhe_mostra_margem(self):
        p = self._produto('C-7', '200', '150', 1)
        response = self.client.get(reverse('estoque:produto_detail', args=[p.pk]))
        self.assertContains(response, 'margem: R$ 50,00 (25,0%)')
