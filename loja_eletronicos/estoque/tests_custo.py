"""Preço de custo: custo médio nas entradas, regra do card de valor e permissão de ver custo."""
import csv
from decimal import Decimal

from django.contrib.auth.models import Group, Permission, User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from .models import Movimentacao, Produto
from .services import custo_medio_ponderado, registrar_movimentacao


def criar_produto(sku, preco='100', custo='0', saldo=0):
    produto = Produto.objects.create(sku=sku, nome=f'Produto {sku}', preco=Decimal(preco), custo=Decimal(custo))
    if saldo:
        Produto.objects.filter(pk=produto.pk).update(estoque=saldo)
        produto.refresh_from_db()
    return produto


class CustoMedioPonderadoTests(TestCase):
    def test_formula(self):
        # (10 × 50 + 30 × 70) / 40 = 65
        self.assertEqual(custo_medio_ponderado(10, Decimal('50'), 30, Decimal('70')), Decimal('65.00'))

    def test_arredonda_para_centavos(self):
        # (1 × 10 + 2 × 10,01) / 3 = 10,0066...
        self.assertEqual(custo_medio_ponderado(1, Decimal('10'), 2, Decimal('10.01')), Decimal('10.01'))

    def test_saldo_anterior_zero_usa_o_custo_da_entrada(self):
        self.assertEqual(custo_medio_ponderado(0, Decimal('50'), 5, Decimal('80')), Decimal('80.00'))

    def test_produto_sem_custo_usa_o_custo_da_entrada(self):
        self.assertEqual(custo_medio_ponderado(10, Decimal('0'), 5, Decimal('80')), Decimal('80.00'))


