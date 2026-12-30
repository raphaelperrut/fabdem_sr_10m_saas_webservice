# MDT 10 m para extração de drenagem

Ferramenta que recebe um modelo digital de terreno (MDT) de 30 m e gera, no seu computador:

| Arquivo | O que é |
|---|---|
| `MDT_10m_ajustado.tif` | **MDT final.** Relevo a 10 m, levemente suavizado, com o leito rebaixado só onde é preciso para a água descer sempre |
| `MDT_10m_bicubica.tif` | **Bicúbica.** Interpolação simples a 10 m, sem nenhum tratamento, para comparação |
| `drenagem.gpkg` | **Drenagem.** Linhas suavizadas, conectadas e desenhadas no sentido do fluxo, com a área de contribuição (`area_ha`) e o comprimento (`comprimento_m`) |
| `MDT_10m_para_extrair_drenagem.tif` | Superfície auxiliar, já sem depressões, para quem quiser extrair outra drenagem no QGIS. As cotas são alteradas; não use para altimetria |

**Objetivo:** produzir uma drenagem o mais compatível possível com a escala 1:50.000, e só com ela. É um objetivo, não uma conformidade comprovada: veja [Resultados](#resultados) e [Limitações](#limitações).

O único dado de entrada é o MDT: não é preciso imagem de satélite nem rede de drenagem existente.

## Veja o resultado

![Drenagem extraída sobre o relevo do MDT final em Rubiataba-GO](docs/img/destaque_relevo_rubiataba.jpg)

*Rubiataba-GO: a drenagem sobre o relevo do MDT final de 10 m, como a ferramenta entrega, sem nenhuma edição. A espessura da linha cresce com a área de contribuição.*

### Encontra até as drenagens secas

As linhas saem só do relevo; a imagem serve apenas para conferir. Compare os dois lados: a drenagem acompanha os fundos de vale e a mata ciliar, inclusive onde não há água visível.

![Rubiataba-GO, dois trechos: só a imagem e a imagem com a drenagem extraída](docs/img/drenagens_secas_rubiataba.jpg)

![Pirenópolis-GO e Jataí-GO: só a imagem e a imagem com a drenagem extraída](docs/img/drenagens_secas_pirenopolis_jatai.jpg)

*Trechos escolhidos entre os melhores. Imagens: CBERS-4A/WPM, INPE, de 1º de junho de 2025 (Rubiataba), 19 de julho de 2026 (Pirenópolis) e 23 de agosto de 2025 (Jataí).*

### Coincide com a hidrografia do IBGE

![Trechos de Rubiataba, Pirenópolis, Jataí e Planície com boa concordância com o IBGE](docs/img/bons_trechos.jpg)

*Preto: drenagem extraída a até 25 m do IBGE. Laranja: a mais de 25 m. Azul: IBGE. Trechos escolhidos entre os de maior nota. As notas das áreas inteiras estão em [Resultados](#resultados).*

Fontes: relevo FathomDEM (CC BY-NC-SA 4.0); IBGE, BC100 de Goiás (2022) e BC25 de Santa Catarina (2020).

## O que você precisa

- Windows, Linux ou macOS de 64 bits, com Python 3.11, 3.12 ou 3.13. Não precisa de placa de vídeo; se houver uma NVIDIA configurada no PyTorch, ela é usada.
- Internet só na instalação.
- Um MDT de 30 m da sua área (veja [Insumos](#insumos)).
- Os dois arquivos de pesos das redes (veja [Pesos das redes](#pesos-das-redes)).

## Instalação

1. Instale o [Python](https://www.python.org/downloads/). No Windows, marque **Add python.exe to PATH**.
2. Abra o terminal (no Windows, o PowerShell) e baixe o repositório:

   ```bash
   git clone https://github.com/raphaelperrut/mdt_sr_10m_hydro.git
   cd mdt_sr_10m_hydro
   ```

   Sem o Git, use [o arquivo ZIP](https://github.com/raphaelperrut/mdt_sr_10m_hydro/archive/refs/heads/main.zip), extraia e abra o terminal na pasta extraída.
3. Na pasta do repositório, rode:

Windows:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[hydro]"
```

Linux ou macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[hydro]"
```

Para conferir, este comando deve listar as opções da ferramenta:

```powershell
.venv\Scripts\python scripts\gerar_mdt_hidro.py --help
```

No Linux e no macOS, troque `.venv\Scripts\python` por `.venv/bin/python` e `\` por `/` nos exemplos.

### Pesos das redes

O MDT final e a drenagem dependem de duas redes neurais pequenas já treinadas. Os arquivos ficam em:

```text
models/canal/canal_v2.pt
models/canal/canal_v4.pt
```

Se a pasta estiver vazia na sua cópia, peça os dois arquivos ao responsável pelo repositório e coloque-os ali, com esses nomes. Sem eles, a ferramenta gera só a bicúbica e avisa o que faltou.

Para incluir os pesos no repositório, faça um commit comum (`git add models/canal/*.pt`). São cerca de 11 MB cada e não precisam de Git LFS.

## Insumos

O único insumo é o MDT, apontado em `--mdt`:

| Requisito | Detalhe |
|---|---|
| Formato | GeoTIFF de uma banda, com sistema de coordenadas definido. Geográfico ou projetado |
| Resolução | 30 m. Outras são aceitas com aviso, mas não foram avaliadas |
| Unidade | Metros ou centímetros. Você informa em `--unidade` |
| Cobertura | A área de interesse mais 12 km em volta, para captar os rios que vêm de fora |
| Falhas | Nenhuma célula sem dado (NoData) na área nem na margem, o que inclui o mar quando ele é NoData |
| Vários arquivos | Pode apontar várias quadrículas; elas são unidas. Todas no mesmo sistema de coordenadas e na mesma unidade |

**Como saber a unidade:** consulte uma célula no QGIS com a ferramenta de identificar feições. Se um ponto a 850 m de altitude mostrar cerca de `850`, use `m`; se mostrar cerca de `85000`, use `cm`.

### Qual MDT usar

- **FathomDEM (recomendado).** As redes foram treinadas e avaliadas só com ele. A versão pública está no Zenodo: [Américas](https://doi.org/10.5281/zenodo.14523356). A licença é CC BY-NC-SA 4.0, que **não permite uso comercial**.
- **Outro MDT de sua preferência.** Funciona se cumprir os requisitos acima, mas a qualidade não foi medida. Prefira um modelo de terreno: em um modelo de superfície, árvores e construções aparecem como relevo. Vale a licença do MDT escolhido.

## Uso

### Uma área dentro de um MDT maior

É o uso mais comum. `--bbox` é a área que você quer receber, em graus, na ordem oeste, sul, leste, norte. A margem de 12 km é somada só no cálculo.

```powershell
.venv\Scripts\python scripts\gerar_mdt_hidro.py --mdt C:\dados\fathom.tif --unidade cm --bbox -49.00 -16.00 -48.75 -15.75 --saida C:\dados\resultado
```

### O MDT inteiro

Sem `--bbox`, o resultado cobre o arquivo todo, menos uma faixa de 12 células na borda. Perto das bordas a drenagem é menos confiável, porque falta a área a montante.

```powershell
.venv\Scripts\python scripts\gerar_mdt_hidro.py --mdt C:\dados\recorte.tif --unidade m --saida C:\dados\resultado
```

### Várias quadrículas

```powershell
.venv\Scripts\python scripts\gerar_mdt_hidro.py --mdt C:\dados\q1.tif C:\dados\q2.tif --unidade cm --bbox -49.10 -16.00 -48.85 -15.75 --saida C:\dados\resultado
```

### Opções

| Opção | Obrigatória | Para que serve |
|---|---|---|
| `--mdt` | Sim | Um ou mais GeoTIFFs de entrada |
| `--unidade` | Sim | `m` ou `cm` |
| `--saida` | Sim | Pasta dos resultados; é criada se não existir |
| `--bbox` | Não | Área de interesse em graus (WGS 84) |
| `--margem` | Não | Margem de cálculo em km; padrão 12 |
| `--epsg` | Não | Sistema projetado de saída, em metros. Padrão: UTM WGS 84 do centro do MDT |
| `--pesos` | Não | Outra pasta com os pesos das redes |

No início, a ferramenta mostra as cotas mínima e máxima em metros. **Se não fizerem sentido para a região, a unidade está errada.**

Uma área de 25 km × 27 km levou cerca de dois minutos em um computador sem placa de vídeo. Comece por uma folha 1:50.000 antes de tentar áreas maiores: o MDT inteiro da área fica na memória.

### Drenagem da bicúbica

A ferramenta entrega a bicúbica como MDT, não como vetor. Para comparar, extraia a drenagem dela no QGIS com preenchimento de depressões e um corte de área à sua escolha. Foi assim nas medições abaixo.

## Mensagens comuns

| Mensagem | O que fazer |
|---|---|
| `Gerada so a bicubica... Faltam os pesos` | Coloque os dois arquivos em `models/canal` e rode de novo na mesma pasta |
| `Ha celulas sem dado (NoData) na area` | Mude o `--bbox`, diminua a `--margem` ou preencha as falhas antes |
| `A area pedida em --bbox nao cabe no MDT` | Confira a ordem oeste, sul, leste, norte, ou use um MDT maior |
| `o MDT nao cobre a margem` | O resultado sai, mas a drenagem perto daquele lado é menos confiável |
| `ja tem resultados` | Escolha outra pasta em `--saida`; nada é sobrescrito |

## Como funciona

1. O MDT é levado a 10 m por interpolação bicúbica e suavizado levemente.
2. As duas redes leem medidas do relevo (posição em relação ao entorno, declividade, curvatura e área de contribuição) e estimam a chance de haver canal em cada célula. Vale a média das duas.
3. A água é conduzida pelo fundo do vale até a saída, com preferência pelas células com mais chance de canal.
4. Linhas com pouca evidência saem, e as coladas a um rio maior são unidas a ele.
5. O vetor é suavizado, e o leito é rebaixado no MDT só onde é preciso.

Não é preciso escolher um corte de área de contribuição para cada região.

## Resultados

F1 a até 25 m da hidrografia do IBGE. O F1 junta, de 0 a 1, as linhas certas e os rios encontrados. A bicúbica foi medida com preenchimento de depressões.

| Relevo | Área | Bicúbica, corte fixo | Bicúbica, melhor corte | Esta ferramenta |
|---|---|---:|---:|---:|
| Forte ondulado | Resende-RJ* | 0,658 | 0,658 | **0,737** |
| Forte ondulado | Blumenau-SC | 0,539 | não medido | **0,635** |
| Forte ondulado | Timbó-SC | 0,517 | não medido | **0,620** |
| Ondulado | Rubiataba-GO* | 0,631 | 0,661 | **0,727** |
| Ondulado | Pirenópolis-GO | 0,583 | 0,612 | **0,647** |
| Suave ondulado | Jataí-GO | 0,469 | 0,544 | **0,589** |
| Várzea com encostas | Gaspar-SC | 0,441 | não medido | **0,555** |
| Várzea com encostas | Planície-SC | 0,418 | não medido | **0,544** |

\* Áreas reservadas, medidas uma única vez com o método já fechado. São os resultados mais confiáveis. Método e medições completas: [registro técnico](docs/V1_1_S03_BREACH_PIPELINE.md).

![F1 da bicúbica e da ferramenta nas oito áreas medidas](docs/img/f1_por_relevo.png)

*F1 a até 25 m do IBGE, por tipo de relevo. Quanto mais à direita, melhor. O asterisco marca as áreas reservadas.*

![Drenagem extraída na folha inteira de Rubiataba, comparada com o IBGE](docs/img/rubiataba_folha.jpg)

*Rubiataba-GO, folha 1:50.000 inteira, reservada para a confirmação, sem escolha de trecho. Preto: drenagem extraída a até 25 m do IBGE. Laranja: a mais de 25 m. Azul: IBGE, BC100 de 2022.*

## Limitações

- **A drenagem ainda precisa de edição.** Em rios estreitos e sinuosos, a linha segue o fundo do vale mas corta os meandros, que o MDT de 30 m não registra.
- **Várzea plana é o ponto fraco.** Na Planície-SC, o F1 foi de só 0,24 onde a declividade é menor que 3%.
- **Relevo suave tem ganho pequeno ou nenhum.** Em Campo Grande-MS houve empate com um corte fixo bem escolhido.
- **O MDT final não é MDT oficial nem substitui um MDT altimétrico.** A informação de origem continua sendo a de 30 m, a suavização muda as cotas e a exatidão altimétrica não foi avaliada. Confira cortes profundos no leito: podem ser barragens ou aterros.

| Meandros cortados, Campo Grande-MS | Canais que faltam na várzea, Planície-SC |
|---|---|
| <img src="docs/img/limite_meandros_campo_grande.jpg" width="380" alt="Drenagem extraída, em azul, cortando os meandros do rio Anhanduí"> | <img src="docs/img/limite_varzea_planicie.jpg" width="380" alt="Planície-SC, com canais do IBGE, em azul, que a ferramenta não encontrou"> |

*Meandros: imagem CBERS-4A/WPM de 8 de julho de 2025, INPE; leito, em rosa, © colaboradores do OpenStreetMap, ODbL. Várzea: relevo FathomDEM; IBGE, BC25 de 2020.*

## Licenças

- O FathomDEM público é CC BY-NC-SA 4.0: exige citação, proíbe uso comercial e pede a mesma licença nos produtos derivados. Isso vale para os resultados gerados com ele.
- Os pesos das redes foram treinados com relevo do FathomDEM e hidrografia do IBGE. Trocar o MDT de entrada não muda essa origem; confirme a licença antes de um uso comercial.
- O código é proprietário, conforme o `pyproject.toml`.

## Serviço web (v1.0)

O repositório também contém o serviço web da versão 1.0, com API e interface, que gera um MDT de 10 m com o modelo DeepDEM e imagens Sentinel-2. **Ele não usa o método de drenagem descrito acima** e precisa do checkpoint `models/deepdem_model.ckpt`, guardado em Git LFS.

```bash
bash scripts/bootstrap_local.sh --check
make compose-config
docker compose up --build
make compose-smoke
```

- [Documentação do serviço web](docs/SAAS_WEB_SERVICE.md)
- [Guia de instalação local](docs/operations/INSTALLATION_LOCAL.md)
- [Decisão go/no-go do beta](docs/release/BETA_GO_NO_GO.md)

## Desenvolvimento

- [Índice da documentação](docs/INDEX.md)
- [Como contribuir](CONTRIBUTING.md)
- [Histórico de mudanças](CHANGELOG.md)

```bash
python -m pip install -e ".[dev,api,geo,hydro]"
make qa
```
