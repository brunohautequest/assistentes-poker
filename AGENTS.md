# Guia para o próximo assistente (Codex / ChatGPT)

Leia este arquivo inteiro antes de mexer em qualquer coisa. Ele foi escrito em 15/12/2026 pelo assistente
que construiu estes apps junto com o usuário. O histórico detalhado de cada mudança está em `melhorias.md`.

## Regras do usuário (valem para tudo)

- Faça exatamente o que ele pedir, do jeito que ele pedir. Não faça diferente.
- Não pressuponha nada e não aja com base em suposições.
- Se tiver dúvida, ou achar que algo deveria ser feito de outro jeito, PERGUNTE ANTES e espere a resposta.
  Uma pergunta só, em texto simples, no fim da resposta (ele não gosta de janelas de pergunta).
- Não questione como ele classifica ou nomeia as coisas e não acrescente comentários ou conclusões que ele
  não pediu.
- Responda em português, sem jargão; explique termos técnicos quando precisar usá-los.
- Depois de mudar um app que está aberto, reinicie o app para valer (veja "Como rodar") e anote a mudança
  em `melhorias.md` (data, o que mudou, como foi conferido).

## Limites combinados (não mudar)

- Leitura da memória do Prominence é SÓ LEITURA. Nunca escrever na memória do jogo nem injetar código.
- Nunca ler, mostrar ou usar as cartas fechadas de jogadores reais (pessoas da Steam), nem calcular algo
  que entregue essa informação (ex.: chance de cada adversário com as cartas dele). O usuário pediu isso
  várias vezes e a resposta foi não: seria trapaça contra outras pessoas. Cartas de BOTS (nome começando
  com "Npc:") podem ser mostradas pelo botão VER CARTAS.
- A chave do Claude fica em `prominence/chave_claude.txt`. Nunca exibir, copiar para outro lugar nem
  versionar no git (está no `.gitignore`).

## O que existe aqui

Dois assistentes de poker em Python 3.12 (Windows), com janelinha em Tkinter sempre por cima do jogo:

1. **Poker Night (Discord)**: lê a mesa do jogo Poker Night dentro de uma call do Discord pela tela,
   sugere a jogada e pode jogar sozinho (F8 liga/desliga) com toque virtual, sem mexer no mouse.
2. **Prominence Poker (Steam, Unreal Engine 4.27)**: lê a mesa pela MEMÓRIA do jogo (a tela é só reserva),
   mostra cartas, combinação, a jogada sugerida com valor, explicação ("Por quê") e estatísticas.

Os dois usam o mesmo motor de estratégia (`estrategia.py`).

## Mapa dos arquivos: onde mexer

| Quero mudar... | Arquivo |
|---|---|
| Estratégia (quando apostar, pagar, desistir; textos de explicação e "Por quê") | `estrategia.py` (compartilhado) |
| Pré-flop por equilíbrio (tabelas CFR) | `preflop_equilibrio.py` (consulta), `gerar_preflop.py` e `gerar_equidades.py` (geram `modelos/preflop_equilibrio.json` e `modelos/equidade_169.npz`) |
| Decisão do Prominence (adapta o motor; modo VER CARTAS) | `prominence/decisao.py` (`decidir`, `decidir_vendo`) |
| Janelinha do Prominence (visual, botões, cores) | `prominence/assistente.py`, classe `Janela` |
| Laço de leitura do Prominence (memória primeiro, tela de reserva) | `prominence/assistente.py`, classe `Trabalhador` (`_passo`, `_passo_memoria`) |
| Leitura da memória do Prominence (mapa dos campos) | `prominence/memoria_mesa.py` (o mapa está no topo do arquivo) |
| Tabela de nomes/objetos do Unreal | `prominence/unreal.py` |
| Leitura de tela do Prominence (reserva) | `prominence/leitor_cartas.py`, `leitor_numeros.py`, `leitor_marcadores.py` |
| Claude como leitor reserva de carta desconhecida | `prominence/claude_ajuda.py` |
| Janelinha do Discord | `assistente.py` (raiz) |
| Leitura da mesa do Discord | `mesa.py`, `cartas.py`, `leitor_texto.py`, `discord_tela.py`, `posicao.py`, `acompanhamento.py` |
| Jogar sozinho no Discord (toque virtual) | `jogador.py`, `toque.py` |
| Registro de mãos e relatórios (Discord) | `registro.py`, `relatorio.py`, `perfil.py`, dados em `registro/*.csv` |
| Opções do Discord | `config.json` (`entrada_minima`), `estado.json` (modo jogar sozinho) |

Arquivos/pastas de dados (não versionados no git por serem grandes): `gravacoes/`, `prominence/gravacoes/`,
`capturas/`, `diagnostico/`, `prominence/busca_memoria/`, `prominence/comparacao/`.

## Como rodar

- Prominence: `Abrir assistente Prominence.bat` (ou `pyw -3.12 prominence\assistente.py`).
  Para reiniciar: encerrar o processo `pythonw ... prominence\assistente.py` e abrir de novo.
- Discord: `Abrir assistente.bat`. Para reiniciar com segurança (espera não ser a vez do usuário e mantém
  o modo): `py -3.12 reiniciar.py`.
