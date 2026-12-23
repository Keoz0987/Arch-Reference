# Arch Reference

Aplicativo de pesquisa técnica para Linux, com interface PySide6 e núcleo
Python puro. Ele responde a duas perguntas:

1. Qual ferramenta/pacote resolve esta necessidade?
2. Como solucionar este problema? (documentação oficial e wikis da distro)

A distribuição-alvo é escolhida na interface. O aplicativo pode rodar no
Bazzite (imagem imutável) e pesquisar para Arch Linux, Fedora, Debian, Ubuntu,
Linux Mint, openSUSE ou Bazzite — sem confundir o sistema hospedeiro com o
sistema pesquisado.

> O aplicativo não instala nada, não executa comandos e não altera o sistema.
> Ele apenas consulta fontes reais, mostra a proveniência dos dados e oferece
> comandos para cópia, destinados à distribuição-alvo escolhida.

Hospedeiro ≠ alvo

São dois conceitos separados em todo o código:

- hospedeiro: onde a janela está rodando (detectado por `/etc/os-release`;
  dentro do Flatpak, por `/run/host/os-release`). Serve apenas para o aviso do
  cabeçalho.
- alvo: a distribuição escolhida no seletor. Define pacotes, nomes,
  comandos, avisos e documentação.

Rodar no Bazzite pesquisando para Arch não produz comandos `rpm-ostree`; rodar
para Fedora não exibe pacotes Arch ou da AUR como se fossem Fedora. A AUR é
tratada como exclusiva do Arch.

## Distribuições suportadas

| Alvo | Gerenciador | Documentação | Observações |
| --- | --- | --- | --- |
| Arch Linux | `pacman` (+ AUR) | ArchWiki | multilib e AUR separados |
| Fedora Linux | `dnf` | Fedora Wiki | RPM Fusion para Steam/codecs |
| Debian | `apt` | Debian Wiki (MoinMoin) | estável; versões podem ser antigas |
| Ubuntu | `apt` | Ubuntu Wiki | universe/multiverse |
| Linux Mint | `apt` | Ubuntu Wiki | base Ubuntu; nomes seguem o apt |
| openSUSE | `zypper` | openSUSE Wiki | Packman complementa codecs |
| Bazzite | `rpm-ostree` | Fedora Wiki | imagem imutável; camadas exigem reinício |

A lista não é fechada. O registro fica em
`src/arch_reference/distros/registry.py`; adicionar uma distro é adicionar um
objeto de dados, sem espalhar `if distro == ...` pelo motor de busca.

## Fontes consultadas

| Fonte | Uso | Cache |
| --- | --- | --- |
| `archlinux.org/packages/search/json` | descoberta de projetos e pacotes oficiais Arch | 6 h |
| `aur.archlinux.org/rpc/v5` | pacotes AUR (somente alvo Arch) | 6 h |
| `repology.org/api/v1` | tradução de nomes/versões para outras distros | 12 h |
| Wikis (MediaWiki/MoinMoin) | documentação da distro-alvo | 12 h / 7 dias |
| `diolinux.com.br/wp-json` | artigos e tutoriais em português | 6 h |
| Catálogo YAML local | resumo em PT-BR, site oficial e desempate | local |

O Repology é usado como índice uniforme de várias distribuições. Ele não
substitui as APIs oficiais do Arch, que continuam fornecendo dependências,
votos da AUR e dados mais ricos. Para distros que não o Arch, o Repology não
fornece dependências; o app simplesmente não inventa essa informação.

## Prioridade de apresentação

A ordem é uma decisão de produto, aplicada depois do filtro de relevância:

1. documentação oficial do projeto (site oficial catalogado);
2. exemplo de instalação (comando gerado para o alvo, apenas para cópia);
3. conteúdo Diolinux (artigos, tutoriais e vídeos educativos em português);
4. demais fontes técnicas (wiki da distro, catálogo, comparações, AUR).

