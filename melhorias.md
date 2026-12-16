# Diário de melhorias do assistente

Cada ciclo de melhoria anota aqui o que viu nos dados e o que mudou.

## 14/12/2026

- **Leitura:** Dama inclinada, paus × espadas na mesa, pote ao lado do ícone de fichas, botão "CALL (ALL IN)", sua vez percebida pelo relógio verde e pelo painel de aumento.
- **Velocidade:** de ~1 leitura a cada 0,8 s para 5 a 10 leituras por segundo.
- **Estratégia:** tabela pré-flop; posição na mesa (botão D); poucas fichas (all-in ou desiste).
- **Ajuste contra os bots:** usa os dados gravados. Com 56 casos, os bots desistiam só 5% quando alguém aumentava e re-aumentavam 32%. Por isso: nada de roubar blinds com mão fraca, sem blefes, apostas maiores com mão forte e pagar/re-aumentar mais os aumentos deles.
- **Registro:** jogadas de cada jogador; placar mão a mão; relatório com o estilo de cada bot.
- **Ciclo automático:** testes em `testes/rodar_testes.py`; reinício seguro em `reiniciar.py` (espera não ser a sua vez e mantém a posição da janela e o modo).

### 14/12 ~13h50: "sua vez" mais firme (pedido seu)
- **Observação:** 3 minutos ao vivo, 508 leituras. O relógio verde vai do cheio a zero em 20 a 30 s. Fora da sua vez, a área do avatar nunca passou de 1,6% de verde.
- **Problema 1:** o limite do relógio era 12%, então ele só era percebido até sobrar ~20% do tempo.
- **Correção 1:** limite em 3%; agora é percebido até sobrar ~5% do tempo.
- **Problema 2:** uma leitura falha isolada (botões vindo vazios) fazia a "sua vez" piscar.
- **Correção 2:** a sua vez liga na hora e só desliga depois de 0,6 s sem nenhum sinal; os botões de pré-ação (CHECK/FOLD, CALL ANY) desligam na hora.

### 14/12 ~13h50: ciclo automático
- **Dados:** 33 mãos suas (−$345; ainda menos de 100 mãos); os bots seguem desistindo só 4% e re-aumentando 34% diante de aumento (87 casos).
- **Diagnóstico e log:** sem casos novos de "sua vez sem sugestão" e sem erros.
- **Seu print (7♠ 8♣ contra aumento de $30):** a sua vez foi percebida (botões lidos e relógio em 8%); a sugestão foi FOLD.
- **Observação:** as últimas mãos são quase todas FOLD antes do flop; várias podem ser tempo esgotado com você longe.
- **Mudanças:** nenhuma; aguardando você dizer o que exatamente "não resolveu".

### 14/12 ~14h20: ciclo automático
- **Dados:** sem dados novos. O Poker Night não estava aberto no Discord e o assistente estava fechado.
- **Medição pendente:** a janelinha comparada com a mesa (atraso do aviso da sua vez) não pôde ser feita; fica para quando o jogo estiver aberto.
- **Mudanças:** nenhuma; não reabri o assistente.

### 14/12 ~14h50: ciclo automático
- **Dados:** nenhuma mão nova; o jogo e o assistente seguem fechados.
- **Diagnóstico das 13:47:** a faixa verde "LEVEL UP!" do fim da mão passou por cima do seu avatar e foi confundida com o relógio verde. Isso fez o assistente achar que era a sua vez, com você já fora da mão. O limite menor do relógio (3%) deixou esse alarme falso aparecer.
- **Correção:** quando a área logo à esquerda do avatar também está verde, é a faixa e não o relógio. Nessa área, a faixa deixa 58% de verde e as suas vezes de verdade no máximo 4%.
- **Testes:** dois casos novos guardados em `testes/casos/`: o LEVEL UP e o relógio já no fim, que tem que continuar contando. Resultado: TUDO OK.
- **Assistente:** não reabri, porque estava fechado; a versão nova vale quando você abrir.

