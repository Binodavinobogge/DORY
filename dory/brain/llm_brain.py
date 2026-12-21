"""LLM brain: a real REASONER (ReAct style) that plugs into ANY LLM.

An LLM (an already-trained neural network = machine learning) acts as the
reasoning engine. Each step we give it: the objective, the tool menu WITH the
params each tool allows, and ALL the evidence collected so far (in detail).
It reasons and answers with JSON: a thought, then the action (which tool +
which params) or stop with a conclusion.

Which LLM? Your call (see `dory/llm/`): Claude, OpenAI, Gemini, Groq,
OpenRouter, Mistral, DeepSeek, or local with Ollama / LM Studio / llama.cpp.

Safety: the model's answer ALWAYS goes through the validator
(`brain/validate.py`) before it becomes an action. If it isn't valid, the model
gets the list of errors and can fix it; if it keeps getting it wrong, DORY
stops instead of running something unchecked.
"""
from __future__ import annotations

from ..llm import LLMClient, make_client
from .base import Brain, Decision
from .validate import InvalidDecision, parse_decision

SYSTEM_PROMPT = """You are the brain of DORY, a penetration testing agent that works
ONLY on authorized targets. You use the "reason, then act" method.

Each turn you get: the objective, the list of tools with their allowed params,
and all the evidence collected so far. You must pick the NEXT useful step.

Rules:
- Use ONLY the tools listed; don't make up others.
- You may set params ONLY from the ones allowed for that tool.
- Don't repeat a tool with the same params if you already did, unless a new
  clue justifies it.
- Be methodical: first understand what the target is, then dig deeper based
  on what shows up (e.g. technologies found, open ports).
- Stop when the objective is reasonably met or there are no useful steps left.

Reply ONLY with a valid JSON object, no text around it:
{"thought": "<your reasoning>", "action": "use_tool", "tool": "<name>", "params": {}, "reason": "<short reason>"}
or, to stop:
{"thought": "<reasoning>", "action": "stop", "reason": "<reason>", "conclusion": "<summary of what you found>"}"""


class LLMBrain(Brain):
    """A brain that asks an LLM of your choice for the next move.

        LLMBrain()                                    # config from env / dory-llm.json
        LLMBrain(provider="ollama", model="llama3.1")
        LLMBrain(client=a_ready_made_client)
    """

    def __init__(self, client: LLMClient | None = None, max_retries: int = 2,
                 **llm_options):
        self.client = client or make_client(**llm_options)
        self.max_retries = max_retries

    # handy for printing which model is in use
    @property
    def base_url(self) -> str:
        return self.client.base_url

    @property
    def model(self) -> str:
        return self.client.model

    def decide(self, objective: str, tools: dict, evidence: list) -> Decision:
        user_msg = self._build_user_message(objective, tools, evidence)
        for attempt in range(self.max_retries + 1):
            answer = self.client.chat(SYSTEM_PROMPT, user_msg)
            try:
                return parse_decision(answer, tools)
            except InvalidDecision as e:
                print(f"[DORY] discarded the LLM's answer (attempt {attempt + 1}): {e}")
                if attempt == self.max_retries:
                    return Decision(
                        action="stop",
                        reason=(f"Invalid LLM answer after {attempt + 1} "
                                f"attempts: {e}"),
                        conclusion="No action taken: DORY only runs "
                                   "validated decisions.")
                # send its answer back with the errors so it can fix it
                user_msg = (f"{user_msg}\n\nYour previous answer was:\n"
                            f"{answer[:1500]}\n\nINVALID for these reasons:\n- "
                            + "\n- ".join(e.errors)
                            + "\n\nTry again: reply ONLY with a valid JSON object.")
        raise AssertionError("unreachable")

    # --- describes the situation to the LLM, in detail ---
    def _build_user_message(self, objective: str, tools: dict, evidence: list) -> str:
        tool_lines = []
        for name, t in tools.items():
            ph = t.param_help()
            par = ("; params: " + ", ".join(f"{k} ({v})" for k, v in ph.items())) if ph else "; no params"
            tool_lines.append(f"- {name}: {t.description}{par}")
        menu = "\n".join(tool_lines)

        if evidence:
            blocks = []
            for ev in evidence:
                extra = self._details(ev)
                blocks.append(f"- {ev.tool} (params={ev.params}) -> {ev.status}: {ev.summary}{extra}")
            collected = "\n".join(blocks)
        else:
            collected = "(no evidence yet)"

        return (f"OBJECTIVE: {objective}\n\n"
                f"AVAILABLE TOOLS:\n{menu}\n\n"
                f"EVIDENCE SO FAR:\n{collected}\n\n"
                f"What's the next step? Reply with the JSON only.")

    def _details(self, ev) -> str:
        """Adds a few concrete facts from the evidence, compactly."""
        d = ev.data or {}
        parts = []
        if d.get("technologies"):
            parts.append("technologies=" + ", ".join(d["technologies"]))
        if d.get("status_code"):
            parts.append(f"status={d['status_code']}")
        if d.get("stdout"):
            out = " ".join(d["stdout"].split())[:300]
            parts.append(f"output='{out}'")
        return ("\n    " + " | ".join(parts)) if parts else ""
