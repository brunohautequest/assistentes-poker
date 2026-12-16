"""Perfil dos bots da mesa, calculado com o que já foi anotado em registro/jogadas.csv.

Diz como os bots reagem quando alguém aumenta antes do flop (desistem, pagam, aumentam de novo)
e, a partir disso, quais ajustes de estratégia valem a pena. É recalculado de tempos em tempos,
então se os bots mudarem de comportamento os ajustes acompanham."""
import os
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
ARQUIVO = os.path.join(AQUI, "registro", "jogadas.csv")
MINIMO = 20          # situações de bots diante de aumento para o perfil valer
RECALCULAR = 60.0    # segundos


class PerfilMesa:
    def __init__(self, arquivo=ARQUIVO):
        self.arquivo = arquivo
        self._quando = 0.0
        self._tamanho = -1
        self.dados = None

    def atual(self):
        """Devolve dict com: n, desistem, pagam, reaumentam (frações) e os ajustes; ou None."""
        agora = time.time()
        if agora - self._quando < RECALCULAR and self.dados is not None:
            return self.dados
        self._quando = agora
        try:
            tamanho = os.path.getsize(self.arquivo)
        except OSError:
            return self.dados
        if tamanho == self._tamanho:
            return self.dados
        self._tamanho = tamanho
        try:
            import relatorio
            reacao = relatorio.reacao_a_aumentos(relatorio.ler(self.arquivo))
        except Exception:
            return self.dados
        n = sum(r["vezes"] for r in reacao.values() if r["bot"])
        if n < MINIMO:
            self.dados = None
            return None
        desistem = sum(r["desistiu"] for r in reacao.values() if r["bot"]) / n
        reaumentam = sum(r["reaumentou"] for r in reacao.values() if r["bot"]) / n
        pagam = sum(r["pagou"] for r in reacao.values() if r["bot"]) / n
        self.dados = {"n": n, "desistem": desistem, "pagam": pagam, "reaumentam": reaumentam,
                      "ajustes": ajustes(desistem, pagam, reaumentam)}
        return self.dados


def ajustes(desistem, pagam, reaumentam):
    """Que ajustes valem contra bots com esse comportamento."""
    return {
        # quase não desistem: roubar blinds com mão fraca e blefar não funcionam
        "sem_roubo": desistem < 0.35,
        "sem_blefe": desistem < 0.35,
        # pagam muito: com mão forte vale apostar mais alto (eles pagam mesmo assim)
        "valor_maior": (pagam + reaumentam) > 0.6,
        # aumentam com muita coisa: o aumento deles não quer dizer mão tão forte
        "aumentos_soltos": reaumentam >= 0.2,
    }


def descricao(dados):
    if not dados:
        return ""
    return (f"Ajuste contra os bots: ativo (desistem {dados['desistem']:.0%} e re-aumentam "
            f"{dados['reaumentam']:.0%} quando alguém aumenta; {dados['n']} casos)")
