# S02-I16A-M3-R4 — Migração da base de terreno de pesquisa

`M3_R4_STATUS=PASS_DESIGN_ONLY`. O usuário autorizou o uso do FABDEM V1-2
no escopo `RESEARCH_M3_PIPELINE_ONLY`. A identidade efetiva da base de M3 é
`FABDEM_V1_2_AUTHENTICATED_12_TILE_SET`, com grau
`B4_RESEARCH_BASE_FULLY_QUALIFIED`.

A árvore iniciou limpa na branch `feature/hydrology-sr-v1.1`. O HEAD, a
referência local de origin e a consulta direta ao GitHub retornaram
`f52f5a7f9684e69b341ba0b61fed27996e345515`.

| Etapa autenticada | Status | SHA-256 |
| --- | --- | --- |
| M3-R0 | `PASS_DESIGN_ONLY` | `0740907ca4965b0b5704832850b2819c425e4eca8e3432f5d270d0c0c4ed3146` |
| M3-R1 | `BLOCKED_VERTICAL_REFERENCE` | `e34cd6b1a70550935f6bcca439ebd4c1e627ab111bb63bc2dc631e96a257da65` |
| M3-R2 | `BLOCKED_VERTICAL_REFERENCE` | `f44e660e22154c4449686866f0a0afe2514e5df79778c117dad47d12c8cbf3b8` |
| M3-R3 | `PASS_AUTHENTICATED_RESEARCH_BASE` | `792a415fd2fec9f4b11d6e7bd569cfeb6f37829017c29ec6240c69673837ff33` |

## Identidade das bases

| Atributo | Fathom histórico | FABDEM V1-2 para M3 |
| --- | --- | --- |
| Identidade | `CURRENT_OPERATIONAL_FATHOM`, `D:/teste_fathom_SR/insumos/mosaico_fathom_30m_3857.tif` | `FABDEM_V1_2_AUTHENTICATED_12_TILE_SET`, DOI `10.5523/bris.s5hqmjcdj8yo2ibzi9b4ew3sn` |
| Versão | Indeterminada | V1-2 |
| Proveniência | `P1_PRODUCT_COMPATIBLE` | `B4_RESEARCH_BASE_FULLY_QUALIFIED` |
| Referência vertical | `UNRESOLVED` | EGM2008, EPSG:3855 |
| Unidades | Metros operacionais após decodificação confirmada pelo usuário | Metros físicos de origem, escala 1 e offset 0 |
| NoData | Mascarar os valores raw inválidos antes da decodificação operacional | Sentinela `-9999` na tag GDAL 42113, máscara nativa e exclusão de valores não finitos |
| Cobertura | Mosaico que define o perímetro operacional usado em R3 | 99,989838% de cobertura válida desse perímetro e um componente válido contíguo no R3 |
| Elegibilidade | Inelegível para supervisão real em M3 | Base qualificada para pesquisa não comercial. A cobertura estrita na futura grade B10 ainda precisa ser medida. |
| Papel em produção | `HISTORICAL_PRODUCTION_BASELINE` | Base exclusiva de pesquisa. Implantação comercial pendente de licença e avaliação separadas. |

O SHA-256 do mosaico Fathom é
`049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b`.
O arquivo permanece com sua identidade operacional. O datum do FABDEM
não fornece evidência sobre o datum do mosaico. O decodificador histórico
mascara os inválidos raw, aplica `float32(raw) / 100.0` aos válidos e
arredonda para duas casas, em uma única passagem.

## Regras efetivas sobre o R0

