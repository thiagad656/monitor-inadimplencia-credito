"""Testes da ingestão com um servidor local no lugar do BCB (não usam a internet)."""

import os
import sys
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
import ingerir_scr_data as scr  # noqa: E402

COLUNAS = sorted(scr.VERSOES["2"]["colunas_obrigatorias"])


class ServidorSilencioso(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture
def site(tmp_path, monkeypatch):
    """Pasta que faz o papel do site do BCB."""
    pasta_site = tmp_path / "site"
    pasta_site.mkdir()
    servidor = ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(ServidorSilencioso, directory=str(pasta_site))
    )
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setattr(scr, "URL_BASE", f"http://127.0.0.1:{servidor.server_port}/")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield pasta_site
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture
def raw(tmp_path):
    return tmp_path / "raw"


def publicar(site, meses):
    """Publica um ZIP de 2024. `meses` é {"202401": valor da carteira_ativa}."""
    with zipfile.ZipFile(site / "scrdata_2024.zip", "w") as z:
        for mes, valor in meses.items():
            campos = {c: "x" for c in COLUNAS}
            campos.update(carteira_ativa=valor, numero_de_operacoes="<= 15", uf="")
            linhas = [";".join(COLUNAS), ";".join(f'"{campos[c]}"' for c in COLUNAS)]
            z.writestr(f"scrdata_{mes}.csv", "\ufeff" + "\n".join(linhas) + "\n")


def manifesto(raw):
    return scr.ler_manifesto(raw / "manifesto.csv")


def fotografia(raw):
    """Conteúdo e horário de cada arquivo, para saber se algo foi reescrito."""
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in raw.rglob("*") if p.is_file()}


def test_rodar_duas_vezes_nao_muda_nada(site, raw):
    publicar(site, {"202401": "1,5", "202402": "2,5"})
    assert scr.ingerir("2", 2024, 2024, raw) == 0
    antes = fotografia(raw)
    assert scr.ingerir("2", 2024, 2024, raw) == 0
    assert fotografia(raw) == antes


def test_valores_ficam_como_texto_original(site, raw):
    publicar(site, {"202401": "1234,50"})
    scr.ingerir("2", 2024, 2024, raw)
    arquivo = raw / "parquet" / "v2" / "ano=2024" / "scrdata_202401.parquet"
    linha = pq.read_table(arquivo, partitioning=None).to_pylist()[0]
    assert linha["carteira_ativa"] == "1234,50"
    assert linha["numero_de_operacoes"] == "<= 15"
    assert linha["uf"] == ""
    assert linha["_zip_sha256"] == manifesto(raw)[0]["sha256"]


def test_republicacao_guarda_a_antiga_e_reescreve_so_o_mes_alterado(site, raw):
    publicar(site, {"202401": "1", "202402": "2"})
    scr.ingerir("2", 2024, 2024, raw)
    pasta_ano = raw / "parquet" / "v2" / "ano=2024"
    janeiro = (pasta_ano / "scrdata_202401.parquet").stat().st_mtime_ns

    publicar(site, {"202401": "1", "202402": "999"})
    assert scr.ingerir("2", 2024, 2024, raw) == 0

    assert [linha["vigente"] for linha in manifesto(raw)] == ["não", "sim"]
    assert len(list((raw / "zip").glob("*.zip"))) == 2
    assert (pasta_ano / "scrdata_202401.parquet").stat().st_mtime_ns == janeiro
    fevereiro = pq.read_table(pasta_ano / "scrdata_202402.parquet", partitioning=None)
    assert fevereiro["carteira_ativa"].to_pylist() == ["999"]


def test_mesmo_conteudo_com_data_nova_nao_cria_versao(site, raw):
    publicar(site, {"202401": "1"})
    scr.ingerir("2", 2024, 2024, raw)
    os.utime(site / "scrdata_2024.zip", (1_000_000_000, 1_000_000_000))
    assert scr.ingerir("2", 2024, 2024, raw) == 0
    assert len(manifesto(raw)) == 1


@pytest.mark.parametrize("estrago", [b"isto nao e um zip", None])
def test_download_corrompido_nao_substitui_a_versao_vigente(site, raw, estrago):
    publicar(site, {"202401": "1"})
    scr.ingerir("2", 2024, 2024, raw)
    antes = manifesto(raw)
    zip_site = site / "scrdata_2024.zip"
    # None: troca um byte dentro do ZIP, que continua com a mesma cara e o mesmo tamanho.
    zip_site.write_bytes(estrago or zip_site.read_bytes().replace(b'"1"', b'"7"'))
    os.utime(zip_site, (1_000_000_000, 1_000_000_000))  # data diferente no site
    assert scr.ingerir("2", 2024, 2024, raw) == 1
    assert manifesto(raw) == antes


def test_ano_nao_publicado_nao_e_erro(site, raw):
    assert scr.ingerir("2", 1999, 1999, raw) == 0
    assert manifesto(raw) == []


def test_pagina_html_com_codigo_200_e_erro(site, raw, monkeypatch):
    publicar(site, {"202401": "1"})
    monkeypatch.setitem(ServidorSilencioso.extensions_map, ".zip", "text/html")
    assert scr.ingerir("2", 2024, 2024, raw) == 1
    assert manifesto(raw) == []


def test_coluna_obrigatoria_ausente_e_erro(site, raw):
    with zipfile.ZipFile(site / "scrdata_2024.zip", "w") as z:
        z.writestr("scrdata_202401.csv", "data_base;uf\n2024-01-31;SP\n")
    assert scr.ingerir("2", 2024, 2024, raw) == 1
    assert not list(raw.rglob("*.parquet"))
