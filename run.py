"""
Arranca o sistema LPPR completo (radar + ocupação + atribuição + dashboard).

Uso:
    python3 run.py           # modo normal (assign_stands.py)
    python3 run.py --teste   # modo de teste (test_assignment.py)
"""
import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# ==========================================
# PREPARAR O VENV E AS DEPENDÊNCIAS
# ==========================================
VENV_DIR = BASE_DIR / "venv"
VENV_PYTHON = VENV_DIR / "bin" / "python"
REQUIREMENTS = BASE_DIR / "src" / "requirements.txt"
REQ_HASH_FILE = VENV_DIR / ".requirements.sha256"


def preparar_venv():
    """Cria o venv se não existir e instala o requirements.txt só quando mudou."""
    if not VENV_PYTHON.exists():
        print("📦 Pasta 'venv' não encontrada. A criar o ambiente virtual...")
        r = subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)])
        if r.returncode != 0 or not VENV_PYTHON.exists():
            print("❌ ERRO: não foi possível criar o venv.")
            print("👉 No Ubuntu/WSL instala o módulo com: sudo apt install python3-venv")
            sys.exit(1)

    if not REQUIREMENTS.exists():
        return

    req_hash = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    if REQ_HASH_FILE.exists() and REQ_HASH_FILE.read_text().strip() == req_hash:
        return  # Dependências já instaladas e o requirements.txt não mudou

    print("📥 A instalar/atualizar as dependências (src/requirements.txt)...")
    r = subprocess.run([str(VENV_PYTHON), "-m", "pip", "install", "-r", str(REQUIREMENTS)])
    if r.returncode != 0:
        print("❌ ERRO: a instalação das dependências falhou (vê as mensagens acima).")
        sys.exit(1)
    REQ_HASH_FILE.write_text(req_hash)
    print("✅ Dependências prontas.\n")


# ==========================================
# TRUQUE MÁGICO: AUTO-ATIVAR O VENV
# ==========================================
if sys.prefix == sys.base_prefix:
    preparar_venv()
    print("🔄 A reiniciar o script dentro do venv...\n")
    try:
        subprocess.run([str(VENV_PYTHON), str(Path(__file__).resolve())] + sys.argv[1:])
    except KeyboardInterrupt:
        pass  # Ignora o erro feio quando fazes Ctrl+C
    sys.exit(0)


# ==========================================
# SISTEMA PRINCIPAL
# ==========================================
def start_system(modo_teste=False):
    if modo_teste:
        print("🧪 A INICIAR O SISTEMA DE TESTE LPPR...")
        atribuicao = ("atribuicao_teste", "src/backend/test_assignment.py")
    else:
        print("🚀 A INICIAR O SISTEMA COMPLETO LPPR...")
        atribuicao = ("atribuicao", "src/backend/assign_stands.py")

    # Os scripts filhos (ocupação e dashboard) sabem o modo por esta variável
    env = dict(os.environ, LPPR_MODO_TESTE="1" if modo_teste else "0")

    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)

    scripts = [
        ("radar", "src/backend/lppr_vatsim_loop.py"),
        ("ocupacao", "src/backend/lppr_check_occupancy.py"),
        atribuicao,
        ("hoppie", "src/backend/hoppie_sender.py", *(["--teste"] if modo_teste else [])),
    ]

    processes = []

    # 1. Iniciar os motores em background (com o Python do venv)
    for name, script, *args in scripts:
        log_file = open(log_dir / f"{name}.log", "w", encoding="utf-8")
        print(f"A iniciar {name}...")

        p = subprocess.Popen(
            [sys.executable, str(BASE_DIR / script), *args],
            cwd=BASE_DIR, stdout=log_file, stderr=subprocess.STDOUT, env=env,
        )
        processes.append((name, p, log_file))

        time.sleep(1.5)

    print("\n✅ Motor iniciado! Os logs estão a ser guardados na pasta 'logs/'.")
    print("📊 A abrir o Dashboard no browser...\n")
    print("⚠️  NOTA: Para parar tudo, prime Ctrl+C neste terminal.\n")

    try:
        # 2. Abrir o Streamlit no primeiro plano (cwd na raiz para ler .streamlit/config.toml)
        subprocess.run(
            [sys.executable, "-m", "streamlit", "run", str(BASE_DIR / "src" / "frontend" / "dashboard.py")],
            cwd=BASE_DIR, env=env,
        )
    except KeyboardInterrupt:
        pass
    finally:
        print("\n🛑 A parar todos os processos e a fechar o Dashboard...")
        for name, p, log_file in processes:
            p.terminate()
            log_file.close()
        print("Todos os processos foram parados. Até à próxima!\n\n")


if __name__ == "__main__":
    start_system(modo_teste="--teste" in sys.argv[1:])
