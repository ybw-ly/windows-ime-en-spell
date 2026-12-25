#!python3
# -*- coding: utf-8 -*-
"""PIME English input method: dictionary lookup candidates while typing + LanguageTool spelling fallback.

  - typing letters composes a word; candidate bar stays open and is refreshed on every keystroke:
      * dictionary completions (20k frequency-ordered words), prefix itself first when it is a word
      * if no completion exists (>=3 chars), LanguageTool spelling suggestions are shown instead
  - Space / punctuation commits candidate #1 followed by the terminator
  - 1..9 picks the n-th candidate, Esc commits what was typed, Backspace steps back
"""

from keycodes import *
from textService import *

import http.client
import json
import os
import threading
import time
import traceback
import urllib.parse

MODULE_DIR = os.path.abspath(os.path.dirname(__file__))
LOG_FILE = os.environ.get("LT_SPELL_LOG", os.path.join(MODULE_DIR, "lt_spell.log"))
WORDS_FILE = os.environ.get("LT_SPELL_WORDS", os.path.join(MODULE_DIR, "words_20k.txt"))
WHITELIST_FILE = os.environ.get("LT_SPELL_WHITELIST", r"<WORKSPACE>\agentworkplace3\ahk-whitelist.txt")
HOST = "127.0.0.1"
PORT = 8081
LANG = "en-US"
SPELL_RULES = ("MORFOLOGIK_RULE_EN_US", "MORFOLOGIK_RULE_EN_GB", "EN_CONTRACTION_SPELLING")
MAX_CANDS = 9


def log(msg):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + str(msg) + "\n")
    except Exception:
        pass


