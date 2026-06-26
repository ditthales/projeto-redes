import os
import sys
import socket
import subprocess
import time
import queue
import threading

# Importa as configuracoes globais
from rdt_utils import RDTConnection, seed_loss
from project_global import SERVER_HOST, SERVER_PORT

def test_processor(conn, response_queue, broadcasts):
    while conn.running:
        try:
            payload = conn.recv()
            if not payload:
                continue
            
            msg = payload.decode("utf-8")
            if msg.startswith("MSG:BCST:"):
                broadcasts.append(msg[len("MSG:BCST:"):])
            elif msg.startswith("MSG:RESP:"):
                response_queue.put(msg[len("MSG:RESP:"):])
        except Exception:
            break

def wait_for_broadcast(broadcasts, keyword1, keyword2, timeout=5.0):
    start = time.time()
    while time.time() - start < timeout:
        if any(keyword1 in b and keyword2 in b for b in broadcasts):
            return True
        time.sleep(0.1)
    return False

def test_flow():
    print("\n========================================================")
    print("      INICIANDO TESTE INTEGRADO AUTOMATIZADO - AuctionCIn")
    print("========================================================\n")
    
    # 1. Iniciar o servidor em background
    print("[Teste] Iniciando o servidor server.py...")
    server_process = subprocess.Popen(
        [sys.executable, "server.py"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )
    time.sleep(2.0)  # Aguarda o servidor fazer bind na porta 9000
    
    # Verifica se o servidor caiu de inicio
    if server_process.poll() is not None:
        stdout, stderr = server_process.communicate()
        print(f"[Teste] Erro: O servidor falhou ao iniciar. stdout: {stdout}, stderr: {stderr}")
        return False
        
    print("[Teste] Servidor iniciado com sucesso.")
    
    conn = None
    response_queue = queue.Queue()
    broadcasts = []
    
    try:
        # 2. Criar socket do cliente e conectar usando RDTConnection
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("", 0))
        
        conn = RDTConnection(sock, (SERVER_HOST, SERVER_PORT), "CLIENT")
        
        # Inicia a thread de recebimento
        processor = threading.Thread(
            target=test_processor,
            args=(conn, response_queue, broadcasts),
            daemon=True
        )
        processor.start()
        
        # 3. Testar comando: login
        print("\n[Teste] 1. Enviando comando: login tester...")
        conn.send(b"login tester")
        
        res = response_queue.get(timeout=5.0)
        print(f"[Teste] Resposta do login: '{res}'")
        if res != "você está online":
            print(f"[Teste] Erro: Resposta inesperada para login: {res}")
            return False
        print("[Teste] -> Login verificado com sucesso.")
        
        # Aguarda e verifica o broadcast de entrada
        print("[Teste] 2. Aguardando broadcast de novo usuário...")
        if not wait_for_broadcast(broadcasts, "tester", "entrou"):
            print(f"[Teste] Erro: Broadcast de entrada não recebido. Broadcasts: {broadcasts}")
            return False
        print(f"[Teste] -> Broadcast recebido: {broadcasts[-1]}")
            
        # 4. Testar comando: list
        print("\n[Teste] 3. Enviando comando: list...")
        conn.send(b"list")
        res = response_queue.get(timeout=5.0)
        print(f"[Teste] Resposta do list:\n{res}")
        if "--- Itens Disponíveis para Leilão ---" not in res:
            print("[Teste] Erro: Listagem de itens inválida.")
            return False
        print("[Teste] -> Comando 'list' verificado com sucesso.")
        
        # 5. Testar comando: bid
        print("\n[Teste] 4. Enviando comando: bid 1 650.00...")
        conn.send(b"bid 1 650.00")
        res = response_queue.get(timeout=5.0)
        print(f"[Teste] Resposta do bid: '{res}'")
        if "Lance aceito com sucesso!" not in res:
            print("[Teste] Erro: O lance não foi aceito.")
            return False
            
        # Aguarda e verifica o broadcast de lance
        print("[Teste] 5. Aguardando broadcast do novo lance...")
        if not wait_for_broadcast(broadcasts, "tester", "item 1"):
            print(f"[Teste] Erro: Broadcast do lance não recebido. Broadcasts: {broadcasts}")
            return False
        print(f"[Teste] -> Broadcast recebido: {broadcasts[-1]}")
        print("[Teste] -> Comando 'bid' e seu broadcast verificados.")
        
        # 6. Testar comando: status
        print("\n[Teste] 6. Enviando comando: status...")
        conn.send(b"status")
        res = response_queue.get(timeout=5.0)
        print(f"[Teste] Resposta do status:\n{res}")
        if "Líder/Vencedor: tester" not in res:
            print("[Teste] Erro: Status do leilão inválido ou líder incorreto.")
            return False
        print("[Teste] -> Comando 'status' verificado com sucesso.")
        
        # 7. Testar comando: logout
        print("\n[Teste] 7. Enviando comando: logout...")
        conn.send(b"logout")
        res = response_queue.get(timeout=5.0)
        print(f"[Teste] Resposta do logout: '{res}'")
        if "logout_success" not in res:
            print("[Teste] Erro: Logout falhou.")
            return False
        print("[Teste] -> Comando 'logout' verificado com sucesso.")
        
        print("\n========================================================")
        print("    TODOS OS TESTES AUTOMATIZADOS PASSARAM COM SUCESSO!")
        print("========================================================\n")
        return True
        
    except queue.Empty:
        print("\n[Teste] Erro: Tempo limite esgotado aguardando resposta da fila RDT.")
        return False
    except Exception as e:
        print(f"\n[Teste] Ocorreu um erro durante o fluxo: {e}")
        return False
    finally:
        if conn:
            conn.close()
        server_process.terminate()
        server_process.wait()
        print("[Teste] Processo do servidor finalizado.")

if __name__ == "__main__":
    success = test_flow()
    sys.exit(0 if success else 1)
