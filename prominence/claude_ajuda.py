"""Ajuda do Claude para o assistente do Prominence Poker:
  - ler_cartas: lê as cartas quando o leitor local não reconhece alguma (e o leitor aprende o desenho);
  - sugerir: na sua vez, sugere a jogada olhando a tela e os números calculados pelo programa.

Credencial (uma destas, configurada por você, nunca colada no chat):
  - login no navegador: `ant auth login` (conta do Claude Console);
  - variável de ambiente ANTHROPIC_API_KEY;
  - ou um arquivo prominence/chave_claude.txt só com a chave (vale só para este assistente).
Sem credencial, o assistente continua funcionando sem o Claude.
"""
import base64
import io
import json
import os
import re
import threading
import time

import anthropic

AQUI = os.path.dirname(os.path.abspath(__file__))
ARQ_CHAVE = os.path.join(AQUI, "chave_claude.txt")
MODELO = "claude-opus-5-5"
CARTA = re.compile(r"^[2-9TJQKA][cdhs]$")


def _ou_nulo(tipo):
    return {"anyOf": [{"type": tipo}, {"type": "null"}]}


ESQUEMA_CARTAS = {
    "type": "object",
    "properties": {
        "suas_cartas": {"type": "array", "items": {"type": "string"}},
        "mesa": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["suas_cartas", "mesa"],
    "additionalProperties": False,
}

ESQUEMA_JOGADA = {
    "type": "object",
    "properties": {
        "acao": {"type": "string", "enum": ["FOLD", "CHECK", "CALL", "BET", "RAISE", "ALL IN"]},
        "valor": _ou_nulo("integer"),
        "adversarios_na_mao": _ou_nulo("integer"),
        "pote": _ou_nulo("integer"),
        "para_pagar": _ou_nulo("integer"),
        "explicacao": {"type": "string"},
    },
    "required": ["acao", "valor", "adversarios_na_mao", "pote", "para_pagar", "explicacao"],
    "additionalProperties": False,
}

SISTEMA_CARTAS = (
    "Você lê cartas de baralho num recorte da tela do jogo Prominence Poker (canto de baixo à esquerda). "
    "Em cima ficam as 2 cartas do jogador, se estiverem viradas para cima. Se em vez delas aparecer uma carta "
    "virada com um olho desenhado, as cartas do jogador estão escondidas: devolva suas_cartas vazia. "
    "Embaixo ficam as cartas da mesa, da esquerda para a direita; retângulos cinza escuro são vagas vazias "
    "(não conte). Escreva cada carta como valor + naipe: valor em 2 3 4 5 6 7 8 9 T J Q K A (T é o 10) e naipe "
    "c (paus ♣), d (ouros ♦), h (copas ♥) ou s (espadas ♠). Exemplos: Td, As, 7c."
)

SISTEMA_JOGADA = (
    "Você ajuda um jogador de Texas Hold'em no jogo Prominence Poker (modo solo, contra jogadores da IA do jogo, "
    "com fichas virtuais). Estilo pedido pelo jogador: equilibrado. Você recebe a tela do jogo no momento em que é "
    "a vez dele e os números que o programa já calculou: as cartas, o jogo atual, a chance de vencer contra 1 a 5 "
    "adversários (simulação de milhares de mãos) e a chance de formar cada jogo até o river. Leia da imagem o que o "
    "programa não sabe: o pote, quanto falta para pagar, quantos adversários ainda estão na mão (com cartas na "
    "frente), as fichas e as apostas desta rodada. Valores como 2.5K são 2500. Use a chance de vencer do número "
    "certo de adversários e a relação entre o pote e o valor a pagar. Responda com a jogada; em BET ou RAISE, o "
    "valor total da aposta em fichas; e uma explicação curta em português do Brasil (no máximo 2 frases). "
    "Número que não der para ler: null.\n\n"
    "Mapa da tela do jogo:\n"
    "- Canto de baixo à esquerda: suas 2 cartas (ou uma carta virada com um olho, se o jogador não olhou), o selo "
    "REP, as suas fichas (número amarelo ao lado de uma ficha redonda), as 5 vagas das cartas da mesa e, embaixo, "
    "o POTE (número amarelo ao lado de um saquinho de dinheiro).\n"
    "- O número amarelo no meio da mesa, perto do jogador, mostra as fichas DELE, não o pote.\n"
    "- Em cima de cada adversário aparece a aposta dele nesta rodada, com um ícone: seta verde = apostou ou "
    "aumentou; seta azul = pagou; X vermelho = desistiu (não está mais na mão); SB/BB = blinds. Adversário sem "
    "cartas na frente também já desistiu.\n"
    "- O valor a pagar é a maior aposta desta rodada em cima de um adversário, menos o que o jogador já apostou "
    "nesta rodada (o blind dele, antes do flop). Quando o menu mostra ✓, o valor a pagar é 0.\n"
    "- No meio de baixo fica o menu de ações: botão da esquerda ✓ = passar (check) ou seta = pagar (call); botão "
    "da direita = apostar ou aumentar (bet/raise); X embaixo = desistir (fold). Textos como CALL 350 perto do menu "
    "mostram o valor do botão.\n"
    "- Pode aparecer à direita uma janelinha escura do assistente; ignore-a.\n"
    "- Quando o texto do pedido trouxer números já lidos (pote, suas fichas, se dá para passar), use esses números."
)


def _imagem(img, formato="PNG"):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format=formato, **({"quality": 88} if formato == "JPEG" else {}))
    return {"type": "image", "source": {"type": "base64", "media_type": f"image/{formato.lower()}",
                                        "data": base64.standard_b64encode(buf.getvalue()).decode("ascii")}}


