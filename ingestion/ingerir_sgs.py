"""Ingestão das séries do SGS (Banco Central) para a camada bruta.

Uso, na raiz do repositório:
    python ingestion/ingerir_sgs.py                 (todas as séries)
    python ingestion/ingerir_sgs.py --series 4189   (só as séries escolhidas)

Para cada série, o script:
    1. baixa a resposta da API do BCB e confere se ela tem o formato esperado;
    2. compara o hash SHA-256 com o do manifesto;
    3. se mudou, guarda a versão nova sem apagar a antiga e mostra o que mudou;
    4. grava um Parquet com tudo em texto, a data do download e a marca de valor parcial.

O manifesto é o mesmo do SCR.data (data/raw/manifesto.csv).
Rodar duas vezes no mesmo dia não muda nada, a não ser que o BCB publique algo novo (ADR-003).
"""

import argparse
import calendar
import hashlib
import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

import pyarrow as pa
import pyarrow.parquet as pq
import requests

from ingerir_scr_data import (
    PASTA_RAW, TEMPO_LIMITE, gravar_manifesto, ler_manifesto, linha_vigente,
)

URL_BASE = "https://api.bcb.gov.br/dados/serie/"
TENTATIVAS = 3
PAUSA = 2  # segundos entre uma tentativa e outra

# O Brasil não tem horário de verão desde 2019, então Brasília é sempre UTC-3.
BRASILIA = timezone(timedelta(hours=-3))

# Séries do dicionário de métricas. A 432 vem da ADR-006 e só serve ao dashboard.
SERIES = {
    "4189": {"nome": "Selic acumulada no mês, anualizada", "frequencia": "mensal"},
    "13522": {"nome": "IPCA acumulado em 12 meses", "frequencia": "mensal"},
    "24369": {"nome": "Taxa de desocupação, PNAD Contínua", "frequencia": "mensal"},
    "21082": {"nome": "Inadimplência da carteira de crédito, total", "frequencia": "mensal"},
    "21083": {"nome": "Inadimplência da carteira de crédito, PJ", "frequencia": "mensal"},
    "21084": {"nome": "Inadimplência da carteira de crédito, PF", "frequencia": "mensal"},
    "21112": {"nome": "Inadimplência, recursos livres, PF", "frequencia": "mensal"},
    "432": {"nome": "Meta da Selic definida pelo Copom", "frequencia": "diaria"},
}

# A API só entrega séries diárias em janelas de até 10 anos, então a 432 vem em partes.
PRIMEIRO_ANO_DIARIA = 2012
ANOS_POR_PARTE = 10


def agora():
    return datetime.now(timezone.utc)


# ----------------------------------------------------------------- download

def listar_partes(codigo):
    """Devolve (nome do arquivo, URL) de cada pedido que a série precisa."""
    url = f"{URL_BASE}bcdata.sgs.{codigo}/dados?formato=json"
    if SERIES[codigo]["frequencia"] == "mensal":
        return [(f"sgs_{codigo}.json", url)]
    partes = []
    for inicio in range(PRIMEIRO_ANO_DIARIA, agora().astimezone(BRASILIA).year + 1, ANOS_POR_PARTE):
        fim = inicio + ANOS_POR_PARTE - 1
        partes.append((
            f"sgs_{codigo}_{inicio}_{fim}.json",
            f"{url}&dataInicial=01/01/{inicio}&dataFinal=31/12/{fim}",
        ))
    return partes


def ler_data(texto):
    return datetime.strptime(texto, "%d/%m/%Y").date()


def conferir_json(conteudo):
    """Confere só o formato da resposta e devolve a lista de {data, valor}."""
    try:
        dados = json.loads(conteudo)
    except ValueError:
        # O BCB às vezes responde uma página "Requisição inválida!" com código 200 (sucesso).
        raise ValueError("a resposta do BCB não é um JSON") from None
    if not isinstance(dados, list) or not dados:
        raise ValueError("a resposta do BCB não é uma lista de valores")
    for item in dados:
        if not isinstance(item, dict) or set(item) != {"data", "valor"}:
            raise ValueError(f"campos inesperados na resposta: {item}")
        if not isinstance(item["valor"], str):
            raise ValueError(f"o valor de {item['data']} não veio como texto")
        ler_data(item["data"])  # dá erro se a data não for dd/mm/aaaa
    if len({item["data"] for item in dados}) != len(dados):
        raise ValueError("a resposta tem datas repetidas")
    return dados


def baixar(url):
    """Baixa e confere uma resposta, insistindo se o servidor falhar."""
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            resposta = requests.get(url, timeout=TEMPO_LIMITE)
            resposta.raise_for_status()
            return resposta, conferir_json(resposta.content)
        except (requests.RequestException, ValueError):
            if tentativa == TENTATIVAS:
                raise
            time.sleep(PAUSA)


# ------------------------------------------------------------ valor parcial

def fim_do_periodo(data, frequencia):
    """Último dia coberto pelo valor: o próprio dia ou o fim do mês de referência."""
    if frequencia == "diaria":
        return data
    return date(data.year, data.month, calendar.monthrange(data.year, data.month)[1])


def datas_parciais(dados, frequencia, baixado_em):
    """Datas cujo período ainda não tinha terminado no dia do download (hora de Brasília)."""
    dia = datetime.fromisoformat(baixado_em).astimezone(BRASILIA).date()
    return {i["data"] for i in dados if dia <= fim_do_periodo(ler_data(i["data"]), frequencia)}


# ---------------------------------------------------------------- manifesto

