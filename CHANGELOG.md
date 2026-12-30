# Changelog

Todas as mudanças relevantes deste projeto devem ser registradas neste arquivo.

O formato segue a ideia de `Keep a Changelog`, com versionamento separado para produto, API, modelo e pipeline quando aplicável.

## Unreleased

### Added

- Comando `scripts/gerar_mdt_hidro.py`: a partir de um MDT de 30 m, gera o MDT final de 10 m, a bicúbica e a drenagem vetorial, com o método congelado da versão 3.
- Extra de instalação `hydro` com as dependências do comando.
- Documentação operacional de instalação local, uso da API/UI, operação e troubleshooting.
- Data card para FABDEM, Sentinel-2, fixtures e referências opcionais.
- Política de releases com versionamento de API, modelo e pipeline.
- Decisão go/no-go assinável para beta fechado.

### Changed

- README reescrito para quem usa a ferramenta; a documentação do serviço web passou para `docs/SAAS_WEB_SERVICE.md`.
- A drenagem é gravada com `pyogrio`, sem depender do `ogr2ogr`.
- Os experimentos S01 e S02 da V1.1 não entram na `main`: dependem de dados locais e seguem na branch `feature/hydrology-sr-v1.1`.
- README passa a apontar para guias operacionais, governança e limitações antes de comandos de produção.

### Security

- Release policy exige security scan verde ou achados aceitos documentados.

### Breaking changes

- Nenhum breaking change registrado para o beta documental S12.

## 0.1.0-beta.0

### Added

- Estrutura inicial do SaaS DTM-SR com API, worker fake, validação geoespacial, artifacts, UI MVP, segurança, Docker, benchmark científico e documentação de governança.