### 14/12 ~15h20: ciclo automático
- **Dados:** sem dados novos; o assistente segue fechado e não há diagnóstico nem erro novo.
- **Mudanças:** nenhuma.

### 14/12: "jogar sozinho" sem mexer no seu cursor (pedido seu)
- **Antes:** o modo levava o seu cursor até o botão e voltava, porque o Discord ignora o clique "por trás".
- **Agora:** toque virtual do Windows (`toque.py`). O Windows simula um toque de tela sensível ao toque e o cursor não vai até o botão: só some por ~0,1 s e volta pro lugar. Também não precisa mais esperar você parar de mexer o mouse.
- **Teste no jogo:** um toque no botão de emoji abriu o painel e outro fechou; o cursor ficou no mesmo lugar.
- **Testes:** TUDO OK.

### 14/12 ~15h40: apostas e aumentos não confirmados (pedido seu)
- **Erro visto no seu print (K♦ J♦):** com poucas fichas, o painel de aumento só tem o atalho ALL IN. O assistente esperava o painel completo, não reconheceu e deixou o painel aberto.
- **Erro visto nos dados (mão 64, Q♥ 2♣):** no turn e no river a sugestão era APOSTE. O painel falhou e o tempo acabou; o jogo deu CHECK sozinho 32 s depois de cada carta.
- **Correção 1:** o painel é achado pela leitura de texto (CONFIRM, ALL IN, POT, MIN, 1/4, 1/2, 3/4), em qualquer formato. O −, o + e a caixa do valor ficam na mesma distância do CONFIRM.
- **Correção 2:** ele sempre aperta CONFIRM e confere se o painel fechou; se não der certo, fecha no X.
- **Correção 3:** se a aposta ou o aumento falhar, faz CHECK ou CALL em vez de deixar o tempo acabar.
- **Correção 4:** se o botão de pagar for um all-in que abre o painel, ele confirma.
- **Para achar erros:** os avisos do "jogar sozinho" passam a ser gravados em `registro/avisos.txt`. Toda jogada que falhar salva a imagem da mesa e o que foi lido em `diagnostico/`.
- **Testes:** 5 verificações novas; TUDO OK.

### 14/12: ciclo automático (depois das 15h40)
- **Dados:** sem dados novos. Desde o último reinício só entraram algumas jogadas às 15:37; nenhuma mão nova e nenhum aviso do "jogar sozinho" (ele está desligado).
- **Diagnóstico e log:** sem casos novos e sem erros.
- **Mudanças:** nenhuma.

### 14/12: ciclo automático seguinte
- **Dados:** sem dados novos; o registro não mudou desde as 15:37.
- **Mudanças:** nenhuma.

### 14/12: mais um ciclo automático
- **Dados:** sem dados novos (registro parado desde as 15:37, sem avisos, diagnósticos ou erros).
- **Mudanças:** nenhuma.

### 14/12: ciclo automático
- **Dados:** sem dados novos (mesma situação do ciclo anterior).
- **Mudanças:** nenhuma.

### 14/12: ciclos automáticos sem jogo
- **Dados:** sem dados novos em vários ciclos seguidos; o registro está parado desde as 15:37.
- **Mudanças:** nenhuma.

### 14/12: entrada mínima (pedido seu, para jogar com o amigo)
- **Opção nova:** `"entrada_minima": true` em `config.json`.
- **Regra:** antes do flop, se ninguém aumentou e entrar custa no máximo o big blind ($10; no small blind, $5), ele sugere pagar em vez de desistir. Vale também no "jogar sozinho".
- **Quando alguém aumenta:** segue a estratégia normal.
- **Para desligar:** pôr `false` em `config.json` e reiniciar o assistente.
- **Testes:** TUDO OK.

