# Limitações por domínio geomorfológico

## Status de evidência

O beta fechado não possui evidência suficiente para declarar ganho generalizado em todos os domínios geomorfológicos. O uso deve ser restringido a avaliação exploratória até que benchmarks regionais sejam executados e publicados.

## Domínios com suporte apenas por fixture

| Domínio | Evidência atual | Uso permitido no beta |
|---|---|---|
| Fixture sintética pequena | Testes determinísticos e dry-run | Validar pipeline, não validar ciência |
| Recorte FABDEM real enviado pelo usuário | Validação de formato e QA estrutural | Avaliação exploratória com revisão humana |

## Domínios sem evidência suficiente

- Planícies aluviais extensas.
- Áreas úmidas e várzeas sazonalmente inundáveis.
- Manguezais e zonas costeiras baixas.
- Áreas urbanas densas com viés residual de edificação.
- Encostas com sombra persistente em Sentinel-2.
- Florestas densas com forte desacoplamento entre textura óptica e terreno.
- Áreas agrícolas com padrão espectral que pode parecer microrelevo.
- Regiões com datum vertical ou referência altimétrica incompatível.

## Regras de claim

- Não declarar `MDT verdadeiro de 10 m`.
- Não declarar equivalência a LiDAR.
- Não declarar melhoria hidrológica sem referência adequada.
- Não extrapolar resultado de fixture para domínio regional.
- Toda melhoria deve citar baseline, métrica, domínio e versão do pipeline.

## Recomendação de uso

Quando o benchmark downstream não melhora ou a referência é ausente, o uso deve ser restringido a triagem visual, QA exploratório e geração de hipótese. O relatório deve recomendar validação independente antes de qualquer uso operacional.
