"""Ingestão do SCR.data (Banco Central) para a camada bruta.

Uso, na raiz do repositório:
    python ingestion/ingerir_scr_data.py                 (V2, de 2012 até o ano atual)
    python ingestion/ingerir_scr_data.py --desde 2024    (só os anos mais recentes)
    python ingestion/ingerir_scr_data.py --versao 1      (V1, parada em jun/2025)

Para cada ano, o script:
    1. pergunta ao site do BCB se o ZIP mudou desde a última vez;
    2. se mudou, baixa e compara o hash SHA-256 com o do manifesto;
    3. guarda a versão nova sem apagar a antiga e anota no manifesto;
    4. converte cada CSV mensal em Parquet, com todas as colunas em texto.

Rodar duas vezes seguidas não muda nada (idempotência, ADR-003).
"""

import argparse
import csv
import hashlib
import io
import os
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq
import requests

PASTA_RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
TAMANHO_PEDACO = 1024 * 1024  # 1 MB
TEMPO_LIMITE = 60  # segundos sem resposta do servidor

# O que muda entre as duas versões publicadas pelo BCB (ADR-001).
VERSOES = {
    "1": {
        "arquivo": "planilha_{ano}.zip",
        "colunas_obrigatorias": {"data_base", "uf", "cliente", "modalidade", "carteira_ativa"},
    },
    "2": {
        "arquivo": "scrdata_{ano}.zip",
        "colunas_obrigatorias": {
            "data_base", "uf", "segmento", "cliente", "cnae_ocupacao", "porte", "modalidade",
            "submodalidade", "origem", "indexador", "numero_de_operacoes", "carteira_a_vencer",
            "carteira_vencida", "carteira_ativa", "carteira_inadimplencia", "ativo_problematico",
        },
    },
}
URL_BASE = "https://www.bcb.gov.br/pda/desig/"

COLUNAS_MANIFESTO = [
    "arquivo", "descricao", "baixado_em", "sha256", "url", "vigente",
    "arquivo_local", "etag", "last_modified", "tamanho_bytes",
]


# ---------------------------------------------------------------- manifesto

