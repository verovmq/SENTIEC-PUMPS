"""Configuración común de los tests."""

import pytest


@pytest.fixture(autouse=True)
def autoguardado_temporal(tmp_path, monkeypatch):
    """El autoguardado de los tests va a una carpeta temporal, nunca al de la usuaria."""
    monkeypatch.setenv("BOMBAS_DATOS", str(tmp_path / "datos"))
