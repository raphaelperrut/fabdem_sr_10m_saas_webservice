# S02-I10 — primeiro treinamento real M1 e avaliação proxy selada

## 1. Objetivo

Treinar M1 do zero na tarefa scale-recursive 3×, selecionar exclusivamente por DEV e avaliar uma única vez nos 20 macroblocks EVAL reservados. Checkpoint experimental; sem transferência 30→10, alteração produtiva, commit ou push.

## 2. Baseline

Branch `feature/hydrology-sr-v1.1`; HEAD inicial e baseline da execução `48e2459fb969c239676f73a0ec74722976df8b34`. Baseline científico histórico `a5723ef4cccc923d4e0c31c5f3ad077486c0c6c4`. Main e v1.0.0 peeled: `dd292f0060d234f19fc1a9ac9302231aac763d01`. O baseline não contém o script I10; a lógica uncommitted é autenticada por `d4a61c21bee20f4131766ea86b0bce73ef43cb62e1fe7f25135deb5dfc4d5599` e [executed_training_script.py](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/executed_training_script.py).

Checkpoint legado preservado: `47b10ff2e69abf653f86393a5d64853bda7e81325e1e579ef7db550872de71cd`.

## 3. Corpus autenticado

I09 ativo `run05`, READY. 886 identidades verificadas; hashes físicos e lógicos dos arrays, caches Sentinel, source, contratos e índice autenticados antes de model init.

| Contrato | SHA256 |
| --- | --- |
| split | `e65f087a38d41f5cb42ecd0c6957e4272ffd92fb845aec9c8e6a1025e16aac5c` |
| corpus | `218d667bc0c3ef356e4999bb9484d15bb7c165617dd0ee82bad629919df9e6b4` |
| normalization | `ca2e9a0da340cc95ceabb72c4c7a1828c6a356a6b5ea9c4670711f6399b428eb` |
| training_config | `9b61bbebbacb7b351245a81c2f8b8c32830cad3436c6a197c83d4591140ab646` |
| evaluation_contract | `108dc0165703cee8bc71f57a9510c3a1fdcb2fdffc8a2333705e79bf66aa9e52` |

Source DEM: `049defc21aec2fa633e184a121819cf3bdee5f0c19e95f9d07c2d16d1fbc163b`; EPSG:3857, int32 ×0.01 m; zero é válido, datum vertical não autenticado. Evidência: [input_contract_authentication.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/input_contract_authentication.json).

## 4. Split

| Split | Macroblocks | Patches | Pixels únicos de core |
| --- | --- | --- | --- |
| TRAIN | 35 | 1201 | 19677184 |
| DEV | 8 | 272 | 4456448 |
| PROXY_EVAL | 20 | 712 | 11665408 |

Membership I09 congelado, sem reassignment nem remoção de patches. Leakage PASS: interseções de split, cores duplicados, suportes cruzando bloco e interseções I06 = 0.

## 5. Normalização

Parâmetros TRAIN reutilizados exatamente, sem refit. Canais: `B_proxy, red, green, blue, nir, ndvi, dem_valid_mask`.

| Canal | Média TRAIN | Std TRAIN |
| --- | --- | --- |
| B_proxy | 566.5155062 | 404.2564565 |
| red | 0.02626242773 | 0.06382048517 |
| green | 0.03045152772 | 0.06326767591 |
| blue | 0.02289043527 | 0.06129034759 |
| nir | 0.1233481108 | 0.1463944803 |
| ndvi | 0.3144721691 | 0.404505166 |

`TARGET_SCALE_M=3.276184347757525`. Inputs contínuos float32 `(x-mean)/std`; inválidos → zero normalizado. Channel7 float32 0/1 sem standardization. Target `(T_native-B_proxy)/TARGET_SCALE_M`; inversa em metros e composição `B+R_pred_m`. Sem clipping ou post50 na tarefa proxy.

## 6. Architecture

`segmentation_models_pytorch.Unet(**{'encoder_name': 'resnet34', 'encoder_weights': None, 'in_channels': 7, 'classes': 1, 'activation': None})`, 24,448,913 parâmetros, inicialização do zero. Pesos legados não carregados. BatchNorm em train somente no TRAIN; buffers salvos, sem adaptação DEV/EVAL.

## 7. Determinismo

PYTHONHASHSEED/random/NumPy/Torch=42 antes de model init; `torch.use_deterministic_algorithms(True)`, sem fallback. CPU fixo, torch intraop=1 e interop=1; OMP/MKL/OpenBLAS=1. Cada ordem TRAIN usa NumPy default_rng(42+epoch_index), epoch_index zero-based; DEV/EVAL seguem patch_index. Hashes por época: [epoch_order_hashes.jsonl](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/epoch_order_hashes.jsonl). Hash lógico inicial: `80c196620e8bc3b021524e372b03e2762a93eb9357d462038a5c322ae8c9bf22`. Selecionado: `c3053b6fbc69d043c83ef31832495552b33c3863f9ca4425e5259ff1e38f835d`.

