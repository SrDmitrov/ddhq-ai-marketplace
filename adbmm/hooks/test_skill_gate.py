"""Tests for skill_gate.py.

Run from this directory: python3 -m unittest test_skill_gate -v
"""

import os
import tempfile
import unittest
from unittest import mock

import skill_gate

TOOL = "mcp__plugin_adbmm_adbmm__start_emulator"


def pre(agent=None, session="s1"):
    event = {"hook_event_name": "PreToolUse", "tool_name": TOOL, "session_id": session}
    if agent:
        event["agent_id"] = agent
    return event


def load(skill, agent=None, session="s1"):
    event = {"hook_event_name": "PostToolUse", "tool_name": "Skill",
             "tool_input": {"skill": skill}, "session_id": session}
    if agent:
        event["agent_id"] = agent
    return event


def denied(out):
    return bool(out) and out["hookSpecificOutput"]["permissionDecision"] == "deny"


class SkillGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": self.tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_denies_before_skill(self):
        self.assertTrue(denied(skill_gate.handle(pre())))

    def test_allows_after_skill(self):
        skill_gate.handle(load("adbmm:how-to-use-adbmm"))
        self.assertIsNone(skill_gate.handle(pre()))

    def test_unprefixed_skill_name(self):
        skill_gate.handle(load("how-to-use-adbmm"))
        self.assertIsNone(skill_gate.handle(pre()))

    def test_other_skill_does_not_unlock(self):
        skill_gate.handle(load("backoffice:qa"))
        self.assertTrue(denied(skill_gate.handle(pre())))

    def test_marker_is_per_agent(self):
        skill_gate.handle(load("adbmm:how-to-use-adbmm"))
        self.assertTrue(denied(skill_gate.handle(pre(agent="worker1"))))
        skill_gate.handle(load("adbmm:how-to-use-adbmm", agent="worker1"))
        self.assertIsNone(skill_gate.handle(pre(agent="worker1")))
        self.assertTrue(denied(skill_gate.handle(pre(agent="worker2"))))

    def test_marker_is_per_session(self):
        skill_gate.handle(load("adbmm:how-to-use-adbmm"))
        self.assertTrue(denied(skill_gate.handle(pre(session="s2"))))


if __name__ == "__main__":
    unittest.main()
