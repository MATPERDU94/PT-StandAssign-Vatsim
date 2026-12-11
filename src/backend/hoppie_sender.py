"""
Envio das atribuições de stand aos pilotos por telex Hoppie ACARS (Etapa 6).

Lê o ficheiro de atribuições (normal ou de teste) e envia um telex por avião:
  - só uma vez por callsign + stand (volta a enviar se o stand mudar);
  - só para os callsigns da lista 'callsigns_permitidos' enquanto
    'enviar_a_todos' estiver a false (fase de teste);
  - em 'modo_simulacao' não envia nada, só escreve no log o que enviaria.

A configuração fica em hoppie_config.json na raiz (ignorado pelo Git, porque
tem o código de logon). Copia o hoppie_config.example.json para começar.
O logon também pode vir da variável de ambiente HOPPIE_LOGON.

Uso:
    python3 src/backend/hoppie_sender.py           # lê lppr_atribuicoes.csv
    python3 src/backend/hoppie_sender.py --teste   # lê lppr_atribuicoes_teste.csv
    python3 src/backend/hoppie_sender.py --enviar-teste PT320 [S37]   # envia já um telex de teste
"""
import csv
import json
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests

# ==========================================
# 1. CAMINHOS E CONSTANTES
# ==========================================
BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
CONFIG_FILE = BASE_DIR / "hoppie_config.json"

# URL oficial em HTTP simples (é o que o próprio cliente do Hoppie usa). Com HTTPS
# o servidor pode redirecionar, e um POST redirecionado perde os dados.
HOPPIE_URL = "http://www.hoppie.nl/acars/system/connect.html"
TIMEOUT = 15            # segundos (recomendação do Hoppie)
PAUSA_ENTRE_ENVIOS = 3  # o Hoppie pede para não enviar várias mensagens em 2 s
MAX_TENTATIVAS = 3      # tentativas por callsign + stand antes de desistir
ESQUECER_APOS = timedelta(hours=3)  # limpa o registo de envios antigos

CONFIG_PADRAO = {
    "logon": "",
    "estacao": "PTSTAND",
    "modo_simulacao": True,
    "enviar_a_todos": False,
    "callsigns_permitidos": [],
    "intervalo_segundos": 30,
}

CAMPOS_REGISTO = ["hora", "callsign", "stand", "resultado", "detalhe"]


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# ==========================================
# 2. CONFIGURAÇÃO
# ==========================================
def carregar_config():
    config = dict(CONFIG_PADRAO)
    if CONFIG_FILE.exists():
        try:
            config.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as e:
            log(f"❌ Erro a ler {CONFIG_FILE.name}: {e}. A usar modo de simulação.")
            config = dict(CONFIG_PADRAO)
    else:
        log(f"ℹ️ {CONFIG_FILE.name} não existe. A usar modo de simulação sem destinatários.")

    if os.environ.get("HOPPIE_LOGON"):
        config["logon"] = os.environ["HOPPIE_LOGON"]

    config["estacao"] = str(config["estacao"]).strip().upper()
    config["callsigns_permitidos"] = {
        str(c).strip().upper() for c in config["callsigns_permitidos"] if str(c).strip()
    }
    config["intervalo_segundos"] = max(15, int(config["intervalo_segundos"]))

    if not config["modo_simulacao"] and not config["logon"]:
        log("⚠️ Sem código de logon: o envio real está desligado (modo de simulação).")
        config["modo_simulacao"] = True
    return config


# ==========================================
# 3. FICHEIROS
# ==========================================
def ler_atribuicoes(ficheiro):
    if not ficheiro.exists():
        return []
    with open(ficheiro, mode="r", encoding="utf-8-sig") as f:
        return [
            {k.strip(): (v or "").strip() for k, v in row.items() if k}
            for row in csv.DictReader(f, skipinitialspace=True)
        ]