## 8. Training configuration

CPU, batch16, drop_last=false, 76 steps por época e último batch com 1 patch; nenhuma augmentation/oversampling. Support160, core128 [16:144], halo16/stride128. L1 somente pixels válidos do core no residual normalizado. Adam lr=1e-4, betas=(0.9,0.999), eps=1e-8, weight_decay=0; scheduler=None. Máximo30/2280; patience5/min_delta0. Configuração congelada antes do primeiro step. Primeiro step: loss=0.7800098658, norma global do gradiente=4.16800751, tensores com gradiente=140, alterados=140. Detalhes: [first_optimizer_step.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/first_optimizer_step.json).

## 9. Learning curves

| Época | TRAIN média batch L1 | DEV macro MAE norm | Best | Steps | Segundos |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.66079889 | 0.5061484095 | True | 76 | 329.797 |
| 2 | 0.6119206603 | 0.500961542 | True | 152 | 332.609 |
| 3 | 0.6059680852 | 0.4956554917 | True | 228 | 333.235 |
| 4 | 0.6039712907 | 0.4910733601 | True | 304 | 336.234 |
| 5 | 0.5940560759 | 0.487136061 | True | 380 | 330.047 |
| 6 | 0.5932492657 | 0.488549998 | False | 456 | 328.922 |
| 7 | 0.5682467277 | 0.4937563211 | False | 532 | 338.578 |
| 8 | 0.5513262055 | 0.4813493416 | True | 608 | 331.594 |
| 9 | 0.5492867773 | 0.4796896001 | True | 684 | 321.531 |
| 10 | 0.5242250409 | 0.4809044996 | False | 760 | 320.829 |
| 11 | 0.5192249615 | 0.4713951701 | True | 836 | 329.328 |
| 12 | 0.5091328975 | 0.4690209627 | True | 912 | 327.218 |
| 13 | 0.5104726388 | 0.4613210781 | True | 988 | 326.954 |
| 14 | 0.5087990322 | 0.4609450883 | True | 1064 | 327.89 |
| 15 | 0.5093005696 | 0.4497342358 | True | 1140 | 327.781 |
| 16 | 0.4998499645 | 0.4433397921 | True | 1216 | 326.094 |
| 17 | 0.5065075241 | 0.4476858934 | False | 1292 | 324.985 |
| 18 | 0.4915877502 | 0.4353135655 | True | 1368 | 327.484 |
| 19 | 0.4932204861 | 0.4265044496 | True | 1444 | 324.656 |
| 20 | 0.4859102176 | 0.4272431986 | False | 1520 | 328.11 |
| 21 | 0.4860996475 | 0.4147666994 | True | 1596 | 341.265 |
| 22 | 0.4690112177 | 0.4117260851 | True | 1672 | 336.313 |
| 23 | 0.4712863957 | 0.405680379 | True | 1748 | 336.39 |
| 24 | 0.467949808 | 0.4095407731 | False | 1824 | 338.188 |
| 25 | 0.468339673 | 0.4052308199 | True | 1900 | 336.969 |
| 26 | 0.4586069525 | 0.3961590991 | True | 1976 | 334.015 |
| 27 | 0.4591171977 | 0.3986835485 | False | 2052 | 336.453 |
| 28 | 0.4608253119 | 0.3958186252 | True | 2128 | 344.219 |
| 29 | 0.44848733 | 0.3883129124 | True | 2204 | 336.859 |
| 30 | 0.445947182 | 0.3834302274 | True | 2280 | 359.344 |

[training_history.jsonl](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/training_history.jsonl); [dev_history.jsonl](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/dev_history.jsonl). TRAIN é diagnóstico; cada época cobre os 1201 patches uma vez. Limitação do histórico: RMSE DEV por época não foi coletado. O usuário resolveu explicitamente a diferença entre os itens22/54 antes do EVAL: concluir com RMSE do checkpoint final em DEV/EVAL e documentar esta ausência, sem repetir o treino. [history_diagnostic_scope.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/history_diagnostic_scope.json).

## 10. DEV selection

Métrica exclusiva: média igual dos MAEs normalizados dos oito macroblocks DEV. Best epoch=30; MAE=0.38343022737. Executadas 30 épocas/2280 steps; early stopping=False; motivo `MAX_EPOCHS_30`. Melhora estrita; empate preserva checkpoint mais antigo. Histórico dos oito blocos em cada época no dev_history.

## 11. Selected checkpoint

[selected_checkpoint.pt](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/selected_checkpoint.pt); SHA256 `4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e`. Cópia exata do melhor DEV; checkpoints de melhoras históricas preservados em checkpoints/. Contém model state com BN, Adam state correspondente à época, métricas, configuração e proveniência. Seleção selada em [checkpoint_selection.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/checkpoint_selection.json). `EXPERIMENTAL_PROXY_ONLY`.