Prioridade não força resultados: um artigo da Diolinux só aparece se tiver
relação real com a consulta. Cada item mostra a fonte, o link direto e a data da
consulta; dados antigos de cache são marcados como offline.

## Como a busca funciona

1. `search/planner.py` normaliza a consulta, traduz termos PT↔EN pelo léxico e
   detecta a intenção (`tools` ou `problems`).
2. Descoberta: o motor consulta o índice do Arch e a AUR para descobrir
   quais projetos respondem à necessidade. O catálogo curado participa do
   ranking. Nada disso é exibido como pacote da distro-alvo.
3. Tradução: para o alvo escolhido, cada projeto é resolvido no Repology.
   Nomes previsíveis são tentados (`lib32-mangohud` → `mangohud`,
   `heroic-games-launcher-bin` → `heroic-games-launcher`) e renomeações
   conhecidas são explícitas (`docker` → `docker.io`). Não há busca aproximada,
   para evitar mapear um pacote para o projeto errado.
4. Documentação da wiki-alvo, Diolinux e trechos de página rodam em paralelo.
5. Resultados são deduplicados, ranqueados localmente (BM25 + cobertura +
   sinais de origem) e ordenados pela hierarquia de fontes.

### Concorrência

A busca usa um pool global e limitado (`concurrency.SearchExecutor`), com
tarefas planas: uma por termo de pacote, uma por consulta de wiki, uma por
artigo Diolinux e uma por projeto no Repology. Não há pools aninhados no mesmo
executor — isso poderia esgotar as threads e travar a busca.

Cada tarefa é envolvida por um guardião: uma exceção vira um aviso e as demais
fontes continuam. A interface roda a busca inteira em uma worker thread do Qt,
mantendo a janela responsiva. O `HttpClient` tem cache SQLite, limite de taxa e
fallback offline; o Repology usa um intervalo maior entre requisições.

Como o Repology é uma fonte complementar, ele tem timeout menor e um
disjuntor por host: depois de uma falha de rede, novas consultas àquele host
falham rápido por alguns minutos, usando cache quando disponível. Sem isso, uma
API fora do ar poderia segurar a busca inteira por dezenas de segundos. Outras
fontes não são afetadas.

## Requisitos

- Python 3.11 ou superior (testado com 3.14).
- Acesso à internet na primeira consulta.
- PySide6-Essentials para a interface.

No Bazzite, use um ambiente virtual ou o Flatpak. Se o Python do sistema não
permitir `venv`, use um Distrobox com imagem Arch/Fedora.

## Instalação e execução

```bash
cd arch-reference
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[gui]'
arch-reference-gui
```

Ou de forma automatizada:

```bash
./scripts/dev.sh
```

Pesquisa pelo terminal (depuração):

```bash
python scripts/search.py --distro fedora "monitorar fps nos jogos"
```

## Flatpak (recomendado no Bazzite)

O app é empacotado como Flatpak e não depende do Python do sistema imutável. O
sandbox usa `org.freedesktop.Platform//26.08` e permissões mínimas: rede,
Wayland/X11, portal do desktop e `dri`.

```bash
# uma vez
flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install flathub org.freedesktop.Sdk//26.08 org.flatpak.Builder

# compilar, instalar e abrir
./flatpak/build.sh
```

Bundle portátil:

```bash
./flatpak/build.sh --bundle
flatpak install --user ./arch-reference.flatpak
```

Se o app estiver instalado mas não aparecer no menu do GNOME, veja a nota em
`flatpak/README.md` sobre não usar `--install` dentro do `org.flatpak.Builder`.

O manifesto fica em `flatpak/io.github.archreference.ArchReference.yaml`;
detalhes de permissões e build manual estão em `flatpak/README.md`. O cache fica
em `~/.var/app/io.github.archreference.ArchReference/cache/arch-reference/`.

## Como usar

Digite uma necessidade em português ou o nome de uma ferramenta:

- `jogos`
- `monitorar fps nos jogos`
- `meu jogo não abre no gamescope`
- `monitorar temperatura da gpu`
- `capturar tela`
- `docker`
- `btop`

