"""SynkPilot walkthrough film: Architecture, Code & Deployment on a blueprint board."""
from engine import (
    BigText,
    Card,
    Counter,
    Film,
    PaperDoc,
    PenMark,
    Print,
    Route,
    Stamp,
    StringLine,
    WHITE,
)

INK = (24, 28, 36)
CARD_BG = (245, 248, 252)
CYAN = (56, 189, 248)
AMBER = (250, 204, 21)
RED = (210, 38, 38)
GREEN = (22, 163, 74)
BLUE_ACCENT = (14, 116, 144)


def build_film(doc):
    L, E, W = doc.L, doc.E, doc.W
    film = Film(doc.duration, fps=30, look="blueprint")

    # =========================================================
    # 00 · PROBLEM & TITLE  (Cluster 1: x around -10000)
    # =========================================================
    c_alder = film.add(Card(
        -11800, 200, 2900, 1750, L(1) + 0.05,
        title="ALDER · terms-01",
        lines=["Supplier: Kite Bearings", "Payment terms: net 30 days."],
        rgb=CARD_BG, text_rgb=INK, accent=CYAN, rot=-1.2, title_size=210, body_size=125,
    ))
    c_birch = film.add(Card(
        -8200, 200, 2900, 1750, W(1, "same", nth=1) - 0.1,
        title="BIRCH · terms-01",
        lines=["Supplier: Kite Bearings", "Payment terms: net 90 days."],
        rgb=CARD_BG, text_rgb=INK, accent=AMBER, rot=1.2, title_size=210, body_size=125,
    ))
    film.add(StringLine((-10400, 200), (-9600, 200), W(1, "opposite") - 0.1, dur=0.5, sag=0.08, persist=True))

    film.add(Stamp("RETRY", -11800, 250, size=145, rot=-9, t_in=W(2, "twice") - 0.1, rgb=AMBER))
    film.add(Stamp("STALE", -10000, 250, size=145, rot=5, t_in=W(2, "order") - 0.1, rgb=AMBER))
    film.add(Stamp("WITHDRAWN", -8200, 250, size=145, rot=-7, t_in=W(2, "back") - 0.1, rgb=RED))

    film.add(BigText(
        "SYNKPILOT", -10000, -2100, 720, L(3) + 0.1,
        rgb=WHITE, grunge=False, type_on=0.55, hit=0.7,
    ))
    film.add(PenMark(
        "underline", -10000, -1880, 4200, 70,
        t_in=W(3, "refuses") - 0.1, dur=0.45, width=36, rgb=CYAN,
    ))

    # =========================================================
    # 01 · ARCHITECTURE  (Cluster 2: x around -1000 to 2500)
    # =========================================================
    film.add(BigText(
        "01 · ARCHITECTURE", -500, -2800, 320, L(4) - 0.1,
        rgb=INK, bar=CYAN, bar_h=0.92, grunge=False, shadow=False,
    ))
    p_arch = film.add(Print(
        "P01", -1200, -300, 3600, rot=-0.8, t_in=L(4) + 0.15,
        label="FASTAPI + PYDANTIC v2 + POSTGRES 16",
        label_t=W(4, "Postgres") - 0.1,
        pin=False,
    ))

    film.add(Card(
        -2500, 2300, 2700, 1500, L(5) + 0.05,
        title="POST /events",
        lines=["Atomic ingestion", "Idempotent + race-safe"],
        rgb=CARD_BG, text_rgb=INK, accent=CYAN, title_size=210, body_size=120,
    ))
    film.add(Card(
        1100, 2300, 2700, 1500, W(5, "answers") - 0.2,
        title="POST /answers",
        lines=["Evidence-backed Q&A", "Line-level citations"],
        rgb=CARD_BG, text_rgb=INK, accent=GREEN, title_size=210, body_size=120,
    ))
    film.add(Route((-1100, 2300), (-300, 2300), t_in=W(5, "answers") - 0.1, dur=0.5, bend=-0.25, width=22, rgb=CYAN))

    film.add(Card(
        2600, -300, 2900, 1600, L(6) + 0.05,
        title="migrations/0001_init.sql",
        lines=["synkpilot-migrate", "SHA-256 schema_migrations"],
        rgb=CARD_BG, text_rgb=INK, accent=BLUE_ACCENT, rot=0.9, title_size=195, body_size=120,
    ))

    # =========================================================
    # 02 · CODE  (Cluster 3: x around 7200 to 14800)
    # =========================================================
    film.add(BigText(
        "02 · CODE", 10800, -2800, 320, L(7) - 0.1,
        rgb=INK, bar=CYAN, bar_h=0.92, grunge=False, shadow=False,
    ))
    film.add(Card(
        7200, -600, 3100, 1750, L(7) + 0.05,
        title="ingest.py",
        lines=["with conn.transaction():", "Canonical payload + business hashes"],
        rgb=CARD_BG, text_rgb=INK, accent=CYAN, rot=-0.6, title_size=220, body_size=120,
    ))
    film.add(Card(
        11200, -600, 3200, 1750, L(8) + 0.05,
        title="ADVISORY LOCK",
        lines=["pg_advisory_xact_lock(", "  hashtext(company_id),", "  hashtext(document_id))"],
        rgb=CARD_BG, text_rgb=INK, accent=BLUE_ACCENT, rot=0.6, title_size=210, body_size=115,
    ))
    film.add(Route((8800, -600), (9550, -600), t_in=L(8) - 0.1, dur=0.45, bend=-0.2, width=22, rgb=CYAN))

    film.add(Card(
        7200, 1750, 3100, 1700, L(9) + 0.05,
        title="evt-010 · terms-01",
        lines=["Existing event_id or revision", "Modified business fields"],
        rgb=CARD_BG, text_rgb=INK, accent=RED, rot=-0.8, title_size=200, body_size=120,
    ))
    film.add(Stamp("409 CONFLICT", 7200, 1750, size=165, rot=-7, t_in=W(9, "conflict") - 0.1, rgb=RED))

    film.add(Card(
        11200, 1750, 3200, 1700, L(10) + 0.05,
        title="config.py + auth.py",
        lines=["AUTH_TOKENS_JSON", "SHA-256 hashed in memory", "Zero trust in request body"],
        rgb=CARD_BG, text_rgb=INK, accent=CYAN, rot=0.5, title_size=200, body_size=115,
    ))

    film.add(Card(
        14900, 1750, 3000, 1700, L(11) + 0.05,
        title="VISIBILITY: FINANCE",
        lines=["Confidential amendment", "Hidden from operations"],
        rgb=CARD_BG, text_rgb=INK, accent=AMBER, rot=-0.7, title_size=195, body_size=120,
    ))
    film.add(Stamp("NO FALLBACK", 14900, 1750, size=160, rot=-6, t_in=W(11, "never", nth=1) - 0.1, rgb=RED))

    p_doc = PaperDoc(
        11000, 4200, 3100, 1850, rot=0.8, t_in=L(12) + 0.05,
        header=(("ALDER PURCHASE SCHEDULE", 110, "cond"), ("answers.py · cited", 68, "mono")),
        rows=12, sentence="Payment terms: net 30 days.", sentence_row=6, sentence_size=76, pin=False,
    )
    film.add(p_doc)
    spans = p_doc.phrase_spans(doc.res(), "net 30 days")
    for (hx, hy), hw in spans:
        film.add(PenMark("highlight", hx, hy, hw + 60, 90, t_in=W(12, "citations") - 0.25, dur=0.45))
    film.add(Counter(13800, 4250, 520, 30, W(12, "net") - 0.05, dur=0.8, suffix=" DAYS", caption="ANSWERED", rgb=WHITE))

    # =========================================================
    # 03 · DEPLOYMENT  (Cluster 4: x around 19500 to 23500)
    # =========================================================
    film.add(BigText(
        "03 · DEPLOYMENT", 21500, -2800, 320, L(13) - 0.1,
        rgb=INK, bar=CYAN, bar_h=0.92, grunge=False, shadow=False,
    ))
    film.add(Card(
        19500, -500, 3100, 1700, L(13) + 0.05,
        title="DOCKER COMPOSE",
        lines=["postgres:16-alpine", "Local + offline parity"],
        rgb=CARD_BG, text_rgb=INK, accent=CYAN, rot=-0.6, title_size=210, body_size=120,
    ))
    film.add(Card(
        23500, -500, 3100, 1700, W(13, "Neon") - 0.15,
        title="NEON POSTGRES",
        lines=["Serverless branching", "Rehearse before prod"],
        rgb=CARD_BG, text_rgb=INK, accent=GREEN, rot=0.6, title_size=210, body_size=120,
    ))

    film.add(Card(
        19500, 1800, 3100, 1700, L(14) + 0.05,
        title="DIRECT_DATABASE_URL",
        lines=["synkpilot-migrate", "DDL without -pooler"],
        rgb=CARD_BG, text_rgb=INK, accent=BLUE_ACCENT, rot=0.5, title_size=185, body_size=120,
    ))
    film.add(Card(
        23500, 1800, 3100, 1700, W(14, "pooled") - 0.15,
        title="DATABASE_URL (-pooler)",
        lines=["prepare_threshold=None", "PgBouncer transaction pool"],
        rgb=CARD_BG, text_rgb=INK, accent=CYAN, rot=-0.5, title_size=180, body_size=115,
    ))
    film.add(Route((21100, 1800), (21900, 1800), t_in=W(14, "pooled") - 0.1, dur=0.45, bend=-0.2, width=22, rgb=CYAN))

    film.add(Card(
        21500, 4200, 3400, 1750, L(15) + 0.05,
        title="PROBES & ROLLBACK",
        lines=["GET /healthz  -> liveness", "GET /readyz   -> DB + migrations", "Additive SQL only"],
        rgb=CARD_BG, text_rgb=INK, accent=GREEN, title_size=200, body_size=115,
    ))
    film.add(Stamp("READY 200", 22700, 4400, size=140, rot=-5, t_in=W(15, "lossless") - 0.15, rgb=GREEN))

    # =========================================================
    # CAMERA & SPOTLIGHT
    # =========================================================
    # Line 1: Alder & Birch collision
    film.shot(0.0, -10000, 200, 0.56, rot=-0.6, radius=3200, strength=0.35)
    film.shot(E(1) - 0.1, -10000, 200, 0.50, rot=0.5, radius=3600, strength=0.30)

    # Line 2: Chaos stamps
    film.shot(L(2) + 0.3, -10000, 250, 0.52, rot=-0.4, radius=3400, strength=0.30)
    film.shot(E(2) - 0.1, -10000, 250, 0.48, rot=0.4, radius=3600, strength=0.25)

    # Line 3: Title SYNKPILOT
    film.shot(L(3) + 0.35, -10000, -1950, 0.72, rot=0.0, radius=2800, strength=0.40)
    film.shot(E(3) + 0.2, -10000, -1800, 0.64, rot=0.0, radius=3000, strength=0.35)

    # Line 4: 01 Architecture + 3D diagram
    film.shot(L(4) + 0.5, -1100, -700, 0.62, rot=-0.5, radius=3200, strength=0.30)
    film.shot(E(4) - 0.1, -1100, -500, 0.56, rot=0.4, radius=3400, strength=0.25)

    # Line 5: POST /events & POST /answers
    film.shot(L(5) + 0.4, -700, 2300, 0.58, rot=-0.4, radius=3400, strength=0.30)
    film.shot(E(5) - 0.1, -500, 2300, 0.54, rot=0.3, radius=3600, strength=0.25)

    # Line 6: Migrations
    film.shot(L(6) + 0.45, 2600, -300, 0.78, rot=0.6, radius=2400, strength=0.40)
    film.shot(E(6) + 0.2, 2600, -300, 0.72, rot=0.2, radius=2600, strength=0.35)

    # Line 7: 02 Code - ingest.py
    film.shot(L(7) + 0.45, 7200, -800, 0.68, rot=-0.5, radius=2800, strength=0.35)
    film.shot(E(7) - 0.1, 7200, -600, 0.64, rot=-0.2, radius=2800, strength=0.35)

    # Line 8: Advisory lock
    film.shot(L(8) + 0.45, 11200, -600, 0.76, rot=0.5, radius=2500, strength=0.40)
    film.shot(E(8) - 0.1, 11200, -600, 0.70, rot=0.2, radius=2600, strength=0.35)

    # Line 9: 409 Conflict
    film.shot(L(9) + 0.45, 7200, 1750, 0.76, rot=-0.6, radius=2400, strength=0.40)
    film.shot(E(9) - 0.1, 7200, 1750, 0.70, rot=-0.2, radius=2500, strength=0.35)

    # Line 10: Auth & Config
    film.shot(L(10) + 0.45, 11200, 1750, 0.76, rot=0.5, radius=2500, strength=0.40)
    film.shot(E(10) - 0.1, 11200, 1750, 0.70, rot=0.2, radius=2600, strength=0.35)

    # Line 11: Visibility no fallback
    film.shot(L(11) + 0.45, 14900, 1750, 0.76, rot=-0.5, radius=2400, strength=0.40)
    film.shot(E(11) - 0.1, 14900, 1750, 0.70, rot=-0.2, radius=2500, strength=0.35)

    # Line 12: Answers PaperDoc + Counter
    film.shot(L(12) + 0.45, 12100, 4200, 0.60, rot=0.4, radius=3200, strength=0.35)
    film.shot(E(12) + 0.2, 12300, 4200, 0.56, rot=0.0, radius=3400, strength=0.30)

    # Line 13: 03 Deployment - Docker & Neon
    film.shot(L(13) + 0.45, 21500, -700, 0.56, rot=-0.4, radius=3600, strength=0.30)
    film.shot(E(13) - 0.1, 21500, -500, 0.52, rot=0.3, radius=3800, strength=0.25)

    # Line 14: Direct vs Pooled
    film.shot(L(14) + 0.45, 21500, 1800, 0.56, rot=0.4, radius=3600, strength=0.30)
    film.shot(E(14) - 0.1, 21500, 1800, 0.52, rot=0.0, radius=3800, strength=0.25)

    # Line 15: Probes & Rollback
    film.shot(L(15) + 0.45, 21500, 4200, 0.72, rot=-0.4, radius=2800, strength=0.35)
    film.shot(E(15) + 0.2, 21500, 4200, 0.66, rot=0.0, radius=3000, strength=0.30)

    # Line 16-17: Pull back to the whole board
    film.shot(L(16) + 0.4, 10500, 900, 0.18, rot=0.0, radius=18000, strength=0.12)
    film.shot(film.duration, 6200, 800, 0.105, rot=0.0, radius=28000, strength=0.08)

    return film
