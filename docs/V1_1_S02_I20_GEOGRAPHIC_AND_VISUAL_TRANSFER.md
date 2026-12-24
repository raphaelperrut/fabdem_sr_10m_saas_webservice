# S02-I20 — Transferência geográfica e visual

**REJECT_GEOGRAPHIC_TRANSFER**. Nenhuma das quatro áreas reteve condicionamento. Os arquivos H10 e B0 têm SHA256 idêntico em cada par. Os 153,07 ha de água voltaram integralmente a B0. A cobertura condicionada é 0% e as métricas restritas a áreas condicionadas são inaplicáveis. A extração assistida ou automática não demonstrou valor adicional fora do piloto histórico. Manter o uso exploratório do I19 em Rio do Sul. Sem indicação para I21 regional.

## Protocolo

HEAD inicial limpo `1366835a5df28b482ff53aaf9507bafda4785fb8`. Resultado I19 `4d1d136209c8a5c4cb4052ecc1b4cc813e56241fbc42cc91d799b246fbf54889`. A reprodução a partir de B0 e HF históricos recuperou exatamente os rasters R3, R4 Float32, R5 e I19 e os receptores finais. Foram transferidos os critérios R1 de orientação, a seleção de saídas R3, a análise de doadores e reparos R4, a árvore R5 e as correções aquáticas A. O veto R5 por falta de queda foi aplicado à maior perda residual por trecho. Fechamentos foram descobertos a partir dos grafos locais. Nenhum ID de célula, cota corrigida ou exutório de Rio do Sul foi imposto às novas áreas.

Amostra intencional de quatro trechos na bacia do Itajaí, fora do recorte anterior, selecionados por margens disponíveis, geometria e topologia. Três vias OSM inteiras e um trecho completo entre nós de tributários no Vale. Cobertura estreita para inferência regional. Consultas Overpass limitadas às quatro caixas de 0,08° × 0,06° em 24/12/2026, © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Coordenadas EPSG 4326 transformadas para EPSG 32722. Direções inferidas com perfis e rede local derivada do Fathom. Sem exutórios documentados para os seis corpos de água parada ou referência hidráulica independente identificada. Licença de redistribuição dos DEMs não presumida.

A primeira checagem parou antes do teste por comparação de tuplas com listas JSON. Após normalização, os manifestos de áreas mantiveram o mesmo hash. Configuração final congelada antes do benchmark em `3e69d518b679fb5af91cd344d5880fdb339737345f56ebe277c60d9de44623cd`. O protocolo exigiu segurança física, ganho de conectividade e de alinhamento ou estações a 1 ha, sem regressões de rede segundo `configuration.json`. Aprovação integral exigia quatro sucessos e cobertura de pelo menos 50%. Um sucesso bastaria para utilidade parcial.

## Resultados a 1 ha

| Área | Eixo OSM | Largura média | Água (ha) | Mediana B0/H10 (m) | Estações | Células conectadas | Motivo da preservação |
|---|---:|---:|---:|---:|---:|---:|---|
| Oeste | 1207901475 | 27 m | 16,21 | 18,50 | 6 | 1 | Sem saída HF elegível até a faixa externa |
| Sul | 1213476491 | 45 m | 3,91 | 8,31 | 11 | 1 | Dois fechamentos terrestres e dois novos sumidouros |
| Vale | 238628771 | 131 m | 89,07 | 38,64 | 152 | 13 | Suporte de apenas uma margem em seção exigida pelo R1 |
| Planície | 581723234 | 149 m | 43,88 | 46,59 | 64 | 8 | Queda contextual nula e dependências na borda inicial |

No Sul, o candidato antes do veto passou de 11 para 21 estações, de 5 para 1 componente e de 8,31 para 2,12 m de mediana. Só 4 células aquáticas atingiram a saída interna. Houve 64 perdas e 8 captações incertas, nenhuma troca ou captura contradita. As sete recuperações locais R4 deixaram dois fechamentos sem correção A em E/N 637805/6969565 e 637835/6969535. A alteração de 3,55 ha teve módulo médio de 0,352 m e máximo de 2,818 m. Ver `sul/candidate.json` e `supplement/sul_rejected.png`, gerado por reprodução com métricas idênticas. Não se autorizou ajuste terrestre.

Nos H10 finais, 759,87 ha terrestres tiveram contato com as máscaras e 0,15 ha atingiram a saída interna. Nenhuma alteração de contribuição, troca, captura, novo fechamento, perda física, barreira detectável, ciclo ou alteração de cota. Não houve recuperação adicional. Entre 83 entradas a 1 ha nenhuma entrada fluvial atingiu a saída interna. A leitura local das junções em raio de 80 m não confirmou conexão ao exutório. Três reservatórios e três lagos ficaram em B0, com uma entrada e nenhuma saída de canal a 1 ha. A ausência de alterações decorre da abstenção.