## 12. EVAL sealing/unlock

0 forwards EVAL antes da seleção. Dataset bloqueia __getitem__ até verificar seleção e SHA do checkpoint. Uma passagem final completa: 712 patches, 45 batches, 20 blocos, 11.665.408 centros únicos de core. Modelo em eval/no_grad; predições full160 preservadas para análise posterior sem novos forwards EVAL. eval_started bloqueia novo treino de M1 em qualquer run; sem resume nem reseleção. [eval_unlock.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/eval_unlock.json); [eval_forward_complete.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/eval_forward_complete.json).

## 13. B0

Baseline é exatamente B_proxy bilinear congelado, nos mesmos cores e pixels de M1, contra T_native.

| Métrica macro | B0 (m) |
| --- | --- |
| MAE | 2.0678525 |
| RMSE | 2.938093143 |

B1_STATUS=NOT_RUN_NOT_REQUIRED; LEGACY_B2_STATUS=NOT_RUN_NOT_REQUIRED_FOR_PROXY_GATE.

## 14. M1 proxy metrics

| Métrica macro | B0 | M1 |
| --- | --- | --- |
| MAE (m) | 2.0678525 | 1.56542985 |
| RMSE (m) | 2.938093143 | 2.221718422 |

Melhora relativa mediana por bloco=None; blocos com MAE estritamente menor=18 / 20 (90.00%). Macro principal dá peso 1/20 por bloco.

## 15. Per-block results

| Bloco | Pixels | MAE B0 | MAE M1 | RMSE B0 | RMSE M1 | ΔMAE relativo |
| --- | --- | --- | --- | --- | --- | --- |
| r000_c001 | 589824 | 0.598029702 | 0.5838564023 | 0.9071453655 | 0.837013377 | 0.02369999294 |
| r000_c002 | 589824 | 0.544906207 | 0.5590762849 | 0.8212256428 | 0.7623171083 | -0.02600461815 |
| r000_c003 | 589824 | 1.189541602 | 0.8964411902 | 1.698388162 | 1.254618681 | 0.2463977816 |
| r000_c005 | 589824 | 1.872261098 | 1.576048699 | 2.572044086 | 2.155972867 | 0.1582110524 |
| r000_c006 | 589824 | 3.377959331 | 2.292096266 | 4.712968681 | 3.240977322 | 0.3214553399 |
| r002_c002 | 589824 | 2.814577068 | 1.976764021 | 4.334508413 | 3.02145022 | 0.2976692508 |
| r002_c008 | 589824 | 0 | 0.007595409377 | 0 | 0.01086824371 | NOT_ASSESSABLE |
| r003_c005 | 589824 | 3.135990449 | 2.579557517 | 4.420340175 | 3.628419325 | 0.1774345111 |
| r004_c000 | 589824 | 1.609558222 | 1.118216368 | 2.122715217 | 1.516295886 | 0.3052650394 |
| r004_c001 | 589824 | 1.334612027 | 1.097779356 | 1.804703555 | 1.482749083 | 0.1774543205 |
| r004_c006 | 589824 | 4.494074645 | 2.995994385 | 5.79222144 | 3.902995524 | 0.3333456557 |
| r004_c008 | 589824 | 0.1188458697 | 0.1177527577 | 0.8602140346 | 0.7555680941 | 0.009197728249 |
| r005_c000 | 589824 | 1.862813591 | 1.31735501 | 2.55073181 | 1.843248691 | 0.2928143661 |
| r005_c001 | 589824 | 1.464385978 | 1.217588506 | 2.024793168 | 1.675879995 | 0.1685330754 |
| r005_c003 | 589824 | 1.750499072 | 1.372690078 | 2.888696024 | 2.201030755 | 0.2158293023 |
| r005_c004 | 589824 | 2.440526611 | 2.065069836 | 3.601786093 | 2.940053905 | 0.1538425245 |
| r005_c005 | 589824 | 2.735348944 | 2.226832634 | 3.860020933 | 3.099486299 | 0.1859054623 |
| r005_c006 | 589824 | 4.199910094 | 2.808131177 | 5.37683793 | 3.658044893 | 0.3313830262 |
| r006_c004 | 589824 | 2.438423556 | 1.867859803 | 3.767968123 | 2.82821206 | 0.2339887798 |
| r006_c005 | 458752 | 3.374785944 | 2.631891293 | 4.644554017 | 3.619166119 | 0.2201308954 |

Bias, mediana, NMAD=1.4826 median|e-median(e)|, P01/P05/P50/P95/P99, max_abs e frações |e|>.25/.5/1/2/5/10 m para cada superfície/bloco estão integralmente em [proxy_eval_metrics_by_block.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/proxy_eval_metrics_by_block.json). Erro=predição−T_native.

