"""The decision log: append-only, and the system's only honest long-term test.

Two tables, both insert-only. `decisions` records what we believed and when.
`settlements` records what happened. Nothing is ever updated or deleted, so
the record can't be quietly improved after the fact.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

SCHEMA = """
CREATE SEQUENCE IF NOT EXISTS decision_id START 1;
CREATE TABLE IF NOT EXISTS decisions (
    id                 INTEGER DEFAULT nextval('decision_id') PRIMARY KEY,
    decided_on         DATE    NOT NULL,
    cik                BIGINT  NOT NULL,
    ticker             VARCHAR,
    verdict            VARCHAR NOT NULL,    -- buy_below | watch | pass
    price_at_decision  DECIMAL(18, 4),
    conservative_value DECIMAL(18, 4),      -- per share
    buy_below          DECIMAL(18, 4),      -- per share
    thesis             VARCHAR NOT NULL,    -- five sentences
    sell_conditions    VARCHAR NOT NULL,    -- written before buying
    p_survives         DOUBLE,              -- outcome probabilities, 24 months
    p_not_diluted      DOUBLE,
    p_value_held       DOUBLE,
    p_profitable       DOUBLE,
    action             VARCHAR NOT NULL,    -- paper | real | none
    rulebook_version   VARCHAR NOT NULL,
    model              VARCHAR,
    settle_on          DATE    NOT NULL
);
CREATE TABLE IF NOT EXISTS settlements (
    decision_id    INTEGER NOT NULL,
    settled_on     DATE    NOT NULL,
    survived       BOOLEAN,
    not_diluted    BOOLEAN,
    value_held     BOOLEAN,
    profitable     BOOLEAN,
    price_return   DOUBLE,
    lesson         VARCHAR
);
"""

VERDICTS = {"buy_below", "watch", "pass"}
ACTIONS = {"paper", "real", "none"}
OUTCOME_HORIZON = timedelta(days=730)


def init(con) -> None:
    con.execute(SCHEMA)


@dataclass
class Decision:
    decided_on: date
    cik: int
    ticker: str
    verdict: str
    thesis: str
    sell_conditions: str
    action: str
    rulebook_version: str
    price_at_decision: Decimal | None = None
    conservative_value: Decimal | None = None
    buy_below: Decimal | None = None
    probabilities: dict[str, float] = field(default_factory=dict)
    model: str | None = None


def _check(d: Decision) -> None:
    if d.verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {sorted(VERDICTS)}")
    if d.action not in ACTIONS:
        raise ValueError(f"action must be one of {sorted(ACTIONS)}")
    sentences = [s for s in d.thesis.replace("\n", " ").split(".") if s.strip()]
    if not 1 <= len(sentences) <= 5:
        raise ValueError("thesis must be at most five sentences; if it needs more, the verdict is pass")
    if not d.sell_conditions.strip():
        raise ValueError("sell conditions must be written before deciding")
    if d.verdict == "buy_below" and (d.buy_below is None or d.conservative_value is None):
        raise ValueError("a buy_below verdict needs a conservative value and a buy-below price")
    for k, p in d.probabilities.items():
        if not 0 <= p <= 1:
            raise ValueError(f"probability {k} must be between 0 and 1")


def record(con, d: Decision) -> int:
    _check(d)
    p = d.probabilities
    return con.execute(
        """INSERT INTO decisions (decided_on, cik, ticker, verdict, price_at_decision,
               conservative_value, buy_below, thesis, sell_conditions, p_survives,
               p_not_diluted, p_value_held, p_profitable, action, rulebook_version, model, settle_on)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING id""",
        [d.decided_on, d.cik, d.ticker, d.verdict, d.price_at_decision, d.conservative_value,
         d.buy_below, d.thesis.strip(), d.sell_conditions.strip(), p.get("survives"),
         p.get("not_diluted"), p.get("value_held"), p.get("profitable"), d.action,
         d.rulebook_version, d.model, d.decided_on + OUTCOME_HORIZON],
    ).fetchone()[0]


def due_for_settlement(con, today: date) -> list[tuple]:
    return con.execute(
        """SELECT d.id, d.cik, d.ticker, d.decided_on FROM decisions d
           LEFT JOIN settlements s ON s.decision_id = d.id
           WHERE s.decision_id IS NULL AND d.settle_on <= ? ORDER BY d.settle_on""",
        [today]).fetchall()


def settle(con, decision_id: int, settled_on: date, *, survived=None, not_diluted=None,
           value_held=None, profitable=None, price_return=None, lesson=None) -> None:
    already = con.execute("SELECT 1 FROM settlements WHERE decision_id = ?", [decision_id]).fetchone()
    if already:
        raise ValueError(f"decision {decision_id} is already settled; the log is append-only")
    con.execute("INSERT INTO settlements VALUES (?,?,?,?,?,?,?,?)",
                [decision_id, settled_on, survived, not_diluted, value_held, profitable,
                 price_return, lesson])


def brier_scores(con) -> dict[str, float | None]:
    """Mean squared error of stated probabilities vs outcomes. Lower is better; 0.25 is a coin flip."""
    out = {}
    for p_col, o_col in [("p_survives", "survived"), ("p_not_diluted", "not_diluted"),
                         ("p_value_held", "value_held"), ("p_profitable", "profitable")]:
        r = con.execute(
            f"""SELECT avg(power(d.{p_col} - CAST(s.{o_col} AS DOUBLE), 2)), count(*)
                FROM decisions d JOIN settlements s ON s.decision_id = d.id
                WHERE d.{p_col} IS NOT NULL AND s.{o_col} IS NOT NULL""").fetchone()
        out[o_col] = r[0] if r[1] else None
    return out
