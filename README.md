# Terceira Entrega - AuctionCIn (Sistema de Leilão Multi-Usuário com RDT 3.0)

## Integrantes
- Thales Vinicius Gomes Fraga
- Michelly Emanuela da Silva

## Visão Geral
Este projeto implementa a **Entrega 3** do sistema **AuctionCIn - Leilão Multi-Usuário** para a disciplina de Fundamentos de Redes de Computadores do CIn-UFPE.
A aplicação estende a transferência confiável de arquivos usando **RDT 3.0** (Stop-and-Wait com temporizador e números de sequência 0/1 sobre UDP) para suportar múltiplos clientes simultâneos de maneira interativa via linha de comando.

---

## Arquitetura de Concorrência e Redirecionamento

Para evitar colisões no recebimento de pacotes em conexões simultâneas e garantir a integridade dos dados sob o protocolo RDT 3.0:
1. **Redirecionamento de Portas (Estilo TFTP):**
   - O servidor escuta na porta principal `9000` apenas para receber solicitações de `login`.
   - Ao receber um login válido, o servidor aloca uma porta efemera (`socket` e thread dedicados) para o cliente.
   - O servidor envia a resposta `"você está online"` a partir desta porta dedicada.
   - O cliente detecta que a origem mudou e atualiza automaticamente o endereço de destino do servidor para todas as mensagens subsequentes (`list`, `bid`, `status`, `logout`).
2. **Processamento em Segundo Plano (Background Threading):**
   - No cliente, um thread em segundo plano gerencia a escuta de dados na porta UDP local.
   - Isso permite que o usuário digite comandos no console livremente, enquanto atualizações de lances (Broadcast) e transferências de arquivos (arrematados) ocorrem em segundo plano de forma concorrente e sem interferência mútua.
3. **Classificação de Mensagens:**
   - As mensagens enviadas pelo servidor possuem prefixos (`MSG:RESP:`, `MSG:BCST:`, `NAME:`, `FILE_DATA:`) para separar fluxos de controle, respostas a comandos, broadcasts globais e dados de transferência de arquivos.

---

## Regras de Negócio do Leilão

- **Duração do Item:** Cada item fica em leilão por exatamente **60 segundos** após o início do servidor, ou até receber um limite de **5 lances válidos** (o que ocorrer primeiro).
- **Valor dos Lances:** Cada lance deve ser estritamente maior que o lance atual de cada item.
- **Broadcast:** Ao receber um lance válido, todos os clientes online recebem imediatamente a atualização na tela.
- **Entrega Confiável do Item:** Quando o leilão é encerrado, o arquivo `.txt` associado ao item (previamente cadastrado na pasta `server_items/`) é transmitido via **RDT 3.0** para o cliente vencedor e salvo na pasta `client_out/` deste cliente.

---

## Estrutura do Projeto

- [client.py](file:///Users/ditthales/Desktop/projeto%20redes/client.py): Aplicação cliente interativa.
- [server.py](file:///Users/ditthales/Desktop/projeto%20redes/server.py): Servidor gerenciador de leilões e conexões concorrentes.
- [test_auction.py](file:///Users/ditthales/Desktop/projeto%20redes/test_auction.py): Script de testes integrados e validação automatizada de fluxo.
- [rdt_utils.py](file:///Users/ditthales/Desktop/projeto%20redes/rdt_utils.py): Implementação do protocolo RDT 3.0 e da classe thread-safe `RDTConnection`.
- [header_utils.py](file:///Users/ditthales/Desktop/projeto%20redes/header_utils.py): Funções de empacotamento de headers de arquivos.
- [project_global.py](file:///Users/ditthales/Desktop/projeto%20redes/project_global.py): Configurações e parâmetros globais.
- `server_items/`: Contém os arquivos de texto reais correspondentes a cada item a leiloar (`Carro.txt`, `Notebook.txt`, `Celular.txt`).
- `client_out/`: Pasta criada nos clientes para salvar os arquivos de itens arrematados.

---

## Como Executar

### 1. Iniciar o Servidor
Abra um terminal na raiz do projeto e execute:
```bash
python3 server.py
```

### 2. Iniciar múltiplos Clientes
Abra novos terminais e em cada um execute:
```bash
python3 client.py
```

### 3. Executar Teste Automatizado Rápido
Para executar um cenário automatizado completo de validação (login com redirecionamento de porta, listagem de itens, lances, broadcasts e logout):
```bash
python3 test_auction.py
```

---

## Comandos Disponíveis no Cliente

Após iniciar o cliente, digite os comandos na tela:
1. **Entrar no Leilão:**
   ```
   login <nome_do_usuario>
   ```
2. **Listar Itens Disponíveis:**
   ```
   list
   ```
3. **Fazer um Lance em um Item:**
   ```
   bid <id_item> <valor_lance>
   ```
   *(Exemplo: `bid 1 650`)*
4. **Visualizar Líderes do Leilão:**
   ```
   status
   ```
5. **Sair do Leilão:**
   ```
   logout
   ```