## 16. Bootstrap

20 pares de macroblocks, 10.000 reamostragens com reposição, seed42, percentis2.5/97.5 da média dos deltas pareados M1−B0; sem bootstrap/p-value por pixel.

| Delta (m) | IC95 inferior | IC95 superior |
| --- | --- | --- |
| MAE | -0.6946581456 | -0.3253307063 |
| RMSE | -0.959057096 | -0.4898506215 |

Gate usa apenas upper MAE≤0. [bootstrap.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/bootstrap.json).

## 17. Structural metrics

Operadores físicos S02 existentes: terrain_attributes com local90/intermediate300 m, derivadas centrais na base geodésica, roughness std populacional local, curvature Laplaciano e local_relief_3x3 completo. Aplicados às três superfícies full160; apenas os centros de core128 contam. Halo fornece contexto.

| Primária | MAE B0 macro | MAE M1 macro | Regressão relativa | Gate |
| --- | --- | --- | --- | --- |
| slope | 2.176071968 | 1.843519701 | -0.152822274 | PASS |
| roughness | 1.165413312 | 0.5195480933 | -0.5541941318 | PASS |
| curvature | 0.003574263228 | 0.003517001895 | -0.01602045763 | PASS |
| local_relief_3x3 | 2.80293641 | 2.295783654 | -0.1809362331 | PASS |

Regra ≤2%, B0=0 exige M1=0, indisponível impede PASS. Aspect circular apenas onde slope target≥2°, TPI local/intermediário e gradient são secundárias descritivas. MAE/bias/distribuições por endpoint/bloco: [structural_metrics.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/structural_metrics.json).

## 18. Hydrology proxy

Strict pits, downslope e flat3x3 range≤q=.01 m, relacionamentos robustos com |drop|>2q=.02 m e faixa ambígua, mesmos centros de core e stencil3x3. Somente PROXY_HYDROLOGIC_CONSISTENCY, sem gate novo e sem claim de drainage accuracy.

