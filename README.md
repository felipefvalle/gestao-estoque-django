# Loja de Eletrônicos: Controle de Estoque

Sistema web interno (Django) para gestão de estoque de uma loja de eletrônicos.
Não é um e-commerce: serve para a equipe cadastrar produtos, registrar entradas,
saídas e ajustes, acompanhar o saldo e saber o que precisa ser reposto.

## O que o sistema faz

- **Produtos** com SKU único, código de barras (EAN) opcional, preço de venda,
  preço de custo (opcional, mostra a margem em R$ e %), categoria,
  tags, imagem e **estoque mínimo**. Visualização em cards ou em lista, com busca
  por nome/SKU/código de barras, filtros por categoria e "só em alerta", e
  ordenação clicando no cabeçalho da tabela (produto, categoria, preço, saldo, mínimo).
- **Movimentações de estoque** (entrada, saída e ajuste de inventário):
  - o saldo **só muda por movimentação** (o formulário do produto não altera o saldo);
  - **o saldo nunca fica negativo**: saída maior que o saldo é recusada;
  - **toda alteração gera histórico** com saldo anterior/posterior, usuário,
    fornecedor e custo unitário (nas entradas), motivo e data/hora; o histórico não pode ser editado
    nem apagado, e produtos com histórico não podem ser excluídos;
  - **alteração atômica e segura contra concorrência**: transação + bloqueio da
    linha do produto (veja [Regras de estoque](#regras-de-estoque));
  - **custo médio ponderado**: uma entrada com custo unitário atualiza o preço de
    custo do produto (veja [Regras de estoque](#regras-de-estoque)).
- **Alerta de estoque mínimo**: o painel inicial mostra indicadores (incluindo o
  valor em estoque), os produtos em alerta e as últimas movimentações; cards e
  tabela destacam produtos em alerta.
- **Valor em estoque**: o valor a preço de custo só é destacado quando os produtos
  com custo cobrem pelo menos 90% do valor do estoque (a preço de venda). Abaixo
  disso, o destaque é o valor de venda, e o custo aparece como "parcial", junto com
  o aviso de quantos produtos estão sem custo.
- **Reposição**: página com os produtos disponíveis em alerta, agrupados pelo
  fornecedor principal, com a quantidade sugerida (o que falta para chegar ao dobro
  do estoque mínimo). Pode ser exportada como pedido em CSV.
- **Fornecedores** (CNPJ opcional): cada produto pode ter um fornecedor principal,
  que já vem selecionado ao registrar uma entrada.
- **Relatório de saídas** por período (padrão: últimos 30 dias) e categoria: o
  que mais saiu, média por dia e **cobertura** (quantos dias o saldo atual dura
  nesse ritmo), para ajudar a definir o estoque mínimo. Exporta em CSV.
- **Exportação em CSV** da lista de produtos, do histórico de movimentações e da
  reposição, respeitando os filtros da tela. O arquivo usa `;` e vírgula decimal,
  e abre direto no Excel em português.
- **Categorias** e **tags** para organizar os produtos.
- **Controle de acesso**: login obrigatório e permissões por tela. Usuários
  recém-cadastrados não têm acesso até um administrador liberar.

## Tecnologias

Python 3.12+, Django 6.1, SQLite, Bootstrap 5 (via CDN), Pillow (imagens),
django-widget-tweaks e python-dotenv.

## Estrutura

```
projeto.final/
├── requirements.txt
├── .env.example               ← modelo das variáveis de ambiente
└── loja_eletronicos/          ← pasta do manage.py
    ├── config/                ← settings, urls, wsgi/asgi
    ├── contas/                ← login, logout e cadastro de usuários
    ├── estoque/               ← app principal
    │   ├── models.py          ← Categoria, Tag, Fornecedor, Produto, Movimentacao
    │   ├── services.py        ← registrar_movimentacao(): única forma de alterar saldo
    │   ├── exportacao.py      ← geração dos arquivos CSV
    │   ├── forms.py
    │   ├── views.py / urls.py
    │   ├── templates/estoque/ ← telas (_card_produto.html, _paginacao.html etc. são parciais)
    │   ├── imagens.py / signals.py ← apaga fotos que ficam sem uso
    │   ├── management/commands/ ← popular_demo, limpar_imagens
    │   ├── tests.py           ← testes de telas, permissões e models
    │   └── tests_movimentacao.py ← testes das regras de estoque (inclui concorrência)
    ├── templates/             ← login, cadastro e página 403
    ├── static/                ← css/ (base, estoque, contas) e js/ (base, contas)
    └── media/produtos/        ← imagens dos produtos (só as de demonstração vão para o git)
```

## Como instalar

Pré-requisito: Python 3.12 ou superior.

```bash
git clone https://github.com/felipefvalle/projeto.final.git
cd projeto.final

python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# Windows (Git Bash):    source .venv/Scripts/activate
# Linux/macOS:           source .venv/bin/activate

pip install -r requirements.txt

cp .env.example .env      # no Windows (cmd): copy .env.example .env
# edite o .env e gere uma DJANGO_SECRET_KEY (comando no próprio arquivo)
```

## Como rodar

```bash
cd loja_eletronicos
python manage.py migrate            # cria/atualiza o banco SQLite
python manage.py createsuperuser    # cria o administrador
python manage.py popular_demo       # (opcional) dados de demonstração
python manage.py runserver
```

Acesse <http://127.0.0.1:8000/> e entre com o superusuário.

### Imagens dos produtos

- Upload de até 5 MB por imagem.
- Ao trocar a foto de um produto ou excluí-lo, o arquivo antigo é apagado
  automaticamente, a menos que outro produto use o mesmo arquivo ou que seja
  uma imagem de demonstração.
- Para encontrar imagens antigas sem uso: `python manage.py limpar_imagens`
  (só lista). Para apagar: `python manage.py limpar_imagens --apagar`.
O admin do Django fica em <http://127.0.0.1:8000/site-admin/>.

### Liberando acesso para novos usuários

Qualquer pessoa pode se cadastrar em `/contas/registrar/`, mas entra **sem
permissões** (vê uma página "Acesso negado"). Para liberar, o administrador vai em
**Admin > Usuários > (usuário) > Grupos** e adiciona um dos grupos criados
automaticamente:

| Grupo | O que pode fazer |
|---|---|
| **Estoquista** | Cadastrar/editar/excluir produtos, categorias, tags e fornecedores; registrar movimentações. Não altera nem apaga o histórico. |
| **Consulta** | Somente visualizar. Não vê preço de custo, margem nem valor a preço de custo (telas e CSV). |

Também é possível dar permissões individuais pelo admin.

## Como rodar os testes

```bash
cd loja_eletronicos
python manage.py test
```

São 130 testes cobrindo regras de estoque (saldo negativo, histórico, ajuste,
concorrência com várias threads), custo médio ponderado, permissões (incluindo quem
pode ver o custo), validações, telas e regressões dos
bugs corrigidos. Os testes usam um banco temporário em arquivo
(`test_db.sqlite3`, criado e apagado automaticamente) para permitir o teste de
concorrência.

## Variáveis de ambiente

Definidas no arquivo `.env` na raiz do repositório (modelo em `.env.example`) ou
diretamente no ambiente.

| Variável | Obrigatória | Padrão | Descrição |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | Sim, quando `DEBUG=False` | chave insegura só para desenvolvimento | Chave secreta do Django. Gere com `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"` |
| `DJANGO_DEBUG` | Não | `False` | `True` apenas em desenvolvimento. |
| `DJANGO_ALLOWED_HOSTS` | Sim, quando `DEBUG=False` | `localhost,127.0.0.1` | Hosts permitidos, separados por vírgula. |

> **Atenção:** a chave secreta antiga estava no código e continua no histórico do
> git. Considere-a vazada: use sempre uma chave nova no `.env`.

## Regras de estoque

Toda alteração de saldo passa por `estoque.services.registrar_movimentacao()`:

1. Abre uma transação (`transaction.atomic`).
2. Relê o produto do banco com a linha bloqueada (`select_for_update`). No SQLite,
   que não tem `SELECT ... FOR UPDATE`, o banco está configurado com
   `transaction_mode=IMMEDIATE`, que serializa as escritas.
3. Calcula o novo saldo:
   - **Entrada**: soma a quantidade.
   - **Saída**: subtrai; se faltar saldo, lança `EstoqueInsuficiente` e nada é gravado.
   - **Ajuste de inventário**: a quantidade informada é o **novo saldo contado**
     (motivo obrigatório).
4. Em entradas com custo unitário, recalcula o preço de custo pelo custo médio ponderado:
   `(saldo_anterior × custo_atual + quantidade × custo_entrada) / (saldo_anterior + quantidade)`.
   Se o produto não tinha custo ou o saldo anterior era 0, vale o custo da entrada.
   Saídas e ajustes não mudam o custo.
5. Atualiza o saldo e grava a `Movimentacao` com saldo anterior e posterior.

Além disso, o banco tem restrições `CHECK` (saldo ≥ 0, preço ≥ 0, quantidade > 0).

## Atualizando um banco antigo

As migrações cuidam dos dados existentes:
- produtos recebem SKU provisório `PRD-00001`, `PRD-00002`... (edite depois);
- preços negativos (aceitos pela versão antiga) viram 0;
- o saldo atual de cada produto é registrado no histórico como "Saldo inicial";
- `Protuto_Tag` vira `Tag`, mantendo dados e permissões.

Se o seu banco tem os apps antigos `blog`/`loja`, **antes** de atualizar o código
rode `python manage.py migrate loja zero` para remover as tabelas deles.

## Produção (observações)

O projeto roda com `runserver`, próprio para desenvolvimento. Para publicar:
`DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY` e `DJANGO_ALLOWED_HOSTS` definidos,
`python manage.py collectstatic`, um servidor WSGI (ex.: gunicorn/waitress) e um
servidor web servindo `/static/` e `/media/` (com `DEBUG=False` o Django não
serve as imagens enviadas). Rode `python manage.py check --deploy` e ative HTTPS
(`SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_SSL_REDIRECT`).
