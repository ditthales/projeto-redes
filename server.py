import os
import sys
import socket
import threading
import time
from header_utils import make_header
from project_global import SERVER_HOST, SERVER_PORT, BUFFER_SIZE, PAYLOAD_SIZE, LOSS_SEED
from rdt_utils import RDTConnection, parse_packet, make_packet, seed_loss

# Estrutura de dados para o leilao e usuarios online
# online_users: nome_usuario -> {"addr": (ip, porta), "sock": socket, "conn": RDTConnection}
online_users = {}

# Items cadastrados no leilao
items = [
    {
        "id": 1,
        "name": "Carro",
        "file_path": "server_items/Carro.txt",
        "current_price": 500.0,
        "highest_bidder": None,
        "highest_bidder_addr": None,
        "bids_count": 0,
        "start_time": 0.0,
        "active": True
    },
    {
        "id": 2,
        "name": "Notebook",
        "file_path": "server_items/Notebook.txt",
        "current_price": 1500.0,
        "highest_bidder": None,
        "highest_bidder_addr": None,
        "bids_count": 0,
        "start_time": 0.0,
        "active": True
    },
    {
        "id": 3,
        "name": "Celular",
        "file_path": "server_items/Celular.txt",
        "current_price": 800.0,
        "highest_bidder": None,
        "highest_bidder_addr": None,
        "bids_count": 0,
        "start_time": 0.0,
        "active": True
    }
]

# Lock para sincronizacao do estado do leilao e usuarios
state_lock = threading.Lock()


def broadcast(message_str: str):
    # Envia uma mensagem de broadcast para todos os usuarios online simultaneamente
    payload = f"MSG:BCST:{message_str}".encode("utf-8")
    with state_lock:
        users = list(online_users.items())
    
    for username, info in users:
        # Executa em um thread separado por usuario para evitar que um cliente lento trave a rede
        def send_to_user(conn=info["conn"], name=username):
            if conn:
                try:
                    conn.send(payload)
                except Exception as e:
                    print(f"[Servidor] Falha no broadcast para {name}: {e}")
        
        threading.Thread(target=send_to_user, daemon=True).start()


def send_file_rdt(conn, file_path):
    # Envia um arquivo via RDT 3.0 em blocos de dados
    file_name = os.path.basename(file_path)
    file_size = os.path.getsize(file_path)
    
    # Envia o header NAME/SIZE primeiro
    header = make_header(file_name, file_size)
    conn.send(header)
    
    # Envia os chunks com prefixo FILE_DATA:
    chunk_size = PAYLOAD_SIZE - len(b"FILE_DATA:")
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            conn.send(b"FILE_DATA:" + chunk)


def end_auction(item):
    with state_lock:
        if not item["active"]:
            return
        item["active"] = False
        winner = item["highest_bidder"]
        price = item["current_price"]
        file_path = item["file_path"]
        item_id = item["id"]
        item_name = item["name"]
        
    if winner:
        msg = f"Leilão do item {item_id} ({item_name}) encerrado! Vencedor: {winner} com lance de R$ {price:.2f}."
        print(f"[Servidor] {msg}")
        broadcast(msg)
        
        # Obtem a conexao do vencedor
        with state_lock:
            winner_info = online_users.get(winner)
            
        if winner_info:
            def transfer():
                try:
                    print(f"[Servidor] Enviando arquivo '{os.path.basename(file_path)}' para {winner}...")
                    send_file_rdt(winner_info["conn"], file_path)
                    print(f"[Servidor] Envio do arquivo concluído com sucesso para {winner}.")
                except Exception as e:
                    print(f"[Servidor] Erro ao enviar arquivo para {winner}: {e}")
            
            threading.Thread(target=transfer, daemon=True).start()
    else:
        msg = f"Leilão do item {item_id} ({item_name}) encerrado! Sem lances."
        print(f"[Servidor] {msg}")
        broadcast(msg)