def resumir_mudancas(antigos, novos):
    antes = {i["data"]: i["valor"] for i in antigos}
    depois = {i["data"]: i["valor"] for i in novos}
    revisadas = [d for d in antes if d in depois and antes[d] != depois[d]]
    texto = (f"{len(depois.keys() - antes.keys())} datas novas, {len(revisadas)} revisadas, "
             f"{len(antes.keys() - depois.keys())} removidas")
    if revisadas:
        texto += f" (revisadas: {', '.join(revisadas[:5])}{', ...' if len(revisadas) > 5 else ''})"
    return texto


def gravar_bytes(caminho, conteudo):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(".tmp")
    temporario.write_bytes(conteudo)
    os.replace(temporario, caminho)


def atualizar_json(codigo, arquivo, url, pasta):
    """Garante que o JSON vigente está no disco e anotado no manifesto.

    Devolve (situação, dados, linha vigente do manifesto).
    """
    serie = SERIES[codigo]
    resposta, dados = baixar(url)
    baixado_em = agora().isoformat(timespec="seconds")
    sha256 = hashlib.sha256(resposta.content).hexdigest()

    caminho_manifesto = pasta / "manifesto.csv"
    linhas = ler_manifesto(caminho_manifesto)
    atual = linha_vigente(linhas, arquivo)

    if atual and atual["sha256"] == sha256:
        if not (pasta / atual["arquivo_local"]).exists():
            gravar_bytes(pasta / atual["arquivo_local"], resposta.content)
        antes = datas_parciais(dados, serie["frequencia"], atual["baixado_em"])
        if antes == datas_parciais(dados, serie["frequencia"], baixado_em):
            return "sem mudança", dados, atual
        # O número é o mesmo, mas agora o mês terminou: o download de hoje confirma o valor.
        # Sem isto, ele ficaria marcado como parcial até o arquivo mudar.
        atual["baixado_em"] = baixado_em
        gravar_manifesto(caminho_manifesto, linhas)
        return "mesmo conteúdo, período encerrado confirmado", dados, atual

    # O hash vai no nome, então uma versão nova nunca sobrescreve a antiga.
    destino = pasta / "json" / f"{arquivo.removesuffix('.json')}_{sha256[:12]}.json"
    gravar_bytes(destino, resposta.content)

    situacao = "baixado"
    if atual:
        situacao = "nova versão"
        antigo = pasta / atual["arquivo_local"]
        if antigo.exists():
            situacao += f": {resumir_mudancas(json.loads(antigo.read_bytes()), dados)}"
        atual["vigente"] = "não"
    nova = {
        "arquivo": arquivo,
        "descricao": f"SGS {codigo}, {serie['nome']}",
        "baixado_em": baixado_em,
        "sha256": sha256,
        "url": url,
        "vigente": "sim",
        "arquivo_local": destino.relative_to(pasta).as_posix(),
        "etag": resposta.headers.get("ETag", ""),
        "last_modified": resposta.headers.get("Last-Modified", ""),
        "tamanho_bytes": len(resposta.content),
    }
    linhas.append(nova)
    gravar_manifesto(caminho_manifesto, linhas)
    return situacao, dados, nova


# ------------------------------------------------------------------ parquet

def atualizar_parquet(codigo, dados, linha, pasta):
    """Grava o Parquet da versão vigente, com os valores exatamente como vieram (ADR-002)."""
    destino = pasta / "parquet" / "sgs" / linha["arquivo"].replace(".json", ".parquet")
    origem = f"{linha['sha256']} {linha['baixado_em']}".encode()
    if destino.exists() and (pq.read_schema(destino).metadata or {}).get(b"origem") == origem:
        return

    parciais = datas_parciais(dados, SERIES[codigo]["frequencia"], linha["baixado_em"])
    total = len(dados)
    colunas = {
        "data": [i["data"] for i in dados],  # o mês (ou dia) de referência
        "valor": [i["valor"] for i in dados],
        "_codigo_sgs": [codigo] * total,
        "_parcial": ["sim" if i["data"] in parciais else "não" for i in dados],
        "_baixado_em": [linha["baixado_em"]] * total,
        "_arquivo_json": [linha["arquivo"]] * total,
        "_json_sha256": [linha["sha256"]] * total,
    }
    esquema = pa.schema([(nome, pa.string()) for nome in colunas], metadata={"origem": origem})
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_suffix(".tmp")
    pq.write_table(pa.table(colunas, schema=esquema), temporario)
    os.replace(temporario, destino)


# ---------------------------------------------------------------- principal

def ingerir(codigos, pasta=PASTA_RAW):
    """Processa cada série e devolve a quantidade de arquivos com erro."""
    erros = 0
    for codigo in codigos:
        for arquivo, url in listar_partes(codigo):
            nome = arquivo.removesuffix(".json")
            try:
                situacao, dados, linha = atualizar_json(codigo, arquivo, url, pasta)
                atualizar_parquet(codigo, dados, linha, pasta)
            except (requests.RequestException, OSError, ValueError, pa.ArrowException) as erro:
                # Uma série com problema não impede as outras; rodar de novo tenta outra vez.
                erros += 1
                print(f"{nome}: ERRO: {erro}")
                continue
            print(f"{nome}: {situacao}")
            print(f"      {len(dados)} valores, de {dados[0]['data']} a {dados[-1]['data']}")
            parciais = datas_parciais(dados, SERIES[codigo]["frequencia"], linha["baixado_em"])
            if parciais:
                print(f"      {len(parciais)} com período ainda não encerrado (_parcial = sim)")
    return erros


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingestão das séries do SGS para data/raw")
    parser.add_argument("--series", nargs="+", choices=list(SERIES), default=list(SERIES),
                        metavar="CODIGO", help="códigos das séries (padrão: todas)")
    sys.exit(1 if ingerir(parser.parse_args().series) else 0)
