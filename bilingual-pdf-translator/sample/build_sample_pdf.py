"""Generate a synthetic English PDF that mixes four editorial segments.

This is *original* content written for pipeline demonstration — it is not
quoted from or paraphrasing any real publication.  The goal is simply to
exercise the four-style classifier and the two-pass translator on text that
plausibly resembles an Indo-Pacific defense / economics report.
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)


OUT = Path(__file__).parent / "demo_report.pdf"


# ---- Four original English passages, each leaning toward one style --------

DEFENSE_TEXT = """\
Section 1. Force Posture in the First Island Chain

The operational question for any near-peer contingency in the First Island
Chain is no longer whether long-range precision fires can reach fixed
targets, but whether distributed logistics can sustain them past the first
seventy-two hours. Recent exercises suggest that forward-stationed
battalions equipped with mobile launchers and expeditionary airfields can
credibly contest an adversary's anti-access and area-denial envelope, but
only if munitions resupply is pre-positioned across dispersed nodes rather
than concentrated at large air bases. Planners should assume that fixed
runways will be degraded within the opening salvo and design their
resupply schedules accordingly. Deterrence in this theater now depends as
much on sustainment pipelines as on the headline capabilities of any
particular weapon system.
"""

ECONOMY_TEXT = """\
Section 2. Semiconductor Supply Chain Exposure

The market implication of renewed export controls is easy to underestimate.
Advanced logic nodes remain concentrated among a handful of foundries, and
the capital intensity of building alternative capacity is such that any
disruption to the Taiwan-centered cluster would propagate through global
GDP within roughly two quarters. A conservative estimate places the
revenue at risk for tier-one device makers at between eight and twelve
percent of annual earnings in the first year of a severe disruption, and
substantially more thereafter as inventories drain. Policymakers framing
subsidies as industrial policy should be candid: the new fabs being broken
ground in Arizona and Kumamoto are insurance premiums, not economic
returns, and markets are pricing them as such.
"""

NEWS_TEXT = """\
Section 3. Ministry Briefing, Taipei

Taiwan's Ministry of National Defense on Wednesday confirmed that two PLA
Navy surface action groups had transited the Miyako Strait earlier this
week, marking the third such transit this month. A spokesperson said the
ministry had dispatched maritime and air assets to monitor the vessels and
that the situation remained under control. The ministry declined to
comment on whether the transits coincided with any scheduled allied
exercises. A statement from the U.S. Indo-Pacific Command said it was
aware of the movements and was in routine communication with Taiwanese
counterparts. No change to the force readiness posture was announced.
"""

LONGFORM_TEXT = """\
Section 4. Inside a Drone Regiment

On a windswept airstrip on the eastern coast, a young warrant officer who
asked to be identified only by her call sign — Lark — walks the length of
a hangar stacked with one-way attack drones. The drones are crude to look
at, built around printed frames and commercial flight controllers, but
Lark has learned to read them like books. She can tell from the scorch on
a tail fin whether a pilot was too aggressive on descent; she can tell
from the weight of a battery whether the cell has been run too hard. Her
colleagues have long since stopped counting sorties. What they count now
are the afternoons when the wind is wrong, and the long evenings when
someone does not come back.
"""


def build() -> Path:
    styles = getSampleStyleSheet()
    body = ParagraphStyle("Body", parent=styles["BodyText"],
                          fontName="Times-Roman", fontSize=11, leading=15,
                          spaceAfter=10)
    heading = ParagraphStyle("H", parent=styles["Heading2"],
                             fontName="Times-Bold", fontSize=14, leading=18,
                             spaceAfter=8)

    doc = SimpleDocTemplate(
        str(OUT), pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=2 * cm, bottomMargin=2 * cm,
        title="Demo Report: Indo-Pacific Force Posture (synthetic)",
    )

    story: list = [
        Paragraph("Demo Report: Indo-Pacific Force Posture", heading),
        Paragraph("(Synthetic text written solely to exercise the translator "
                  "pipeline; not quoted from any real publication.)", body),
        Spacer(1, 0.3 * cm),
    ]

    for title, text in [
        ("Section 1 — Defense analysis (expected style: defense)", DEFENSE_TEXT),
        ("Section 2 — Economic commentary (expected style: economy)", ECONOMY_TEXT),
        ("Section 3 — Ministry briefing (expected style: news)", NEWS_TEXT),
        ("Section 4 — Feature reportage (expected style: longform)", LONGFORM_TEXT),
    ]:
        story.append(PageBreak())
        story.append(Paragraph(title, heading))
        for para in text.strip().split("\n\n"):
            story.append(Paragraph(para.replace("\n", " "), body))

    doc.build(story)
    return OUT


if __name__ == "__main__":
    path = build()
    print(f"wrote {path}")
