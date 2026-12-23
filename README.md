# Artemísia Papelaria Alternativa — Controle de Almoxarifado

Sistema web hospedado no computador e acessível pelo celular ou outros computadores na mesma rede Wi-Fi/LAN para controle de estoque da papelaria.

## Funcionalidades

- **Cadastro e Edição com Foto Opcional**: Nome, categoria (Papéis A4/A5, Fotográfico, Adesivo, Colas e Fitas, Tintas Canon e HP, etc.), localização, unidade, quantidade, estoque mínimo, observações e **foto opcional do material** (galeria ou câmera do celular).
- **Gerador de Código de Barras Único**: Gera automaticamente códigos Code 128 exclusivos (`ALM000001`, `ALM000002`, ...) ou aceita um código já existente.
- **Leitor pela Câmera do Celular**: Aba **Ler Código** com câmera ao vivo, troca de câmera, lanterna, **Ler por Foto** e leitor USB/busca manual. Ao ler, abre imediatamente o item (com foto, se cadastrada) para **Diminuir (Retirada)** ou **Aumentar (Entrada)** a quantidade.
- **Download de PDF com Todos os Códigos de Barras**: Gera PDF A4 vetorial com identidade visual da Artemísia (Padrão 3×7, Grande 2×5 ou Compacto 3×9) para colar nas prateleiras e embalagens.
- **Início Automático com o Windows**: Pode ser ativado/desativado diretamente dentro do site (botão **Rede / Celular**) ou clicando em `ativar_inicio_automatico.bat` / `desativar_inicio_automatico.bat`.
- **100% Local e Offline**: Banco SQLite (`data/almoxarifado.db`) e fotos otimizadas (`data/uploads/`).

## Como Iniciar

- **Manualmente**: dê dois cliques em `iniciar.bat`.
- **Automaticamente ao ligar o computador**:
  - Pelo próprio site: clique em **Rede / Celular** no topo direito e ative a chave **Iniciar ao ligar o computador**; **ou**
  - Dê dois cliques em `ativar_inicio_automatico.bat` (e `desativar_inicio_automatico.bat` se quiser desativar depois).

## Como Ativar o Link `almoxarifadoartemisia.com`

O servidor escuta automaticamente nas portas padrão **80 (HTTP)** e **443 (HTTPS)** (além de `8000` e `8443`) e já inclui `almoxarifadoartemisia.com` no certificado HTTPS local.

1. **Neste computador**: dê dois cliques em `configurar_dominio_local.bat` (aceite o aviso de Administrador). Isso adiciona `almoxarifadoartemisia.com` ao arquivo `hosts` do Windows e libera as portas no Firewall automaticamente. Depois basta abrir **`https://almoxarifadoartemisia.com`**.
2. **Nos celulares da rede Wi-Fi**:
   - **Forma mais rápida (sem mexer no roteador)**: clique em **Rede / Celular** no topo do site e leia o QR Code (usa o IP da rede, ex: `https://192.168.2.109`).
   - **Para usar `https://almoxarifadoartemisia.com` também nos celulares**: configure uma entrada de DNS local no roteador Wi-Fi apontando `almoxarifadoartemisia.com` para o IP deste computador (ou aponte o registro A do domínio caso registre o `.com`).
3. Na primeira vez que acessar via HTTPS no celular/navegador, aceite o aviso de certificado local (**Avançado → Ir para o site**) para liberar a câmera.
