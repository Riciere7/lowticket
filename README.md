---
title: LowTicket Radar
emoji: 📡
colorFrom: cyan
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# LowTicket Radar

Sistema local completo em Python para **minerar, validar, espionar funis/checkouts e dissecar criativos** de ofertas *low ticket* no **Brasil e na Europa** via Meta Ad Library (Apify), Playwright, FFmpeg e Gemini Flash.

---

## Estrutura do Projeto

```text
LowTicketRadar/
├── core/             # Configurações (.env), logs e cliente modular Gemini (google-genai)
├── collector/        # Mineração multi-região via Apify + cache obrigatório em cache/apify/
├── database/         # SQLite (radar.db), snapshots históricos e motor de score de escala
├── funnel_spy/       # Playwright (bypass de delay em VSL + extração de checkouts/order bumps)
├── video_analyzer/   # Download de criativos, extração de áudio (FFmpeg) e análise Gemini
├── analyzer/         # Análise de copy (nicho, dor, promessa/mecanismo, hook)
├── dashboard/        # Interface local em Streamlit (3 abas)
└── cache/
    ├── apify/        # JSONs brutos retornados pelo Apify
    └── videos/       # Vídeos e áudios temporários
```

---

## Instalação (Prioridade: Windows)

### 1. Pré-requisitos no Windows
- **Python 3.11+** (recomendado 3.12):
  ```powershell
  winget install --id Python.Python.3.12 --scope user
  ```
- **FFmpeg** (necessário para extrair áudio leve dos vídeos antes de enviar ao Gemini):
  ```powershell
  winget install --id Gyan.FFmpeg
  ```
  Após instalar, abra um novo terminal PowerShell e confirme com:
  ```powershell
  ffmpeg -version
  ```

### 2. Ambiente Virtual e Dependências (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
```

> **Nota para Windows:** Caso políticas do Controle de Aplicativo bloqueiem executáveis gerados dentro de `.venv\Scripts\` (como `pip.exe` ou `streamlit.exe`), execute sempre via `.\.venv\Scripts\python.exe -m <modulo>` (ex.: `python -m pip`, `python -m playwright`, `python -m streamlit`, `python -m pytest`).

### 3. Instalação em Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium

# FFmpeg:
# Ubuntu/Debian: sudo apt update && sudo apt install -y ffmpeg
# macOS (Homebrew): brew install ffmpeg
```

---

## Configuração do `.env`

Copie o arquivo de exemplo e preencha suas credenciais:

```powershell
Copy-Item .env.example .env
```

Variáveis principais:
- `APIFY_API_TOKEN`: seu token da API do Apify.
- `APIFY_ACTOR_ID`: padrão `curious_coder/facebook-ads-library-scraper` (configurável caso utilize outro Actor compatível com URLs da Meta Ad Library).
- `MAX_ITEMS_PER_SEARCH`: limite de anúncios por busca País × Palavra-chave (padrão `50`).
- `GEMINI_API_KEY`: chave da API do Google Gemini (`google-genai`).
- `GEMINI_MODEL`: modelo usado nas análises (padrão `gemini-2.5-flash`).
- `MIN_SCORE_FOR_SPY`: score mínimo sugerido para espionagem de checkout (padrão `40`).
- `MIN_SCORE_FOR_VIDEO`: score mínimo sugerido para transcrição/análise de vídeo (padrão `40`).
- `DELETE_VIDEO_AFTER_ANALYSIS`: `true` para apagar o `.mp4` e `.mp3` após a análise do vídeo.

---

## Executando o Dashboard

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Acesse no navegador o endereço local exibido no terminal (por padrão `http://localhost:8501`).

### Fluxo de Uso nas 3 Abas
1. **Mineração:** escolha países (`BR`, `PT`, `ES`, `FR`, `DE`, `IT`, `GB`, `NL`), selecione presets de palavras-chave por idioma ou adicione termos customizados e dispare o Apify. Todo retorno é salvo em `cache/apify/` e pode ser reprocessado offline sem gastar novos créditos.
2. **Ofertas Escaladas:** filtre por país, palavra-chave, score mínimo, dias no ar, alcance UE (`eu_total_reach`), plataforma de checkout e nicho. Abra os links diretos (Meta Ad Library / Página de Vendas / Checkout) e dispare sob demanda ou em lote os cards de **Funil & Order Bumps**, **Análise de Vídeo** e **Análise de Copy**.
3. **Monitoramento de Páginas:** acompanhe páginas favoritadas, atualize snapshots via Apify e visualize no gráfico de linha a evolução do volume de anúncios ativos por data.

---

## Rodando os Testes Automatizados

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
