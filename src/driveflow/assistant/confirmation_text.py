"""AI-N70 (hotfix v0.4.1, H4): what the assistant says after a confirmation word or the Run button, from the real state.

T2.5 (conversations_2026-12): after a launch the turn re-proposed and showed "Proposal ready"; a "sí" right after a
proposal was recorded and the turn re-proposed, so nothing ran; after "go ahead" the model wrote "you've confirmed it".
Here the text is a fixed template for the state, in the user's language. The model does not write these sentences.

The confirmation mechanism is not changed (D2 of the hotfix round): only the interface sets ``confirmed_how`` (the Run
button, or a bare yes typed right after a proposal, ``policy.is_affirmative``), and ``policy.check_call`` still requires
it for a launch.

States:
- **launched:** the confirmation was recorded and the launch tool returned a job;
- **proposed, pending:** a proposal waits and this message did not confirm it ("go ahead", "ok" without the button);
- **declined:** "no" / "mejor no" with a proposal pending: nothing runs; the proposal stays in its card;
- **nothing:** no proposal waits (for example, a second "sí" after a launch). Nothing is proposed again.

Only after a proposal or a launch in this conversation: before any, a bare "sí" / "ok" answers the assistant's own
question ("¿lo propongo?") and keeps the usual path.
"""

from __future__ import annotations

import re

TEXT = {
    "launched": {"es": "Lanzado: {run}. Lo verás en Experiment Runs.", "en": "Launched: {run}. You will see it in Experiment Runs."},
    "pending": {"es": "Propuesta lista. Confirma con el botón para lanzarla.", "en": "Proposal ready. Confirm it with the button to launch it."},
    "nothing": {"es": "No hay nada pendiente de confirmar.", "en": "There is nothing pending to confirm."},
    # round 2026-12-21 (bank C c38): a bare "no" before any proposal is answered from the state, never with a new proposal
    "declined_nothing": {"es": "De acuerdo: no se preparó ni se lanzó nada. Dime qué quieres simular cuando quieras.",
                         "en": "All right: nothing was prepared or launched. Tell me what you want to simulate whenever you like."},
    "declined": {"es": "De acuerdo: no se lanzó nada. La propuesta queda en su tarjeta; dime qué cambiar.",
                 "en": "All right: nothing was launched. The proposal stays in its card; tell me what to change."},
    "launch_failed": {"es": "No se pudo lanzar: {why}", "en": "It could not be launched: {why}"},
    # AI-N76 (guard proposal_template): no tool or mode names reach the user
    "launch_refused": {"es": "No se lanzó nada: esta propuesta ya no se puede confirmar. Dime qué quieres simular y te la vuelvo a proponer.",
                       "en": "Nothing was launched: this proposal can no longer be confirmed. Tell me what to simulate and I will propose it again."},
    "stale": {"es": "No se lanzó nada: los valores cambiaron después de la propuesta. Esta es la propuesta con los valores actuales; "
                    "para lanzarla, pulsa Run o responde «sí».",
              "en": "Nothing was launched: the values changed after the proposal. This is the proposal with the current values; "
                    "to launch it, press Run or answer yes."},
}
_YES = re.compile(r"^\W*(s[ií]|yes|y|ok|okay|okey|dale|vale|adelante|confirmo|go|go ahead|do it|run it|hazlo|l[aá]nzalo|s[ií],?\s*l[aá]nzalo|"
                  r"yes,?\s*run it|perfecto|listo|de acuerdo|sure|sounds good|proceed|procede|/run)\W*$", re.I)
_NO = re.compile(r"^\W*(no|nope|mejor no|no gracias|no, gracias|cancel|cancela|canc[eé]lalo|olv[ií]dalo|don'?t|do not|never ?mind|"
                 r"(no,?\s*)?(forget it|forget about it|d[eé]jalo|olv[ií]dalo|cancel it)|"
                 r"mejor no,?\s*canc[eé]lalo|no,?\s*canc[eé]lalo)\W*$", re.I)


def reply_kind(text: str) -> str | None:
    """"yes" or "no" for a bare confirmation word, else None."""
    t = (text or "").strip()
    if _YES.match(t):
        return "yes"
    if _NO.match(t):
        return "no"
    return None


def state_kind(state, reply: str) -> str:
    """The template for a bare yes/no that the interface did not record as a confirmation."""
    if state.proposal is None:
        return "nothing"
    return "declined" if reply == "no" else "pending"