### 14/12 ~22h45: ciclo automático (durante a gravação de vídeo)
- **"Jogar sozinho" ligado:** as apostas pelo painel novo estão sendo confirmadas ("Joguei: BET ~$20 / ~$60 / ~$40").
- **Suspeita grave:** na mão 74 (A♠ T♠, flop 8♠ Q♠ 9♦), o aviso diz "Joguei: BET ~$40", mas a sua placa registrou ALL IN $1015. A aposta pode ter ido no valor errado.
- **Próximo passo:** a gravação em andamento pegou esse momento; analiso o vídeo antes de mexer no código.
- **Mudanças:** nenhuma ainda.

### 14/12 ~22h55: o que a gravação de vídeo ensinou (pedido seu)
- **Gravação:** 5 minutos, 1433 quadros, com botões, painel e cliques anotados (`gravacoes/20261214-224401/`). Para gravar de novo: `py -3.12 gravar_video.py [segundos]`.
- **Painel de aumento:** tem dois modos. BANK traz MIN, 1/4, 1/2, 3/4, ALL IN; POT traz 0.5X, 1.0X, 1.5X, 2.0X, ALL IN. O painel abre com o valor mínimo ($10) e o "+" sobe de $10 em $10.
- **Causa do ALL IN de $1015 (mão 74, aposta desejada de ~$40):** o painel estava no modo POT. O assistente não conhecia os atalhos 0.5X/1.0X…, achou que o painel "só tinha ALL IN" e confirmou o ALL IN. Você clicou na janelinha pra parar um segundo antes de o all-in sair.
- **Correção 1:** reconhece os atalhos dos dois modos, inclusive com erro de leitura ('1-5X', '2.OX'). Quando a leitura pula um atalho, calcula a posição pelo espaçamento.
- **Correção 2:** ALL IN só quando a jogada é all-in ou o valor desejado passa das suas fichas.
- **Correção 3:** usa o "−" quando o valor está acima do desejado.
- **Correção 4 (trava):** antes do CONFIRM, se o valor estiver muito acima do desejado (mais de 2,5x, ou quase todas as fichas sem querer all-in), não confirma; fecha o painel e faz CHECK ou CALL.
- **Correção 5:** o aviso mostra o valor realmente confirmado.
- **Testes:** casos novos (painel no modo POT e a trava, com a situação da mão 74); TUDO OK.

### 14/12 ~23:35: ciclo automático
- **Dados:** 83 mãos (+$170, ainda menos de 100: sem conclusões de estratégia). Os ajustes contra os bots continuam se recalculando sozinhos; nada novo.
- **Problema 1, apostas que não saíram:** às 22:54 ($40), 23:13 ($30) e 23:14 ($110), o modo automático avisou "Joguei", mas o painel continuou aberto. Na tentativa seguinte, ele não reconheceu o painel ("não apareceu como esperado").
  - Vi um terceiro formato de painel: com o pote pequeno, só aparecem 1.5X, 2.0X e ALL IN, maiores.
  - Correção: o painel conta como aberto também quando aparecem 2 atalhos, mesmo sem ler o CONFIRM.
  - Correção: depois do CONFIRM, ele exige 2 leituras seguidas sem painel; se o painel continuar aberto, aperta CONFIRM de novo uma vez.
  - Correção: ao procurar o painel, também tenta achar a área do jogo de novo.
  - Correção: não inventa atalhos quando o painel tem só 3.
  - Numa gravação de 8 minutos (só observando), todas as 14 apostas saíram, então não consegui ver a falha acontecendo.
- **Problema 2, mãos contadas em dobro:** as mãos 86-88, 93-95, 107-108, 109-110 e 112-114 eram uma mão só cada; o naipe de uma carta foi lido errado por um instante.
  - Causa 1, vista na gravação: um brilho rosa de animação passa por cima da carta e o ♠ vira ♦. A cor do naipe agora conta pixels claramente pretos contra claramente vermelhos, ignorando rosa e verde.
  - Causa 2: animações do fim da mão (cartas destacadas ou recolhidas). Uma troca que só muda o naipe precisa durar 2,5 s para valer, e uma carta que está na mesa não é aceita na sua mão.