| Bloco | Superfície | Pit fraction | Downslope | Flat≤q | Robust pits | Robust downslope |
| --- | --- | --- | --- | --- | --- | --- |
| r000_c001 | T_native | 0.003611246745 | 0.9752671984 | 0.008590698242 | 0.002604166667 | 0.9720391168 |
| r000_c001 | B0 | 0.002817789714 | 0.9938117133 | 0.000725640191 | 0.00223965115 | 0.9892137316 |
| r000_c001 | M1 | 0.008251614041 | 0.991748386 | 1.695421007e-06 | 0.006552802192 | 0.9887915717 |
| r000_c002 | T_native | 0.003950330946 | 0.9835459391 | 0.00101047092 | 0.003061930339 | 0.9811231825 |
| r000_c002 | B0 | 0.002894083659 | 0.9969940186 | 0 | 0.002280341254 | 0.9936506483 |
| r000_c002 | M1 | 0.009618123372 | 0.9903818766 | 0 | 0.007893880208 | 0.9882354736 |
| r000_c003 | T_native | 0.003455268012 | 0.9865163167 | 0.001132541233 | 0.00309753418 | 0.9857228597 |
| r000_c003 | B0 | 0.003412882487 | 0.9962039524 | 0.0001034206814 | 0.003107706706 | 0.994784885 |
| r000_c003 | M1 | 0.005669487847 | 0.9943305122 | 0 | 0.005060831706 | 0.9936286079 |
| r000_c005 | T_native | 0.005995008681 | 0.9858551025 | 0.0003306070964 | 0.005642361111 | 0.9851294623 |
| r000_c005 | B0 | 0.004355536567 | 0.995546129 | 1.356336806e-05 | 0.004084269206 | 0.9945203993 |
| r000_c005 | M1 | 0.007376776801 | 0.9926232232 | 0 | 0.006720648872 | 0.9918857151 |
| r000_c006 | T_native | 0.003226386176 | 0.9902394613 | 7.120768229e-05 | 0.003021240234 | 0.9898766412 |
| r000_c006 | B0 | 0.002675374349 | 0.9973229302 | 0 | 0.002571953668 | 0.9970177544 |
| r000_c006 | M1 | 0.004155476888 | 0.9958445231 | 0 | 0.003894382053 | 0.9954867893 |
| r002_c002 | T_native | 0.004257202148 | 0.9900258382 | 4.069010417e-05 | 0.003907945421 | 0.9894443088 |
| r002_c002 | B0 | 0.0037044949 | 0.99627516 | 0 | 0.003446790907 | 0.9953494602 |
| r002_c002 | M1 | 0.005928887261 | 0.9940711127 | 0 | 0.005413479275 | 0.9934709337 |
| r002_c008 | T_native | 0 | 0 | 1 | 0 | 0 |
| r002_c008 | B0 | 0 | 0 | 1 | 0 | 0 |
| r002_c008 | M1 | 0.1155649821 | 0.8844350179 | 0.5000033908 | 1.525878906e-05 | 0.03362019857 |
| r003_c005 | T_native | 0.004045274523 | 0.9768710666 | 0.005310058594 | 0.003775702582 | 0.9763132731 |
| r003_c005 | B0 | 0.00318230523 | 0.9954732259 | 0.0001390245226 | 0.003024631076 | 0.9949052599 |
| r003_c005 | M1 | 0.005581325955 | 0.994418674 | 0 | 0.005026923286 | 0.9937710232 |
| r004_c000 | T_native | 0.003828260634 | 0.9830678304 | 0.002619425456 | 0.003590901693 | 0.9825914171 |
| r004_c000 | B0 | 0.003534952799 | 0.9955885145 | 0.0002814398872 | 0.003319634332 | 0.9948764377 |
| r004_c000 | M1 | 0.005343967014 | 0.994656033 | 0 | 0.004879421658 | 0.9940897624 |
| r004_c001 | T_native | 0.004330105252 | 0.9854312473 | 0.0003763834635 | 0.003994411892 | 0.9846988254 |
| r004_c001 | B0 | 0.003362019857 | 0.9965599908 | 6.781684028e-06 | 0.003121270074 | 0.9955071343 |
| r004_c001 | M1 | 0.005830552843 | 0.9941694472 | 0 | 0.005284627279 | 0.9934777154 |
| r004_c006 | T_native | 0.003709581163 | 0.9859381782 | 1.864963108e-05 | 0.003589206272 | 0.9857296414 |
| r004_c006 | B0 | 0.003680759006 | 0.996319241 | 0 | 0.003595987956 | 0.9960496691 |
| r004_c006 | M1 | 0.005272759332 | 0.9947272407 | 0 | 0.005065917969 | 0.9944712321 |
| r004_c008 | T_native | 0.0002068413628 | 0.03923373752 | 0.9562445747 | 0.0001678466797 | 0.03912862142 |
| r004_c008 | B0 | 7.629394531e-05 | 0.04900953505 | 0.9480980767 | 5.255805122e-05 | 0.04748365614 |
| r004_c008 | M1 | 0.09728834364 | 0.9027116564 | 0.3807678223 | 0.0005679660373 | 0.07001919217 |
| r005_c000 | T_native | 0.0025261773 | 0.9648674859 | 0.01259189182 | 0.002410888672 | 0.9645707872 |
| r005_c000 | B0 | 0.002743191189 | 0.9931844076 | 0.000981648763 | 0.002616034614 | 0.9926571316 |
| r005_c000 | M1 | 0.00474887424 | 0.9952511258 | 0 | 0.004297892253 | 0.994708591 |
| r005_c001 | T_native | 0.003916422526 | 0.9812757704 | 0.001678466797 | 0.003570556641 | 0.9806196425 |
| r005_c001 | B0 | 0.003306070964 | 0.9965464274 | 0 | 0.003043280707 | 0.9954444038 |
| r005_c001 | M1 | 0.005603366428 | 0.9943966336 | 0 | 0.005003187391 | 0.9936472575 |
| r005_c003 | T_native | 0.004586113824 | 0.9854990641 | 0.0009324815538 | 0.00434366862 | 0.9849768745 |
| r005_c003 | B0 | 0.004102918837 | 0.9957241482 | 1.356336806e-05 | 0.003907945421 | 0.9950442844 |
| r005_c003 | M1 | 0.006705390082 | 0.9932946099 | 0 | 0.006188286675 | 0.9926961263 |
| r005_c004 | T_native | 0.00331624349 | 0.9868333605 | 0.0003611246745 | 0.003126356337 | 0.9864705404 |
| r005_c004 | B0 | 0.003158569336 | 0.9968143039 | 0 | 0.003012763129 | 0.9963378906 |
| r005_c004 | M1 | 0.004470825195 | 0.9955291748 | 0 | 0.004182603624 | 0.9952256944 |
| r005_c005 | T_native | 0.002551608615 | 0.992155287 | 8.477105035e-06 | 0.002468532986 | 0.9919908312 |
| r005_c005 | B0 | 0.002392239041 | 0.997607761 | 0 | 0.002315945095 | 0.9974009196 |
| r005_c005 | M1 | 0.003261990017 | 0.99673801 | 0 | 0.003111097548 | 0.9965752496 |
| r005_c006 | T_native | 0.00309753418 | 0.9881863064 | 0.001373291016 | 0.003009372287 | 0.9880337185 |
| r005_c006 | B0 | 0.003009372287 | 0.9963684082 | 0.000240749783 | 0.002941555447 | 0.9961937798 |
| r005_c006 | M1 | 0.004236857096 | 0.9957631429 | 0 | 0.004075792101 | 0.9955613878 |
| r006_c004 | T_native | 0.004821777344 | 0.9868621826 | 9.83344184e-05 | 0.004386054145 | 0.9860331217 |
| r006_c004 | B0 | 0.003479003906 | 0.9964972602 | 0 | 0.003170437283 | 0.9954477946 |
| r006_c004 | M1 | 0.006356133355 | 0.9936438666 | 0 | 0.005745781793 | 0.992948744 |
| r006_c005 | T_native | 0.002328055246 | 0.9916752407 | 0 | 0.0022517613 | 0.9915270124 |
| r006_c005 | B0 | 0.002282278878 | 0.9977046422 | 0 | 0.002225603376 | 0.9975760324 |
| r006_c005 | M1 | 0.003064836775 | 0.9969351632 | 0 | 0.002947126116 | 0.9967934745 |

