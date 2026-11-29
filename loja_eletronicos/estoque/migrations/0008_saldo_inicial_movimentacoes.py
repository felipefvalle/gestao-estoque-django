from django.db import migrations


def criar_saldo_inicial(apps, schema_editor):
    """Cria um registro no histórico para o saldo que já existia antes das movimentações.

    Assim a soma do histórico de cada produto bate com o saldo atual.
    """
    Produto = apps.get_model('estoque', 'Produto')
    Movimentacao = apps.get_model('estoque', 'Movimentacao')
    Movimentacao.objects.bulk_create([
        Movimentacao(
            produto=produto,
            tipo='AJUSTE',
            quantidade=produto.estoque,
            saldo_anterior=0,
            saldo_posterior=produto.estoque,
            motivo='Saldo inicial (importado na criação do histórico)',
        )
        for produto in Produto.objects.filter(estoque__gt=0)
    ])


def remover_saldo_inicial(apps, schema_editor):
    Movimentacao = apps.get_model('estoque', 'Movimentacao')
    Movimentacao.objects.filter(motivo='Saldo inicial (importado na criação do histórico)').delete()


class Migration(migrations.Migration):

    dependencies = [
        ('estoque', '0007_movimentacao'),
    ]

    operations = [
        migrations.RunPython(criar_saldo_inicial, remover_saldo_inicial),
    ]