- **Testes:** casos novos (brilho rosa, painel de 3 atalhos, painel que ficou aberto, CONFIRM que não pega, carta da mesa na mão); TUDO OK. Assistente reiniciado no mesmo modo (jogar sozinho).
- **Observação:** as mãos duplicadas antigas continuam em `registro/` (não apaguei dados), então o total de mãos do relatório está um pouco inflado.

### 15/12 ~00:10: segunda gravação (15 min, só observando) + ciclo das 23:43
- **Dados:** depois da correção das 23:35 não houve mais mãos duplicadas (mãos 123 a 142 em sequência). Relatório: 107 mãos (+$782), umas 12 delas duplicadas antigas, então ainda abaixo das 100 que precisamos; sem mudança de estratégia. O padrão dos bots é o mesmo de antes.
- **Problema 1, valor da caixa do painel:** a leitura simples falhava ou errava em ~1 de cada 10 quadros ($506 lido como 606, $546 como 46, $96 e $596 sem leitura). Com o valor desconhecido, os atalhos iam até o menor e a aposta saía bem abaixo do desejado (ex.: 28 em vez de 40, 96 em vez de 110).
  - Correção: leitor novo (`ler_numero_claro`) que lê de 3 jeitos e fica com a maioria. Acertou os 201 painéis gravados, em ~15 ms por leitura.
- **Problema 2, escolha do atalho:** com pote de $932 e aposta desejada de ~$930, ele pulava o 1.0X ($932, só $2 acima) e caía no 0.5X ($466), subindo depois de $10 em $10 até acabar o tempo.
  - Correção: fica com o atalho mais perto do desejado.
  - Correção: aceita até 10% de diferença.
  - Correção: o ajuste fino com +/− usa no máximo 15 toques.
  - Correção: se o valor que já está na caixa serve (ex.: aposta mínima), confirma direto.
  - Correção: se não conseguir ler o valor, não confirma.
- **Problema 3, número de mão repetido depois de reiniciar** (duas mãos "123"): o próximo número agora considera `jogadas.csv` e `maos.csv`.
- **Visto e sem correção:**
  - As apostas do river nas mãos 138 e 140 saíram (o pote cresceu), mas o registro não pegou a plaquinha do BET.
  - O diagnóstico das 00:03 era a segunda carta ainda voando na distribuição; não é erro.
- **`gravar_video.py`:** agora guarda a hora em cada evento e quadros JPG a cada 0,4 s na sua vez.
- **Testes:** casos novos (6 caixas de valor e 4 simulações de escolha de atalho); TUDO OK. Assistente reiniciado no modo em que estava (só sugerir).

### 15/12 ~00:20: ciclo automático
- **Dados:** nenhuma mão nova desde 00:03 (o jogo parece parado). Sem erros no log e sem diagnósticos novos. O relatório é o mesmo do ciclo anterior (sem mudança de estratégia).
- **Problema achado nas últimas mãos antes da parada:** as mãos 146/147 (mesmas cartas T♣ 3♥) e 148/149 viraram duas cada. Quando as fichas voam para o pote depois de um CALL, o pote é lido baixo por um instante, e o registro entendia "pote voltou aos blinds = mão nova".
  - Correção: o pote baixo precisa aparecer em leituras seguidas (2 sem cartas suas na mesa, 3 se suas cartas continuam as mesmas).
  - As duas mãos antigas continuam em `registro/` (não apaguei dados).
- **Testes:** verificação nova para essa regra; TUDO OK. Assistente reiniciado no mesmo modo (só sugerir).

