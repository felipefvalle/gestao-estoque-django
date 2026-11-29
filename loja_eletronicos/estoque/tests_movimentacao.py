import threading

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.db.models.deletion import ProtectedError

from .models import Fornecedor, Movimentacao, Produto
from .services import EstoqueInsuficiente, registrar_movimentacao


class RegistrarMovimentacaoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('operador')
        self.produto = Produto.objects.create(sku='MOU-1', nome='Mouse')

    def test_entrada_soma_saldo_e_gera_historico(self):
        mov = registrar_movimentacao(self.produto, Movimentacao.ENTRADA, 10, usuario=self.user, motivo='NF 123')
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, 10)
        self.assertEqual((mov.saldo_anterior, mov.saldo_posterior, mov.quantidade), (0, 10, 10))
        self.assertEqual(mov.usuario, self.user)
        self.assertEqual(self.produto.movimentacoes.count(), 1)

    def test_saida_subtrai_saldo(self):
        registrar_movimentacao(self.produto, Movimentacao.ENTRADA, 10)
        mov = registrar_movimentacao(self.produto, Movimentacao.SAIDA, 4)
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, 6)
        self.assertEqual(mov.variacao, -4)

    def test_saida_maior_que_saldo_e_recusada_sem_alterar_nada(self):
        registrar_movimentacao(self.produto, Movimentacao.ENTRADA, 3)
        with self.assertRaises(EstoqueInsuficiente):
            registrar_movimentacao(self.produto, Movimentacao.SAIDA, 4)
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, 3)
        self.assertEqual(self.produto.movimentacoes.count(), 1)

    def test_saida_usa_saldo_do_banco_e_nao_o_objeto_desatualizado(self):
        registrar_movimentacao(self.produto, Movimentacao.ENTRADA, 10)
        copia_a = Produto.objects.get(pk=self.produto.pk)
        copia_b = Produto.objects.get(pk=self.produto.pk)  # ambas "veem" saldo 10
        registrar_movimentacao(copia_a, Movimentacao.SAIDA, 6)
        with self.assertRaises(EstoqueInsuficiente):
            registrar_movimentacao(copia_b, Movimentacao.SAIDA, 6)
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, 4)

    def test_ajuste_define_novo_saldo(self):
        registrar_movimentacao(self.produto, Movimentacao.ENTRADA, 10)
        mov = registrar_movimentacao(self.produto, Movimentacao.AJUSTE, 7, motivo='Inventário')
        self.produto.refresh_from_db()
        self.assertEqual(self.produto.estoque, 7)
        self.assertEqual((mov.quantidade, mov.variacao), (3, -3))

    def test_ajuste_para_o_mesmo_saldo_e_recusado(self):
        with self.assertRaises(ValidationError):
            registrar_movimentacao(self.produto, Movimentacao.AJUSTE, 0)

    def test_quantidade_zero_ou_negativa_e_recusada(self):
        for qtd in (0, -1, 'abc', None):
            with self.subTest(qtd=qtd), self.assertRaises(ValidationError):
                registrar_movimentacao(self.produto, Movimentacao.ENTRADA, qtd)
        self.assertFalse(Movimentacao.objects.exists())

    def test_fornecedor_somente_em_entrada(self):
        fornecedor = Fornecedor.objects.create(nome='Distribuidora X')
        registrar_movimentacao(self.produto, Movimentacao.ENTRADA, 5, fornecedor=fornecedor)
        with self.assertRaises(ValidationError):
            registrar_movimentacao(self.produto, Movimentacao.SAIDA, 1, fornecedor=fornecedor)

    def test_historico_bate_com_saldo(self):
        registrar_movimentacao(self.produto, Movimentacao.ENTRADA, 10)
        registrar_movimentacao(self.produto, Movimentacao.SAIDA, 3)
        registrar_movimentacao(self.produto, Movimentacao.AJUSTE, 9)
        self.produto.refresh_from_db()
        soma = sum(m.variacao for m in self.produto.movimentacoes.all())
        self.assertEqual(soma, self.produto.estoque)

    def test_produto_com_historico_nao_pode_ser_excluido(self):
        registrar_movimentacao(self.produto, Movimentacao.ENTRADA, 1)
        with self.assertRaises(ProtectedError):
            self.produto.delete()


class ConcorrenciaTests(TransactionTestCase):
    """Várias saídas simultâneas não podem deixar o saldo negativo nem perder atualizações."""

    def test_saidas_simultaneas(self):
        if connection.vendor == 'sqlite' and connection.is_in_memory_db():
            self.skipTest('Banco SQLite em memória não permite conexões paralelas.')
        produto = Produto.objects.create(sku='CONC-1', nome='Fone')
        registrar_movimentacao(produto, Movimentacao.ENTRADA, 5)

        resultados = []
        barreira = threading.Barrier(8)

        def tentar_saida():
            try:
                barreira.wait()
                registrar_movimentacao(Produto.objects.get(pk=produto.pk), Movimentacao.SAIDA, 1)
                resultados.append('ok')
            except EstoqueInsuficiente:
                resultados.append('sem saldo')
            finally:
                connections.close_all()

        threads = [threading.Thread(target=tentar_saida) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        produto.refresh_from_db()
        self.assertEqual(resultados.count('ok'), 5)
        self.assertEqual(resultados.count('sem saldo'), 3)
        self.assertEqual(produto.estoque, 0)
        self.assertEqual(produto.movimentacoes.filter(tipo=Movimentacao.SAIDA).count(), 5)
