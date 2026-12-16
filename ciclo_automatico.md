# Ciclo automático de melhoria (Poker Night no Discord)

Estava agendado para rodar aos minutos 13 e 43 de cada hora (`13,43 * * * *`).
Foi desligado em 15/12 de madrugada, quando você foi dormir. Para religar, é só me pedir:
"religue o ciclo automático".

Texto do ciclo:

---

Ciclo automático de melhoria do assistente de Poker Night. O usuário pediu: "vou deixar o jogo rolando, quero que você vá sempre melhorando". Trabalhe na pasta do projeto (onde estão assistente.py, relatorio.py, testes/, registro/, diagnostico/).

1. Dados novos desde o último ciclo:
   - `py -3.12 relatorio.py`: placar, estilo de cada jogador, reação a aumentos, roubos de blinds e "o que os dados estão dizendo".
   - `assistente.log`: erros novos.
   - `diagnostico/*.png` e `diagnostico/leituras.txt`: momentos em que era a vez dele e ficou sem sugestão. Abra as imagens pra entender a causa.
   - As últimas linhas de `registro/maos.csv` e de `registro/jogadas.csv`, procurando leituras estranhas: nomes errados, ações repetidas, mãos sem ação lida, posição vazia.

2. Problema de leitura achado: corrija o código. Ponha a imagem do caso em `testes/casos/` e uma verificação nova em `testes/rodar_testes.py`. Depois mova os diagnósticos já vistos para `diagnostico/vistos/`.

3. Estratégia: mude só com evidência suficiente.
   - Padrão dos bots: pelo menos 20 casos.
   - Conclusões de resultado: pelo menos 100 mãos.
   - Nunca com poucos casos; mudanças pequenas e explicadas.
   - Os ajustes contra os bots (perfil.py) já se recalculam sozinhos; só refine as regras se os dados mostrarem algo novo.

4. Rode `py -3.12 testes/rodar_testes.py`. Só mantenha uma mudança se terminar em "TUDO OK"; senão corrija ou desfaça.

5. Se mudou código, rode `py -3.12 reiniciar.py`. Ele espera não ser a vez do usuário e mantém a posição da janela e o modo sugerir/jogar sozinho.

6. Anote em `melhorias.md`: data e hora, o que os dados mostraram, o que mudou, ou "sem mudanças".

7. Responda ao usuário em português, em 2 a 4 linhas, com o resumo. Se não houver dados novos, diga isso em 1 linha.

Regras:
- Não mude o modo do usuário.
- Não apague dados de `registro/`.
- Não clique no jogo.
- Não mexa no jogo nem no Discord.
- Siga o CLAUDE.md do usuário: não invente nada que ele não pediu; se uma melhoria for uma mudança grande de comportamento, pergunte antes em vez de aplicar.