### 15/12 ~11:30: ajuste pedido depois da análise das maiores vitórias e derrotas
- **Análise:** das 8 maiores derrotas, 3 foram azar (AK, J9 e J8: com chance boa ou com a jogada certa pelo preço) e 1 começou arriscada e terminou em azar (K♦ J♦).
  - Mal jogadas: as mãos 78 (par de 10 apostando 560 no river contra 3), 123 (apostas com A-alto e projeto de flush contra 2) e 128 (aposta com rei alto contra 4). Juntas, cerca de 1.250 fichas. Nas três, a sugestão também era apostar.
  - A mão 88 ficou sem dados, porque é uma das mãos duplicadas antes da correção.
  - As maiores vitórias foram todas com mão forte apostando por valor.
- **Mudança (estrategia.py, vale para o Discord e para o Prominence):**
  - Sem jogo feito com as suas cartas (par na mão, par com a mesa, ou sequência/flush/full usando suas cartas) contra 2 ou mais adversários: não sugere apostar nem aumentar. Pagar continua pelo preço.
  - Par fraco no river (não é o par mais alto): contra 2 ou mais, passa; contra 1, no máximo aposta pequena (1/3 do pote).
  - Base: os bots desistem só 3–5% das vezes diante de aposta (dados com mais de 20 casos).
- **Testes:** 5 verificações novas; TUDO OK. Assistente reiniciado no mesmo modo.

### 15/12 ~13:30: pré-flop por equilíbrio (CFR), pedido "apenas o 1"
- **O que é:** as decisões antes do flop vêm agora de tabelas de equilíbrio calculadas por CFR (minimização de arrependimento), e não mais da tabela de níveis de mão. Vale para o Discord e para o Prominence.
- **Como foi calculado:**
  - `gerar_equidades.py`: chance de cada uma das 169 mãos iniciais contra cada outra, em 40.000 mesas sorteadas → `modelos/equidade_169.npz`.
  - `gerar_preflop.py`: os jogadores jogam o pré-flop contra si mesmos 1.500 vezes, por posição (até 8 jogadores na mesa) e pilha (15, 20, 25, 30, 40, 50, 70 e 100 big blinds) → `modelos/preflop_equilibrio.json`.
  - Jogo simplificado: aumentos de 2,5 BB (3 do small blind), re-aumento 3x (4x de fora de posição), 4-bet 2,3x, all-in. Depois do flop não se joga: cada um leva a parte do pote pela chance, ajustada por posição e tipo de mão.
- **Resultado (100 BB):** abre 12% das mãos com 7 jogadores depois, 18% com 5, 30% com 3, 46% no botão e 68% no small blind. O big blind defende ~63% contra aumento, e quem abriu desiste ~46% contra re-aumento.
- **Na sugestão:** mostra a ação mais frequente do equilíbrio e a divisão completa (ex.: "aumentar 62% · desistir 38%").
  - Com até 12 BB continua o modo de poucas fichas.
  - A "entrada mínima" do Discord continua valendo.
  - Os ajustes contra os bots continuam por cima:
    - pagam muito: aumentos 30% maiores;
    - quase não desistem: sem roubo de blinds com mão fraca;
    - aumentam com muita coisa: tabela contra o aumento mais solto.
- **Fora do cálculo, adaptado:**
  - Aumento maior que 1,5x o da tabela: a faixa que continua encolhe pelo preço.
  - Big blind com vários que só pagaram: aumenta só com as mãos que re-aumentaria contra um aumento.
  - Para saber se você já aumentou: no Discord, pela sugestão que estava na tela quando a sua vez acabou; no Prominence, pela sugestão da sua vez anterior na mesma mão.
- **Testes:** 11 verificações novas; TUDO OK. Telas gravadas do Prominence conferidas. Assistente do Discord reiniciado no mesmo modo (só sugerir).

### 15/12 ~14:00: mesa de tema verde contava 1 adversário em vez de 2
- **Problema (você avisou):** na mesa com TAGDIM e BAZA, as plaquinhas de quem está na mão são verdes; o leitor só reconhecia as azuis das mesas anteriores. Sem ninguém "ativo", a conta caía para 1 adversário.
- **Correção (mesa.py e posicao.py):** a plaquinha verde ([80, 130, 75]) também conta como na mão, com margem pequena para não confundir com o feltro ([96, 150, 103]). A azul continua valendo.
- **Testes:** 2 casos novos com as telas dessa mesa (2 na mão; os 2 desistiram); TUDO OK. Assistente reiniciado no mesmo modo (só sugerir).