Contagens e denominadores completos: [hydrology_proxy.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/hydrology_proxy.json).

## 19. Coarse consistency

D3(T_pred)−L_coarse, diagnóstico sem gate de aceitação. Fase D3 do shard/bloco alinhada à origem global; somente células3x3 inteiras dentro de cada core, excluindo células parciais nas bordas simetricamente. Não há preenchimento por B0 fora dos cores.

| Bloco | Modelo | Células | Bias (m) | MAE (m) | Max abs (m) |
| --- | --- | --- | --- | --- | --- |
| r000_c001 | B0 | 63504 | 0.0008928903336 | 0.4300656498 | 6.529106988 |
| r000_c001 | M1 | 63504 | 0.05319010379 | 0.3522046565 | 5.478279809 |
| r000_c002 | B0 | 63504 | 0.001510867019 | 0.4021012356 | 5.059380425 |
| r000_c002 | M1 | 63504 | 0.02612191381 | 0.3395692581 | 3.824172247 |
| r000_c003 | B0 | 63504 | -0.0007145496857 | 0.8503652199 | 7.148756239 |
| r000_c003 | M1 | 63504 | 0.04497142028 | 0.4041010931 | 6.348905985 |
| r000_c005 | B0 | 63504 | 0.002650520135 | 1.186672662 | 11.56344944 |
| r000_c005 | M1 | 63504 | -0.01623791515 | 0.7731994546 | 7.639855454 |
| r000_c006 | B0 | 63504 | -0.00157772558 | 2.198258095 | 18.09652032 |
| r000_c006 | M1 | 63504 | 0.1336786816 | 0.5157543853 | 10.52410594 |
| r002_c002 | B0 | 63504 | -0.001402143502 | 1.923870858 | 17.26325141 |
| r002_c002 | M1 | 63504 | 0.06775770111 | 0.6926517376 | 11.05774542 |
| r002_c008 | B0 | 63504 | 0 | 0 | 0 |
| r002_c008 | M1 | 63504 | -0.004838261328 | 0.006956879096 | 0.0684862454 |
| r003_c005 | B0 | 63504 | -0.001039396652 | 2.09560995 | 14.8219401 |
| r003_c005 | M1 | 63504 | 0.01508507675 | 1.326830006 | 11.55313453 |
| r004_c000 | B0 | 63504 | 0.002809213506 | 1.10736524 | 6.779588487 |
| r004_c000 | M1 | 63504 | 0.08602171224 | 0.3856668178 | 5.821779893 |
| r004_c001 | B0 | 63504 | 3.6339741e-05 | 0.9305341055 | 7.321139865 |
| r004_c001 | M1 | 63504 | -0.01195263718 | 0.575056884 | 5.327313629 |
| r004_c006 | B0 | 63504 | 0.00508319852 | 3.033362381 | 13.87660048 |
| r004_c006 | M1 | 63504 | 0.1045031595 | 0.8164806165 | 9.32404233 |
| r004_c008 | B0 | 63504 | 0.0004579132434 | 0.0795295712 | 12.95053548 |
| r004_c008 | M1 | 63504 | -0.007518769103 | 0.0696556228 | 11.66770445 |
| r005_c000 | B0 | 63504 | -0.0002583154809 | 1.27306633 | 9.41518826 |
| r005_c000 | M1 | 63504 | 0.0931162286 | 0.4500339685 | 7.897704788 |
| r005_c001 | B0 | 63504 | 0.0009295020725 | 1.003032963 | 8.929694282 |
| r005_c001 | M1 | 63504 | -0.03281590008 | 0.6357293881 | 7.257616993 |
| r005_c003 | B0 | 63504 | -0.001434287353 | 1.145270764 | 21.0660536 |
| r005_c003 | M1 | 63504 | 0.05475823686 | 0.5639927015 | 20.40002387 |
| r005_c004 | B0 | 63504 | 0.003906810281 | 1.611273374 | 22.35506185 |
| r005_c004 | M1 | 63504 | -0.0570906357 | 1.078698473 | 13.9818427 |
| r005_c005 | B0 | 63504 | -0.002727518156 | 1.787335396 | 14.90323893 |
| r005_c005 | M1 | 63504 | 0.004361569255 | 1.075373387 | 13.16558199 |
| r005_c006 | B0 | 63504 | -0.003476275618 | 2.794706066 | 14.69289822 |
| r005_c006 | M1 | 63504 | 0.121952273 | 0.7125897056 | 8.810615825 |
| r006_c004 | B0 | 63504 | -0.002935441744 | 1.541939929 | 19.2919515 |
| r006_c004 | M1 | 63504 | 0.04167963331 | 0.7605083568 | 12.666099 |
| r006_c005 | B0 | 49392 | -0.0002761432755 | 2.193565116 | 20.02593316 |
| r006_c005 | M1 | 49392 | 0.02995322225 | 1.171760242 | 12.26777256 |