def load_whitelist():
    words = set()
    try:
        with open(WHITELIST_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    words.add(line.lower())
    except Exception:
        pass
    return words


def lt_suggest(word):
    """Return up to 5 spelling suggestions for a single word, or []."""
    try:
        conn = http.client.HTTPConnection(HOST, PORT, timeout=2)
        body = urllib.parse.urlencode({"text": word, "language": LANG})
        conn.request("POST", "/v2/check", body, {"Content-Type": "application/x-www-form-urlencoded"})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8")
        conn.close()
        if resp.status != 200:
            return []
        data = json.loads(raw)
    except Exception as e:
        log("lt_err " + repr(e))
        return []
    out = []
    for m in data.get("matches") or []:
        if m.get("rule", {}).get("id") not in SPELL_RULES:
            continue
        for rep in (m.get("replacements") or [])[:5]:
            v = rep.get("value", "")
            if v and v.lower() != word.lower() and v not in out:
                out.append(v)
            if len(out) >= 5:
                return out
    return out


class LtSpellTextService(TextService):
    def __init__(self, client):
        TextService.__init__(self, client)
        self.icon_dir = MODULE_DIR
        self.whitelist = load_whitelist()
        self.words = []
        self.rank = {}
        self.lt_cache = {}
        self._load_words()

    def _load_words(self):
        try:
            with open(WORDS_FILE, "r", encoding="utf-8") as f:
                for i, line in enumerate(f):
                    w = line.strip()
                    if w and w.isalpha() and w.islower() and w not in self.rank:
                        self.rank[w] = i
                        self.words.append(w)
            log("words=%d" % len(self.words))
        except Exception as e:
            log("load_words_err " + repr(e))

    # ---- lifecycle -------------------------------------------------
    def onActivate(self):
        TextService.onActivate(self)
        try:
            self.setSelKeys("1234567890")
            self.customizeUI(candFontSize=16, candPerRow=1)
        except Exception:
            pass
        log("activate")

    def onDeactivate(self):
        TextService.onDeactivate(self)
        log("deactivate")

    def onCompositionTerminated(self, forced):
        TextService.onCompositionTerminated(self, forced)

    # ---- helpers ---------------------------------------------------
    def _commit(self, s):
        self.setCommitString(s)
        self.setCompositionString("")
        self.setCompositionCursor(0)
        self.setShowCandidates(False)
        self.setCandidateList([])
        self.cands = []

    def _case(self, typed, word):
        if typed.isupper():
            return word.upper()
        if typed[:1].isupper():
            return word[:1].upper() + word[1:]
        return word

    def _prefix_cands(self, typed):
        low = typed.lower()
        out = []
        if low in self.rank:
            out.append(self._case(typed, low))
        for w in self.words:
            if len(out) >= MAX_CANDS:
                break
            if w.startswith(low):
                c = self._case(typed, w)
                if c not in out:
                    out.append(c)
        return out

    def _lt_cands(self, typed):
        if len(typed) < 3 or typed.lower() in self.whitelist:
            return []
        if typed in self.lt_cache:
            return self.lt_cache[typed]
        c = lt_suggest(typed)
        self.lt_cache[typed] = c
        if len(self.lt_cache) > 500:
            self.lt_cache.clear()
        return c

    def _refresh_candidates(self):
        c = self.compositionString
        cands = self._prefix_cands(c) if c else []
        if not cands:
            cands = self._lt_cands(c)
        if cands:
            self.cands = cands
            self.setCandidateList(cands)
            self.setShowCandidates(True)
        else:
            self.cands = []
            self.setShowCandidates(False)
        return cands

    # ---- key handling ----------------------------------------------
    def filterKeyDown(self, keyEvent):
        try:
            if self.isComposing():
                return True
            if keyEvent.isPrintableChar():
                ch = chr(keyEvent.charCode)
                if ord(ch) < 128 and (ch.isalpha() or ch == "'"):
                    return True
        except Exception:
            log("EXC filter " + traceback.format_exc())
        return False

    def onKeyDown(self, keyEvent):
        try:
            return self._handle_key(keyEvent)
        except Exception:
            log("EXC " + traceback.format_exc())
            self._commit(self.compositionString)
            return False

    def _handle_key(self, k):
        code = k.keyCode
        ch = chr(k.charCode) if k.charCode else ""
        ctrl = k.isKeyDown(VK_CONTROL) or k.isKeyDown(VK_MENU)

        # select a candidate with a digit
        if self.isComposing() and 0x31 <= k.charCode <= 0x39:
            i = k.charCode - 0x31
            if i < len(self.cands):
                self._commit(self.cands[i] + " ")
            else:
                self._commit(self.compositionString + " ")
            return True

        if code == VK_ESCAPE:
            if self.isComposing():
                self._commit(self.compositionString)
                return True
            return False

        if code == VK_BACK:
            if self.compositionString:
                s = self.compositionString[:-1]
                self.setCompositionString(s)
                self.setCompositionCursor(len(s))
                if s:
                    self._refresh_candidates()
                else:
                    self.setShowCandidates(False)
                return True
            return False

        if code == VK_RETURN:
            if self.compositionString:
                self._commit(self.compositionString)
                return True
            return False

        if k.isPrintableChar() and ord(ch) < 128:
            if ch == " " or (not (ch.isalpha() or ch == "'")):
                # terminator: commit top candidate if we have one
                if self.compositionString:
                    if self.cands:
                        self._commit(self.cands[0] + ch)
                    else:
                        cands = self._lt_cands(self.compositionString)
                        if cands:
                            self.cands = cands + [self.compositionString]
                            self.setCandidateList(self.cands)
                            self.setShowCandidates(True)
                            log("popup word=%s cands=%s" % (self.compositionString, cands[:3]))
                            return True
                        self._commit(self.compositionString + ch)
                    return True
                return False
            # letter or apostrophe: extend composition and refresh candidate list
            s = self.compositionString + ch
            self.setCompositionString(s)
            self.setCompositionCursor(len(s))
            self._refresh_candidates()
            return True

        # non-printable key while composing: commit and let the app handle it
        if self.compositionString:
            self._commit(self.compositionString)
        return False
