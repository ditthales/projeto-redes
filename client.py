import os
import sys
import socket
import threading
import queue
from header_utils import parse_header
from project_global import SERVER_HOST, SERVER_PORT, OUTPUT_DIR, LOSS_SEED, PAYLOAD_SIZE
from rdt_utils import RDTConnection, seed_loss

# Configurações de timeout do RDT importadas ou definidas localmente
# O cliente usa um background thread para processar mensagens do servidor (broadcasts e arquivos)
# liberando o terminal principal para inputs do usuario.

def process_incoming_messages(conn, response_queue):
    is_receiving_file = False
    file_writer = None
    file_name = ""
    expected_size = 0
    received_size = 0
    
    while conn.running:
        try:
            payload = conn.recv()
            if not payload:
                continue
                
            # Processamento de chunks de arquivos recebidos em segundo plano
            if payload.startswith(b"FILE_DATA:"):
                if is_receiving_file:
                    chunk = payload[len(b"FILE_DATA:"):]
                    file_writer.write(chunk)
                    received_size += len(chunk)
                    if received_size >= expected_size:
                        file_writer.close()
                        is_receiving_file = False
                        print(f"\n[Sistema] Arquivo '{file_name}' recebido com sucesso em '{OUTPUT_DIR}/{file_name}'!")
                        print("Digite um comando: ", end="", flush=True)
                continue
            
            # Recepcao de header de arquivos
            if payload.startswith(b"NAME:"):
                file_name, expected_size = parse_header(payload)
                os.makedirs(OUTPUT_DIR, exist_ok=True)
                file_path = os.path.join(OUTPUT_DIR, file_name)
                file_writer = open(file_path, "wb")
                received_size = 0
                is_receiving_file = True
                print(f"\n[Sistema] Recebendo arquivo '{file_name}' ({expected_size} bytes) via RDT 3.0...")
                print("Digite um comando: ", end="", flush=True)
                continue
                
            # Decodificacao de mensagens normais
            msg = payload.decode("utf-8")
            if msg.startswith("MSG:BCST:"):
                # Mensagens de Broadcast impressas imediatamente
                print(f"\n[Broadcast] {msg[len('MSG:BCST:'):]}")
                print("Digite um comando: ", end="", flush=True)
            elif msg.startswith("MSG:RESP:"):
                # Respostas a comandos colocados na fila do thread principal
                response_queue.put(msg[len("MSG:RESP:"):])
        except Exception:
            break
            
    # Cleanup se fechar a conexao
    if is_receiving_file and file_writer:
        try:
            file_writer.close()
        except Exception:
            pass


def main():
    seed_loss(LOSS_SEED)
    conn = None
    is_logged_in = False
    username = ""
    
    print("\n=== BEM-VINDO AO AUCTIONCIN (Leilão Multi-Usuário) ===")
    print("Comandos disponíveis:")
    print("  login <nome_do_usuario>")
    print("  list")
    print("  bid <id_item> <valor>")
    print("  status")
    print("  logout")
    print("====================================================\n")
    
    response_queue = queue.Queue()
    
    try:
        while True:
            prompt = f"({username}) Digite um comando: " if is_logged_in else "Digite um comando: "
            # Use sys.stdout.flush to make sure prints appear correctly
            sys.stdout.flush()
            cmd = input(prompt).strip()
            
            if not cmd:
                continue
                
            parts = cmd.split()
            cmd_type = parts[0].lower()
            
            if cmd_type == "login":
                if len(parts) < 2:
                    print("Erro: Uso correto: login <nome_do_usuario>")
                    continue
                name = parts[1]
                if is_logged_in:
                    print(f"Erro: Você já está logado como '{username}'. Faça logout primeiro.")
                    continue
                
                # Inicia conexao UDP com o servidor na porta principal
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.bind(("", 0)) # Associa a uma porta local disponivel
                
                conn = RDTConnection(sock, (SERVER_HOST, SERVER_PORT), "CLIENT")
                
                # Esvazia fila de resposta anterior
                while not response_queue.empty():
                    response_queue.get_nowait()
                
                # Dispara thread de escuta em background
                processor_thread = threading.Thread(
                    target=process_incoming_messages,
                    args=(conn, response_queue),
                    daemon=True
                )
                processor_thread.start()
                
                # Envia comando de login
                conn.send(cmd.encode("utf-8"))
                
                # Aguarda resposta
                try:
                    res = response_queue.get(timeout=5.0)
                    if res == "você está online":
                        is_logged_in = True
                        username = name
                        print("você está online")
                    else:
                        print(f"Erro do servidor: {res}")
                        conn.close()
                        conn = None
                except queue.Empty:
                    print("Erro: Sem resposta do servidor ao tentar logar.")
                    conn.close()
                    conn = None
                    
            elif cmd_type in ["list", "bid", "status", "logout"]:
                if not is_logged_in or conn is None:
                    print("Erro: Você precisa estar online para usar este comando. Faça login primeiro com: login <nome>")
                    continue
                
                # Validacao simples de lance local
                if cmd_type == "bid":
                    if len(parts) < 3:
                        print("Erro: Uso correto: bid <id_item> <valor>")
                        continue
                    try:
                        float(parts[2])
                    except ValueError:
                        print("Erro: O valor do lance deve ser um numero valido (float).")
                        continue
                
                # Envia comando via RDT
                try:
                    conn.send(cmd.encode("utf-8"))
                except Exception as e:
                    print(f"Erro ao enviar comando: {e}")
                    is_logged_in = False
                    username = ""
                    if conn:
                        conn.close()
                        conn = None
                    continue
                
                # Aguarda resposta do servidor
                try:
                    res = response_queue.get(timeout=5.0)
                    if cmd_type == "logout":
                        if res == "logout_success":
                            print("Você saiu do leilão.")
                            is_logged_in = False
                            username = ""
                            conn.close()
                            conn = None
                        else:
                            print(f"Erro ao deslogar: {res}")
                    else:
                        print(res)
                except queue.Empty:
                    print("Erro: Sem resposta do servidor.")
            else:
                print(f"Erro: Comando desconhecido '{cmd_type}'.")
    except (KeyboardInterrupt, SystemExit):
        print("\nSaindo...")
    finally:
        if conn:
            conn.close()

if __name__ == "__main__":
    main()