A busca decide entre:

- Ferramentas: necessidade ou nome de ferramenta;
- Problemas técnicos: sinais como “não abre”, “erro”, “tela preta”,
  “not working”.

### Interface

- Seletor de distribuição-alvo no cabeçalho (a escolha é lembrada).
- Árvore à esquerda: Ferramentas, Conteúdo Diolinux e Documentação.
- Painel à direita: resumo, documentação oficial, comandos, pacotes da distro,
  comparação entre distribuições, artigos e fontes técnicas.
- Copiar comando: copia o comando destinado ao alvo. Nada é executado.
- Abrir documentação / Abrir fonte: abre a página no navegador.
- `Ctrl+L`: volta para a barra de pesquisa.

## Ranking

O ranking é local e explicável, sem modelo generativo:

1. normalização (minúsculas, acentos, singular);
2. léxico PT↔EN e expansão por intenção (`data/lexicon.yaml`);
3. consulta separada por termo nas APIs (as APIs usam AND e ordem alfabética);
4. tradução dos projetos para o alvo via Repology;
5. união/deduplicação (oficial > terceiros > AUR, quando aplicável);
6. BM25 + cobertura + sinais de origem (oficial, AUR, catálogo, site oficial);
7. filtro de relevância de títulos para documentação e Diolinux;
8. ordenação final pela prioridade de fonte.

Cada resultado mostra os termos que casaram e a fonte consultada.

## Catálogo curado

O catálogo fica em:

```text
src/arch_reference/data/catalog/arch/tools/*.yaml
```

Cada entrada descreve nome, categoria, resumo em português, tags, pacotes,
papéis (essencial/recomendado/opcional), observações, documentação e `homepage`
(site oficial). O catálogo melhora apresentação e desempate, mas não é
obrigatório: a busca dinâmica funciona sem ele.

Para validar pacotes, páginas e sites oficiais:

```bash
python scripts/validate_catalog.py
```

O script requer rede e confere o repositório declarado, a AUR e as URLs.

## Estrutura do projeto

```text
arch-reference/
├── pyproject.toml
├── LICENSE
├── flatpak/                   # manifesto, metainfo, ícone e build.sh
├── scripts/
│   ├── dev.sh                 # cria venv e abre a GUI
│   ├── search.py              # depuração da busca (--distro)
│   ├── flatpak_smoke.py       # valida o app dentro do sandbox
│   └── validate_catalog.py    # valida catálogo contra as fontes
├── src/arch_reference/
│   ├── arch/                  # APIs e comandos específicos do Arch
│   ├── distros/               # registro declarativo das distros-alvo
│   │   ├── base.py            # Distro, RepoRule, DocsSpec, comandos
│   │   └── registry.py        # definições de Arch, Fedora, Debian...
│   ├── sources/               # fontes independentes
│   │   ├── repology.py        # pacotes por distro + comparações
│   │   ├── mediawiki.py       # cliente de wiki MediaWiki
│   │   ├── moinmoin.py        # busca HTML do Debian Wiki
│   │   ├── diolinux.py        # WordPress REST da Diolinux
│   │   ├── docs.py            # fábrica de clientes por distro
│   │   └── priority.py        # hierarquia de fontes
│   ├── search/                # normalização, plano, BM25, rankings, motor
│   ├── gui/                   # PySide6
│   ├── data/                  # léxico e catálogo YAML
│   ├── concurrency.py         # pool limitado + isolamento de falhas
│   ├── http.py                # HTTP + cache + throttle + fallback
│   ├── host.py                # detecção do hospedeiro (apenas aviso)
│   └── models.py              # modelos de domínio
└── tests/                     # testes offline, com fontes falsas
```

## Adicionar uma distribuição

