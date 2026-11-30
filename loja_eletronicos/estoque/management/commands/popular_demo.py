"""Cria dados de demonstração: categorias, tags, um fornecedor, produtos e movimentações.

Uso:  python manage.py popular_demo
É seguro rodar mais de uma vez: itens já existentes (mesmo SKU/nome) são mantidos;
em produtos de demonstração que ainda estão sem custo, só o preço de custo é preenchido.
As imagens usadas já estão em media/produtos/.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from estoque.models import Categoria, Fornecedor, Movimentacao, Produto, Tag
from estoque.services import registrar_movimentacao

PRODUTOS = [
    # sku, nome, categoria, preço, custo (60% a 80% do preço), imagem, saldo, mínimo, tags
    ('NOTE-ASUS-001', 'Notebook ASUS Vivobook 15', 'Notebooks', '3299.90', '2570.00', 'produtos/asus.jpg', 12, 3, ['Promoção']),
    ('NOTE-ASUS-002', 'Notebook ASUS TUF Gaming F15 Intel Core i7 16GB 512GB SSD RTX 4050', 'Notebooks', '6499.00', '5190.00',
     'produtos/asus2.jpg', 2, 3, ['Gamer']),
    ('NOTE-ACER-001', 'Notebook Gamer Acer Nitro V15 i7 13620H 8GB 512GB SSD RTX 3050', 'Notebooks', '5199.00', '4050.00',
     'produtos/notebook_gamer_acer_nitro_v15_i7_13620h_8gb_512gb_ssd_rtx_3050_linux_tela_15_6_tyo4pLV.jpeg',
     6, 2, ['Gamer']),
    ('CEL-MOTO-G15', 'Motorola Moto G15', 'Smartphones', '899.00', '649.00', 'produtos/g15.jpg', 0, 2, []),
    ('CEL-IPH-16', 'iPhone 16 128GB', 'Smartphones', '6999.00', '5320.00', 'produtos/iphone16.webp', 8, 4, ['Apple']),
    ('CEL-IPH-17', 'iPhone 17 Pro Max 256GB', 'Smartphones', '10999.00', '8450.00', 'produtos/iphone17.jpg', 3, 2,
     ['Apple', 'Lançamento']),
    ('PER-MOU-001', 'Mouse sem fio', 'Periféricos', '89.90', '55.90', 'produtos/mouse001.jpg', 40, 10, []),
    ('AUD-FONE-001', 'Fone de ouvido Bluetooth com cancelamento de ruído', 'Áudio', '399.00', '259.00', 'produtos/fone1.jpg',
     15, 5, ['Promoção']),
    ('ACE-PEN-064', 'Pendrive 64GB', 'Acessórios', '49.90', '31.50', 'produtos/pendrive001.jpeg', 4, 10, []),
    ('GAM-CAD-001', 'Cadeira Gamer Reclinável', 'Games', '1199.00', '815.00', 'produtos/cadeira.jpg', 5, 1, ['Gamer']),
    ('GAM-VOL-001', 'Volante com pedais e câmbio', 'Games', '1899.00', '1365.00', 'produtos/volante.jpg', 1, 1, ['Gamer']),
    ('ACE-CAB-HDMI', 'Cabo HDMI 2m', 'Acessórios', '29.90', '18.50', '', 25, 5, []),
]


class Command(BaseCommand):
    help = 'Cria dados de demonstração (produtos, categorias, tags, fornecedor e movimentações).'

    @transaction.atomic
    def handle(self, *args, **options):
        fornecedor, _ = Fornecedor.objects.get_or_create(
            nome='Distribuidora Exemplo', defaults={'contato': 'Comercial', 'telefone': '(11) 4000-0000'},
        )
        criados = custos_preenchidos = 0
        for sku, nome, categoria, preco, custo, imagem, saldo, minimo, tags in PRODUTOS:
            produto, criado = Produto.objects.get_or_create(sku=sku, defaults={
                'nome': nome,
                'categoria': Categoria.objects.get_or_create(identificacao=categoria)[0],
                'fornecedor': fornecedor,
                'preco': Decimal(preco),
                # Sem saldo não há entrada para trazer o custo; nos demais ele vem da entrada abaixo.
                'custo': Decimal('0') if saldo else Decimal(custo),
                'imagem': imagem or None,
                'estoque_minimo': minimo,
                'descricao': f'{nome} (produto de demonstração).',
            })
            if not criado:
                # Não sobrescreve um custo já informado, nem cria movimentações de novo.
                custos_preenchidos += Produto.objects.filter(pk=produto.pk, custo=0).update(custo=Decimal(custo))
                continue
            criados += 1
            produto.tag.set([Tag.objects.get_or_create(identificacao=t)[0] for t in tags])
            if saldo:
                registrar_movimentacao(produto, Movimentacao.ENTRADA, saldo + 2, fornecedor=fornecedor,
                                       custo_unitario=Decimal(custo), motivo='NF 1001 (demonstração)')
                registrar_movimentacao(produto, Movimentacao.SAIDA, 2, motivo='Venda balcão (demonstração)')
        self.stdout.write(self.style.SUCCESS(
            f'{criados} produto(s) de demonstração criados, {custos_preenchidos} com o custo preenchido agora '
            f'({Produto.objects.count()} no total).'
        ))
