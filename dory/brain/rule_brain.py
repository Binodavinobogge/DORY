"""RULE-BASED brain (free, no LLM, no key).

This isn't "intelligence": just simple if/else rules we wrote that READ the
evidence collected so far and pick the next step. It shows the difference from
a fixed script: here the choice DEPENDS on what was found.

It has the same shape as the other brains (decide -> Decision), so the agent
doesn't change a single line. Some day you swap it for the LLM and that's it.
"""
from __future__ import annotations

from .base import Brain, Decision


class RuleBrain(Brain):
    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        done = {ev.tool for ev in evidence}

        # RULE 1: always start with web recon (if available and not done)
        if "web_recon" in tools and "web_recon" not in done:
            return Decision("use_tool", "web_recon",
                            reason="First figure out what it is: web recon.")

        # RULE 2: IF recon found WordPress AND wpscan is available -> use it
        evidence_text = " ".join((ev.summary or "").lower() for ev in evidence)
        if "wordpress" in evidence_text and "wpscan" in tools and "wpscan" not in done:
            return Decision("use_tool", "wpscan",
                            reason="Spotted WordPress: digging deeper with wpscan.")

        # RULE 3: port scan with nmap (if available and not done)
        if "nmap" in tools and "nmap" not in done:
            return Decision("use_tool", "nmap",
                            reason="Checking open ports with nmap.")

        # RULE 4: nothing else useful to do -> stop
        return Decision("stop", reason="Basic recon complete.")