def auction_monitor():
    # Thread que roda a cada segundo para verificar expiracao dos itens (60s)
    while True:
        time.sleep(1.0)
        now = time.time()
        to_end = []
        with state_lock:
            for item in items:
                if item["active"]:
                    elapsed = now - item["start_time"]
                    if elapsed >= 60.0:
                        to_end.append(item)
                        
        for item in to_end:
            end_auction(item)


def process_command(username, client_addr, command_str):
    parts = command_str.split()
    if not parts:
        return "Erro: Comando vazio."
        
    cmd_type = parts[0].lower()
    
    if cmd_type == "list":
        lines = ["\n--- Itens Disponíveis para Leilão ---"]
        now = time.time()
        with state_lock:
            for item in items:
                if item["active"]:
                    elapsed = now - item["start_time"]
                    rem_time = max(0, int(60.0 - elapsed))
                    rem_bids = 5 - item["bids_count"]
                    winner = item["highest_bidder"] if item["highest_bidder"] else "Nenhum"
                    lines.append(
                        f"ID: {item['id']} | Nome: {item['name']} | Preço Atual: R$ {item['current_price']:.2f} | "
                        f"Líder: {winner} | Status: Ativo ({rem_time}s restantes, {rem_bids} lances restantes)"
                    )
                else:
                    winner = item["highest_bidder"]
                    if winner:
                        lines.append(
                            f"ID: {item['id']} | Nome: {item['name']} | Preço Final: R$ {item['current_price']:.2f} | "
                            f"Arrematado por: {winner} | Status: Encerrado"
                        )
                    else:
                        lines.append(
                            f"ID: {item['id']} | Nome: {item['name']} | Preço Inicial: R$ {item['current_price']:.2f} | "
                            f"Status: Encerrado (Sem lances)"
                        )
        return "\n".join(lines)
        
    elif cmd_type == "bid":
        if len(parts) < 3:
            return "Erro: Uso correto: bid <id_item> <valor>"
        try:
            item_id = int(parts[1])
            bid_val = float(parts[2])
        except ValueError:
            return "Erro: Parâmetros inválidos. ID deve ser int e Valor deve ser float."
            
        target_item = None
        should_end = False
        
        with state_lock:
            for item in items:
                if item["id"] == item_id:
                    target_item = item
                    break
            
            if not target_item:
                return "Erro: Item não encontrado."
                
            if not target_item["active"]:
                return "Erro: O leilão deste item já está encerrado."
                
            if bid_val <= target_item["current_price"]:
                return f"Erro: O lance deve ser maior que o preço atual (R$ {target_item['current_price']:.2f})."
                
            # Atualiza lance
            target_item["current_price"] = bid_val
            target_item["highest_bidder"] = username
            target_item["highest_bidder_addr"] = client_addr
            target_item["bids_count"] += 1
            
            if target_item["bids_count"] >= 5:
                should_end = True
                
        # Notifica todos os usuarios online sobre o novo lance
        broadcast(f"Novo lance de {username} no item {target_item['id']} ({target_item['name']}): R$ {bid_val:.2f}")
        
        if should_end:
            end_auction(target_item)
            
        return "Lance aceito com sucesso!"
        
    elif cmd_type == "status":
        lines = ["\n--- Status Atual dos Itens ---"]
        with state_lock:
            for item in items:
                winner = item["highest_bidder"] if item["highest_bidder"] else "Nenhum"
                status_str = "Ativo" if item["active"] else "Encerrado"
                lines.append(
                    f"ID: {item['id']} | Nome: {item['name']} | "
                    f"Líder/Vencedor: {winner} | Preço: R$ {item['current_price']:.2f} | Status: {status_str}"
                )
        return "\n".join(lines)
        
    elif cmd_type == "logout":
        return "logout_success"
        
    else:
        return f"Erro: Comando desconhecido '{cmd_type}'."


