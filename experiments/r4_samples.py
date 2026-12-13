"""R4 (round 2026-12-10): 10 answers on the code given by PYTHONPATH, for the before / after pairs of
docs/audit/assistant/explain_first_samples.md. The requests are not evaluation requests (checked against the reserved
cases). One turn each, seed 0, fresh session.

    PYTHONPATH=<dev>/src python experiments/r4_samples.py <out.json>
"""

import json
import os
import sys
import tempfile

SAMPLES = [
    ("en", "What does the Alert History page let me do?"),
    ("es", "¿Para qué sirve la página Alert History?"),
    ("en", "How does SPADE keep a run reproducible?"),
    ("es", "¿Cómo hace SPADE para que una corrida sea reproducible?"),
    ("en", "Why does a PI controller need an anti-windup clamp?"),
    ("es", "¿Por qué un controlador PI necesita anti-windup?"),
    ("en", "What can the RL Lab benchmark against?"),
    ("es", "¿Contra qué compara el RL Lab a sus agentes?"),
    ("en", "Explain what a surrogate plant is in SPADE."),
    ("es", "Explica qué es una planta sustituta en SPADE."),
]


def main(out: str) -> None:
    from driveflow.assistant import cli
    from driveflow.assistant.config import load_config

    cfg = load_config()
    rows = []
    for lang, text in SAMPLES:
        os.environ["SPADE_WORKSPACE"] = tempfile.mkdtemp(prefix="spade_r4s_")
        a = cli.build_agent(None, cfg)
        res = a.user_turn(text)
        rows.append({"lang": lang, "request": text, "text": res.text, "cards": [c.get("title") for c in res.cards]})
        print(lang, text[:40], len(res.text), flush=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"code": cli.__file__, "rows": rows}, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
