# -*- coding: utf-8 -*-
"""Offline harness for the dictionary/spelling IME (no PIME needed)."""
import importlib
import os
import sys

PIME_PY = r"<WORKSPACE>\agentworkplace3\grammar-probe\pime"          # has textService.py / keycodes.py
PROJ = r"<WORKSPACE>\agentworkplace3\ime-en-spell"
MOD_DIR = os.path.join(PROJ, "input_methods", "lt_spell")
sys.path.insert(0, PIME_PY)
sys.path.insert(0, MOD_DIR)

os.environ["LT_SPELL_LOG"] = os.path.join(PROJ, "lt_spell_test.log")
os.environ["LT_SPELL_WORDS"] = os.path.join(PROJ, "words_20k.txt")

mod = importlib.import_module("ime_lt_spell")


class K:
    def __init__(self, keyCode=0, charCode=0, ctrl=False, alt=False):
        self.keyCode = keyCode
        self.charCode = charCode
        self.keyStates = {}
        self._ctrl = ctrl
        self._alt = alt

    def isKeyDown(self, code):
        if code == 0x11:
            return self._ctrl
        if code == 0x12:
            return self._alt
        return False

    def isPrintableChar(self):
        return self.charCode > 0x1f and self.charCode != 0x7f


def clear(svc):
    svc.currentReply = {}


def type_word(svc, word):
    for ch in word:
        clear(svc)
        svc.onKeyDown(K(charCode=ord(ch)))
    return svc.compositionString


def reset(svc):
    if svc.compositionString or svc.showCandidates:
        clear(svc)
        svc.onKeyDown(K(keyCode=0x1B))
        clear(svc)


def main():
    ok = True
    svc = mod.LtSpellTextService(None)

    # 1) prefix completions while typing
    type_word(svc, "conv")
    print("conv ->", svc.candidateList[:5], "shown:", svc.showCandidates)
    if not svc.showCandidates or not svc.candidateList or not svc.candidateList[0].startswith("conv"):
        ok = False
        print("FAIL: prefix completions")
    reset(svc)

    # 2) wrong word -> LT suggestions live
    comp = type_word(svc, "conversiation")
    print("composing:", comp, "->", svc.candidateList[:4], "shown:", svc.showCandidates)
    if not svc.candidateList or svc.candidateList[0] != "conversation":
        ok = False
        print("FAIL: expected conversation")
    clear(svc)
    svc.onKeyDown(K(keyCode=0x20, charCode=0x20))
    print("space commit:", repr(svc.commitString))
    if svc.commitString != "conversation ":
        ok = False
        print("FAIL: space commit expected 'conversation '")

    # 3) valid word: typed word first, commits as typed
    type_word(svc, "hello")
    print("hello ->", svc.candidateList[:3])
    if svc.candidateList[:1] != ["hello"]:
        ok = False
        print("FAIL: hello should be first candidate")
    clear(svc)
    svc.onKeyDown(K(keyCode=0x20, charCode=0x20))
    if svc.commitString != "hello ":
        ok = False
        print("FAIL: hello commit", repr(svc.commitString))

    # 4) digit select
    type_word(svc, "th")
    print("th ->", svc.candidateList[:4])
    second = svc.candidateList[1]
    clear(svc)
    svc.onKeyDown(K(keyCode=0x32, charCode=0x32))
    print("pick 2:", repr(svc.commitString))
    if svc.commitString != second + " ":
        ok = False
        print("FAIL: digit select")

    # 5) Esc commits typed literal
    type_word(svc, "wrold")
    clear(svc)
    svc.onKeyDown(K(keyCode=0x1B))
    print("esc commit:", repr(svc.commitString))
    if svc.commitString != "wrold":
        ok = False
        print("FAIL: esc")

    # 6) backspace refreshes candidates
    type_word(svc, "converx")
    clear(svc)
    svc.onKeyDown(K(keyCode=0x08))
    print("backspace ->", svc.compositionString, svc.candidateList[:3])
    if svc.compositionString != "conver" or not svc.candidateList:
        ok = False
        print("FAIL: backspace")

    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
