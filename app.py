from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from bs4 import BeautifulSoup
import re

app = Flask(__name__)
CORS(app)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9",
}

def limpar_cnpj(cnpj):
    return re.sub(r'\D', '', cnpj)

def consultar_pgmei(cnpj):
    cnpj = limpar_cnpj(cnpj)
    session = requests.Session()

    # Passo 1: Acessar página inicial e pegar token CSRF
    url_base = "https://www8.receita.fazenda.gov.br/SimplesNacional/Aplicacoes/ATSPO/pgmei.app/Identificacao"
    r = session.get(url_base, headers=HEADERS, timeout=15)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    token = None
    token_input = soup.find("input", {"name": "__RequestVerificationToken"})
    if token_input:
        token = token_input.get("value")

    # Passo 2: Enviar CNPJ
    payload = {"cnpj": cnpj}
    if token:
        payload["__RequestVerificationToken"] = token

    r2 = session.post(url_base, data=payload, headers={
        **HEADERS,
        "Referer": url_base,
        "Content-Type": "application/x-www-form-urlencoded"
    }, timeout=15)

    soup2 = BeautifulSoup(r2.text, "html.parser")

    # Extrair nome — o PGMEI mostra "CNPJ: XX Nome: NOME DO MEI" no topo
    nome = None
    
    # Tenta pelo padrão "Nome: XXXX" que aparece na barra do PGMEI
    texto_pagina = soup2.get_text()
    nome_match = re.search(r'Nome:\s*([^\n\r]+)', texto_pagina)
    if nome_match:
        nome_raw = nome_match.group(1).strip()
        # Remove o CNPJ do início se vier junto (ex: "96.487.079 JOAQUIM...")
        nome = re.sub(r'^[\d\.\-/]+\s*', '', nome_raw).strip()

    # Fallback: busca em elementos específicos
    if not nome:
        for tag in soup2.find_all(["td", "span", "div", "p"]):
            texto = tag.get_text(strip=True)
            if "Nome:" in texto:
                nome_match2 = re.search(r'Nome:\s*(.+)', texto)
                if nome_match2:
                    nome = re.sub(r'^[\d\.\-/]+\s*', '', nome_match2.group(1)).strip()
                    break

    # Extrair situação cadastral
    situacao = "ATIVA"
    sit_match = re.search(r'(ATIV[A-Z]*|IRREGULAR|CANCELAD[A-O]|SUSPENS[A-O]|BAIXAD[A-O])', texto_pagina, re.I)
    if sit_match:
        situacao = sit_match.group(1).upper()

    # Passo 3: Buscar competências/DAS
    url_extrato = "https://www8.receita.fazenda.gov.br/SimplesNacional/Aplicacoes/ATSPO/pgmei.app/ConsultaExtrato"
    r3 = session.get(url_extrato, headers={**HEADERS, "Referer": r2.url}, timeout=15)
    soup3 = BeautifulSoup(r3.text, "html.parser")

    competencias = []
    
    # Buscar tabela de competências
    tabelas = soup3.find_all("table")
    for tabela in tabelas:
        linhas = tabela.find_all("tr")
        for linha in linhas[1:]:  # pula header
            cols = linha.find_all("td")
            if len(cols) >= 2:
                texto_linha = ' '.join(c.get_text(strip=True) for c in cols)
                
                # Buscar período no formato MM/AAAA
                periodo_match = re.search(r'(\d{2})/(\d{4})', texto_linha)
                if not periodo_match:
                    continue
                    
                mes, ano = periodo_match.groups()
                periodo = f"{ano}{mes}"

                # Status
                if re.search(r'PAGO|QUITADO|ARRECADADO', texto_linha, re.I):
                    status = "PAGO"
                else:
                    status = "PENDENTE"

                # Valor
                valor = 77.20
                valor_match = re.search(r'R\$\s*([\d]+[.,][\d]{2})', texto_linha)
                if valor_match:
                    valor = float(valor_match.group(1).replace('.', '').replace(',', '.'))

                competencias.append({
                    "periodo": periodo,
                    "situacao": status,
                    "valor": valor
                })

    return {
        "cnpj": cnpj,
        "nomeEmpresarial": nome or f"MEI {cnpj}",
        "situacaoCadastral": situacao,
        "competencias": competencias[-5:] if competencias else []
    }

@app.route("/consultar", methods=["POST", "OPTIONS"])
def consultar():
    if request.method == "OPTIONS":
        return "", 200

    data = request.get_json()
    cnpj = data.get("cnpj", "")

    if not cnpj or len(limpar_cnpj(cnpj)) != 14:
        return jsonify({"erro": "CNPJ inválido"}), 400

    try:
        resultado = consultar_pgmei(cnpj)
        return jsonify(resultado)
    except Exception as e:
        return jsonify({"erro": str(e)}), 500

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "servico": "Vigilante do MEI"})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