- Testes do motor e da leitura do Discord: `py -3.12 testes/rodar_testes.py` (tem que terminar em TUDO OK).
- Pacotes usados: numpy, opencv-python, Pillow, winrt (OCR do Windows), anthropic, vgamepad.

## Memória do Prominence (resumo; detalhes em `prominence/memoria_mesa.py`)

- Objeto `BP_GameClient_C` (acha pela tabela de objetos do Unreal, `unreal.py`):
  +0x2a8 dealer, +0x2ac small blind, +0x2b0 big blind (números dos lugares), +0x2b4 de quem é a vez,
  +0x2b8..+0x2c4 flop e turn (1..52), +0x2c8/+0x2d0 valores dos blinds, +0x2dc situação da mão
  (2 entre mãos, 3 apostando, 4 pagando), +0x2e0 vetor dos 9 lugares.
- Registro de cada lugar: +0x18 fichas, +0x28 aposta na rodada, +0x30 o que já pôs antes, +0x64 estado
  (1 esperando, 2/3 desistiu, 4 jogando, 5 all-in), +0x24/+0x48 cartas, +0x40 ID da Steam, +0x50 nome,
  +0x78 nome de bot ("Npc:...").
- ATENÇÃO: +0x2a4 NÃO é o lugar do usuário (erro já corrigido). O lugar do usuário é o registro cujo ID da
  Steam (+0x40) é igual à conta ativa da Steam (registro do Windows `HKCU\Software\Valve\Steam\ActiveProcess`,
  `ActiveUser` + 76561197960265728).
- River: 5ª carta da lista de bytes em GameClient+0x628 (as 4 primeiras repetem flop e turn). Ali sobra
  a carta da mão anterior até sair o river novo; o app guarda o valor que havia quando saiu o turn e só aceita
  quando mudar (ou quando a carta estiver virada nos objetos `Card`, valor em +0x238).
- Antes do flop a lista do flop/turn ainda tem as cartas da mão anterior: se ninguém pôs fichas em rodada
  anterior (+0x30 de todos = 0), a mesa é tratada como vazia.
- A mesa (GameClient) é procurada ao abrir e de novo sempre que a leitura falha por 3 s (no máximo a cada 5 s):
  cobre abrir o app antes de sentar, trocar de mesa e reabrir o jogo (`MesaMemoria._procurar`).
- Pote = soma de (aposta + o que já pôs antes) de todos. Conferido no pré-flop e no flop; turn/river e mesas
  com 3+ adversários ainda não foram conferidos.
- Cartas: 1..13 ouros, 14..26 paus, 27..39 copas, 40..52 espadas, do 2 ao Ás.

## Pela metade (próximos passos)

1. **Prominence "Jogar sozinho" com botão liga/desliga** (pedido do usuário). O jogo não tem atalho de
   teclado e o usuário NÃO quer que o mouse dele se mexa. Caminho escolhido: controle virtual (pacote
   `vgamepad` instalado; driver ViGEmBus versão 1.17 funcionando, com 3 entradas duplicadas com erro no
   Gerenciador de Dispositivos, restos de instalação). O usuário pediu que o controle virtual imite o de
   PS4 (`vg.VDS4Gamepad`) em vez do de Xbox; o de PS4 só chega ao jogo pelo Steam Input (testar).
   Já descoberto com o controle virtual de Xbox, na vez do usuário:
   - analógico ESQUERDO escolhe a opção do menu radial: para baixo = FOLD; para a esquerda destacou RAISE
     (eixo X parece invertido; PAGAR/PASSAR deve ser para a direita-cima: testar);
   - analógico DIREITO abre o painel de aumento e escolhe o valor pelo ângulo; no painel: A = RAISE,
     B = CANCEL, Y = ALL IN, LB/RB ajustam o valor;
   - ainda não confirmado como a jogada entra (segurar o analógico e apertar A?). Testar só quando passar
     for de graça (pagar = 0) e conferir pela memória (de quem é a vez muda).
   - IMPORTANTE: com o controle virtual ligado, o controle de PS5 do usuário parou de funcionar no jogo
     (a Steam troca a ordem dos controles). Criar o controle virtual só enquanto o modo estiver ligado e
     destruir ao desligar. Começar sempre desligado.
2. Conferir o pote no turn/river e mesas com 3+ adversários pela memória.
3. (Opcional, o usuário disse "agora não") estimativa da chance de cada adversário pelas apostas (sem
   ler cartas de ninguém).

## Preferências de visual e de sugestão (já combinadas)

- Janelinha do Prominence: cartas em "cartinhas" no topo; combinação em inglês (Pair of Queens, Flush...);
  faixa colorida com a jogada e o valor (verde aposta/aumento, azul pagar/passar, vermelho desistir,
  laranja all-in); contorno da janela com a mesma cor (3 px, sutil); opacidade 80%; explicação e "Por quê"
  embaixo; estatísticas no rodapé. Sem a linha "Desistiram", sem "colar chave do Claude".
- Pré-flop por equilíbrio: a sugestão segue a ação mais frequente (sem sorteio).
- O assistente do Discord fica no modo "só sugerir" salvo pedido contrário.
