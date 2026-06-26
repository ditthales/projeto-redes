import random
import socket
import threading
import queue
from project_global import BUFFER_SIZE, LOSS_PROB, PACKET_HEADER_SIZE, TIMEOUT_SEC, DEBUG_RDT


def seed_loss(seed) -> None:
    if seed is not None:
        random.seed(seed)


def make_packet(pkt_type: str, seq: int, payload: bytes) -> bytes:
    pkt_type_byte = pkt_type.encode("ascii")
    length_bytes = len(payload).to_bytes(2, "big")
    return pkt_type_byte + bytes([seq]) + length_bytes + payload


def parse_packet(packet: bytes) -> tuple[str, int, bytes]:
    if len(packet) < PACKET_HEADER_SIZE:
        raise ValueError("Invalid packet")
    pkt_type = chr(packet[0])
    seq = packet[1]
    length = int.from_bytes(packet[2:4], "big")
    payload = packet[4:4 + length]
    return pkt_type, seq, payload


def send_with_loss(sock: socket.socket, data: bytes, addr: tuple[str, int], label: str) -> None:
    if random.random() < LOSS_PROB:
        if DEBUG_RDT:
            print(f"DROP {label}")
        return
    sock.sendto(data, addr)


def rdt_send(sock: socket.socket, addr: tuple[str, int], payload: bytes, seq: int, role: str) -> int:
    while True:
        packet = make_packet("D", seq, payload)
        if DEBUG_RDT:
            print(f"{role} SEND DATA seq={seq} len={len(payload)}")
        send_with_loss(sock, packet, addr, f"{role} DATA seq={seq}")

        sock.settimeout(TIMEOUT_SEC)
        try:
            response, _ = sock.recvfrom(BUFFER_SIZE)
        except socket.timeout:
            if DEBUG_RDT:
                print(f"{role} TIMEOUT waiting ACK seq={seq}")
            continue
        finally:
            sock.settimeout(None)

        try:
            pkt_type, ack_seq, _ = parse_packet(response)
        except ValueError:
            if DEBUG_RDT:
                print(f"{role} IGNORE invalid ACK")
            continue

        if pkt_type == "A" and ack_seq == seq:
            if DEBUG_RDT:
                print(f"{role} RECV ACK seq={ack_seq}")
            return 1 - seq

        if DEBUG_RDT:
            print(f"{role} IGNORE unexpected packet type={pkt_type} seq={ack_seq}")


def rdt_recv(sock: socket.socket, expected_seq: int, role: str) -> tuple[bytes, tuple[str, int], int]:
    while True:
        packet, addr = sock.recvfrom(BUFFER_SIZE)
        try:
            pkt_type, seq, payload = parse_packet(packet)
        except ValueError:
            if DEBUG_RDT:
                print(f"{role} IGNORE invalid packet")
            continue

        if pkt_type != "D":
            if DEBUG_RDT:
                print(f"{role} IGNORE non-data packet type={pkt_type}")
            continue

        if seq == expected_seq:
            if DEBUG_RDT:
                print(f"{role} RECV DATA seq={seq} len={len(payload)}")
            ack = make_packet("A", seq, b"")
            send_with_loss(sock, ack, addr, f"{role} ACK seq={seq}")
            return payload, addr, 1 - expected_seq

        if DEBUG_RDT:
            print(f"{role} DUPLICATE DATA seq={seq} (expected {expected_seq})")
        ack = make_packet("A", 1 - expected_seq, b"")
        send_with_loss(sock, ack, addr, f"{role} ACK seq={1 - expected_seq}")


class RDTConnection:
    def __init__(self, sock: socket.socket, target_addr: tuple[str, int], role: str):
        self.sock = sock
        self.target_addr = target_addr
        self.role = role
        
        self.send_seq = 0
        self.expected_recv_seq = 0
        
        self.send_lock = threading.Lock()
        self.ack_event = threading.Event()
        self.last_ack_seq = None
        
        self.recv_queue = queue.Queue()
        self.running = True
        
        # Start receiver thread
        self.receiver_thread = threading.Thread(target=self._receiver_loop, daemon=True)
        self.receiver_thread.start()

    def _receiver_loop(self):
        while self.running:
            try:
                packet, addr = self.sock.recvfrom(BUFFER_SIZE)
                if not packet:
                    continue
                
                try:
                    pkt_type, seq, payload = parse_packet(packet)
                except ValueError:
                    if DEBUG_RDT:
                        print(f"[{self.role}] IGNORE invalid packet")
                    continue
                
                if pkt_type == "A":
                    # Only accept ACK from our target_addr (or if it's the server, the client's current port)
                    if addr == self.target_addr:
                        if DEBUG_RDT:
                            print(f"[{self.role}] RECV ACK seq={seq}")
                        self.last_ack_seq = seq
                        self.ack_event.set()
                    else:
                        if DEBUG_RDT:
                            print(f"[{self.role}] IGNORE ACK from unexpected address {addr}")
                elif pkt_type == "D":
                    if seq == self.expected_recv_seq:
                        if DEBUG_RDT:
                            print(f"[{self.role}] RECV DATA seq={seq} len={len(payload)}")
                        
                        # Send ACK
                        ack = make_packet("A", seq, b"")
                        send_with_loss(self.sock, ack, addr, f"{self.role} ACK seq={seq}")
                        self.expected_recv_seq = 1 - self.expected_recv_seq
                        
                        # Redirect if client and received from different port
                        if self.role == "CLIENT" and addr != self.target_addr:
                            if DEBUG_RDT:
                                print(f"[{self.role}] Redirection detected: {self.target_addr} -> {addr}")
                            self.target_addr = addr
                            self.send_seq = 0
                            
                        self.recv_queue.put((payload, addr))
                    else:
                        if DEBUG_RDT:
                            print(f"[{self.role}] DUPLICATE DATA seq={seq} (expected {self.expected_recv_seq})")
                        # ACK the other sequence number
                        ack = make_packet("A", 1 - self.expected_recv_seq, b"")
                        send_with_loss(self.sock, ack, addr, f"{self.role} DUP ACK seq={1 - self.expected_recv_seq}")
            except Exception as e:
                if self.running and DEBUG_RDT:
                    print(f"[{self.role}] Receiver loop error: {e}")
                break

    def send(self, payload: bytes):
        with self.send_lock:
            while self.running:
                packet = make_packet("D", self.send_seq, payload)
                self.ack_event.clear()
                
                if DEBUG_RDT:
                    print(f"[{self.role}] SEND DATA seq={self.send_seq} len={len(payload)} to {self.target_addr}")
                send_with_loss(self.sock, packet, self.target_addr, f"{self.role} DATA seq={self.send_seq}")
                
                # Wait for ACK
                if self.ack_event.wait(timeout=TIMEOUT_SEC):
                    if not self.running:
                        raise ConnectionAbortedError("Connection closed")
                    if self.last_ack_seq == self.send_seq:
                        self.send_seq = 1 - self.send_seq
                        return
                else:
                    if DEBUG_RDT:
                        print(f"[{self.role}] TIMEOUT waiting ACK seq={self.send_seq}")
            raise ConnectionAbortedError("Connection closed")

    def recv(self) -> bytes:
        while self.running:
            try:
                payload, addr = self.recv_queue.get(timeout=1.0)
                return payload
            except queue.Empty:
                continue
        raise ConnectionAbortedError("Connection closed")

    def close(self):
        self.running = False
        try:
            self.sock.close()
        except Exception:
            pass
