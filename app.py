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

MESES = {
    "01": "Janeiro", "02": "Fevereiro", "03": "Março",
    "04": "Abril", "05": "Maio", "06": "Junho",
    "07": "Julho", "08": "Agosto", "09": "Setembro",
    "10": "Outubro", "11": "Novembro", "12": "Dezembro"
}

def limpar_cnpj(cnpj):
    return re.sub(r'\D', '', cnpj)

def consultar_pgmei(cnpj):
    cnpj = limpar_cnpj(cnpj)
    session = requests.Session()

    # Passo 1: Acessar a página de identificação
    url_base = "https://www8.receita.fazenda.gov.br/SimplesNacional/Aplicacoes/ATSPO/pgmei.app/Identificacao"
    r = session.get(url_base, headers=HEADERS, timeout=15)
    r.raise_for_status()

    soup = BeautifulSoup(r.text, "html.parser")

    # Pegar o token CSRF se existir
    token = None
    token_input = soup.find("input", {"name": "__RequestVerificationToken"})
    if token_input:
        token = token_input.get("value")

    # Passo 2: Enviar o CNPJ
    url_consulta = "https://www8.receita.fazenda.gov.br/SimplesNacional/Aplicacoes/ATSPO/pgmei.app/Identificacao"
    payload = {"cnpj": cnpj}
    if token:
        payload["__RequestVerificationToken"] = token

    r2 = session.post(url_consulta, data=payload, headers={
        **HEADERS,
        "Referer": url_base,
        "Content-Type": "application/x-www-form-urlencoded"
    }, timeout=15)

    soup2 = BeautifulSoup(r2.text, "html.parser")

    # Extrair nome da empresa
    nome = None
    nome_elem = soup2.find("span", {"id": "lblNomeEmpresarial"}) or \
                soup2.find("td", string=re.compile(r"Nome Empresarial", re.I))
    if nome_elem:
        nome = nome_elem.get_text(strip=True)

    # Extrair situação cadastral
    situacao = "ATIVA"
    sit_elem = soup2.find(string=re.compile(r"ATIV|IRREGULAR|CANCEL|SUSPEN", re.I))
    if sit_elem:
        situacao = sit_elem.strip().upper()

    # Passo 3: Consultar competências (DAS)
    url_das = "https://www8.receita.fazenda.gov.br/SimplesNacional/Aplicacoes/ATSPO/pgmei.app/Emissao"
    r3 = session.get(url_das, headers=HEADERS, timeout=15)
    soup3 = BeautifulSoup(r3.text, "html.parser")

    competencias = []
    tabela = soup3.find("table", {"id": re.compile(r"grid|das|competencia", re.I)})
    if tabela:
        linhas = tabela.find_all("tr")[1:]  # pula o header
        for linha in linhas:
            cols = linha.find_all("td")
            if len(cols) >= 2:
                periodo_text = cols[0].get_text(strip=True)
                status_text = cols[-1].get_text(strip=True).upper()

                # Normalizar período para YYYYMM
                periodo_match = re.search(r'(\d{2})/(\d{4})', periodo_text)
                if periodo_match:
                    mes, ano = periodo_match.groups()
                    periodo = f"{ano}{mes}"
                else:
                    periodo = periodo_text

                # Normalizar status
                if any(p in status_text for p in ["PAGO", "QUITADO", "ARRECADADO"]):
                    status = "PAGO"
                else:
                    status = "PENDENTE"

                # Extrair valor
                valor = None
                valor_match = re.search(r'R\$\s*([\d.,]+)', ' '.join(c.get_text() for c in cols))
                if valor_match:
                    valor = float(valor_match.group(1).replace('.', '').replace(',', '.'))

                competencias.append({
                    "periodo": periodo,
                    "situacao": status,
                    "valor": valor or 77.20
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