def ler_registo(ficheiro):
    """Devolve as linhas do registo de envios das últimas horas."""
    if not ficheiro.exists():
        return []
    limite = datetime.now() - ESQUECER_APOS
    linhas = []
    with open(ficheiro, mode="r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                if datetime.fromisoformat(row["hora"]) >= limite:
                    linhas.append(row)
            except (KeyError, ValueError):
                continue
    return linhas


def gravar_registo(ficheiro, linhas):
    ficheiro.parent.mkdir(parents=True, exist_ok=True)
    with open(ficheiro, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CAMPOS_REGISTO)
        writer.writeheader()
        writer.writerows(linhas)


# ==========================================
# 4. HOPPIE
# ==========================================
def hoppie_pedido(config, tipo, destino, packet):
    """Faz um pedido ao Hoppie. Devolve (sucesso, texto_da_resposta)."""
    dados = {
        "logon": config["logon"],
        "from": config["estacao"],
        "to": destino,
        "type": tipo,
        "packet": packet,
    }
    try:
        r = requests.post(HOPPIE_URL, data=dados, timeout=TIMEOUT, allow_redirects=False,
                          headers={"User-Agent": "PT-StandAssign-Vatsim"})
    except requests.RequestException as e:
        return False, f"falha de ligação: {e}"
    texto = r.text.strip()
    log(f"   ↳ Hoppie {tipo} from={config['estacao']} to={destino} | HTTP {r.status_code} | "
        f"resposta: {texto[:200]!r}")
    if r.status_code != 200:
        destino_redir = r.headers.get("Location", "")
        return False, f"HTTP {r.status_code} {destino_redir} {texto[:100]}".strip()
    return texto.lower().startswith("ok"), texto


def piloto_no_hoppie(config, callsign):
    """Usa o 'ping' do Hoppie para saber se o piloto está ligado à rede ACARS."""
    ok, texto = hoppie_pedido(config, "ping", "SERVER", callsign)
    if not ok:
        return None  # não deu para saber
    if "{" not in texto:
        return None  # resposta sem lista: não dá para saber, envia na mesma
    return callsign.upper() in texto.upper().split("{", 1)[-1].replace("}", " ").split()


def texto_telex(stand, modo_teste):
    linhas = [
        "LPPR AUTO STAND INFO",
        f"STAND {stand} ASSIGNED",
        "NO LPPR ATC ONLINE",
        "IF ATC ONLINE FOLLOW ATC",
    ]
    if modo_teste:
        linhas.insert(0, "*** TEST MESSAGE ***")
    return "\n".join(linhas)


# ==========================================
# 5. CICLO DE ENVIO
# ==========================================
def ja_tratado(registo, callsign, stand, modo_simulacao):
    """True se este callsign + stand já foi enviado ou se já se esgotaram as tentativas."""
    feitos = {"SIMULADO", "ENVIADO"} if modo_simulacao else {"ENVIADO"}
    falhas = 0
    for row in registo:
        if row["callsign"] != callsign or row["stand"] != stand:
            continue
        if row["resultado"] in feitos:
            return True
        if row["resultado"] == "ERRO":
            falhas += 1
    return falhas >= MAX_TENTATIVAS


def correr_envio(config, ficheiro_atribuicoes, ficheiro_registo, modo_teste):
    if not modo_teste:
        from assign_stands import is_atc_online  # mesma regra do motor
        atc = is_atc_online()
        if atc:
            log(f"🛑 ATC online ({', '.join(atc)}). Nada é enviado.")
            return

    registo = ler_registo(ficheiro_registo)
    atribuicoes = [a for a in ler_atribuicoes(ficheiro_atribuicoes) if a.get("status") == "ATRIBUIDO"]
    enviados_agora = 0

    for a in atribuicoes:
        callsign = a.get("callsign", "").upper()
        stand = a.get("stand_atribuido", "")
        if not callsign or not stand or stand == "N/A":
            continue

        if not config["enviar_a_todos"] and callsign not in config["callsigns_permitidos"]:
            continue  # fase de teste: só os callsigns da lista
        if ja_tratado(registo, callsign, stand, config["modo_simulacao"]):
            continue

        mensagem = texto_telex(stand, modo_teste)
        agora = datetime.now().isoformat(timespec="seconds")

        if config["modo_simulacao"]:
            log(f"🧪 [SIMULAÇÃO] Enviaria a {callsign}: {mensagem!r}")
            registo.append({"hora": agora, "callsign": callsign, "stand": stand,
                            "resultado": "SIMULADO", "detalhe": ""})
            continue

        if enviados_agora:
            time.sleep(PAUSA_ENTRE_ENVIOS)

        online = piloto_no_hoppie(config, callsign)
        if online is False:
            log(f"⏸️ {callsign} ainda não está ligado ao Hoppie. Tento no próximo ciclo.")
            continue

        ok, resposta = hoppie_pedido(config, "telex", callsign, mensagem)
        enviados_agora += 1
        if ok:
            log(f"📨 Telex enviado a {callsign}: stand {stand}")
        else:
            log(f"❌ Falhou o envio a {callsign} (stand {stand}): {resposta}")
        registo.append({"hora": agora, "callsign": callsign, "stand": stand,
                        "resultado": "ENVIADO" if ok else "ERRO", "detalhe": resposta[:200]})

    gravar_registo(ficheiro_registo, registo)


def enviar_teste_manual(callsign, stand):
    """Envia já um telex de teste a um callsign, sem olhar para a lista nem para o ATC."""
    config = carregar_config()
    if not config["logon"]:
        log("❌ Sem código de logon (hoppie_config.json ou HOPPIE_LOGON).")
        return 1
    callsign = callsign.strip().upper()
    log(f"🔧 Teste manual: estação {config['estacao']} → {callsign} (stand {stand})")

    online = piloto_no_hoppie(config, callsign)
    estado = {True: "ligado", False: "NÃO está ligado", None: "estado desconhecido"}[online]
    log(f"   {callsign} no Hoppie: {estado}")

    ok, resposta = hoppie_pedido(config, "telex", callsign, texto_telex(stand, modo_teste=True))
    log(("✅ O Hoppie aceitou o telex." if ok else "❌ O Hoppie recusou o telex.") + f" Resposta: {resposta!r}")
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if "--enviar-teste" in args:
        i = args.index("--enviar-teste")
        if i + 1 >= len(args):
            print("Uso: python3 src/backend/hoppie_sender.py --enviar-teste CALLSIGN [STAND]")
            sys.exit(2)
        stand = args[i + 2] if i + 2 < len(args) and not args[i + 2].startswith("--") else "TEST"
        sys.exit(enviar_teste_manual(args[i + 1], stand))

    modo_teste = "--teste" in args
    if modo_teste:
        ficheiro_atribuicoes = DATA_DIR / "lppr_atribuicoes_teste.csv"
        ficheiro_registo = DATA_DIR / "lppr_hoppie_teste_enviados.csv"
    else:
        ficheiro_atribuicoes = DATA_DIR / "lppr_atribuicoes.csv"
        ficheiro_registo = DATA_DIR / "lppr_hoppie_enviados.csv"

    config = carregar_config()
    destinos = "TODOS os pilotos" if config["enviar_a_todos"] else (
        ", ".join(sorted(config["callsigns_permitidos"])) or "ninguém (lista vazia)")
    log(f"📡 Envio Hoppie ligado | estação {config['estacao']} | "
        f"{'SIMULAÇÃO' if config['modo_simulacao'] else 'ENVIO REAL'} | destinatários: {destinos}")

    try:
        while True:
            correr_envio(config, ficheiro_atribuicoes, ficheiro_registo, modo_teste)
            time.sleep(config["intervalo_segundos"])
    except KeyboardInterrupt:
        log("Envio Hoppie desligado pelo utilizador.")


if __name__ == "__main__":
    main()