class CustoNaEntradaTests(TestCase):
    def test_entrada_com_custo_atualiza_pelo_custo_medio(self):
        produto = criar_produto('M-1', custo='50', saldo=10)
        mov = registrar_movimentacao(produto, Movimentacao.ENTRADA, 30, custo_unitario=Decimal('70'))
        produto.refresh_from_db()
        self.assertEqual(produto.custo, Decimal('65.00'))
        self.assertEqual(mov.custo_unitario, Decimal('70'))

    def test_entrada_com_saldo_zero_usa_o_custo_da_entrada(self):
        produto = criar_produto('M-2', custo='50', saldo=0)
        registrar_movimentacao(produto, Movimentacao.ENTRADA, 4, custo_unitario=Decimal('90'))
        produto.refresh_from_db()
        self.assertEqual(produto.custo, Decimal('90.00'))

    def test_produto_sem_custo_recebe_o_custo_da_entrada(self):
        produto = criar_produto('M-3', custo='0', saldo=8)
        registrar_movimentacao(produto, Movimentacao.ENTRADA, 2, custo_unitario=Decimal('40'))
        produto.refresh_from_db()
        self.assertEqual(produto.custo, Decimal('40.00'))

    def test_entrada_sem_custo_mantem_o_custo(self):
        produto = criar_produto('M-4', custo='50', saldo=10)
        mov = registrar_movimentacao(produto, Movimentacao.ENTRADA, 10)
        produto.refresh_from_db()
        self.assertEqual(produto.custo, Decimal('50'))
        self.assertIsNone(mov.custo_unitario)

    def test_saida_e_ajuste_nao_mudam_o_custo(self):
        produto = criar_produto('M-5', custo='50', saldo=10)
        registrar_movimentacao(produto, Movimentacao.SAIDA, 3)
        registrar_movimentacao(produto, Movimentacao.AJUSTE, 20, motivo='inventário')
        produto.refresh_from_db()
        self.assertEqual(produto.custo, Decimal('50'))

    def test_custo_em_saida_ou_ajuste_e_recusado(self):
        produto = criar_produto('M-6', custo='50', saldo=10)
        for tipo in (Movimentacao.SAIDA, Movimentacao.AJUSTE):
            with self.assertRaises(ValidationError):
                registrar_movimentacao(produto, tipo, 2, custo_unitario=Decimal('10'), motivo='x')
        produto.refresh_from_db()
        self.assertEqual((produto.estoque, produto.custo), (10, Decimal('50')))

    def test_custo_zero_ou_negativo_e_recusado(self):
        produto = criar_produto('M-7', saldo=1)
        for custo in ('0', '-5'):
            with self.assertRaises(ValidationError):
                registrar_movimentacao(produto, Movimentacao.ENTRADA, 1, custo_unitario=Decimal(custo))

    def test_formulario_de_movimentacao_registra_o_custo_e_o_historico_mostra(self):
        self.client.force_login(User.objects.create_superuser('admin', 'a@example.com', 'senha-forte-123'))
        produto = criar_produto('M-8', custo='100', saldo=1)
        response = self.client.post(reverse('estoque:movimentacao_create'), {
            'produto': produto.pk, 'tipo': 'ENTRADA', 'quantidade': '1', 'custo_unitario': '120', 'motivo': '',
        })
        self.assertEqual(response.status_code, 302)
        produto.refresh_from_db()
        self.assertEqual(produto.custo, Decimal('110.00'))
        historico = self.client.get(reverse('estoque:movimentacao_list'))
        self.assertContains(historico, 'Custo unit.')
        self.assertContains(historico, 'R$ 120,00')

    def test_formulario_recusa_custo_em_saida(self):
        self.client.force_login(User.objects.create_superuser('admin', 'a@example.com', 'senha-forte-123'))
        produto = criar_produto('M-9', custo='100', saldo=5)
        response = self.client.post(reverse('estoque:movimentacao_create'), {
            'produto': produto.pk, 'tipo': 'SAIDA', 'quantidade': '1', 'custo_unitario': '50',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Custo unitário só pode ser informado em entradas.')


class RegraDoCardTests(TestCase):
    """O custo só é destacado quando os produtos com custo cobrem 90% ou mais do valor a preço de venda."""

    def setUp(self):
        self.client.force_login(User.objects.create_superuser('admin', 'a@example.com', 'senha-forte-123'))

    def test_cobertura_alta_destaca_o_custo(self):
        criar_produto('R-1', preco='100', custo='60', saldo=10)   # venda 1000, custo 600
        criar_produto('R-2', preco='10', custo='0', saldo=5)      # venda 50: cobertura 1000/1050 = 95%
        self.assertTrue(Produto.objects.valores_em_estoque()['destacar_custo'])
        response = self.client.get(reverse('estoque:index'))
        self.assertContains(response, 'Valor em estoque (custo)')
        self.assertContains(response, 'R$ 600,00')
        self.assertContains(response, 'a preço de venda: R$ 1.050,00')
        self.assertContains(response, '1 produto sem preço de custo')

    def test_exatamente_90_por_cento_destaca_o_custo(self):
        criar_produto('R-3', preco='90', custo='50', saldo=1)
        criar_produto('R-4', preco='10', custo='0', saldo=1)
        self.assertTrue(Produto.objects.valores_em_estoque()['destacar_custo'])

    def test_cobertura_baixa_destaca_a_venda_mesmo_com_quase_todos_os_produtos_com_custo(self):
        # 3 de 4 produtos têm custo, mas o produto caro sem custo é 91% do valor.
        for sku in ('R-5', 'R-6', 'R-7'):
            criar_produto(sku, preco='10', custo='6', saldo=10)   # venda 100 cada
        criar_produto('R-8', preco='3000', custo='0', saldo=1)
        self.assertFalse(Produto.objects.valores_em_estoque()['destacar_custo'])
        response = self.client.get(reverse('estoque:index'))
        self.assertContains(response, 'Valor em estoque (venda)')
        self.assertContains(response, 'R$ 3.300,00')
        self.assertContains(response, 'a preço de custo: R$ 180,00 (parcial)')
        self.assertContains(response, '1 produto sem preço de custo')

    def test_produto_sem_saldo_nao_pesa_na_regra(self):
        criar_produto('R-9', preco='100', custo='70', saldo=3)
        criar_produto('R-10', preco='5000', custo='0', saldo=0)
        self.assertTrue(Produto.objects.valores_em_estoque()['destacar_custo'])

    def test_estoque_vazio_nao_destaca_custo(self):
        self.assertFalse(Produto.objects.valores_em_estoque()['destacar_custo'])


class PermissaoDeCustoTests(TestCase):
    """O grupo Consulta não vê custo, margem nem valor a preço de custo; o Estoquista vê."""

    def setUp(self):
        self.produto = criar_produto('P-1', preco='200', custo='150', saldo=4)
        registrar_movimentacao(self.produto, Movimentacao.ENTRADA, 2, custo_unitario=Decimal('123.45'))
        Produto.objects.filter(pk=self.produto.pk).update(estoque_minimo=10)  # entra na reposição
        self.paginas = {
            'painel': reverse('estoque:index'),
            'lista': reverse('estoque:produto_list'),
            'detalhe': reverse('estoque:produto_detail', args=[self.produto.pk]),
            'historico': reverse('estoque:movimentacao_list'),
            'reposicao': reverse('estoque:reposicao'),
        }
        self.csvs = [reverse('estoque:produto_exportar_csv'), reverse('estoque:movimentacao_exportar_csv'),
                     reverse('estoque:reposicao_exportar_csv')]

    def _logar(self, grupo):
        user = User.objects.create_user(grupo.lower(), password='senha-forte-123')
        user.groups.add(Group.objects.get(name=grupo))
        self.client.force_login(user)

    def test_consulta_nao_ve_custo_em_nenhuma_tela(self):
        self._logar('Consulta')
        custo = Produto.objects.get(pk=self.produto.pk).custo          # 141,15 depois da entrada
        custo_texto = f'{custo:.2f}'.replace('.', ',')
        for nome, url in self.paginas.items():
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, nome)
            for texto in ('custo', 'margem', 'Custo unit', '123,45', custo_texto):
                self.assertNotContains(response, texto, msg_prefix=f'{nome}: ')

    def test_consulta_nao_recebe_custo_nas_exportacoes(self):
        self._logar('Consulta')
        for url in self.csvs:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            conteudo = response.content.decode('utf-8-sig')
            cabecalho = next(csv.reader(conteudo.splitlines(), delimiter=';'))
            self.assertEqual([c for c in cabecalho if 'usto' in c or 'argem' in c], [], url)
            self.assertNotIn('123,45', conteudo, url)

    def test_estoquista_ve_custo_margem_e_historico(self):
        self._logar('Estoquista')
        self.assertContains(self.client.get(self.paginas['detalhe']), 'margem:')
        self.assertContains(self.client.get(self.paginas['historico']), 'R$ 123,45')
        self.assertContains(self.client.get(self.paginas['reposicao']), 'Custo estimado')
        self.assertContains(self.client.get(self.paginas['painel']), 'Valor em estoque (custo)')
        for url in self.csvs:
            cabecalho = self.client.get(url).content.decode('utf-8-sig').splitlines()[0]
            self.assertIn('Custo', cabecalho, url)

    def test_quem_movimenta_sem_ver_custo_nao_tem_o_campo_e_nao_altera_o_custo(self):
        user = User.objects.create_user('caixa', password='senha-forte-123')
        user.user_permissions.set(Permission.objects.filter(
            content_type__app_label='estoque',
            codename__in=['view_produto', 'view_movimentacao', 'add_movimentacao'],
        ))
        self.client.force_login(user)
        form = self.client.get(reverse('estoque:movimentacao_create')).content.decode()
        self.assertNotIn('custo_unitario', form)
        antes = Produto.objects.get(pk=self.produto.pk).custo
        response = self.client.post(reverse('estoque:movimentacao_create'), {
            'produto': self.produto.pk, 'tipo': 'ENTRADA', 'quantidade': '1', 'custo_unitario': '1',
        })
        self.assertEqual(response.status_code, 302)
        produto = Produto.objects.get(pk=self.produto.pk)
        self.assertEqual(produto.custo, antes)
        self.assertEqual(produto.estoque, 7)
        self.assertIsNone(produto.movimentacoes.first().custo_unitario)

    def test_permissao_dos_grupos(self):
        self.assertTrue(Group.objects.get(name='Estoquista').permissions.filter(codename='ver_preco_custo').exists())
        self.assertFalse(Group.objects.get(name='Consulta').permissions.filter(codename='ver_preco_custo').exists())