| Propriedade | Premissa original de M3-R0 | Regra efetiva de R4 | Motivo | Consequência científica |
| --- | --- | --- | --- | --- |
| Tarefa | `REAL_FATHOM_30_TO_INDEPENDENT_10` | `AUTHENTICATED_FABDEM_V1_2_30M_CLASS_TO_INDEPENDENT_10M_REFERENCE` | O R3 autenticou a identidade do FABDEM | Mudança explícita na distribuição do terreno de entrada e dos resíduos |
| Datum | Compatibilidade com a referência vertical da base Fathom | T10 em EGM2008 ou com conversão oficial determinística para EGM2008 | O datum operacional Fathom segue indeterminado | A elegibilidade das referências independentes precisa ser reavaliada |
| Unidades | Decodificação operacional do Fathom | Metros de origem com escala 1, sem divisão por 100 nem arredondamento de duas casas | Semântica física autenticada no R3 | Preservação da escala e precisão de origem do FABDEM |
| Correspondência com produção | O desenho pressupunha a mesma base Fathom | `DEPLOYMENT_INPUT_MATCH=false` | Identidades e proveniências distintas | Resultados de M3 têm escopo de pesquisa FABDEM |
| Grade e comparador | B10 derivado da base Fathom e usado como baseline | B10 amostrado diretamente do FABDEM nativo sobre T10. `B0_M3=FABDEM_DERIVED_B10`. | O alvo independente determina os centros de pixel | A acurácia, a estrutura e a hidrologia são avaliadas contra o novo B0 |

O overlay substitui somente as premissas de identidade, datum, unidades,
correspondência com produção e construção da grade derivada da base.
O R0 conserva sua identidade histórica e suas regras de arquitetura,
objetivo, treino e seleção. As duas identidades do desenho efetivo são
o SHA-256 original do R0 e o SHA-256 do contrato de migração.

| Candidato | Arquitetura | Objetivo |
| --- | --- | --- |
| `M3_C0` | `A0_CURRENT_UNET` | `L0_M2_WEIGHTED_L1` |
| `M3_C1_OBJECTIVE` | `A0_CURRENT_UNET` | `L1_GEOMORPH_PHASE_OBJECTIVE` |
| `M3_C2_ARCH` | `A1_FULL_RESOLUTION_RESIDUAL_CNN` | `L0_M2_WEIGHTED_L1` |
| `M3_C3_ARCH_OBJECTIVE` | `A1_FULL_RESOLUTION_RESIDUAL_CNN` | `L1_GEOMORPH_PHASE_OBJECTIVE` |

A1 conserva 264 canais, 20 blocos e 25.120.393 parâmetros treináveis. O
treino futuro parte do zero, com o mesmo corpus, TRAIN, DEV, normalização,
escala de alvo, augmentação, política de otimizador e horizonte para os
quatro candidatos. A normalização e a escala dos resíduos serão obtidas
exclusivamente do M3_TRAIN final.

Os gates DEV de acurácia do R0 comparam cada candidato ao novo B0. As
métricas de declividade, rugosidade, curvatura, relevo local e hidrologia
comparam B0, SR e T10. As contagens históricas `757, 757, 148, 148`
pertencem ao experimento M2/Fathom nas nove ROIs de desenvolvimento.
Os limiares hidrológicos do novo desenho serão congelados antes da
avaliação, com base no contrato R0 e no desenho do novo corpus. A
periodicidade segue como teste obrigatório no erro `SR_pred - T10` e
na consistência de fase. As nove ROIs mantêm o uso diagnóstico histórico.

## Construção futura de B10