def client_handler(username, client_addr, client_sock):
    # Conexao RDT dedicada para este cliente
    conn = RDTConnection(client_sock, client_addr, f"SERVER_{username}")
    
    with state_lock:
        if username in online_users:
            online_users[username]["conn"] = conn
            
    # Responde "voce esta online"
    try:
        conn.send("MSG:RESP:você está online".encode("utf-8"))
    except Exception:
        cleanup_user(username)
        return
        
    print(f"[Servidor] Usuário '{username}' logado com sucesso de {client_addr}.")
    broadcast(f"Usuário '{username}' entrou no leilão.")
    
    # Loop de recebimento de comandos
    while True:
        try:
            payload = conn.recv()
            if not payload:
                break
                
            cmd = payload.decode("utf-8").strip()
            print(f"[Servidor] Comando recebido de {username}: {cmd}")
            res = process_command(username, client_addr, cmd)
            
            if res == "logout_success":
                conn.send(b"MSG:RESP:logout_success")
                break
            else:
                conn.send(f"MSG:RESP:{res}".encode("utf-8"))
        except Exception as e:
            print(f"[Servidor] Conexão com {username} interrompida: {e}")
            break
            
    cleanup_user(username)


def cleanup_user(username):
    with state_lock:
        user_info = online_users.pop(username, None)
        
    if user_info:
        try:
            user_info["conn"].close()
        except Exception:
            pass
        print(f"[Servidor] Usuário '{username}' saiu/desconectado.")
        broadcast(f"Usuário '{username}' saiu do leilão.")


def main_listener():
    # Socket principal escutando na porta 9000
    main_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    main_sock.bind((SERVER_HOST, SERVER_PORT))
    print(f"[Servidor] Escutando em {SERVER_HOST}:{SERVER_PORT}")
    
    # Configura os tempos de inicio de cada item
    now = time.time()
    for item in items:
        item["start_time"] = now
        
    # Inicializa monitor de tempo do leilao
    monitor_thread = threading.Thread(target=auction_monitor, daemon=True)
    monitor_thread.start()
    
    while True:
        try:
            packet, client_addr = main_sock.recvfrom(BUFFER_SIZE)
            if not packet:
                continue
                
            try:
                pkt_type, seq, payload = parse_packet(packet)
            except ValueError:
                continue
                
            if pkt_type == "D":
                # Responde com ACK na porta principal
                ack = make_packet("A", seq, b"")
                main_sock.sendto(ack, client_addr)
                
                # Trata comando de login
                cmd = payload.decode("utf-8").strip()
                if cmd.startswith("login "):
                    parts = cmd.split()
                    if len(parts) < 2:
                        continue
                    username = parts[1]
                    
                    with state_lock:
                        user_exists = username in online_users
                        
                    if user_exists:
                        # Responde erro temporario usando uma conexao RDT descartavel
                        def send_err():
                            try:
                                err_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                                err_sock.bind(("", 0))
                                conn = RDTConnection(err_sock, client_addr, "SERVER_ERR")
                                conn.send("MSG:RESP:Erro: Este nome de usuário já está em uso.".encode("utf-8"))
                                conn.close()
                            except Exception:
                                pass
                        threading.Thread(target=send_err, daemon=True).start()
                    else:
                        # Cria socket dedicado e thread para o cliente
                        client_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                        client_sock.bind(("", 0)) # Porta efemera
                        
                        with state_lock:
                            online_users[username] = {
                                "addr": client_addr,
                                "sock": client_sock,
                                "conn": None
                            }
                            
                        handler_thread = threading.Thread(
                            target=client_handler,
                            args=(username, client_addr, client_sock),
                            daemon=True
                        )
                        handler_thread.start()
        except Exception as e:
            print(f"[Servidor] Erro no loop principal: {e}")
            break


def main():
    seed_loss(LOSS_SEED)
    
    # Garante pasta de itens cadastrados
    os.makedirs("server_items", exist_ok=True)
    
    # Thread do listener principal
    listener_thread = threading.Thread(target=main_listener, daemon=True)
    listener_thread.start()
    
    print("[Servidor] AuctionCIn iniciado. Pressione Ctrl+C para encerrar.")
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\n[Servidor] Encerrando...")


if __name__ == "__main__":
    main()
