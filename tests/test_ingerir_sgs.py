"""Testes da ingestão do SGS com um servidor local no lugar do BCB (não usam a internet)."""

import json
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))
import ingerir_sgs as sgs  # noqa: E402

PAGINA_DE_ERRO = "<html><title>Requisição inválida!</title></html>"


@pytest.fixture
def bcb(monkeypatch):
    """Servidor que devolve as respostas da lista, uma por pedido; a última se repete."""
    respostas = []
    pedidos = []

    class Servidor(BaseHTTPRequestHandler):
        def do_GET(self):
            pedidos.append(self.path)
            corpo = respostas.pop(0) if len(respostas) > 1 else respostas[0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(corpo.encode())

        def log_message(self, *args):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setattr(sgs, "URL_BASE", f"http://127.0.0.1:{servidor.server_port}/")
    monkeypatch.setattr(sgs, "PAUSA", 0)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    servidor.publicar = lambda *corpos: respostas.__setitem__(slice(None), corpos)
    servidor.pedidos = pedidos
    yield servidor
    servidor.shutdown()
    servidor.server_close()


@pytest.fixture
def relogio(monkeypatch):
    def acertar(*partes):
        monkeypatch.setattr(sgs, "agora", lambda: datetime(*partes, tzinfo=timezone.utc))
    acertar(2026, 12, 26, 15)
    return acertar


@pytest.fixture
def raw(tmp_path, relogio):
    return tmp_path / "raw"


def serie(**valores):
    """serie(m11="13.65") vira a resposta do BCB para 01/11/2026."""
    return json.dumps([{"data": f"01/{m[1:]}/2026", "valor": v} for m, v in valores.items()])


def manifesto(raw):
    return sgs.ler_manifesto(raw / "manifesto.csv")


def parquet(raw, nome="sgs_4189"):
    return pq.read_table(raw / "parquet" / "sgs" / f"{nome}.parquet").to_pylist()


def fotografia(raw):
    return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in raw.rglob("*") if p.is_file()}


def test_rodar_duas_vezes_nao_muda_nada(bcb, raw):
    bcb.publicar(serie(m11="13.65", m12="13.65"))
    assert sgs.ingerir(["4189"], raw) == 0
    antes = fotografia(raw)
    assert sgs.ingerir(["4189"], raw) == 0
    assert fotografia(raw) == antes


def test_valores_ficam_como_texto_original(bcb, raw):
    bcb.publicar(serie(m10="13.650", m11=""))
    sgs.ingerir(["4189"], raw)
    linhas = parquet(raw)
    assert [linha["valor"] for linha in linhas] == ["13.650", ""]
    assert linhas[0]["data"] == "01/10/2026"
    assert linhas[0]["_json_sha256"] == manifesto(raw)[0]["sha256"]


def test_mes_corrente_e_parcial(bcb, raw):
    bcb.publicar(serie(m11="13.65", m12="13.65"))
    sgs.ingerir(["4189"], raw)
    assert [linha["_parcial"] for linha in parquet(raw)] == ["não", "sim"]


@pytest.mark.parametrize("hora_utc, esperado", [
    ((2027, 1, 1, 2), "sim"),  # 23h de 31/12 em Brasília
    ((2027, 1, 1, 4), "não"),  # 1h de 01/01 em Brasília
])
def test_virada_do_mes_segue_o_horario_de_brasilia(bcb, raw, relogio, hora_utc, esperado):
    relogio(*hora_utc)
    bcb.publicar(serie(m12="13.65"))
    sgs.ingerir(["4189"], raw)
    assert parquet(raw)[0]["_parcial"] == esperado


def test_mesmo_numero_deixa_de_ser_parcial_quando_o_mes_termina(bcb, raw, relogio):
    bcb.publicar(serie(m12="13.65"))
    sgs.ingerir(["4189"], raw)
    relogio(2027, 1, 5, 15)
    sgs.ingerir(["4189"], raw)
    assert parquet(raw)[0]["_parcial"] == "não"
    assert len(manifesto(raw)) == 1
    assert manifesto(raw)[0]["baixado_em"].startswith("2027-01-05")


def test_revisao_guarda_a_versao_antiga(bcb, raw, capsys):
    bcb.publicar(serie(m10="5.1"))
    sgs.ingerir(["4189"], raw)
    bcb.publicar(serie(m10="5.2", m11="5.0"))
    sgs.ingerir(["4189"], raw)
    assert [linha["vigente"] for linha in manifesto(raw)] == ["não", "sim"]
    assert len(list((raw / "json").glob("*.json"))) == 2
    assert [linha["valor"] for linha in parquet(raw)] == ["5.2", "5.0"]
    assert "1 datas novas, 1 revisadas, 0 removidas (revisadas: 01/10/2026)" in capsys.readouterr().out


def test_pagina_de_erro_passageira_e_resolvida_com_nova_tentativa(bcb, raw):
    bcb.publicar(PAGINA_DE_ERRO, serie(m11="13.65"))
    assert sgs.ingerir(["4189"], raw) == 0
    assert len(bcb.pedidos) == 2


@pytest.mark.parametrize("resposta", [
    PAGINA_DE_ERRO,
    "[]",
    '{"erro": "x"}',
    '[{"data": "2026-11-01", "valor": "1"}]',
    '[{"data": "01/11/2026", "valor": 1}]',
    '[{"data": "01/11/2026"}]',
    '[{"data": "01/11/2026", "valor": "1"}, {"data": "01/11/2026", "valor": "2"}]',
])
def test_resposta_invalida_nao_substitui_a_versao_vigente(bcb, raw, resposta):
    bcb.publicar(serie(m11="13.65"))
    sgs.ingerir(["4189"], raw)
    antes = fotografia(raw)
    bcb.publicar(resposta)
    assert sgs.ingerir(["4189"], raw) == 1
    assert fotografia(raw) == antes


def test_json_apagado_do_disco_e_restaurado_sem_linha_nova(bcb, raw):
    bcb.publicar(serie(m11="13.65"))
    sgs.ingerir(["4189"], raw)
    antes = manifesto(raw)
    (raw / antes[0]["arquivo_local"]).unlink()
    sgs.ingerir(["4189"], raw)
    assert (raw / antes[0]["arquivo_local"]).exists()
    assert manifesto(raw) == antes


def test_serie_diaria_vem_em_janelas_de_dez_anos(bcb, raw):
    bcb.publicar('[{"data": "26/12/2026", "valor": "13.75"}, {"data": "27/01/2027", "valor": "13.75"}]')
    assert sgs.ingerir(["432"], raw) == 0
    assert [linha["arquivo"] for linha in manifesto(raw)] == [
        "sgs_432_2012_2021.json", "sgs_432_2022_2031.json",
    ]
    assert "dataInicial=01/01/2022&dataFinal=31/12/2031" in bcb.pedidos[1]


def test_manifesto_do_scr_data_e_preservado(bcb, raw):
    raw.mkdir()
    do_scr = {c: "x" for c in ("descricao", "baixado_em", "sha256", "url", "arquivo_local",
                               "etag", "last_modified", "tamanho_bytes")}
    do_scr.update(arquivo="scrdata_2024.zip", vigente="sim")
    sgs.gravar_manifesto(raw / "manifesto.csv", [do_scr])
    bcb.publicar(serie(m11="13.65"))
    sgs.ingerir(["4189"], raw)
    assert manifesto(raw)[0] == do_scr
    assert len(manifesto(raw)) == 2