def ler_manifesto(caminho):
    if not caminho.exists():
        return []
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def gravar_manifesto(caminho, linhas):
    # Grava num arquivo temporário e troca no final: se o computador desligar no
    # meio, o manifesto antigo continua inteiro.
    temporario = caminho.with_suffix(".tmp")
    # utf-8-sig e ";" fazem o Excel em português abrir o arquivo corretamente.
    with open(temporario, "w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, COLUNAS_MANIFESTO, delimiter=";", lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(linhas)
    os.replace(temporario, caminho)


def linha_vigente(linhas, arquivo):
    for linha in linhas:
        if linha["arquivo"] == arquivo and linha["vigente"] == "sim":
            return linha
    return None


# ----------------------------------------------------------------- download

def calcular_sha256(caminho):
    """Impressão digital do arquivo, lida em pedaços para não encher a memória."""
    sha = hashlib.sha256()
    with open(caminho, "rb") as f:
        while pedaco := f.read(TAMANHO_PEDACO):
            sha.update(pedaco)
    return sha.hexdigest()


def consultar_servidor(url):
    """Lê só o cabeçalho do arquivo no site (HEAD). Devolve None se ele não existe."""
    resposta = requests.head(url, timeout=TEMPO_LIMITE, allow_redirects=True)
    if resposta.status_code == 404:
        return None
    resposta.raise_for_status()
    # O site do BCB às vezes responde "Requisição inválida!" com código 200 (sucesso).
    if "text/html" in resposta.headers.get("Content-Type", ""):
        raise ValueError("o site do BCB devolveu uma página de erro; rode o script de novo")
    return {
        "etag": resposta.headers.get("ETag", ""),
        "last_modified": resposta.headers.get("Last-Modified", ""),
        "tamanho_bytes": resposta.headers.get("Content-Length", ""),
    }


def baixar(url, destino):
    with requests.get(url, stream=True, timeout=TEMPO_LIMITE) as resposta:
        resposta.raise_for_status()
        with open(destino, "wb") as f:
            for pedaco in resposta.iter_content(TAMANHO_PEDACO):
                f.write(pedaco)


def conferir_zip(caminho):
    """Impede que um download corrompido vire a versão vigente."""
    if not zipfile.is_zipfile(caminho):
        raise ValueError("o arquivo baixado não é um ZIP válido")
    with zipfile.ZipFile(caminho) as z:
        if (corrompido := z.testzip()) is not None:
            raise ValueError(f"ZIP corrompido em {corrompido}")


def atualizar_zip(versao, ano, pasta):
    """Garante que o ZIP vigente do ano está no disco e anotado no manifesto.

    Devolve (situação, linha vigente do manifesto).
    """
    arquivo = VERSOES[versao]["arquivo"].format(ano=ano)
    url = URL_BASE + arquivo
    caminho_manifesto = pasta / "manifesto.csv"
    linhas = ler_manifesto(caminho_manifesto)
    atual = linha_vigente(linhas, arquivo)
    if atual and not (pasta / atual["arquivo_local"]).exists():
        atual = None  # está no manifesto, mas o ZIP sumiu do disco: baixa de novo

    servidor = consultar_servidor(url)
    if servidor is None:
        return "indisponivel", None

    # Só confia no cabeçalho se o servidor informou uma data ou um ETag.
    tem_impressao = servidor["etag"] or servidor["last_modified"]
    if atual and tem_impressao and all(atual[campo] == servidor[campo] for campo in servidor):
        return "sem mudança", atual

    pasta_zip = pasta / "zip"
    pasta_zip.mkdir(parents=True, exist_ok=True)
    temporario = pasta_zip / f"{arquivo}.tmp"
    baixar(url, temporario)
    conferir_zip(temporario)
    sha256 = calcular_sha256(temporario)

    if atual and atual["sha256"] == sha256:
        # O cabeçalho mudou, mas o conteúdo é o mesmo: mantém o que já temos.
        temporario.unlink()
        atual.update(servidor)
        gravar_manifesto(caminho_manifesto, linhas)
        return "sem mudança", atual

    # O hash vai no nome, então uma versão nova nunca sobrescreve a antiga.
    destino = pasta_zip / f"{Path(arquivo).stem}_{sha256[:12]}.zip"
    os.replace(temporario, destino)

    republicado = any(linha["arquivo"] == arquivo for linha in linhas)
    for linha in linhas:
        if linha["arquivo"] == arquivo:
            linha["vigente"] = "não"
    nova = {
        "arquivo": arquivo,
        "descricao": f"SCR.data versão {versao}, dados mensais de {ano}",
        "baixado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": sha256,
        "url": url,
        "vigente": "sim",
        "arquivo_local": destino.relative_to(pasta).as_posix(),
        **servidor,
    }
    linhas.append(nova)
    gravar_manifesto(caminho_manifesto, linhas)
    return ("nova versão" if republicado else "baixado"), nova


# ------------------------------------------------------------------ parquet

def crc_gravado(caminho_parquet):
    """CRC do CSV que deu origem a este Parquet, guardado dentro do próprio arquivo."""
    if not caminho_parquet.exists():
        return None
    metadados = pq.read_schema(caminho_parquet).metadata or {}
    return metadados.get(b"crc32_csv", b"").decode()


def converter_csv(z, item, destino, versao, linha):
    """Converte um CSV mensal em Parquet sem interpretar nenhum valor (ADR-002)."""
    with z.open(item) as f:
        primeira_linha = f.readline().decode("utf-8-sig")
    colunas = next(csv.reader(io.StringIO(primeira_linha), delimiter=";"))
    faltando = VERSOES[versao]["colunas_obrigatorias"] - set(colunas)
    if faltando:
        raise ValueError(f"{item.filename}: faltam as colunas {sorted(faltando)}")

    linhagem = {
        "_versao_scrdata": versao,
        "_arquivo_zip": linha["arquivo"],
        "_arquivo_csv": Path(item.filename).name,
        "_zip_sha256": linha["sha256"],
        "_ingerido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    esquema = pa.schema(
        [(nome, pa.string()) for nome in [*colunas, *linhagem]],
        metadata={"crc32_csv": str(item.CRC)},
    )

    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(".tmp")
    total = 0
    with z.open(item) as f:
        leitor = pa_csv.open_csv(
            f,
            parse_options=pa_csv.ParseOptions(delimiter=";"),
            # Tudo como texto; campo vazio continua vazio, não vira nulo.
            convert_options=pa_csv.ConvertOptions(
                column_types={nome: pa.string() for nome in colunas},
                strings_can_be_null=False,
            ),
        )
        with pq.ParquetWriter(temporario, esquema) as escritor:
            for bloco in leitor:  # um bloco por vez, para não encher a memória
                extras = [pa.repeat(valor, len(bloco)) for valor in linhagem.values()]
                escritor.write_batch(pa.record_batch([*bloco.columns, *extras], schema=esquema))
                total += len(bloco)
    os.replace(temporario, destino)
    return total


def atualizar_parquet(versao, ano, linha, pasta):
    """Deixa os Parquets do ano iguais ao ZIP vigente, reescrevendo só o que mudou."""
    pasta_ano = pasta / "parquet" / f"v{versao}" / f"ano={ano}"
    esperados = set()
    with zipfile.ZipFile(pasta / linha["arquivo_local"]) as z:
        itens = [i for i in z.infolist() if i.filename.lower().endswith(".csv")]
        if not itens:
            raise ValueError(f"{linha['arquivo']}: nenhum CSV dentro do ZIP")
        for item in itens:
            destino = pasta_ano / f"{Path(item.filename).stem}.parquet"
            esperados.add(destino.name)
            if crc_gravado(destino) == str(item.CRC):
                continue
            total = converter_csv(z, item, destino, versao, linha)
            print(f"      {destino.name}: {total:,} linhas".replace(",", "."))

    # Um mês que saiu do ZIP vigente não pode continuar na camada bruta.
    # Nada se perde: o ZIP antigo, de onde ele veio, continua guardado.
    for sobra in pasta_ano.glob("*.parquet"):
        if sobra.name not in esperados:
            sobra.unlink()
            print(f"      {sobra.name}: removido, não existe no ZIP vigente")


# ---------------------------------------------------------------- principal

def ingerir(versao, desde, ate, pasta=PASTA_RAW):
    """Processa cada ano e devolve a quantidade de anos com erro."""
    erros = 0
    for ano in range(desde, ate + 1):
        try:
            situacao, linha = atualizar_zip(versao, ano, pasta)
            print(f"{ano}: {situacao}")
            if linha:
                atualizar_parquet(versao, ano, linha, pasta)
        except (requests.RequestException, OSError, ValueError, pa.ArrowException) as erro:
            # Um ano com problema não impede os outros; rodar de novo tenta só o que faltou.
            erros += 1
            print(f"{ano}: ERRO: {erro}")
    return erros


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingestão do SCR.data para data/raw")
    parser.add_argument("--desde", type=int, default=2012, help="primeiro ano (padrão: 2012)")
    parser.add_argument("--ate", type=int, default=datetime.now().year, help="último ano (padrão: atual)")
    parser.add_argument("--versao", choices=["1", "2"], default="2", help="versão do SCR.data (padrão: 2)")
    opcoes = parser.parse_args()
    sys.exit(1 if ingerir(opcoes.versao, opcoes.desde, opcoes.ate) else 0)