### 15/12 ~14:40: "Por quê" em cada sugestão (para aprender enquanto joga)
- **O que mudou:** toda sugestão termina com uma linha "Por quê: ...". Na janelinha do Prominence ela aparece em amarelo, embaixo da explicação; no Discord, no fim do texto.
- **Antes do flop, a linha explica:**
  - a lógica da situação: quantos falam depois de você, o que um aumento costuma indicar, por que o big blind defende mais;
  - onde a sua mão fica entre as que o equilíbrio joga ali ("está entre as 31% melhores; o equilíbrio entra com as 46%");
  - o que esse tipo de mão faz: par, mesmo naipe, cartas seguidas, Ás com carta baixa...;
  - quando o equilíbrio mistura jogadas.
- **Depois do flop, a linha explica:**
  - a regra do preço (valor a pagar ÷ pote com o seu pagamento, comparado com a sua chance);
  - por que apostar quando está na frente;
  - por que passar sem jogo feito contra 2 ou mais.
- **Testes:** TUDO OK. Assistente do Prominence reiniciado.

### 15/12 ~14:55: contorno colorido na janelinha do Prominence
- **O que mudou:** o contorno da janelinha muda de cor conforme a sugestão:
  - azul escuro para pagar ou passar (CALL/CHECK);
  - vermelho para desistir (FOLD);
  - verde para aumentar, apostar ou all-in (RAISE/BET/ALL IN).
  - Sem sugestão, fica neutro.
- **Ajuste:** você pediu mais sutil, então ficou com 3 px e cores um pouco mais apagadas.
- **Onde:** só no Prominence, por enquanto.
- **Transparência:** a janelinha do Prominence ficou mais translúcida (opacidade de 93% para 80%), a seu pedido.

### 15/12 ~15:00: contagem de jogadores na janelinha do Prominence, com correção
- **O que mudou:** a janelinha mostra "Na mesa: N (você + X)" e "Desistiram: F · na mão: você + Y". Os números vêm dos marcadores vistos nesta mão: cada adversário que agiu, e o X vermelho para quem desistiu.
- **Botões − e + para corrigir:**
  - o total na mesa fica fixo até você mudar ou clicar em "voltar à contagem automática";
  - a correção de desistências vale só para a mão atual e soma com as desistências que o leitor ainda vir.
- **Efeito:** a contagem corrigida entra na sugestão (adversários na mão) e, com a mesa corrigida, a tabela de equilíbrio do pré-flop usa esse total de jogadores.

### 15/12 ~15:15: sugestão sumindo no Prominence (marcadores) e começo da leitura pela memória
- **Sugestão sumindo, 3 causas:**
  - o "K" de "1K" na letra dourada dos marcadores não era reconhecido;
  - o marcador dourado (aumento) não era reconhecido, só verde, azul e vermelho;
  - o "6" de "1.6K" virava um "5" duvidoso e o número era descartado.
  - Sem o número, o app não sabia quanto pagar. Aprendi os modelos novos (K, 6) e a cor dourada; nas 20 telas gravadas nenhuma leitura mudou.
- **Aviso na janelinha:** quando é a sua vez e falta um dado, ela diz o que faltou, em vez de ficar parada em "Aparece na sua vez".
- **Proteção:** marcador colado na borda de cima da tela não derruba mais a leitura (recorte vazio).
- **Memória do jogo (só leitura; nunca as cartas fechadas dos adversários):**
  - o jogo não tem anti-cheat;
  - versão: Unreal Engine 4.27;
  - achei a tabela de nomes e a lista de objetos (117 mil);
  - classes da mesa: PokerGame, PlayerManager (lista Players e Dealer), PokerPlayer (Local e Npc), HoleCardsComponent, CommunityCards, Card, HandResultsManager;
  - as suas fichas ficam em 3 lugares da memória, como número inteiro de 64 bits, e acompanharam mais de 20 mudanças seguidas.
