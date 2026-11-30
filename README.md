# 📦 Loja de Eletrônicos: Controle de Estoque

Sistema web interno, feito em Django, para a equipe de uma loja de eletrônicos
controlar o estoque: cadastrar produtos, registrar entradas, saídas e ajustes,
acompanhar o saldo e saber o que precisa ser reposto.

> ℹ️ Não é um e-commerce. O sistema é de uso interno e não tem venda online.

## 📑 Sumário

- [Início rápido](#-início-rápido)
- [Funcionalidades](#-funcionalidades)
- [Tecnologias](#-tecnologias)
- [Instalação](#-instalação)
- [Como rodar](#-como-rodar)
- [Usuários e permissões](#-usuários-e-permissões)
- [Regras de estoque](#-regras-de-estoque)
- [Testes](#-testes)
- [Estrutura do projeto](#-estrutura-do-projeto)
- [Variáveis de ambiente](#-variáveis-de-ambiente)
- [Atualizando um banco antigo](#-atualizando-um-banco-antigo)
- [Produção](#-produção)

## 🚀 Início rápido

```bash
git clone https://github.com/felipefvalle/gestao-estoque-django.git
cd gestao-estoque-django
python -m venv .venv
source .venv/bin/activate          # no Windows, veja a seção Instalação
pip install -r requirements.txt
cp .env.example .env               # depois gere a DJANGO_SECRET_KEY no .env

cd loja_eletronicos
python manage.py migrate
python manage.py createsuperuser
python manage.py popular_demo      # opcional: dados de demonstração
python manage.py runserver
```

Acesse <http://127.0.0.1:8000/> e entre com o superusuário.

## ✨ Funcionalidades

### 📦 Produtos

- SKU único, código de barras (EAN) opcional, categoria, tags, imagem e
  **estoque mínimo**.
- Preço de venda e preço de custo (opcional). Com os dois preenchidos, o sistema
  mostra a **margem** em R$ e em %.
- Visualização em cards ou em lista.
- Busca por nome, SKU ou código de barras; filtros por categoria e "só em alerta";
  ordenação clicando no cabeçalho da tabela (produto, categoria, preço, saldo, mínimo).

### 🔁 Movimentações de estoque

Há três tipos: **entrada**, **saída** e **ajuste de inventário**.

- O saldo **só muda por movimentação**. O formulário do produto não altera o saldo.
- O saldo **nunca fica negativo**: uma saída maior que o saldo é recusada.
- **Toda alteração gera histórico**, com saldo anterior e posterior, usuário,
  motivo, data e hora. Nas entradas, também o fornecedor e o custo unitário.
- O histórico não pode ser editado nem apagado, e produtos com histórico não podem
  ser excluídos.
- Cada alteração é **atômica e segura contra concorrência**, e entradas com custo
  atualizam o preço de custo pelo **custo médio ponderado**. Detalhes em
  [Regras de estoque](#-regras-de-estoque).

### 📊 Painel inicial

- Indicadores: produtos cadastrados, unidades em estoque, valor em estoque,
  produtos abaixo do mínimo e sem estoque.
- Lista de produtos em alerta e últimas movimentações.
- **Valor em estoque**: o valor a preço de custo só fica em destaque quando os
  produtos com custo cobrem pelo menos 90% do valor do estoque (calculado a preço
  de venda). Abaixo disso, o destaque passa a ser o valor de venda, e o custo
  aparece como "parcial", com o aviso de quantos produtos estão sem custo.

### 🛒 Reposição

- Lista os produtos em alerta, agrupados pelo fornecedor principal.
- Sugere a quantidade a comprar: o que falta para chegar ao **dobro do estoque
  mínimo**.
- Pode ser exportada como pedido em CSV.

### 🚚 Fornecedores

- Cadastro com CNPJ opcional.
- Cada produto pode ter um fornecedor principal, que já vem selecionado ao
  registrar uma entrada.

### 📈 Relatório de saídas

- Filtros por período (padrão: últimos 30 dias) e categoria.
- Mostra o que mais saiu, a média de saídas por dia e a **cobertura**: quantos dias
  o saldo atual dura nesse ritmo. Ajuda a definir o estoque mínimo.
- Exporta em CSV.

### 📄 Exportação em CSV

- Disponível na lista de produtos, no histórico de movimentações, na reposição e
  no relatório de saídas, respeitando os filtros da tela.
- O arquivo usa `;` como separador e vírgula decimal, e abre direto no Excel em
  português.

### 🏷️ Organização e acesso

- **Categorias** e **tags** para organizar os produtos.
- Login obrigatório e permissões por tela. Usuários recém-cadastrados não têm
  acesso até um administrador liberar (veja [Usuários e permissões](#-usuários-e-permissões)).

## 🛠️ Tecnologias

| | |
|---|---|
| Linguagem | Python 3.12+ |
| Framework | Django 6.1 |
| Banco de dados | SQLite |
| Interface | Bootstrap 5 (via CDN) |
| Bibliotecas | Pillow (imagens), django-widget-tweaks, python-dotenv |

## 📥 Instalação

Pré-requisito: Python 3.12 ou superior.

```bash
git clone https://github.com/felipefvalle/gestao-estoque-django.git
cd gestao-estoque-django
python -m venv .venv
```

Ative o ambiente virtual:

| Sistema | Comando |
|---|---|
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (Git Bash) | `source .venv/Scripts/activate` |
| Linux/macOS | `source .venv/bin/activate` |

Instale as dependências e crie o arquivo de configuração:

```bash
pip install -r requirements.txt
cp .env.example .env      # no Windows (cmd): copy .env.example .env
```

Abra o `.env` e gere uma `DJANGO_SECRET_KEY`. O comando para isso está no próprio
arquivo e na seção [Variáveis de ambiente](#-variáveis-de-ambiente).

## ▶️ Como rodar

```bash
cd loja_eletronicos
python manage.py migrate            # cria ou atualiza o banco SQLite
python manage.py createsuperuser    # cria o administrador
python manage.py popular_demo       # opcional: dados de demonstração
python manage.py runserver
```

| Endereço | O que é |
|---|---|
| <http://127.0.0.1:8000/> | Sistema |
| <http://127.0.0.1:8000/site-admin/> | Admin do Django |

### 🖼️ Imagens dos produtos

- Upload de até 5 MB por imagem.
- Ao trocar a foto de um produto ou excluí-lo, o arquivo antigo é apagado
  automaticamente, a menos que outro produto use o mesmo arquivo ou que seja uma
  imagem de demonstração.
- Para listar imagens antigas sem uso: `python manage.py limpar_imagens`.
  Para apagá-las: `python manage.py limpar_imagens --apagar`.

## 🔐 Usuários e permissões

Qualquer pessoa pode se cadastrar em `/contas/registrar/`, mas entra **sem
permissões** e vê uma página de "Acesso negado". Para liberar o acesso, o
administrador vai em **Admin > Usuários > (usuário) > Grupos** e adiciona um dos
grupos criados automaticamente:

| Grupo | O que pode fazer |
|---|---|
| **Estoquista** | Cadastrar, editar e excluir produtos, categorias, tags e fornecedores; registrar movimentações. Não altera nem apaga o histórico. |
| **Consulta** | Somente visualizar. Não vê preço de custo, margem nem valor a preço de custo, nem nas telas nem nos CSVs. |

Também é possível dar permissões individuais pelo admin.

## 📐 Regras de estoque

Toda alteração de saldo passa por uma única função,
`estoque.services.registrar_movimentacao()`, que:

1. Abre uma transação (`transaction.atomic`).
2. Relê o produto do banco com a linha bloqueada (`select_for_update`). Como o
   SQLite não tem `SELECT ... FOR UPDATE`, o banco está configurado com
   `transaction_mode=IMMEDIATE`, que serializa as escritas.
3. Calcula o novo saldo:
   - **Entrada**: soma a quantidade.
   - **Saída**: subtrai a quantidade. Se faltar saldo, lança `EstoqueInsuficiente`
     e nada é gravado.
   - **Ajuste de inventário**: a quantidade informada é o **novo saldo contado**.
     O motivo é obrigatório.
4. Em entradas com custo unitário, recalcula o preço de custo pelo custo médio
   ponderado:

   ```
   novo_custo = (saldo_anterior × custo_atual + quantidade × custo_da_entrada)
                / (saldo_anterior + quantidade)
   ```

   Se o produto não tinha custo ou o saldo anterior era 0, vale o custo da entrada.
   Saídas e ajustes não mudam o custo.
5. Atualiza o saldo e grava a `Movimentacao` com o saldo anterior e o posterior.

Além disso, o banco tem restrições `CHECK`: saldo ≥ 0, preço ≥ 0 e quantidade > 0.

## 🧪 Testes

```bash
cd loja_eletronicos
python manage.py test
```

Os testes cobrem:

- regras de estoque: saldo negativo, histórico, ajuste e concorrência com várias
  threads;
- custo médio ponderado;
- permissões, incluindo quem pode ver o custo;
- validações, telas e regressões de bugs já corrigidos.

Os testes usam um banco temporário em arquivo (`test_db.sqlite3`, criado e apagado
automaticamente), necessário para o teste de concorrência.

## 🗂️ Estrutura do projeto

```
gestao-estoque-django/
├── requirements.txt
├── .env.example                  ← modelo das variáveis de ambiente
└── loja_eletronicos/             ← pasta do manage.py
    ├── config/                   ← settings, urls, wsgi/asgi
    ├── contas/                   ← login, logout e cadastro de usuários
    ├── estoque/                  ← app principal
    │   ├── models.py             ← Categoria, Tag, Fornecedor, Produto, Movimentacao
    │   ├── services.py           ← registrar_movimentacao(): única forma de alterar o saldo
    │   ├── exportacao.py         ← geração dos arquivos CSV
    │   ├── forms.py
    │   ├── views.py / urls.py
    │   ├── templates/estoque/    ← telas (arquivos com _ no início são parciais)
    │   ├── imagens.py / signals.py ← apagam fotos que ficam sem uso
    │   ├── management/commands/  ← popular_demo, limpar_imagens
    │   ├── tests.py              ← testes de telas, permissões e models
    │   └── tests_movimentacao.py ← testes das regras de estoque (inclui concorrência)
    ├── templates/                ← login, cadastro e página 403
    ├── static/                   ← css/ (base, estoque, contas) e js/ (base, contas)
    └── media/produtos/           ← imagens dos produtos (só as de demonstração vão para o git)
```

## ⚙️ Variáveis de ambiente

Ficam no arquivo `.env`, na raiz do repositório (modelo em `.env.example`), ou
diretamente no ambiente.

| Variável | Obrigatória | Padrão | Descrição |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | Sim, quando `DEBUG=False` | Chave insegura, só para desenvolvimento | Chave secreta do Django. |
| `DJANGO_DEBUG` | Não | `False` | Use `True` apenas em desenvolvimento. |
| `DJANGO_ALLOWED_HOSTS` | Sim, quando `DEBUG=False` | `localhost,127.0.0.1` | Hosts permitidos, separados por vírgula. |

Para gerar uma chave secreta:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

> [!WARNING]
> Uma chave secreta antiga ficou no código e continua no histórico do git.
> Considere-a vazada e use sempre uma chave nova no `.env`.

## 🔄 Atualizando um banco antigo

Se o seu banco tem os apps antigos `blog` e `loja`, **antes** de atualizar o
código rode:

```bash
python manage.py migrate loja zero
```

Depois, `python manage.py migrate` cuida dos dados existentes:

- produtos sem SKU recebem um provisório (`PRD-00001`, `PRD-00002`...), que pode
  ser editado depois;
- preços negativos, aceitos pela versão antiga, viram 0;
- o saldo atual de cada produto é registrado no histórico como "Saldo inicial";
- `Protuto_Tag` vira `Tag`, mantendo dados e permissões.

## 🌐 Produção

O projeto roda com `runserver`, que serve apenas para desenvolvimento. Para
publicar:

1. Defina `DJANGO_DEBUG=False`, `DJANGO_SECRET_KEY` e `DJANGO_ALLOWED_HOSTS`.
2. Rode `python manage.py collectstatic`.
3. Use um servidor WSGI (por exemplo, gunicorn ou waitress).
4. Configure um servidor web para servir `/static/` e `/media/`. Com `DEBUG=False`,
   o Django não serve as imagens enviadas.
5. Rode `python manage.py check --deploy` e ative HTTPS (`SESSION_COOKIE_SECURE`,
   `CSRF_COOKIE_SECURE`, `SECURE_SSL_REDIRECT`).

## 👤 Autor

Felipe Valle: [github.com/felipefvalle](https://github.com/felipefvalle)
