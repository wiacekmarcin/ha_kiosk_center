"""Test kolejki graczy (center/games.py), bez sieci. Wynik: GAMES_OK albo błąd."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kiosk_center"))
from center.games import GameLobby  # noqa: E402


def kinds(frames):
    return [(t, f["type"]) for t, f in frames]


lob = GameLobby()
out = lob.request("a", "Tablet A", "chess", "Antek")
assert out == [("a", {"type": "game_wait", "game": "chess", "first": True})]
out = lob.request("b", "Tablet B", "chess", "Mateusz")       # pierwszy jeszcze nie wybrał koloru
assert out == [("b", {"type": "game_wait", "game": "chess", "first": False})]
assert lob.side("b", "chess", 1) == []                        # drugi nie wybiera
out = dict(lob.side("a", "chess", 1))
assert out["a"]["side"] == 1 and out["b"]["side"] == 0 and out["a"]["first"] and not out["b"]["first"]
assert out["a"]["session"] == out["b"]["session"] and out["a"]["peer_nick"] == "Mateusz"
assert out["b"]["peer"] == "Tablet A" and not lob.waiting
out = lob.drop("a")                                            # rozłączenie w trakcie partii
assert out[0][0] == "b" and out[0][1]["msg"]["type"] == "leave" and not lob.sessions

lob.request("a", "A", "dots")
lob.side("a", "dots", 0)
lob.request("b", "B", "chess")                                # inna gra - nie łączy
assert not lob.sessions and set(lob.waiting) == {"dots", "chess"}
assert lob.cancel("a", "dots") == [] and set(lob.waiting) == {"chess"}
lob.request("c", "C", "chess")
out = lob.cancel("b")                                          # pierwszy się wycofał
assert out == [("c", {"type": "game_wait", "game": "chess", "first": True})]
assert kinds(lob.request("a", "A", "chess")) == [("a", "game_wait")]
assert sorted(kinds(lob.side("c", "chess", 0))) == [("a", "game_start"), ("c", "game_start")]
sid = next(iter(lob.sessions))
lob.left(sid)
assert lob.drop("c") == []
print("GAMES_OK")
