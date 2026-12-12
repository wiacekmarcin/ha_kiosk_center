"""Dobieranie graczy do gier sieciowych między tabletami (kolejka zgłoszeń).

Gra zaczyna się dopiero, gdy dwa tablety same zgłoszą tę samą grę:
    tablet -> centrum   game_request {game, nick}     zgłoszenie do gry
                        game_side    {game, side}     wybór strony (kolor, symbol) - tylko
                                                      pierwszy gracz
                        game_cancel  {game}           wycofanie zgłoszenia ("Anuluj")
    centrum -> tablet   game_wait    {game, first}    zgłoszenie przyjęte; first=true: ten tablet
                                                      jest pierwszy i wybiera stronę
                        game_start   {game, session, side, first, peer, peer_nick}
Potem ruchy idą jak dotąd ramkami "game" (msg: move / leave, session). Rozłączenie tabletu
wycofuje jego zgłoszenia, a drugi gracz trwającej partii dostaje "leave".

Sama logika, bez sieci: każda metoda zwraca listę [(id tabletu, ramka)] do wysłania.
Ten sam protokół ma zastępczy serwer w telefonie (ekran_na_tablety, GameLobby.java).
"""
import uuid


class GameLobby:
    def __init__(self):
        self.waiting: dict[str, list[dict]] = {}    # gra -> zgłoszenia w kolejności
        self.sessions: dict[str, dict] = {}         # id partii -> {tablet: nazwa}, gra

    def request(self, tid: str, name: str, game: str, nick: str = "") -> list:
        if not game:
            return []
        out = self.cancel(tid)                      # tablet czeka najwyżej na jedną grę
        out += self.end_sessions(tid)
        queue = self.waiting.setdefault(game, [])
        queue.append({"tid": tid, "name": name, "nick": nick or name, "side": None})
        first = len(queue) == 1
        out.append((tid, {"type": "game_wait", "game": game, "first": first}))
        return out + self._match(game)

    def side(self, tid: str, game: str, side) -> list:
        queue = self.waiting.get(game) or []
        if not queue or queue[0]["tid"] != tid or side not in (0, 1):
            return []
        queue[0]["side"] = side
        return self._match(game)

    def cancel(self, tid: str, game: str | None = None) -> list:
        out = []
        for g in [game] if game else list(self.waiting):
            queue = self.waiting.get(g) or []
            was_first = bool(queue) and queue[0]["tid"] == tid
            queue = [e for e in queue if e["tid"] != tid]
            if queue:
                self.waiting[g] = queue
                if was_first:                       # następny w kolejce wybiera stronę
                    out.append((queue[0]["tid"], {"type": "game_wait", "game": g, "first": True}))
            else:
                self.waiting.pop(g, None)
        return out

    def end_sessions(self, tid: str) -> list:
        """Trwające partie tabletu: koniec, drugi gracz dostaje "leave"."""
        out = []
        for sid, s in list(self.sessions.items()):
            if tid in s["players"]:
                del self.sessions[sid]
                for other, name in s["players"].items():
                    if other != tid:
                        out.append((other, {"type": "game", "from": s["players"][tid], "to": name,
                                            "msg": {"type": "leave", "game": s["game"],
                                                    "session": sid, "to": name}}))
        return out

    def left(self, session) -> None:
        """Gracz sam zakończył partię (ramka "leave" poszła już do drugiego tabletu)."""
        self.sessions.pop(str(session), None)

    def drop(self, tid: str) -> list:
        """Tablet się rozłączył."""
        return self.cancel(tid) + self.end_sessions(tid)

    def _match(self, game: str) -> list:
        queue = self.waiting.get(game) or []
        if len(queue) < 2 or queue[0]["side"] is None:
            return []
        a, b = queue[0], queue[1]
        rest = queue[2:]
        session = uuid.uuid4().hex[:8]
        self.sessions[session] = {"game": game, "players": {a["tid"]: a["name"], b["tid"]: b["name"]}}
        out = []
        for me, peer, side, first in ((a, b, a["side"], True), (b, a, 1 - a["side"], False)):
            out.append((me["tid"], {"type": "game_start", "game": game, "session": session,
                                    "side": side, "first": first, "peer": peer["name"],
                                    "peer_nick": peer["nick"]}))
        if rest:
            self.waiting[game] = rest
            out.append((rest[0]["tid"], {"type": "game_wait", "game": game, "first": True}))
        else:
            self.waiting.pop(game, None)
        return out
