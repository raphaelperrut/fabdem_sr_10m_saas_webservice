"""Tests for the MVP UX documentation contract."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UX_DOC = ROOT / "docs" / "06_UI_UX.md"
FLOW_DOC = ROOT / "docs" / "ux" / "MVP_THREE_STEP_FLOW.md"
CHECKLIST_DOC = ROOT / "docs" / "ux" / "UX_REVIEW_CHECKLIST.md"
EXPLORATORY_DOC = ROOT / "docs" / "ux" / "EXPLORATORY_TEST_WITH_FIXTURE.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_ux_flow_has_exactly_three_visible_steps() -> None:
    text = _read(FLOW_DOC)

    assert "## Etapa 1: enviar MDT" in text
    assert "## Etapa 2: acompanhar processamento" in text
    assert "## Etapa 3: baixar resultados" in text
    assert "até três etapas visíveis" in text
    assert "Não há tela de configuração avançada no MVP" in text


def test_ux_microcopy_does_not_promise_true_10m_dtm() -> None:
    combined_text = "\n".join(_read(path) for path in (UX_DOC, FLOW_DOC)).lower()
    forbidden_promises = {
        "gera um mdt verdadeiro de 10 m",
        "produz um mdt verdadeiro de 10 m",
        "é um mdt verdadeiro de 10 m",
        "substitui levantamento lidar",
        "tem precisão equivalente a lidar",
        "dispensa validação local em uso crítico",
        "mdt oficial de 10 m garantido",
    }

    for forbidden in forbidden_promises:
        assert forbidden not in combined_text

    assert "produto derivado" in combined_text
    assert "experimental" in combined_text
    assert "não substitui lidar" in combined_text or "não deve ser interpretado" in combined_text


def test_ux_states_include_error_next_actions() -> None:
    text = _read(UX_DOC)
    required_states = {
        "`empty`",
        "`validating`",
        "`queued`",
        "`processing`",
        "`completed`",
        "`recoverable_failure`",
        "`blocking_failure`",
    }

    for state in required_states:
        assert state in text

    assert "Próxima ação" in text
    assert "código técnico" in text


def test_ux_review_checklist_exists() -> None:
    text = _read(CHECKLIST_DOC)

    assert "O usuário cria um job em até três etapas visíveis" in text
    assert "A interface não promete MDT oficial de 10 m" in text
    assert "Cada erro mostra código técnico, causa provável e próxima ação" in text


def test_exploratory_fixture_script_is_documented() -> None:
    text = _read(EXPLORATORY_DOC)

    assert "Fixture raster válida" in text or "fixture raster válida" in text
    assert "Provider Sentinel fake" in text
    assert "Repetir com fixture inválida" in text
    assert "Nenhum detalhe interno de storage" in text