[coarse_consistency.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/coarse_consistency.json).

## 20. Residual distribution

Residual previsto e target em metros sem clipping; estatísticas por bloco e pooled explicitamente descritivo.

| Split | Residual | Mean | Mean abs | Std | RMS | Min | Max | |R|>50 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DEV | predicted | 0.02955506222 | 0.931797142 | 1.511549534 | 1.511838449 | -13.34750271 | 14.45904852 | 0 |
| DEV | target | -0.0001098628323 | 1.629877285 | 2.711616674 | 2.711616676 | -32.99902344 | 35.37188721 | 0 |
| PROXY_EVAL | predicted | 0.03646000754 | 1.177311851 | 1.867540783 | 1.867896654 | -18.2439029 | 15.10595508 | 0 |
| PROXY_EVAL | target | -0.0005909842399 | 2.053167855 | 3.337468673 | 3.337468725 | -45.41644287 | 48.89605713 | 0 |

EVAL mean_abs macro (peso igual por bloco): predicted=1.181821912352014; target=2.0678525004440447. Quantis, frações de sinal e erro residual MAE/RMSE DEV/EVAL em [residual_distributions.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/residual_distributions.json).

| Checkpoint selecionado | MAE residual macro (m) | RMSE residual macro (m) |
| --- | --- | --- |
| DEV | 1.256188099 | 1.860389952 |
| PROXY_EVAL | 1.56542985 | 2.221718422 |

## 21. Gates

| Componente de acurácia | Cumpriu |
| --- | --- |
| macro_MAE | True |
| macro_RMSE | True |
| median_5percent | False |
| fraction_70percent | True |
| bootstrap_upper | True |
| baseline_zero | False |

PROXY_ACCURACY_GATE=FAIL; PROXY_STRUCTURAL_GATE=PASS. [proxy_acceptance_gates.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/proxy_acceptance_gates.json). Todos os thresholds foram congelados antes do treino. Falha decisiva: r002_c008 tem MAE B0=0 e MAE M1=0.007595409377389508 m. O contrato exige M1=0 nesse caso. A melhora relativa desse bloco é indefinida; a mediana relativa dos 20 pares permanece null/NOT_ASSESSABLE, impedindo o gate de 5%. Nenhum epsilon, remoção do bloco ou substituição por mediana de subconjunto foi aplicado. r000_c002 também regrediu: MAE B0=0.5449062070498863 m, M1=0.5590762848940672 m (−2.60046% de melhora relativa). Os outros 18 blocos melhoraram. [gate_failure_explanation.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/gate_failure_explanation.json).

## 22. Model result

**REJECT_PROXY**. Checkpoint **EXPERIMENTAL_PROXY_ONLY**. Sem tentativa de consertar M1 nesta execução, sem novo checkpoint EVAL. Claims limitados à tarefa proxy scale-recursive regional.

Todos os campos obrigatórios da seção66 do pedido:

