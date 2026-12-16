# Prominence Poker: assistente

## Como abrir
`Abrir assistente Prominence.bat`. A janelinha fica no canto de cima à direita do monitor do jogo, e dá para arrastar pela barra de cima.

## O que ela faz
- **Suas cartas:** clique no olho (a carta virada embaixo à esquerda) uma vez por mão; ela guarda as cartas até a mão acabar.
- **Mesa:** as cartas vão aparecendo no flop, no turn e no river.
- **Seu jogo atual** e a **chance de vencer** contra 1 a 5 adversários.
- **Chance de formar cada jogo até o river.**
- **Sugestão de jogada, calculada dentro do app, sem API e sem custo:** na sua vez (quando o menu de ações abre), ela sugere FOLD, CHECK, CALL, BET ou RAISE, com o valor e uma explicação. Para isso a janelinha lê sozinha:
  - o pote e as suas fichas;
  - se dá para passar sem pagar (✓);
  - a aposta de cada adversário (o número em cima do marcador) e o que ele fez (seta verde = apostou/aumentou, azul = pagou/blind, X vermelho = desistiu);
  - o seu marcador, no meio da mesa, que mostra quanto você já pôs na rodada.
  
  Com isso ela calcula quanto custa pagar e quantos adversários ainda estão na mão. A decisão é feita no estilo equilibrado:
  - **antes do flop:** o mesmo motor do assistente do Discord, sem a "entrada mínima":
    - tabela de equilíbrio calculada por CFR (`modelos/preflop_equilibrio.json`, gerada por `gerar_preflop.py`), pela sua posição, pelo tamanho da sua pilha e pela situação (ninguém aumentou, contra aumento, contra re-aumento depois do seu aumento, contra all-in);
    - com 12 big blinds ou menos, o modo de poucas fichas (all-in ou desiste).
    
    A janelinha descobre o big blind pelos marcadores dos blinds e guarda de uma mão para outra. Sua posição sai do que você pôs no pote (pote − apostas dos adversários): igual ao big blind = BB; metade = SB; zero = dealer. A linha do pote mostra "BB 100 · você é o big blind", por exemplo.
  - **depois do flop:** chance de vencer (contra as mãos melhores que um apostador costuma ter) comparada com o preço = valor a pagar ÷ (pote + valor a pagar).
- **Com o Claude ligado:** ele só é usado quando aparece uma carta que o leitor não reconhece. Ele lê essa carta e o leitor aprende o desenho novo (fica salvo em `prominence/modelos/`, com "auto" no nome).
- **Limitação:** a leitura dos marcadores foi ajustada na mesa "The Renegade". Em outras mesas, a posição do seu marcador e o jeito dos números podem ser diferentes; se a sugestão sair estranha numa mesa nova, grave um trecho que eu ajusto.

## Como ligar o Claude (faça você mesmo; nunca cole a chave no chat)
O uso da API do Claude é cobrado à parte do seu plano do Claude, na conta do Claude Console. Alguns planos (como o Max) incluem créditos mensais de API; se o seu incluir, eles aparecem no claude.ai em Configurações → Cobrança.

**Opção 1: login pelo navegador**
1. Baixe o `ant` para Windows em https://github.com/anthropics/anthropic-cli/releases.
2. Rode `ant auth login` num terminal seu e aprove na aba que abrir.
3. Atenção: se depois o Claude Code avisar que o login dele está expirando ou acabou, rode `/login` antes de continuar. Senão ele pode passar a usar essa conta do Console sem perguntar, e o uso vai ser cobrado lá.

**Opção 2: chave só para este assistente (mais simples)**
1. Crie uma chave em https://platform.claude.com/keys/api-keys.
2. Na janelinha, clique em "🔑 colar chave do Claude", cole a chave (Ctrl+V) e clique em Salvar.
3. A chave fica salva só neste PC, em `prominence/chave_claude.txt`. Só este assistente usa esse arquivo; o Claude Code não é afetado.

Na opção 2 a janelinha religa o Claude sozinha. Na opção 1, feche e abra a janelinha. Embaixo dela deve aparecer "Claude ligado".

**Detalhes**
- **Modelo:** Claude Opus 5.5.
- **Custo:** as sugestões de jogada não usam o Claude (custo zero). Ele só é chamado para ler uma carta desconhecida, o que é raro e custa menos de 1 centavo de dólar.
- **Contador:** a janelinha mostra quantas consultas ao Claude foram feitas e quantas decisões foram calculadas por ela.

## Gravações
`py -3.12 prominence/gravar.py [segundos]` grava a tela do jogo (só observa, não clica). As gravações ficam em `prominence/gravacoes/`.

## Ainda falta
- **Adversários:** ela não sabe quantos ainda estão na mão. Mostra a chance contra 1 a 5, e o Claude lê isso da tela na sugestão.
- **Fim da mão sem flop:** se a mão acaba antes do flop, as cartas antigas ficam até você clicar no olho de novo.
- **Jogar sozinho:** ainda não existe para o Prominence.

## Discord
- O ciclo automático do Discord foi desligado. O texto dele está em `ciclo_automatico.md`; para religar, é só pedir.
- Para abrir o assistente do Discord: `Abrir assistente.bat`.