| Propriedade | Contrato |
| --- | --- |
| Fonte | `FABDEM_NATIVE_BASE`, os 12 GeoTIFFs autenticados pelo R3 |
| Autoridade da grade | T10 fornece CRS, afim, dimensões, extensão, alinhamento e centros. Pixels de 10,0 × 10,0 m em CRS projetado métrico apropriado à geografia de cada grupo. |
| Transformação horizontal | Mapear cada centro T10 diretamente para o CRS nativo do FABDEM, com operação horizontal e versão de software congeladas. A escolha do CRS precede a avaliação dos modelos. |
| Referência vertical | EGM2008 |
| Unidades físicas | Metros, sem transformação vertical na base e sem a decodificação operacional Fathom |
| Reamostragem | Bilinear em centros de pixels, com coordenadas e acumulação em float64. Sem cubic, Lanczos, sharpening ou pré-processamento de super-resolução. |
| NoData | Mascarar o NoData, a máscara nativa inválida e valores não finitos antes do cálculo. Todos os vizinhos de peso positivo devem estar presentes e válidos. Não renormalizar. |
| Canal 7 | 1 para B10 válido, 0 para B10 inválido. Depende apenas da fonte e da geometria da transformação. T10 e Sentinel têm máscaras separadas para perda e avaliação. |

O kernel de referência usa a inversa da afim de origem com deslocamento
de meio pixel para obter índices centrados. Um vizinho com peso zero
fica fora do suporte, inclusive quando o ponto cai exatamente no centro
de um pixel da borda. A referência usa tolerância de encaixe zero e
retorna NaN e máscara 0 se faltar qualquer vizinho de peso positivo.
R4 congela essa semântica com testes sintéticos. A materialização futura
poderá ler os tiles diretamente ou usar VRT determinístico, somente
leitura e com hash. Uma grade intermediária permanente ou um mosaico
global EPSG:3857 são dispensáveis para o desenho.

Antes do corpus, auditar alinhamento de pixels, adjacência, lacunas,
sobreposições, amostras duplicadas e transições NoData. A comparação de
coordenadas e elevações em bordas compartilhadas e adjacentes deve
registrar riscos de descontinuidade. Ordenar por ID autenticado, salvo
regra oficial diversa. Havendo sobreposição, congelar prioridade com
base na semântica oficial antes da materialização. A máscara de borda
pode servir ao diagnóstico. Exclusões exigem regra pré-registrada.

Os dois ZIPs regionais oficiais continuam como contêineres completos e
imutáveis. O manifesto R3 vincula cada TIFF ao ZIP, membro, ID, nome,
SHA-256, tamanho e metadados raster. Antes de qualquer uso futuro,
autenticar esses atributos e limitar o conjunto aos 12 tiles congelados.
Cada amostra deve vincular B10 à grade, reamostragem, IDs e hashes dos
tiles e release, com ID e hash do alvo T10, grupo, transformação vertical
quando aplicável, itens Sentinel e máscaras. Proveniência incompleta
invalida a entrada no corpus.

O tensor terá sete canais na ordem B10, Red, Green, Blue, NIR, NDVI e
validade da base DEM. Usar B04/B03/B02/B08 alinhadas à grade T10/B10 e
refletância ×0,0001. Calcular `NDVI = (NIR - Red) / (NIR + Red + 1e-6)`
sem clipping. A viabilidade do catálogo Sentinel está em PASS. A validade
conjunta por pixel nas quatro bandas continua `UNMEASURED`, com exigência
mínima de 95%.

## Elegibilidade de alvos e próximo gate

Requalificar cada fonte candidata, incluindo as cinco investigadas em
R1, especificamente para FABDEM V1-2 e seu suporte válido. Exigir
identidade e hash, resolução nativa ≤10 m, semântica de terreno
bare-earth, CRS horizontal documentado, unidades físicas, NoData e
máscara, sobreposição válida com o FABDEM, sobreposição com Sentinel
e medição de validade conjunta, licença compatível e independência
geográfica. T10 será construído por redução determinística para 10 m.

São admissíveis `MATCHES_EGM2008` e `RESOLVABLE_TO_EGM2008`. Para uma
conversão, congelar CRS vertical de origem, destino EGM2008, evidência
de autoridade, modelo geoidal ou transformação oficial, arquivo de
grade, versão e hash, biblioteca e versão, direção e unidades. Alinhar
datum por diferença observada de elevação é vedado, inclusive via
offset médio, mediano, mínimos quadrados ou ajuste por bloco. O alvo
futuro `R_target = T10 - B10` usa a mesma grade, metros compatíveis com
EGM2008 e suporte válido conjunto.

