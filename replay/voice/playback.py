"""Per-session playout ledger. One unit = one independently aligned TTS clause.
Only the renderer can acknowledge audio. Estimated timing is never a commit.
"""
from dataclasses import dataclass, field
from enum import Enum


class Phase(str, Enum):
    IDLE = "idle"
    BUFFERING = "buffering"
    PLAYING = "playing"
    HOLD = "hold"
    PAUSED = "paused"
    DONE = "done"


@dataclass(frozen=True)
class Unit:
    text: str
    end: int


@dataclass
class Playback:
    hz: int = 22050
    phase: Phase = Phase.IDLE
    turn: int = 0
    intent: str = ""
    units: list[Unit] = field(default_factory=list)
    sent: int = 0
    ack: int = 0
    eos: bool = False
    frozen: int = 0
    prior: str = ""
    # An initial heuristic for Chinese speech, updated only by complete audio.
    seconds_per_char: float = .22

    def begin(self, intent, prior=""):
        if self.phase not in (Phase.IDLE, Phase.DONE, Phase.PAUSED):
            raise RuntimeError("close or revoke previous turn first")
        self.turn += 1
        self.intent, self.prior = intent, prior
        self.units.clear()
        self.sent = self.ack = self.frozen = 0
        self.eos = False
        self.phase = Phase.BUFFERING
        return self.turn

    def accepts(self, turn):
        return turn == self.turn and self.phase in (Phase.BUFFERING, Phase.PLAYING, Phase.HOLD)

    def push_pcm(self, turn, chunk):
        if not self.accepts(turn) or self.eos:
            return False
        if len(chunk) % 2:
            raise ValueError("incomplete PCM16 frame")
        self.sent += len(chunk) // 2
        return True

    def close_unit(self, turn, text):
        """Only call after a verified clause boundary, never at token arrival."""
        if not self.accepts(turn) or self.eos:
            return False
        start = self.units[-1].end if self.units else 0
        if self.sent <= start or not text.strip():
            raise ValueError("missing audio or text")
        observed = (self.sent-start) / self.hz / len(text.strip())
        self.seconds_per_char = .8*self.seconds_per_char + .2*observed
        self.units.append(Unit(text, self.sent))
        return True

    def estimate_seconds(self, pending_text=""):
        """Outstanding media duration under uninterrupted 1x playback.
        pending_text covers only units for which no PCM has been sent.
        """
        return (self.sent-self.ack)/self.hz + len(pending_text.strip())*self.seconds_per_char

    def _advance(self):
        if self.phase == Phase.HOLD:
            return
        if self.eos and self.ack == self.sent:
            self.phase = Phase.DONE
        elif self.ack:
            self.phase = Phase.PLAYING
        else:
            self.phase = Phase.BUFFERING

    def finish_sending(self, turn):
        if not self.accepts(turn) or self.eos:
            return False
        if not self.units or self.units[-1].end != self.sent:
            raise ValueError("unclosed or empty TTS output")
        self.eos = True
        self._advance()
        return True

    def report(self, turn, samples):
        if (not self.accepts(turn) or type(samples) is not int
                or not self.ack <= samples <= self.sent):
            return False
        self.ack = samples
        self._advance()
        return True

    def overlap(self, turn, at_onset=None):
        """Anchor to mic onset even when detection or classification is late."""
        if not self.accepts(turn) or self.phase == Phase.HOLD:
            return False
        sample = self.ack if at_onset is None else at_onset
        if type(sample) is not int or not 0 <= sample <= self.sent:
            return False
        self.frozen = sample
        self.ack = max(self.ack, sample)
        self.phase = Phase.HOLD
        return True

    def decide(self, turn, action):
        if turn != self.turn or self.phase != Phase.HOLD:
            return False
        if action == "continue":
            self.phase = Phase.BUFFERING
            self._advance()
        elif action == "pause":
            self.phase = Phase.PAUSED
        elif action == "discard":
            self.intent = self.prior = ""
            self.units.clear()
            self.sent = self.ack = self.frozen = 0
            self.eos = False
            self.phase = Phase.IDLE
        else:
            raise ValueError(action)
        return True

    @property
    def boundary(self):
        return self.frozen if self.phase in (Phase.HOLD, Phase.PAUSED) else self.ack

    @property
    def committed(self):
        return "".join(unit.text for unit in self.units if unit.end <= self.boundary)

    @property
    def pending(self):
        return tuple(unit.text for unit in self.units if unit.end > self.boundary)

    def checkpoint(self):
        return {"intent": self.intent, "completed": self.prior+self.committed,
                "turn": self.turn, "onset_samples": self.boundary}
