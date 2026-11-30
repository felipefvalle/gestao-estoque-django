"""Regras de negócio do estoque.

Toda alteração de saldo DEVE passar por ``registrar_movimentacao``, que:

* roda dentro de uma transação (tudo ou nada);
* bloqueia a linha do produto (``select_for_update``) enquanto calcula o
  novo saldo, evitando que duas operações simultâneas se sobrescrevam;
* nunca deixa o saldo negativo;
* grava o histórico (``Movimentacao``) com saldo anterior e posterior;
* em entradas com custo unitário, atualiza o preço de custo do produto
  pelo custo médio ponderado (``custo_medio_ponderado``).
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Movimentacao, Produto


class EstoqueInsuficiente(ValidationError):
    """Saída maior que o saldo disponível."""


def custo_medio_ponderado(saldo_anterior, custo_atual, quantidade, custo_entrada):
    """Novo custo do produto depois de uma entrada.

        novo = (saldo_anterior × custo_atual + quantidade × custo_entrada) / (saldo_anterior + quantidade)

    Se o produto ainda não tinha custo (0) ou o saldo anterior era 0, o custo
    atual não representa nada em estoque: vale o custo da entrada.
    Arredonda para centavos.
    """
    if not custo_atual or not saldo_anterior:
        novo = Decimal(custo_entrada)
    else:
        novo = (saldo_anterior * Decimal(custo_atual) + quantidade * Decimal(custo_entrada)) / (saldo_anterior + quantidade)
    return novo.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def registrar_movimentacao(produto, tipo, quantidade, usuario=None, motivo='', fornecedor=None, custo_unitario=None):
    """Registra uma movimentação e atualiza o saldo do produto.

    - ENTRADA: soma ``quantidade`` ao saldo.
    - SAIDA: subtrai ``quantidade``; falha com ``EstoqueInsuficiente`` se faltar saldo.
    - AJUSTE: ``quantidade`` é o NOVO saldo contado no inventário.
    - ``custo_unitario`` (opcional, só em ENTRADA): atualiza o custo médio do produto.
      Saídas e ajustes nunca mudam o custo.

    Retorna a ``Movimentacao`` criada. O objeto ``produto`` recebido também
    tem o campo ``estoque`` atualizado.
    """
    if tipo not in dict(Movimentacao.TIPOS):
        raise ValidationError(f'Tipo de movimentação inválido: {tipo}.')
    try:
        quantidade = int(quantidade)
    except (TypeError, ValueError):
        raise ValidationError('Informe uma quantidade válida.')
    if quantidade < 0 or (quantidade == 0 and tipo != Movimentacao.AJUSTE):
        raise ValidationError('A quantidade deve ser maior que zero.')
    if fornecedor is not None and tipo != Movimentacao.ENTRADA:
        raise ValidationError('Fornecedor só pode ser informado em entradas.')
    if custo_unitario is not None:
        if tipo != Movimentacao.ENTRADA:
            raise ValidationError('Custo unitário só pode ser informado em entradas.')
        try:
            custo_unitario = Decimal(custo_unitario)
        except (InvalidOperation, TypeError, ValueError):
            raise ValidationError('Informe um custo unitário válido.')
        if custo_unitario <= 0:
            raise ValidationError('O custo unitário deve ser maior que zero.')

    with transaction.atomic():
        # Relê o produto do banco com a linha bloqueada: o valor em memória
        # pode estar desatualizado se outra pessoa movimentou ao mesmo tempo.
        atual = Produto.objects.select_for_update().get(pk=produto.pk)
        saldo_anterior = atual.estoque

        if tipo == Movimentacao.ENTRADA:
            saldo_posterior = saldo_anterior + quantidade
        elif tipo == Movimentacao.SAIDA:
            if quantidade > saldo_anterior:
                raise EstoqueInsuficiente(
                    f'Estoque insuficiente para "{atual.nome}": saldo atual {saldo_anterior}, '
                    f'saída solicitada {quantidade}.'
                )
            saldo_posterior = saldo_anterior - quantidade
        else:  # AJUSTE
            saldo_posterior = quantidade
            quantidade = abs(saldo_posterior - saldo_anterior)
            if quantidade == 0:
                raise ValidationError(f'O saldo de "{atual.nome}" já é {saldo_anterior}; nada a ajustar.')

        campos = {'estoque': saldo_posterior, 'data_atualizacao': timezone.now()}
        if custo_unitario is not None:
            campos['custo'] = custo_medio_ponderado(saldo_anterior, atual.custo, quantidade, custo_unitario)
        Produto.objects.filter(pk=atual.pk).update(**campos)
        movimentacao = Movimentacao.objects.create(
            produto=atual,
            tipo=tipo,
            quantidade=quantidade,
            saldo_anterior=saldo_anterior,
            saldo_posterior=saldo_posterior,
            fornecedor=fornecedor,
            custo_unitario=custo_unitario,
            motivo=motivo,
            usuario=usuario,
        )

    produto.estoque = saldo_posterior
    if 'custo' in campos:
        produto.custo = campos['custo']
    return movimentacao