## Comparadores

Triplas de 1 / 5 / 10 ha. Métricas agregadas no contexto comum em grade UTM de 10 m. Medianas e P95 calculados sobre as células reunidas.

| Produto | Mediana (m) | P95 (m) | Rede na água (%) | Estações | Conectadas | Componentes | Extras |
|---|---|---|---|---|---:|---|---|
| B0 = H10 | 36,04/37,04/37,84 | 85,76/76,84/75,22 | 76,57/81,47/82,99 | 233/218/212 | 23 | 55/9/4 | 113/30/20 |
| C10 | 23,79/24,03/24,72 | 82,98/61,52/55,84 | 84,48/92,76/94,62 | 210/173/150 | 42 | 92/22/14 | 94/19/4 |
| SR10 | 31,53/33,10/33,88 | 96,94/105,51/107,39 | 76,07/67,29/65,87 | 65/7/0 | 14 | 200/30/3 | 7/0/0 |

C10 alinhou melhor, com mais componentes e menos estações. A baixa ramificação de SR10 acompanha perda de continuidade. C10 e SR10 foram autenticados pelos hashes da linhagem S01, escala métrica corroborada localmente e reprojeção bilinear de EPSG 3857. O datum vertical absoluto comum não foi documentado. A alternativa `fathomdem_sr10m_sc.tif` tem escala aparente centesimal sem conversão autenticada e foi excluída.

F30 nativo em EPSG 3857 recebeu máscara antes de /100 e arredondamento inicial único. A área física foi aproximada pelo jacobiano local para UTM. Em corredor fluvial próprio de 40 m, medianas a 1 ha de 18,60/20,79/45,52/50,47 m e 30/14/128/49 estações em Oeste/Sul/Vale/Planície. O F30 usa denominadores separados, sem equivalência de contagens de pixels com B0. Nos mapas, o relevo F30 é exibido por vizinho mais próximo e as linhas são nativas. Marcadores vermelhos de terminais só aparecem nas grades harmonizadas.

Auditoria adicional de borda, mantendo a decisão congelada. Na planície, ampliar B0 em 2048 colunas a oeste eliminou a dependência externa sem alterar receptores ou acumulações no corredor. Em F30, acréscimos de 3100 colunas a oeste e 512 nas demais bordas eliminaram as dependências sem alterar receptores ou contagens locais. No Sul F30, ampliar em 256 células por lado alterou 28 acumulações, sem mudança relevante nas métricas dos três limiares. Os resultados suplementares estão separados do manifesto principal.

## Entrega e integridade

Diretório `D:/teste_fathom_SR/S02-I20-GEOGRAPHIC-AND-VISUAL-TRANSFER/`. Ver `geographic_transfer_overview.png` e, em cada pasta, `montage.png`, `comparison_10000.png`, `comparison_50000.png`, `comparison_100000.png`, `details.png`, `profiles.png` e `difference.png`. DEMs Float32 DEFLATE, `drainage.gpkg`, máscaras, `summary.json`, `metrics.json`, `balance.json` e `native_F30.json`. Nas máscaras gained/switched, 0 indica nenhum evento, 1 apoio inferido, 2 incerteza e 3 contradição. Metadados e hashes em `pilots.json`, recibos OSM e `result_manifest.json`. Suplemento com hashes próprios.

Os testes verificaram validade, exterior, receptores serializados e montagem em faixas de 7/128 linhas. Os estágios executados foram checados em ±800 m antes da quantização e o candidato Sul foi repetido. Não há superfície condicionada aceita para validar numericamente fora do piloto histórico. OGR avisou sobre tms_NZTM2000.json ausente, mas EPSG e contagens dos vetores passaram. Tempo por área de 3,00/2,90/18,39/19,52 s. Total de 78,15 s com reprodução histórica, pico do processo Python de 643 MB. Os 4,70 milhões de pixels sugerem cerca de 92 minutos em extrapolação linear do processamento, sem imagens ou custos de integração, e 2,71 GB por banda regional Float32 sem compressão. A baixa taxa de execução efetiva do condicionamento impede usar essa estimativa como previsão de capacidade.

50 testes Fathom e Ruff aprovados. Verificação offline somente leitura com `.venv/Scripts/python.exe -B scripts/transfer_fathom_hydro.py --verify`. Sem inferência de acurácia independente, resolução efetiva de 10 m ou aprovação operacional.

RESULT_SHA256 `a3d054c5c4fb52814ba3e1d18726ddd7961c77f561feb49b2ca4dbd4da7109ba`

NEXT_STAGE `KEEP_B0_OUTSIDE_VALIDATED_PILOT`. O nome da etapa designa o recorte histórico exploratório, sem validação externa.
