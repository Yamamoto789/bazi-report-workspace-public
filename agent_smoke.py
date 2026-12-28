"""Explicit live check. Only a synthetic sample is sent. No local library access."""
import argparse

from agent_ui import evidence_payload, explain_and_check
from bazi_agent import ask
from build_demo import chart_for
from chart_model import ClaudePrint, providers
from llm_provider import load_provider


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("claude","configured"), required=True)
    args = parser.parse_args()
    configured = load_provider()
    options = providers(configured)
    name = ClaudePrint.name if args.provider == "claude" else configured.name
    if name not in options:
        raise SystemExit("Selected provider is unavailable.")
    chart = chart_for(2)
    turn = ask(chart, "為什麼這一盤只能有條件地取用神？有哪些反證？")
    reply = explain_and_check(options[name], evidence_payload(turn), chart, turn)
    print(reply["provider"], reply["refs"], reply.get("checks", []))
    print(reply["explanation"])


if __name__ == "__main__":
    main()
