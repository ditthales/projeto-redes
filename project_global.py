# Configurações globais do projeto
BUFFER_SIZE = 1024
PACKET_HEADER_SIZE = 4
PAYLOAD_SIZE = BUFFER_SIZE - PACKET_HEADER_SIZE
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 9000
DATA_DIR = "data"
PREFIX = "leilao_"
INPUT_PATH = "input/sample_img.jpg"  #ou também "input/sample.txt"
OUTPUT_DIR = "client_out"
TIMEOUT_SEC = 1.0
LOSS_PROB = 0.2
LOSS_SEED = None
DEBUG_RDT = False