# Segunda Entrega - UDP File Transfer com RDT 3.0

## Integrantes
- Thales Vinicius Gomes Fraga
- Michelly Emanuela da Silva

## Visão geral
Este projeto implementa transmissão de arquivos via UDP com pacotes de até 1024 bytes. O cliente envia um arquivo para o servidor, o servidor armazena, renomeia com o prefixo "leilao_" e devolve o arquivo renomeado ao cliente. A transferência agora usa RDT 3.0 (stop-and-wait com ACK e timeout) em camada de aplicação.

## Estrutura
- client.py: envia o arquivo e recebe o retorno
- server.py: recebe, armazena, renomeia e devolve
- header_utils.py: cria e ler o header
- rdt_utils.py: implementa RDT 3.0 (ACK, timeout e perda simulada)
- project_global.py: seta as configurações globais do projeto
- data/: pasta fixa para arquivos do servidor
- client_out/: pasta para arquivos retornados ao cliente (criada automaticamente)

## Como executar
1. Em um terminal, execute o servidor:
   python3 server.py
2. Em outro terminal, execute o cliente:
   python3 client.py

## Configuração
- Em client.py, ajuste INPUT_PATH para o arquivo que deseja enviar.
- O servidor escuta em 127.0.0.1:9000 e o cliente envia para 127.0.0.1:9000.
- Ajuste LOSS_PROB e TIMEOUT_SEC em project_global.py para simular perdas e timeout.
- (Opcional) Defina LOSS_SEED para reproduzir o mesmo padrão de perdas.

## Testes recomendados
- Enviar um arquivo .txt pequeno
- Enviar uma imagem (.png ou .jpg)

## Observações
- O protocolo usa um header simples com nome e tamanho antes dos bytes do arquivo.
- O tamanho máximo de cada pacote e 1024 bytes (BUFFER_SIZE) e o payload tem 1020 bytes.
- Cada envio e recebimento imprime eventos (envio, ACK, timeout, perda e duplicata).
- Codigo comentado e modularizado conforme solicitado.
# projeto-redes
