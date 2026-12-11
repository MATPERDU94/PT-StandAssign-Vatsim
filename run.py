"""
Arranca o sistema LPPR completo (radar + ocupação + atribuição + dashboard).

Uso:
    python3 run.py           # modo normal (assign_stands.py)
    python3 run.py --teste   # modo de teste (test_assignment.py)
"""
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# ==========================================
# TRUQUE MÁGICO: AUTO-ATIVAR O VENV
# ==========================================
if sys.prefix == sys.base_prefix:
    venv_python = BASE_DIR / "venv" / "bin" / "python"

    if venv_python.exists():
        print("🔄 Ambiente virtual não detetado. A reiniciar o script dentro do venv...\n")
        try:
            subprocess.run([str(venv_python), str(Path(__file__).resolve())] + sys.argv[1:])
        except KeyboardInterrupt:
            pass  # Ignora o erro feio quando fazes Ctrl+C
        sys.exit(0)
    else:
        print("❌ ERRO: A pasta 'venv' não foi encontrada!")
        print("👉 Cria o ambiente com: python3 -m venv venv && venv/bin/pip install -r requirements.txt")
        sys.exit(1)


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

    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)

    scripts = [
        ("radar", "src/backend/lppr_vatsim_loop.py"),
        ("ocupacao", "src/backend/lppr_check_occupancy.py"),
        atribuicao,
    ]

    processes = []

    # 1. Iniciar os motores em background (com o Python do venv)
    for name, script in scripts:
        log_file = open(log_dir / f"{name}.log", "w", encoding="utf-8")
        print(f"A iniciar {name}...")

        p = subprocess.Popen(
            [sys.executable, str(BASE_DIR / script)],
            cwd=BASE_DIR, stdout=log_file, stderr=subprocess.STDOUT,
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
            cwd=BASE_DIR,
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
