"""Regras de negócio do estoque.

Toda alteração de saldo DEVE passar por ``registrar_movimentacao``, que:

* roda dentro de uma transação (tudo ou nada);
* bloqueia a linha do produto (``select_for_update``) enquanto calcula o
  novo saldo, evitando que duas operações simultâneas se sobrescrevam;
* nunca deixa o saldo negativo;
* grava o histórico (``Movimentacao``) com saldo anterior e posterior.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Movimentacao, Produto


class EstoqueInsuficiente(ValidationError):
    """Saída maior que o saldo disponível."""


def registrar_movimentacao(produto, tipo, quantidade, usuario=None, motivo='', fornecedor=None):
    """Registra uma movimentação e atualiza o saldo do produto.

    - ENTRADA: soma ``quantidade`` ao saldo.
    - SAIDA: subtrai ``quantidade``; falha com ``EstoqueInsuficiente`` se faltar saldo.
    - AJUSTE: ``quantidade`` é o NOVO saldo contado no inventário.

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

        Produto.objects.filter(pk=atual.pk).update(estoque=saldo_posterior, data_atualizacao=timezone.now())
        movimentacao = Movimentacao.objects.create(
            produto=atual,
            tipo=tipo,
            quantidade=quantidade,
            saldo_anterior=saldo_anterior,
            saldo_posterior=saldo_posterior,
            fornecedor=fornecedor,
            motivo=motivo,
            usuario=usuario,
        )

    produto.estoque = saldo_posterior
    return movimentacao