O próximo estágio é
`S02_I16A_M3_TARGET_SOURCE_REQUALIFICATION_WITH_FABDEM_BASE`.
O treino exige pelo menos três grupos reais geograficamente
independentes qualificados para TRAIN, DEV e CONFIRM, além dos requisitos
de split e seleção de R0. A partição é por grupo geográfico, com grupo
independente reservado para CONFIRM. Amapá e RS seguem reservados para
PEC e ficam fora de treino, desenvolvimento, confirmação, normalização,
escala e calibração de datum. I15 está fechado e M3_CONFIRM está selado
e sem materialização.

O R3 registrou PASS em forward, backward e alocação Adam de A1 em CPU
FP32 batch 1. A NVIDIA T1000 de 8 GB foi detectada e o PyTorch do projeto
é CPU-only. A viabilidade GPU é um pré-requisito técnico separado para
treino de alto custo e segue pendente.

## Escopo científico e licença

Um resultado futuro poderá sustentar a designação
`FABDEM_BASED_M3_RESEARCH_MODEL`. Seu escopo científico é a base FABDEM
autenticada. A implantação Fathom histórica exige evidência própria.
Os resultados M2/Fathom valem dentro do escopo original. Comparações
entre M2 e M3 são históricas e de sistema, pois a linhagem de entrada
também muda.

O R4 adota a conclusão de licenciamento selada no R3 para pesquisa não
comercial sob CC BY-NC-SA 4.0. Uso comercial exige licença ou permissão
separada independentemente do desempenho do modelo. A avaliação futura
`M3_FABDEM_PRODUCTION_MIGRATION_EVALUATION` exige autorização própria.
[Auditoria R3](V1_1_S02_M3_EXTERNAL_SOURCE_OR_PROVIDER_RESOLUTION.md)

## Verificação

O script sela a decisão e os três contratos em
`outputs/diagnostics/S02-I16A-M3-R4-base-terrain-migration-design/run01/`.
A verificação autentica o HEAD, a referência local de origin, os hashes
R0–R3, a cadeia de origem FABDEM e os quatro artefatos R4. O contrato de
verificação de R3 exige SHA-256, tamanho e mtime completos para os dois
ZIPs. A leitura de checksum usa os bytes dos arquivos, sem abrir
rasters como conjuntos de dados ou executar análises de terreno.

```powershell
.venv/Scripts/python.exe scripts/design_sr_m3_base_terrain_migration.py --verify
```

| Contrato R4 | SHA-256 |
| --- | --- |
| `m3_base_terrain_migration_contract.json` | `715fc24b4b7fef9b0c572b6b4b9851a4c73233d08e5dfad8650be47b36fe018e` |
| `m3_fabdem_b10_grid_contract.json` | `36673d9797e31cfd7454edba5d25c25293aacf2ed3ca600b19d90f8bf7b094a0` |
| `m3_fabdem_sample_provenance_contract.json` | `1d043a724cd1e15390815e0e214dc90f98b42efaa932773fecaac940ecd06a91` |

O recibo retornou `VERIFY_STATUS=PASS` e `READ_ONLY=true`, com quatro
artefatos selados, 40 entradas autenticadas e preservação de hashes,
tamanhos e mtimes. Registrou zero forwards, passos de treino e
otimização, leituras PEC, I15 e M3_CONFIRM e mutações das fontes.

O teste legado `test_verify_only_reads_seals` de R3 exige o HEAD
histórico `8432d12` e retorna `WRONG_HEAD` no checkout R4. O verificador
R4 autentica o resultado selado de R3 e seus arquivos de origem a partir
do HEAD exigido para R4.

R4 encerra no desenho para revisão. O corpus e os grids B10/T10
científicos aguardam as etapas futuras.
