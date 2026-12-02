"""Buyer personas for the crowd simulator.

Each persona is a kind of customer that behaves differently once it reaches the
front of the queue. Mixing them in one sale shows how the leaky bucket treats
each kind: who gets a seat, which ticket type, and why the others did not.
"""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Persona:
    key: str
    label: str  # also the prefix of the simulated user's name: "<label> #<n>"
    blurb: str
    wants: str | None  # ticket type (section name) or None for any seat
    pay_delay_s: tuple[float, float]  # time taken to pay once offered a seat
    abandon_prob: float  # chance of walking away from an offer
    card_declines: bool  # every payment attempt is declined
    poll_seconds: float  # how often the persona refreshes its status
    default_count: int

    def public(self) -> dict:
        return asdict(self)


PERSONAS: tuple[Persona, ...] = (
    Persona(
        key="early_bird",
        label="Early bird",
        blurb="Takes any seat and pays within a few seconds.",
        wants=None,
        pay_delay_s=(1, 4),
        abandon_prob=0.02,
        card_declines=False,
        poll_seconds=1,
        default_count=80,
    ),
    Persona(
        key="vip_fan",
        label="VIP superfan",
        blurb="Only wants a VIP seat and pays at once.",
        wants="VIP",
        pay_delay_s=(1, 3),
        abandon_prob=0.0,
        card_declines=False,
        poll_seconds=1,
        default_count=60,
    ),
    Persona(
        key="budget_fan",
        label="Budget fan",
        blurb="Only wants a Silver seat; pays at a normal pace.",
        wants="Silver",
        pay_delay_s=(2, 8),
        abandon_prob=0.05,
        card_declines=False,
        poll_seconds=1,
        default_count=100,
    ),
    Persona(
        key="slow_payer",
        label="Slow payer",
        blurb="Takes 10-25 s to pay, so the hold often runs out first.",
        wants=None,
        pay_delay_s=(10, 25),
        abandon_prob=0.0,
        card_declines=False,
        poll_seconds=1,
        default_count=50,
    ),
    Persona(
        key="window_shopper",
        label="Window shopper",
        blurb="Joins to look and walks away from most offers.",
        wants=None,
        pay_delay_s=(2, 5),
        abandon_prob=0.8,
        card_declines=False,
        poll_seconds=1,
        default_count=40,
    ),
    Persona(
        key="declined_card",
        label="Declined card",
        blurb="The bank declines every payment attempt.",
        wants=None,
        pay_delay_s=(2, 4),
        abandon_prob=0.0,
        card_declines=True,
        poll_seconds=1,
        default_count=30,
    ),
    Persona(
        key="refresher",
        label="Refresh spammer",
        blurb="Refreshes 5 times a second hoping to jump the queue.",
        wants=None,
        pay_delay_s=(1, 4),
        abandon_prob=0.02,
        card_declines=False,
        poll_seconds=0.2,
        default_count=40,
    ),
)

BY_KEY = {p.key: p for p in PERSONAS}
BY_LABEL = {p.label: p for p in PERSONAS}
REAL_BUYERS = "Real buyers"  # anyone who joined from the buyer page


def persona_of(user_name: str) -> str:
    """The persona key a simulated user's name belongs to, or REAL_BUYERS."""
    label, sep, _ = user_name.rpartition(" #")
    if sep and label in BY_LABEL:
        return BY_LABEL[label].key
    return REAL_BUYERS