1. Abra `src/arch_reference/distros/registry.py`.
2. Crie um `Distro` com:
   - `id`, `name`, `family`;
   - `package_manager` e `install_command` (texto com `{packages}`);
   - `repos`: prefixos do Repology que pertencem à distro (`official` ou não);
   - `preferred_repos`: releases atuais, da mais nova para a mais antiga;
   - `docs`: `DocsSpec` com `mediawiki` (API) ou `moinmoin` (site);
   - `package_url`/`package_search` para links de verificação;
   - `notes` e, se for imagem imutável, `immutable=True`.
3. Inclua o objeto em `_ALL`.
4. Adicione um teste em `tests/test_distros.py` (comando e classificação AUR).
5. Se o Repology usar nomes de repositório diferentes, ajuste os prefixos e
   `preferred_repos`.

Nenhuma mudança no motor de busca é necessária.

## Adicionar uma fonte

1. Crie um cliente em `src/arch_reference/sources/` com um método que devolva
   dados ou `(itens, aviso)`.
2. Não levante exceções esperadas: o executor já converte falhas em avisos, mas
   um aviso específico é mais útil.
3. Exponha uma função de ranking/filtro local quando a API puder devolver
   resultados vagos (como o WordPress da Diolinux).
4. Registre a tarefa em `SearchService._discovery_jobs` ou
   `_lookup_projects`, conforme a etapa.
5. Inclua um teste offline com `FakeHttp`.
6. Se a fonte tiver prioridade própria, atualize `sources/priority.py` e
   documente a decisão.

## Testes

Os testes não acessam a rede: usam respostas falsas para APIs, Repology, wikis
e Diolinux.

```bash
pytest
ruff check src tests scripts
```

Cobrem normalização, léxico, planejamento, BM25, ranking, cache, wikitext,
catálogo, comandos Arch, registro de distros, tradução Repology, seleção de
projetos, Diolinux, MoinMoin, prioridade, disjuntor HTTP e isolamento de falhas.

## Limitações conhecidas

- A primeira busca pode demorar alguns segundos; as seguintes usam cache.
- O modo offline é limitado ao que já foi consultado antes.
- O Repology não cobre todos os projetos nem todas as releases. Quando um
  projeto não é encontrado, ferramentas do catálogo continuam visíveis com um
  link para a busca oficial de pacotes; resultados não curados são descartados
  em vez de exibir um pacote de outra distro.
- Entradas marcadas pelo Repology como `untrusted` ou `incorrect` não geram
  comandos: o vínculo entre projeto e pacote pode estar errado (por exemplo,
  um jogo chamado `tesseract` confundido com o OCR).
- Se o pacote principal de uma ferramenta não for traduzido, o comando de
  instalação é omitido. Mostrar só os pacotes secundários sugeriria uma
  instalação incompleta; nesse caso a interface oferece a busca oficial.
- Para distros que não o Arch, dependências detalhadas não são exibidas porque
  o Repology não as fornece.
- `preferred_repos` precisa ser atualizado quando uma distro lança uma release
  nova (Fedora, Debian, Ubuntu). A ordem evita mostrar testing/rawhide como se
  fosse estável.
- A AUR pode devolver muitos pacotes; o app limita e prioriza resultados
  oficiais e curados. Variantes do mesmo projeto (`-bin`, `-git`, `-appimage`)
  conflitam entre si: o comando mostra só uma e lista as demais como
  alternativas.
- A validação visual final deve ser feita no Bazzite; o desenvolvimento pode
  usar `QT_QPA_PLATFORM=offscreen` para testes sem tela.

## Privacidade e segurança

O app não envia telemetria e não inclui dados do hospedeiro nas consultas. As
requisições vão para `archlinux.org`, `aur.archlinux.org`, `repology.org`,
wikis das distros e `diolinux.com.br`, com um `User-Agent` identificando a
ferramenta. Comandos são apenas texto copiável; o app não abre shell, não usa
`sudo` e não executa `pacman`, `dnf`, `apt`, `zypper` ou `rpm-ostree`.

## Licença

Copyright (C) 2026 Kenny Veloso dos Santos

Este projeto está licenciado sob a GNU Affero General Public License v3.0
ou posterior. Veja o arquivo LICENSE para mais detalhes.