- **Próximo passo, com você na mesa:** ligar esses lugares aos objetos dos jogadores (as fichas, a aposta e a desistência ficam em campos internos, sem nome) e achar o pote, as cartas da mesa e as suas cartas.

### 15/12 ~16:00: leitura da memória ligada no assistente do Prominence
- **Onde fica cada coisa (prominence/memoria_mesa.py):**
  - lista de jogadores: objeto PlayerMgr, campo +0x200;
  - fichas de cada jogador: +0x250 (int64), com LocalPokerPlayer = você;
  - cartas da mesa: objetos Card, valor em +0x238 (1..52).
  - As cartas fechadas dos adversários não têm valor no seu computador.
- **Usado agora:**
  - quantos estão sentados (exato, sem esperar todos agirem);
  - fichas de cada adversário (aparece na linha do pote);
  - "quanto pagar" como reserva quando o número do marcador não é lido. Calculado pelas fichas: maior valor desde o começo da rodada menos o atual; a tela marca as rodadas e mãos novas.
- **Comparação ao vivo:** fichas e sentados bateram com a tela. Quanto pagar bateu nas rodadas estáveis, mas errava na virada de rodada quando seguia as cartas da memória, que aparecem até 1 s depois da tela e ficam da mão anterior por alguns segundos. Por isso as rodadas vêm da tela.
- **Ainda pela tela:** de quem é a vez, quem desistiu, suas cartas, cartas da mesa e pote (a memória não tem um campo direto para esses; estão em partes internas que ainda não achei).

### 15/12 ~16:10: busca na memória por "sua vez", suas cartas e quem desistiu (parcial)
- **Ferramenta:** `prominence/observar_memoria.py`. Fotografa a tela e 663 objetos do jogo ao mesmo tempo; os dados ficam em `prominence/busca_memoria/`.
- **Rodou 4 minutos:** você saiu do jogo. Foram 302 fotos, 24 delas na sua vez e só 1 mão espiada (A♥ K♦).
- **Sua vez:** o menu de ações (BP_RadialActionMenu_C, byte +0x4b1 = 1) bateu 92% na sua vez e 0% fora. É promissor, mas precisa de mais mãos para confirmar.
- **Suas cartas e desistências:** com uma mão espiada só, aparecem muitos lugares por coincidência. São precisas várias mãos diferentes espiadas e algumas desistências.
- **Próximo passo:** rodar de novo quando você voltar a jogar (você avisa).

### 15/12 ~22:35: Prominence lendo a mesa pela memória (tela só de reserva) + VER CARTAS para bots
- **Mapa** (prominence/memoria_mesa.py; detalhes no topo do arquivo):
  - Objeto GameClient: seu lugar, dealer, small/big blind (lugares e valores), de quem é a vez, flop e turn, situação da mão (2 entre mãos, 3 apostando, 4 pagando o pote) e o vetor dos 9 lugares.
  - Registro de cada lugar: fichas, aposta nesta rodada, o que já pôs antes, estado (1 esperando, 2/3 desistiu, 4 jogando, 5 all-in), cartas e nome de bot ("Npc:...").
  - River: pelos objetos de carta.
- **Conferido ao vivo:**
  - suas cartas bateram 18/18 com a tela, sem precisar do olho;
  - mesa 129/129 no flop; turn e river conferidos;
  - pote = soma de (aposta + o que já pôs) de todos, igual à tela;
  - de quem é a vez bateu com o menu.
