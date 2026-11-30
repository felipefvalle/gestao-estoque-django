"""Exportação de listas em CSV no formato que o Excel em português abre direto.

- Separador ";" e decimais com vírgula (padrão pt-BR).
- UTF-8 com BOM, para o Excel reconhecer os acentos.
- Textos que começam com =, +, - ou @ recebem um apóstrofo na frente, para
  que o Excel não os execute como fórmula (injeção de fórmula em CSV).
"""
import csv
from datetime import datetime
from decimal import Decimal

from django.http import HttpResponse
from django.utils import timezone

INICIO_DE_FORMULA = ('=', '+', '-', '@', '\t', '\r')


def _celula(valor):
    if valor is None:
        return ''
    if isinstance(valor, bool):
        return 'Sim' if valor else 'Não'
    if isinstance(valor, Decimal):
        return f'{valor:.2f}'.replace('.', ',')
    if isinstance(valor, datetime):
        return timezone.localtime(valor).strftime('%d/%m/%Y %H:%M')
    if isinstance(valor, int):
        return str(valor)
    texto = str(valor)
    if texto.startswith(INICIO_DE_FORMULA):
        texto = "'" + texto
    return texto


def resposta_csv(nome_base, cabecalho, linhas):
    """Monta o download. `linhas` é um iterável de sequências na ordem do cabeçalho."""
    data = timezone.localdate().strftime('%Y-%m-%d')
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{nome_base}_{data}.csv"'
    response.write('﻿')
    writer = csv.writer(response, delimiter=';')
    writer.writerow(cabecalho)
    for linha in linhas:
        writer.writerow([_celula(valor) for valor in linha])
    return response