# preço por milhão de tokens (entrada, saída), em dólares
PRECOS = {"claude-opus-5-5": (4.00, 20.00), "claude-haiku-5-5": (0.10, 0.50)}
COM_RESERVA = ("claude-opus-5-5",)  # modelos com troca automática de modelo em caso de recusa


class Claude:
    def __init__(self, modelo=MODELO):
        self.modelo = modelo
        self.consultas = 0
        self.gasto = 0.0          # dólares gastos nesta sessão (pelos tokens de cada resposta)
        self.ultimo = None        # (segundos, tokens de entrada, tokens de saída, dólares) da última consulta
        self.erro = None          # última mensagem de erro (para mostrar na janelinha)
        self.disponivel = False
        self._trava = threading.Lock()
        try:
            chave = None
            if os.path.exists(ARQ_CHAVE):
                with open(ARQ_CHAVE, encoding="utf-8") as f:
                    chave = f.read().strip() or None
            self.cliente = anthropic.Anthropic(api_key=chave, timeout=60.0, max_retries=1) if chave \
                else anthropic.Anthropic(timeout=60.0, max_retries=1)
            self.cliente.models.retrieve(self.modelo)  # confere a credencial sem gastar nada
            self.disponivel = True
        except Exception as e:
            self.cliente = None
            self.erro = self._explicar(e)

    @staticmethod
    def _explicar(e):
        texto = str(e)
        if isinstance(e, anthropic.AuthenticationError) and os.path.exists(ARQ_CHAVE):
            return "a chave foi recusada pelo Claude; confira e cole de novo"
        if isinstance(e, anthropic.AuthenticationError) or "authentication" in texto.lower() \
                or "api_key" in texto.lower():
            return "sem credencial do Claude (clique em 'colar chave do Claude')"
        if "credit balance" in texto.lower():
            return "conta do Claude sem créditos"
        if isinstance(e, anthropic.RateLimitError):
            return "limite de uso do Claude atingido; tento de novo depois"
        if isinstance(e, anthropic.APIConnectionError):
            return "sem conexão com o Claude"
        return f"erro do Claude: {texto[:120]}"

    def _pedir(self, sistema, conteudo, esquema):
        """Uma consulta. Devolve o JSON da resposta (dict) ou None."""
        if not self.disponivel:
            return None
        with self._trava:
            self.consultas += 1
        # as instruções são sempre as mesmas: ficam guardadas em cache (cobradas a 10% nas consultas seguintes)
        pedido = dict(model=self.modelo, max_tokens=16000,
                      output_config={"effort": "low", "format": {"type": "json_schema", "schema": esquema}},
                      system=[{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
                      messages=[{"role": "user", "content": conteudo}])
        inicio = time.time()
        try:
            if self.modelo in COM_RESERVA:
                resp = self.cliente.beta.messages.create(betas=["server-side-fallback-2026-07-01"],
                                                         fallbacks="default", **pedido)
            else:
                resp = self.cliente.messages.create(**pedido)
        except Exception as e:
            self.erro = self._explicar(e)
            if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
                self.disponivel = False
            return None
        u = resp.usage
        lidos = getattr(u, "cache_read_input_tokens", 0) or 0
        criados = getattr(u, "cache_creation_input_tokens", 0) or 0
        entrada, saida = u.input_tokens + lidos + criados, u.output_tokens
        preco_e, preco_s = PRECOS.get(self.modelo, (0.0, 0.0))
        # cache: leitura custa 10% da entrada; gravação custa 125%
        custo = (u.input_tokens * preco_e + lidos * preco_e * 0.1 + criados * preco_e * 1.25 + saida * preco_s) / 1e6
        self.cache_lidos = lidos
        with self._trava:
            self.gasto += custo
        self.ultimo = (time.time() - inicio, entrada, saida, custo)
        if resp.stop_reason == "refusal":
            self.erro = "o Claude recusou esta consulta"
            return None
        texto = next((b.text for b in resp.content if b.type == "text"), None)
        if not texto:
            return None
        self.erro = None
        return json.loads(texto)

    def ler_cartas(self, recorte):
        """recorte: imagem PIL do canto das cartas. Devolve (suas_cartas, mesa) ou None."""
        r = self._pedir(SISTEMA_CARTAS, [_imagem(recorte.resize((recorte.width * 2, recorte.height * 2))),
                                         {"type": "text", "text": "Quais são as cartas?"}], ESQUEMA_CARTAS)
        if r is None:
            return None
        mao = [c for c in r.get("suas_cartas", []) if CARTA.match(c)]
        mesa = [c for c in r.get("mesa", []) if CARTA.match(c)]
        if len(set(mao + mesa)) != len(mao + mesa) or len(mesa) > 5 or len(mao) not in (0, 2):
            return None
        return mao, mesa

    def sugerir(self, tela, contexto):
        """tela: imagem PIL da tela do jogo; contexto: texto com os números do programa.
        Devolve dict (acao, valor, adversarios_na_mao, pote, para_pagar, explicacao) ou None."""
        tela = tela.copy()
        tela.thumbnail((1280, 720))  # imagem menor: menos tokens (o Opus continua lendo bem; conferido nas gravações)
        return self._pedir(SISTEMA_JOGADA, [_imagem(tela, "JPEG"), {"type": "text", "text": contexto}],
                           ESQUEMA_JOGADA)