- **No assistente:** quando a memória está disponível (conferida 1 vez com as suas fichas da tela), tudo vem dela:
  - suas cartas e mesa, pote, fichas, quanto pagar;
  - quantos estão na mesa e na mão, quem desistiu;
  - posição e big blind; a hora da sua vez.
  - A leitura de tela (marcadores) fica só de reserva.
- **VER CARTAS:** botão na janelinha. Mostra as cartas só dos bots (nome com "Npc:") e calcula a chance real contra elas; a decisão passa a usar essa chance. As cartas de pessoas de verdade não são lidas (decisão minha, mesmo com o seu pedido).

### 15/12 ~23:10: visual novo da janelinha do Prominence
- **Topo:** suas cartas e as da mesa em cartinhas (fundo claro, naipe vermelho ou preto); combinação atual em inglês (Pair of Queens, Flush Ace high, Ace-Queen suited...); faixa colorida com a jogada e o valor (verde aposta/aumento, azul pagar/passar, vermelho desistir, laranja all-in).
- **Embaixo:** explicação e "Por quê", depois pote, fichas, contagem e VER CARTAS. No rodapé, chance de vencer e de formar até o river, compactas e em inglês.
- **Saíram:** "colar chave do Claude" e "calculada aqui, sem API". O rodapé diz se está lendo a memória do jogo ou a tela.

### 15/12 ~23:20: correção do seu lugar na leitura da memória
- **Erro achado:** o campo GameClient+0x2a4 que eu usava como seu lugar dava 0. Numa mesa com 8 jogadores da Steam, você (Oi gatona) estava no lugar 1, e o app teria lido as cartas e fichas de outro jogador como suas.
- **Correção:** o seu lugar agora é o registro com o seu ID da Steam (+0x40), tirado do registro do Windows (conta ativa da Steam). Se não achar você na mesa, a memória não é usada e fica a leitura de tela.
- **Cartas dos outros:** nessa mesa todos eram jogadores reais da Steam (nenhum bot), então nenhuma carta foi mostrada.

### 15/12 ~23:50: correções na mesa lida da memória (Prominence)
- **Mesa da mão anterior no começo da mão:** a lista de flop/turn do jogo só é limpa quando sai o flop novo. Agora, se ninguém pôs fichas em rodada anterior, a mesa é tratada como vazia (pré-flop).
- **River:** não vinha quando havia cartas mostradas na mesa. Agora vem da lista de 5 cartas em GameClient+0x628, guardando o valor que sobrou da mão passada para não confundir.
- **Suas cartas:** continuam aparecendo depois de você desistir (antes viravam "?").
- **Conferido ao vivo:** flop, turn e river bateram com a tela, chegando antes dela. As diferenças na comparação foram momentos em que a tela ainda animava ou estava coberta.
- **Assistente:** reaberto pela pasta nova (Downloads\assistentes-poker).

### 16/12 ~02:40: leitura da memória não ficava "indisponível" para sempre (Prominence)
- **Problema:** o assistente procurava a mesa na memória uma vez só, ao abrir. Se abrisse antes de você sentar numa mesa (ou antes do jogo), ou se você trocasse de mesa, ficava só na leitura de tela e o VER CARTAS dizia "leitura da memória indisponível".
- **Correção (`prominence/memoria_mesa.py`):** quando a leitura falha por 3 s, ele procura a mesa de novo em segundo plano, no máximo a cada 5 s (cada procura leva ~2 s). Se o jogo foi reaberto, reabre a leitura do processo. Mesa nova limpa a memória dos IDs da Steam dos lugares.
- **Também:** desfeita a mudança na linha 189 que lia as cartas de jogadores reais (volta a ser só as suas e, com VER CARTAS, as dos bots).
- **Conferido:** teste separado (abrir normal: 4 s; mesa perdida: voltou em 5,5 s; jogo "fechado" e depois aberto: voltou em 7 s) e ao vivo: assistente reaberto enquanto você procurava partida; ao sentar (02:41:19) passou sozinho para "Lendo a memória do jogo" com A♠ K♥ e "Na mesa: 6 · da memória".
