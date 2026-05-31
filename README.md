# Vigilante do MEI — Backend

API que consulta o PGMEI público da Receita Federal e retorna situação do MEI.

## Deploy no Railway (gratuito)

1. Crie conta em https://railway.app
2. Clique em "New Project" → "Deploy from GitHub"
3. Faça upload destes arquivos ou conecte um repositório GitHub
4. Railway detecta automaticamente o Procfile e faz o deploy
5. Copie a URL gerada (ex: https://vigilante-mei.up.railway.app)

## Endpoints

### GET /health
Verifica se o servidor está rodando.

### POST /consultar
Consulta situação do MEI pelo CNPJ.

**Body:**
```json
{"cnpj": "12345678000190"}
```

**Resposta:**
```json
{
  "cnpj": "12345678000190",
  "nomeEmpresarial": "JOÃO SILVA MEI",
  "situacaoCadastral": "ATIVA",
  "competencias": [
    {"periodo": "202504", "situacao": "PENDENTE", "valor": 77.20},
    {"periodo": "202503", "situacao": "PAGO", "valor": 77.20}
  ]
}
```

## Atualizar o Make

Após o deploy, atualize o módulo HTTP do Make:
- Troque a URL da Serpro pela URL do Railway + /consultar
- Mantenha o body: {"cnpj": "{{1.cnpj}}"}