```json
{
  "I09_CONTRACT_AUTHENTICATED": true,
  "TRAINING_STATUS": "COMPLETED",
  "MODEL_ID": "deepdem-fabdem-s2-v1.1-proxy3x-m1",
  "TRAINING_DEVICE": "cpu",
  "BATCH_SIZE": 16,
  "TRAIN_PATCHES": 1201,
  "DEV_PATCHES": 272,
  "EVAL_PATCHES": 712,
  "EPOCHS_EXECUTED": 30,
  "OPTIMIZER_STEPS": 2280,
  "EARLY_STOPPING": false,
  "BEST_EPOCH": 30,
  "BEST_DEV_NORMALIZED_MAE": 0.38343022736950594,
  "SELECTED_CHECKPOINT_SHA256": "4fddb3ede05801ccf33599b968e7822f16c15503fe331e7fad7bd75da2f3742e",
  "PROXY_EVAL_MODEL_EVALUATIONS": 1,
  "MACRO_MAE_B0": 2.0678525004440447,
  "MACRO_MAE_M1": 1.5654298496868058,
  "MACRO_RMSE_B0": 2.938093143432936,
  "MACRO_RMSE_M1": 2.2217184223945923,
  "MEDIAN_BLOCK_RELATIVE_MAE_IMPROVEMENT": null,
  "EVAL_BLOCKS_IMPROVED": "18 / 20",
  "EVAL_BLOCK_IMPROVEMENT_FRACTION": 0.9,
  "BOOTSTRAP_MAE_DIFF_CI95": [
    -0.6946581456311237,
    -0.3253307063372203
  ],
  "BOOTSTRAP_RMSE_DIFF_CI95": [
    -0.9590570959968078,
    -0.48985062154784637
  ],
  "PROXY_ACCURACY_GATE": "FAIL",
  "PROXY_STRUCTURAL_GATE": "PASS",
  "HYDROLOGY_PROXY": "PROXY_HYDROLOGIC_CONSISTENCY_DESCRIPTIVE_ONLY",
  "COARSE_CONSISTENCY": "DIAGNOSTIC_ONLY",
  "R_PRED_MEAN_ABS_M": 1.181821912352014,
  "R_TARGET_MEAN_ABS_M": 2.0678525004440447,
  "CHANNEL7_LIMITATION": "DEGENERATE_ALL_VALID",
  "MODEL_RESULT": "REJECT_PROXY",
  "TRAINED_CHECKPOINT": "EXPERIMENTAL_PROXY_ONLY",
  "PRODUCTION_CHANGE": false,
  "TRANSFER_30_TO_10_EXECUTED": false,
  "NEXT_STAGE": "S02_I11_PROXY_TRAINING_DIAGNOSIS",
  "CLAIM_SCOPE": "SCALE_RECURSIVE_PROXY_TRAINING_AND_SEALED_EVALUATION_ONLY"
}
```

## 23. Checkpoint provenance

[selected_checkpoint_metadata.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/selected_checkpoint_metadata.json) preenche todos os campos do schema I08 (validação integral de sua projeção exata), com extensões I10 explícitas para baseline/script/corpus/norm e execução. Metadados dentro de cada checkpoint registram o estado daquela época; sidecar final acrescenta epochs_executed total e métricas seladas sem reescrever o .pt. training_commit é baseline do repositório, não commit da implementação I10. SHA do script e cópia executed_training_script autenticam a implementação. SMP/Python/Torch/NumPy e threading em environment.json.

## 24. Limitations

channel7 was constant one on proxy TRAIN corpus; behavior for mask=0 was not learned from empirical TRAIN examples and is guarded operationally.

Channel7 TRAIN=DEGENERATE_ALL_VALID. Não se aprendeu mask=0 empiricamente. Sem holes sintéticos/augmentation, referência altimétrica independente, datum vertical autenticado, demonstração 30→10, claim de DTM produtivo, LiDAR, drainage accuracy ou generalização fora do mosaico regional. Seleção e inferência CPU deterministas nesta configuração de bibliotecas. Bordas dos patches usam contexto predito pelo mesmo forward160; cores únicos, sem blending/guard50. Coarse diagnóstico possui suporte interior3x3 descrito na seção19. RMSE DEV por época não coletado; escopo diagnóstico final aprovado explicitamente pelo usuário em history_diagnostic_scope.json. MAE DEV de seleção preservado integralmente.

## 25. Compute

Python 3.12.4 (tags/v3.12.4:8e8a4ba, Jun  6 2024, 19:30:16) [MSC v.1940 64 bit (AMD64)]; Torch 2.13.0+cpu, SMP 0.5.0, NumPy 2.4.6; CPU Intel64 Family 6 Model 151 Stepping 5, GenuineIntel (12 lógicos), torch_threads=1/interop=1. Treino+DEV+checkpoint: 9974.55s. RSS e peak RSS por época em training_history; logs de todos os batches preservados. Sem mudança de threading, batch ou dispositivo após o primeiro step.

## 26. Validation

Ruff=PASS (repository); format --check=PASS (257 files); I10=40 passed (post EVAL); suíte completa=716 passed, 1 skipped (post EVAL); git diff --check=PASS. Manifest inicial protege 14834 arquivos S01/I01–I09, código produtivo rastreado, checkpoint legado e source. A fase verify revalida todas essas identidades, corpus ativo, script, selected checkpoint e predições, contagem/cobertura EVAL e publica active_run somente depois de concluir audit/manifest. [final_validation.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/final_validation.json); [manifest_before.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/manifest_before.json); [artifact_audit.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/artifact_audit.json); [manifest_after.json](C:/Users/perrut/OneDrive/Documentos/GitHub/fabdem_sr_10m_saas_webservice/outputs/diagnostics/S02-I10-first-proxy-training/run01/manifest_after.json).

## 27. Next stage

`S02_I11_PROXY_TRAINING_DIAGNOSIS`. Não iniciada automaticamente. Produção preservada; nenhuma transferência30→10, commit ou push nesta etapa.
