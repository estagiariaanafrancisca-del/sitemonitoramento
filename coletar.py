
import requests
import re
import json
import os
import unicodedata

from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from io import BytesIO
from pypdf import PdfReader

PORTAL = "https://dom.pmt.pi.gov.br/lista_diario.php"

PDF_EXEMPLO = (
    "https://dom.pmt.pi.gov.br/admin/upload/"
    "DOM4407-23122026-EXTRA-ASSINADO.pdf"
)

PALAVRAS = [
    "regularização fundiária",
    "usucapião",
    "imóvel",
    "imóveis",
    "regularizar",
    "posse",
    "terreno"
]

PASTA = "dados"
SAIDA = os.path.join(PASTA, "publicacoes.json")

os.makedirs(PASTA, exist_ok=True)

sessao = requests.Session()
sessao.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Connection": "keep-alive"
})


def normalizar(texto):
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(
        c for c in texto
        if unicodedata.category(c) != "Mn"
    )
    return texto.lower()



def localizar_pdfs():
    print("Consultando o Diário Oficial...")

    try:
        resposta = sessao.get(
            PORTAL,
            timeout=(20, 60)
        )
        resposta.raise_for_status()

        soup = BeautifulSoup(resposta.text, "html.parser")

        links = set()

        for a in soup.find_all("a", href=True):
            url = urljoin(PORTAL, a["href"])

            if urlparse(url).path.lower().endswith(".pdf"):
                links.add(url)

        encontrados = re.findall(
            r"""https?://[^\s"'<>]+?\.pdf""",
            resposta.text,
            re.IGNORECASE
        )

        links.update(encontrados)

        links.add(PDF_EXEMPLO)

        print("PDFs encontrados:", len(links))

        return sorted(links)

    except requests.exceptions.RequestException as erro:

        print("Não foi possível acessar a listagem:", erro)
        print("Tentando acessar diretamente o PDF de teste...")

        return [PDF_EXEMPLO]


def analisar_pdf(url):
    print("Analisando:", url)

    resposta = sessao.get(url, timeout=90)
    resposta.raise_for_status()

    if not resposta.content.startswith(b"%PDF"):
        print("Arquivo não identificado como PDF.")
        return None

    leitor = PdfReader(BytesIO(resposta.content))

    nome = urlparse(url).path.split("/")[-1]

    edicao = re.search(r"DOM(\d+)", nome, re.I)
    data = re.search(r"(\d{8})", nome)

    resultados = []

    for numero, pagina in enumerate(leitor.pages, start=1):

        texto = pagina.extract_text() or ""
        base = normalizar(texto)

        for termo in PALAVRAS:

            busca = normalizar(termo)
            posicao = base.find(busca)

            if posicao < 0:
                continue

            inicio = max(0, posicao - 200)
            fim = min(len(texto), posicao + 300)

            resultados.append({
                "termo": termo,
                "pagina": numero,
                "trecho": texto[inicio:fim]
            })

    return {
        "arquivo": nome,
        "url": url,
        "edicao": edicao.group(1) if edicao else None,
        "data": data.group(1) if data else None,
        "total_paginas": len(leitor.pages),
        "resultados": resultados
    }


def executar():

    publicacoes = []

    try:
        links = localizar_pdfs()
        print("PDFs localizados:", len(links))

        # Limite inicial para evitar excesso de downloads
        for url in links[:100]:

            try:
                resultado = analisar_pdf(url)

                if resultado:
                    publicacoes.append(resultado)

            except Exception as erro:
                print("Erro no documento:", url, erro)

        with open(SAIDA, "w", encoding="utf-8") as arquivo:
            json.dump(
                publicacoes,
                arquivo,
                ensure_ascii=False,
                indent=2
            )

        print("Análise concluída.")
        print("Publicações analisadas:", len(publicacoes))
        print("Arquivo gerado:", SAIDA)

    except Exception as erro:
        print("Erro na consulta ao portal:", erro)
        raise


if __name__ == "__main__":
    executar()
